"""Thin, read-mostly helpers around the ``git`` command.

The only commands that change anything are ``worktree_add`` and ``worktree_remove``, which
create and delete a temporary checkout outside the user's working tree.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc


def is_repo(path: Path) -> bool:
    return git(path, "rev-parse", "--git-dir", check=False).returncode == 0


def resolve(repo: Path, rev: str) -> str | None:
    """Full hash of a commit, or None if ``rev`` does not name one."""
    if not rev or rev.startswith("-"):
        return None
    proc = git(repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", check=False)
    return proc.stdout.strip() or None


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    return git(repo, "merge-base", "--is-ancestor", ancestor, descendant, check=False).returncode == 0


def parent(repo: Path, commit: str) -> str | None:
    return resolve(repo, f"{commit}^")


def commits_between(repo: Path, base: str | None, tip: str) -> list[tuple[str, str]]:
    """(hash, subject) of the commits after ``base`` up to ``tip``, oldest first."""
    rng = f"{base}..{tip}" if base else tip
    out = git(repo, "log", "--reverse", "--first-parent", "--format=%H%x09%s", rng).stdout
    return [tuple(line.split("\t", 1)) for line in out.splitlines() if line]  # type: ignore[misc]


def worktree_add(repo: Path, path: Path, commit: str) -> None:
    git(repo, "worktree", "add", "--detach", "--quiet", str(path), commit)


def worktree_remove(repo: Path, path: Path) -> None:
    git(repo, "worktree", "remove", "--force", str(path), check=False)
    git(repo, "worktree", "prune", check=False)
