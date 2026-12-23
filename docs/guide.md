# Guide

The [README](../README.md) has the three commands most people need. This page explains the answers and covers the rest.

## Reading the result

The terminal shows an answer, how sure it is, and what to do next. `didithold replicate --full` or
`.didithold/report.md` has the details: every rerun, the intervals, and the limits.

Each check ends in one of six words:

| Word | Meaning |
|---|---|
| `holds` | the check found what the claim needs |
| `holds in part` | more than zero came back on rerun, and clearly less than was claimed |
| `does not hold` | the check found the opposite |
| `could not tell` | the test was too weak to say; this is not evidence against the claim |
| `not valid` | the check's own rules were broken (the final set used twice, more looks at the reruns than planned); this says nothing about the gain either way |
| `not checked` | the check was not run |

"Could not tell" is common and is not bad news. It means the scores move too much from run to run for the number of
runs you made. The report says how many runs a gain of that size would need.

## Setting up reruns

`didithold init` finds the log, asks what it cannot find out, and writes `didithold.toml`. You can edit that file. It
holds four things a rerun needs:

| Setting | What it is | Example |
|---|---|---|
| `command` | runs one version and prints its score | `uv run train.py` |
| `score_name` | the word printed just before the score | `val_loss` for a line like `val_loss: 0.0633` |
| `[run.seed]` | how each run gets a new random seed | see below |
| `[frozen] paths` | files that define the test | `["prepare.py"]` |

**Seeds.** Each run needs a different random seed, or it repeats the same luck. Four ways:

| `how` | For code that | Also set |
|---|---|---|
| `patch` | has the seed written in a file, such as `SEED = 42` | `file` and `pattern`, for example `'SEED = (\d+)'` |
| `env` | reads the seed from an environment variable | `name` |
| `arg` | takes the seed as an option | `arg`, for example `"--seed"` |
| `none` | cannot set a seed, but still varies from run to run | |

`init` finds a seed written in the code by itself. With `patch`, only a temporary copy is changed.

**The trial run.** `replicate` first runs the starting version once, exactly as the loop did. If the command fails, or
the score is nothing like the one in the log, it stops there. The trial is not part of the result. If the number is
right and you want to go on anyway, add `--no-trial`.

**Unusual output.** If no single word comes before the score, use a regular expression with one group around it:
`score_pattern = '...'` in the file, or `--score-pattern`. The group only has to mark where the number starts; the whole number is
read, including forms like `5.0e-05`.

All options, including the rare ones: `didithold replicate --help-all`.

## Decide how often you will look

Adding runs until the answer changes would find a gain sooner or later, even where there is none. So the number of
looks is fixed at the first one. The default is one. To allow a second batch, say so at the start:

```bash
didithold replicate --looks 2
```

A look beyond the plan is reported as `not valid`. A batch in which every run failed does not count as a look.

## The final test

The reruns use the same test data the loop used, so they cannot see a gain that only fits that data. If you kept some
data back that the loop never saw, name it first:

```bash
didithold seal --what "the 397 images in the final split"
```

Then test the winner on it. This needs a command that also prints the score on the kept-back data:

```bash
didithold final --final-command "python final_eval.py" --final-pattern '^final_loss: (\S+)'
```

The kept-back data can be used once. A second use is refused unless you add `--again`, and is then reported. If the
command fails before any final score is printed, the data still counts as unused. If your command also writes one score
per item to the file named in the environment variable `DIDITHOLD_ITEMS`, the interval covers the choice of items too.

## Before a loop starts

Run `didithold init` before the loop and commit `didithold.toml`. Check 2 then reports that the rules came
before the results.

## What it cannot tell you

- **Tries nobody recorded.** The count is a lower bound.
- **Rare bad runs.** A setting that fails one run in ten shows no failure in ten reruns a third of the time.
- **Luck in the choice of test items**, unless you give it a final set. With one number per run, the final test's
  interval is about that final set and not about all data like it; if your final command also writes a score per
  item, the interval covers that too.
- **Whether the final set was truly unseen.** It looks for the set's name in the run's code. It cannot prove the loop
  never read the data.
- **A score gamed without touching the test files.**
- **Anything about noise from the log alone.** Without reruns it says how large the noise would have to be for luck
  to explain the gain, and stops there.

## A second example: reading a published run without running it

`didithold audit` on the published overnight run in karpathy/autoresearch (branch `exp/H100/mar8`), log and git
only ([write-up](demo/published_log_audit.md)):

- 124 scored tries and 1 crash in the log; 22 kept. One more try is on the branch and not in the log.
- Luck alone would produce the claimed gain (0.028) only if one run's score moved by about 0.011 from run to run.
  The log's single pair of runs that differ only in the seed suggests about 0.0005. That points away from luck, but
  one pair cannot rule luck out by itself, and the run has not been rerun.
- If that noise value is right, at least 18 of the 22 kept steps were each too small for one run to tell from
  noise. That is not the same as being luck: it means the loop could not check them with one run.

## Exit codes

For scripts: 0 no check failed; 1 a check `does not hold` or is `not valid`; 2 it could not start; 3 it refused or you
said no; 4 the trial run or a rerun failed. `--yes` skips the questions, and `--strict` turns `could not tell` into 1.
