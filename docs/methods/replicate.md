# Method note: the rerun (replicate)

Code: `didithold.stats.welch_gain`, `smallest_confirmable_gain`. Tests: `tests/test_stats.py`,
`tests/test_rerun.py`. Spec: section 8b. Study: `docs/checks/reruns_default.py`.

## What it is

The loop picked its winner partly for its luck. A fresh run of the winner, with a seed nobody picked, carries no such
luck. So: run the winner K times and the baseline K times with fresh seeds, and compare the averages. This is the
headline number of the report, and the only one in v0.1 that needs no model of the search.

## Formulas

With oriented scores (larger is better), winner reruns `w_1..w_Kw` and baseline reruns `b_1..b_Kb`:

    replicated gain  R  = mean(w) - mean(b)
    standard error   se = sqrt(s_w^2 / K_w + s_b^2 / K_b)
    degrees of freedom  v = (s_w^2/K_w + s_b^2/K_b)^2 / ( (s_w^2/K_w)^2/(K_w - 1) + (s_b^2/K_b)^2/(K_b - 1) )
    95% interval        R +/- t(0.975, v) * se
    one-sided bound     R - t(0.95, v) * se        "at least this much, with 95% confidence"
    share that held     R / G                        G is the claimed gain from the log
    seed luck           G - R

This is Welch's comparison of two means: the two variants may have different noise.

**Verdict** (one-sided, 5%): `holds` if the one-sided lower bound is above zero; `holds in part` if, in addition,
the whole two-sided 95% interval is below the claimed gain (more than zero came back, and clearly less than was
claimed); `does not hold` if the one-sided upper bound is below zero; otherwise `could not tell`. More looks at the
reruns than were planned make the check `not valid`.

**A gain the reruns can confirm.** For K reruns each, a true gain that the test confirms with probability at least
0.8, from the noncentral t distribution on K - 1 degrees of freedom (the fewest Welch's test can have) and the two
variants' own noise values. For equal noise `sigma`: 3.25 sigma for K = 3, 1.92 for K = 5, 1.21 for K = 10, 0.82
for K = 20, 0.66 for K = 30. Until 2 Dec 2026 the figure used 2K - 2 degrees of freedom and one pooled noise value,
which made it optimistic for few reruns (real power 0.74 with 3 reruns, where 0.80 was stated) and for a winner
noisier than the baseline (0.75 with 5 reruns and a winner three times as noisy): independent review, finding 9. The
present figure errs the other way: its real power is 0.80 to 0.86 for 5 or more reruns and higher for fewer.

## How many reruns: why 5 was the first default

Jalaian and Dasari (NeurIPS 2026 workshop; abstract only) report that estimating the noise from a five-run calibration
phase inflates an accept rule's error from a nominal 5% to 12.1%, and that 20 runs hold the nominal rate. That
happens when a measured noise value is used as if it were exact. Welch's t does not do that. Measured here, with
nothing truly different (20,000 sets per row):

| Noise shape | K | This tool | Noise treated as exact |
|---|---|---|---|
| normal | 3 | 3.8% | 8.6% |
| normal | 5 | 4.3% | 6.8% |
| normal | 10 | 4.8% | 5.6% |
| normal | 20 | 4.9% | 5.4% |
| heavy tails | 5 | 4.3% | 6.9% |
| skewed | 5 | 2.7% | 5.8% |
| winner 3 times as noisy | 5 | 5.1% | not run |

So, when nothing truly differs, 5 reruns keep the false-alarm rate at or below 5%. (This says nothing about how
well the interval covers the size of a real gain; see the next section.) What they give up is power: 5 reruns confirm only gains of
about 1.9 times the noise of one run. The report therefore always prints the smallest gain its reruns could confirm,
and `didithold noise` prints how many reruns a gain of the claimed size would need. Five is the cheapest valid look,
and it will often answer `could not tell`.

## A limit found on the first real demo (1 Dec 2026)

**Five reruns cannot see rare bad runs, and then the interval is too narrow.** In the CPU demo
(`docs/demo/cpu_loop/README.md`) the winner was an unstable setting: 27 of 100 reruns were clearly worse than the
rest and the worst was ten times the typical loss. The five reruns of the protocol happened to contain none of them
(a one-in-five chance). They reported a gain of 0.0860 with an interval of 0.0768 to 0.0953; 100 reruns gave 0.0597
with an interval of 0.0462 to 0.0731. The verdict (`holds`) was right; the size was not.

Drawing K of those 100 reruns at random, the 95% interval contains the 100-rerun gain this often:

| K | 5 | 10 | 20 | 30 |
|---|---|---|---|---|
| Coverage | 74% | 78% | 84% | 88% |

The study above did not catch this. It tested the false-alarm rate when nothing differs, with noise of the same
shape for both variants. Skewed noise is harmless there. A winner whose noise is skewed towards bad runs, compared
with a steady baseline, is a different case: a small sample usually misses the bad runs and overstates the average.
No interval built from five numbers can know about a tail it has not seen. Only more reruns help, and a loop that
keeps the best single run tends to pick exactly such settings.

## The default is now 10, and the report shows the spread (the owner's decision, 1 Dec 2026)

What 10 reruns buy over 5:

| | 5 reruns | 10 reruns |
|---|---|---|
| A gain confirmed at least four times in five | 1.92 x noise | 1.21 x noise |
| Noise known within | 0.60 to 2.87 x | 0.69 to 1.83 x |
| A setting that fails one run in ten shows a failure | 41% of the time | 65% of the time |
| The demo winner: 95% interval contains the 100-rerun gain | 74% | 78% |
| Cost | 10 runs | 20 runs |

What 10 reruns do not buy: an interval that can be trusted when the winner has rare bad runs. On a synthetic winner
that fails one run in ten (ten noise units worse), the interval contained the true average gain 85% of the time with
5 reruns, 80% with 10 and 92% with 30 (test `test_rare_bad_runs_make_the_interval_too_narrow`). It is not even
steadily better with more reruns: with 5, the interval is wide enough to reach the true value by accident. On the
demo itself, the first 10 saved seeds give 91% held with an interval of 0.0750 to 0.0939, which still misses the
100-rerun value of 0.0597 (`docs/demo/cpu_loop/report_10_reruns_from_saved.md`).

So the report does not rest on the interval alone. Beside the average it shows:

- every rerun of each variant, best first, with the median, the best, the worst and the spread;
- the gain in a typical run (the difference of the two medians) and its share of the claim;
- a note when the winner's reruns are spread more than twice as wide as the baseline's;
- a note when the winner's worst rerun is worse than the baseline's typical run;
- a note when the typical-run gain and the average gain are more than a tenth of the claim apart;
- a standing limit: how often a one-in-ten failure would show no failure at all in this many reruns.

These are descriptions, not tests. With 10 reruns of the demo winner the worst run seen was 0.110 against a median
of 0.076: a hint, not proof, of the 27 bad runs in 100.

## Looking more than once

If the first reruns say `could not tell`, the natural move is to add reruns and look again. Each look is another
chance of a false verdict. Measured with nothing truly different and 10 reruns per look:

| | Chance of a false `holds` |
|---|---|
| one look at 5% | 4.8% |
| two looks, each at 5% | 8.0% |
| three looks, each at 5% | 10.1% |
| two planned looks, each at 2.5% | 4.1% |
| three planned looks, each at 1.67% | 3.7% |

So the tool counts looks:

- **The plan is stated first.** `didithold replicate --looks L` (default 1) is recorded when the first reruns are
  made, in `.didithold/looks.json`, and a different number given later is ignored.
- **Each look uses every rerun made so far**, with seeds never reused, and is judged at `alpha / L`. Whatever the
  dependence between looks, the chance that any of L tests at `alpha / L` fires falsely is at most `alpha` (the union
  bound). It is somewhat cautious: the measured rates above are below 5%.
- **A look beyond the plan makes the check `not valid`.** The report still shows the pooled reruns and their
  interval, and says that this is a broken rule and not evidence about the gain.

What planning for more looks costs: the first look is judged more strictly. With 10 reruns per look, the smallest
gain confirmed at least four times in five at the first look is 1.21 times the run noise for one planned look, 1.41
for two, 1.53 for three. What it buys: at the last look, with all reruns pooled, 0.93 (two looks, 20 reruns each) and
0.80 (three looks, 30 each).

Limits: this is the simplest valid scheme, not the most efficient. A sequential test that is valid at every stopping
time (the kind Jalaian and Dasari use) would waste less; it is not built. The count of looks lives in a local file,
so it records looks and cannot prevent someone from deleting them.

## Seeds: each variant gets its own, drawn at random

Welch's comparison assumes the two samples are independent. Until 2 Dec 2026 both variants were rerun with the same
seeds (1001, 1002, ...). In training code the same seed can mean the same data order and starting weights, so the
two scores can move together or apart, and the stated error rate is then not the real one (independent review,
finding 7; 10 reruns, nothing truly different):

| Correlation of the two variants across shared seeds | False `holds` (stated 5%) |
|---|---|
| -0.3 | 7.1% |
| 0 | 4.9% |
| +0.3 | 2.6% |
| +0.6 | 0.7% |

So each variant now gets its own seeds, which makes the two samples independent by design. The seeds are drawn at
random and saved with every run, so nothing that can read this tool's source knows which seeds it will be checked on.
`--seeds-from N` draws them from a fixed number when an audit has to be repeatable. In the CPU demo, which used
shared seeds, the correlation was -0.19 and the paired and unpaired intervals agree, so its figures stand.

## Assumptions and limits

- The reruns must be independent of the loop's choice, and the two variants' reruns of each other. They are, if
  the seeds are new and not shared. The tool never reuses the seed written in the loop's code, a seed from an earlier
  batch, or one variant's seed for the other.
- The number of looks is fixed before the first one (see "Looking more than once"). Adding reruns until the verdict
  changes is a search of its own (the same paper measures 11.3% error from re-checking after every run).
- The interval assumes roughly normal averages. With 5 runs and strongly skewed noise the test becomes cautious
  (2.7% false alarms), not loose.
- The reruns use the loop's validation data. They remove luck in the seed, not luck in the choice of validation
  items; that needs the final test (check 5).
- **The verdict is one-sided and the interval shown is two-sided.** When the one-sided p-value is between 0.025 and
  0.05 the verdict says the gain is there while the 95% interval reaches zero. The report names the interval
  "two-sided" and says this when it happens (review finding 13).
- `G` is taken from the log as a fixed number. The share `R / G` and its interval inherit that.
- A difference in conditions between the night of the run and the day of the rerun affects both variants; reruns of
  the two are interleaved to spread it.

## Where the formulas were checked

- Welch's statistic and the Welch-Satterthwaite degrees of freedom: NIST/SEMATECH e-Handbook of Statistical Methods,
  section 1.3.5.3, "Two-Sample t-Test for Equal Means"
  (https://www.itl.nist.gov/div898/handbook/eda/section3/eda353.htm), read on 1 Dec 2026. Both match.
- The implementation agrees with `scipy.stats.ttest_ind(equal_var=False)` for the p-value, the degrees of freedom and
  both intervals (test `test_welch_matches_scipy`), and with a hand-worked example.
- Coverage (95%) and the one-sided error rate (5%) are checked by simulation, with unequal noise, in the tests.
- Welch's original paper (1947) was not read.
