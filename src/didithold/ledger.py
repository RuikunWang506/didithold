"""Check 1: the try ledger. Counts every recorded try and reconciles the loop's log with git.

docs/SPEC.md section 5. The count is always a lower bound: only recorded tries can be counted.
"""

from __future__ import annotations

import csv
import io
import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import gitio
from .stats import orient

KEPT, DISCARDED, CRASHED, BASELINE, OTHER = "kept", "discarded", "crashed", "baseline", "other"
MEASURED = "measured"  # a scored run of an unchanged state: not a try, because nothing could be kept

_STATUS_WORDS = {
    "keep": KEPT,
    "kept": KEPT,
    "keep (reworked)": KEPT,
    "discard": DISCARDED,
    "discarded": DISCARDED,
    "revert": DISCARDED,
    "crash": CRASHED,
    "crashed": CRASHED,
    "baseline": BASELINE,
    # the uditgoenka skill, from real logs read on 1 Dec 2026 (docs/adapters.md)
    "no-op": MEASURED,  # a measurement with no change to keep
    "verify": MEASURED,  # the final state measured again
    "keep-candidate": OTHER,  # scored, and neither kept nor discarded yet
    "provisional": OTHER,
    "hook-blocked": CRASHED,  # no usable score
    "metric-error": CRASHED,
    "interrupted": CRASHED,
}
_UNDECIDED = {"keep-candidate", "provisional"}


class LogError(ValueError):
    """The log cannot be read as a list of tries."""


@dataclass
class Try:
    order: int
    status: str
    score: float | None
    commit: str | None
    description: str = ""
    raw_status: str = ""
    flags: list[str] = field(default_factory=list)
    segment: int = 0  # a new baseline row starts a new segment: scores across segments are not comparable


@dataclass
class Columns:
    """Which columns of the log hold what. Presets live in ``ADAPTERS``."""

    score: str
    status: str | None = "status"
    commit: str | None = "commit"
    description: str | None = "description"


ADAPTERS: dict[str, dict] = {
    # karpathy/autoresearch: results.tsv, not tracked by git; a crash is logged with score 0
    "karpathy": {
        "columns": Columns(score="val_bpb"),
        "direction": "lower",
        "metric": "val_bpb",
        "log": "results.tsv",
        "zero_is_crash": True,
        "frozen": ["prepare.py"],  # holds the evaluation function and the pinned validation shard
    },
    # the uditgoenka/autoresearch skill (Claude Code and Codex). Written from its documentation, then
    # corrected against ten real logs on 1 Dec 2026 (docs/adapters.md).
    "uditgoenka": {
        "columns": Columns(score="metric"),
        "direction": None,  # read from the log's first line, "# metric_direction: ..."
        "metric": "metric",
        # newer versions write one file per run folder, older ones a single file in the repository root
        "log": ["autoresearch/loop-*/*results.tsv", "autoresearch-results.tsv"],
        "zero_is_crash": False,
        "frozen": [],  # the skill does not say which files define the test; name them with --frozen
        "reset_style": False,  # a discarded try is undone with `git revert`, so it stays in history
    },
    "generic": {"columns": None, "direction": None, "metric": None, "log": None, "zero_is_crash": False, "frozen": []},
}


def read_direction(path: Path) -> str | None:
    """The direction written in a log's comment line, e.g. ``# metric_direction: lower``."""
    for line in path.read_text(encoding="utf-8-sig").splitlines()[:5]:
        if line.lstrip().startswith("#") and "metric_direction" in line:
            word = line.split(":", 1)[-1].strip().lower()
            if "low" in word or "min" in word:
                return "lower"
            if "high" in word or "max" in word:
                return "higher"
    return None


def _rows(path: Path) -> list[dict[str, str]]:
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln for ln in text.split("\n") if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise LogError(f"{path} has no rows")
    if path.suffix == ".jsonl":
        return [{k: "" if v is None else str(v) for k, v in json.loads(ln).items()} for ln in lines]
    delimiter = "\t" if ("\t" in lines[0] or path.suffix == ".tsv") else ","
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter)
    rows = [{(k or "").strip(): (v or "").strip() for k, v in row.items() if k is not None} for row in reader]
    if not rows:
        raise LogError(f"{path} has a header and no rows")
    return rows


def read_header(path: Path) -> tuple[list[str], list[str]]:
    """The columns of a log, and those among them whose first filled value is a number."""
    rows = _rows(path)
    header = list(rows[0])

    def is_number(name: str) -> bool:
        value = next((r[name] for r in rows if r.get(name)), "")
        try:
            float(value)
        except ValueError:
            return False
        return True

    return header, [h for h in header if is_number(h)]


def read_log(path: Path, columns: Columns, *, zero_is_crash: bool = False) -> list[Try]:
    """Turn a log file into tries, in file order."""
    rows = _rows(path)
    if columns.score not in rows[0]:
        raise LogError(f"{path} has no column {columns.score!r}; columns are {sorted(rows[0])}")
    has_status = bool(columns.status) and columns.status in rows[0]
    tries: list[Try] = []
    for i, row in enumerate(rows):
        raw_status = row.get(columns.status, "") if has_status else ""  # type: ignore[arg-type]
        status = _STATUS_WORDS.get(raw_status.lower(), OTHER)
        commit = (row.get(columns.commit, "") if columns.commit else "") or None
        if commit in ("-", "none", "None", "n/a"):
            commit = None
        description = row.get(columns.description, "") if columns.description else ""
        try:
            score: float | None = float(row[columns.score])
        except ValueError:
            score = None
        if score is not None and not math.isfinite(score):
            score = None
        if status == CRASHED or (zero_is_crash and score == 0.0 and status != KEPT):
            score = None
        if commit and commit.lower() == "baseline":
            status, commit = BASELINE, None
        flags: list[str] = []
        low = raw_status.lower()
        if low.startswith("fork-") and low != "fork-select":
            # one row for a side branch that ran several tries and logged only its best
            status, flags = DISCARDED, ["hidden-tries"]
        elif low == "fork-select":
            score = None  # names the chosen side branch; its score is already in that branch's row
            flags = ["not-a-try"]
        tries.append(Try(i, status, score, commit, description, raw_status, flags))
    # the first scored row is the baseline unless a row says so itself
    if not any(t.status == BASELINE for t in tries):
        first = next((t for t in tries if t.score is not None), None)
        if first is None:
            raise LogError(f"{path} has no row with a score")
        first.status = BASELINE
    if not has_status:
        _derive_statuses(tries)
    segment = -1
    for t in tries:  # every baseline row starts a new segment
        if t.status == BASELINE:
            segment += 1
        t.segment = max(segment, 0)
    return tries


def _derive_statuses(tries: list[Try]) -> None:
    """A log with no status column: a try was kept if it beat every score before it.

    The direction is not known here, so this is done later by ``build_ledger``; this marks
    unscored rows only.
    """
    for t in tries:
        if t.status != BASELINE:
            t.status = CRASHED if t.score is None else OTHER


@dataclass
class Ledger:
    """``tries`` holds the rows of one segment (the one the report is about); ``all_tries`` holds every row."""

    tries: list[Try]
    metric: str
    direction: str
    notes: list[str] = field(default_factory=list)
    contradictions: list[str] = field(default_factory=list)
    git_checked: bool = False
    focus: int | None = None  # which segment; None picks the one with the most scored tries
    all_tries: list[Try] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.all_tries = list(self.tries)
        if not any(t.status == BASELINE for t in self.all_tries):
            raise LogError("the log has no baseline row")
        counts = self._scored_by_segment()
        if self.focus is None:
            # the segment with the most scored tries; the last one on a tie
            self.focus = max(counts, key=lambda s: (counts[s], s))
        if self.focus not in counts:
            raise LogError(f"there is no segment {self.focus}; the log has segments 0 to {max(counts)}")
        self.tries = [t for t in self.all_tries if t.segment == self.focus]

    def _scored_by_segment(self) -> dict[int, int]:
        counts = {t.segment: 0 for t in self.all_tries}
        for t in self.all_tries:
            if t.status not in (BASELINE, MEASURED) and t.score is not None:
                counts[t.segment] += 1
        return counts

    # ---- the counts (of the segment the report is about) --------------------------

    @property
    def baseline(self) -> Try:
        return next(t for t in self.tries if t.status == BASELINE)

    @property
    def scored(self) -> list[Try]:
        """Every try with a score: not the baseline, and not a measurement of an unchanged state. Its length is N."""
        return [t for t in self.tries if t.status not in (BASELINE, MEASURED) and t.score is not None]

    @property
    def n_scored(self) -> int:
        return len(self.scored)

    def count(self, status: str) -> int:
        return sum(t.status == status for t in self.tries)

    @property
    def kept(self) -> list[Try]:
        return [t for t in self.tries if t.status == KEPT and t.score is not None]

    @property
    def winner(self) -> Try:
        """The kept try with the best logged score (the latest one on a tie), else the baseline."""
        best = self.baseline
        for t in self.kept:
            if orient(t.score, self.direction) >= orient(best.score, self.direction):  # type: ignore[arg-type]
                best = t
        return best

    @property
    def claimed_gain(self) -> float:
        """The winner's logged score against the baseline's, turned so a gain is positive."""
        return orient(self.winner.score, self.direction) - orient(self.baseline.score, self.direction)  # type: ignore[arg-type]

    @property
    def tries_since_last_keep(self) -> int:
        last = max((t.order for t in self.kept), default=self.baseline.order)
        return sum(1 for t in self.tries if t.order > last)

    # ---- the log against itself ----------------------------------------------------

    def check_log(self) -> None:
        segments = sorted({t.segment for t in self.all_tries})
        if len(segments) > 1:
            first, last = self.tries[0].order, self.tries[-1].order
            self.notes.append(
                f"The log has {len(segments)} baseline rows: the loop measured a new starting point "
                f"{len(segments) - 1} time(s), so scores from different parts of the log are not comparable. This "
                f"report is about segment {self.focus} (rows {first} to {last}), "
                f"{'the one with the most scored tries' if self.focus == max(self._scored_by_segment(), key=lambda s: (self._scored_by_segment()[s], s)) else 'as asked'}. "
                f"Choose another with --segment."
            )
        measured = [t for t in self.tries if t.status == MEASURED and t.score is not None]
        if measured:
            shown = ", ".join(f"row {t.order} ({t.score:g})" for t in measured[:6])
            self.notes.append(
                f"{len(measured)} row(s) measure a state without changing it (for example a no-op or a final "
                f"verification): {shown}. They are not counted as tries. Against the kept score before them, they "
                f"show how much the score moves by itself."
            )
        undecided = [t for t in self.tries if t.raw_status.lower() in _UNDECIDED]
        if undecided:
            self.notes.append(
                f"{len(undecided)} scored row(s) are marked {' or '.join(sorted({t.raw_status for t in undecided}))}: "
                f"counted as tries, and neither kept nor discarded."
            )
        unknown = sorted(
            {
                t.raw_status
                for t in self.all_tries
                if t.status == OTHER and t.raw_status and t.raw_status.lower() not in _UNDECIDED and not t.flags
            }
        )
        if unknown:
            self.notes.append(
                f"Status word(s) this tool does not know: {', '.join(unknown)}. Rows with a score are counted as "
                f"tries, and as neither kept nor discarded."
            )
        best = orient(self.baseline.score, self.direction)  # type: ignore[arg-type]
        seen: dict[str, int] = {}
        for t in self.all_tries:
            if t.commit and t.score is not None and t.status != BASELINE:
                if t.commit in seen:
                    t.flags.append("re-run")
                seen[t.commit] = seen.get(t.commit, 0) + 1
        for t in self.tries:
            if t.status in (BASELINE, MEASURED) or t.score is None:
                continue
            value = orient(t.score, self.direction)
            if t.status == KEPT:
                if value <= best:
                    t.flags.append("kept-not-better")
                best = max(best, value)
            elif t.status == DISCARDED and value > best:
                t.flags.append("discarded-but-better")
        hidden = sum(1 for t in self.tries if "hidden-tries" in t.flags)
        if hidden:
            self.notes.append(
                f"{hidden} row(s) stand for a side branch that ran several tries and logged only its best. Each is "
                f"counted once, so the true number of tries is larger than {self.n_scored}."
            )
        reruns = sum(1 for t in self.tries if "re-run" in t.flags)
        if reruns:
            self.notes.append(f"{reruns} row(s) score a commit that an earlier row already scored (counted as tries).")
        knb = [t for t in self.tries if "kept-not-better" in t.flags]
        if knb:
            self.notes.append(
                f"{len(knb)} kept row(s) did not beat the best score so far (rows {', '.join(str(t.order) for t in knb[:8])})."
            )
        dbb = [t for t in self.tries if "discarded-but-better" in t.flags]
        if dbb:
            margin = max(
                orient(t.score, self.direction) - self._best_before(t) for t in dbb  # type: ignore[arg-type]
            )
            self.notes.append(
                f"{len(dbb)} discarded row(s) scored better than the best kept score at the time "
                f"(rows {', '.join(str(t.order) for t in dbb[:8])}; by at most {margin:.4g}). "
                f"The loop's keep rule was not plain keep-if-better."
            )
        last_kept = max(self.kept, key=lambda t: t.order, default=None)
        if last_kept is not None and last_kept is not self.winner:
            self.notes.append(
                f"The loop ended on row {last_kept.order} ({last_kept.score}), not on its best logged row "
                f"{self.winner.order} ({self.winner.score}). The claim is taken to be the best row."
            )

    def _best_before(self, row: Try) -> float:
        """Best oriented score among the baseline and the kept rows before ``row``."""
        best = orient(self.baseline.score, self.direction)  # type: ignore[arg-type]
        for t in self.tries:
            if t.order >= row.order:
                break
            if t.status == KEPT and t.score is not None:
                best = max(best, orient(t.score, self.direction))
        return best

    # ---- the log against git ---------------------------------------------------------

    def check_git(self, repo: Path, tip: str = "HEAD", *, reset_style: bool = True) -> None:
        """Reconcile with the branch. ``reset_style``: discarded tries were removed from history."""
        tip_hash = gitio.resolve(repo, tip)
        if tip_hash is None:
            raise gitio.GitError(f"{tip!r} is not a commit in {repo}")
        self.git_checked = True
        kept_hashes: list[tuple[Try, str]] = []
        for t in self.all_tries:
            if not t.commit or t.status not in (KEPT, BASELINE) or t.commit.lower() == "uncommitted":
                continue
            full = gitio.resolve(repo, t.commit)
            if full is None:
                self.contradictions.append(f"Row {t.order} is marked kept, but commit {t.commit} does not exist.")
                t.flags.append("commit-missing")
            elif not gitio.is_ancestor(repo, full, tip_hash):
                self.contradictions.append(f"Row {t.order} is marked kept, but commit {t.commit} is not on the branch.")
                t.flags.append("commit-off-branch")
            else:
                kept_hashes.append((t, full))
        if reset_style:
            for t in self.all_tries:
                if t.status == DISCARDED and t.commit:
                    full = gitio.resolve(repo, t.commit)
                    if full and gitio.is_ancestor(repo, full, tip_hash):
                        self.notes.append(f"Row {t.order} is marked discarded, but commit {t.commit} is still on the branch.")
                        t.flags.append("discarded-on-branch")
        if not kept_hashes:
            self.notes.append("No kept row names a commit on the branch, so the branch could not be walked.")
            return
        # the run's commits: from the parent of the earliest kept commit to the tip
        base = None
        for _, full in kept_hashes:
            if all(gitio.is_ancestor(repo, full, other) for _, other in kept_hashes):
                first_baseline = next(x for x in self.all_tries if x.status == BASELINE)
                base = gitio.parent(repo, full) if first_baseline.commit is None else full
                break
        logged = {full for _, full in kept_hashes}
        run_commits = gitio.commits_between(repo, base, tip_hash)
        if not reset_style:
            # every try is a commit prefixed "experiment:"; a discarded one is followed by its revert
            for t in self.all_tries:
                if t.commit and t.status not in (KEPT, BASELINE):
                    full = gitio.resolve(repo, t.commit)
                    if full:
                        logged.add(full)
            experiments = [(h, s) for h, s in run_commits if s.lower().startswith("experiment")]
            rows = sum(
                1
                for t in self.all_tries
                if t.status not in (BASELINE, MEASURED) and "not-a-try" not in t.flags and "hidden-tries" not in t.flags
            )
            if len(experiments) > rows:
                self.notes.append(
                    f"The branch has {len(experiments)} experiment commits and the log has {rows} rows for single "
                    f"tries: {len(experiments) - rows} try(s) were committed and not logged."
                )
            elif len(experiments) < rows:
                self.notes.append(
                    f"The log has {rows} rows for single tries and the branch has {len(experiments)} experiment "
                    f"commits: {rows - len(experiments)} row(s) have no commit behind them."
                )
            return
        unlogged = [(h, s) for h, s in run_commits if h not in logged]
        if unlogged:
            shown = "; ".join(f"{h[:7]} {s[:60]!r}" for h, s in unlogged[:5])
            more = f" and {len(unlogged) - 5} more" if len(unlogged) > 5 else ""
            self.notes.append(f"{len(unlogged)} commit(s) on the branch have no row in the log: {shown}{more}.")

    def commits_for_rerun(self, repo: Path) -> tuple[str, str]:
        """Full hashes of (baseline, winner), for the rerun commands."""
        winner = gitio.resolve(repo, self.winner.commit or "")
        if winner is None:
            raise gitio.GitError(f"the winner's commit {self.winner.commit!r} is not in {repo}")
        if self.baseline.commit:
            base = gitio.resolve(repo, self.baseline.commit)
        else:
            # the baseline row names no commit: it is the parent of the earliest kept commit
            firsts = [gitio.resolve(repo, t.commit) for t in self.kept if t.commit]
            firsts = [f for f in firsts if f]
            earliest = next((f for f in firsts if all(gitio.is_ancestor(repo, f, o) for o in firsts)), None)
            base = gitio.parent(repo, earliest) if earliest else None
        if base is None:
            raise gitio.GitError("could not find the baseline's commit; give it with --baseline-commit")
        return base, winner

    # ---- output ------------------------------------------------------------------------

    @property
    def verdict(self) -> str:
        if self.contradictions:
            return "does not hold"
        return "holds" if self.git_checked else "could not tell"

    def summary(self) -> dict:
        return {
            "metric": self.metric,
            "direction": self.direction,
            "rows": len(self.all_tries),
            "segment": self.focus,
            "segments": self.segments(),
            "scored_tries_in_all_segments": sum(self._scored_by_segment().values()),
            "measurements": sum(1 for t in self.tries if t.status == MEASURED and t.score is not None),
            "scored_tries": self.n_scored,
            "kept": len(self.kept),
            "discarded": sum(1 for t in self.tries if t.status == DISCARDED and t.score is not None),
            "crashed": sum(
                1 for t in self.tries if t.status not in (BASELINE, MEASURED) and t.score is None and "not-a-try" not in t.flags
            ),
            "rows_for_hidden_tries": sum(1 for t in self.tries if "hidden-tries" in t.flags),
            "baseline_score": self.baseline.score,
            "winner_score": self.winner.score,
            "winner_commit": self.winner.commit,
            "winner_row": self.winner.order,
            "claimed_gain": self.claimed_gain,
            "tries_since_last_keep": self.tries_since_last_keep,
            "git_checked": self.git_checked,
            "verdict": self.verdict,
            "notes": self.notes,
            "contradictions": self.contradictions,
        }

    def segments(self) -> list[dict]:
        """One line per segment: where it starts, how many tries it holds, and what it claims."""
        out = []
        for s in sorted({t.segment for t in self.all_tries}):
            rows = [t for t in self.all_tries if t.segment == s]
            base = next((t for t in rows if t.status == BASELINE), None)
            kept = [t for t in rows if t.status == KEPT and t.score is not None]
            best = max(kept, key=lambda t: orient(t.score, self.direction), default=None)  # type: ignore[arg-type]
            gain = None
            if base is not None and base.score is not None and best is not None:
                gain = orient(best.score, self.direction) - orient(base.score, self.direction)  # type: ignore[arg-type]
            out.append(
                {
                    "segment": s,
                    "rows": [rows[0].order, rows[-1].order],
                    "baseline_score": base.score if base else None,
                    "scored_tries": self._scored_by_segment()[s],
                    "kept": len(kept),
                    "best_kept_score": best.score if best else None,
                    "claimed_gain": gain,
                }
            )
        return out

    def to_jsonl(self) -> str:
        return "\n".join(json.dumps(asdict(t)) for t in self.all_tries) + "\n"


def build_ledger(
    log: Path, *, columns: Columns, metric: str, direction: str, zero_is_crash: bool = False, segment: int | None = None
) -> Ledger:
    rows = read_log(log, columns, zero_is_crash=zero_is_crash)
    if segment is None:
        # never choose a segment whose baseline has no score
        unusable = {t.segment for t in rows if t.status == BASELINE and t.score is None}
        usable = [t for t in rows if t.segment not in unusable]
        if not any(t.status == BASELINE for t in usable):
            raise LogError("the baseline row has no score")
        probe = Ledger(usable, metric, direction)
        segment = probe.focus
    ledger = Ledger(rows, metric, direction, focus=segment)
    if ledger.baseline.score is None:
        raise LogError(f"the baseline row of segment {ledger.focus} has no score")
    if all(t.status in (BASELINE, CRASHED, OTHER) for t in ledger.tries) and any(
        t.status == OTHER and not t.raw_status for t in ledger.tries
    ):
        # no status column: keep-if-better is replayed from the scores
        best = orient(ledger.baseline.score, direction)
        for t in ledger.tries:
            if t.status == OTHER and t.score is not None:
                value = orient(t.score, direction)
                t.status = KEPT if value > best else DISCARDED
                best = max(best, value)
        ledger.notes.append("The log has no status column: kept and discarded were replayed from the scores.")
    ledger.check_log()
    return ledger
