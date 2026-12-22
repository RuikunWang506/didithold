# Method note: the final test and the three-way split

Code: `didithold.final` (the seal), `didithold.report._final_check`, `didithold.stats.welch_gain`.
Tests: `tests/test_final.py`. Spec: section 9.

## What it is

The loop chose its winner by looking at one validation set many times. A set it never saw cannot have been fitted.
So the reruns of the winner and of the baseline are also scored on a held-back final set, once. With the claim from
the log and the rerun on the validation set, that gives three numbers that add up to the claimed gain.

## Formulas

For each rerun there are two scores from the same trained model: one on the validation set and one on the final set.
With oriented scores (larger is better):

    G  claimed gain, from the log
    R  = mean(winner on validation) - mean(baseline on validation)        the rerun (see replicate.md)
    F  = mean(winner on final)      - mean(baseline on final)             Welch interval, as for R

    seed luck                  = G - R
    difference between the sets = R - F
    survives on the final test = F

`R - F` gets its own interval from the per-run differences. For each run, `d = validation score - final score`.
Then `R - F = mean(d, winner) - mean(d, baseline)`, and its interval is Welch's on those two samples. Run noise that
moves both scores of a run together cancels in `d`, so this interval is tighter than one built from R and F apart.

**Verdict** (one-sided, 5%): `holds` if the one-sided lower bound for F is above zero; `does not hold` if the
one-sided upper bound is below zero; `not valid` if the final set has been used more than once or a sealed data
file has changed (a broken rule says nothing about the gain); otherwise `could not tell`.

## When the two sets are not equally hard

`R - F` is "fitted to the validation set" only if a given model scores about the same on both sets. That is checked
on the baseline, which was never selected: its per-run differences `d` should average zero. If a two-sided t test at
5% says their mean is not zero, the report says the sets are not equally hard, renames the middle row "difference
between the two sets (not only fitting)", and also gives each gain as a share of the baseline's own score on the same
set. This was added after the first real final test (the CPU demo): the final set there was easier for every model
(baseline 0.118 against 0.165), the absolute split said 25% was "fitted", and as shares of the baseline the gain was
51% on the validation set and 52% on the final set.

A share of the baseline's score is a description, not a test. It suits a loss or an error rate. It means less for a
score with no natural zero, and it is not shown if a baseline score is zero or negative.

## Per-item scores: covering the chance choice of items

With one number per run, the interval for F answers "how sure are we about the gain on these final items". It says
nothing about other items like them. If the final command also writes one score per item, the tool adds that part.

**How.** `didithold final` sets the environment variable `DIDITHOLD_ITEMS` to a file path for each run. If the
command writes one number per final-set item there (one per line, same items in the same order every run), then:

    d_i      = (winner's score on item i, averaged over its reruns) - (the baseline's, likewise)
    se_items = standard deviation of d_i over the items / sqrt(number of items)
    se_runs  = Welch's term on the runs' reported scores, as before
    se       = sqrt(se_runs^2 + se_items^2)

with degrees of freedom combined by Satterthwaite's rule. The gain itself stays the one computed from each run's
reported score, so the three-way split still adds up exactly. `se_items` is the standard error of a mean of paired
differences (Miller 2024, "Adding Error Bars to Evals", equation 7, read in its HTML version for the survey). It is a
little cautious: `d_i` still holds some run noise, which `se_runs` counts too.

**Why the run term uses the run averages.** A training seed moves every item of a run together, so the items of one
run are not independent draws of run noise. The spread of the run averages measures that directly.

**Known-answer check.** Items drawn from a population in which the winner is better by 1.0 on average, by more on
some items and less on others, 10 reruns each (3,000 sets per row):

| Items in the final set | Interval contains 1.0, with the item term | With runs only |
|---|---|---|
| 60 | 95% | 60% |
| 400 | 95% | 86% |
| 5,000 | 94% | 94% |

So the item term matters most for small final sets and hardly at all for very large ones.

**Limits.** The items must be an independent sample of the data the claim is about; documents cut into many items
are not independent, and that would need a clustered version (not built). The per-item scores must average to the
run's reported score: if they differ by more than 1% the tool says so and does not use them, which is the case for
metrics that are ratios of sums, such as bits per byte. The CPU demo's final test was run before this existed, with
one number per run; its final set has been used once, so it was not run again to add item scores.

## The seal

`.didithold/final.json` records what the final set is (a description, optionally the SHA-256 of a data file, and names
to look for in the run's code) and every use: the time, the commits, the number of runs. The use is written before
the runs start, so an interrupted look still counts. A second use is refused unless `--again` is given, and the report
then shows the number of uses and the verdict becomes `not valid`. The file is plain and local. It is
tamper-evident only if it is committed.

## Assumptions and limits

- **The final set must be unseen.** The tool searches the run's commits for names of the final set outside the frozen
  files. Code can read data without naming it, and a model may have met the data in its own training.
- **One number per run** leaves out the chance choice of items: the interval is then about this final set and not
  about all data like it. A small final set makes this matter more (the CPU demo's has 397 images). Per-item scores
  remove this limit (section above).
- **Rare bad runs** are missed by few reruns on the final set exactly as on the validation set (replicate.md).
- **A seal made after the run** cannot show that the loop did not read the data. The report says when the seal was
  made.
- The split adds up by construction. Its parts each carry their own interval; the intervals do not add.

## Where the formulas were checked

- Welch's comparison: as in replicate.md (NIST handbook section 1.3.5.3, read 1 Dec 2026).
- The split and the paired interval are this project's own construction. They are tested on synthetic loops where
  each part is known: only run noise (the claim shows as seed luck), only a fit to the validation items (it shows as
  fitted, to within 0.0005 of the planted value), and a planted true gain (the interval for F contains it).
- Why a reused set needs this: Dwork et al. (2015), "The reusable holdout"; Blum and Hardt (2015), "The Ladder"
  (both read in their HTML versions for the survey). A published example of a search that passed on its search
  sample and partly failed on a holdout scored once: Shin, arXiv 2603.17381.
