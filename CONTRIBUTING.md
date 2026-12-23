# Contributing

Thank you for looking. This tool judges other people's numbers, so one wrong formula would end its usefulness. The
rules below are there for that reason.

## Reporting a wrong number

This is the most valuable report you can make. Open an issue with the "A number looks wrong" template and include
the input (or a small made-up one that shows the same thing), what the tool printed, and what you expected and why.

## Rules for changes

1. **Every statistic gets a method note and known-answer tests.** A note in `docs/methods/` says what the statistic
   is, gives the formula and its assumptions, and names where the formula was checked. Tests in `tests/` run it on
   inputs whose right answer is known: noise with nothing in it must be called nothing at the stated rate, and a
   planted effect of known size must be found.
2. **Say what was actually read.** If a formula was checked against a handbook page and not the original paper, the
   note says so.
3. **The report never says a result is real or fake.** It says what a check found and what the check cannot see.
   "Could not tell" stays separate from "does not hold".
4. **A limit found is a limit written down**, with a test that documents it. `docs/methods/replicate.md` has an
   example.
5. **Write fresh code.** Do not copy from GPL or AGPL projects. Other packages may be used in tests as a cross-check.
6. **No private or licensed data in the repository.** Demos use made-up data, public toy tasks, or public data whose
   terms allow it. Link to someone else's log; do not copy it unless its licence allows.
7. **Plain words first, numbers second.**

## Licence

The project is under the Apache License, Version 2.0. By contributing you agree that your contribution is under the
same licence (section 5 of the licence says this).

## Adding an adapter for another loop

An adapter says where a loop writes its tries, which column is the score and which way is better, how kept and
discarded tries appear in git, and which files define the test. Please include a real log from that loop (with its
licence) or a fixture written to its documented format, and say which of the two it is.

## Running the tests

```bash
uv sync
```

```bash
uv run pytest -n auto --dist worksteal
```

```bash
uv run didithold selftest
```

The demo in `examples/cpu_loop` needs scikit-learn: `uv sync --group demo`.
