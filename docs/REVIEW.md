# Independent review of the statistics

Date: 1 Dec 2026. Reviewer: a separate Claude session that did not write this code, asked by the owner.
Reviewed at commit `7397d18`. No existing file was changed. Two files were added: this one and the script
`docs/checks/review_probes.py`, which recomputes every number below.

**Since that commit** (seen at about 18:00 ET, not reviewed): commit `a94daf3` changes the skill adapter and the ledger,
not the statistics. Uncommitted edits to `report.py`, `rerun.py` and `cli.py` add a count of planned looks at the
reruns, each judged at alpha divided by the number planned. That is finding 5 below, already in hand. One thing to
check there: the sentence "At least X with 95% confidence" still says 95% when the bound was computed at the
stricter level.

**Read in full:** `src/didithold/stats.py`, the four notes in `docs/methods/`, `tests/test_stats.py`,
`docs/checks/reruns_default.py`, `docs/demo/published_log_audit.md`, `README.md`, and the parts of `report.py`,
`final.py`, `rerun.py`, `simulate.py` and `cli.py` that feed or use the statistics.
**Not reviewed:** `ledger.py`, `rules.py`, `card.py`, `gitio.py`, the skill adapter, the GitHub Action.

**Tests:** 93 passed in 116 s on a copy outside the repository (Python 3.13.18, numpy 2.5.3, scipy 1.18.1,
pytest 9.1.1).

**My own checks:** `uv run python docs/checks/review_probes.py .` (a few minutes; needs numpy and scipy). "Part n"
below names the part of that script. It imports the package and changes nothing.

## In short

The arithmetic is right. Every formula in `stats.py` matches its note, and my independent calculations agree with
the code to the digits shown in the last section. The CPU demo's published figures all reproduce from its saved
runs.

What needs work is not the formulas. It is one verdict rule, one name, and a few assumptions the report does not
state. The tool's own demo breaks the most important of them.

| # | Severity | Finding |
|---|---|---|
| 1 | High | Check 3 can say `holds` when almost every keep-or-discard decision was inside the noise |
| 2 | High | The luck benchmark assumes every try is as noisy as the baseline; the demo's winner is not, and the error rate goes from 5% to 15-40% |
| 3 | High | The "cautious lower figure" is above the true gain in a quarter to a half of ordinary loops |
| 4 | Medium | `holds` means "more than zero came back", and the README's lead badge shows the size the README itself calls wrong |
| 5 | Medium | Looks at the reruns are not counted; three looks double the false-alarm rate |
| 6 | Medium | `see_step` treats a measured noise as exact, which `replicate.md` warns against |
| 7 | Medium | Baseline and winner are rerun with the same seeds, and compared as if independent |
| 8 | Medium | The "95%" interval for the noise is 95% only for normal noise; the report does not say so |
| 9-15 | Low | Seven smaller points |

High means: in ordinary use the report can say something that is not so. Medium means: a stated error rate or a
word is off. Low means: an edge case or a small bias.

## High

### 1. Check 3's verdict does not answer check 3's question

**Where.** `report.py` line 126: `HOLDS if gain >= ns.find_step`. `docs/SPEC.md` section 7 gives the same rule.

**What is wrong.** The spec's question is whether the noise is "small against the steps the loop kept". The rule
compares the noise with the *total* claimed gain, which is the sum of every kept step plus the luck. A loop that
runs long enough adds up a large total however blind each single decision was.

**Evidence, from this project's own demo.** `docs/demo/cpu_loop/report_5_reruns.json`: check 3 is `holds`
(claim 0.0924, find-step 0.0263). The same check reports that 15 of 16 kept steps and 43 of 84 discarded tries
were inside the noise of one comparison. The published-log audit would come out the same way if its noise had been
measured: claim 0.0282 against a find-step of 0.0017, with 18 of 22 kept steps inside the noise.

**Suggested change.** Decide check 3 on the steps. One rule that fits the four words: `could not tell` when more
than half of the claimed gain was collected in kept steps smaller than `see_step`, `holds` otherwise. On the two
examples that gives `could not tell` for the CPU demo (71% of the claim in small steps) and `holds` for the
published log (27%). The owner may prefer another cut. Any rule on steps is better than the present one.

**A test that would catch it.** A ledger with twenty kept steps of 0.5 s each (total 10 s) must not give `holds`.

### 2. The luck benchmark assumes every try is as noisy as the baseline

**Where.** `report.py` lines 172-188 pass the baseline's noise to `expected_luck` and `luck_p_value`.
`luck_benchmark.md` lists "Every variant has the same noise" as an assumption, with no numbers and no warning.

**What is wrong.** A loop that keeps the best single run picks noisy settings (`replicate.md` says this itself).
So this assumption fails in the direction that makes luck larger than the benchmark says.

**Evidence, simulation** (part 4; 100 tries, 10 baseline reruns, normal noise, nothing truly helps):

| Tries | Called "larger than luck" (stated: 5%) |
|---|---|
| all as noisy as the baseline | 4.6% |
| 1 try in 10 twice as noisy | 14.9% |
| 1 try in 10 three times as noisy | 39.6% |
| noise varies by try (lognormal, 0.3) | 12.3% |
| noise varies by try (lognormal, 0.5) | 31.3% |
| all tries quieter (0.7 times) | 1.5% |

This matters as much as the normal-noise assumption, which the note does measure (19% to 67%).

**Evidence, the CPU demo** (parts 3 and 6; 100 reruns each). The winner's spread is 0.0674 against the baseline's
0.0067: ten times. Without its 16 clearly bad runs it is 0.0142: twice. On the good side alone it is 0.0104 against
0.0057: 1.8 times. The p-value the report prints moves with that choice:

| Noise used | p |
|---|---|
| baseline's (what the tool does) | 0.00000000000003 |
| winner's good side only | 0.000004 |
| winner's, bad runs dropped | 0.0005 |
| winner's, all runs | 0.85 |

The demo's conclusion survives every row but the last, and the rerun confirms it. The point is that the printed p
can be wrong by many orders of magnitude, and the report's caveat names only normal noise.

**Suggested change.** (a) Once the winner has reruns, compute the benchmark with the larger of the two noise
values and print both. Bad runs make no good luck, so a spread measured on the good side is the fair one; part 6
shows one way. (b) Put the table above in the note. (c) Change the report's caveat to "assumes normal noise, the
same for every try". (d) Add a test that documents the inflated rate, as
`test_treating_measured_noise_as_exact_inflates_false_alarms` does for the other assumption.

### 3. The "cautious lower figure" is not cautious

**Where.** `report.py` line 176: `cautious_lower_figure = max(0, gain - luck)`. Named in `luck_benchmark.md` and
`docs/SPEC.md` section 8a. It is in `report.json`; I did not find it on the card.

**What is right.** The statement behind it is correct: on average, the winner's true gain is at least
`E[G] - sigma * m(N+1)`. I re-derived it.

**What is wrong.** That is a statement about averages over many loops. In one loop the figure is often above the
truth. And the clamp at zero breaks even the average when nothing helped.

**Evidence, simulation** under the tool's own model (part 5; normal equal noise, 100 tries, 10 reruns):

| Planted case | Figure above the winner's true gain | With `G - 5.31 s` instead |
|---|---|---|
| nothing helps (true gain 0) | 51.5% of loops; average figure 0.52 noise units | 5.2% |
| one try truly better by 3 | 24.0% | 2.3% |
| tries improve steadily to 5 | 34.5% | 2.4% |
| one try truly better by 8 | 5.6% | 0.3% |

It also disagrees with the p-value beside it: in the first row the figure is above zero in 51% of loops, and the
claim is called "larger than luck" in 4.6%.

**Evidence, the CPU demo.** `report_100_reruns.json`: the figure is 0.0755. The rerun gain is 0.0597, with a 95%
interval of 0.0462 to 0.0731. The "lower" figure is above the whole interval. (Finding 2 is part of the cause.)

The existing test (`test_cautious_lower_figure_is_below_the_true_gain_on_average`) checks only the average, with
the noise known exactly and no clamp.

**Suggested change.** Either rename it ("the claim less average luck", with a line that it is above the truth
about half the time when nothing helped), or replace it with a real 95% lower bound, which the code can already
compute: `G - s * t*`, where `t*` is the value at which `luck_p_value` equals 0.05. This is valid for any true
qualities under the model, because the winner's noise is never more than the largest noise draw. It is above zero
exactly when the claim is "larger than luck", so the two can no longer disagree. It is much lower:

| Tries | m(N+1), used now | t*, 5 reruns | t*, 10 reruns | t*, 20 reruns | t*, noise known |
|---|---|---|---|---|---|
| 20 | 1.89 | 5.76 | 4.49 | 4.07 | 3.74 |
| 100 | 2.51 | 6.99 | 5.31 | 4.75 | 4.31 |
| 1000 | 3.24 | 8.52 | 6.33 | 5.59 | 4.99 |

Do not clamp a lower bound at zero in the JSON; a winner can be truly worse. And once reruns exist, the rerun's own
lower bound is the better figure: consider dropping this one from that report.

## Medium

### 4. `holds` means "more than zero", and the lead badge shows the wrong size

**Where.** `report.py` lines 208 and 314; `build_badge`; `README.md` line 11.

**What.** Check 4 says `holds` when the one-sided lower bound for the rerun gain is above zero. A reader takes
"Did the winner hold: holds" to mean the claim held. In `report_100_reruns.json` the verdict is `holds`, and 65% of
the claim came back, with a 95% interval of 50% to 79%. The claim itself is outside the interval.

The badge prints the share with no interval and no number of reruns. The README's first line of evidence is the
badge "91% held on rerun", from 10 reruns. The table below it gives the 100-rerun result, which is 65% of the
claim, and the third bullet says ten reruns gave "the wrong size". The first number a visitor sees is the one the
page then corrects.

**Suggested change.** (a) Add a state for "the lower bound is above zero and the whole 95% interval is below the
claim": `holds in part`, or keep `holds` and make the sentence beside it say "more than zero came back". This is
the owner's wording decision. (b) Put the number of reruns in the badge ("91% held on 10 reruns"). (c) Lead the
README with the 100-rerun figure.

### 5. Looks at the reruns are not counted

**Where.** `cli.py` `_latest` (line 145) reports the most recent batch in `runs.jsonl`. `report.py` line 271 then
states as a fact "The number of reruns was fixed before looking." Nothing checks it. The final set has a seal
that counts uses; the validation reruns have none.

**Evidence** (part 4; nothing truly differs; stop at the first `holds`):

| Looks at this many reruns | `holds` at some look (stated: 5%) |
|---|---|
| 10 | 4.8% |
| 5, then 10 | 7.7% |
| 5, 10, then 20 | 10.4% |
| 5, 10, 20, then 40 | 13.1% |

Jalaian and Dasari's abstract reports 11.3% for checking after every run, which agrees. This project's own demo
was looked at with 5, 10 and 100 reruns. That was honest and is written up, but the tool should record it.

**Suggested change.** Count rerun batches as the seal counts final-set uses. Print "rerun batch 2 of 2" in the
report and replace the sentence on line 271 with what the file shows.

### 6. `see_step` treats a measured noise as exact

**Where.** `stats.py` lines 130 and 164-165 use normal quantiles (2.326 and 3.516). `noise.md` says "at a
one-sided 5% level".

**What is wrong.** With `s` measured from K reruns the level is not 5%. The chance that two runs of the same code
differ by more than `see_step` is P(t on K-1 degrees of freedom > 1.645) (part 2, exact and simulated):

| Reruns | 3 | 5 | 10 | 20 | noise from one pair |
|---|---|---|---|---|---|
| Actual level | 12.1% | 8.8% | 6.7% | 5.8% | 17.4% |
| Multiplier that gives 5% | 4.13 | 3.01 | 2.59 | 2.45 | 8.93 |

`replicate.md` makes this exact point against "noise treated as exact" for the rerun check. The power of
`find_step` is fine as it stands (0.796 to 0.799).

**Effect.** On the CPU demo with 5 reruns: discarded tries inside the noise go from 43 to 51 of 84; kept steps stay
at 15 of 16. With more reruns the change shrinks (none with 100). It is large for `--noise ... --noise-dof 1`,
the path the published-log audit used: the threshold would be 0.0044, not 0.0011. That audit says "if the noise
is 0.0005", which is a fair condition, so its "18 of 22" stands as a floor. The path ignores `--noise-dof` for
`see_step` while using it for the p-value.

**Suggested change.** Use the t quantile on K-1 degrees of freedom (and the given degrees of freedom on the
`--noise` path). `test_noise_multipliers` pins 2.326 and 3.516 and will need new values.

### 7. The two variants share their seeds, and are compared as if independent

**Where.** `rerun.py` line 173 runs every seed for both variants. `welch_gain` assumes two independent samples.
`replicate.md` requires the reruns to be independent of the loop's choice. It says nothing about the two variants
being independent of each other.

**Why it can matter.** In training code the same seed can mean the same data order and starting weights for both
variants. Then their scores move together (part 4; 10 reruns):

| Correlation across seeds | False `holds` (stated 5%) | Power at a true gain of 1 noise unit: as now / paired |
|---|---|---|
| -0.3 | 7.1% | 67% / 57% |
| 0 | 4.9% | 69% / 66% |
| +0.3 | 2.6% | 72% / 79% |
| +0.6 | 0.7% | 77% / 94% |

**In the CPU demo** the correlation is -0.19 (p = 0.06), and the paired and unpaired intervals agree (0.0460 to
0.0734 against 0.0462 to 0.0731). No harm is visible there.

**Suggested change.** The simplest fix makes the stated error rates true by design: give the two variants
different seeds. Otherwise print the correlation across seeds and state the assumption in the note.

A related small point: the seeds are always 1001, 1002, ... (`choose_seeds`). A loop that can read this tool's
source knows the seeds it will be checked on. Drawing them at random and saving them costs nothing.

### 8. The "95%" interval for the noise holds only for normal noise

**Where.** `summarize_noise`; the report says "the true value is between X and Y with 95% confidence" with no
condition. `noise.md` does say "normal noise, for the interval".

**Evidence** (part 2; share of intervals that contain the true noise):

| Noise shape | 5 reruns | 10 reruns | 30 reruns |
|---|---|---|---|
| normal | 95.0% | 95.0% | 95.0% |
| mildly heavy tails (t, 5 df) | 90.6% | 87.1% | 82.4% |
| heavy tails (t, 3 df) | 85.2% | 75.6% | 61.6% |
| skewed (lognormal) | 63.8% | 50.6% | 40.7% |
| one bad run in ten | 50.7% | 55.4% | 71.2% |

More reruns make it worse for heavy tails, not better. The demo's baseline looks normal (Shapiro test p = 0.27),
so its interval is fine. The demo's winner would not be.

**Suggested change.** Add "if the noise is normal" to the sentence. With 20 or more reruns a bootstrap interval is
an option.

## Low

9. **The confirmable gain is a little optimistic for few reruns.** `smallest_confirmable_gain` uses 2K-2 degrees
   of freedom; Welch's are fewer. Real power at the printed figure (stated 0.80): 0.57 for K = 2, 0.74 for K = 3,
   0.79 for K = 5, 0.80 for K = 10. With a winner three times as noisy: 0.75 for K = 5. Also `_runs_needed`
   (`report.py` line 387) starts at 2, so the report can advise 2 reruns (the demo JSON does) while the command
   line refuses fewer than 3.
10. **Expected luck is slightly understated**, because `s` is low on average: by 6% with 5 reruns, 3% with 10, 20%
    with one pair. Dividing by the usual correction factor fixes it.
11. **The "sets are not equally hard" flag uses 2 standard errors for any n** (`report.py` line 323). It flags two
    equal sets 18.4% of the time with 3 runs, 11.6% with 5, 7.7% with 10. It changes the badge wording. Use the t
    quantile.
12. **`does not hold` also means "the procedure was broken"** (final set used twice, sealed file changed). Those
    are not evidence that the gain is absent. A separate word would keep the four verdicts honest.
13. **A one-sided verdict sits beside a two-sided interval.** When the one-sided p is between 0.025 and 0.05 the
    report says `holds` and prints a 95% interval that includes zero. Say "two-sided" in the sentence.
14. **Steps "inside the noise" are not noise.** In the CPU demo 15 of 16 kept steps were inside the noise and sum
    to 0.0655 of the 0.0924 claim, yet 0.0597 came back on 100 reruns and the one visible step was 0.0269. So
    roughly 0.03 of real gain came through steps the count calls unseeable (taking the visible step at its logged
    size). The README's wording ("too small
    for one run to tell from noise") is right. A sentence saying this is not the share that is luck would stop a
    wrong reading. Also `noise.md` assumes a try and its parent have independent noise; with a fixed seed a small
    change may share noise with its parent, and then the count overstates how blind the loop was.
    `luck_benchmark.md` says this for luck; `noise.md` should say it for the counts, since the audit applies them
    to another person's run.
15. **Two gaps against the spec.** `docs/SPEC.md` section 7 promises a citation of Bouthillier et al. (2021) in
    `noise.md`; it is not there. Section 8a says a loop whose keep rule is not plain keep-if-better is handled by
    simulation; that is not built, and the published-log audit found such a rule (row 32). The effect there is
    negligible. The audit should say the formulas were used anyway. In the same audit, the one seed-only pair
    includes the incumbent, which was selected for a good score, so it is not two plain draws; with one pair this
    is swamped by the uncertainty the audit already states. The README's "most of this gain is probably not luck"
    rests on p = 0.036 from that pair under normal noise; the audit's own sentence ("this one pair cannot rule
    luck out by itself") is the safer one to lead with.

## What I checked and found correct

| What | How | Result |
|---|---|---|
| `expected_max_normal` | closed forms for n = 2, 3; Harter's table for n = 10, 100, 200, 400; a second integration method (integral of 1 - Phi^n) up to n = 1,000,000,000 | agrees to 5 decimals with the table, to 1e-14 with the second method for n >= 100 |
| `luck_p_value`, noise known and measured | my own simulation, 400,000 loops, nine cases including 1 and 2 degrees of freedom and 100,000 tries | within 0.0008 |
| `luck_p_value` with one try | must equal a Student t tail exactly | agrees to 5e-13 for 1, 2, 4, 9 degrees of freedom |
| `luck_p_value` limits | gain near 0 gives N/(N+1); never rises with a larger gain (300 random cases) | correct |
| `break_even_noise`, `expected_luck` | the published-log audit's arithmetic from its stated inputs | 0.0109, 0.0013, interval 0.0002 to 0.0157, p = 0.036: all reproduce |
| interval for the noise | formula against NIST; coverage with normal noise, 100,000 sets | matches; 95.0% |
| `welch_gain` | formula against NIST; the demo's two intervals recomputed with SciPy from the saved runs | 0.059664 (0.046229 to 0.073099) and 0.086015 (0.076760 to 0.095270): identical |
| coverage table in `replicate.md` (74, 78, 84, 88%) | resampled from the 100 saved reruns | 75, 79, 83, 87% |
| `smallest_confirmable_gain` | simulated power | 0.79 at K = 5, 0.80 at K = 10 (see 9 for fewer) |
| the final-test split | algebra | the three parts add to the claim; the paired interval is right for independent runs |
| README demo sentences | recomputed from the saved runs | "3 were that good", "9 were worse than where the loop started", 59%, 51%, 37%, "a third of the time": all correct |
| quoted figures from Jalaian and Dasari | the abstract | 12.1%, 20 runs, 11.3%, "more than two orders of magnitude": all as quoted |
| the Deflated Sharpe approximation in `luck_benchmark.md` | recomputed | 1.575, 2.531, 3.255: correct |

## Sources: what I could and could not read

My web tool returns an extract of a page, not the page itself. "Read" below means read that way.

**Read.**

- NIST/SEMATECH e-Handbook 1.3.5.8, "Chi-Square Test for the Variance". The interval for the standard deviation
  matches the code, including which tail goes with which end. The page does not state the normal-noise condition
  (finding 8).
- NIST/SEMATECH e-Handbook 1.3.5.3, "Two-Sample t-Test for Equal Means". The statistic and the
  Welch-Satterthwaite degrees of freedom match the code. The page defines the test for unpaired data
  (finding 7).
- Harter (1961), "Expected values of normal order statistics", Biometrika 48, Table 1. Largest of n: 1.53875
  (n = 10), 2.50759 (n = 100), 2.74604 (n = 200), 2.96818 (n = 400). The code gives the same. The table stops at
  400, so m(1000) = 3.2414 rests on the two integration methods agreeing. `luck_benchmark.md` says no published
  table was consulted; this one confirms its values.
- Jalaian and Dasari, "Your Research Loop Is Measuring Noise" (NeurIPS 2026 workshop): the abstract only.

**Not read.** Welch (1947) and Satterthwaite (1946); Tippett (1925); Bailey and López de Prado (2014); Andrews,
Kitagawa and McCloskey (2024); Dwork et al. (2015); Blum and Hardt (2015); Shin (arXiv 2603.17381); Bertran, Roth
and Wu (arXiv 2606.11045); Bouthillier et al. (2021); the MathWorld and Wikipedia pages on order statistics. Where
a formula rests on one of these I checked it by calculation instead.

**Could not reach.** The `exp/H100/mar8` branch of karpathy/autoresearch and its issue #651. My search did not
return those pages and my shell has no network. So every statement in `published_log_audit.md` about the log
itself is unchecked by me: 126 rows, 22 kept, row 16, row 32, commit `216eeb8`, and the "0.012 to 0.031" figure
for an Apple M4. I checked only the arithmetic that follows from them. One independent public source, the README
of the `autoresearch-mlx` port, says a rerun of the same script on Apple Silicon moves the score by about 0.03,
which is the same order as the figure cited from the issue.

## Limits of this review

- The simulations are mine and could hold mistakes of their own. The script is in `docs/checks/` so they can be
  checked.
- I tested the statistics, not the plumbing: not the ledger reader, git handling, or the adapters.
- I did not rerun the CPU demo. I used its saved runs.
- Findings 1, 3, 4 and 12 are partly about words. The numbers behind them are as reported; what to call things is
  the owner's decision.
