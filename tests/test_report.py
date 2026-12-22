"""The report on reruns with rare bad runs (the limit found in the CPU demo, docs/methods/replicate.md)."""

from __future__ import annotations

import numpy as np
import pytest

from didithold import stats
from didithold.ledger import Ledger, Try
from didithold.report import build_badge, build_report, exit_code, render_markdown


def ledger(baseline: float, winner: float) -> Ledger:
    tries = [Try(0, "baseline", baseline, None), Try(1, "kept", winner, "abc1234"), Try(2, "discarded", baseline, "def5678")]
    return Ledger(tries, "val_loss", "lower")


def test_an_unsteady_winner_is_called_out():
    # nine good reruns and one very bad one
    base = [0.160, 0.165, 0.158, 0.171, 0.163, 0.166, 0.159, 0.168, 0.162, 0.164]
    win = [0.076, 0.083, 0.071, 0.077, 0.079, 0.074, 0.081, 0.078, 0.075, 0.620]
    rep = build_report(ledger(0.156, 0.063), baseline_runs=base, winner_runs=win)
    c4 = rep["check4_winner"]
    assert c4["reruns"]["winner"]["worst"] == 0.620 and c4["reruns"]["winner"]["median"] == pytest.approx(0.0775)
    assert c4["median_gain"] == pytest.approx(0.1635 - 0.0775)
    notes = " ".join(c4["rerun_notes"])
    assert "times wider than the baseline" in notes
    assert "worst rerun (0.62) is worse than the baseline's typical run" in notes
    assert "In a typical run (the medians)" in notes
    text = render_markdown(rep)
    assert "| Winner | 10 |" in text and "0.62" in text
    assert any("35% of the time" in x for x in rep["limits"])  # 0.9 ** 10


def test_a_steady_winner_gets_no_such_notes():
    rng = np.random.default_rng(4)
    base = list(0.16 + 0.004 * rng.standard_normal(10))
    win = list(0.08 + 0.004 * rng.standard_normal(10))
    rep = build_report(ledger(0.156, 0.075), baseline_runs=base, winner_runs=win)
    assert rep["check4_winner"]["rerun_notes"] == []
    assert rep["check4_winner"]["verdict"] == "holds"


def test_higher_is_better_orders_best_first():
    tries = [Try(0, "baseline", 0.70, None), Try(1, "kept", 0.80, "abc1234")]
    rep = build_report(Ledger(tries, "accuracy", "higher"), baseline_runs=[0.69, 0.71, 0.70], winner_runs=[0.78, 0.75, 0.81])
    s = rep["check4_winner"]["reruns"]["winner"]
    assert s["scores_best_first"] == [0.81, 0.78, 0.75] and s["best"] == 0.81 and s["worst"] == 0.75
    assert rep["check4_winner"]["median_gain"] == pytest.approx(0.08)


@pytest.mark.slow
def test_rare_bad_runs_make_the_interval_too_narrow():
    """Documents a limit; it is not expected to reach 95%.

    The winner fails one run in ten (ten noise units worse). Its true average gain over a steady
    baseline is 1.0. The 95% interval misses that value far more than 5% of the time, and more
    reruns do not fix it steadily: measured 85% with 5 reruns, 80% with 10, 92% with 30.
    (With 5 reruns the interval is wide enough to reach the true value even when no bad run was
    seen; with 10 it is narrower and misses.)
    """
    rng = np.random.default_rng(12)
    true_gain, sets = 1.0, 4000

    def coverage(k: int) -> float:
        hits = 0
        for _ in range(sets):
            bad = rng.random(k) < 0.1
            winner = 2.0 + rng.standard_normal(k) - 10.0 * bad  # average 2.0 - 1.0 = 1.0 above the baseline
            est = stats.welch_gain(winner, rng.standard_normal(k))
            hits += est.low <= true_gain <= est.high
        return hits / sets

    c5, c10, c30 = coverage(5), coverage(10), coverage(30)
    assert max(c5, c10, c30) < 0.95
    assert 0.80 <= c5 <= 0.90 and 0.75 <= c10 <= 0.85 and 0.88 <= c30 < 0.95, (c5, c10, c30)


# ---- findings 1, 2, 3 and 8 of the independent review, at the level of the report ------------


def steps_ledger(steps: list[float], start: float = 100.0) -> Ledger:
    """Higher is better: the baseline, then one kept try per step."""
    tries, score = [Try(0, "baseline", start, None)], start
    for i, step in enumerate(steps, start=1):
        score += step
        tries.append(Try(i, "kept", score, f"c{i:06d}"))
    return Ledger(tries, "score", "higher")


BASELINE_RERUNS = [99.0, 100.5, 101.0, 100.0, 99.5, 98.5, 101.5, 100.0, 99.0, 101.0]  # sd about 1


def test_twenty_small_steps_do_not_make_check_3_hold():
    """Finding 1: twenty kept steps of half the noise each add up to ten times the noise. The total is
    large and every single decision was blind, so check 3 must not say 'holds'."""
    s = float(np.std(BASELINE_RERUNS, ddof=1))
    rep = build_report(steps_ledger([0.5 * s] * 20), baseline_runs=BASELINE_RERUNS)
    c3 = rep["check3_noise"]
    assert rep["claim"]["claimed_gain"] == pytest.approx(10 * s)
    assert c3["verdict"] == "could not tell"
    assert c3["kept_steps_inside_noise"] == 20 and c3["share_of_gain_in_small_steps"] == pytest.approx(1.0)
    assert "More than half of the claim was collected in steps the loop could not tell from noise" in c3["words"]
    # the same total in one step that a comparison can see: holds
    rep = build_report(steps_ledger([10 * s]), baseline_runs=BASELINE_RERUNS)
    assert rep["check3_noise"]["verdict"] == "holds" and rep["check3_noise"]["share_of_gain_in_small_steps"] == 0.0
    # a mix: one visible step carrying 60% of the claim, small steps the rest
    rep = build_report(steps_ledger([6 * s] + [0.5 * s] * 8), baseline_runs=BASELINE_RERUNS)
    assert rep["check3_noise"]["verdict"] == "holds"
    assert rep["check3_noise"]["share_of_gain_in_small_steps"] == pytest.approx(0.4)


def test_noise_interval_sentence_states_its_condition():
    rep = build_report(steps_ledger([5.0]), baseline_runs=BASELINE_RERUNS)
    assert "if the noise is normal, the true value is between" in rep["check3_noise"]["words"]
    assert any("if the noise is normal" in x and "too narrow" in x for x in rep["limits"])


def test_luck_benchmark_uses_the_noisier_of_baseline_and_winner():
    """Finding 2: the winner here is far noisier than the baseline on its good side."""
    led = steps_ledger([8.0])
    quiet = build_report(led, baseline_runs=BASELINE_RERUNS, winner_runs=[108.2, 107.5, 108.9, 107.9, 108.4, 107.8, 108.6, 108.0, 107.7, 108.3])
    noisy = build_report(led, baseline_runs=BASELINE_RERUNS, winner_runs=[108.0, 103.0, 118.0, 107.0, 113.0, 104.0, 116.0, 109.0, 102.0, 111.0])
    assert quiet["check4_winner"]["luck_noise_source"] == "the baseline's"
    c4 = noisy["check4_winner"]
    assert c4["luck_noise_source"] == "the winner's, on its good side"
    assert c4["luck_noise_used"] == c4["luck_noise_winner_good_side"] > c4["luck_noise_baseline"]
    assert c4["luck_p_value"] > quiet["check4_winner"]["luck_p_value"]
    assert "This assumes normal noise, the same for every try" in c4["words"]


def test_lower_bound_without_reruns_is_a_bound_and_goes_away_with_them():
    """Finding 3: no 'cautious lower figure'; a real bound when there are no reruns of the winner."""
    led = steps_ledger([8.0] + [0.1] * 9)
    only_noise = build_report(led, known_noise=1.0, known_noise_dof=9)
    c4 = only_noise["check4_winner"]
    assert "cautious_lower_figure" not in c4
    assert c4["luck_lower_bound"] == pytest.approx(8.9 - stats.luck_critical_ratio(10, 9), abs=1e-9)
    assert "at least" in c4["words"] and c4["verdict"] == "could not tell"  # still no verdict from the benchmark alone
    weak = build_report(steps_ledger([1.0] + [0.1] * 9), known_noise=1.0, known_noise_dof=9)["check4_winner"]
    assert weak["luck_lower_bound"] < 0 and "at least" not in weak["words"]  # not clamped; not advertised
    with_reruns = build_report(led, baseline_runs=BASELINE_RERUNS, winner_runs=[108.2, 107.5, 108.9, 107.9, 108.4])
    assert "luck_lower_bound" not in with_reruns["check4_winner"]  # the rerun's own bound is the one to read


def test_a_stated_noise_from_one_pair_widens_the_step_threshold():
    """Finding 6 on the --noise path: with one degree of freedom the multiplier is 8.93, not 2.33."""
    exact = build_report(steps_ledger([3.0, 5.0, 12.0]), known_noise=1.0)["check3_noise"]
    one_pair = build_report(steps_ledger([3.0, 5.0, 12.0]), known_noise=1.0, known_noise_dof=1)["check3_noise"]
    assert exact["see_step"] == pytest.approx(2.326, abs=0.001) and exact["kept_steps_inside_noise"] == 0
    assert one_pair["see_step"] == pytest.approx(8.929, abs=0.001) and one_pair["kept_steps_inside_noise"] == 2
    assert "resting on 2 runs" in one_pair["words"] and "taken as exact" in exact["words"]


# ---- the owner's wording decisions on review findings 4 and 12 (2 Dec 2026) ---------------------


def test_holds_in_part_when_the_claim_is_above_the_whole_interval():
    """Finding 4: something came back, but clearly less than was claimed. That is not plain 'holds'."""
    led = steps_ledger([10.0])  # claims a gain of 10
    base = [99.0, 100.5, 101.0, 100.0, 99.5, 98.5, 101.5, 100.0, 99.0, 101.0]
    part = build_report(led, baseline_runs=base, winner_runs=[x + 6.0 for x in base[::-1]])  # about 6 came back
    c4 = part["check4_winner"]
    assert c4["verdict"] == "holds in part"
    assert c4["replicated"]["lower_bound"] > 0 and c4["replicated"]["high"] < 10.0
    assert "The claim itself is above the whole interval: part of it did not come back" in c4["words"]
    assert exit_code(part) == 0
    assert build_badge(part)["message"] == "60% held on 10 reruns | 1+ tries"
    full = build_report(led, baseline_runs=base, winner_runs=[x + 9.8 for x in base[::-1]])  # the claim is inside the interval
    assert full["check4_winner"]["verdict"] == "holds"
    assert "part of it did not come back" not in full["check4_winner"]["words"]
    text = render_markdown(part)
    assert "| 4. Winner adjusted for the search | holds in part |" in text


def test_the_demo_100_reruns_would_read_holds_in_part():
    """The case the review pointed at: 65% came back over 100 reruns, interval 50% to 79% of the claim."""
    import json
    from pathlib import Path

    path = Path(__file__).parent.parent / "docs" / "demo" / "cpu_loop" / "runs_100_reruns.jsonl"
    runs = [json.loads(line) for line in path.read_text().splitlines()]
    tries = [Try(0, "baseline", 0.155660, None), Try(1, "kept", 0.063262, "dd4e1fe")]
    rep = build_report(
        Ledger(tries, "val_loss", "lower"),
        baseline_runs=[r["score"] for r in runs if r["role"] == "baseline"],
        winner_runs=[r["score"] for r in runs if r["role"] == "winner"],
    )
    c4 = rep["check4_winner"]
    assert c4["verdict"] == "holds in part"
    assert c4["share_held"] == pytest.approx(0.646, abs=0.001)
    assert build_badge(rep)["message"] == "65% held on 100 reruns | 1+ tries"
    # finding 2 on the same runs: with 100 reruns the winner's good side is the noisier, and it is used
    assert c4["luck_noise_source"] == "the winner's, on its good side"
    assert c4["luck_noise_used"] == pytest.approx(0.0104, abs=0.0002)


def test_not_valid_is_its_own_word_and_fails_the_run():
    """Finding 12: a broken rule is not evidence that the gain is absent."""
    led = steps_ledger([10.0])
    base = [99.0, 100.5, 101.0, 100.0, 99.5, 98.5, 101.5, 100.0, 99.0, 101.0]
    rep = build_report(led, baseline_runs=base, winner_runs=[x + 9.8 for x in base[::-1]], looks=3, planned_looks=2)
    c4 = rep["check4_winner"]
    assert c4["verdict"] == "not valid" and "says nothing about the gain either way" in c4["words"]
    assert exit_code(rep) == 1
    assert build_badge(rep)["message"] == "reruns looked at 3 times, 2 planned"
    assert "| 4. Winner adjusted for the search | not valid |" in render_markdown(rep)
    # a sealed file that changed: check 5 is not valid, and says nothing about the gain
    final = {
        "seal": {"description": "x", "uses": [{"at": "now"}], "sealed_after_run": False},
        "winner_val": [109.0, 110.0, 111.0],
        "winner": [108.0, 109.5, 110.5],
        "baseline_val": [99.0, 100.0, 101.0],
        "baseline": [99.5, 100.0, 100.5],
        "data_changed": True,
    }
    rep = build_report(led, baseline_runs=final["baseline_val"], winner_runs=final["winner_val"], final=final)
    assert rep["check5_final"]["verdict"] == "not valid" and "so the check is not valid" in rep["check5_final"]["words"]
    assert exit_code(rep) == 1


# ---- the low findings of the review (9, 11, 13, 14, 15), at the level of the report ----------------


def test_report_never_advises_fewer_reruns_than_the_command_takes():
    """Finding 9: the report could say 'about 2 reruns' while the command line refuses fewer than 3."""
    rep = build_report(steps_ledger([1000.0]), baseline_runs=BASELINE_RERUNS)  # a claim far above the noise
    assert rep["check3_noise"]["runs_needed_to_confirm_claim"] == 3


def test_interval_is_named_two_sided_and_a_one_sided_verdict_is_explained():
    """Finding 13: with a one-sided p between 0.025 and 0.05 the verdict holds and the 95% interval includes zero."""
    led = steps_ledger([2.0])
    base = [99.0, 100.5, 101.0, 100.0, 99.5, 98.5, 101.5, 100.0, 99.0, 101.0]
    for shift in [x / 100 for x in range(60, 140)]:
        rep = build_report(led, baseline_runs=base, winner_runs=[x + shift for x in base[::-1]])
        r = rep["check4_winner"]["replicated"]
        if r["lower_bound"] > 0 and r["low"] <= 0:
            break
    else:
        raise AssertionError("no case found between the one-sided and the two-sided level")
    c4 = rep["check4_winner"]
    assert 0.025 < r["p_value"] < 0.05 and c4["verdict"] in ("holds", "holds in part")
    assert "95% interval (two-sided):" in c4["words"]
    assert "one-sided test, which is why it can say the gain is there while this two-sided interval reaches zero" in c4["words"]
    clear = build_report(led, baseline_runs=base, winner_runs=[x + 5.0 for x in base[::-1]])["check4_winner"]
    assert "95% interval (two-sided):" in clear["words"] and "reaches zero" not in clear["words"]


def test_steps_inside_the_noise_are_not_called_luck():
    """Finding 14."""
    rep = build_report(steps_ledger([0.5] * 4), baseline_runs=BASELINE_RERUNS)
    assert "A step too small to see is not a step that was luck" in rep["check3_noise"]["words"]
    given = build_report(steps_ledger([0.5] * 4), known_noise=1.0)
    assert "A step too small to see is not a step that was luck" in given["check3_noise"]["words"]


def test_luck_figures_say_when_the_keep_rule_was_not_plain():
    """Finding 15: the formulas assume keep-if-better; the report says so when the log shows another rule."""
    plain = Ledger([Try(0, "baseline", 100.0, None), Try(1, "kept", 103.0, "a1"), Try(2, "discarded", 101.0, "a2")], "score", "higher")
    plain.check_log()
    assert "keep_rule_not_plain" not in build_report(plain, known_noise=1.0)["check4_winner"]
    odd = Ledger([Try(0, "baseline", 100.0, None), Try(1, "kept", 103.0, "a1"), Try(2, "discarded", 104.0, "a2")], "score", "higher")
    odd.check_log()  # a discarded try that scored better than the best kept one
    c4 = build_report(odd, known_noise=1.0)["check4_winner"]
    assert c4["keep_rule_not_plain"] is True
    assert "did not always keep exactly what scored better; the luck figures are computed as if it had" in c4["words"]


def test_expected_luck_in_the_report_uses_the_corrected_noise():
    """Finding 10, in the report: with 10 baseline reruns the expected luck is the plain figure over 0.9727."""
    rep = build_report(steps_ledger([8.0] + [0.1] * 9), baseline_runs=BASELINE_RERUNS)
    c4 = rep["check4_winner"]
    plain = stats.expected_luck(c4["luck_noise_used"], 10)
    assert c4["expected_luck"] == pytest.approx(plain / 0.9727, rel=1e-3)
