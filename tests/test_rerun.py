"""The rerun runner and the end-to-end path through the command line, on synthetic loops
with known answers (docs/SPEC.md sections 1.1, 7 and 8)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from didithold import cli
from didithold.rerun import RerunError, RunSpec, _patch_seed, choose_seeds, load_runs, rerun
from didithold.simulate import make_loop_repo, score_of

PY = sys.executable
RUN = ["--command", f"{PY} train.py", "--score-pattern", r"^val_bpb:\s*([0-9.]+)", "--yes", "--seeds-from", "1"]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def test_patch_seed_replaces_only_the_number():
    text = "torch.manual_seed(42)\ntorch.cuda.manual_seed(42)\nx = 42\n"
    out, n = _patch_seed(text, r"manual_seed\((\d+)\)", 1001)
    assert n == 2
    assert out == "torch.manual_seed(1001)\ntorch.cuda.manual_seed(1001)\nx = 42\n"
    with pytest.raises(RerunError):
        _patch_seed(text, r"manual_seed\(\d+\)", 7)


def test_choose_seeds_are_random_distinct_and_avoid_what_they_must():
    import random

    avoid = set(range(100_000, 999_990))  # leaves ten possible seeds
    got = choose_seeds(10, avoid | {None}, random.Random(3))
    assert sorted(got) == list(range(999_990, 1_000_000))
    assert choose_seeds(5, set(), random.Random(3)) == choose_seeds(5, set(), random.Random(3))  # repeatable on request
    assert choose_seeds(5, set()) != choose_seeds(5, set())  # and random otherwise
    assert len(set(choose_seeds(200, set()))) == 200


@pytest.fixture()
def planted(tmp_path: Path):
    """One real improvement of 0.05 among 11 tries; run noise 0.004."""
    deltas = [0.0, 0.0, 0.05, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    return make_loop_repo(tmp_path / "planted", deltas, sigma=0.004)


def test_reruns_leave_the_repository_alone(planted):
    repo = planted.repo
    before = (git(repo, "rev-parse", "HEAD"), git(repo, "status", "--porcelain"), (repo / "train.py").read_text())
    assert cli.main(["replicate", "--repo", str(repo), *RUN, "--seed-how", "patch", "--seed-file", "train.py", "--seed-pattern", r"SEED = (\d+)"]) == 0
    after = (git(repo, "rev-parse", "HEAD"), git(repo, "status", "--porcelain"), (repo / "train.py").read_text())
    assert before == after
    assert git(repo, "branch", "--show-current") == "main"
    assert len(git(repo, "worktree", "list").splitlines()) == 1  # temporary worktrees are gone


def test_replicate_finds_a_planted_gain(planted, capsys):
    repo = planted.repo
    code = cli.main(["replicate", "--repo", str(repo), *RUN])
    assert code == 0
    runs = load_runs(repo / ".didithold" / "runs.jsonl")
    assert [r.role for r in runs] == ["baseline", "winner"] * 10  # interleaved; 10 is the default
    # finding 7 of the review: the two variants never share a seed, and no seed is the loop's own
    base_seeds = {r.seed for r in runs if r.role == "baseline"}
    winner_seeds = {r.seed for r in runs if r.role == "winner"}
    assert len(base_seeds) == len(winner_seeds) == 10 and not base_seeds & winner_seeds
    assert 42 not in base_seeds | winner_seeds
    # every rerun score is exactly what the synthetic script gives for that seed
    # the winner is the last kept try: later tries can be kept by luck on top of the planted one
    winner_tag = int([row for row in planted.rows if row["status"] == "keep"][-1]["description"].split()[-1])
    assert winner_tag >= 3
    for r in runs:
        tag = 0 if r.role == "baseline" else winner_tag
        quality = 0.0 if r.role == "baseline" else planted.winner_quality
        assert r.score == score_of(quality, tag, 0.004, r.seed)
    rep = json.loads((repo / ".didithold" / "report.json").read_text())
    c4 = rep["check4_winner"]
    # the planted gain is 0.05; the loop claims more, because later tries were kept on luck. So the gain is
    # confirmed, and "in part" when the claim sits above the whole interval.
    assert c4["verdict"] in ("holds", "holds in part")
    assert (c4["verdict"] == "holds in part") == (c4["replicated"]["high"] < rep["claim"]["claimed_gain"])
    assert c4["replicated"]["low"] <= planted.true_gain <= c4["replicated"]["high"]
    assert planted.true_gain == pytest.approx(0.05)
    assert rep["check3_noise"]["noise"]["n_runs"] == 10
    assert rep["check1_ledger"]["verdict"] == "holds"
    out = capsys.readouterr().out
    assert "of the claimed gain came back when the same code was run again" in out and "Full report:" in out
    assert "At least" in (repo / ".didithold" / "report.md").read_text()


def test_null_loop_gain_does_not_come_back(tmp_path):
    """Nothing truly helps over 40 tries; the loop still 'finds' a gain. The rerun must not confirm it."""
    loop = make_loop_repo(tmp_path / "null", [0.0] * 40, sigma=0.01)
    rep_path = loop.repo / ".didithold" / "report.json"
    assert cli.main(["audit", "--repo", str(loop.repo)]) == 0
    rep = json.loads(rep_path.read_text())
    assert rep["claim"]["claimed_gain"] > 0.01  # luck produced a claim
    assert rep["check4_winner"]["verdict"] == "not checked"
    assert cli.main(["replicate", "--repo", str(loop.repo), *RUN]) == 0
    rep = json.loads(rep_path.read_text())
    c4 = rep["check4_winner"]
    assert loop.true_gain == 0.0
    assert c4["verdict"] == "could not tell"
    assert c4["replicated"]["low"] <= 0.0 <= c4["replicated"]["high"]
    assert c4["luck_p_value"] > 0.05  # the claim is inside what luck produces


def test_noise_then_report(planted):
    repo = planted.repo
    assert cli.main(["noise", "--repo", str(repo), *RUN, "--runs", "6"]) == 0
    rep = json.loads((repo / ".didithold" / "report.json").read_text())
    c3 = rep["check3_noise"]
    assert c3["noise"]["n_runs"] == 6 and c3["verdict"] == "holds"
    assert 0.001 < c3["noise"]["sd"] < 0.012  # true value 0.004, 6 runs
    assert rep["check4_winner"]["verdict"] == "could not tell"  # no reruns of the winner yet
    assert "replicated" not in rep["check4_winner"]
    assert c3["runs_needed_to_confirm_claim"] >= 2


def test_seed_method_that_changes_nothing_is_reported(planted):
    repo = planted.repo
    assert cli.main(["noise", "--repo", str(repo), *RUN, "--seed-how", "none"]) == 0
    rep = json.loads((repo / ".didithold" / "report.json").read_text())
    assert rep["check3_noise"]["verdict"] == "could not tell"
    assert "changes nothing" in rep["check3_noise"]["words"]


def test_a_broken_command_stops_after_the_trial_run(planted, capsys):
    """A mistyped command used to fail twenty times before anything was said."""
    repo = planted.repo
    code = cli.main(["replicate", "--repo", str(repo), "--command", f"{PY} trian.py", "--yes"])
    err = capsys.readouterr().err
    assert code == 4 and "the trial run failed, so no more runs were made" in err and "trian.py" in err
    assert not (repo / ".didithold" / "runs.jsonl").exists()


def test_a_batch_that_only_fails_stops_early_and_is_not_a_look(planted, capsys):
    """Without the trial: two failures of each version end the batch, and the corrected run is still look 1."""
    repo = planted.repo
    args = ["replicate", "--repo", str(repo), *RUN, "--runs", "5"]
    broken = [f"{PY} -c 'raise SystemExit(3)'" if a == f"{PY} train.py" else a for a in args]
    assert cli.main([*broken, "--no-trial"]) == 4
    assert "does not count as a look" in capsys.readouterr().err
    runs = load_runs(repo / ".didithold" / "runs.jsonl")
    assert len(runs) == 4 and all(r.score is None and r.returncode == 3 for r in runs)
    assert cli.main([*args, "--looks", "2"]) == 0  # and the plan for looking can still be made
    c4 = json.loads((repo / ".didithold" / "report.json").read_text())["check4_winner"]
    assert c4["looks"] == 1 and c4["planned_looks"] == 2 and c4["replicated"]["n_winner"] == 5


def test_timeout_and_missing_score(planted):
    spec = RunSpec(command=f"{PY} -c 'import time; time.sleep(5)'", score_pattern=r"(\d+)", timeout_seconds=0.3, seed_how="none")
    base = git(planted.repo, "rev-parse", "HEAD")
    recs = rerun(planted.repo, spec, [("baseline", base)], 1, batch="t")
    assert recs[0].score is None and "timed out" in recs[0].error
    spec = RunSpec(command=f"{PY} -c 'print(1)'", score_pattern=r"score: (\d+)", seed_how="none")
    recs = rerun(planted.repo, spec, [("baseline", base)], 1, batch="t")
    assert recs[0].score is None and "no score found" in recs[0].error


def test_refuses_without_yes_and_dry_run_runs_nothing(planted, monkeypatch):
    repo = planted.repo
    args = ["replicate", "--repo", str(repo), "--command", f"{PY} train.py", "--score-pattern", r"^val_bpb:\s*([0-9.]+)"]
    monkeypatch.setattr("sys.stdin", open("/dev/null"))
    assert cli.main(args) == 3
    assert cli.main(args + ["--dry-run"]) == 0
    assert not (repo / ".didithold" / "runs.jsonl").exists()


def test_usage_errors_are_exit_code_2(planted, tmp_path):
    assert cli.main(["replicate", "--repo", str(planted.repo), "--yes"]) == 2  # no run command
    assert cli.main(["noise", "--repo", str(planted.repo), *RUN, "--runs", "2"]) == 2
    assert cli.main(["audit", "--repo", str(tmp_path)]) == 2  # no log


def test_audit_with_a_stated_noise_value(tmp_path):
    """No reruns, but the user states the noise: the luck benchmark is shown and gives no verdict of its own."""
    loop = make_loop_repo(tmp_path / "null", [0.0] * 40, sigma=0.01)
    assert cli.main(["audit", "--repo", str(loop.repo), "--noise", "0.01"]) == 0
    rep = json.loads((loop.repo / ".didithold" / "report.json").read_text())
    c3, c4 = rep["check3_noise"], rep["check4_winner"]
    assert c3["verdict"] == "not checked" and c3["given_noise"] == 0.01
    assert c3["see_step"] == pytest.approx(0.02326, abs=1e-5)
    assert c4["verdict"] == "could not tell"
    assert c4["luck_p_value"] > 0.05 and "within what luck produces" in c4["words"]
    # a tiny stated noise makes the claim look large, and still gives no "holds"
    assert cli.main(["audit", "--repo", str(loop.repo), "--noise", "0.0001"]) == 0
    c4 = json.loads((loop.repo / ".didithold" / "report.json").read_text())["check4_winner"]
    assert c4["verdict"] == "could not tell" and "not a verdict" in c4["words"]
    # stating a larger number of tries raises the expected luck
    assert cli.main(["audit", "--repo", str(loop.repo), "--noise", "0.01", "--tries", "4000"]) == 0
    more = json.loads((loop.repo / ".didithold" / "report.json").read_text())["check4_winner"]
    assert more["tries"] == 4000 and more["expected_luck"] > rep["check4_winner"]["expected_luck"]


def test_report_shows_every_rerun_the_median_and_the_worst(planted, capsys):
    assert cli.main(["replicate", "--repo", str(planted.repo), *RUN, "--runs", "4", "--full"]) == 0
    rep = json.loads((planted.repo / ".didithold" / "report.json").read_text())
    c4 = rep["check4_winner"]
    for name in ("baseline", "winner"):
        s = c4["reruns"][name]
        raw = c4[f"{name}_rerun_scores"]
        assert s["runs"] == 4 and s["scores_best_first"] == sorted(raw)  # lower is better: best first
        assert s["best"] == min(raw) and s["worst"] == max(raw)
        assert s["median"] == pytest.approx(sorted(raw)[1] / 2 + sorted(raw)[2] / 2)
    assert c4["median_gain"] == pytest.approx(c4["reruns"]["baseline"]["median"] - c4["reruns"]["winner"]["median"])
    out = capsys.readouterr().out
    assert "| The reruns | Runs | Average | Median | Best | Worst |" in out
    assert "Winner reruns, best first:" in out and "In a typical run (the medians)" in out
    assert any("cannot see rare bad runs" in x and "66%" in x for x in rep["limits"])  # 0.9 ** 4


# ---- more than one look at the reruns (docs/methods/replicate.md) ---------------------------


def test_a_second_look_that_was_not_planned_is_not_valid(planted):
    repo = planted.repo
    assert cli.main(["replicate", "--repo", str(repo), *RUN, "--runs", "4"]) == 0
    first = json.loads((repo / ".didithold" / "report.json").read_text())["check4_winner"]
    assert first["verdict"] in ("holds", "holds in part") and first["looks"] == 1 and first["planned_looks"] == 1
    assert cli.main(["replicate", "--repo", str(repo), *RUN, "--runs", "4"]) == 1  # a broken rule fails the run
    second = json.loads((repo / ".didithold" / "report.json").read_text())["check4_winner"]
    assert second["looks"] == 2 and second["planned_looks"] == 1
    # "not valid", not "does not hold" or "could not tell": it says nothing about the gain either way
    assert second["verdict"] == "not valid" and "looked at 2 times and 1 look was planned" in second["words"]
    assert "says nothing about the gain either way" in second["words"]
    badge = json.loads((repo / ".didithold" / "badge.json").read_text())
    assert badge["message"] == "reruns looked at 2 times, 1 planned"
    assert second["replicated"]["n_winner"] == 8  # all reruns are pooled and shown
    runs = load_runs(repo / ".didithold" / "runs.jsonl")
    assert len({r.seed for r in runs}) == 16  # 4 runs of 2 variants, twice: no seed is used twice


def test_two_planned_looks_pool_the_reruns_and_halve_the_level(planted):
    repo = planted.repo
    assert cli.main(["replicate", "--repo", str(repo), *RUN, "--runs", "4", "--looks", "2"]) == 0
    one = json.loads((repo / ".didithold" / "report.json").read_text())
    assert one["check4_winner"]["look_alpha"] == 0.025 and one["check4_winner"]["looks"] == 1
    assert any("Look 1 of 2 planned" in x for x in one["limits"])
    # a different --looks later is ignored: the plan was fixed at the first run
    assert cli.main(["replicate", "--repo", str(repo), *RUN, "--runs", "4", "--looks", "9"]) == 0
    two = json.loads((repo / ".didithold" / "report.json").read_text())
    c4 = two["check4_winner"]
    assert (c4["looks"], c4["planned_looks"], c4["look_alpha"]) == (2, 2, 0.025)
    assert c4["replicated"]["n_winner"] == 8 and c4["verdict"] in ("holds", "holds in part")
    assert c4["replicated"]["alpha"] == 0.025
    assert any("Look 2 of 2 planned, on all 8 and 8 reruns" in x for x in two["limits"])
    assert "with 97.5% confidence" in c4["words"]  # the level the bound was computed at, not a flat 95%


@pytest.mark.slow
def test_planned_looks_keep_the_false_alarm_rate_and_unplanned_ones_do_not():
    """Nothing differs. Looking twice at 5% each is wrong more than 5% of the time; two planned looks at 2.5% are not."""
    import numpy as np

    from didithold import stats

    rng = np.random.default_rng(77)
    sets, k = 6000, 10
    naive = planned = 0
    for _ in range(sets):
        w, b = rng.standard_normal(2 * k), rng.standard_normal(2 * k)
        first, both = (w[:k], b[:k]), (w, b)
        naive += stats.welch_gain(*first).lower_bound > 0 or stats.welch_gain(*both).lower_bound > 0
        planned += stats.welch_gain(*first, alpha=0.025).lower_bound > 0 or stats.welch_gain(*both, alpha=0.025).lower_bound > 0
    assert naive / sets > 0.065  # measured about 8%
    assert planned / sets <= 0.05 + 3 * (0.05 * 0.95 / sets) ** 0.5


def test_seeds_differ_from_one_audit_to_the_next(planted):
    """Without --seeds-from the seeds are drawn at random, so a loop cannot know them in advance."""
    args = ["noise", "--repo", str(planted.repo), "--command", f"{PY} train.py", "--score-pattern", r"^val_bpb:\s*([0-9.]+)", "--yes", "--runs", "3"]
    assert cli.main(args) == 0
    first = {r.seed for r in load_runs(planted.repo / ".didithold" / "runs.jsonl")}
    assert cli.main(args) == 0
    both = {r.seed for r in load_runs(planted.repo / ".didithold" / "runs.jsonl")}
    assert len(first) == 3 and len(both) == 6 and all(100_000 <= s < 1_000_000 for s in both)


@pytest.mark.slow
def test_shared_seeds_would_break_the_stated_rate_and_separate_seeds_do_not():
    """Why each variant gets its own seeds. If the same seed moves both variants together or apart,
    a comparison that treats them as independent is wrong about its own error rate."""
    import math

    import numpy as np

    from didithold import stats

    rng = np.random.default_rng(99)
    sets, k = 8000, 10

    def false_holds(rho: float) -> float:
        common = rng.standard_normal((sets, k))
        own = math.sqrt(1 - abs(rho))
        w = math.copysign(math.sqrt(abs(rho)), rho) * common + own * rng.standard_normal((sets, k))
        b = math.sqrt(abs(rho)) * common + own * rng.standard_normal((sets, k))
        return float(np.mean([stats.welch_gain(x, y).lower_bound > 0 for x, y in zip(w, b)]))

    assert 0.06 <= false_holds(-0.3) <= 0.085  # shared seeds, scores moving apart: about 7%
    assert false_holds(0.6) <= 0.015  # shared seeds, scores moving together: far too cautious
    assert 0.04 <= false_holds(0.0) <= 0.06  # separate seeds: the stated 5%


def test_two_batches_in_the_same_second_are_two_looks(planted, monkeypatch):
    """Found by the first CI run on GitHub: batches were named to the second, so two quick
    replicate runs shared a name and the second, unplanned look was not counted."""
    from datetime import datetime as real_datetime

    class Frozen(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime(2026, 12, 22, 3, 12, 47, 123456, tzinfo=tz)

    monkeypatch.setattr(cli, "datetime", Frozen)
    repo = planted.repo
    assert cli.main(["replicate", "--repo", str(repo), *RUN, "--runs", "3"]) == 0
    assert cli.main(["replicate", "--repo", str(repo), *RUN, "--runs", "3"]) == 1
    batches = sorted({r.batch for r in load_runs(repo / ".didithold" / "runs.jsonl")})
    assert batches == ["20261222T031247.123456Z-replicate", "20261222T031247.123456Z.2-replicate"]
    c4 = json.loads((repo / ".didithold" / "report.json").read_text())["check4_winner"]
    assert c4["looks"] == 2 and c4["verdict"] == "not valid"
