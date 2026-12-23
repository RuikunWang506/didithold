# didithold

**Your agent loop says it found a gain. Did it hold?**

[![tests](https://github.com/RuikunWang506/didithold/actions/workflows/tests.yml/badge.svg)](https://github.com/RuikunWang506/didithold/actions/workflows/tests.yml)

Autoresearch-style loops change something, run a test, keep the change if the score got better, and repeat, often a
hundred times overnight. The best of a hundred scores is partly luck. `didithold` runs the winner again and tells you
how much of the gain comes back.

```text
Answer       About 65% of the claimed gain came back when the same code was run again.
How sure     The likely range is 50% to 79% of the claimed gain (95% interval, 100
             runs of each version). The winner is less steady than the baseline, so
             look at its worst run.
Next         If you kept back data the loop never saw, test the winner on it once.
             Start by naming that data:

             didithold seal --what "describe the held-back data"

Claimed      val_loss 0.1557 -> 0.06326, after at least 100 scored tries
Run again    val_loss 0.1632 -> 0.1035 on average; the winner's worst run 0.6227

1. Every try counted                      holds
2. Test left alone during the run         holds
3. Loop could tell its steps from noise   could not tell
4. Winner held when run again             holds in part
5. Held on unseen data                    not checked

Full report: .didithold/report.md
```

That is a real run: a 100-try loop on a small digits classifier, driven by a simple script and not by a language
model. On average, a third of the gain in its log was gone when the same code ran again
([details](docs/demo/cpu_loop/README.md)).

## Install

You need Python 3.11 or later and [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/).

```bash
uv tool install git+https://github.com/RuikunWang506/didithold@v0.2.0
```

With pipx, use `pipx install` and the same address. There is also a short [install script](install.sh) that picks one
of the two for you. didithold is not on PyPI; a package with this name there is not this one.

## Use

In the folder your loop ran in:

**1. Read the log.** This runs nothing.

```bash
didithold audit
```

**2. Set up how to run the code again.** It asks a few questions, once, and can test your answers.

```bash
didithold init
```

**3. Run the winner and the starting version again,** 10 times each, with new random seeds.

```bash
didithold replicate
```

It first does one trial run, shows the score it read and how long everything will take, and asks before going on. You
get a short answer in the terminal and a full report in `.didithold/report.md`.

> **Step 3 runs code an agent wrote.** Do it where the loop itself ran, in the same sandbox or container, and without
> passwords or keys the loop did not have. Your branch is not touched.

## Which loops it reads

- [karpathy/autoresearch](https://github.com/karpathy/autoresearch) and loops that keep the same `results.tsv`
- the [uditgoenka/autoresearch](https://github.com/uditgoenka/autoresearch) skill for Claude Code and Codex
- any other loop with a CSV, TSV or JSONL log that has a score column; to run it again, the log must also name the git
  commits

## What it checks

1. **Every try counted.** Does the log agree with git, and what does it leave out?
2. **Test left alone.** Did the files that define the test change during the run?
3. **Steps against noise.** Were the loop's steps bigger than the score's own random movement?
4. **Winner held.** How much of the gain comes back when the winner runs again?
5. **Unseen data, once.** If you kept some data back, is the gain there too?

It never says a result is real or fake. It says what came back, how sure that is, and what it cannot see: tries nobody
logged, rare bad runs that ten repeats can miss, and a score that was gamed without touching the test files.

## More

- [Guide](docs/guide.md): what each answer means, the final test, planning ahead, limits
- [GitHub Action](docs/github_action.md): run the audit on every push
- [How the statistics work](docs/methods), and an [independent review](docs/REVIEW.md) of them; `didithold selftest`
  checks them on your machine
- [Related work](docs/PRIOR_ART.md)

**Status:** version 0.2.0, early. It has been run end to end on small test loops and has read one published
autoresearch log. It has not yet been run on a loop driven by a language model. If a number looks wrong, please
[open an issue](https://github.com/RuikunWang506/didithold/issues).

Apache License 2.0.
