# Plan: decisions and status

Name: **didithold** (chosen by the owner on 1 Dec 2026; nothing registered or published). The folder keeps its
working title, `agent-referee`. Last updated 1 Dec 2026.

## Status

| Phase | State |
|---|---|
| Setup | done |
| 0. Prior art, the gap, a name | done: `docs/PRIOR_ART.md` |
| 1. Spec | done, with the owner's answers applied: `docs/SPEC.md` |
| 2. Core (v0.1) | **built**; what is still open is listed below |
| 3. A real demo | **two free demos done**, the second through all five checks: `docs/demo/` |
| 4. Trading mode | parked by the owner |
| 5. Make it spread | **published on GitHub** on 21 Dec 2026 (public repository, release, install script); the launch note is not posted |
| 6. Use on the owner's own work | not started; the owner's call |

### What is built

| Piece | State | Where |
|---|---|---|
| Check 1, try ledger (log reader, counts, reconciliation with git) | built, tested | `src/didithold/ledger.py` |
| Adapters | karpathy/autoresearch; generic CSV, TSV, JSONL; the uditgoenka skill, corrected against ten real logs (`docs/adapters.md`) | `src/didithold/ledger.py` |
| Check 2, rules before results (from git) | built, tested | `rules.py` |
| Check 3, noise | built, tested | `stats.py`, `docs/methods/noise.md` |
| Check 4a, luck benchmark | built, tested | `stats.py`, `docs/methods/luck_benchmark.md` |
| Check 4b, replicate (reruns in temporary worktrees) | built, tested | `rerun.py`, `stats.py`, `docs/methods/replicate.md` |
| Check 5, the final test used once (seal, one use, three-way split, per-item scores) | built, tested | `final.py`, `docs/methods/final_test.md` |
| Report card (Markdown and JSON) | built for all five checks; shows every rerun, the median and the worst run | `report.py` |
| Commands | `init`, `ledger`, `audit`, `report`, `noise`, `replicate`, `seal`, `final`, `selftest` | `cli.py` |
| Badge (shields.io endpoint JSON, one neutral colour) | built, written with every report | `report.py` |
| Self-test (known-answer checks on the user's machine, including one known limit) | built | `selftest.py` |
| Report-card picture (SVG, one neutral palette), written with every report | built | `card.py` |
| Synthetic loops with known answers | built; used by the tests | `simulate.py` |

### Still open in v0.1

1. The skill's `fork` rows: none of the ten real logs read has them, so that part of the adapter still rests on
   the documentation.
2. The karpathy/autoresearch final-test recipe (a shard the loop never used). Needs a GPU to try. Its metric, bits
   per byte, is a ratio of sums, so per-item scores would not average to the run's score; the tool would say so and
   fall back to one number per run.
3. Per-item scores for items that are not independent (many items cut from one document): needs a clustered version.
4. A sequential test for the reruns that is valid at every stopping time, in place of counting planned looks.
5. A run on a loop driven by a language model. This is the largest gap: the tool has never met one.

Phase 5 is drafted (`README.md`, `action.yml`, `docs/github_action.md`, `CONTRIBUTING.md`, `.github/`,
`docs/launch/LAUNCH_NOTE.md`); see "Waiting on the owner".

### Parked by the owner

Live mode, guard mode, the reviewer, and the trading-mode statistics.

## The independent review (`docs/REVIEW.md`, at commit `7397d18`)

A separate session reviewed the statistics on 1 Dec 2026. It found the arithmetic right and several statements
around it wrong. Its numbers come from `docs/checks/review_probes.py`.

| # | Finding | State |
|---|---|---|
| 1 | Check 3 could say `holds` when almost every decision was inside the noise | **fixed 2 Dec**: decided on the steps |
| 2 | The luck benchmark assumes every try is as noisy as the baseline | **fixed 2 Dec**: uses the noisier of baseline and winner (good side), says the assumption, documents the rates |
| 3 | The "cautious lower figure" was not cautious | **fixed 2 Dec**: replaced by a real lower bound, shown only without reruns |
| 4 | `holds` means "more than zero came back"; the lead badge shows the size the README calls wrong | **fixed 2 Dec**, the owner's wording: a new verdict `holds in part`; every badge names its number of reruns; the README leads with the 100-rerun figure |
| 5 | Looks at the reruns were not counted | fixed 1 Dec (planned looks); the stated confidence now matches the level used |
| 6 | The step threshold treated a measured noise as exact | **fixed 2 Dec**: Student's t |
| 7 | Both variants were rerun with the same seeds | **fixed 2 Dec**: separate seeds, drawn at random and saved |
| 8 | The interval for the noise is 95% only for normal noise | **fixed 2 Dec**: the report says so; the limit is documented with numbers |
| 9 | The confirmable gain is a little optimistic for few reruns; the report can advise 2 reruns | **fixed 2 Dec**: never optimistic now (real power 0.80 to 0.86 for 5 or more reruns); advice starts at 3 |
| 10 | Expected luck slightly understated (bias of the measured noise) | **fixed 2 Dec**: corrected by the usual factor |
| 11 | The "sets are not equally hard" flag uses 2 standard errors for any n | **fixed 2 Dec**: a two-sided t test at 5% |
| 12 | `does not hold` also covers "the procedure was broken" | **fixed 2 Dec**, the owner's wording: a new verdict `not valid` (final set used twice, sealed file changed, more looks than planned); exit code 1 |
| 13 | A one-sided verdict beside a two-sided interval | **fixed 2 Dec**: the interval is named two-sided, and the report explains the case where the two disagree |
| 14 | Say that steps inside the noise are not the share that is luck | **fixed 2 Dec**: the report says it beside the counts; the method note states the independence assumption |
| 15 | Two gaps against the spec; wording in the published-log audit and the README | **fixed 2 Dec**: the citation is in the method note; the spec says the replay of other keep rules is not built, and the report says when a log shows one; the audit, README and launch note lead with "one pair cannot rule luck out" |

## Waiting on the owner

1. **Review of the two demo results** (`docs/demo/`) and of the README's lead. The draft leads with the CPU loop
   (our own run, fully reproducible) and gives the published autoresearch run as a second example.
2. **Before anything is published:**
   - **Publish only the branch `public`, never `main`.** `main`'s history names the three private files (they were in
     `.gitignore` until 1 Dec 2026; names only, never their contents). `public` started on 17 Dec 2026 as one commit
     with the same files as `main` and no history, and it is what https://github.com/RuikunWang506/didithold holds.
     The remote is called `github` and pushes only `public` to its `main`. A local pre-push hook refuses anything
     that carries `main`'s history. To publish later work, commit it on `main`, then add one commit on top of
     `public` with `main`'s files:
     `git branch -f public "$(git commit-tree "$(git rev-parse 'main^{tree}')" -p public -m 'Summary of the change')"`,
     then `git push github`. Tags must point at commits of `public`.
   - The licence file is the standard Apache-2.0 text, with no copyright holder's name filled in.
   - The wording about the published karpathy/autoresearch run in the README and the launch note.
3. **Posting the launch note and registering the name on PyPI.** Not done; yours to do. The GitHub repository is
   public (21 Dec 2026, the owner's decision).
4. **Wording.** Whether public text may say anything about where the design's failure modes came from. Nothing in
   this repository does so far.
5. **A GPU decision, later.** Rerunning a real autoresearch run needs about twenty five-minute GPU runs. Not spent.

## Decisions

### The owner's, 1 Dec 2026

| # | Decision |
|---|---|
| O1 | Name: didithold, for the package and the command. Register and publish nothing. |
| O2 | Scope: v0.1 as recommended, with the replicate result as the headline. |
| O3 | Verdicts at 5% one-sided. |
| O4 | A check that "does not hold" exits with code 1; "could not tell" only with `--strict`. |
| O5 | One neutral badge colour. |
| O6 | No GPU spend. Audit the published log; run a free end-to-end demo on a small CPU loop or an Apple-Silicon port. |
| O7 | Build order: ledger, noise, replicate, then the demo, before any polish. |
| O8 | Commit locally; do not push. |
| O9 | Default number of reruns raised from 5 to 10, after the CPU demo. |
| O10 | Licence: Apache-2.0. Added as `LICENSE` (the canonical text from apache.org) and declared in `pyproject.toml`. |
| O12 | A sixth verdict `holds in part`: the rerun gain is above zero and the whole 95% interval is below the claim. Every badge names its number of reruns. The README leads with the 100-rerun figure. (2 Dec, review finding 4.) |
| O13 | A verdict `not valid` for a broken procedure, with exit code 1. (2 Dec, review finding 12.) |
| O11 | The ignore rules for the three private files moved from `.gitignore` to `.git/info/exclude`, which is local to this machine and never published. A fresh clone elsewhere would not have those rules, and would not have the files either. |

### Made while building (the owner can overrule any of them)

| # | Decision | Reason |
|---|---|---|
| D1 | The rerun is the measurement; the formula is the prediction. | A rerun with fresh seeds needs no model of the search. |
| D2 | **The luck benchmark alone never gives the verdict `holds`.** | Measured on 1 Dec: with heavy-tailed or skewed noise its false-alarm rate is 19% to 67%, whatever the number of reruns. It is safe only in the other direction ("inside luck"). |
| D3 | **Default of 10 reruns** (O9), with every rerun, the median and the worst run shown beside the average, and the smallest confirmable gain always printed. | Welch's t keeps false alarms at or below 5% even with few reruns. Ten reruns confirm gains of about 1.2 times the run noise (five needed 1.9). Neither number gives a trustworthy interval when the winner has rare bad runs, so the report shows the spread and says so. Details in `docs/methods/replicate.md`. |
| D4 | The number of looks at the reruns is stated before the first one (`--looks`, default 1). Each look pools all reruns and is judged at alpha divided by the planned looks; a look beyond the plan gets no verdict. | Measured: two looks at 5% each give 8% false alarms, three give 10%. |
| D5 | Verdict words: `holds`, `holds in part`, `does not hold`, `could not tell`, `not valid`, `not checked`. | "Could not tell" is not evidence against a claim. "Holds in part" (O12) keeps `holds` from meaning "more than zero". "Not valid" (O13) keeps a broken rule apart from evidence that a gain is absent. |
| D6 | The count of tries is a lower bound. | The published run had one try that was never logged. |
| D7 | A discarded row that beat the best, or a kept row that did not, is a note about the loop's keep rule and not a contradiction. | The published run discarded a gain of 0.00003 on purpose. |
| D8 | A commit on the branch with no log row is a note. | It can be an unlogged try or a commit that is not a try. |
| D9 | The winner is the kept row with the best logged score. | That is the number people quote. If the loop ended elsewhere the report says so. |
| D10 | Reruns never reuse the seed written in the loop's code. | The logged scores were picked under that seed. |
| D11 | Statistics are written fresh, with known-answer tests; other packages are used only as checks in tests. | Project rule; keeps AGPL and GPL code out. |
| D12 | Python 3.11 or later; numpy and scipy; `argparse`. scikit-learn only for the demo, as an optional group. | Small and well known. |
| D14 | When the baseline scores differently on the validation and final sets, the middle part of the split is called a difference between the sets, not fitting, and gains are also shown as shares of the baseline. | The CPU demo's final set was easier for every model; the absolute split would have called 25% of the claim "fitted" when the relative gain was the same on both sets. |
| D19 | Check 3 is decided on the steps: `could not tell` when more than half of the claimed gain came in kept steps too small for one comparison to see. | Review finding 1. The cut at one half is the reviewer's suggestion and is the owner's to move. |
| D20 | Step thresholds use Student's t on the degrees of freedom of the noise value, also for `--noise` with `--noise-dof`. | Review finding 6: with 5 reruns the old threshold was crossed 8.8% of the time by two runs of the same code. |
| D21 | The luck benchmark uses the larger of the baseline's noise and the winner's good-side spread, and names its two assumptions. | Review finding 2: unequal noise raised its error from 5% to 15-40%. |
| D22 | No "cautious lower figure". Without reruns of the winner the report gives a real 95% lower bound, not clamped at zero; with reruns, only the rerun's bound. | Review finding 3: the old figure was above the truth in a quarter to a half of loops. |
| D23 | Each variant gets its own rerun seeds, drawn at random and saved; `--seeds-from` makes an audit repeatable. | Review finding 7: shared seeds make the comparison's stated error rate untrue; fixed seeds are knowable in advance. |
| D25 | One trial run of the baseline, as the loop ran it, comes before any batch and is not part of the sample. It stops on a failure or an impossible score. | 0.2.0. A mistyped command cost 20 failed runs, and a score misread by a factor of 100,000 went unnoticed. |
| D26 | A batch in which a whole version gave no score is not a look. | 0.2.0. Otherwise a typo made the corrected run `not valid`. Nothing was compared, so nothing was seen. |
| D27 | The report opens with answer, certainty and next step; the terminal shows the short version. Rare options are behind `--help-all`. | 0.2.0, from trying the published version as a new user. |
| D24 | Changes are staged file by file, never with `git add -A`. | On 1 Dec that command swept the two review files into commit `6c0da31` unnoticed. |
| D18 | Per-item scores change only the uncertainty of the final gain, never the gain itself. | The three-way split must still add up, and the reported score need not be a plain average of item scores. If the two disagree by more than 1% the items are not used and the report says so. |
| D16 | A log with several baseline rows is split into segments, and a report covers one segment (the largest by default). | Real logs of the skill re-measure their starting point when conditions change; a gain taken across that point compares scores on different scales. |
| D17 | Rows that measure an unchanged state (`no-op`, `verify`) are not tries. | Nothing could have been kept from them. They are listed, because they show the score's own movement. |
| D15 | A use of the final set is recorded before its runs start. | An interrupted look still counts. |
| D13 | The free end-to-end demo is a small CPU loop with a scripted proposer, not an Apple-Silicon port of autoresearch. | A port needs a third-party repository, hours of runs, and an agent to drive it, which costs model usage. The CPU loop costs nothing and its protocol was committed before the run. The port stays an option. |

## Name candidates considered

`didithold` (chosen), `lucktax`, `netofluck`, `tryledger`, `loopref`: all free on PyPI on 1 Dec 2026, and no GitHub
repository or account of the first four names existed. Dropped: `agent-referee` and `referee` (a PyPI package of
September 2026; softwaredoug/referee, 21 November 2026), `nofluke`, `afterluck`, `holdsup`, `winnerscurse`,
`linesman`, `bestofn`, `onelook`, `sober`, `refereed`.

## Risks

- **The effect may be small on some loops.** That is a finding. The report says what was measured.
- **Reruns cost compute**, and five of them often cannot tell. The tool prints what they could confirm.
- **Non-normal noise.** The luck benchmark is not robust to it (D2). The rerun check keeps its false-alarm rate, but
  its interval for the size of a gain is too narrow when the winner has rare bad runs (found in the CPU demo).
- **Seeds.** Each loop sets its seed differently; the adapter must change it and nothing else.
- **Licences.** karpathy/autoresearch has no licence file. Its log is linked, never copied.
- **A crowded year.** About 40 small backtest checkers in 2026; a "referee" for ranking loops appeared on 21 Nov.
