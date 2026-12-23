"""The report card: plain words first, then the numbers, then the limits. docs/SPEC.md section 3.

The report never says a result is real or fake. Each check gets one of six verdicts.
"""

from __future__ import annotations

import textwrap
from typing import Sequence

from . import __version__, stats
from .final import counted_uses
from .ledger import BASELINE, DISCARDED, KEPT, MEASURED, Ledger

HOLDS, DOES_NOT_HOLD, COULD_NOT_TELL, NOT_CHECKED = "holds", "does not hold", "could not tell", "not checked"
HOLDS_IN_PART = "holds in part"  # more than zero came back, and the whole interval is below the claim
NOT_VALID = "not valid"  # the check's own rules were broken: it says nothing about the gain either way


def _fmt(x: float) -> str:
    """A number at a precision that suits its size."""
    if x == 0:
        return "0"
    ax = abs(x)
    if ax >= 100:
        return f"{x:.1f}"
    if ax >= 1:
        return f"{x:.4f}"
    return f"{x:.4g}"


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def _spread(raw_scores: Sequence[float], direction: str) -> dict:
    """One variant's reruns in the metric's own direction: every score, the middle one, the worst."""
    ordered = sorted(raw_scores, reverse=(direction == "higher"))  # best first
    n = len(ordered)
    mid = ordered[n // 2] if n % 2 else 0.5 * (ordered[n // 2 - 1] + ordered[n // 2])
    mean = sum(ordered) / n
    sd = (sum((x - mean) ** 2 for x in ordered) / (n - 1)) ** 0.5 if n > 1 else 0.0
    return {"runs": n, "average": mean, "median": mid, "best": ordered[0], "worst": ordered[-1], "sd": sd, "scores_best_first": ordered}


def _step_counts(ledger: Ledger, see_step: float) -> dict:
    """Kept steps smaller than one comparison can see, how much of the claim they carry, and discards
    that lost by less than that."""
    best = stats.orient(ledger.baseline.score, ledger.direction)  # type: ignore[arg-type]
    kept_small = kept_total = disc_close = disc_total = 0
    small_sum = all_sum = 0.0
    for t in ledger.tries:
        if t.status in (BASELINE, MEASURED) or t.score is None:
            continue
        value = stats.orient(t.score, ledger.direction)
        if t.status == KEPT:
            kept_total += 1
            step = value - best
            kept_small += int(step < see_step)
            if step > 0:
                all_sum += step
                if step < see_step:
                    small_sum += step
            best = max(best, value)
        elif t.status == DISCARDED:
            disc_total += 1
            disc_close += int((best - value) < see_step)
    return {
        "kept_steps": kept_total,
        "kept_steps_inside_noise": kept_small,
        "gain_in_small_steps": small_sum,
        "share_of_gain_in_small_steps": (small_sum / all_sum) if all_sum > 0 else 0.0,
        "discarded": disc_total,
        "discarded_inside_noise": disc_close,
    }


def _steps_words(counts: dict, see_step: float) -> str:
    return (
        f"A single keep-or-discard comparison can see a step of {_fmt(see_step)} or more. "
        f"{counts['kept_steps_inside_noise']} of {counts['kept_steps']} kept steps were smaller, and they carry "
        f"{_pct(counts['share_of_gain_in_small_steps'])} of the claimed gain. {counts['discarded_inside_noise']} of "
        f"{counts['discarded']} discarded tries lost by less than that. A step too small to see is not a step that "
        f"was luck: it is one the loop could not check with a single run."
    )


def build_report(ledger: Ledger, *, configured: bool = False, **inputs) -> dict:
    """The full report (see :func:`_build`), with the plain-language summary that opens it.

    ``configured``: the run settings are already on file, so the next command needs no setup first.
    """
    rep = _build(ledger, **inputs)
    rep["summary"] = plain_summary(rep, configured=configured)
    return rep


def _tries(n: int) -> str:
    return f"{n} scored {'try' if n == 1 else 'tries'}"


def _share_words(share: float) -> str:
    """A share of the claim as a person would say it."""
    if share >= 0.995:
        return "all"
    return f"about {_pct(share)}"


def plain_summary(rep: dict, *, configured: bool = False) -> dict:
    """The three sentences that open the report: the answer, how sure it is, and what to do next.

    ``next_command`` is a command to copy, or None when there is nothing useful to run.
    """
    c, c2, c4, c5 = rep["claim"], rep["check2_rules"], rep["check4_winner"], rep["check5_final"]
    out: dict = {"warning": None, "next_command": None}
    if c2["verdict"] == DOES_NOT_HOLD:
        out["warning"] = (
            "The files that define the test were changed during the run, so scores from before and after the change "
            "may not mean the same thing. Sort this out before trusting anything below."
        )
    elif rep["check1_ledger"]["verdict"] == DOES_NOT_HOLD:
        out["warning"] = "The log and the git history contradict each other. See the details below before trusting the rest."

    if c["claimed_gain"] <= 0:
        out.update(
            answer="The log claims no gain, so there is nothing to check.",
            sure=f"No kept try scored better than the baseline, over {_tries(c['tries'])}.",
            next="Nothing to do.",
        )
        return out

    if "replicated" not in c4:
        tries = _tries(c["tries"])
        noise = rep["check3_noise"].get("noise")
        out["answer"] = "Not known yet. The winning version has not been run again."
        if noise and c4.get("luck_p_value") is not None:
            size = "no bigger than" if c4["luck_p_value"] >= rep["alpha"] else "bigger than"
            out["sure"] = (
                f"The loop kept the best of {tries}, so part of its gain may be luck. The claimed gain is {size} what "
                f"luck alone would usually give, but only running the winner again can settle it."
            )
        else:
            out["sure"] = (
                f"The loop kept the best of {tries}, so part of its gain may be luck. The log alone cannot say how much."
            )
        if configured:
            out.update(next="Run the baseline and the winner again:", next_command="didithold replicate")
        else:
            out.update(next="Set up how to run your code again (once), then run `didithold replicate`:", next_command="didithold init")
        return out

    r = c4["replicated"]
    k = min(r["n_winner"], r["n_baseline"])
    likely = f"The likely range is {_pct(c4['share_low'])} to {_pct(c4['share_high'])} of the claimed gain (95% interval, {k} runs of each version)."
    verdict = c4["verdict"]
    if verdict == NOT_VALID:
        out.update(
            answer="No valid answer. These reruns were looked at more often than planned.",
            sure="Adding runs until the answer changes would find a gain sooner or later, even if there were none.",
            next="Keep the runs you have as information only. For the next loop, plan the looks first, for example with `--looks 2`.",
        )
        return out
    if verdict in (HOLDS, HOLDS_IN_PART):
        share = _share_words(c4["share_held"])
        out["answer"] = f"{share[0].upper()}{share[1:]} of the claimed gain came back when the same code was run again."
        out["sure"] = likely + (
            " The winner is less steady than the baseline, so look at its worst run."
            if c4.get("rerun_notes")
            else f" {k} runs can still miss a rare bad one."
        )
    elif verdict == DOES_NOT_HOLD:
        out["answer"] = "None of the claimed gain came back. Run again, the winner scored worse than the baseline."
        out["sure"] = likely
    else:
        out["answer"] = "These reruns could not tell whether any of the claimed gain comes back."
        out["sure"] = (
            f"The scores move too much from run to run. {k} runs of each version could only show a gain of about "
            f"{_fmt(c4['smallest_confirmable_gain'])} or more; the claim is {_fmt(c['claimed_gain'])}. This is not "
            f"evidence against the gain."
        )
        left = c4["planned_looks"] - c4["looks"]
        needed = _runs_needed(r["sd_winner"], c["claimed_gain"], c4["look_alpha"], r["sd_baseline"])
        if left > 0:
            out.update(next=f"You planned {c4['planned_looks']} looks and have {left} left. Add more runs:", next_command="didithold replicate")
        elif needed and needed > k:
            out["next"] = (
                f"A gain of this size needs about {needed} runs of each version. Set that number before you check "
                f"the next winner (`--runs {needed}`). Adding runs for this one now would not be a valid test."
            )
        else:
            out["next"] = "Adding runs for this winner now would not be a valid test. For the next one, plan more than one look first, with `--looks 2`."
        return out

    if "final_gain" in c5:
        final_words = {
            HOLDS: "The gain is also there on data the loop never saw.",
            DOES_NOT_HOLD: "On data the loop never saw, the winner is worse than the baseline.",
            COULD_NOT_TELL: "On data the loop never saw, the runs could not tell.",
            NOT_VALID: "The final test is not valid: its one-time rule was broken.",
        }[c5["verdict"]]
        out["answer"] += " " + final_words
        out["next"] = "Nothing more to run. The details and limits are below."
    elif verdict == DOES_NOT_HOLD:
        out["next"] = "Keep the baseline, or start the search again from it."
    else:
        out["next"] = (
            "If you kept back data the loop never saw, test the winner on it once. Start by naming that data:"
        )
        out["next_command"] = 'didithold seal --what "describe the held-back data"'
    return out


def _build(
    ledger: Ledger,
    *,
    alpha: float = 0.05,
    baseline_runs: Sequence[float] = (),
    winner_runs: Sequence[float] = (),
    known_noise: float | None = None,
    known_noise_dof: int | None = None,
    tries_override: int | None = None,
    seed_method: str | None = None,
    failed_runs: int = 0,
    title: str = "",
    rules: dict | None = None,
    final: dict | None = None,
    looks: int = 1,
    planned_looks: int = 1,
) -> dict:
    """Everything the report says, as a dictionary. Scores in ``*_runs`` are raw (not oriented)."""
    d = ledger.direction
    n = max(ledger.n_scored, tries_override or 0)
    gain = ledger.claimed_gain
    rep: dict = {
        "tool": "didithold",
        "version": __version__,
        "title": title,
        "alpha": alpha,
        "claim": {
            "metric": ledger.metric,
            "direction": d,
            "baseline_score": ledger.baseline.score,
            "winner_score": ledger.winner.score,
            "winner_commit": ledger.winner.commit,
            "claimed_gain": gain,
            "tries": n,
            "tries_counted": ledger.n_scored,
            "tries_stated_by_user": tries_override,
        },
        "check1_ledger": ledger.summary(),
        "check2_rules": rules
        or {"verdict": NOT_CHECKED, "words": "Git could not be read, or no files were named as defining the test (use --frozen)."},
        "check5_final": {"verdict": NOT_CHECKED, "words": "No final test was run (see `didithold seal` and `didithold final`)."},
        "limits": [
            "It counts only recorded tries. Tries the loop did not log make the luck larger than shown.",
        ],
    }

    # ---- check 3: can the test tell -------------------------------------------------
    b = [stats.orient(x, d) for x in baseline_runs]
    w = [stats.orient(x, d) for x in winner_runs]
    noise = None
    noise_dof: int | None = None
    c3: dict = {"verdict": NOT_CHECKED, "words": "No reruns of the baseline yet (run `didithold noise`)."}
    if len(b) >= 3:
        ns = stats.summarize_noise(b, alpha=alpha)
        if len(set(b)) == 1:  # every rerun identical (the spread can be 1e-17, not 0, in floating point)
            c3 = {
                "verdict": COULD_NOT_TELL,
                "words": f"All {ns.n_runs} reruns of the baseline gave the same score: the seed method "
                f"({seed_method or 'unknown'}) changes nothing. Choose another.",
            }
        else:
            noise, noise_dof = ns.sd, ns.dof
            counts = _step_counts(ledger, ns.see_step)
            # The question is whether the loop's own decisions could tell a step from noise, so the
            # verdict looks at the steps, not at their total.
            blind = counts["share_of_gain_in_small_steps"] > 0.5
            verdict = COULD_NOT_TELL if blind else HOLDS
            c3 = {
                "verdict": verdict,
                "noise": ns.to_dict(),
                "baseline_rerun_scores": list(baseline_runs),
                "seed_method": seed_method,
                **counts,
                "runs_needed_to_confirm_claim": _runs_needed(ns.sd, gain, alpha),
                "words": (
                    f"One run moves by about {_fmt(ns.sd)} ({ns.n_runs} reruns of the baseline; if the noise is "
                    f"normal, the true value is between {_fmt(ns.sd_low)} and {_fmt(ns.sd_high)} with 95% confidence). "
                    + _steps_words(counts, ns.see_step)
                    + (
                        " More than half of the claim was collected in steps the loop could not tell from noise."
                        if blind
                        else ""
                    )
                ),
            }
            rep["limits"].append(
                f"{ns.n_runs} reruns give a rough noise value: if the noise is normal, the true noise is between "
                f"{_fmt(ns.sd_low)} and {_fmt(ns.sd_high)} with 95% confidence. With heavy tails or rare bad runs "
                f"that interval is too narrow."
            )
    elif known_noise is not None:
        noise, noise_dof = known_noise, known_noise_dof
        see_step = stats.see_step(known_noise, alpha, known_noise_dof)
        counts = _step_counts(ledger, see_step)
        how_known = (
            "taken as exact"
            if known_noise_dof is None
            else f"resting on {known_noise_dof + 1} run{'s' if known_noise_dof else ''}, which the threshold allows for"
        )
        c3 = {
            "verdict": NOT_CHECKED,
            "given_noise": known_noise,
            "given_noise_dof": known_noise_dof,
            "see_step": see_step,
            **counts,
            "words": (
                f"Noise of {_fmt(known_noise)} was given by the user ({how_known}), not measured here. "
                + _steps_words(counts, see_step)
            ),
        }
    rep["check3_noise"] = c3

    # ---- check 4: the winner, adjusted for the search --------------------------------
    c4: dict = {"verdict": NOT_CHECKED, "tries": n}
    words: list[str] = []
    if gain <= 0:
        c4["words"] = "The log claims no gain over the baseline."
        rep["check4_winner"] = c4
        rep["headline"] = "The log claims no gain over the baseline."
        return rep
    c4["break_even_noise"] = stats.break_even_noise(gain, n)
    if noise is not None:
        # The benchmark assumes every try is as noisy as the baseline. A loop that keeps the best single
        # run tends to pick noisy settings, so once the winner has reruns the larger of the two noise
        # values is used: the baseline's, or the winner's on its good side (bad runs make no good luck).
        luck_noise, luck_dof, source = noise, noise_dof, ("the baseline's" if len(b) >= 3 else "as given")
        c4["luck_noise_baseline"] = noise
        if len(w) >= 4:
            winner_good, n_good = stats.good_side_spread(w)
            c4["luck_noise_winner_good_side"] = winner_good
            if winner_good > luck_noise and n_good >= 2:
                luck_noise, luck_dof, source = winner_good, n_good - 1, "the winner's, on its good side"
        luck = stats.expected_luck(luck_noise, n, luck_dof)
        p = stats.luck_p_value(gain, luck_noise, n, dof=luck_dof)
        c4.update(expected_luck=luck, luck_p_value=p, luck_noise_used=luck_noise, luck_noise_source=source)
        assumes = "This assumes normal noise, the same for every try"
        noise_words = f"(run noise {_fmt(luck_noise)}, {source})"
        if len(w) < 2:
            # no reruns of the winner: the only lower bound available comes from the benchmark
            bound = stats.luck_lower_bound(gain, luck_noise, n, luck_dof, alpha)
            c4["luck_lower_bound"] = bound
        if p >= alpha:
            words.append(
                f"Luck alone over {n} tries would give about {_fmt(luck)} {noise_words}; the claimed "
                f"{_fmt(gain)} is within what luck produces (p = {p:.2f}). {assumes}."
            )
        else:
            words.append(
                f"Luck alone over {n} tries would give about {_fmt(luck)} {noise_words}; the claimed "
                f"{_fmt(gain)} is larger ({'p < 0.001' if p < 0.001 else f'p = {p:.3f}'}). {assumes}, "
                f"and is not a verdict."
            )
        if "luck_lower_bound" in c4 and p < alpha:
            words.append(
                f"Under the same assumptions the winner's true gain is at least {_fmt(c4['luck_lower_bound'])} "
                f"with 95% confidence; a rerun gives a bound that needs neither assumption."
            )
        if any("kept-not-better" in x.flags or "discarded-but-better" in x.flags for x in ledger.tries):
            c4["keep_rule_not_plain"] = True
            words.append(
                "The log shows the loop did not always keep exactly what scored better; the luck figures are "
                "computed as if it had."
            )
        c4["verdict"] = COULD_NOT_TELL
    else:
        words.append(
            f"No noise value yet. Luck alone over {n} tries would produce the claimed {_fmt(gain)} on average if one "
            f"run's noise is {_fmt(c4['break_even_noise'])} or more."
        )

    headline = (
        f"Not rerun yet. The log claims a gain of {_fmt(gain)} after at least {n} scored tries. "
        f"Luck alone would produce that on average if one run's noise is {_fmt(c4['break_even_noise'])} or more."
    )
    if len(w) >= 2 and len(b) >= 2:
        # Each planned look is judged at alpha / planned, on all reruns so far, so that the chance of a
        # false verdict over all looks together stays at alpha (docs/methods/replicate.md).
        planned_looks = max(1, planned_looks)
        look_alpha = alpha / planned_looks
        try:
            est = stats.welch_gain(w, b, alpha=look_alpha)
        except ValueError as exc:
            c4["verdict"] = COULD_NOT_TELL
            words.insert(0, f"The reruns could not be compared: {exc}.")
            headline = f"The reruns could not be compared: {exc}."
        else:
            upper_one_sided = 2 * est.gain - est.lower_bound
            verdict = HOLDS if est.lower_bound > 0 else DOES_NOT_HOLD if upper_one_sided < 0 else COULD_NOT_TELL
            if verdict == HOLDS and est.high < gain:
                verdict = HOLDS_IN_PART  # something came back, and the claim itself is outside the interval
            too_many_looks = looks > planned_looks
            if too_many_looks:
                verdict = NOT_VALID  # the plan for looking was exceeded: no verdict can be trusted at the stated rate
            share = est.gain / gain
            confirmable = stats.smallest_confirmable_gain(
                est.sd_winner, min(est.n_winner, est.n_baseline), alpha=look_alpha, noise_other=est.sd_baseline
            )
            c4.update(looks=looks, planned_looks=planned_looks, look_alpha=look_alpha)
            c4.update(
                verdict=verdict,
                replicated=est.to_dict(),
                share_held=share,
                share_low=est.low / gain,
                share_high=est.high / gain,
                share_lower_bound=est.lower_bound / gain,
                seed_luck=gain - est.gain,
                smallest_confirmable_gain=confirmable,
                winner_rerun_scores=list(winner_runs),
                baseline_rerun_scores=list(baseline_runs),
            )
            sw, sb = _spread(winner_runs, d), _spread(baseline_runs, d)
            median_gain = stats.orient(sw["median"], d) - stats.orient(sb["median"], d)
            c4.update(reruns={"winner": sw, "baseline": sb}, median_gain=median_gain, share_held_median=median_gain / gain)
            # what a sample this small can miss
            miss = 0.9 ** est.n_winner
            rep["limits"].append(
                f"{est.n_winner} reruns cannot see rare bad runs. A setting that fails one time in ten shows no failure "
                f"in {est.n_winner} reruns {_pct(miss)} of the time, and the average and its interval are then too "
                f"favourable. Read the worst run and the median beside the average."
            )
            notes: list[str] = []
            if est.sd_baseline > 0 and est.sd_winner > 2.0 * est.sd_baseline:
                notes.append(
                    f"The winner's reruns are spread {est.sd_winner / est.sd_baseline:.1f} times wider than the "
                    f"baseline's: it is a less steady setting."
                )
            if stats.orient(sw["worst"], d) < stats.orient(sb["median"], d):
                notes.append(
                    f"The winner's worst rerun ({_fmt(sw['worst'])}) is worse than the baseline's typical run "
                    f"({_fmt(sb['median'])})."
                )
            if abs(median_gain - est.gain) > 0.10 * gain:  # more than a tenth of the claim apart
                notes.append(
                    f"In a typical run (the medians) the gain is {_fmt(median_gain)} ({_pct(median_gain / gain)} of the "
                    f"claim); on average it is {_fmt(est.gain)} ({_pct(share)}). The two differ because a few runs are "
                    f"far from the rest."
                )
            c4["rerun_notes"] = notes
            came_back = (
                f"{_fmt(est.gain)} of the claimed {_fmt(gain)} ({_pct(share)}) came back when the winner and the "
                f"baseline were each run again ({est.n_winner} and {est.n_baseline} runs, fresh seeds)."
            )
            if too_many_looks:
                bound = (
                    f"These reruns were looked at {looks} times and {planned_looks} look"
                    f"{'s were' if planned_looks > 1 else ' was'} planned, so the check is not valid: adding reruns until "
                    f"the answer changes is a search of its own. This says nothing about the gain either way."
                )
            elif verdict in (HOLDS, HOLDS_IN_PART):
                bound = (
                    f"At least {_fmt(est.lower_bound)} ({_pct(est.lower_bound / gain)}) with "
                    f"{100 * (1 - look_alpha):g}% confidence."
                )
                if verdict == HOLDS_IN_PART:
                    bound += " The claim itself is above the whole interval: part of it did not come back."
            elif verdict == DOES_NOT_HOLD:
                bound = f"On rerun the winner is worse than the baseline, with {100 * (1 - look_alpha):g}% confidence."
            else:
                bound = (
                    f"The reruns are too few or too noisy to say whether any of it is there: these reruns could "
                    f"confirm a gain of about {_fmt(confirmable)} or more."
                )
            interval = f"95% interval (two-sided): {_fmt(est.low)} to {_fmt(est.high)}."
            if verdict in (HOLDS, HOLDS_IN_PART) and est.low <= 0:
                interval += (
                    " The verdict uses a one-sided test, which is why it can say the gain is there while this "
                    "two-sided interval reaches zero."
                )
            words.insert(0, f"{came_back} {bound} {interval}")
            headline = f"{came_back} {bound} {interval}"
            rep["limits"] += [
                "The reruns use the same validation data the loop used. They measure luck in the random seed, "
                "not luck in the choice of validation items; that needs a final test on unseen data.",
                (
                    "The number of reruns was fixed before looking. Rerunning until the verdict changes is a search of its own."
                    if planned_looks == 1 and looks == 1
                    else f"Look {looks} of {planned_looks} planned, on all {est.n_winner} and {est.n_baseline} reruns so far. "
                    f"Each planned look is judged at {look_alpha:.3g} in place of {alpha:g}, so that the chance of a false "
                    f"verdict over all looks together stays at {alpha:g}."
                ),
            ]
    if final is not None:
        final = {**final, "baseline_logged": ledger.baseline.score}
        rep["check5_final"] = _final_check(final, c4, gain, d, alpha, rep["limits"])
    c4["words"] = " ".join(words)
    rep["check4_winner"] = c4
    rep["headline"] = headline
    if failed_runs:
        rep["limits"].append(f"{failed_runs} rerun(s) crashed or timed out and are left out.")
    return rep


def _final_check(final: dict, c4: dict, gain: float, direction: str, alpha: float, limits: list[str]) -> dict:
    """Check 5 from the final-set scores of the same reruns that check 4 used."""
    seal = final["seal"]
    uses = len(counted_uses(seal))
    out: dict = {
        "seal": {k: seal.get(k) for k in ("description", "sealed_at", "sealed_after_run", "data_file", "sha256")},
        "uses": uses,
        "mentions": final.get("mentions", []),
        "data_changed": final.get("data_changed"),
    }
    fw = [stats.orient(x, direction) for x in final["winner"]]
    fb = [stats.orient(x, direction) for x in final["baseline"]]
    vw = [stats.orient(x, direction) for x in final["winner_val"]]
    vb = [stats.orient(x, direction) for x in final["baseline_val"]]
    if len(fw) < 2 or len(fb) < 2 or "replicated" not in c4:
        return {**out, "verdict": COULD_NOT_TELL, "words": "Too few runs scored the final set to say anything."}
    wi, bi = final.get("winner_items"), final.get("baseline_items")
    sign = 1.0 if direction == "higher" else -1.0
    use_items = bool(wi and bi and len({len(x) for x in wi + bi}) == 1 and len(wi) == len(fw) and len(bi) == len(fb))
    if use_items:
        # the items must be the ones behind each run's reported score: their average has to match it
        gaps = [abs(sum(run) / len(run) - score) for run, score in zip(wi + bi, final["winner"] + final["baseline"])]
        scale = max(abs(x) for x in final["winner"] + final["baseline"]) or 1.0
        if max(gaps) > 0.01 * scale:
            use_items = False
            out["per_item_note"] = (
                "Per-item scores were written, but their average differs from the run's reported score by more "
                "than 1%, so they were not used."
            )
    per_item = None

    def final_estimate():
        nonlocal per_item
        runs_only = stats.welch_gain(fw, fb, alpha=alpha)
        if not use_items:
            return runs_only
        est_items, per_item = stats.item_gain(
            [[sign * v for v in run] for run in wi], [[sign * v for v in run] for run in bi], alpha=alpha, runs=runs_only
        )
        return est_items

    try:
        est = final_estimate()
        # per run, validation minus final: the part of each variant's score that is there on the
        # validation set only. Winner against baseline, this is (gain on rerun) - (gain on the final set).
        fit = stats.welch_gain([v - f for v, f in zip(vw, fw)], [v - f for v, f in zip(vb, fb)], alpha=alpha)
        fitted = {"size": fit.gain, "low": fit.low, "high": fit.high}
    except ValueError as exc:
        if "no variation" not in str(exc):
            return {**out, "verdict": COULD_NOT_TELL, "words": f"The final-set scores could not be compared: {exc}."}
        # every run shows the same validation-minus-final gap: the difference is exact
        est = final_estimate()
        gap = (sum(vw) / len(vw) - sum(fw) / len(fw)) - (sum(vb) / len(vb) - sum(fb) / len(fb))
        fitted = {"size": gap, "low": gap, "high": gap}
    upper = 2 * est.gain - est.lower_bound
    verdict = HOLDS if est.lower_bound > 0 else DOES_NOT_HOLD if upper < 0 else COULD_NOT_TELL
    share = est.gain / gain
    when = "sealed after the run" if seal.get("sealed_after_run") else "sealed before the run"
    # Are the two sets equally hard? Compare the baseline's own scores on them, run by run.
    n = len(final["baseline"])
    gaps = [v - f for v, f in zip(final["baseline_val"], final["baseline"])]
    gap_mean = sum(gaps) / n
    gap_se = (sum((x - gap_mean) ** 2 for x in gaps) / (n - 1) / n) ** 0.5
    base_val, base_fin = sum(final["baseline_val"]) / n, sum(final["baseline"]) / n
    # two-sided 5%, Student's t on n - 1 degrees of freedom (a flat 2 standard errors flagged two equal
    # sets 18% of the time with 3 runs and 8% with 10)
    sets_differ = stats.mean_differs_from_zero(gaps, alpha)
    out.update(baseline_on_validation=base_val, baseline_on_final=base_fin, sets_differ=sets_differ)
    if base_val > 0 and base_fin > 0 and final.get("baseline_logged", 0) > 0:
        # sizes as a share of the baseline's own score on the same set
        out["relative"] = {
            "claimed": gain / final["baseline_logged"],
            "rerun_validation": c4["replicated"]["gain"] / base_val,
            "final": est.gain / base_fin,
        }
    words = (
        f"On the final set ({seal.get('description', 'no description')}; {when}) the gain is {_fmt(est.gain)} "
        f"({_pct(share)} of the claim). "
    )
    if verdict == HOLDS:
        words += f"At least {_fmt(est.lower_bound)} with 95% confidence. "
    elif verdict == DOES_NOT_HOLD:
        words += "On unseen data the winner is worse than the baseline, with 95% confidence. "
    else:
        words += "The runs are too few or too noisy to say whether any of it is there. "
    words += f"95% interval (two-sided): {_fmt(est.low)} to {_fmt(est.high)}. "
    if verdict == HOLDS and est.low <= 0:
        words += "The verdict uses a one-sided test, which is why it can hold while this two-sided interval reaches zero. "
    if per_item is not None:
        words += f"The interval also covers the chance choice of the {per_item['n_items']} items in the final set. "
        out["per_item"] = per_item
    elif "per_item_note" in out:
        words += out["per_item_note"] + " "
    if uses > 1:
        verdict = NOT_VALID
        words += (
            f"**The final set has been used {uses} times**, so it is no longer a one-time test and the check is not "
            f"valid. This says nothing about the gain either way. "
        )
    else:
        words += "First and only use. "
    if final.get("data_changed"):
        verdict = NOT_VALID
        words += "**The sealed data file has changed since it was sealed**, so the check is not valid. "
    if sets_differ:
        words += (
            f"The two sets are not equally hard: the baseline scores {_fmt(base_val)} on the validation set and "
            f"{_fmt(base_fin)} on the final set, so sizes on the two are not directly comparable. "
        )
        if "relative" in out:
            rel = out["relative"]
            words += (
                f"As a share of the baseline's own score, the gain is {_pct(rel['rerun_validation'])} on the "
                f"validation set (rerun) and {_pct(rel['final'])} on the final set. "
            )
    if out["mentions"]:
        shown = "; ".join(f"{m['commit'][:7]} ({m['token']!r})" for m in out["mentions"][:4])
        words += f"The run's code mentions the final set in {len(out['mentions'])} commit(s): {shown}. "
    out.update(
        verdict=verdict,
        words=words.strip(),
        final_gain=est.to_dict(),
        share_survives=share,
        fitted_to_validation=fitted,
        winner_final_scores=list(final["winner"]),
        baseline_final_scores=list(final["baseline"]),
    )
    limits += [
        (
            "The interval for the final test covers run-to-run noise and the chance choice of items in the final set. "
            "It assumes the items are an independent sample of the data the claim is about."
            if per_item is not None
            else "The interval for the final test covers run-to-run noise. It does not cover the chance choice of items in "
            "the final set: with one number per run, it is about this final set and not about all data like it."
        ),
        "A final set is only as good as its isolation. The tool looked for its name in the run's code. It cannot "
        "prove the loop never read it.",
    ]
    return out


def _runs_needed(noise: float, gain: float, alpha: float, other: float | None = None) -> int | None:
    """Reruns of each variant needed to confirm a gain of the claimed size four times in five."""
    if gain <= 0 or noise <= 0:
        return None
    lo, hi = 3, 5000  # the command line takes no fewer than 3 reruns
    if stats.smallest_confirmable_gain(noise, hi, alpha=alpha, noise_other=other) > gain:
        return None
    while lo < hi:  # the confirmable gain shrinks as reruns grow
        mid = (lo + hi) // 2
        if stats.smallest_confirmable_gain(noise, mid, alpha=alpha, noise_other=other) <= gain:
            hi = mid
        else:
            lo = mid + 1
    return lo


def render_markdown(rep: dict) -> str:
    c = rep["claim"]
    led = rep["check1_ledger"]
    lines = [f"# didithold report{': ' + rep['title'] if rep['title'] else ''}", ""]
    s = rep["summary"]
    if s["warning"]:
        lines += [f"> **Warning:** {s['warning']}", ""]
    lines += [f"**Answer:** {s['answer']}", "", f"**How sure:** {s['sure']}", "", f"**Next:** {s['next']}", ""]
    if s["next_command"]:
        lines += ["```bash", s["next_command"], "```", ""]
    lines += ["## Details", ""]
    lines.append(
        f"**Claimed:** {c['metric']} {_fmt(c['baseline_score'])} -> {_fmt(c['winner_score'])}, a gain of "
        f"{_fmt(c['claimed_gain'])}, after at least {_tries(c['tries'])}."
    )
    lines.append(f"**Found:** {rep['headline']}")
    lines.append("")
    c4 = rep["check4_winner"]
    c5 = rep["check5_final"]
    if "final_gain" in c5 and "replicated" in c4:
        r, f, fit, g = c4["replicated"], c5["final_gain"], c5["fitted_to_validation"], c["claimed_gain"]
        lines.insert(-1, f"**Final test:** {c5['words']}")
        lines += [
            "| Where the claimed gain went | Size | 95% interval | Share |",
            "|---|---|---|---|",
            f"| Seed luck (gone when the same code is run again) | {_fmt(c4['seed_luck'])} | "
            f"{_fmt(g - r['high'])} to {_fmt(g - r['low'])} | {_pct(c4['seed_luck'] / g)} |",
            f"| {'Difference between the two sets (not only fitting: they are not equally hard)' if c5.get('sets_differ') else 'Fitted to the validation set (gone on unseen data)'} | {_fmt(fit['size'])} | "
            f"{_fmt(fit['low'])} to {_fmt(fit['high'])} | {_pct(fit['size'] / g)} |",
            f"| Survives on the final test | {_fmt(f['gain'])} | {_fmt(f['low'])} to {_fmt(f['high'])} | "
            f"{_pct(c5['share_survives'])} |",
            "",
        ]
        if c5.get("sets_differ") and "relative" in c5:
            rel = c5["relative"]
            lines += [
                "| The gain as a share of the baseline's own score on the same set | |",
                "|---|---|",
                f"| Claimed in the log (validation set, the loop's seed) | {_pct(rel['claimed'])} |",
                f"| On rerun (validation set, fresh seeds) | {_pct(rel['rerun_validation'])} |",
                f"| On the final set (fresh seeds) | {_pct(rel['final'])} |",
                "",
            ]
    elif "replicated" in c4:
        r = c4["replicated"]
        g = c["claimed_gain"]
        lines += [
            "| Where the claimed gain went | Size | 95% interval | Share |",
            "|---|---|---|---|",
            f"| Seed luck (gone when the same code is run again) | {_fmt(c4['seed_luck'])} | "
            f"{_fmt(g - r['high'])} to {_fmt(g - r['low'])} | {_pct(c4['seed_luck'] / g)} |",
            f"| Came back on rerun | {_fmt(r['gain'])} | {_fmt(r['low'])} to {_fmt(r['high'])} | {_pct(c4['share_held'])} |",
            "",
        ]
    if "reruns" in c4:
        lines += ["| The reruns | Runs | Average | Median | Best | Worst | Spread (sd) |", "|---|---|---|---|---|---|---|"]
        for name in ("baseline", "winner"):
            s = c4["reruns"][name]
            lines.append(
                f"| {name.capitalize()} | {s['runs']} | {_fmt(s['average'])} | {_fmt(s['median'])} | {_fmt(s['best'])} | "
                f"{_fmt(s['worst'])} | {_fmt(s['sd'])} |"
            )
        lines.append("")
        for name in ("baseline", "winner"):
            scores = c4["reruns"][name]["scores_best_first"]
            shown = ", ".join(_fmt(x) for x in scores[:40]) + (f", and {len(scores) - 40} more" if len(scores) > 40 else "")
            lines.append(f"{name.capitalize()} reruns, best first: {shown}.")
        lines.append("")
        lines.append(
            f"In a typical run (the medians) the gain is {_fmt(c4['median_gain'])}, "
            f"{_pct(c4['share_held_median'])} of the claim."
        )
        lines += [f"- {x}" for x in c4.get("rerun_notes", [])]
        lines.append("")
    ledger_words = (
        f"{led['scored_tries']} scored tries: {led['kept']} kept, {led['discarded']} discarded. "
        f"{led['crashed']} more crashed. "
        + (
            "Log and git agree. "
            if led["verdict"] == HOLDS
            else "Only the log was read; git was not checked. "
            if led["verdict"] == COULD_NOT_TELL
            else "The log and git contradict each other. "
        )
        + "The count is a lower bound."
    )
    rows = [
        ("1. Every try counted", led["verdict"], ledger_words),
        ("2. Rules before results", rep["check2_rules"]["verdict"], rep["check2_rules"]["words"]),
        ("3. Can the test tell", rep["check3_noise"]["verdict"], rep["check3_noise"]["words"]),
        ("4. Winner adjusted for the search", c4["verdict"], c4.get("words", "")),
        ("5. Final test, used once", rep["check5_final"]["verdict"], rep["check5_final"]["words"]),
    ]
    lines += ["| Check | Verdict | In plain words |", "|---|---|---|"]
    lines += [f"| {name} | {verdict} | {words} |" for name, verdict, words in rows]
    lines.append("")
    for label, items in (("Contradictions", led["contradictions"]), ("Notes on the ledger", led["notes"])):
        if items:
            lines.append(f"**{label}**")
            lines += [f"- {x}" for x in items]
            lines.append("")
    if rep["check2_rules"].get("notes"):
        lines.append("**Notes on the rules check**")
        lines += [f"- {x}" for x in rep["check2_rules"]["notes"]]
        lines.append("")
    if led["tries_since_last_keep"]:
        lines += [f"The last {led['tries_since_last_keep']} tries kept nothing.", ""]
    needed = rep["check3_noise"].get("runs_needed_to_confirm_claim")
    if needed and "replicated" not in c4:
        lines += [
            f"To confirm a gain of the claimed size four times in five, `didithold replicate` needs about {needed} "
            f"reruns of each variant (a rough figure: it rests on the noise value above).",
            "",
        ]
    lines.append("**Limits of this report**")
    lines += [f"- {x}" for x in rep["limits"]]
    lines.append("")
    return "\n".join(lines)


def render_terminal(rep: dict, report_path: str) -> str:
    """The short version for the terminal: the summary, one line per check, and where the rest is."""
    s, c = rep["summary"], rep["claim"]
    lines = [""]
    if s["warning"]:
        lines += _wrap("Warning", s["warning"]) + [""]
    lines += _wrap("Answer", s["answer"]) + _wrap("How sure", s["sure"]) + _wrap("Next", s["next"])
    if s["next_command"]:
        lines += ["", f"               {s['next_command']}"]
    lines += [
        "",
        f"  Claimed      {c['metric']} {_fmt(c['baseline_score'])} -> {_fmt(c['winner_score'])}, after at least {_tries(c['tries'])}",
    ]
    if "reruns" in rep["check4_winner"]:
        b, w = rep["check4_winner"]["reruns"]["baseline"], rep["check4_winner"]["reruns"]["winner"]
        lines.append(f"  Run again    {c['metric']} {_fmt(b['average'])} -> {_fmt(w['average'])} on average; the winner's worst run {_fmt(w['worst'])}")
    lines.append("")
    for name, key in (
        ("1. Every try counted", "check1_ledger"),
        ("2. Test left alone during the run", "check2_rules"),
        ("3. Loop could tell its steps from noise", "check3_noise"),
        ("4. Winner held when run again", "check4_winner"),
        ("5. Held on unseen data", "check5_final"),
    ):
        lines.append(f"  {name:42s}{rep[key]['verdict']}")
    lines += ["", f"  Full report: {report_path}", ""]
    return "\n".join(lines)


def _wrap(label: str, text: str) -> list[str]:
    return textwrap.wrap(
        text.replace("`", ""), width=88, initial_indent=f"  {label:13s}", subsequent_indent=" " * 15, break_on_hyphens=False
    )


BADGE_COLOUR = "blue"  # one neutral colour for every state: the words carry the result, not the colour


def build_badge(rep: dict) -> dict:
    """A shields.io endpoint badge. docs/SPEC.md section 4.1."""
    n = rep["claim"]["tries"]
    c2, c4, c5 = rep["check2_rules"], rep["check4_winner"], rep["check5_final"]
    if c2["verdict"] == DOES_NOT_HOLD:
        message = "test changed during run"
    elif c5.get("uses", 0) > 1:
        message = f"final test used {c5['uses']} times"
    elif "replicated" not in c4:
        message = f"{n}+ tries counted | not rerun"
    else:
        # every badge names the number of reruns behind it
        k = min(c4["replicated"]["n_winner"], c4["replicated"]["n_baseline"])
        if c4["verdict"] == NOT_VALID:
            message = f"reruns looked at {c4.get('looks')} times, {c4.get('planned_looks')} planned"
        elif c4["verdict"] in (HOLDS, HOLDS_IN_PART):
            if c5.get("verdict") == HOLDS and not c5.get("sets_differ"):
                message = f"{_pct(c5['share_survives'])} held on unseen data, {k} reruns | {n}+ tries"
            else:
                message = f"{_pct(c4['share_held'])} held on {k} reruns | {n}+ tries"
        elif c4["verdict"] == DOES_NOT_HOLD:
            message = f"gain did not hold on {k} reruns | {n}+ tries"
        else:
            message = f"{k} reruns could not tell | {n}+ tries"
    return {"schemaVersion": 1, "label": "didithold", "message": message, "color": BADGE_COLOUR}


def exit_code(rep: dict, strict: bool = False) -> int:
    verdicts = [rep[k]["verdict"] for k in ("check1_ledger", "check2_rules", "check3_noise", "check4_winner", "check5_final")]
    if DOES_NOT_HOLD in verdicts or NOT_VALID in verdicts:
        return 1
    if strict and COULD_NOT_TELL in verdicts:
        return 1
    return 0
