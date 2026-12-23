# Log

One entry per working day. Newest first.

## 23 Dec 2026

**The owner asked:** whether the published version is usable and easy to understand; then for all five improvements
that came out of trying it as a new user, released as v0.2.0.

**Found by trying v0.1.2 as a stranger**

- The score pattern in the README read `5.0e-05` as 5.0, with no warning. The report said 3,747,333% came back.
- A mistyped command failed 20 times before anything was said. Those failures also counted as the one planned look, so
  the corrected run would have been `not valid`.
- Setting up a loop other than karpathy/autoresearch needed a regular expression and a seed method, and the help
  listed over 20 options at once.
- The report opened with dense sentences and did not say what to do next.

**Done**

- Scores are read whole. One trial run comes first and stops on a failure or an impossible score.
- `didithold init` asks its questions, finds the seed in the code, and can find the score's name by matching the
  output with the log.
- The report opens with the answer, how sure it is, and the next command. The terminal shows a short version.
- The README is about a third of its former length; the rest is in `docs/guide.md`.
- The tests run in about 80 seconds, down from over six minutes: one integral is now cached, and they run in parallel.

## 21 Dec 2026

**The owner decided:** publish on GitHub with an installer: the install script plus uv or pipx, a public repository
named `didithold` on the owner's account, public from the first push.

**Done**

- `install.sh`, an Install section in the README, version numbers, authors and URLs.
- https://github.com/RuikunWang506/didithold: created public; `public` pushed as its `main`; tags `v0.1.0` and `v0`;
  a GitHub Release with the wheel and the source archive.
- A local pre-push hook that refuses anything carrying `main`'s private history; a remote `github` that pushes only
  `public`.

**Went wrong**

- **v0.1.0 does not start on Python 3.11**, which it claims to support. One line in `didithold init` used a backslash
  inside an f-string expression, which Python allows only from 3.12. The test suite and my install checks ran on
  newer Pythons; the first CI run on GitHub, which tests 3.11, caught it. Fixed, tested on 3.11 and released as
  v0.1.1; the v0.1.0 release notes say it is broken on 3.11.
- **The next CI run found a second bug.** Rerun batches were named to the second, so two `replicate` runs started
  within one second shared a name, and the second, unplanned look was not counted: it could say `holds` where it
  should say `not valid`. GitHub's machines are fast enough to hit it in the tests; mine were not. Batch names now
  carry microseconds and are never reused; a test freezes the clock to check it. Released as v0.1.2.

## 17 Dec 2026

**The owner asked:** whether the project is ready for GitHub; then for two of the fixes listed in the answer.

**Done**

- The README's quick start warns that `replicate`, `noise` and `final` run code an agent wrote, and should run in the
  loop's own sandbox without credentials it did not have. The command line says the same before it starts.
- A branch `public` with one commit, the same files as `main`, and no history. Checked: nothing reachable from it
  names the private files. `main` and its history were not changed.

**Still before publishing** (`docs/PLAN.md`): the repository's name and the placeholders that depend on it, authors
and URLs in `pyproject.toml`, a first run of the GitHub Action on GitHub.

**Before a launch post:** a result on a real agent loop, and an independent review of the parts the statistics review
did not cover (ledger, rules check, git handling, adapters).

## 2 Dec 2026

**The owner asked:** read the independent review (`docs/REVIEW.md`), fix findings 1 to 3, then 6 to 8, each with the
test the review names; bring findings 4 and 12 back as wording decisions; commit the two review files as they are.

**Done**

- Findings 1, 2, 3, 6, 7 and 8 fixed, each with its test (`docs/PLAN.md` has the table).
- The review's note on counted looks: "at least X with 95% confidence" now states the level the bound was computed
  at (97.5% for two planned looks).
- The CPU demo's current report and the report card were rebuilt from the saved runs. Its check 3 is now
  `could not tell`. No run was repeated; the final set was not used again.
- The published-log audit shows its step counts both ways: the noise taken as exact (18 of 22 kept steps too small
  to see), and allowing for the noise resting on one pair (21 of 22).
- Method notes, spec, README and plan updated.

**Found**

- **The two review files were already committed.** `git add -A` in commit `6c0da31` (1 Dec, 17:57) swept them in
  without my noticing; that commit's message does not mention them. They are byte-identical to the files on disk, so
  there was nothing further to commit. Changes are now staged file by file.
- Every multiplier and rate I recomputed matched the review's tables.

**The owner's wording for findings 4 and 12 (asked and answered the same day)**

- A new verdict `holds in part`: more than zero came back, and the claim is above the whole interval. The demo's
  100-rerun look reads that way (65%, interval 50% to 79%).
- Every badge names its number of reruns; the README leads with the 100-rerun figure.
- A new verdict `not valid` for a broken procedure (final set used twice, sealed file changed, more looks than
  planned), with exit code 1.

**The low findings, 9 to 11 and 13 to 15 (asked for later the same day)**

- 9: the confirmable gain is never optimistic now. Its figures in the docs changed (5 reruns: 1.92 times the noise,
  was 1.72; 10 reruns: 1.21, was 1.16). The report no longer advises fewer than 3 reruns.
- 10: expected luck is corrected for a measured noise being low on average.
- 11: the "sets are not equally hard" flag is a t test at 5%. It fired on two equal sets 18% of the time with 3 runs.
- 13: the interval is named two-sided; the report explains when a one-sided verdict and that interval disagree.
- 14: the report says beside its counts that a step too small to see is not a step that was luck.
- 15: the missing citation is in `noise.md`; the spec says the replay of other keep rules is not built and the
  report says when a log shows one; the audit, README and launch note no longer say "probably not luck".
- The CPU demo's current report and card were rebuilt from the saved runs once more. Nothing was rerun.

**Not done:** nothing from the review is open. Every finding has a row in `docs/PLAN.md`.

## 1 Dec 2026, seventh session (the three open build items)

**Done**

- **The skill adapter against real logs.** A code search found about 98 logs written by the uditgoenka skill; ten were
  read through the GitHub API (none copied). They corrected the adapter in seven ways (`docs/adapters.md`). The
  largest: a log can have several baseline rows, so the ledger now has segments and a report covers one of them.
- **Looking more than once.** Every `replicate` call used to replace the last. Now looks are counted: `--looks` states
  the plan first, each look pools all reruns and is judged at a reduced level, and a look beyond the plan gets no
  verdict (`docs/methods/replicate.md`).
- **Per-item scores for the final test** (`docs/methods/final_test.md`).
- 104 tests pass.

**Found**

- Two looks at 5% each give 8.0% false "holds"; three give 10.1%. Planned looks: 4.1% and 3.7%.
- With 60 items in a final set, an interval from the runs alone contains the true gain 60% of the time; with the
  item term, 95%. With 5,000 items the two agree.
- Real logs of the skill often do not follow keep-if-better on the logged number, and two of ten remark on noise in
  their own notes.

**Not done:** the CPU demo's final test was not run again to add per-item scores: its final set has been used once.
The skill's fork rows are still from the documentation.

**Waiting on the owner:** see `docs/PLAN.md`.

## 1 Dec 2026, sixth session

**The owner decided:** add the Apache-2.0 licence; move the private ignore lines out of `.gitignore`.

**Done**

- `LICENSE`: the canonical Apache-2.0 text, fetched from apache.org; identical to the licence file of the owner's
  other tool apart from blank lines. Declared in `pyproject.toml`; named in the README and the contributing guide.
- The three private files are now ignored through `.git/info/exclude`. Checked with `git check-ignore`: all three
  are still ignored, none is tracked, and no tracked file names them.
- Rebuilt the source archive in a scratch folder: it carries the licence and no private name.

**Found**

- The git history from the first commit to this one still has the old `.gitignore` with the three names. This is
  in `docs/PLAN.md` under "Before anything is published". History was not rewritten.

**Waiting on the owner:** see `docs/PLAN.md`.

## 1 Dec 2026, fifth session (phase 5 drafts)

**Done, all as drafts; nothing published, registered or posted**

- `README.md`: leads with the CPU loop's result, then a quick start, the checks, the published-run example, the
  limits, and how to check the checker.
- The report-card picture: `didithold` now writes `report-card.svg` with every report (`src/didithold/card.py`); the
  demo's card is `docs/assets/report-card.svg`. Looked at once rendered.
- `action.yml` (a composite GitHub Action that runs `didithold audit`), `docs/github_action.md`, and a tests
  workflow. The YAML parses and the action's script was run locally on synthetic loops (exit codes 0, 1 and 2 as
  intended). Not run on GitHub.
- Packaging: metadata in `pyproject.toml`, an explicit list of what a source archive may contain. Built into a
  scratch folder; the wheel was installed in a clean environment and `didithold selftest --quick` passed there.
- `CONTRIBUTING.md`, three issue templates, and `docs/launch/LAUNCH_NOTE.md` (Hacker News, Reddit, X).
- 93 tests pass.

**Found**

- The source archive always includes `.gitignore`, which names the three private files. Nothing is published; it is
  listed under "Before anything is published" in `docs/PLAN.md`.
- The action could have shown a stale report if the audit failed to start; fixed.

**Waiting on the owner:** the licence (recommended Apache-2.0), the README's lead, and the items under "Before
anything is published" in `docs/PLAN.md`.

## 1 Dec 2026, fourth session

**Done**

- Check 2, rules before results, from git (`rules.py`), with 8 known-answer tests.
- Check 5, the final test used once: `didithold seal` and `didithold final`, the seal with its record of uses, and
  the three-way split in the report (`final.py`, `docs/methods/final_test.md`), with 10 known-answer tests.
- The CPU demo's final test, under a protocol committed before it ran, used once
  (`docs/demo/cpu_loop/README.md`). 84 tests pass.

**Found**

- CPU demo, final test: verdict `holds`. As a share of the baseline, the gain is 59% as logged, 51% on rerun and 52%
  on the final set. Nothing was lost to fitting the validation set.
- The first version of the split called 25% of the claim "fitted to the validation set". The final set was simply
  easier for every model (baseline 0.118 against 0.165). The report now checks the baseline on both sets and says so.
  Fixed after the test, without running it again.

- Later the same session: the adapter for the uditgoenka skill (from its documented format, on a fixture),
  `didithold init`, the badge (one neutral colour), and `didithold selftest`. 92 tests pass.

**Not done:** the skill adapter on a real log; several batches per report; per-item scores; phase 5.

**Waiting on the owner:** review of the two demo results; see `docs/PLAN.md`.

## 1 Dec 2026, third session

**The owner decided:** raise the default number of reruns from 5 to 10.

**Done**

- Default of 10 in the code, the spec, the plan and the method note.
- The report now shows every rerun, the median, the best and the worst run of each variant, the gain in a typical
  run, notes when the winner is unsteady, and a standing limit about rare bad runs.
- A test that documents the limit: a winner that fails one run in ten. 66 tests pass.
- Fixed an edge case the higher default exposed: ten identical reruns gave a spread of about 1e-17, not zero, so
  the "seed method changes nothing" message did not appear.
- Rebuilt the CPU demo's report from its first 10 saved reruns (no new runs).

**Found**

- Ten reruns do not rescue the CPU demo: 91% held with an interval of 0.0750 to 0.0939, still missing the 100-rerun
  value of 0.0597. One mild bad run is in view (0.110 against a median of 0.076).
- More reruns do not steadily fix the interval when the winner has rare bad runs: 85% coverage with 5, 80% with 10,
  92% with 30 on a synthetic case. Ten buys power and a better chance of seeing a bad run, not a trustworthy interval.

**Waiting on the owner:** review of the two demo results; see `docs/PLAN.md`.

## 1 Dec 2026, second session (after the owner's review)

**The owner decided:** the name didithold; v0.1 as recommended with replicate as the headline; 5% one-sided; exit code
1 on "does not hold"; one neutral badge colour; no GPU spend; build the ledger, noise and replicate first, then a free
demo; park live mode, guard mode, the reviewer and the trading-mode statistics; commit locally, do not push.

**Done**

- Read "Your Research Loop Is Measuring Noise" (Jalaian and Dasari, NeurIPS 2026 workshop): abstract only, the full
  text is behind a browser check. Read "An Auditable AI Agent Loop" (arXiv 2603.17381) in its HTML version, and
  `autojudge` on PyPI. All three are in `docs/PRIOR_ART.md`.
- Measured the default of 5 reruns against that paper's five-run result (`docs/checks/reruns_default.py`,
  `docs/methods/replicate.md`). Kept 5.
- Built the package: ledger, noise, luck benchmark, replicate, report, command line, synthetic loops. 61 tests pass.
- Three method notes in `docs/methods/`. Welch's formulas and the interval for a standard deviation were checked
  against the NIST handbook; the density of the largest of n draws against MathWorld and Wikipedia.
- Demo 1: audited the published karpathy/autoresearch run without running it (`docs/demo/published_log_audit.md`).
- Demo 2: a 100-try loop on a small CPU task, audited and rerun end to end (`docs/demo/cpu_loop/`).

**Found**

- The luck benchmark breaks when noise is not normal (false alarms of 19% to 67%). It now never gives `holds` alone.
- With 5 reruns the rerun check keeps its 5% rate; it can only confirm gains of about 1.7 times the run noise.
- The published run: 124 scored tries and a crash; one more try on the branch was never logged; one tiny gain was
  discarded on purpose. Luck alone would explain the claim only if run noise were about 0.011, some 20 times the one
  seed-only pair in the log. If that pair is typical, 18 of 22 kept steps were too small for one run to see, and they
  carry 27% of the claimed gain.
- The CPU loop: claimed gain 0.0924 after 100 tries. Five reruns each: 93% came back (interval 0.0768 to 0.0953),
  verdict `holds`. One hundred reruns each, afterwards: 65% on average (0.0462 to 0.0731), 85% in a typical run. The
  winner is an unstable setting with rare bad runs, and the five reruns missed them. **The tool's 5-rerun interval
  was too narrow here.** The verdict was right, the size was not. Written up in `docs/demo/cpu_loop/README.md` and
  `docs/methods/replicate.md`; the default of 5 reruns is open again.

**Went wrong, and what was done**

- The first attempt at the CPU loop hung after 37 tries (the proposer ran out of untried one-step changes). Fixed,
  recorded in the demo's protocol, and restarted from scratch. Nothing from the first attempt is used.
- A first version of the report called a discarded-but-better row a contradiction between log and git. It is a fact
  about the loop's keep rule. Changed to a note, with a test.

**Not done**

- Check 2, check 5, the second adapter, `init`, the badge, `selftest` (order in `docs/PLAN.md`).
- No formula was checked against a primary paper's PDF. Sources actually read are named in each method note.
- The first log entry below says "No commit yet"; the first commit was made later that day (`075f3bf`).

**Waiting on the owner:** review of the two demo results; see `docs/PLAN.md`.

## 1 Dec 2026, first session

**Done**

- Setup: git repository on branch `main`; the three private files are git-ignored. No commit yet.
- Phase 0: a prior-art survey in four parallel searches (the autoresearch family; the statistics literature and its
  software; trading checkers; LLM memorisation in trading). Written up in `docs/PRIOR_ART.md` with sources and a list
  of what could not be verified. Three load-bearing facts were re-read first-hand: karpathy/autoresearch issue #651,
  the abstract of arXiv 2606.11045, and the two name collisions.
- Name candidates checked on PyPI and GitHub; listed in `docs/PLAN.md`.
- Phase 1: `docs/SPEC.md` drafted on the provisional v0.1 scope, at the owner's instruction to continue past the
  phase 0 stop for today.
- The formulas in the spec (expected best of N, the p-value with estimated noise, the noise thresholds) were checked
  numerically by integration and simulation: `docs/checks/`.

**Found**

- The gap is open for the general tool, and mostly closed for trading statistics.
- The working title is taken on PyPI (`agent-referee`) and close to a new GitHub project (softwaredoug/referee).
- Users of karpathy/autoresearch have already measured a gain shrinking from 3.53% to about 1% on rerun.
- Research on large test sets finds fitting to the set is usually mild. Run-to-run noise is likely the larger share.
- A statistical point that changes the design: with only 5 reruns, treating the measured noise as exact gives a 20%
  false-alarm rate at a nominal 5%. The spec uses a formula that allows for it.

**Not done, and why**

- No third-party repository was cloned or run. Formats were read through the GitHub API.
- No formula from a paper was checked against the paper's PDF (the PDFs could not be read as text today). Thresholdout
  and the Ladder were checked against HTML versions. The v0.1 formulas were derived and checked numerically here; their
  references are cited from memory and get checked in phase 2.
- Nothing was registered or published.

**Waiting on the owner**

1. The name (`docs/PLAN.md`, recommendation: didithold).
2. The v0.1 scope (`docs/PLAN.md`).
3. The five questions at the end of `docs/SPEC.md`.
4. Whether to make the first commit.

**Files changed**

`.gitignore`, `docs/PRIOR_ART.md`, `docs/PLAN.md`, `docs/SPEC.md`, `docs/LOG.md`, `docs/checks/spec_formulas.py`,
`docs/checks/spec_example.py`.
