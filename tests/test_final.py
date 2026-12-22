"""Known-answer tests for check 5, the final test used once (docs/SPEC.md section 9).

The synthetic script gives each variant a true quality, a fit to the validation items that is
absent on other data, and run noise. So the right answer for each part of the split is known.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from didithold import cli
from didithold.ledger import Ledger, Try
from didithold.report import build_report
from didithold.rerun import load_runs
from didithold.simulate import make_loop_repo

PY = sys.executable
RUN = ["--command", f"{PY} train.py", "--score-pattern", r"^val_bpb:\s*([0-9.]+)", "--yes", "--seeds-from", "1"]
FINAL = [*RUN, "--final-command", f"{PY} train.py --final", "--final-pattern", r"^final_bpb:\s*([0-9.]+)"]


def report(repo: Path) -> dict:
    return json.loads((repo / ".didithold" / "report.json").read_text())


def seal(repo: Path, *extra: str) -> int:
    return cli.main(["seal", "--repo", str(repo), "--what", "data the loop never saw", *extra])


def parts(rep: dict) -> tuple[float, float, float, float]:
    c4, c5 = rep["check4_winner"], rep["check5_final"]
    return rep["claim"]["claimed_gain"], c4["seed_luck"], c5["fitted_to_validation"]["size"], c5["final_gain"]["gain"]


def test_final_needs_a_seal_and_a_pattern(tmp_path):
    loop = make_loop_repo(tmp_path / "loop", [0.0, 0.05, 0.0], sigma=0.004)
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL]) == 3  # no seal
    assert seal(loop.repo) == 0
    assert cli.main(["final", "--repo", str(loop.repo), *RUN]) == 2  # no final pattern
    assert seal(loop.repo) == 3  # a seal is never overwritten
    assert not (loop.repo / ".didithold" / "runs.jsonl").exists()


def test_planted_gain_survives_and_the_three_parts_add_up(tmp_path):
    deltas = [0.0, 0.0, 0.05] + [0.0] * 17
    loop = make_loop_repo(tmp_path / "planted", deltas, sigma=0.004, tau=0.006)
    assert seal(loop.repo) == 0
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL]) == 0
    rep = report(loop.repo)
    c5 = rep["check5_final"]
    assert c5["verdict"] == "holds" and c5["uses"] == 1
    assert c5["seal"]["sealed_after_run"] is True
    assert c5["final_gain"]["low"] <= loop.true_gain <= c5["final_gain"]["high"]
    assert loop.true_gain == pytest.approx(0.05)
    claimed, luck, fitted, survives = parts(rep)
    assert luck + fitted + survives == pytest.approx(claimed, abs=1e-9)
    # the fit to the validation set is known exactly for the synthetic winner
    assert c5["fitted_to_validation"]["low"] <= loop.winner_val_fit <= c5["fitted_to_validation"]["high"]
    runs = load_runs(loop.repo / ".didithold" / "runs.jsonl")
    assert len(runs) == 20 and all(r.final_score is not None and r.batch.endswith("-final") for r in runs)
    text = (loop.repo / ".didithold" / "report.md").read_text()
    assert "| Fitted to the validation set (gone on unseen data) |" in text and "**Final test:**" in text


def test_only_run_noise_shows_as_seed_luck(tmp_path):
    """Nothing truly helps and there is no fit to the validation set: the claim is seed luck."""
    loop = make_loop_repo(tmp_path / "noise", [0.0] * 40, sigma=0.01)
    assert seal(loop.repo) == 0
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL]) == 0
    rep = report(loop.repo)
    c5 = rep["check5_final"]
    claimed, luck, fitted, survives = parts(rep)
    assert claimed > 0.01 and c5["verdict"] == "could not tell"
    assert c5["final_gain"]["low"] <= 0.0 <= c5["final_gain"]["high"]
    assert c5["fitted_to_validation"]["low"] <= 0.0 <= c5["fitted_to_validation"]["high"]
    assert luck > 0.5 * claimed


def test_only_validation_fit_shows_as_fitted(tmp_path):
    """Nothing truly helps and run noise is tiny: the claim is a fit to the validation items."""
    loop = make_loop_repo(tmp_path / "fit", [0.0] * 40, sigma=0.0002, tau=0.01)
    assert seal(loop.repo) == 0
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL]) == 0
    rep = report(loop.repo)
    c5 = rep["check5_final"]
    claimed, luck, fitted, survives = parts(rep)
    assert loop.true_gain == 0.0 and loop.winner_val_fit > 0.01
    assert fitted == pytest.approx(loop.winner_val_fit, abs=0.0005)
    assert fitted > 0.9 * claimed and abs(luck) < 0.1 * claimed
    assert c5["final_gain"]["low"] <= 0.0 <= c5["final_gain"]["high"]
    assert c5["verdict"] == "could not tell"
    # the rerun alone would have confirmed a gain: same validation set. (In part: the claim also holds some seed luck.)
    assert rep["check4_winner"]["verdict"] in ("holds", "holds in part")


def test_the_final_set_is_used_once(tmp_path):
    loop = make_loop_repo(tmp_path / "once", [0.0, 0.05, 0.0], sigma=0.004)
    assert seal(loop.repo) == 0
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL, "--runs", "3"]) == 0
    runs_file = loop.repo / ".didithold" / "runs.jsonl"
    before = runs_file.read_text()
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL, "--runs", "3"]) == 3  # refused
    assert runs_file.read_text() == before  # and nothing was run
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL, "--runs", "3", "--again"]) == 1
    c5 = report(loop.repo)["check5_final"]
    # review finding 12: a broken procedure is "not valid"; it is not evidence that the gain is absent
    assert c5["uses"] == 2 and c5["verdict"] == "not valid" and "used 2 times" in c5["words"]
    assert "says nothing about the gain either way" in c5["words"]


def test_a_mention_of_the_final_set_in_the_runs_code_is_named(tmp_path):
    loop = make_loop_repo(tmp_path / "mention", [0.0, 0.05, 0.0], sigma=0.004)
    with (loop.repo / "train.py").open("a") as fh:
        fh.write('# peek = load_split("final")\n')
    subprocess.run(
        ["git", "-C", str(loop.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qam", "a try that names the final split"],
        check=True,
    )
    assert seal(loop.repo, "--token", 'load_split("final")') == 0
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL, "--runs", "3"]) == 0
    c5 = report(loop.repo)["check5_final"]
    assert len(c5["mentions"]) == 1 and c5["mentions"][0]["subject"] == "a try that names the final split"
    assert "mentions the final set" in c5["words"]


def test_a_changed_sealed_file_is_refused(tmp_path):
    loop = make_loop_repo(tmp_path / "file", [0.0, 0.05, 0.0], sigma=0.004)
    data = tmp_path / "final_data.bin"
    data.write_bytes(b"held back")
    assert seal(loop.repo, "--file", str(data)) == 0
    data.write_bytes(b"held back, then edited")
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL, "--runs", "3"]) == 3


def test_identical_validation_minus_final_gap_is_reported_exactly():
    # every run shows the same gap between the two sets: the fitted part is exact, not an error
    tries = [Try(0, "baseline", 1.00, None), Try(1, "kept", 0.90, "abc1234")]
    seal_info = {"description": "x", "uses": [{"at": "now"}], "sealed_after_run": True}
    final = {
        "seal": seal_info,
        "winner_val": [0.91, 0.93, 0.92],
        "winner": [0.95, 0.97, 0.96],  # always 0.04 worse on the final set
        "baseline_val": [1.00, 1.02, 1.01],
        "baseline": [1.00, 1.02, 1.01],
    }
    rep = build_report(
        Ledger(tries, "loss", "lower"), baseline_runs=final["baseline_val"], winner_runs=final["winner_val"], final=final
    )
    c5 = rep["check5_final"]
    assert c5["fitted_to_validation"]["size"] == pytest.approx(0.04)
    assert c5["final_gain"]["gain"] == pytest.approx(0.05)
    assert rep["check4_winner"]["seed_luck"] + 0.04 + 0.05 == pytest.approx(0.10)


def test_an_easier_final_set_is_not_called_fitting():
    """The limit found on the CPU demo: the final set was easier, so absolute sizes were not comparable."""
    tries = [Try(0, "baseline", 0.160, None), Try(1, "kept", 0.070, "abc1234")]
    final = {
        "seal": {"description": "held-back images", "uses": [{"at": "now"}], "sealed_after_run": True},
        # the winner halves the loss on both sets; the final set is simply easier for every model
        "baseline_val": [0.160, 0.166, 0.158, 0.164],
        "baseline": [0.120, 0.124, 0.118, 0.122],
        "winner_val": [0.080, 0.083, 0.079, 0.082],
        "winner": [0.060, 0.062, 0.059, 0.061],
    }
    rep = build_report(
        Ledger(tries, "val_loss", "lower"), baseline_runs=final["baseline_val"], winner_runs=final["winner_val"], final=final
    )
    c5 = rep["check5_final"]
    assert c5["sets_differ"] is True
    assert c5["relative"]["rerun_validation"] == pytest.approx(0.5, abs=0.01)
    assert c5["relative"]["final"] == pytest.approx(0.5, abs=0.01)
    assert c5["relative"]["claimed"] == pytest.approx(0.09 / 0.16)
    assert "not equally hard" in c5["words"] and "50%" in c5["words"]
    from didithold.report import render_markdown

    text = render_markdown(rep)
    assert "Difference between the two sets (not only fitting" in text
    assert "Fitted to the validation set (gone on unseen data)" not in text
    assert "| On the final set (fresh seeds) | 50% |" in text


def test_equally_hard_sets_keep_the_plain_label(tmp_path):
    loop = make_loop_repo(tmp_path / "same", [0.0, 0.0, 0.05] + [0.0] * 7, sigma=0.004, tau=0.006)
    assert seal(loop.repo) == 0
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL]) == 0
    rep = report(loop.repo)
    assert rep["check5_final"]["sets_differ"] is False  # the synthetic baseline scores the same on both
    assert "Fitted to the validation set (gone on unseen data)" in (loop.repo / ".didithold" / "report.md").read_text()


# ---- per-item scores: the interval also covers the chance choice of items --------------------


def test_final_with_item_scores_widens_the_interval_and_says_so(tmp_path):
    deltas = [0.0, 0.0, 0.05] + [0.0] * 7
    loop = make_loop_repo(tmp_path / "items", deltas, sigma=0.004, tau=0.006)
    assert seal(loop.repo) == 0
    assert cli.main(["final", "--repo", str(loop.repo), *FINAL]) == 0
    rep = report(loop.repo)
    c5 = rep["check5_final"]
    per = c5["per_item"]
    assert per["n_items"] == 200 and per["se_items"] > 0
    assert per["se_total"] == pytest.approx((per["se_runs"] ** 2 + per["se_items"] ** 2) ** 0.5)
    assert c5["final_gain"]["se"] == pytest.approx(per["se_total"])
    assert "also covers the chance choice of the 200 items" in c5["words"]
    assert any("run-to-run noise and the chance choice of items" in x for x in rep["limits"])
    claimed, luck, fitted, survives = parts(rep)
    assert luck + fitted + survives == pytest.approx(claimed, abs=1e-9)  # the gain itself is the reported one
    runs = load_runs(loop.repo / ".didithold" / "runs.jsonl")
    assert all(r.final_items and len(r.final_items) == 200 for r in runs)
    # each run's items average to its reported final score
    assert all(abs(sum(r.final_items) / 200 - r.final_score) < 1e-5 for r in runs)


def test_item_scores_that_do_not_match_the_reported_score_are_not_used():
    tries = [Try(0, "baseline", 1.00, None), Try(1, "kept", 0.90, "abc1234")]
    final = {
        "seal": {"description": "x", "uses": [{"at": "now"}], "sealed_after_run": True},
        "winner_val": [0.91, 0.93, 0.92],
        "winner": [0.95, 0.97, 0.96],
        "baseline_val": [1.00, 1.02, 1.01],
        "baseline": [1.00, 1.03, 1.01],
        "winner_items": [[0.5, 0.6], [0.5, 0.6], [0.5, 0.6]],  # nothing like 0.95
        "baseline_items": [[1.0, 1.0], [1.03, 1.03], [1.01, 1.01]],
    }
    rep = build_report(
        Ledger(tries, "loss", "lower"), baseline_runs=final["baseline_val"], winner_runs=final["winner_val"], final=final
    )
    c5 = rep["check5_final"]
    assert "per_item" not in c5 and "were not used" in c5["words"]


def test_item_gain_by_hand():
    from didithold import stats

    # two reruns each, three items; winner better by 1, 2 and 3 on the items
    w = [[11.0, 12.0, 13.0], [11.2, 12.2, 13.2]]
    b = [[10.0, 10.0, 10.0], [10.2, 10.2, 10.2]]
    est, per = stats.item_gain(w, b)
    assert est.gain == pytest.approx(2.0)
    assert per["se_items"] == pytest.approx(1.0 / 3**0.5)  # sd of (1, 2, 3) is 1, over sqrt(3) items
    runs = stats.welch_gain([12.0, 12.2], [10.0, 10.2])
    assert per["se_runs"] == pytest.approx(runs.se)
    assert est.se == pytest.approx((runs.se**2 + 1.0 / 3) ** 0.5)
    with pytest.raises(ValueError):
        stats.item_gain([[1.0, 2.0]], [[1.0, 2.0], [1.0, 2.0]])


@pytest.mark.slow
def test_item_interval_covers_the_gain_on_all_data_like_it():
    """Known answer: items are drawn from a population in which the winner is better by 1.0 on average,
    by more on some items and less on others. With few items, an interval built from the runs alone
    misses that 1.0 far too often; with the item term it does not."""
    import numpy as np

    from didithold import stats

    rng = np.random.default_rng(31)
    sets, k, n_items, true_gain = 3000, 10, 60, 1.0
    with_items = runs_only = 0
    for _ in range(sets):
        suits = rng.normal(true_gain, 4.0, n_items)  # how much better the winner is on each item
        difficulty = rng.normal(0.0, 3.0, n_items)
        seed_w, seed_b = rng.normal(0, 0.5, (k, 1)), rng.normal(0, 0.5, (k, 1))  # a seed moves every item together
        w = difficulty + suits + seed_w + rng.normal(0, 1.0, (k, n_items))
        b = difficulty + seed_b + rng.normal(0, 1.0, (k, n_items))
        est, _ = stats.item_gain(w, b)
        with_items += est.low <= true_gain <= est.high
        plain = stats.welch_gain(w.mean(axis=1), b.mean(axis=1))
        runs_only += plain.low <= true_gain <= plain.high
    assert 0.93 <= with_items / sets <= 0.98
    assert runs_only / sets < 0.75  # the limit that per-item scores remove
