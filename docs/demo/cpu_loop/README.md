# Demo 2: a 100-try loop on a CPU, audited and rerun end to end

Date: 1 Dec 2026. Cost: nothing (about 15 minutes on one laptop). The task, the loop and the protocol are in
`examples/cpu_loop/`, and the protocol was committed before the first run (commit `4434a88`; one fault in the loop
script was fixed before the run reported here, commit `2b02be0`, as recorded in that folder's README).

**What it is.** A small neural network classifies handwritten digits. A scripted loop changes one hyperparameter at a
time, runs once with the training seed fixed at 42, and keeps the change if the validation loss went down: the
protocol of karpathy/autoresearch, with a random proposer in place of an agent. 100 tries.

**What it is not.** The proposer is not a language model and the task is tiny. The baseline was untuned, so large
real gains were available, unlike an autoresearch baseline. This shows the tool working on real training runs. It
says nothing about how much of any agent's gains hold.

## The result under the protocol (5 reruns each)

`report_5_reruns.md` is the report as the tool wrote it.

- **Claimed:** validation loss 0.1557 at the baseline, 0.0633 at the winner: a gain of 0.0924, after 100 scored tries
  (16 kept, 84 discarded). Log and git agree.
- **On rerun:** 0.0860 of it (93%) came back. At least 0.0787 (85%) with 95% confidence. Interval 0.0768 to 0.0953.
- **Noise:** one run of the baseline moves by about 0.0075. A single comparison can see a step of 0.017 or more; 15
  of the 16 kept steps were smaller than that.
- **Verdict:** check 4 `holds`.

## What 100 reruns each showed afterwards

The protocol set aside a look that a real loop could rarely afford: 100 reruns of each variant
(`report_100_reruns.md`). The seeds include the 5 used above.

| | 5 reruns each | 100 reruns each |
|---|---|---|
| Baseline, average loss | 0.1628 | 0.1632 |
| Winner, average loss | 0.0768 | 0.1035 |
| Winner, spread of one run (standard deviation) | 0.0042 | 0.0674 |
| Gain that came back (average) | 0.0860, or 93% | 0.0597, or 65% |
| 95% interval for that gain | 0.0768 to 0.0953 | 0.0462 to 0.0731 |

**The 5-rerun interval missed.** Its low end (0.0768) is above the whole 100-rerun interval. The verdict `holds` was
right: the gain is clearly above zero either way. The size was wrong: 93% against 65%.

**Why.** The winner is an unstable setting (a high learning rate with small batches). Most of its runs are good; some
are bad:

| The winner's 100 reruns | |
|---|---|
| Median loss | 0.0834 |
| Runs with a loss above 0.10 | 27 |
| Runs worse than the baseline's logged 0.1557 | 9 |
| Worst run | 0.6227 |
| Runs as good as the logged 0.0633 or better | 3 |

The five official seeds happened to give five good runs. The chance of that was about one in five. The average of
five good runs says nothing about the bad ones.

**Two honest summaries of the same winner:**

- In a typical run (the median) it gives a gain of 0.0788, or 85% of the claim.
- On average it gives 0.0597, or 65%, because about one run in eleven is worse than the baseline.

**The logged score was the luckiest kind.** The loop's log says 0.0633 for the winner. Only 3 of its 100 reruns were
that good. The loop kept this setting on the strength of one run that sat in the best 3% of what the setting does.

## What this means for the tool

1. **The rerun check did its main job.** It said the gain is there, and it is.
2. **The interval from 5 reruns cannot be trusted for the size of the gain when the winner has rare bad runs.**
   Drawing 5 of these 100 reruns at random, the 95% interval contains the 100-rerun gain only 74% of the time. With 10
   reruns it is 78%, with 20 it is 84%, with 30 it is 88%. The study that justified the default of 5
   (`docs/methods/replicate.md`) tested the false-alarm rate when nothing differs, and noise of the same shape for
   both variants. It did not test a winner with rare bad runs. That was a gap in the study, found here.
3. **A loop that keeps the best single run selects for unstable settings.** A setting with a wide spread has more
   chances of one very good run. This is the same effect as luck in the seed, seen from the other side.
4. **What was changed because of this (same day).** The owner raised the default from 5 to 10 reruns. The report
   now shows every rerun, the median, the best and the worst run of each variant, and the gain in a typical run, and
   it states in its limits how often a one-in-ten failure would go unseen.

## What the new default shows on the same runs

`report_10_reruns_from_saved.md` is the report built from the first 10 of the saved reruns of each variant (seeds
1001 to 1010, the seeds the new default would use). No new runs were made.

- 91% came back; interval 0.0750 to 0.0939. **This still misses the 100-rerun value of 0.0597.**
- The winner's ten reruns, best first: 0.069, 0.071, 0.076, 0.076, 0.076, 0.076, 0.077, 0.083, 0.091, 0.110. One of
  the bad runs is in view, a mild one.
- So ten reruns do not rescue this case. What the new report adds is the list itself: a reader sees 0.110 beside a
  median of 0.076 and has a reason to ask for more reruns. That is a hint. The 27 bad runs in 100 only show with many
  more reruns.

## The final test (run once, under a protocol committed first)

`report_final_test.md` is the report. The final set is the 397 images that `prepare.py` holds back. It was sealed
after the loop ran (`final_seal.json`), then used once: 10 reruns of the baseline and of the winner, each scored on
both sets. The protocol was committed before the test (commit `7051ad6`).

| | Baseline | Winner | Gain | As a share of the baseline |
|---|---|---|---|---|
| Logged by the loop (validation set, seed 42) | 0.1557 | 0.0633 | 0.0924 | 59% |
| Rerun, validation set (10 fresh seeds) | 0.1650 | 0.0806 | 0.0844 | 51% |
| Rerun, final set (the same 10 runs) | 0.1185 | 0.0573 | 0.0612 | 52% |

- **Verdict: `holds`.** On data the loop never saw the gain is 0.0612, at least 0.0535 with 95% confidence.
- **Nothing was lost to fitting the validation set.** As a share of the baseline the gain is 51% on the validation
  set and 52% on the final set.
- **The absolute split would have misled.** The final set is easier for every model: the baseline scores 0.1185 on
  it against 0.1650. In absolute terms the gain "fell" from 0.0844 to 0.0612, and the first version of the report
  labelled that 25% of the claim as "fitted to the validation set". It is a difference between the two sets. The
  report now checks whether the baseline scores the same on both, and when it does not, it says so and shows the
  shares above. This was fixed after the test ran, without running it again: the report was rebuilt from the saved
  runs.
- **Checks 1 and 2 hold:** 100 tries counted, log and git agree, `prepare.py` unchanged over the 16 commits of the
  run, no mention of the final split in the run's code. No protocol was committed before the loop ran.
- **The same blind spot applies.** These are the first 10 of the 100 reruns. From the 100 it is known that the
  winner's average validation loss is 0.1035, not 0.0806, because of its rare bad runs. Ten runs on the final set
  cannot see those either. The final test answers "is the gain there on unseen data" (yes). Its size is the size in
  runs like these ten.

## After the independent review (2 Dec 2026)

An independent review of the statistics (`docs/REVIEW.md`) recomputed this demo's figures from the saved runs and
found them correct. It also found that some of what the report *said* about them was not. `report_final_test.md`
and the report card were rebuilt from the saved runs with the corrected tool. No run was repeated and the final set
was not used again. What changed in this demo's report:

- **Check 3 is now `could not tell`, where it said `holds`.** 15 of the 16 kept steps were too small for one
  comparison to see, and they carry 71% of the claimed gain. The old rule compared the noise with the total gain.
- **The step threshold is higher**: 0.0189 with 10 reruns, where it was 0.0170, because the noise is measured and
  not known. 45 of 84 discarded tries now count as too close to call, where it was 42.
- **The interval for the noise says "if the noise is normal".**
- **The luck figure names its assumptions** (normal noise, the same for every try) and which noise it used.
- Checks 1, 2, 4 and 5 are unchanged for the 10-rerun report.
- **The 100-rerun look would now read `holds in part`**, a word added the same day: 65% of the claim came back, and
  the claim is above the whole interval (50% to 79%). `report_100_reruns.md` is kept as it was written and says
  `holds`.

Two things the review measured on this demo and that the reports here do not show, because these runs were made
before the changes: the baseline and the winner were rerun with the same seeds (correlation across seeds -0.19; the
paired and unpaired intervals agree, so the figures stand), and the seeds were 1001 upwards. The tool now gives each
variant its own randomly drawn seeds.

## Files

| File | What |
|---|---|
| `results.tsv` | the loop's own log, 101 rows |
| `kept_commits.txt` | the loop repository's git history (the kept chain) |
| `report_5_reruns.md`, `.json`, `runs_5_reruns.jsonl` | the report under the protocol and its 10 runs |
| `report_100_reruns.md`, `.json`, `runs_100_reruns.jsonl` | the look afterwards and its 200 runs |
| `report_final_test.md`, `.json`, `runs_final_test.jsonl`, `final_seal.json` | the final test: its report, its 20 runs, and the seal with its one use |
| `report_10_reruns_from_saved.md` | the report in today's format from the first 10 saved reruns of each variant |

The 5-rerun and 100-rerun reports are kept as the tool wrote them at the time. `report_final_test.md` is the current
one, rebuilt from the saved runs after the review.

To run it again: `examples/cpu_loop/README.md`. The loop is seeded, so the same 100 tries come out on the same
versions of Python and scikit-learn (here Python 3.12 and the scikit-learn version in `uv.lock`).
