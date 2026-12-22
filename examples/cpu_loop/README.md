# A free end-to-end demo: a small keep-or-discard loop on a CPU

This folder holds a small training task and a scripted loop that searches it the way an
autoresearch agent does. `didithold` then audits the loop's own record and runs the winner again.

## Protocol (written and committed before the first run, 1 Dec 2026)

| Item | Value |
|---|---|
| Task | classify the handwritten digits that ship with scikit-learn; 1,000 training images, 400 validation images, 397 held back |
| Metric | validation loss (cross-entropy), lower is better, one run per try |
| Fixed | `task/prepare.py`: the split, the metric, the budget of 30 passes over the training data |
| Editable | `task/train.py`: seven hyperparameters. The training seed stays at 42. |
| Loop | `hillclimb.py`: change one hyperparameter one step, commit, run, keep if the validation loss went down, else `git reset`. 100 tries, proposer seed 0, no setting scored twice. If every one-step change has been scored already, change two at once (added after the first attempt, see below). |
| Audit | `didithold audit`, then `didithold replicate` with 5 reruns of the baseline and of the winner (the default when this was written; it is 10 now, so the command below passes `--runs 5`), seeds changed by patching `SEED` in `train.py` |
| Reported | whatever the first complete run gives. The loop and the reruns are run once. |
| Afterwards, labelled as such | 100 reruns of each variant, to see how close 5 reruns came. A real loop could rarely afford this. |

**Deviation from the protocol, 1 Dec 2026.** The first attempt hung after 37 tries: the loop had scored every one-step
change from its current settings and, being forbidden to score a setting twice, had nothing left to propose. That was
a fault in the loop script. It was fixed (the row marked above) and the loop was started again from scratch with the
same proposer seed. Nothing from the first attempt was looked at except the number of rows, and nothing from it is
reported.

## Protocol for the final test (written and committed before it was run, 1 Dec 2026)

| Item | Value |
|---|---|
| Final set | the 397 images that `prepare.py` holds back as the split named `final`. The loop's `train.py` never reads it, and nobody has scored anything on it. |
| Seal | `didithold seal`, made after the loop ran, with the split's name as a token to look for in the run's code |
| Test | `didithold final` with the default 10 reruns of the baseline and of the winner (seeds 1001 to 1010), each scored on the validation set and on the final set by `final_eval.py` |
| Used | once |
| Already known | the validation scores for these 20 runs (they are the first 10 of the 100 reruns above). The final-set scores are not known. |
| Reported | whatever comes out, with the three-way split |
| Known limit | 397 images is a small final set. The interval covers run-to-run noise, not the chance choice of those images. |

What this demo is not: the proposer is a random one-step search, not a language model, and the
task is tiny. It shows the tool working end to end on real training runs; it says nothing about
how much of any particular agent's gains hold.

## Run it

```bash
uv run --group demo python examples/cpu_loop/hillclimb.py /tmp/cpu_loop
```

```bash
uv run --group demo didithold replicate --repo /tmp/cpu_loop --metric val_loss --direction lower --command "python train.py" --score-pattern '^val_loss:\s*([0-9.]+)' --seed-how patch --seed-file train.py --seed-pattern 'SEED = (\d+)' --runs 5 --yes
```

The data is loaded from scikit-learn at run time and is not copied into this repository.
