# The GitHub Action

Status: checked for syntax and its script run locally. Its first run on GitHub was in this repository's own tests.

The action runs `didithold audit` on every push. That command reads the loop's log and git history. It runs none of
the loop's code, needs no secrets and costs no compute. It writes the report card to the job summary, keeps the
report files as an artifact, and fails the job when a check "does not hold".

```yaml
name: didithold
on: [push]
permissions:
  contents: read
jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0   # the audit needs the full history
      - uses: RuikunWang506/didithold@v0
        with:
          log: results.tsv
          frozen: prepare.py
```

| Input | Meaning | Default |
|---|---|---|
| `path` | folder of the loop's repository | `.` |
| `log` | the loop's log file | detected |
| `metric`, `direction` | score column and which way is better | the adapter's |
| `frozen` | files that define the test, separated by spaces | the adapter's |
| `strict` | also fail on "could not tell" | `false` |

Three things to know:

- **The log must be in the repository.** karpathy/autoresearch leaves `results.tsv` untracked, so commit it (or
  upload it in an earlier step) before the action runs.
- **The action cannot rerun anything.** Reruns need the loop's own compute. Run `didithold replicate` where the loop
  ran, commit the `.didithold/` folder, and the action includes those results in its report.
- **Fetch the full history.** With the default shallow checkout the audit cannot walk the run's commits.

To show the badge, publish `badge.json` somewhere public (a `gh-pages` branch or a gist) and point shields.io at it:

```markdown
![didithold](https://img.shields.io/endpoint?url=<public url of badge.json>)
```
