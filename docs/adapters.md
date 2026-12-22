# Adapters: what each one assumes, and what it was checked against

An adapter tells the tool how one loop records its tries. Each section says where the knowledge came from.

## karpathy/autoresearch

| Item | Value | Checked against |
|---|---|---|
| Log | `results.tsv` in the repository root: `commit`, `val_bpb`, `memory_gb`, `status`, `description` | the published run on branch `exp/H100/mar8` (126 rows) |
| Status words | `keep`, `discard`, `crash`; the first row's commit is the word `baseline`; a crash has a score of 0 | the same run |
| Git | kept tries are commits on the branch; a discarded try was removed with `git reset` | the same run: all 22 kept rows are on the branch in order |
| Files that define the test | `prepare.py` | the loop's `program.md` |
| Not checked | reruns and the final test on this loop: they need a GPU | |

## The uditgoenka/autoresearch skill (Claude Code and Codex)

Written first from the skill's documentation, then corrected on 1 Dec 2026 against ten real logs found on GitHub by
a code search. The logs were read through the GitHub API. None is copied into this repository: their licences are
unknown. The test fixtures use made-up rows in the same structure.

**The ten logs**

| Repository | File | Rows | What it showed |
|---|---|---|---|
| skmtc/skmtc | `autoresearch/loop-260528-1647/results.tsv` | 2 | direction written as `higher_is_better`; full commit hashes |
| mzdluo123/webmux | `autoresearch/loop-261020-ui/loop-results.tsv` | 4 | the file can be named `loop-results.tsv`; a score of 0 is a real score |
| bshk-app/playwake | `autoresearch/loop-261123-1329/results.tsv` | 6 | four `baseline` rows; one baseline with no score |
| bshk-app/playwake | `autoresearch/loop-261124-0936/results.tsv` | 29 | seven `baseline` rows; `no-op` rows that carry a score; `keep-candidate`; commits written `-` or `uncommitted` |
| special-place-ai-heaven/GW2_Build_Optimizer | `autoresearch/loop-260907-2209/loop-results.tsv` | 4 | `interrupted` with a score of `NA`; `provisional` |
| raphaelschwinger/autoresearch-dqn | `autoresearch-results.tsv` | 40 | the older single file in the repository root with seven columns; `verify`; several tries scored in one parallel round |
| sacredvoid/alignrl | `autoresearch-results.tsv` | 16 | seven columns |
| joblas/joestechsolutions-nextjs | `autoresearch-results.tsv` | 21 | seven columns; a discarded row better than the best kept |
| HubDev-AI/nx.me | `card-web/autoresearch-results.tsv` | 1 | a log with a baseline and nothing else; a log outside the repository root |
| juanmackie/autoresearch-a0 | `autoresearch/regression-260821-2225/regression-results.tsv` | 4 | the skill's other commands write files with other columns; these are not loop logs |

**What changed in the adapter because of them**

| Before (from the documentation) | After (from the logs) |
|---|---|
| direction read as `lower` or `higher` | also `lower_is_better`, `higher_is_better`, and anything containing "min" or "max" |
| one nine-column form and a six-column form | columns are found by name; the seven-column form is the common older one |
| log searched under `autoresearch/*/` | `autoresearch/loop-*/*results.tsv`, then `autoresearch-results.tsv`; files of other commands are left alone |
| one baseline per log | **each `baseline` row starts a new segment.** Scores in different segments are not comparable (another device, another way of measuring). The report covers one segment, by default the one with the most scored tries, and says so; `--segment` picks another |
| `no-op` counted as a try with no score | `no-op` and `verify` are measurements of an unchanged state: they have a score and are not tries. The report lists them, since against the kept score before them they show how much the score moves by itself |
| unknown | `keep-candidate` and `provisional` are scored tries that were neither kept nor discarded; `interrupted` has no score |
| every status word known | any other word is named in a note; its rows count as tries if they have a score |

**Still from the documentation only**

- `fork-<k>` and `fork-select` rows. None of the ten logs has them. The adapter counts a `fork-<k>` row once, marks
  the count as a lower bound, and does not count `fork-select`.
- The comparison of `experiment:` commits with log rows. Most of the real logs name few commits (`-` is common), so
  on those logs the tool can only read the log.

**What these logs say about how the skill is used**

- The keep rule is often not keep-if-better on the logged number: rows are kept on side measurements written in the
  description, tries are scored in parallel rounds, and a starting point is re-measured when conditions change. The
  tool notes each of these; it does not treat them as errors.
- Two of the ten logs remark on noise in their own descriptions (a try that scored the maximum in a parallel round
  and far lower on confirmation; a final verification "with high variance").

## Generic

Any CSV, TSV or JSONL file with a score column. Column names are given with `--metric` or in `didithold.toml`. With
no status column, kept and discarded are replayed from the scores as keep-if-better, and the report says so.
