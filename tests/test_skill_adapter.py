"""The adapter for the uditgoenka/autoresearch skill, on a fixture built from the skill's
documented format (docs/PRIOR_ART.md section 1f). It has not been run against a real log yet."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from didithold import cli

HEADER = "# metric_direction: higher\niteration\ttimestamp\tcommit\tmetric\tdelta\tguard\tguard-metric\tstatus\tdescription\n"


def git(repo: Path, *args: str) -> str:
    cmd = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture()
def skill_repo(tmp_path: Path):
    """Baseline, then: keep, discard (reverted), crash (reverted), keep, a fork round of two side branches."""
    repo = tmp_path / "skill"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "app.py").write_text("V = 0\n")
    (repo / ".gitignore").write_text("autoresearch/\n.didithold/\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "initial state")
    rows = [f"0\t2026-11-30T10:00\t{git(repo, 'rev-parse', '--short=7', 'HEAD')}\t70.0\t0.0\tpass\t-\tbaseline\tinitial state"]
    plan = [("keep", 72.5), ("discard", 71.0), ("crash", None), ("keep", 74.0)]
    for i, (status, metric) in enumerate(plan, start=1):
        (repo / "app.py").write_text(f"V = {i}\n")
        git(repo, "commit", "-qam", f"experiment: change {i}")
        commit = git(repo, "rev-parse", "--short=7", "HEAD")
        if status != "keep":
            git(repo, "revert", "--no-edit", "HEAD")
            commit = "-" if status == "discard" else commit
        shown = "-" if metric is None else f"{metric}"
        rows.append(f"{i}\t2026-11-30T10:0{i}\t{commit}\t{shown}\t0.0\tpass\t-\t{status}\tchange {i}")
    rows.append("5\t2026-11-30T10:10\t-\t73.0\t-1.0\tpass\t-\tfork-1\tside branch 1, best of several")
    rows.append("5\t2026-11-30T10:10\t-\t73.5\t-0.5\tpass\t-\tfork-2\tside branch 2, best of several")
    rows.append("5\t2026-11-30T10:11\t-\t73.5\t-0.5\tpass\t-\tfork-select\tnone beat the incumbent")
    out = repo / "autoresearch" / "loop-261130-1000"
    out.mkdir(parents=True)
    (out / "loop-results.tsv").write_text(HEADER + "\n".join(rows) + "\n")
    return repo


def summary(repo: Path, *extra: str) -> tuple[int, dict]:
    code = cli.main(["audit", "--repo", str(repo), *extra])
    return code, json.loads((repo / ".didithold" / "report.json").read_text())


def test_detected_and_counted(skill_repo):
    code, rep = summary(skill_repo)
    led = rep["check1_ledger"]
    assert code == 0
    assert rep["claim"]["direction"] == "higher"  # read from the log's first line
    # single tries: keep, discard, keep; the crash has no score; two fork rows count once each
    assert (led["scored_tries"], led["kept"], led["discarded"], led["crashed"]) == (5, 2, 3, 1)
    assert led["rows_for_hidden_tries"] == 2
    assert rep["claim"]["claimed_gain"] == pytest.approx(4.0)
    assert led["verdict"] == "holds"
    assert any("true number of tries is larger than 5" in n for n in led["notes"])
    assert not any("committed and not logged" in n for n in led["notes"])  # 4 experiment commits, 4 single-try rows
    assert rep["check2_rules"]["verdict"] == "not checked"  # the skill does not say which files define the test


def test_an_experiment_commit_missing_from_the_log_is_noted(skill_repo):
    (skill_repo / "app.py").write_text("V = 99\n")
    git(skill_repo, "commit", "-qam", "experiment: a try nobody logged")
    git(skill_repo, "revert", "--no-edit", "HEAD")
    _, rep = summary(skill_repo)
    assert any("1 try(s) were committed and not logged" in n for n in rep["check1_ledger"]["notes"])


def test_six_column_form_and_named_frozen_file(skill_repo):
    log = next((skill_repo / "autoresearch").glob("*/*results.tsv"))
    lines = log.read_text().splitlines()
    short = [lines[0], "iteration\tcommit\tmetric\tdelta\tstatus\tdescription"]
    for line in lines[2:]:
        it, _, commit, metric, delta, _, _, status, description = line.split("\t")
        short.append("\t".join([it, commit, metric, delta, status, description]))
    log.write_text("\n".join(short) + "\n")
    code, rep = summary(skill_repo, "--frozen", "app.py")
    assert rep["check1_ledger"]["scored_tries"] == 5
    # the loop edits app.py in every try, so naming it as the test definition must fail check 2
    assert code == 1 and rep["check2_rules"]["verdict"] == "does not hold"


def test_direction_words(tmp_path):
    from didithold.ledger import read_direction

    for word, expected in (("lower", "lower"), ("minimize", "lower"), ("higher", "higher"), ("maximize", "higher"), ("?", None)):
        path = tmp_path / "x.tsv"
        path.write_text(f"# metric_direction: {word}\na\tb\n1\t2\n")
        assert read_direction(path) == expected


# ---- what ten real logs of the skill showed (docs/adapters.md). The rows below are made up; the
# ---- structure (columns, status words, several baselines, missing commits) is what the real logs had.

SEVEN = "# metric_direction: higher_is_better\niteration\tcommit\tmetric\tdelta\tguard\tstatus\tdescription\n"
NINE = "# metric_direction: lower_is_better\niteration\ttimestamp\tcommit\tmetric\tdelta\tguard\tguard-metric\tstatus\tdescription\n"


def log_only(tmp_path: Path, name: str, text: str, *extra: str) -> tuple[int, dict]:
    repo = tmp_path / "plain"  # not a git repository: only the log is read
    (repo / Path(name).parent).mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text)
    code = cli.main(["audit", "--repo", str(repo), *extra])
    return code, json.loads((repo / ".didithold" / "report.json").read_text())


def test_older_single_file_form_with_seven_columns(tmp_path):
    rows = [
        "0\tabc1234\t200.0\t0.0\t-\tbaseline\tinitial state",
        "1\t-\t150.0\t-50.0\t-\tdiscard\ta change that made it worse",
        "2\tdef5678\t480.0\t+280.0\t-\tkeep\ta change that helped",
        "3\t-\t470.0\t-10.0\t-\tkeep-candidate\tlooks good, to be confirmed",
        "4\t-\t455.0\t-25.0\t-\tverify\tthe final state measured again",
    ]
    code, rep = log_only(tmp_path, "autoresearch-results.tsv", SEVEN + "\n".join(rows) + "\n")
    led = rep["check1_ledger"]
    assert code == 0 and rep["claim"]["direction"] == "higher"
    assert (led["scored_tries"], led["kept"], led["discarded"], led["measurements"]) == (3, 1, 1, 1)
    assert rep["claim"]["claimed_gain"] == pytest.approx(280.0)
    assert any("measure a state without changing it" in n and "row 4 (455)" in n for n in led["notes"])
    assert any("marked keep-candidate" in n for n in led["notes"])
    assert led["verdict"] == "could not tell"  # only the log was read


def test_several_baselines_split_the_log_into_segments(tmp_path):
    rows = [
        "0\t10:00\tabc1234\t30.0\t0.0\tpass\t-\tbaseline\tfirst device",
        "1\t10:05\t-\t25.0\t-5.0\tpass\t-\tkeep\ta change",
        "2\t10:10\t-\t26.0\t-\tpass\t-\tno-op\tmeasurement only",
        "3\t10:20\t-\t50.0\t-\tpass\t-\tbaseline\ta different device: scores are on another scale",
        "4\t10:25\t-\t40.0\t-\tpass\t-\tdiscard\ttry a",
        "5\t10:30\t-\t45.0\t-\tpass\t-\tdiscard\ttry b",
        "6\t10:35\t-\t20.0\t-30.0\tpass\t-\tkeep\ttry c",
        "7\t10:40\tuncommitted\tNA\tNA\t-\t-\tinterrupted\tstopped half way",
        "8\t10:50\t-\t-\t0.0\t-\t-\tbaseline\ta baseline that was never scored",
    ]
    text = NINE + "\n".join(rows) + "\n"
    code, rep = log_only(tmp_path, "autoresearch/loop-261201-1000/results.tsv", text)
    led = rep["check1_ledger"]
    assert code == 0 and rep["claim"]["direction"] == "lower"
    assert led["segment"] == 1 and len(led["segments"]) == 3  # the largest segment, not the first or the unscored last
    assert (led["scored_tries"], led["kept"], led["discarded"], led["crashed"]) == (3, 1, 2, 1)
    assert rep["claim"]["baseline_score"] == 50.0 and rep["claim"]["claimed_gain"] == pytest.approx(30.0)
    assert led["scored_tries_in_all_segments"] == 4
    assert any("3 baseline rows" in n and "segment 1 (rows 3 to 7)" in n for n in led["notes"])
    # the first segment on request: one try, one measurement
    code, rep = log_only(tmp_path, "autoresearch/loop-261201-1000/results.tsv", text, "--segment", "0")
    led = rep["check1_ledger"]
    assert (led["segment"], led["scored_tries"], led["kept"], led["measurements"]) == (0, 1, 1, 1)
    assert rep["claim"]["claimed_gain"] == pytest.approx(5.0)
    assert cli.main(["audit", "--repo", str(tmp_path / "plain"), "--segment", "7"]) == 2


def test_an_unknown_status_word_is_named(tmp_path):
    rows = ["0\tabc1234\t10\t0.0\t-\tbaseline\tstart", "1\t-\t12\t+2\t-\tpromising\tsomething new", "2\t-\t13\t+3\t-\tkeep\tkept"]
    _, rep = log_only(tmp_path, "autoresearch-results.tsv", SEVEN + "\n".join(rows) + "\n")
    led = rep["check1_ledger"]
    assert led["scored_tries"] == 2 and led["kept"] == 1
    assert any("does not know: promising" in n for n in led["notes"])


def test_logs_of_the_skills_other_commands_are_not_picked_up(tmp_path):
    repo = tmp_path / "plain"
    (repo / "autoresearch" / "regression-260821-2225").mkdir(parents=True)
    (repo / "autoresearch" / "regression-260821-2225" / "regression-results.tsv").write_text(
        "# metric_direction: higher_is_better (subscore)\niteration\ttimestamp\tdimension\tsubscore\tstatus\n1\tx\tfunctional\t100\tpass\n"
    )
    assert cli.main(["audit", "--repo", str(repo)]) == 2  # no loop log here
