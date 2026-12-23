# Spec (phase 1, with the owner's answers of 1 Dec 2026 applied)

Name: **didithold** (package and command; chosen by the owner on 1 Dec 2026, nothing registered). Scope: the
v0.1 in `docs/PLAN.md`, confirmed the same day. Build status is in `docs/PLAN.md`.

Parts marked **(later)** are specified so the design holds together, and are not in v0.1.

## 0. In one page

An autoresearch-style loop changes something, runs a test, keeps the change if the score got better, and repeats.
After a night it reports "baseline 1.000, best 0.970". The referee answers one question about that claim: **how much
of the gain comes back when you look again?**

It does this in three steps, each optional and each more costly than the last:

| Step | Command | Needs | Tells you |
|---|---|---|---|
| Read | `didithold audit` | the loop's log and git history | how many tries there were, whether the test was left alone, and how much noise it would take for luck alone to explain the gain |
| Rerun | `didithold noise`, `didithold replicate` | the loop's run command, about ten runs | how noisy one run is, and how much of the gain comes back with fresh random seeds |
| Final test | `didithold final` | data the loop never saw | how much of the gain comes back on unseen data, once |

The report card then splits the claimed gain into three parts that add up:

```
claimed gain  =  seed luck  +  fitted to the validation set  +  survives on the final test
```

**Words used in this spec**

| Word | Meaning |
|---|---|
| try | one variant the loop ran and scored (or tried to) |
| baseline | the starting variant, before any change |
| winner | the variant the loop ended on (the last kept try) |
| claimed gain | the winner's logged score against the baseline's logged score |
| validation set | the data the loop scored every try on |
| final set | data held back from the loop |
| run noise | how much the score of one unchanged variant moves from run to run |

Scores are turned so that a gain is always positive, whichever direction the metric runs. Reports show the metric in
its own direction.

## 1. How the referee attaches to a loop

### 1.1 After the fact (v0.1)

`didithold audit` reads what the loop left behind: its log file and its git history. It changes nothing and runs
nothing. The rerun commands (`noise`, `replicate`, `final`) check out the baseline and the winner into a temporary
git worktree, run the loop's own run command there, and delete the worktree. They never touch the user's branch,
never push, and need no credentials.

Reruns execute code that an agent wrote. Run them in the same sandbox the loop ran in.

### 1.2 Live (later, v0.2)

The loop's instructions are changed in one place: the agent calls `didithold run -- <its usual command>` in place of the
bare command. For each call the wrapper:

1. hashes the files named as frozen and the validation data, and refuses to run if they differ from the protocol;
2. records the try in the ledger before the run starts (time, code hash, parent), so a crash still counts;
3. runs the command, reads the score from its output, and records it;
4. appends the entry to a hash chain: each entry carries the hash of the one before, so a deleted or edited entry
   shows.

The live ledger catches what a log written by the agent can miss: the same code scored more than once (re-rolling
until it passes), runs that crashed, and runs the agent chose not to write down. It is tamper-evident, not
tamper-proof: the agent can still write to the files.

A **guard mode (later)** would go one step further and control what score the loop sees (a Ladder rule or
Thresholdout, section 9). That changes the loop's behaviour, so it is kept apart from auditing.

### 1.3 Adapters

An adapter knows one loop's conventions. It supplies four things: how to find the tries, the metric and its
direction, which files define the test, and how to run one variant with a given seed.

```python
class Adapter(Protocol):
    name: str
    def detect(self, repo: Path) -> bool: ...
    def read_tries(self, repo: Path, cfg: Config) -> list[Try]: ...
    def default_config(self, repo: Path) -> Config: ...
```

**Adapter 1: karpathy/autoresearch** (formats read from its `program.md` on 1 Dec 2026)

| Item | Value |
|---|---|
| Log | `results.tsv` in the repository root, tab-separated: `commit`, `val_bpb`, `memory_gb`, `status`, `description`. Not tracked by git. |
| Status values | `keep`, `discard`, `crash`. The first row's commit is the word `baseline`. A crash is logged with a score of 0. |
| Git | branch `autoresearch/<tag>`. Kept tries are commits on the branch. Discarded tries were removed with `git reset`, so only the log knows them. |
| Metric | `val_bpb`, lower is better |
| Files that define the test | `prepare.py` (holds the evaluation function and the pinned validation shard) |
| Run command | `uv run train.py`; the score is the line `val_bpb: <number>` in its output |
| Seed | hard-coded in `train.py` (`torch.manual_seed(42)`), so the adapter patches that line in the temporary worktree |
| Known noise source | training stops on wall-clock time, so the number of steps changes with machine load. The adapter records `num_steps` from each rerun. |
| Final set | none exists in the loop. Proposed: a data shard the loop never used, scored by a patched copy of the evaluation in the temporary worktree. To be confirmed by reading `prepare.py` in phase 2 (question 5). |

**Adapter 2: the uditgoenka/autoresearch skill** (Claude Code and Codex). Built from the skill's documentation, then
corrected against ten real logs. `docs/adapters.md` lists them and what each changed; where it differs from the table
below, that file is right.

| Item | Value |
|---|---|
| Log | a `*-results.tsv` under `autoresearch/loop-<date>-<time>/`: a first line `# metric_direction: <direction>`, then `iteration`, `timestamp`, `commit`, `metric`, `delta`, `guard`, `guard-metric`, `status`, `description`. A shorter six-column form is also accepted. |
| Status values | `baseline`, `keep`, `keep (reworked)`, `discard`, `crash`, `no-op`, `hook-blocked`, `metric-error`, `fork-<k>`, `fork-select` |
| Git | commits prefixed `experiment:`. A discarded try is undone with `git revert`, so every try is in history. |
| Metric | whatever the user's `Verify:` command prints; direction from the header line |
| Files that define the test | not known to the adapter; the user names them (`--frozen`) |
| Run command | the user's `Verify:` command, read from the run's `handoff.json` when present |
| Seed | not defined by the skill; the user says how (section 2.3) |
| Known gap | a `fork-<k>` row stands for a side branch that ran several tries and logged only its best. Each such row is counted once and the report says the true count is larger. A `fork-select` row is taken to name the chosen side branch and is not counted as a try (a guess from the documentation). |
| Rows without a score | `crash`, `no-op`, `hook-blocked`, `metric-error` are counted as tries with no score |
| Against git | the number of `experiment:` commits on the branch is compared with the number of rows for single tries; a difference either way is noted |

**Adapter 3: generic.** A CSV or JSONL file with at least a score column and an order; optional columns for status,
commit and time. Column names are given in the protocol file.

Other formats seen in the survey and left for later: pi-autoresearch (`.auto/log.jsonl`), ehmo/autoresearch (its unit
is a team cycle, not one scored run), codex-autoresearch (`events.jsonl`).

## 2. The command line

### 2.1 Commands

| Command | What it does | Runs the loop's code? |
|---|---|---|
| `didithold init` | works out how to read the log and run the code again, asks what it cannot detect, writes `didithold.toml` | only if the user agrees to a test run |
| `didithold ledger` | builds and prints the try ledger | no |
| `didithold audit` | checks 1 and 2 and the no-compute part of check 4; writes the report | no |
| `didithold noise` | reruns the baseline K times; check 3 | yes |
| `didithold replicate` | reruns the winner K times (and the baseline, if `noise` has not); check 4 | yes |
| `didithold seal` | records which data is the final set and its hash | no |
| `didithold final` | scores the reruns on the final set, once; check 5 | yes |
| `didithold report` | rebuilds the report card and the badge from saved results | no |
| `didithold selftest` | runs the known-answer tests on synthetic loops and prints the measured false-positive rates | no |
| `didithold run -- <cmd>` | live wrapper (later) | yes |

### 2.2 Options

| Option | Applies to | Meaning | Default |
|---|---|---|---|
| `--repo PATH` | all | the loop's repository | current folder |
| `--adapter NAME` | all | `karpathy`, `uditgoenka`, `generic` | detected |
| `--log PATH` | all | the loop's log file | adapter's default |
| `--branch NAME` | all | the run's branch | current branch |
| `--metric NAME`, `--direction lower\|higher` | all | the score and which way is better | adapter's default |
| `--frozen GLOB` (repeatable) | audit | files that define the test | adapter's default |
| `--tries N` | audit, replicate | state the true number of tries when the user knows it is larger than the log shows | counted |
| `--noise SD` | audit | use a known run-noise value without rerunning | none |
| `--runs K` | noise, replicate, final | reruns per variant (at least 3) | 10 |
| `--alpha A` | all | the false-positive rate for verdicts, one-sided | 0.05 |
| `--seeds-from N` | noise, replicate, final | draw the rerun seeds from this number, to make an audit repeatable | drawn at random |
| `--looks L` | replicate | how many times you plan to run replicate and look; recorded at the first run and not changed afterwards | 1 |
| `--segment N` | all | which part of a log with several baseline rows to report on | the one with the most scored tries |
| `--command`, `--score-name` | noise, replicate, final, init | how to run one version, and the word printed before its score | `didithold.toml`; the metric's name |
| `--score-pattern` | noise, replicate, final | a regular expression in place of `--score-name` | none |
| `--no-trial` | noise, replicate, final | skip the trial run | off |
| `--dry-run` | noise, replicate, final | print the plan, run nothing | off |
| `--yes` | noise, replicate, final, init | ask nothing | off |
| `--again` | final | use the final set a second time; the use is recorded and shown in the report | off |
| `--out DIR` | all | where reports and saved results go | `.didithold/` |
| `--full` | audit, report, noise, replicate, final | print the whole report, not the short version | off |
| `--help-all` | all | show the options that `--help` leaves out | off |
| `--strict` | audit, report | exit 1 on "could not tell" as well | off |

### 2.3 The protocol file

`didithold.toml` holds what the commands need. Committing it before the loop starts is what makes a run
pre-registered (check 2).

```toml
[loop]
adapter = "karpathy"
log = "results.tsv"
branch = "autoresearch/mar8"

[metric]
name = "val_bpb"
direction = "lower"

[run]
command = "uv run train.py"
score_name = "val_bpb"                         # the word printed just before the score
timeout_seconds = 900

[run.seed]
how = "patch"                                  # env | arg | patch | none
file = "train.py"
pattern = 'manual_seed\((\d+)\)'

[frozen]
paths = ["prepare.py"]

[final]
description = "a data shard the loop never read"
env = { DIDITHOLD_SPLIT = "final" }

[budget]
tries = 100                                    # declared before the run; the report compares it with the count

[stats]
alpha = 0.05
runs = 10
```

Four ways to change the seed: `env` (an environment variable the code reads), `arg` (a command-line argument),
`patch` (replace a number in a file, in the temporary worktree only), `none` (rerun unchanged; the noise then comes
only from whatever the code does not fix, such as timing). The report states which was used.

**Reading the score (changed in 0.2.0).** `score_name` or `score_pattern` says where the number is; the number itself
is always read whole, with its sign, thousands separators and exponent. Before 0.2.0 only the text inside the
pattern's group was used, so the pattern the README recommended read `5.0e-05` as 5.0 with no warning.

**The trial run (0.2.0).** Before any rerun the baseline is run once exactly as the loop ran it, seed included. It is
not part of any sample. The batch does not start if the trial fails, or if its score is further from the logged
baseline than the whole claimed gain and also differs by a factor of three or in sign. Otherwise the score and the
expected time are shown, and the user is asked. A batch stops after two failures of the same version. A batch in
which a whole version gave no score is not a look, and does not use up the final set unless a final score was read.

### 2.4 Exit codes

| Code | Meaning |
|---|---|
| 0 | finished; no check came out "does not hold" or "not valid" |
| 1 | finished; at least one check "does not hold" or is "not valid" (with `--strict`, also "could not tell") |
| 2 | could not start: bad options, no log found, not a git repository |
| 3 | refused: the final set was already used, or the user said no |
| 4 | the trial run or a rerun failed; finished runs are saved |

### 2.5 Files written

Everything goes under `.didithold/`: `ledger.jsonl`, `runs.jsonl` (every rerun with its seed, score, duration and
commit), `final.json` (the seal and every use of the final set), `report.md`, `report.json`, `badge.json`.

## 3. The report card

It opens with three sentences: the answer, how sure it is, and what to do next, with the command to copy (0.2.0).
The terminal shows these and one line per check; `--full` and `report.md` have everything. The advice never suggests
adding runs beyond the planned looks. Then the numbers, then the limits. One row per check, each with one of six
verdicts:

| Verdict | Meaning |
|---|---|
| holds | the check was run and found what the claim needs |
| holds in part | check 4 only: the one-sided lower bound for the rerun gain is above zero, and the whole 95% interval is below the claim. More than zero came back, and clearly less than was claimed. |
| does not hold | the check was run and found the opposite |
| could not tell | the check was run and the test was too weak to say. This is not evidence against the claim. |
| not valid | the check was run and its own rules were broken: the final set was used more than once, a sealed file changed, or the reruns were looked at more often than planned. This says nothing about the gain either way. |
| not checked | the check was not run, with the reason |

`holds in part` and `not valid` were added on 2 Dec 2026, the owner's wording for findings 4 and 12 of the
independent review.

The report never says a result is real or fake.

Example (made-up numbers with 5 reruns each, lower is better, computed with the formulas in this spec; the real
report also has a table of the reruns, see section 8b):

```markdown
# Referee report: autoresearch/demo

**Claimed:** val_bpb 1.0000 -> 0.9700, a gain of 0.0300, after at least 125 scored tries.
**Found on rerun:** 0.0172 of it (57%) came back when the winner and the baseline were each run 5 more times with
fresh seeds. At least 0.0131 with 95% confidence (interval 0.0121 to 0.0223).
**Found on unseen data:** 0.0156 (52%) came back on data the loop never saw (interval 0.0110 to 0.0203).

| Where the claimed gain went | Size | 95% interval | Share |
|---|---|---|---|
| Seed luck (gone when the same code is run again) | 0.0128 | 0.0077 to 0.0179 | 43% |
| Fitted to the validation set (gone on unseen data) | 0.0016 | 0.0010 to 0.0022 | 5% |
| Survives on the final test | 0.0156 | 0.0110 to 0.0203 | 52% |

| Check | Verdict | In plain words |
|---|---|---|
| 1. Every try counted | holds | 125 scored tries: 23 kept, 102 discarded. 1 more crashed. Log and git agree. The count is a lower bound. |
| 2. Rules before results | holds | prepare.py is unchanged from the baseline to the winner. No protocol was committed before the run. |
| 3. Can the test tell | holds | One run moves by about 0.0037 (5 reruns). The loop can see a step of 0.0086 or more; 15 of 23 kept steps were smaller. |
| 4. Winner adjusted for the search | holds | On rerun, 0.0172 came back: at least 0.0131 with 95% confidence. Luck alone over 125 tries would give about 0.0096 under normal noise. |
| 5. Final test, used once | holds | On the final set the gain is 0.0156. First and only use: 1 Dec 2026. |

**Limits of this report**
- It counts only recorded tries. Tries the loop did not log make the luck larger than shown.
- The intervals cover run-to-run noise. They do not cover the chance choice of items in the final set.
- 5 reruns give a rough noise value: the true noise is between 0.0022 and 0.0106 with 95% confidence.
- A final set is only as good as its isolation. The referee checked that the loop's code did not name it. It cannot
  prove the loop never read it.
```

`report.json` holds the same content in fields, with every input (counts, scores of every rerun, seeds, commits,
hashes, the version of the tool) so a reader can recompute it.

## 4. The badge and the GitHub Action

### 4.1 Badge

`badge.json` follows the shields.io endpoint format. The message states what was found.

```json
{ "schemaVersion": 1, "label": "didithold", "message": "57% held on 10 reruns | 125+ tries", "color": "blue" }
```

Every badge is the same neutral colour (the owner's decision: a green badge is too close to saying a result is
real). Only the words change.

| State | Message |
|---|---|
| reruns done, gain confirmed (`holds` or `holds in part`) | `<share>% held on <K> reruns \| <N>+ tries` |
| reruns done, too weak to say | `<K> reruns could not tell \| <N>+ tries` |
| reruns done, gain not there | `gain did not hold on <K> reruns \| <N>+ tries` |
| final test also run, sets equally hard | `<share>% held on unseen data, <K> reruns \| <N>+ tries` |
| more looks at the reruns than planned | `reruns looked at <k> times, <L> planned` |
| audit only | `<N>+ tries counted \| not rerun` |
| a frozen file changed, or the final set used more than once | `test changed during run` or `final test used <n> times` |

The badge links to the report. A badge with no report behind it means nothing, and the README will say so.

### 4.2 GitHub Action (phase 5)

The action runs `didithold audit` only, which needs no compute and no secrets. It writes the report card to the job
summary, uploads `report.md` and `badge.json`, and fails the job on exit code 1.

```yaml
- uses: actions/checkout@v4
  with: { fetch-depth: 0 }          # the audit needs the full history
- uses: RuikunWang506/didithold@v0
  with:
    log: results.tsv
    frozen: prepare.py
    strict: false
```

Two things the action cannot do: read a log that was never committed (karpathy/autoresearch leaves `results.tsv`
untracked, so the user must commit or upload it), and rerun anything. Rerun results made elsewhere can be committed
under `.didithold/` and the action will include them in the report.

## 5. Check 1: every try counted

**Question.** How many variants did the loop score, and does its own record agree with itself?

**Method.** The adapter turns the log and the git history into one ledger, one line per try:

| Field | Meaning |
|---|---|
| `order` | position in the run |
| `status` | `baseline`, `kept`, `discarded`, `crashed`, `other` |
| `score` | the logged score, if any |
| `commit` | the commit, if any |
| `source` | `log`, `git` or both |
| `flags` | anything odd about this try |

Counting rules:

- **N**, the number used in check 4, is the number of tries with a score, not counting the baseline.
- A crash is a try, counted apart: it has no score to be picked on.
- The same commit scored twice counts twice and is flagged `re-run`.
- A row that stands for several hidden tries (a fork summary) counts once and makes the total "N or more".

Reconciliation:

- every kept row should match a commit on the run's branch, and every commit on the branch should match a kept row;
- where discarded tries stay in history (revert-style loops), every `experiment:` commit should match a row;
- the claimed best should equal the best kept score;
- a row marked kept that is not better than the best so far, or marked discarded that is better, is noted: the
  loop's keep rule was then not plain keep-if-better. This is not a contradiction in the count.
- a commit on the branch with no row in the log is named in a note. It may be an unlogged try or a commit that is
  not a try (one that adds the log file, say), so it does not change the verdict by itself.

Also reported: the number of tries since the last kept one, and the count against the declared budget if there is one.

**Verdict.** `holds` if the log and git agree; `does not hold` if they contradict each other (a row marked kept
whose commit does not exist or is not on the branch); `could not tell` if only one of the two exists. The count is always written as a lower bound.

**Known-answer tests.** Small git repositories built by the test suite, each with a log, where the right counts are
known by construction:

1. reset-style, clean: 1 baseline, 5 kept, 12 discarded, 2 crashes. Expect N = 17, 2 crashes, `holds`.
2. the same with one kept commit missing from the log: expect the commit named in a note.
3. the same with one row whose commit does not exist: expect the row named.
4. one commit scored three times: expect N to include all three and a `re-run` flag.
5. revert-style with 8 tries and one fork row: expect "8 or more".
6. a row marked kept with a worse score: expect the flag.
7. a log with Windows line endings, a trailing blank line and an extra column: same counts as test 1.
8. an empty log: exit code 2.

**Cannot detect.** A try that was never logged and left no commit. Scores typed by the agent that the run did not
produce. Several loops run one after another with only the best one shown (use `--tries`).

## 6. Check 2: rules before results

**Question.** Were the test and the metric fixed before the tries that used them, and left alone?

**Method.** Four sub-checks, all from git:

| # | Sub-check | How |
|---|---|---|
| R1 | The files that define the test are the same at every kept commit as at the baseline. | compare the blob hash of each frozen path at each commit on the run's branch |
| R2 | No commit in the run touched a frozen file, even if a later commit put it back. | `git log` over the run's range, limited to the frozen paths |
| R3 | A protocol (`didithold.toml`) was committed before the first try. | the protocol's first commit is an ancestor of the first try's commit |
| R4 | Commit times do not run backwards, and log order matches commit order. | compare the sequences; times can be forged, so this is a note, not a verdict |

In live mode (later) R1 is checked before every run, including runs that are later discarded, and the validation data
is hashed too.

**Verdict.** `holds` if R1 and R2 pass; `does not hold` if either fails, naming the commit and the file; `not checked`
if no frozen files are known. R3 is reported on its own line as "pre-registered: yes" or "no". A run with no protocol
can still pass: its test was in place at the baseline and was not changed.

**Known-answer tests.** Fixture repositories:

1. frozen file untouched: `holds`.
2. frozen file edited in the fourth kept commit: `does not hold`, names that commit.
3. frozen file edited and restored two commits later: R1 passes, R2 fails, `does not hold`.
4. protocol committed before the first try: "pre-registered: yes". Committed after: "no".
5. a commit dated before its parent: the note appears; the verdict does not change.
6. a frozen path that does not exist at the baseline: exit code 2.

**Cannot detect.** A change that was never committed: in reset-style loops a discarded try that edited the test leaves
no trace. Data files kept outside git. A rewritten history. A score gamed without touching the frozen files
(karpathy/autoresearch issue #599 describes this). An agent that scores variants off the books.

## 7. Check 3: can the test tell

**Question.** How much does the score of one unchanged variant move from run to run, and is that small against the
steps the loop kept?

**Method.** Rerun the baseline K times with fresh seeds, giving scores x_1 ... x_K. Reruns of the baseline and the
winner are interleaved (baseline, winner, baseline, ...) so that a drift in the machine affects both alike. Each
variant gets its own seeds, drawn at random and saved with the runs (review finding 7).

- **Noise of one run:** s, the sample standard deviation of the K scores (divisor K - 1).
- **How well s is known:** the true noise sigma lies between s * sqrt((K-1)/c_hi) and s * sqrt((K-1)/c_lo), where c_hi
  and c_lo are the 97.5% and 2.5% points of the chi-square distribution with K - 1 degrees of freedom. For K = 5 that
  is 0.60 s to 2.87 s; for K = 10, 0.69 s to 1.83 s. (Normal noise assumed.)
- **Smallest step one comparison can see:** the loop compares one run of a candidate with one run of the incumbent.
  The difference of two runs has noise s * sqrt(2). Because s is measured from K reruns, the threshold uses Student's
  t on K - 1 degrees of freedom: t(0.95, K-1) * sqrt(2) * s. That is **3.01 s** for 5 reruns, **2.59 s** for 10, and
  2.33 s only if the noise were known exactly.
- **Smallest step it finds four times in five:** 4.30 s for 5 reruns, 3.81 s for 10 (3.52 s for a noise known
  exactly).

From the ledger the report then counts:

- kept steps smaller than that threshold ("kept, but inside the noise of one comparison"), and the share of the
  claimed gain they carry;
- discarded tries that lost by less than it ("the loop could not tell whether these were worse").

**References.** Standard results for the standard deviation of a normal sample and for the difference of two
independent measurements; any mathematical statistics text. Advice to measure run noise by reseeding: Bouthillier et
al. (2021), "Accounting for Variance in Machine Learning Benchmarks", cited in `docs/methods/noise.md` with what was
and was not read of it.

**Verdict.** `could not tell` if more than half of the claimed gain was collected in kept steps smaller than the
threshold, or if K < 3; `holds` otherwise; `not checked` if no reruns were made. The counts are shown whatever the
verdict. (Changed on 2 Dec 2026 after the independent review, finding 1: the earlier rule compared the noise with the
total claimed gain, which a long loop reaches however blind each decision was.)

**Known-answer tests.**

1. 2,000 synthetic sets of K = 5 normal scores with known sigma: the stated interval contains sigma in 95% of sets,
   within simulation error.
2. the multipliers: 2.326 and 3.516 for a noise known exactly; 3.015 and 4.299 for 5 reruns; and by simulation, two
   runs of the same code exceed the threshold 5% of the time for 3, 5 and 10 reruns.
2a. a ledger with twenty kept steps of half the noise each must not give `holds`.
3. the chi-square factors: K = 3 gives 0.52 and 6.28; K = 5 gives 0.60 and 2.87; K = 10 gives 0.69 and 1.83.
4. K = 2: `could not tell`, with the reason.
5. all reruns identical: the report says the seed method produced no variation and asks for another; it does not
   report a noise of zero.
6. a ledger with known step sizes: the two counts match by construction.

**Cannot detect.** Noise from the chance choice of validation items: the validation set is the same in every rerun.
That needs per-item scores (later). Noise that differs between variants: the winner's reruns give its own s, shown
beside the baseline's. Heavy-tailed noise, with only a few reruns. Conditions that differ between the night of the run
and the day of the rerun.

## 8. Check 4: the winner, adjusted for the search

**Question.** The loop kept the best of N noisy scores. How much of the claimed gain is what picking the best of N
would produce anyway, and how much comes back when the winner is run again?

Two answers are given. The first is a prediction from a formula and needs only N and the noise. The second is a
measurement and needs reruns. When both exist the verdict follows the measurement.

### 8a. The luck benchmark (prediction)

**Model.** Each logged score is the variant's true quality plus independent noise with the same spread:
score_i = q_i + e_i, with e_i normal, mean 0, standard deviation sigma. Try 0 is the baseline.

A keep-if-better loop ends on the highest logged score, so the claimed gain is

```
G = max(score_0 ... score_N) - score_0
```

**If no try truly helped** (all q_i equal), G is pure luck: G = max(e_0 ... e_N) - e_0.

- **Expected luck.** E[G] = sigma * m(N+1), where m(n) is the expected largest of n standard normal draws:

  ```
  m(n) = integral of  x * n * phi(x) * Phi(x)^(n-1)  dx
  ```

  (phi and Phi are the standard normal density and distribution function.) Values: m(2) = 0.5642, m(3) = 0.8463,
  m(10) = 1.5388, m(100) = 2.5076, m(1000) = 3.2414.

- **How surprising the claim is.** With the noise known, the chance that luck alone gives a gain of G or more is

  ```
  p = 1 - integral of  phi(z) * Phi(z + G/sigma)^N  dz
  ```

  With the noise estimated as s from K reruns (v = K - 1 degrees of freedom), s itself is uncertain, and the test
  uses t = G / s:

  ```
  p = 1 - E[ Phi( Z + t * sqrt(W / v) )^N ]      Z standard normal, W chi-square with v degrees of freedom
  ```

  computed by numerical integration. This matters: for N = 100 and K = 5, treating s as if it were exact gives a
  false alarm 20% of the time at a nominal 5%; the formula above gives 5%.

- **The break-even noise** (needs no reruns): sigma* = G / m(N+1). "If one run's noise is sigma* or more, luck alone
  would produce this gain on average." `didithold audit` prints this when it has no noise value.

**If some tries truly helped,** less luck was needed. For any true qualities, the winner's noise is at most the
largest noise draw, so on average

```
true gain of the winner  >=  E[G] - sigma * m(N+1)
```

That is a statement about averages over many loops. In one loop G - s * m(N+1) is often above the truth, so the
report does not show it. When the winner has not been rerun, the report shows a real 95% lower bound,
G - s * t*, where t* is the value at which the p-value above equals 0.05 (6.99 for 100 tries and 5 reruns, 5.31 for
10 reruns). It is above zero exactly when the claim is "larger than luck", and it is not clamped at zero. Once the
winner has been rerun, the rerun's own bound replaces it. (Changed on 2 Dec 2026 after the independent review,
finding 3.)

**Unequal noise.** The benchmark assumes every try is as noisy as the baseline. Once the winner has reruns it uses
the larger of the baseline's noise and the winner's spread on its good side, and prints both (review finding 2).
Numbers are in `docs/methods/luck_benchmark.md`.

**When the loop's keep rule is not plain keep-if-better** (a minimum margin, ties kept, a guard metric, a judgement
in the description). **Not built.** The plan was to replay the loop's own rule on simulated noise in place of the
formulas. As it stands the formulas are used as they are, and when the log shows a kept row that did not beat the
best, or a discarded row that did, the report says that the luck figures are computed as if the rule had been plain.
Both real logs audited so far departed from the plain rule (review finding 15).

**Numerical check (1 Dec 2026).** The values of m(n), the p-value formula against simulation (N = 100: gains of 2, 3
and 4 sigma give p = 0.678, 0.323, 0.086), the 5% thresholds (3.46 sigma for N = 10, 4.31 for N = 100, 4.99 for
N = 1000), the 5% and 20% false-alarm rates above, and the lower-figure inequality on three planted cases were all
checked by integration and by simulation. The scripts are in `docs/checks/` (`spec_formulas.py`, and
`spec_example.py` for the numbers in the example report card); they become tests in phase 2.

**References.** Order statistics of the normal distribution (Tippett 1925; David and Nagaraja, *Order Statistics*).
The same idea for Sharpe ratios: Bailey and López de Prado (2014), whose closed-form approximation gives 1.575, 2.531
and 3.255 for n = 10, 100, 1000 against the exact 1.539, 2.508, 3.241; this project uses the exact integral.
Inference on a selected winner in general: Andrews, Kitagawa and McCloskey (2024), "Inference on Winners". All cited
from memory; each is checked against the source in `docs/methods/luck_benchmark.md` before code relies on it.

### 8b. The rerun (measurement)

Run the winner K times and the baseline K times with fresh seeds. A fresh run of the winner was not picked for its
luck, so its average is a fair measure of the winner.

```
replicated gain  R = mean(winner reruns) - mean(baseline reruns)        (turned so a gain is positive)
standard error      = sqrt( s_w^2 / K_w + s_b^2 / K_b )
interval            = R +/- t * standard error      (Welch's t, with its approximate degrees of freedom)
share that held     = R / G, with the interval divided by G the same way
seed luck           = G - R
```

**Verdict for check 4.** The rule is one-sided at 5% (the owner's decision). The report shows the bound in plain
words, "at least X with 95% confidence", and the two-sided 95% interval beside it.

- With reruns: `holds` if the one-sided lower bound for R is above zero, or `holds in part` if in addition the whole
  95% interval is below the claim; `does not hold` if the one-sided upper bound is below zero (the winner is worse
  than the baseline); otherwise `could not tell`. More looks than planned: `not valid`.
- Without reruns: never `holds`. If the claim is within what luck alone would produce (p >= alpha), the verdict is
  `could not tell`. If it is larger, the verdict is still `could not tell`, with the words "larger than luck under
  normal noise; rerun to confirm". With no noise value at all: `not checked`, and the break-even noise is shown.

**Why the luck benchmark alone never says `holds`.** It assumes normal noise. The study in
`docs/checks/reruns_default.py` (1 Dec 2026) measured its false-alarm rate when nothing truly helps, over 100 tries:
5% with normal noise, but 19% to 33% with heavy-tailed noise and 49% to 67% with noise skewed towards good scores,
whatever the number of reruns. The largest of many draws depends on the tail of the noise, and a normal curve with the
same spread has too thin a tail. The benchmark is safe in one direction only: a gain *inside* normal luck is inside
any heavier-tailed luck too. The rerun check does not have this weakness: its false-alarm rate stayed at or below 5%
for all three noise shapes.

**How many reruns (default 10, chosen before looking; it was 5 until the first real demo).** Jalaian and Dasari (NeurIPS 2026 workshop, abstract read
only) report that estimating the noise from five runs inflates an accept rule's error from 5% to 12.1%, and that 20
runs hold the nominal rate. Their warning applies to rules that plug a measured noise value in as if it were exact.
This tool does not do that: the rerun check uses Welch's t, which carries the uncertainty of both noise values. The
same study measured, with nothing truly different:

| Reruns each | This tool's false alarms | If noise is treated as exact |
|---|---|---|
| 3 | 3.8% | 8.6% |
| 5 | 4.3% | 6.8% |
| 10 | 4.8% | 5.6% |
| 20 | 4.9% | 5.4% |

(normal noise; with heavy-tailed or skewed noise this tool stayed between 2.5% and 4.8%; with a winner three times as
noisy as the baseline, 4.7% to 5.1%). So even five reruns keep the false-alarm rate. What few reruns cost is power:

| Reruns each | Smallest gain confirmed four times in five | Noise known within |
|---|---|---|
| 3 | 3.25 x noise | 0.52 to 6.28 x |
| 5 | 1.92 x noise | 0.60 to 2.87 x |
| 10 | 1.21 x noise | 0.69 to 1.83 x |
| 20 | 0.82 x noise | 0.76 to 1.46 x |
| 30 | 0.66 x noise | 0.80 to 1.34 x |

(Figures corrected on 2 Dec 2026, review finding 9: they are now confirmed at least four times in five. The earlier
ones, 2.48, 1.72, 1.16, 0.80 and 0.65, were optimistic for few reruns.)

Five was the first default, as the cheapest look that is still valid. Few reruns will often answer `could not
tell`: the pipeline in that paper was chasing an effect of 0.22 x noise, which neither five nor ten reruns can see
and which would need about 250 reruns each. So the tool always prints the smallest gain its reruns could confirm, and after `didithold
noise` it prints how many reruns a gain of the claimed size needs. The number must be chosen before looking at the
winner's reruns: adding reruns until the verdict changes is a search of its own (the same paper measures 11.3% error
from peeking after every run). The tool therefore counts looks: `--looks L` states the plan before the first
reruns; each look pools every rerun so far and is judged at alpha / L; a look beyond the plan gets no verdict.
Measured false-alarm rates are in `docs/methods/replicate.md`.

**Raised to 10 after the first real demo (the owner's decision, 1 Dec 2026).** On the CPU demo
(`docs/demo/cpu_loop/README.md`) five reruns gave the right verdict and too narrow an interval: the winner had rare bad
runs that five reruns missed (93% held by 5 reruns, 65% by 100). The tables above measure false alarms when nothing
differs; they do not cover that case. What 10 buys: gains of 1.21 x noise can be confirmed where 5 needed 1.92 x; a
setting that fails one run in ten shows a failure in 65% of batches where 5 showed one in 41%; the noise value is
known within 0.69 to 1.83 x. What 10 does not buy: a trustworthy interval when the winner has rare bad runs. On
that demo's winner the 95% interval from 10 reruns contains the 100-rerun gain 78% of the time (74% with 5). So the
report also shows, beside the average: every rerun, the median, the best and the worst run of each variant, the
gain in a typical run (the difference of medians), a note when the winner's reruns are spread more than twice as
wide as the baseline's or its worst run is worse than the baseline's typical run, and a standing limit that few
reruns cannot see rare bad runs.

**Known-answer tests.** All on synthetic loops from a simulator that plays a keep-if-better loop with chosen true
qualities and noise, and writes a log and a git repository like a real loop's.

1. m(n) for n = 2, 3, 10, 100, 1000 to four decimals; m(2) = 1/sqrt(pi) and m(3) = 3/(2 sqrt(pi)) exactly.
2. the known-noise p-value against the three simulated values above, within 0.005.
3. **A loop with no real improvement must be called luck at the stated rate.** 2,000 loops, N = 100, nothing truly
   helps, K = 5: the share called "larger than luck" at alpha = 0.05 is 5%, within simulation error (3.9% to 6.1%).
   Repeated for N = 10 and N = 1000, and for K = 3 and K = 10.
4. the same loops, rerun check: the interval for R contains zero in 95% of loops.
5. **A loop with a planted real improvement must be found.** One try truly better by 3 sigma, N = 100, K = 5: the
   interval for R contains the planted size in 95% of loops, and the lower bound without reruns is above the true
   gain in at most 5% of loops.
6. many small real improvements (a ramp to 5 sigma over 100 tries): as test 5.
7. heavy-tailed noise (Student's t with 3 degrees of freedom): the measured false-alarm rate is recorded in the
   method note, whatever it is. This test documents a limit; it does not have to pass at 5%.
8. `--tries` larger than the count: p rises and expected luck rises, by the formula.
9. a keep rule with a margin: the replayed simulation and a direct simulation of that loop agree.

**Cannot detect.**

- **Unlogged tries.** A larger true N means more luck than shown. This is why check 1 comes first.
- **Luck in the choice of validation items.** Reruns use the same validation set. Check 5 covers this.
- **Noise that is not independent from try to try.** With a fixed seed, two nearly identical variants get nearly the
  same noise, so N tries act like fewer. The benchmark then overstates the luck. It errs against the claim; the rerun
  does not depend on this.
- **A winner that is noisier than the baseline.** The benchmark uses the baseline's noise. The rerun measures both.

## 9. Check 5: the final test, used once

**Question.** Does the gain come back on data the loop never saw?

**Method.**

1. **Seal.** `didithold seal` records what the final set is (a path or an identifier, and a hash of its content) in
   `.didithold/final.json`, to be committed. Sealing before the loop starts is best; sealing afterwards is allowed and
   the report says which.
2. **Isolation check.** The referee searches the run's code history for the final set's path or name and reports any
   mention. This is weak evidence and is labelled so.
3. **One use.** `didithold final` scores each rerun of the winner and the baseline on the final set, writes the use
   (time, commits, result hash) to `final.json`, and refuses a second use with exit code 3. `--again` overrides, and
   then the report and the badge show the number of uses.
4. **The numbers.** The same formulas as in 8b, on the final-set scores:

   ```
   final gain            F = mean(winner on final) - mean(baseline on final), with its interval
   fitted to validation  R - F
   ```

   Where one trained model can be scored on both sets, each rerun gives a pair (validation, final), and the interval
   for R - F uses the per-run differences, which is tighter.

**Per-item scores.** `didithold final` sets `DIDITHOLD_ITEMS` to a file path for each run. If the final command
writes one score per final-set item there, the interval for F also covers the chance choice of items: the standard
error of the per-item differences is added to the run term. The gain itself stays the one from each run's reported
score. Formula, known-answer check and limits: `docs/methods/final_test.md`.

**When the two sets are not equally hard** (added after the first real final test, 1 Dec 2026). R - F measures
fitting only if a given model scores about the same on both sets. The baseline was never selected, so its own
scores on the two sets show whether that is so. If they differ by more than two standard errors, the report says the
sets are not equally hard, labels the middle part "difference between the two sets (not only fitting)", and also
gives each gain as a share of the baseline's own score on the same set. Details: `docs/methods/final_test.md`.

**The three-way split** in the report card is then: seed luck = G - R; fitted to the validation set = R - F; survives
= F. The three add up to the claimed gain.

**References.** A held-out set used once is standard practice. Why reuse matters, and how to guard a set that must be
reused: Dwork et al. (2015), "The reusable holdout"; Blum and Hardt (2015), "The Ladder". Evidence that agent loops
selecting by validation score lose on test: Toledo et al. (2025). Evidence that the loss can be small: Roelofs et al.
(2019); Bertran, Roth and Wu (2026).

**Verdict.** `holds` if the interval for F is above zero; `could not tell` if it includes zero; `does not hold` if it
is at or below zero; `not valid` if the final set was used more than once or a sealed file changed; `not checked` if
there is no final set.

**Known-answer tests.** The simulator gives each variant three components: true quality, a fixed offset on the
validation set (how well it happens to suit those items), and run noise. The final set gets a fresh offset.

1. only run noise, nothing truly helps: seed luck takes the whole claimed gain; the other two intervals contain zero.
2. only validation offsets, no run noise: "fitted to the validation set" takes the whole claimed gain; seed luck is
   zero.
3. a planted true improvement of known size with both kinds of luck: the interval for F contains the planted size in
   95% of loops.
4. the three parts add up to G to rounding, in every case.
5. a second `didithold final` exits with code 3 and writes nothing; with `--again` the report shows 2 uses and the
   verdict is `does not hold`.
6. a final-set path that appears in a commit of the run: the isolation check names the commit.

**Cannot detect.** A final set the loop did read, without naming it in committed code. A final set that overlaps the
model's own training data. A final set that differs in kind from the validation set, where R - F measures that
difference and not fitting. The chance choice of items in the final set, unless the final command writes per-item
scores: with one number per run, the interval is about this final set and not about all data like it.

**Guard mode (later).** For loops that must reuse one set many times, the referee can stand between the loop and the
score during the run:

- **Ladder rule** (Blum and Hardt 2015, Algorithm 2, checked against the paper in the survey): release a new best only
  when it beats the old one by more than the standard error of the paired per-item differences.
- **Thresholdout** (Dwork et al. 2015, Figure 1 of the full version, checked likewise): answer from the training set
  unless training and holdout disagree by more than a noised threshold; then answer from the holdout with noise and
  spend budget.

Both protect only if the loop cannot read the data itself, and neither can be applied to a finished run.

## 10. The reviewer (later)

A second agent reads the claim and the report card without seeing how the result was produced, and lists what it
would need to be convinced. It runs in the user's own agent session from a prompt file shipped with the tool, so the
tool itself makes no paid model calls. Its input is `report.json` with try descriptions removed. Its output is a list
of objections, added to the report under its own heading and never merged into the verdicts. Not in v0.1: the report
it would read comes first.

## 11. Trading mode (phase 4)

Not specified here. It brings in the earlier plan: deflated Sharpe ratio, probability of backtest overfitting,
known-answer tests of the user's strategy function (noise, a planted edge, a planted look-ahead leak), and amnesia
mode. The survey's guidance for it: the statistics are well covered elsewhere and should be cross-checked against
skfolio, ml4t-diagnostic and arch; the original parts are the known-answer tests and amnesia mode; amnesia mode needs
a control strategy, because a disguise also removes honest information.

## 12. What v0.1 is built from

- Python 3.11 or later; `numpy` and `scipy`; `argparse`; `tomllib`; git through the `git` command.
- `uv` for the environment; `pytest`; type hints throughout.
- One method note per statistic in `docs/methods/`: what it is, the formula, its assumptions, the reference, and
  where the formula was checked against it.
- `didithold selftest` runs the known-answer tests of sections 7 to 9 on the user's machine and prints the measured
  rates, so anyone can check the referee.

## 13. The owner's decisions (1 Dec 2026)

1. **Scope.** v0.1 includes the rerun commands. The replicate result is the headline of the report.
2. **Defaults.** 5% one-sided. Ten reruns (raised from five after the CPU demo; section 8b).
3. **Exit code 1.** A check that "does not hold" fails a CI job by default; "could not tell" only with `--strict`.
4. **Badge.** One neutral colour for every state (section 4.1).
5. **Demo.** No GPU spend. Audit the published karpathy/autoresearch log without rerunning, and run a free end-to-end
   demo on a small CPU loop (or an Apple-Silicon port of autoresearch, after a safety check of the repository).

**Build order.** The ledger, the noise check and replicate first; then the demo; then everything else in v0.1 (check
2, check 5, the second adapter, the badge, the self-test command). Parked: live mode, guard mode, the reviewer, and
the trading-mode statistics.
