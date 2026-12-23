"""What a new user meets: score reading, the trial run, guided setup, and the plain summary."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from didithold import cli, final as final_mod, guide
from didithold.ledger import Ledger, Try
from didithold.report import build_report, render_markdown, render_terminal
from didithold.rerun import RerunError, compare_with_log, load_runs, name_pattern, read_score
from didithold.simulate import make_loop_repo

PY = sys.executable
OLD = r"^score:\s*([0-9.]+)"  # the pattern the README used to recommend


def git(repo: Path, *args: str) -> str:
    cmd = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def small_loop(repo: Path, printed: str) -> Path:
    """A loop in no known format: a CSV log, scores around 1e-4, and `printed` as its output line."""
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    code = "import os, random\nLR = {lr}\nSEED = 42\nr = random.Random(f'{{SEED}}-{{LR}}')\nscore = 1e-4 / LR + r.gauss(0, 1e-6)\n" + printed + "\n"
    (repo / "train.py").write_text(code.format(lr=1))
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    base = git(repo, "rev-parse", "--short", "HEAD")
    (repo / "train.py").write_text(code.format(lr=2))
    git(repo, "commit", "-qam", "better")
    best = git(repo, "rev-parse", "--short", "HEAD")
    (repo / "tries.csv").write_text(f"step,commit,score,status\n0,{base},1.0e-04,baseline\n1,{best},5.0e-05,keep\n")
    return repo


# ---- reading the score ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "pattern, output, value",
    [
        (OLD, "score: 5.0e-05", 5.0e-05),  # was read as 5.0
        (OLD, "score: 1,234.5", 1234.5),  # was read as 1
        (OLD, "score: 0.97.", 0.97),
        (r"score:.*?([0-9.]+)", "score: -1.5", -1.5),  # was read as 1.5
        (r"loss-([0-9.]+)", "loss-1.5", 1.5),  # a hyphen in a word is not a minus
        (name_pattern("score"), '{"score": -2E-3, "x": 1}', -0.002),
        (name_pattern("score"), "score = tensor(1.5)", 1.5),
        (name_pattern("loss"), "val_loss: 3\nloss: 4", 4.0),
        (name_pattern("loss"), "loss: 4\nval_loss: 3", 4.0),
        (name_pattern("acc"), "acc 71.5%", 71.5),
        (name_pattern("score"), "score: 0.5, step 3", 0.5),
        (name_pattern("score"), "score: 9\nscore: 8", 8.0),  # the last one printed
    ],
)
def test_the_whole_number_is_read(pattern, output, value):
    assert read_score(pattern, output) == (value, "")


@pytest.mark.parametrize("output, said", [("score: nan", "not a number"), ("score: 1e999", "not a finite"), ("hello", "no score found")])
def test_what_is_not_a_score_is_refused(output, said):
    value, problem = read_score(name_pattern("score"), output)
    assert value is None and said in problem


def test_bad_patterns_are_explained():
    with pytest.raises(RerunError, match="group"):
        read_score("score: .*", "score: 1")
    with pytest.raises(RerunError, match="not a valid"):
        read_score("score: (", "score: 1")


def test_compare_with_log():
    assert compare_with_log(1.0, 1.0, 0.1) == "same"
    assert compare_with_log(50.0, 207.0, 292.0) == "close"  # a noisy score inside the claimed gain
    assert compare_with_log(1.02, 1.0, 0.01) == "off"
    assert compare_with_log(5.0, 5e-5, 5e-5) == "wrong"
    assert compare_with_log(0.71, 71.0, 5.0) == "wrong"  # a fraction against a percentage
    assert compare_with_log(-1.0, 1.0, 0.1) == "wrong"


def test_small_scores_end_to_end_with_the_old_pattern(tmp_path):
    """The bug a new user would have met: '3747333% of the gain came back'."""
    repo = small_loop(tmp_path / "loop", 'print("score: %.4e" % score)')
    args = ["replicate", "--repo", str(repo), "--log", "tries.csv", "--direction", "lower", "--command", f"{PY} train.py",
            "--score-pattern", OLD, "--seed-how", "patch", "--seed-file", "train.py", "--seed-pattern", r"SEED = (\d+)", "--runs", "4", "--yes"]
    assert cli.main(args) == 0
    runs = load_runs(repo / ".didithold" / "runs.jsonl")
    assert all(1e-5 < r.score < 2e-4 for r in runs)
    share = json.loads((repo / ".didithold" / "report.json").read_text())["check4_winner"]["share_held"]
    assert 0.8 < share < 1.2


# ---- the trial run ------------------------------------------------------------------------------


def test_a_score_nothing_like_the_log_stops_before_the_runs(tmp_path, capsys):
    repo = small_loop(tmp_path / "loop", 'print("step: 100"); print("score: %.4e" % score)')
    args = ["replicate", "--repo", str(repo), "--log", "tries.csv", "--direction", "lower", "--command", f"{PY} train.py", "--score-name", "step", "--yes"]
    assert cli.main(args) == 4
    err = capsys.readouterr().err
    assert "Score read: 100, nothing like the log's 0.0001" in err and "--no-trial" in err
    assert not (repo / ".didithold" / "runs.jsonl").exists()


def test_the_trial_repeats_the_loops_own_run_and_is_not_in_the_sample(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("DIDITHOLD_SEED", "7")  # one left in the shell must not reach the trial
    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.05], sigma=0.004)
    args = ["replicate", "--repo", str(loop.repo), "--command", f"{PY} train.py", "--yes", "--runs", "3"]
    assert cli.main(args) == 0  # no score name needed: the metric's own name is what the code prints
    err = capsys.readouterr().err
    assert "exactly the score in the log" in err and "6 runs will take about" in err
    assert len(load_runs(loop.repo / ".didithold" / "runs.jsonl")) == 6


def test_a_seed_that_is_not_there_is_found_before_anything_runs(tmp_path, capsys):
    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.05], sigma=0.004)
    args = ["replicate", "--repo", str(loop.repo), "--command", f"{PY} train.py", "--yes", "--seed-how", "patch", "--seed-file", "train.py"]
    assert cli.main([*args, "--seed-pattern", r"NOPE = (\d+)"]) == 2
    assert "the seed pattern matches nothing in train.py of the baseline" in capsys.readouterr().err


def test_a_final_command_that_fails_does_not_use_up_the_final_set(tmp_path, capsys):
    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.05], sigma=0.004)
    repo = str(loop.repo)
    assert cli.main(["seal", "--repo", repo, "--what", "unseen"]) == 0
    base = ["final", "--repo", repo, "--command", f"{PY} train.py", "--final-pattern", r"^final_bpb:\s*(\S+)", "--yes", "--runs", "3"]
    assert cli.main([*base, "--final-command", f"{PY} trian.py --final"]) == 4
    assert "still counts as unused" in capsys.readouterr().err
    seal = final_mod.load_seal(loop.repo / ".didithold")
    assert len(seal["uses"]) == 1 and seal["uses"][0]["scored"] is False  # written down, and not a look
    good = [*base, "--final-command", f"{PY} train.py --final"]
    assert cli.main(good) == 0
    assert json.loads((loop.repo / ".didithold" / "report.json").read_text())["check5_final"]["uses"] == 1
    assert cli.main(good) == 3  # now it is used


# ---- guided setup ---------------------------------------------------------------------------------


def answer(monkeypatch, *answers: str) -> list[str]:
    """Play a person at the keyboard. Returns the questions they were asked."""
    asked: list[str] = []
    left = list(answers)

    def reader(question: str) -> str:
        asked.append(question)
        return left.pop(0) if left else ""

    monkeypatch.setattr("builtins.input", reader)
    monkeypatch.setattr(guide.ask, "__kwdefaults__", {**guide.ask.__kwdefaults__, "reader": reader})
    monkeypatch.setattr(guide.ask_yes, "__kwdefaults__", {**guide.ask_yes.__kwdefaults__, "reader": reader})
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    return asked


def test_guided_setup_of_an_unknown_loop_then_replicate_without_options(tmp_path, monkeypatch, capsys):
    """The whole path for a loop in no known format: answer a few questions, then one bare command."""
    repo = small_loop(tmp_path / "loop", 'print("epoch: 3"); print("final val: %.4e" % score)')  # prints another name
    asked = answer(monkeypatch, "", "", "lower", f"{PY} train.py", "", "", "y")
    assert cli.main(["init", "--repo", str(repo)]) == 0
    assert "[tries.csv]" in asked[0] and "[score]" in asked[1] and "Which way is better" in asked[2]
    assert any("SEED = 42" in q for q in asked) and len(asked) == 7
    cfg = tomllib.loads((repo / "didithold.toml").read_text())
    assert cfg["loop"]["log"] == "tries.csv" and cfg["metric"] == {"name": "score", "direction": "lower"}
    assert cfg["run"]["seed"]["how"] == "patch" and cfg["run"]["seed"]["file"] == "train.py"
    assert cfg["run"]["seed"]["pattern"] == r"\bSEED = (\d+)"
    assert cfg["run"]["score_name"] == "val"  # found by matching the printed numbers with the log
    capsys.readouterr()
    assert cli.main(["replicate", "--repo", str(repo), "--runs", "4", "--yes"]) == 0
    assert "came back when the same code was run again" in capsys.readouterr().out


def test_setup_with_other_column_names(tmp_path, monkeypatch):
    repo = small_loop(tmp_path / "loop", 'print("score: %.4e" % score)')
    log = repo / "tries.csv"
    log.write_text(log.read_text().replace("step,commit,score,status", "step,sha,val,outcome"))
    answer(monkeypatch, "tries.csv", "val", "sha", "outcome", "lower", f"{PY} train.py", "", "", "n")
    assert cli.main(["init", "--repo", str(repo)]) == 0
    cfg = tomllib.loads((repo / "didithold.toml").read_text())
    assert cfg["columns"] == {"score": "val", "commit": "sha", "status": "outcome"}
    assert cli.main(["audit", "--repo", str(repo)]) == 0
    assert json.loads((repo / ".didithold" / "report.json").read_text())["check1_ledger"]["verdict"] == "holds"


def test_setup_asks_nothing_when_nobody_is_there(tmp_path, monkeypatch):
    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.05], sigma=0.004)
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("asked a question"))
    assert cli.main(["init", "--repo", str(loop.repo), "--yes"]) == 0
    assert cli.main(["replicate", "--repo", str(loop.repo), "--yes", "--command", f"{PY} train.py", "--runs", "3"]) == 0


def test_config_strings_survive_toml():
    s = guide.Setup("generic", "a.csv", "score", "lower", """python -c 'print("x\\n")'""", 'od"d', seed_how="patch",
                    seed_file="t.py", seed_pattern=r"SEED = (\d+)", frozen=["it's.py"], columns={"commit": "c d"})
    cfg = tomllib.loads(guide.render_config(s))
    assert cfg["run"]["command"] == s.command and cfg["run"]["score_name"] == 'od"d'
    assert cfg["run"]["seed"]["pattern"] == s.seed_pattern and cfg["frozen"]["paths"] == ["it's.py"]


# ---- messages for the common mistakes ---------------------------------------------------------------


def test_common_mistakes_get_a_useful_answer(tmp_path, capsys):
    repo = small_loop(tmp_path / "loop", 'print("score: %.4e" % score)')
    assert cli.main(["audit", "--repo", str(repo)]) == 2
    assert "no log found" in (err := capsys.readouterr().err) and "tries.csv" in err
    assert cli.main(["audit", "--repo", str(repo), "--log", "tries.csv"]) == 2
    assert "which way the score is better" in capsys.readouterr().err
    assert cli.main(["replicate", "--repo", str(repo), "--log", "tries.csv", "--direction", "lower"]) == 2
    assert "didithold init" in capsys.readouterr().err
    (repo / "didithold.toml").write_text("[loop\n")
    assert cli.main(["audit", "--repo", str(repo)]) == 2
    assert "didithold.toml cannot be read" in capsys.readouterr().err
    assert cli.main([]) == 2
    assert "Start here" in capsys.readouterr().out


def test_expert_options_are_hidden_until_asked_for(capsys):
    for flag, shown in (("--help", False), ("--help-all", True)):
        with pytest.raises(SystemExit):
            cli.main(["replicate", flag])
        text = capsys.readouterr().out
        assert "--score-name" in text and ("--seed-pattern" in text) is shown


# ---- the summary that opens the report -----------------------------------------------------------------

BASE = [99.0, 100.5, 101.0, 100.0, 99.5, 98.5, 101.5, 100.0, 99.0, 101.0]


def report(shift: float | None, claimed: float = 10.0, **kw) -> dict:
    led = Ledger([Try(0, "baseline", 100.0, None), Try(1, "kept", 100.0 + claimed, "abc1234")], "score", "higher")
    runs = {} if shift is None else {"baseline_runs": BASE, "winner_runs": [x + shift for x in BASE[::-1]]}
    return build_report(led, **runs, **kw)


@pytest.mark.parametrize(
    "rep, starts, command",
    [
        (report(None), "Not known yet", "didithold init"),
        (report(None, configured=True), "Not known yet", "didithold replicate"),
        (report(10.0), "All of the claimed gain came back", 'didithold seal --what "describe the held-back data"'),
        (report(6.0), "About 60% of the claimed gain came back", 'didithold seal --what "describe the held-back data"'),
        (report(-5.0), "None of the claimed gain came back", None),
        (report(0.1, claimed=0.5), "These reruns could not tell", None),
        (report(0.1, claimed=0.5, planned_looks=2), "These reruns could not tell", "didithold replicate"),
        (report(6.0, looks=2), "No valid answer", None),
        (report(None, claimed=0.0), "The log claims no gain", None),
    ],
)
def test_summary_states_the_answer_and_the_next_command(rep, starts, command):
    s = rep["summary"]
    assert s["answer"].startswith(starts) and s["next_command"] == command
    text = render_markdown(rep)
    assert text.index("**Answer:**") < text.index("**How sure:**") < text.index("**Next:**") < text.index("## Details")
    short = render_terminal(rep, "report.md")
    assert starts.split()[0] in short and len(short.splitlines()) < 30 and max(map(len, short.splitlines())) < 100


def test_summary_never_advises_an_extra_look_at_the_same_winner():
    """'Run more' is the natural advice after 'could not tell', and it would break the tool's own rule."""
    s = report(0.1, claimed=0.5)["summary"]
    assert "would not be a valid test" in s["next"] and "--runs" in s["next"]
    assert "not evidence against the gain" in s["sure"]


def test_summary_never_says_real_or_fake_and_warns_when_the_test_changed():
    rep = report(6.0, rules={"verdict": "does not hold", "words": "changed", "frozen": ["p.py"]})
    assert "were changed during the run" in rep["summary"]["warning"]
    assert render_markdown(rep).index("**Warning:**") < render_markdown(rep).index("**Answer:**")
    for r in (report(None), report(10.0), report(6.0), report(-5.0), report(0.1, claimed=0.5)):
        words = " ".join(str(v) for v in r["summary"].values()).lower().split()
        assert not {"real", "fake"} & set(words)


def test_enter_does_not_run_the_agents_code(tmp_path, monkeypatch):
    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.05], sigma=0.004)
    asked = answer(monkeypatch, "")
    assert cli.main(["replicate", "--repo", str(loop.repo), "--command", f"{PY} train.py"]) == 3
    assert "[y/N]" in asked[0] and not (loop.repo / ".didithold").exists()


@pytest.mark.parametrize(
    "line, pattern",
    [
        ("torch.manual_seed(42)", r"\bmanual_seed\((\d+)\)"),
        ("model = Net(random_state=7)", r"\brandom_state=(\d+)"),
        ("    seed: int = 3", r"\bseed: int = (\d+)"),
        ("rng = np.random.default_rng(0)", r"\bdefault_rng\((\d+)\)"),
    ],
)
def test_the_seed_is_found_and_its_pattern_is_readable(tmp_path, line, pattern):
    git(tmp_path, "init", "-q")
    (tmp_path / "t.py").write_text(f"SPLIT_SEED = 0\n{line}\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "x")
    assert guide.find_seed(tmp_path, ["HEAD"]) == ("t.py", pattern, line.strip())
    (tmp_path / "t.py").write_text("SPLIT_SEED = 0\n")  # the seed that fixes the data split is left alone
    git(tmp_path, "commit", "-qam", "y")
    assert guide.find_seed(tmp_path, ["HEAD"]) is None
