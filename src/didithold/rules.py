"""Check 2: rules before results. Were the files that define the test left alone during the run?

docs/SPEC.md section 6. Everything here is read from git.

What it cannot see: a change that was never committed (in reset-style loops a discarded try
leaves no commit), data kept outside git, a rewritten history, and a score gamed without
touching the frozen files.
"""

from __future__ import annotations

from pathlib import Path

from . import gitio

PROTOCOL_FILE = "didithold.toml"


class RulesError(ValueError):
    pass


def check_rules(repo: Path, base: str, tip: str, frozen: list[str], protocol: str = PROTOCOL_FILE) -> dict:
    """Compare the frozen paths over the run, from the baseline commit ``base`` to ``tip``.

    R1  the frozen paths are the same at the tip as at the baseline;
    R2  no commit in between touched them, even if a later commit put them back;
    R3  a protocol file was committed at or before the baseline ("pre-registered");
    R4  commit times do not run backwards (a note only: times can be forged).
    """
    base_hash, tip_hash = gitio.resolve(repo, base), gitio.resolve(repo, tip)
    if base_hash is None or tip_hash is None:
        raise RulesError("the baseline or the tip is not a commit")
    for path in frozen:
        if gitio.git(repo, "cat-file", "-e", f"{base_hash}:{path}", check=False).returncode != 0:
            raise RulesError(f"frozen path {path!r} does not exist at the baseline commit {base_hash[:7]}")

    touched: list[dict] = []
    if frozen:
        log = gitio.git(repo, "log", "--reverse", "--format=%H%x09%s", f"{base_hash}..{tip_hash}", "--", *frozen).stdout
        for line in log.splitlines():
            commit, _, subject = line.partition("\t")
            files = gitio.git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", commit, "--", *frozen).stdout.split()
            touched.append({"commit": commit, "subject": subject, "files": files})
    changed_at_tip = bool(frozen) and gitio.git(
        repo, "diff", "--quiet", base_hash, tip_hash, "--", *frozen, check=False
    ).returncode != 0

    # R3: the commit that first added the protocol file
    added = gitio.git(repo, "log", "--diff-filter=A", "--format=%H", tip_hash, "--", protocol, check=False).stdout.split()
    protocol_commit = added[-1] if added else None
    preregistered = bool(protocol_commit) and gitio.is_ancestor(repo, protocol_commit, base_hash)  # type: ignore[arg-type]

    # R4: commit times along the run
    stamps = gitio.git(repo, "log", "--reverse", "--first-parent", "--format=%H %ct", f"{base_hash}^!", check=False).stdout.split("\n")
    stamps += gitio.git(repo, "log", "--reverse", "--first-parent", "--format=%H %ct", f"{base_hash}..{tip_hash}").stdout.split("\n")
    times = [(h, int(t)) for h, t in (ln.split() for ln in stamps if ln.strip())]
    backwards = [later[0] for earlier, later in zip(times, times[1:]) if later[1] < earlier[1]]

    notes: list[str] = []
    if not frozen:
        verdict = "not checked"
        words = "No files were named as defining the test (use --frozen)."
    elif touched:
        verdict = "does not hold"
        first = touched[0]
        words = (
            f"{len(touched)} commit(s) during the run changed {', '.join(sorted({f for t in touched for f in t['files']}))}; "
            f"the first is {first['commit'][:7]} ({first['subject'][:60]!r})."
        )
        if not changed_at_tip:
            words += " A later commit put the content back, so the files look unchanged at the end."
    else:
        verdict = "holds"
        words = f"{', '.join(frozen)} unchanged from the baseline to the end of the run ({len(times) - 1} commits)."
    if protocol_commit is None:
        pre_words = "No protocol was committed before the run."
    elif preregistered:
        pre_words = f"A protocol ({protocol}) was committed before the first try."
    else:
        pre_words = f"The protocol ({protocol}) was committed after the run began."
    if backwards:
        notes.append(
            f"{len(backwards)} commit(s) are dated before their parent (the first is {backwards[0][:7]}). "
            f"Commit times can be set by hand, so this is a note, not a verdict."
        )
    return {
        "verdict": verdict,
        "words": f"{words} {pre_words}",
        "frozen": frozen,
        "commits_touching_frozen": touched,
        "changed_at_end": changed_at_tip,
        "preregistered": preregistered,
        "protocol_commit": protocol_commit,
        "commits_in_run": len(times) - 1,
        "notes": notes,
        "base": base_hash,
        "tip": tip_hash,
    }
