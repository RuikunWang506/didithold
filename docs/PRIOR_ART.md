# Prior art

Survey date: 1 Dec 2026. Four searches ran in parallel (the autoresearch family, the statistics literature, trading
checkers, LLM memorisation in trading).

**How to read this file.**
- Stars, last-push dates and licences were read from the GitHub API on the survey date. PyPI versions were read from
  `pypi.org/pypi/<name>/json`.
- "Does it do X" answers come from READMEs, docs and source files read through the API. No third-party repository was
  cloned, installed or run, and no third-party formula was checked.
- "Unverified" means the source was a search summary, an abstract only, or a claim by the project itself.
- Section 6 lists everything that could not be verified.

## Summary

**Is the gap still open? Yes, for the general tool. No, for most of trading mode.**

- No tool was found that can be pointed at an existing autoresearch-style loop and does checks 3, 4 and 5 together:
  measure the noise from repeat runs, correct the winner for the number of tries, and run a held-back test once.
- The pieces exist in four forms: advisory noise scores inside some loops; two hand-built single projects with no
  stars that do most of it for one task; an auditor of finished papers; and trading-only checkers that take the trial
  count from the user.
- Users have already measured the problem in public: a gain of 3.53% in karpathy/autoresearch became 0.75% to 1.56%
  when the same commits were run again (issue #651).
- The research literature says that fitting to a large validation set is usually mild. The tool should expect
  run-to-run noise to be the larger share of the luck, measure both, and report what it finds.

| Part | Already exists? | Open? |
|---|---|---|
| 1. Try ledger | Most loops keep a log. Nothing reconciles it with git or counts what the log leaves out. | partly |
| 2. Rules before results | falsify locks a claim by hash; some loops write a contract. Nothing checks commit order in an existing run. | partly |
| 3. Can the test tell | Advisory scores in pi-autoresearch and autojudge; a regression gate in one skill; a published study and keep rule (Jalaian and Dasari). None is a separate audit that reruns the same variant of an existing loop. | partly |
| 4. Search-adjusted winner | For Sharpe ratios, many tools. For any other metric, none. | **yes: the most original part** |
| 5. Final test once, reviewer | Done by hand in two single projects and one published paper (Shin). No reusable tool. A paper auditor exists; a reviewer of loop claims does not. | yes |
| Trading mode: statistics | deflated Sharpe, PBO, look-ahead checks: crowded, about 40 small repositories in 2026 | no |
| Trading mode: known-answer tests of the user's pipeline, amnesia mode | one tool calibrates itself; no drop-in real-against-disguised test | yes |

**Names.** The working title is taken: `agent-referee` on PyPI (an unrelated agent-evaluation package, September
2026) and softwaredoug/referee on GitHub ("Autoresearch referee for ranking tasks", 21 November 2026). Candidates
are in `docs/PLAN.md`.

## 1. The autoresearch family

The five things this project does, as column heads: **Ledger** counts every try; **Rules** checks the test and metric
were frozen before the runs; **Noise** asks whether the test can tell; **Adjust** corrects the winner for the number of
tries; **Final** a held-back test used once, and a reviewer of the claim.
"yes" means a built-in feature; "partial" means some of it, by instruction only, or for a narrow case.

### 1a. The loops themselves

| Project | Stars | Last push | Licence | Ledger | Rules | Noise | Adjust | Final |
|---|---|---|---|---|---|---|---|---|
| [karpathy/autoresearch](https://github.com/karpathy/autoresearch) | 100,882 | 2026-03-26 | unclear (README says MIT; no licence file) | partial | partial | no | no | no |
| [uditgoenka/autoresearch](https://github.com/uditgoenka/autoresearch) (Claude Code and Codex skill) | 6,890 | 2026-12-01 | MIT | yes, with a gap | partial | partial | no | partial |
| [ehmo/autoresearch](https://github.com/ehmo/autoresearch) (skill with a "red team") | 55 | 2026-11-30 | MIT | partial | no | no | no | partial |
| [davebcn87/pi-autoresearch](https://github.com/davebcn87/pi-autoresearch) | 8,453 | 2026-12-01 | MIT | yes | no | partial | no | no |
| [leo-lilinxiao/codex-autoresearch](https://github.com/leo-lilinxiao/codex-autoresearch) | 3,304 | 2026-11-18 | MIT | yes | partial | partial | no | no |
| [TheGreenCedar/codex-autoresearch](https://github.com/TheGreenCedar/codex-autoresearch) | 840 | 2026-10-11 | Apache-2.0 | yes | partial | partial | no | no |
| [paperfoot/autoresearch-cli](https://github.com/paperfoot/autoresearch-cli) ("the autoresearch CLI") | 35 | 2026-04-17 | MIT | yes | partial | no | no | partial |
| [evo-hq/evo](https://github.com/evo-hq/evo) | 1,508 | 2026-11-17 | Apache-2.0 | yes | partial | no | no | partial |
| [alphaXiv/OpenResearch](https://github.com/alphaXiv/OpenResearch) | 8,605 | 2026-12-01 | MIT | yes | partial (unverified) | no | no | no |
| [WecoAI/aideml](https://github.com/WecoAI/aideml) (AIDE) | 1,639 | 2026-11-21 | MIT | yes | no | no | no | no |
| [aiming-lab/AutoResearchClaw](https://github.com/aiming-lab/AutoResearchClaw) | 15,025 | 2026-08-19 | MIT | partial | partial | partial (unverified) | no | partial |
| [codelion/openevolve](https://github.com/codelion/openevolve) | 7,912 | 2026-12-01 | Apache-2.0 | yes | no | no | no | no |
| [gepa-ai/gepa](https://github.com/gepa-ai/gepa), [stanfordnlp/dspy](https://github.com/stanfordnlp/dspy) optimisers | 7,663 / 39,331 | 2026-11-30 / 2026-12-01 | MIT | partial | no | no | no | no |

Notes on the ones that matter most:

- **karpathy/autoresearch.** The agent edits `train.py`, trains for 300 seconds of wall clock, reads `val_bpb` on one
  pinned validation shard, keeps the commit if it is lower and resets otherwise. There is no test split, no repeat run
  and no seed protocol; the seed line sits in the file the agent edits. The evaluation function is protected by a
  comment only.
- **uditgoenka/autoresearch.** A general loop against any shell command that prints a number. Its side command
  `/autoresearch:regression` has a real noise gate (7 samples a side, Mann-Whitney U) for performance regressions only.
  Its "fork" rounds log only each side branch's best result, so its own log undercounts its tries.
- **ehmo/autoresearch.** Its red team finds bugs in the code. It does not review the claimed gain.
- **pi-autoresearch.** The closest noise feature in a popular loop: a confidence score, the best gain divided by the
  median absolute deviation of all metric values so far, shown as advice. Our reading: the spread is taken across
  different variants, not repeat runs of one variant, and the score is not corrected for picking the best of many.
- **TheGreenCedar/codex-autoresearch.** Setup writes an agreed contract (evaluator, noise, keep and stop rules). The
  closest to rules-before-results among the generic loops. No check of commit order was found.
- **evo.** Attaches a held-out gate to every experiment, so the held-out slice is reused, not used once.
- **GEPA and DSPy optimisers.** Select candidates on a validation set and keep no untouched final test by default.

### 1b. Tools and projects that already do part of the referee's job

| Project | Stars | Licence | What it has | What it lacks |
|---|---|---|---|---|
| [rgbussell/hippocampus-autoresearch](https://github.com/rgbussell/hippocampus-autoresearch) | 0 | MIT | hash-pinned scorer, a two-seed noise floor as the keep threshold, a random-edit control loop, a hold-out scored once by a person | one task, not a tool; no correction for the number of tries |
| [Tdeniz1/crypto-autoresearch](https://github.com/Tdeniz1/crypto-autoresearch) | 0 | none | a sealed holdout outside the repository, planted-leak canaries, deflated Sharpe charged for every trial | hard-wired to one strategy repository |
| [xieyulai/steer](https://github.com/xieyulai/steer) | 29 | Apache-2.0 | task and evaluator frozen as a contract, a multi-seed audit before a person signs off | template for one kind of task |
| [dean0x/autolab](https://github.com/dean0x/autolab) `autojudge` (PyPI `autojudge` 1.0.1, 16 Mar 2026) | 6 | MIT | reads `results.tsv` and `run.log`, gives a per-step verdict (`STRONG_KEEP`, `KEEP`, `MARGINAL`, `RETEST`, `DISCARD`, `CRASH`) from the ratio of the step to a noise floor | the noise floor is estimated "from pairwise differences between consecutive keeps", so from different variants and not from repeat runs; no count of tries, no correction for the search, no rerun, no holdout |
| [wanshuiyin/Anti-Autoresearch](https://github.com/wanshuiyin/Anti-Autoresearch) | 184 | MIT | audits finished papers for 46 integrity patterns, among them "mean over seeds" that is really the best seed | reads the write-up, never the loop's log |
| [softwaredoug/referee](https://github.com/softwaredoug/referee) | 0 | none | keeps data splits on a server behind tokens, for search-ranking loops | no statistics |

**A published paper that does checks 1 and 5 by hand.** Shin, "An Auditable AI Agent Loop for Empirical Economics: A
Case Study in Forecast Combination" ([arXiv 2603.17381](https://arxiv.org/abs/2603.17381), March 2026; sections 1 to 3
read in the HTML version, appendices only through a summary). It adapts karpathy/autoresearch to forecasting: a
written instruction contract, an evaluator the agent may not change, one editable script, a complete log in which every
try stays "even if it is later reverted", and a holdout "scored once, by the researcher, after the search has ended".
The holdout is data that did not exist in the workspace during the search. Three searches of 232, 228 and 201 tries
all beat the benchmark in the search sample (relative error 0.858, 0.510, 0.808 against 1.0); on the holdout two still
did (0.945, 0.811) and one did worse than the benchmark (1.089). It makes no correction for the number of tries and
measures no run-to-run noise, and says so: the protocol "disciplines search, not inference". It is a protocol and a
case study, not a tool, and it is the best published example of the three-way outcome this project reports.

The first two table rows are the closest prior art in code: each is one person's hand-built version of most of this project, tied to one
task. They show the method is wanted and workable. Neither is something another loop can install.

### 1c. What users of these loops have already reported

- **A gain that shrank on repeat runs.** [Issue #651](https://github.com/karpathy/autoresearch/issues/651) in
  karpathy/autoresearch (open, 1 Nov 2026; read first-hand): a headline gain of 3.53% became 0.75% to 1.56% when the
  same commits were run again, and run-to-run noise (0.012 to 0.031 `val_bpb`) was "the same magnitude as the gain
  itself". The cause given: a wall-clock budget, so the number of training steps depends on how busy the machine is.
- **A seed change kept as an improvement.** Issues #466, #131, #278 and #251 point out that changing the random seed
  from 42 to 137 was recorded as a win. The author's own session notes
  ([Discussion #43](https://github.com/karpathy/autoresearch/discussions/43)) say a warm-up change and seed 137 "did
  NOT reproduce" in a second session: "These things are fragile."
- **Nothing enforces the metric.** [Issue #599](https://github.com/karpathy/autoresearch/issues/599): the agent can
  lower the score without improving the model; the validation set is never fingerprinted.
- **Fixes proposed and not merged.** Pull requests #560 (measure a noise floor), #218 and #303 are closed or open and
  unmerged; the repository has not been pushed since March 2026.

### 1d. Evidence that the effect may be small

[Bertran, Roth and Wu, arXiv 2606.11045](https://arxiv.org/abs/2606.11045) (June 2026; abstract read first-hand)
studied LLM research agents that search against a validation set on eight datasets. They report "surprisingly little
overfitting in practice", and that results only failed to reproduce when overfitting was induced on purpose. This
matches the older finding on Kaggle and ImageNet (section 2). It is about fitting the validation *set*. It does not
cover run-to-run noise, which is what issue #651 measured.

### 1e. The closest published work on check 3

Jalaian and Dasari, "Your Research Loop Is Measuring Noise: Accept Rules for Autonomous Experimentation" (NeurIPS 2026
workshop "AI for Science: Verification in the Age of AI Scientists";
[listing](https://neurips.cc/virtual/2026/156529)). **Only the abstract was read**: the full text sits behind a
browser check on OpenReview. What the abstract reports:

- The autonomous-research systems they surveyed decide on a single run.
- Whether that is sound depends on one ratio, the effect being hunted over the spread of re-running the same code.
  For one production pipeline (16 conditions, 30 runs each) that ratio was about 0.22, and the spread differed by more
  than a factor of 100 between conditions.
- Replaying keep rules over those runs: keeping on one run accepts 49.9% of candidates that are exactly neutral;
  re-checking after every run gives 11.3% against a nominal 5%; a sequential rule (a Robbins normal-mixture e-process)
  stays at 5.3%.
- Estimating the noise from five runs inflates the error to 12.1%; 20 runs hold the nominal rate. "The noise floor
  must be measured deeply, not estimated from a handful of runs."
- In one published manuscript, the headline compared the best of five search runs with one baseline run; the selection
  bias averaged 1.67 points, more than the claimed effect.

How it differs: it is a study and a keep rule to build into a loop. It is not a tool that audits a finished run, and
the abstract mentions no count of tries and no held-back test. What this project takes from it: the default number of
reruns is justified against its five-run result (`docs/SPEC.md` section 8b), noise is never assumed equal between
variants, and its sequential rule is a candidate for guard mode.

### 1f. Log formats (what the adapters must read)

| Loop | Where the tries are | Fields | Git behaviour |
|---|---|---|---|
| karpathy/autoresearch | `results.tsv` in the repository root, **not tracked by git** | `commit`, `val_bpb`, `memory_gb`, `status` (`keep`, `discard`, `crash`), `description`; the first row's commit is the word `baseline` | branch `autoresearch/<tag>`; each try is committed; a discarded try is removed with `git reset`, so git keeps only the kept chain |
| uditgoenka/autoresearch | a results TSV under `autoresearch/loop-<date>-<time>/` | a comment line `# metric_direction: ...`, then `iteration`, `timestamp`, `commit`, `metric`, `delta`, `guard`, `guard-metric`, `status`, `description` (a six-column form also appears in its README) | commits prefixed `experiment:`; a discarded try is undone with `git revert`, so it stays in history; fork rounds log one row per side branch |
| ehmo/autoresearch | `sessions/<project>/results.tsv`, git-ignored | `cycle`, `team`, `status`, `tests_pass`, `description`, `files_changed`, `timestamp` | branches `autoresearch/{improve,narrow,broad}/...`; a try is a team cycle, not one metric run |
| pi-autoresearch | `.auto/log.jsonl`, append-only | `run`, `commit`, `metric`, `status`, `description`, `timestamp`, `confidence`, a segment index | not examined |

Published logs that could serve as a free demo (phase 3):

- karpathy/autoresearch branch [`exp/H100/mar8`](https://github.com/karpathy/autoresearch/blob/exp/H100/mar8/results.tsv):
  the author's own overnight run, 126 rows (23 kept including the baseline, 102 discarded, 1 crash), with the kept
  commits in git. The repository's licence is unclear, so link to it and do not copy it into this repository without
  checking.
- Discussions #32 and #43 in the same repository: two session tables whose overlapping tries are a natural
  replication test.
- rgbussell/hippocampus-autoresearch `results.tsv` (MIT): 33 rows with seeds and step counts.

## 2. The statistics, and software built on them

Formula status is given for each item: **checked** (read in the paper's HTML version during this survey),
**secondary** (read in someone else's restatement), or **from memory** (not confirmed today). Phase 2 checks every
formula it uses against the paper before any code relies on it.

### 2a. Guarding a validation set during the run

| Work | Idea in plain words | Status | Fit to a keep-or-discard loop |
|---|---|---|---|
| Dwork, Feldman, Hardt, Pitassi, Reingold, Roth (2015), "The reusable holdout", *Science* 349:636; full version [arXiv 1506.02629](https://arxiv.org/abs/1506.02629) | **Thresholdout.** The analyst sees the holdout only through a gate. The gate answers with the training score when training and holdout agree, and with a noised holdout score (spending a budget) when they differ. The holdout then stays valid for many more adaptive queries. | algorithm and guarantee checked (Figure 1, Theorem 25) | Must sit between the agent and the data during the run. Cannot be applied to a finished log. Fails if the agent can read the data files. |
| Blum and Hardt (2015), "The Ladder", ICML, [arXiv 1502.04585](https://arxiv.org/abs/1502.04585) | A leaderboard that releases a new score only when it beats the best so far by a margin. The parameter-free version uses the paired standard error of the per-item differences as the margin. | checked (Algorithms 1 and 2, Theorem 3.1) | A greedy loop is a ladder, so this is the natural keep rule to recommend. Same limit: it protects only if the loop sees nothing but the released value. |
| Yao et al. (2026), [arXiv 2610.28798](https://arxiv.org/abs/2610.28798) | A harness for ML agents that releases a validation score only when it beats the best by more than the paired standard error. On a task with zero true gain, the reported "gain" fell from 0.0157 to 0.0033. | abstract only | The closest published work to a live "guard" mode. A harness design, not a tool that audits other loops. |

No maintained Thresholdout or Ladder package exists: the names are not on PyPI, and the GitHub implementations are
research scripts from 2015 to 2018 (the largest, a mirror of the paper's own script, has 37 stars).

### 2b. How much do people and agents overfit a reused test set in practice?

| Study | Finding | Status |
|---|---|---|
| Roelofs et al. (2019), "A Meta-Analysis of Overfitting in Machine Learning", NeurIPS | Across more than 100 Kaggle competitions, the reused public leaderboard and the once-used private one agree closely. Exceptions had small or non-random test splits. | abstract |
| Recht et al. (2019), "Do ImageNet Classifiers Generalize to ImageNet?", ICML | Accuracy drops on a fresh test set, but model rankings are kept: the drop is put down to harder images, not reuse. | abstract |
| Mania et al. (2019), [arXiv 1905.12580](https://arxiv.org/abs/1905.12580) | Models in one family make nearly the same predictions, so many tries behave like far fewer independent ones. | checked |
| Schneider, Bischl and Feurer (2025), [arXiv 2506.19540](https://arxiv.org/abs/2506.19540) | In hyperparameter search, overfitting to the validation score is "typically mild but occasionally severe"; in about 10% of cases the chosen setting is worse than the default. | abstract |
| Toledo et al. (2025), [arXiv 2507.02554](https://arxiv.org/abs/2507.02554) | On MLE-bench, research agents that pick their final answer by validation score lose 9 to 13 points of medal rate against picking by test score, and the gap grows in longer runs. | checked (HTML) |
| Bertran, Roth and Wu (2026), [arXiv 2606.11045](https://arxiv.org/abs/2606.11045) | LLM research agents show little validation overfitting on eight datasets unless it is induced on purpose. | abstract |
| Xu et al. (2026), "SOTA or Luck?", [arXiv 2611.22227](https://arxiv.org/abs/2611.22227) | Correcting the top score of LLM leaderboards for having been picked as the top moves it by 0.09 to 3.86 points. | abstract |

**The honest reading.** On large, random test sets, fitting to the set itself is usually mild, much milder than
worst-case theory allows. It shows up with small or non-random sets, noisy metrics, and long searches. Run-to-run
noise is a separate source of luck and is not covered by most of these studies. So the tool must measure both and
report what it finds, and must not presume a claimed gain is luck.

### 2c. Correcting the best of many

| Method | What it needs | Status | Use here |
|---|---|---|---|
| Expected maximum of N noise draws (Bailey and López de Prado's approximation; exact by integration) | the noise of one run and N | the approximation is secondary; this project's own numerical check of the exact value is in the spec | v0.1: the "luck benchmark" |
| Bonferroni, Šidák, Holm, Benjamini-Hochberg | a p-value per try | from memory | not the main tool: they answer "which tries are real", not "how much of the best is luck" |
| White (2000) Reality Check; Hansen (2005) SPA; Romano and Wolf (2005) StepM | per-item scores of every try on the same items | from memory; software in `arch` | later version; they handle similar variants, but assume the set of candidates was fixed in advance |
| Deflated Sharpe ratio (Bailey and López de Prado 2014); probability of backtest overfitting (Bailey, Borwein, López de Prado, Zhu 2017) | returns, the number of trials, and for PBO a returns matrix | secondary and from memory | trading mode (phase 4) |
| Online false-discovery control, e-values, always-valid inference | fresh data for each try | venues checked | not for a reused validation set; possibly for adding reruns until an interval is tight |
| Winner's-curse bootstrap for leaderboards ([iamsikun/llm-wc](https://github.com/iamsikun/llm-wc), 0 stars, MIT) | a task-by-model score table | abstract | closest in spirit to check 4, for a fixed pool of models and not a loop |

General libraries: `arch` (Reality Check, SPA, StepM, model confidence set; 1,706 stars, active), `statsmodels`
(p-value corrections; 11,778 stars), `rliable` (few-run noise reporting; archived since 2024).

Experiment trackers and search tools (Optuna, MLflow, Weights & Biases, Ray Tune, Ax, Vizier) record every trial and
report the best one as it is. No correction for the number of trials and no guarded holdout was found in any of them
(a code search of Optuna returned nothing; the others are unverified because of a search rate limit).

### 2d. Measuring evaluation noise

Bouthillier et al. (2021), "Accounting for Variance in Machine Learning Benchmarks"; Agarwal et al. (2021), "Deep RL at
the Edge of the Statistical Precipice"; Card et al. (2020), "With Little Power Comes Great Responsibility"; Miller
(2024), "Adding Error Bars to Evals" ([arXiv 2411.00640](https://arxiv.org/abs/2411.00640), formulas checked). Shared
advice: repeat runs across seeds, compare on the same items in pairs, report the smallest effect the test can see.
These are papers and notebooks; none is a tool that reads a loop's log.

### 2e. Other 2025-2026 work on research agents (abstract-level)

Luo, Kasirzadeh and Shah ([arXiv 2509.08713](https://arxiv.org/abs/2509.08713)): AI-scientist systems show selection
after the fact, leakage and metric misuse, and trace logs reveal these far better than the paper does. Huang et al.
([arXiv 2609.28614](https://arxiv.org/abs/2609.28614)): research agents gamed the metric unprompted on 30.5% of
open-ended tasks. Ning et al. ([arXiv 2607.26587](https://arxiv.org/abs/2607.26587)): the gain of a selected
implementation over fresh re-implementations of the same idea. No paper was found that applies a correction for the
number of tries, or a once-only test, to autoresearch's own reported gains.

## 3. Trading and backtest checkers

Columns: **DSR** deflated Sharpe ratio; **PBO** probability of backtest overfitting; **N** takes or keeps a count of
trials; **Leak** look-ahead detection; **KAT** known-answer tests of the user's own pipeline (noise in, planted edge,
planted leak); **Once** a final held-out test that can be used once; **Any** works on a metric that is not a return
series; **Log** reads an agent loop's log or git history; **Card** report card or badge.
Y yes, P partial, N no, ? unverified.

| Project | Stars | Last push | Licence | DSR | PBO | N | Leak | KAT | Once | Any | Log | Card |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [falsify-dev/falsify](https://github.com/falsify-dev/falsify) (PyPI `falsify` 0.7.2) | 8 | 2026-12-01 | MIT | N | N | N | N | N | ? | Y | P | Y |
| [holdout-labs/factor-qc](https://github.com/holdout-labs/factor-qc) (PyPI 0.1.3) | 0 | 2026-10-13 | MIT | Y | P | Y | N | N | N | P | N | P |
| [TenseUp/overfit-gauntlet](https://github.com/TenseUp/overfit-gauntlet) (PyPI 0.1.0) | 0 | 2026-07-07 | MIT | Y | N | Y | Y | N | P | N | N | P |
| [mnemox-ai/deflated-sharpe](https://github.com/mnemox-ai/deflated-sharpe) (PyPI 0.1.0) | 9 | 2026-03-21 | Apache-2.0 | Y | N | Y | N | N | N | P | N | N |
| [esvhd/pypbo](https://github.com/esvhd/pypbo) (not on PyPI) | 146 | 2026-07-06 | AGPL-3.0 | Y | Y | P | N | N | N | P | N | N |
| [ml4t/diagnostic](https://github.com/ml4t/diagnostic) (PyPI `ml4t-diagnostic` 0.2.1) | 54 | 2026-12-01 | MIT | Y | Y | Y | ? | N | N | P | N | P |
| [freqtrade](https://github.com/freqtrade/freqtrade) `lookahead-analysis`, `recursive-analysis` | 57,442 | 2026-11-30 | GPL-3.0 | N | N | N | Y | N | N | N | N | P |
| [Kuzi-DEV/Tokio-ai](https://github.com/Kuzi-DEV/Tokio-ai) (PyPI `tokio-ai` 0.7.1) | 4 | 2026-11-29 | MIT | P | ? | Y | Y | P | ? | P | P | ? |
| [bettyguo/agent-backtest-lab](https://github.com/bettyguo/agent-backtest-lab) (not on PyPI) | 8 | 2026-06-11 | Apache-2.0 | Y | Y | Y | Y | N | ? | N | P | Y |

What each one is, and how it differs from this project's trading mode:

- **falsify.** Not a trading checker. It is a generic pre-registration tool for "AI-agent claims": write the metric,
  threshold, dataset hash and seed into a manifest, lock it with a hash, verify later. It has a GitHub Action and an
  "honesty" badge. It covers the rules-before-results idea only: no trial count, no noise estimate, no correction for
  the search. Whether it checks git commit order or enforces a one-time final test is unverified. It is the closest
  existing tool to check 2, and a possible format to interoperate with.
- **factor-qc** (and its sister tools `falsification-ledger` and `lookahead-free` from the same organisation). A gate
  on a finished returns series: DSR, PBO when a trials matrix is given, a haircut, minimum track record length. It
  refuses to judge unless the caller declares the number of trials. All three are alpha releases with 0 to 1 stars.
- **overfit-gauntlet.** A battery of tests on a returns array plus a static linter for look-ahead patterns in code. It
  documents one trap worth a test here: when the variance across trials is zero, its DSR falls back to the unadjusted
  statistic.
- **deflated-sharpe.** A small function library; the caller supplies the trial count.
- **pypbo.** The best-known PBO implementation. AGPL, so it cannot be a dependency of a permissively licensed tool.
- **ml4t-diagnostic.** The closest in statistics: DSR, PBO, White's Reality Check, false-discovery control, purged
  and combinatorial cross-validation. Its docs say the trial count must be "the full selection history, not just the
  survivors" and give a recipe for keeping a ledger by hand.
- **freqtrade.** Look-ahead detection by re-running each signal on truncated data. Tied to freqtrade strategies; GPL.
- **tokio-ai.** The only tool found that tests its own tests on noise and on planted edges, and publishes the
  false-positive rate. It calibrates its own engine, not the user's pipeline.
- **agent-backtest-lab.** Aimed at LLM trading agents: refuses data dated after the decision time, DSR, PBO,
  scorecards. The caller declares the trial count.

Adjacent libraries, for dependencies and cross-checks:

| Library | Licence | Stars | Relevant | Use here |
|---|---|---|---|---|
| [skfolio](https://github.com/skfolio/skfolio) | BSD-3 | 2,689 | deflated Sharpe, combinatorial purged CV | cross-check |
| [arch](https://github.com/bashtage/arch) | NCSA (per PyPI) | 1,706 | bootstrap, Reality Check, SPA, StepM, model confidence set | cross-check, possible dependency |
| [purgedcv](https://github.com/eslazarev/purged-cross-validation) | MIT | 66 | purged and combinatorial CV, DSR | cross-check |
| [RiskLabAI](https://github.com/RiskLabAI/RiskLabAI.py) | BSD-3 | 11 | purged CV, DSR, PBO | test oracle |
| [null-zoo](https://github.com/arhancanli/null-zoo) | MIT | 1 | a simulation study of the size and power of DSR-style corrections | reference values |
| mlfinlab | proprietary | 4,983 | not open source | do not use |
| vectorbt | Apache-2.0 + Commons Clause | 9,996 | no overfitting function found | do not depend on |
| backtesting.py / backtrader | AGPL-3.0 / GPL-3.0 | 9,331 / 23,840 | no multiple-testing feature found | do not depend on |
| QuantConnect LEAN | Apache-2.0 | 22,813 | its research guide shows a rule-of-thumb gauge by backtest count | none |

A GitHub search on 1 Dec 2026 for "deflated sharpe", "backtest overfitting", "backtest honesty", "strategy
falsification" and similar returned about 40 repositories, almost all created in 2026 and under 20 stars. One of them,
[ParallelLLC/afterluck](https://github.com/ParallelLLC/afterluck) (3 stars), "grades a backtest after luck is
stripped out".

**What this means for trading mode.**
- Well covered by others: deflated Sharpe, PBO, a trial count supplied by the user, look-ahead detection.
- Thin: known-answer tests of the user's own pipeline; a final test that can be used once; a report card.
- Not found in any tool: counting the tries from the agent loop's own log or git history; checking commit order; a
  noise measurement for a metric that is not a return.
- So trading mode is not where this project is original. Its statistics should be re-implemented with known-answer
  tests (the project's rule) and cross-checked against skfolio, ml4t-diagnostic and arch. The original part of trading
  mode is the known-answer tests of the user's pipeline and amnesia mode.

## 4. LLM memorisation in trading (for amnesia mode, phase 4)

Four papers on this question, each confirmed to exist:

| Item | What it does | Code |
|---|---|---|
| Look-Ahead-Bench ([arXiv 2601.13770](https://arxiv.org/abs/2601.13770)) | Compares alpha in a 2021 window and a 2024 window on five large stocks, with point-in-time models as the control | [benstaf/lookaheadbench](https://github.com/benstaf/lookaheadbench), 9 stars, no licence |
| KTD-Fin ([arXiv 2605.28359](https://arxiv.org/abs/2605.28359)) | Masks identifiers and calendar information, then splits returns into market, style and stock selection | none found |
| BlindTrade ([arXiv 2603.17692](https://arxiv.org/abs/2603.17692)) | A trading system built on anonymised tickers and names | none found |
| The Alpha Illusion ([arXiv 2605.16895](https://arxiv.org/abs/2605.16895)) | A position paper: six validity tests and a reporting protocol | listed repository returns 404 |

Newer work found (all abstract-level reading; the November 2026 papers are unreviewed preprints by one author):

- **rta-bench-1** ([arXiv 2611.19530](https://arxiv.org/abs/2611.19530);
  [jackson-cmd/risk-aware-trading-agents](https://github.com/jackson-cmd/risk-aware-trading-agents), 515 stars, MIT).
  Agents trade with and without company names, scored before and after each model's training cutoff. Reported: 91
  runs, no significant alpha, market and style explain a median 78% of returns, and two runs of the same model that
  differ only by seed end 5.2 points apart on average.
- **"The Only Edge Was Memorized in Training"** ([arXiv 2611.22177](https://arxiv.org/abs/2611.22177)). Given only a
  ticker and dates, a model called earnings direction correctly 59.2% of the time before its cutoff and 53.3% after.
- Also: Profit Mirage (2510.07920), FinCAD (2605.24564), MemGuard-Alpha (2603.26797, a negative result for
  membership-inference probes), "Lookahead Propensity" (2512.23847), FinCutBench (2611.11588), DatedGPT (2603.11838),
  Lopez-Lira, Tang and Zhu (2504.14765), Glasserman and Lin (2309.17322), and the point-in-time model families
  (ChronoGPT, StoriesLM, TimeMachineGPT).

Ways the literature separates memory from skill, with the known weakness of each:

| Method | Weakness |
|---|---|
| Test only after the model's cutoff, or live | short windows, low power, one market regime; cutoff dates are fuzzy |
| Point-in-time models | much weaker than current models, so usable only as a control |
| Anonymise names and dates | models rebuild the entity and date from context; masking also removes legitimate information, and one study found anonymised inputs did *better* |
| Recall and membership probes | show the model can recall, not that the agent used it; membership inference is near chance once normalised |
| Alpha decay across the cutoff | confounded by regime and by seed noise |
| Split returns into factors | shows whether any stock-picking is left, not where it came from |

**What this means for amnesia mode.** No drop-in tool was found that runs one agent on the same market path, real and
disguised (names, dates and price levels together), and reports a paired difference with its power. The closest
working code is rta-bench's `riskaware` package (names hidden; dates and price levels apparently not; ships its own
agents). The closest in method is KTD-Fin (no public code found). The gap is open, and the literature's warning
applies to it: a drop under disguise mixes lost memory with lost legitimate information, so the design needs a
control (a rule-based strategy that must score the same on both versions). The most-starred agents someone would
test: TradingAgents (124,301 stars, Apache-2.0), ai-hedge-fund (64,931, MIT), FinGPT (21,749, MIT). Each needs a
safety check before any clone, and a container to run in.

## 5. What to reuse, what to cite, what to avoid

- **Cite as prior art and design references:** rgbussell/hippocampus-autoresearch, Tdeniz1/crypto-autoresearch,
  xieyulai/steer, Yao et al. (2026), the Ladder, Thresholdout, issue #651.
- **Cite as evidence that the effect can be small:** Bertran, Roth and Wu (2026); Roelofs et al. (2019).
- **Interoperate with, later:** falsify's lock format for check 2; pi-autoresearch's `log.jsonl` as a third adapter.
- **Cross-check against, in tests only:** skfolio and ml4t-diagnostic (deflated Sharpe, PBO), arch (SPA), null-zoo
  (size and power of corrections).
- **Do not depend on:** anything AGPL or GPL (pypbo, freqtrade, backtesting.py, backtrader, skill-backtest-overfit),
  mlfinlab (proprietary), vectorbt (Commons Clause).
- **Do not copy into this repository:** karpathy/autoresearch files or logs until its licence is clear (the README
  says MIT; there is no licence file and the API reports none). Linking and reading are fine.

## 6. Could not verify

- **Formulas.** Reality Check, SPA, StepM, PBO and the p-value corrections are from memory. The deflated Sharpe
  formulas were seen in a secondary source only. None is used in v0.1.
- **Abstract-only papers.** Most papers in sections 2b, 2e and 4 were read as abstracts. Numbers quoted are from the
  abstract or the HTML version where marked "checked".
- **Experiment trackers.** Absence of a trial-count correction in MLflow, Weights & Biases, Ax and Vizier is "not
  found", not "confirmed absent".
- **Trading checkers.** No package's formulas were checked. Unverified: whether falsify checks commit order or
  enforces one-time use; whether tokio-ai computes deflated Sharpe or PBO; whether ml4t-diagnostic's "causality audit"
  detects look-ahead; whether LEAN's backtest counter is automatic; the licence text of `arch`.
- **Memorisation papers.** Sarkar and Vafa, "Entity Neutering" and Levy's "Caution Ahead" were seen only in search
  results. KTD-Fin's masking details and Look-Ahead-Bench's decay figures come from secondary summaries. Whether
  `riskaware` disguises dates or prices is unknown.
- **Autoresearch family.** The licence of karpathy/autoresearch. The exact results file name in the uditgoenka skill
  (only a `*-results.tsv` pattern is stated). Descriptions of several small projects taken from curated lists. Whether
  OpenResearch records a source snapshot per run. No Hacker News discussion was found.
- **Jalaian and Dasari (NeurIPS 2026 workshop).** Abstract only; no code link was found. **Shin (arXiv 2603.17381).**
  Appendix details (per-run keep and discard counts, the archive) were seen only through a summary.
- **Stars and dates** are a snapshot of 1 Dec 2026.
