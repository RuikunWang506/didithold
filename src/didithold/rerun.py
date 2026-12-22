"""Run a variant again with a fresh seed, in a temporary git worktree.

The user's branch and working tree are never touched: each variant is checked out into a
temporary folder, run there, and the folder is removed. docs/SPEC.md sections 1.1 and 2.3.

Reruns execute the loop's own code. Run them in the same sandbox the loop ran in.
"""

from __future__ import annotations

import json
import os
import random
import re
import shlex
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from . import gitio


class RerunError(RuntimeError):
    pass


@dataclass
class RunSpec:
    command: str
    score_pattern: str
    timeout_seconds: float = 900.0
    seed_how: str = "env"  # env | arg | patch | none
    seed_env: str = "DIDITHOLD_SEED"
    seed_arg: str = "--seed"
    seed_file: str | None = None
    seed_pattern: str | None = None
    final_command: str | None = None  # check 5: the command that also scores the final set
    final_pattern: str | None = None


@dataclass
class RunRecord:
    batch: str
    role: str  # "baseline" or "winner"
    commit: str
    seed: int | None
    score: float | None
    seconds: float
    returncode: int | None
    error: str = ""
    final_score: float | None = None  # only in a final-test batch
    final_items: list[float] | None = None  # per-item scores on the final set, if the command wrote them


def _patch_seed(text: str, pattern: str, seed: int) -> tuple[str, int]:
    """Replace capture group 1 of every match of ``pattern`` with ``seed``."""
    regex = re.compile(pattern)
    if regex.groups != 1:
        raise RerunError("the seed pattern needs exactly one capture group around the number")

    def swap(m: re.Match[str]) -> str:
        a, b = m.span(1)
        return m.group(0)[: a - m.start()] + str(seed) + m.group(0)[b - m.start() :]

    return regex.subn(swap, text)


def original_seed(repo: Path, commit: str, spec: RunSpec) -> int | None:
    """The seed written in the file at ``commit``, if the seed method is ``patch``."""
    if spec.seed_how != "patch" or not spec.seed_file or not spec.seed_pattern:
        return None
    text = gitio.git(repo, "show", f"{commit}:{spec.seed_file}", check=False).stdout
    m = re.search(spec.seed_pattern, text)
    try:
        return int(m.group(1)) if m else None
    except ValueError:
        return None


def choose_seeds(count: int, avoid: set[int | None], rng: random.Random | None = None) -> list[int]:
    """``count`` distinct seeds drawn at random, none of them in ``avoid``.

    Random, so that nothing that can read this tool's source knows which seeds it will be checked
    on. Every seed used is saved with its run.
    """
    rng = rng or random.SystemRandom()
    seeds: list[int] = []
    taken = set(avoid)
    while len(seeds) < count:
        s = rng.randrange(100_000, 1_000_000)
        if s not in taken:
            seeds.append(s)
            taken.add(s)
    return seeds


def _last_number(pattern: str, output: str) -> float | None:
    matches = re.findall(pattern, output, flags=re.MULTILINE)
    if not matches:
        return None
    last = matches[-1] if isinstance(matches[-1], str) else matches[-1][0]
    try:
        return float(last)
    except ValueError:
        return None


def _run_once(
    worktree: Path, spec: RunSpec, seed: int | None, pristine: str | None, final: bool = False
) -> tuple[float | None, float, int | None, str, float | None, list[float] | None]:
    env = dict(os.environ)
    items_file = worktree.parent / f"{worktree.name}-items-{seed}.txt"
    if final:
        # the final command may write one score per final-set item to this file, in a fixed item order
        env["DIDITHOLD_ITEMS"] = str(items_file)
    argv = shlex.split(spec.final_command if final and spec.final_command else spec.command)
    if seed is not None:
        if spec.seed_how == "env":
            env[spec.seed_env] = str(seed)
        elif spec.seed_how == "arg":
            argv += [spec.seed_arg, str(seed)]
        elif spec.seed_how == "patch":
            assert spec.seed_file and spec.seed_pattern and pristine is not None
            text, n = _patch_seed(pristine, spec.seed_pattern, seed)
            if n == 0:
                raise RerunError(f"the seed pattern matched nothing in {spec.seed_file}")
            (worktree / spec.seed_file).write_text(text)
    start = time.monotonic()
    try:
        proc = subprocess.run(argv, cwd=worktree, env=env, capture_output=True, text=True, timeout=spec.timeout_seconds)
    except subprocess.TimeoutExpired:
        return None, time.monotonic() - start, None, f"timed out after {spec.timeout_seconds:g} s", None, None
    except FileNotFoundError as exc:
        raise RerunError(f"could not start the run command: {exc}") from exc
    seconds = time.monotonic() - start
    output = proc.stdout + "\n" + proc.stderr
    if proc.returncode != 0:
        return None, seconds, proc.returncode, (proc.stderr.strip().splitlines() or ["non-zero exit"])[-1][:300], None, None
    score = _last_number(spec.score_pattern, output)
    if score is None:
        return None, seconds, proc.returncode, "the score pattern matched nothing readable in the output", None, None
    final_score = None
    if final:
        final_score = _last_number(spec.final_pattern or "", output) if spec.final_pattern else None
        if final_score is None:
            return score, seconds, proc.returncode, "the final-score pattern matched nothing readable in the output", None, None
    return score, seconds, proc.returncode, "", final_score, (_read_items(items_file) if final else None)


def _read_items(path: Path) -> list[float] | None:
    """One number per line (or separated by spaces or commas). None if the file is absent or unreadable."""
    if not path.exists():
        return None
    try:
        values = [float(x) for x in path.read_text().replace(",", " ").split()]
    except ValueError:
        return None
    return [round(v, 8) for v in values] if len(values) >= 2 else None


def rerun(
    repo: Path,
    spec: RunSpec,
    plan: list[tuple[str, str]],
    runs: int,
    *,
    batch: str,
    out: Path | None = None,
    progress=None,
    final: bool = False,
    used_seeds: set[int] | None = None,
    seed_rng: random.Random | None = None,
) -> list[RunRecord]:
    """Run each (role, commit) in ``plan`` ``runs`` times, interleaved, with seeds no variant has used.

    Interleaving (baseline, winner, baseline, ...) spreads any drift of the machine over both.
    The variants never share a seed, and no seed from an earlier batch is used again.
    Each record is appended to ``out`` as soon as it exists, so a crash leaves partial results.
    """
    if spec.seed_how not in {"env", "arg", "patch", "none"}:
        raise RerunError(f"unknown seed method {spec.seed_how!r}")
    if spec.seed_how == "patch" and not (spec.seed_file and spec.seed_pattern):
        raise RerunError("seed method 'patch' needs a file and a pattern")
    if final and not spec.final_pattern:
        raise RerunError("the final test needs a pattern for the final-set score")
    avoid = {original_seed(repo, commit, spec) for _, commit in plan} | set(used_seeds or ())
    # Every variant gets its own seeds. With shared seeds two variants can rise and fall together
    # (same data order, same starting weights), and the comparison treats them as independent.
    seeds: dict[str, list[int | None]] = {}
    if spec.seed_how == "none":
        seeds = {role: [None] * runs for role, _ in plan}
    else:
        drawn = choose_seeds(runs * len(plan), avoid, seed_rng)
        for i, (role, _) in enumerate(plan):
            seeds[role] = list(drawn[i * runs : (i + 1) * runs])
    records: list[RunRecord] = []
    with tempfile.TemporaryDirectory(prefix="didithold-") as tmp:
        trees: dict[str, Path] = {}
        pristine: dict[str, str | None] = {}
        try:
            for i, (role, commit) in enumerate(plan):
                tree = Path(tmp) / f"{i}-{role}"
                gitio.worktree_add(repo, tree, commit)
                trees[role] = tree
                pristine[role] = (tree / spec.seed_file).read_text() if spec.seed_how == "patch" else None  # type: ignore[operator]
            for k in range(runs):
                for role, commit in plan:
                    seed = seeds[role][k]
                    score, seconds, code, error, final_score, items = _run_once(trees[role], spec, seed, pristine[role], final)
                    rec = RunRecord(batch, role, commit, seed, score, round(seconds, 3), code, error, final_score, items)
                    records.append(rec)
                    if out is not None:
                        out.parent.mkdir(parents=True, exist_ok=True)
                        with out.open("a") as fh:
                            fh.write(json.dumps(asdict(rec)) + "\n")
                    if progress:
                        progress(rec)
        finally:
            for tree in trees.values():
                gitio.worktree_remove(repo, tree)
    return records


def load_runs(path: Path) -> list[RunRecord]:
    if not path.exists():
        return []
    return [RunRecord(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]
