# didithold

**Your agent loop says it found a gain. Did it hold?**

[![tests](https://github.com/RuikunWang506/didithold/actions/workflows/tests.yml/badge.svg)](https://github.com/RuikunWang506/didithold/actions/workflows/tests.yml)

An autoresearch-style loop changes something, runs a test, keeps the change if the score got better, and repeats,
often a hundred times overnight. In the morning it reports "baseline 0.156, best 0.063". `didithold` reads the loop's
own record, runs the winner again, and reports how much of that gain comes back.

![didithold: 65% held on 100 reruns | 100+ tries](https://img.shields.io/badge/didithold-65%25%20held%20on%20100%20reruns%20%7C%20100%2B%20tries-blue)

## One run, start to finish

A 100-try loop on a small digits classifier, searched the way an autoresearch agent searches, then checked. Run 100
more times each, the winner gave back **65% of the gain the loop claimed** (95% interval: 50% to 79%). Every number
is from [`docs/demo/cpu_loop`](docs/demo/cpu_loop/README.md); the loop and ten reruns take fifteen minutes on a
laptop.

| | Baseline loss | Winner loss | Loss cut by |
|---|---|---|---|
| What the loop logged (one run each, its own seed) | 0.156 | 0.063 | 59% |
| Run again, 100 fresh seeds | 0.163 | 0.104 | 37% |
| Run again, 10 fresh seeds | 0.165 | 0.081 | 51% |
| Those 10 runs, on images the loop never saw | 0.119 | 0.057 | 52% |

- **The gain is there, and smaller than claimed.** It shows on rerun and on unseen data, and it is not a fit to the
  validation set. The tool's word for this is `holds in part`.
- **The logged score was the lucky kind.** The loop kept its winner on a single run of 0.063. In 100 more runs of the
  same code, 3 were that good, and 9 were worse than where the loop started.
- **Ten reruns gave the right direction and the wrong size** (91% of the claim, where 100 reruns give 65%). The
  winner is an unsteady setting, and ten runs happened to miss most of its bad ones. The tool prints every rerun,
  the median and the worst run for this reason, and says what ten reruns cannot see.
- **The loop itself could not see most of its own steps.** 15 of its 16 kept changes were each too small for one
  run against one run to tell from noise.

![The report card from the 10 reruns and the final test](docs/assets/report-card.svg)

The card above is the tool's own picture of the 10-rerun check with the final test.

The loop here is a scripted random search, not a language model, and its baseline was untuned. It shows the tool
working on real training runs. It says nothing about how much of any particular agent's gains hold.

## What it checks

| | Check | How |
|---|---|---|
| 1 | Every try counted | reads the loop's log and git history, and names what the log leaves out |
| 2 | Rules before results | were the files that define the test left alone during the run |
| 3 | Can the test tell | reruns the baseline to measure how much one run's score moves by itself |
| 4 | Did the winner hold | reruns the winner and the baseline with fresh seeds |
| 5 | Final test, used once | scores those reruns on data the loop never saw, and records that the data has been used |

Each check ends in one of six words:

| Word | Meaning |
|---|---|
| `holds` | the check found what the claim needs |
| `holds in part` | more than zero came back on rerun, and clearly less than was claimed |
| `does not hold` | the check found the opposite |
| `could not tell` | the test was too weak to say; this is not evidence against the claim |
| `not valid` | the check's own rules were broken (the final set used twice, more looks at the reruns than planned); this says nothing about the gain either way |
| `not checked` | the check was not run |

The report never says a result is real or fake.

## Install

didithold is a command-line tool for Python 3.11 or later. It installs with [uv](https://docs.astral.sh/uv/) or
[pipx](https://pipx.pypa.io/):

```bash
uv tool install git+https://github.com/RuikunWang506/didithold@v0.1.2
```

```bash
pipx install git+https://github.com/RuikunWang506/didithold@v0.1.2
```

Or with the install script, which runs one of those two commands for you. Read it before you run it; it is short:

```bash
curl -fsSL https://raw.githubusercontent.com/RuikunWang506/didithold/v0.1.2/install.sh -o install.sh
```

```bash
sh install.sh
```

Then check the statistics on your own machine (about ten seconds):

```bash
didithold selftest --quick
```

It is not on PyPI. A package called `didithold` anywhere else is not this one.

## Quick start

In the repository your loop ran in (this reads `results.tsv` and git, and runs nothing):

```bash
didithold audit
```

To run the winner again, say how one variant is run and how its seed is set. For karpathy/autoresearch:

```bash
didithold replicate --command "uv run train.py" --score-pattern '^val_bpb:\s*([0-9.]+)' --seed-how patch --seed-file train.py --seed-pattern 'manual_seed\((\d+)\)'
```

That makes 20 runs (10 of the baseline, 10 of the winner) in temporary checkouts. Your branch is not touched. The
report lands in `.didithold/`: `report.md`, `report.json`, `report-card.svg` and `badge.json`.

> **Reruns run the agent's code.** `replicate`, `noise` and `final` check out the baseline and the winner and run
> them with your command. That is code an agent wrote, often many changes nobody has read. Run these commands where
> the loop itself ran (the same sandbox or container, with the same limits), and never with credentials or network
> access the loop did not have. The tool shows what it will run and asks before starting; `--yes` skips that
> question. `audit`, `ledger`, `report` and `seal` only read files and git, and run nothing.

`didithold init` writes these settings to `didithold.toml` so that the commands need no flags. Commit that file
before a loop starts and check 2 reports the run as pre-registered.

Loops it reads today: karpathy/autoresearch (`results.tsv`), the uditgoenka/autoresearch skill for Claude Code and
Codex (checked against ten real logs, see [`docs/adapters.md`](docs/adapters.md)), and any CSV, TSV or JSONL file
with a score column.

## A second example: reading a published run without running it

`didithold audit` on the published overnight run in karpathy/autoresearch (branch `exp/H100/mar8`), log and git
only ([write-up](docs/demo/published_log_audit.md)):

- 124 scored tries and 1 crash in the log; 22 kept. One more try is on the branch and not in the log.
- Luck alone would produce the claimed gain (0.028) only if one run's score moved by about 0.011 from run to run.
  The log's single pair of runs that differ only in the seed suggests about 0.0005. That points away from luck, but
  one pair cannot rule luck out by itself, and the run has not been rerun.
- If that noise value is right, at least 18 of the 22 kept steps were each too small for one run to tell from
  noise. That is not the same as being luck: it means the loop could not check them with one run.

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

## Check the checker

```bash
didithold selftest
```

This runs the known-answer checks on your machine and prints the measured error rates, including one limit the tool
is known to have. Every statistic has a short note in [`docs/methods`](docs/methods): what it is, the formula, its
assumptions, and where the formula was checked. The design is in [`docs/SPEC.md`](docs/SPEC.md).

## Related work

[`docs/PRIOR_ART.md`](docs/PRIOR_ART.md) lists what already exists, with sources. The closest: two single projects
that built most of this by hand for one task (rgbussell/hippocampus-autoresearch, Tdeniz1/crypto-autoresearch); a
study of keep rules under noise (Jalaian and Dasari, NeurIPS 2026 workshop); a holdout scored once after an agent
search (Shin, arXiv 2603.17381); and work finding that research agents overfit their validation sets less than one
might fear (Bertran, Roth and Wu, arXiv 2606.11045).

## Status and licence

Version 0.1.2, an early release. The statistics are tested against known answers and were checked by an independent
review (`docs/REVIEW.md`); the tool has been run end to end on one small loop and on one published log. It has not
yet been run on a loop driven by a language model. Reports of wrong numbers are the most useful issues.

Licensed under the Apache License, Version 2.0. See [`LICENSE`](LICENSE).
