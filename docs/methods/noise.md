# Method note: run noise

Code: `didithold.stats.summarize_noise`, `see_step`. Tests: `tests/test_stats.py`. Spec: section 7.

## What it is

Run the same variant K times with different random seeds. The spread of the scores is the noise of one run. A
keep-or-discard loop decides each try on one run against one run, so this spread sets the smallest step the loop can
tell from nothing.

## Formulas

- **Noise of one run:** `s`, the sample standard deviation of the K scores (divisor K - 1).
- **How well it is known:** for normal noise, a 95% interval for the true noise is

      sqrt((K-1) s^2 / c_hi)  <=  sigma  <=  sqrt((K-1) s^2 / c_lo)

  with `c_hi` and `c_lo` the 97.5% and 2.5% points of the chi-square distribution on K - 1 degrees of freedom.
  That is 0.52 s to 6.28 s for K = 3; 0.60 s to 2.87 s for K = 5; 0.69 s to 1.83 s for K = 10.
- **Smallest step one comparison can see.** The loop compares one run with one run; the difference of two
  independent runs has noise `s * sqrt(2)`. Because `s` is itself measured, the threshold uses Student's t on K - 1
  degrees of freedom: `see_step = t(0.95, K-1) * sqrt(2) * s`.
- **Smallest step it finds four times in five:** the true step at which a comparison beats `see_step` with
  probability 0.8, from the noncentral t distribution.

| Reruns K | 3 | 5 | 10 | 20 | noise known exactly |
|---|---|---|---|---|---|
| `see_step` | 4.13 s | 3.01 s | 2.59 s | 2.45 s | 2.33 s |
| `find_step` | 5.63 s | 4.30 s | 3.81 s | 3.65 s | 3.52 s |

Until 2 Dec 2026 the tool used 2.33 s and 3.52 s for every K. That treats a measured noise as exact: two runs of the
same code then differ by more than `see_step` 12.1% of the time with 3 reruns, 8.8% with 5 and 6.7% with 10, where 5%
was stated (found by the independent review, `docs/REVIEW.md` finding 6). The same correction applies to a noise
value given on the command line: `--noise X --noise-dof 1` (one pair of runs) uses 8.93, not 2.33.

The report counts kept steps below `see_step` ("kept, but inside the noise of one comparison"), the share of the
claimed gain those steps carry, and discarded tries that lost by less than `see_step` ("the loop could not tell
whether these were worse").

## The verdict of check 3

The question is whether the loop's own decisions could tell a step from noise. So the verdict looks at the steps:

- `could not tell` when more than half of the claimed gain was collected in kept steps smaller than `see_step`;
- `holds` otherwise.

Until 2 Dec 2026 the rule compared the noise with the total claimed gain. A long loop adds up a large total however
blind each decision was: the CPU demo got `holds` with 15 of its 16 kept steps inside the noise (review finding 1).
Under the present rule that demo is `could not tell` (71% of the claim in small steps). The cut at one half is a
choice; it is the owner's to move.

**What the count does not say.** A step inside the noise is not a step that was luck. It is a step the loop could
not check with one run. In the CPU demo most of the gain collected in such steps came back on rerun.

## Assumptions and limits

- **The interval for the noise is 95% only if the noise is normal**, and the report says so. Share of intervals
  that contain the true noise (review finding 8; `tests/test_stats.py` checks three of these):

  | Noise shape | 5 reruns | 10 reruns | 30 reruns |
  |---|---|---|---|
  | normal | 95.0% | 95.0% | 95.0% |
  | mildly heavy tails (t, 5 df) | 90.6% | 87.1% | 82.4% |
  | heavy tails (t, 3 df) | 85.2% | 75.6% | 61.6% |
  | skewed (lognormal) | 63.8% | 50.6% | 40.7% |
  | one bad run in ten | 50.7% | 55.4% | 71.2% |

  More reruns make it worse for heavy tails, not better.
- The reruns vary only what the seed method varies. With method `none` they vary only what the code leaves unfixed
  (timing, for a loop with a wall-clock budget). If all reruns are identical the report says the seed method changes
  nothing; it does not report a noise of zero.
- The validation data is the same in every rerun, so this is not the noise from the chance choice of validation
  items.
- It is the baseline's noise. Other variants can be noisier or quieter: Jalaian and Dasari (NeurIPS 2026 workshop,
  abstract only) report run noise differing by more than a factor of 100 between conditions of one pipeline.
- The step counts assume a try and the variant it was built on have independent noise. With a fixed seed a small
  change may share noise with its parent, and the counts then overstate how blind the loop was.

## Why reseed at all

Measuring run noise by repeating a run with other seeds, and comparing variants on that basis, follows Bouthillier et
al. (2021), "Accounting for Variance in Machine Learning Benchmarks", Proceedings of MLSys 3
([arXiv 2103.03098](https://arxiv.org/abs/2103.03098)). The prior-art survey read it in its HTML version: it finds
that data sampling, initialisation and hyperparameter choice all move benchmark results markedly, and recommends
randomising as many sources of variation as possible and pairing comparisons. It was not read again for this note,
and no formula here is taken from it.

## Where the formulas were checked

- The interval for a standard deviation: NIST/SEMATECH e-Handbook of Statistical Methods, section 1.3.5.8,
  "Chi-Square Test for the Variance" (https://www.itl.nist.gov/div898/handbook/eda/section3/eda358.htm), read on
  1 Dec 2026. It matches, including which tail goes with which end.
- The multipliers follow from Student's t and the variance of a difference of two independent runs. The tests pin
  them (3.015 and 4.299 for 5 reruns; 2.326 and 3.516 for a noise known exactly) and check by simulation that two
  runs of the same code exceed `see_step` 5% of the time for 3, 5 and 10 reruns. The independent review computed the
  same multipliers (`docs/REVIEW.md`, finding 6).
- Coverage of the interval is checked by simulation in the tests (2,000 sets of 5).
