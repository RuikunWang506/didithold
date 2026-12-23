"""Run a variant again with a fresh seed, in a temporary git worktree.

The user's branch and working tree are never touched: each variant is checked out into a
temporary folder, run there, and the folder is removed. docs/SPEC.md sections 1.1 and 2.3.

Reruns execute the loop's own code. Run them in the same sandbox the loop ran in.
"""

from __future__ import annotations

import json
import math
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


# A whole number as programs print it: thousands separators, a decimal part, an exponent.
_NUMBER = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+(?:\.\d*)?|\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def name_pattern(name: str) -> str:
    """The pattern for "the number printed after this name": ``name: 1.5``, ``name = 1.5``, ``"name": 1.5``."""
    return rf"(?<![\w-]){re.escape(name)}(?![\w-])[\"']?\s*[:=]?\s*(\S+)"


def read_score(pattern: str, output: str) -> tuple[float | None, str]:
    """The last score that ``pattern`` finds in ``output``, and what went wrong if there is none.

    The pattern says where the number is; the number itself is always read whole. A pattern such as
    ``([0-9.]+)`` captures only ``5.0`` of ``5.0e-05``, and only ``1`` of ``1,234.5``; taking the
    captured text at its word gave scores wrong by any factor, with no warning.
    """
    try:
        regex = re.compile(pattern, flags=re.MULTILINE)
    except re.error as exc:
        raise RerunError(f"the score pattern is not a valid regular expression: {exc}") from exc
    if regex.groups < 1:
        raise RerunError("the score pattern needs a group, in brackets, around the number")
    matches = list(regex.finditer(output))
    if not matches:
        return None, "no score found in the output"
    m = matches[-1]
    start, end = m.span(1)
    if start < 0:
        return None, "no score found in the output"
    # a sign just before the captured digits belongs to the number, unless it is a hyphen in a word
    if start > 0 and output[start - 1] in "+-" and (start == 1 or not (output[start - 2].isalnum() or output[start - 2] == "_")):
        start -= 1
    number = _NUMBER.match(output, start) or _NUMBER.search(output, start, end)
    if number is None:
        return None, f"the score was {m.group(1)[:40]!r}, which is not a number"
    value = float(number.group(0).replace(",", ""))
    return (value, "") if math.isfinite(value) else (None, f"the score was {number.group(0)!r}, which is not a finite number")


def _run_once(
    worktree: Path, spec: RunSpec, seed: int | None, pristine: str | None, final: bool = False
) -> tuple[float | None, float, int | None, str, float | None, list[float] | None]:
    env = dict(os.environ)
    env.pop(spec.seed_env, None)  # a seed left in the user's shell must not reach the runs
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
    score, problem = read_score(spec.score_pattern, output)
    if score is None:
        return None, seconds, proc.returncode, problem, None, None
    final_score = None
    if final:
        final_score, problem = read_score(spec.final_pattern, output) if spec.final_pattern else (None, "no pattern")
        if final_score is None:
            return score, seconds, proc.returncode, f"final set: {problem}", None, None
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


@dataclass
class Trial:
    """One run of the baseline exactly as the loop ran it: no new seed, and not part of any sample."""

    score: float | None
    seconds: float
    error: str
    output: str = ""


def trial_run(repo: Path, spec: RunSpec, commit: str) -> Trial:
    """Run ``commit`` once, unchanged, to see that the settings work before many runs are spent.

    With the loop's own seed the score should come out close to the one in the log, so this checks the
    command, the score reading and the machine at once.
    """
    env = dict(os.environ)
    env.pop(spec.seed_env, None)
    with tempfile.TemporaryDirectory(prefix="didithold-") as tmp:
        tree = Path(tmp) / "trial"
        gitio.worktree_add(repo, tree, commit)
        start = time.monotonic()
        try:
            proc = subprocess.run(
                shlex.split(spec.command), cwd=tree, env=env, capture_output=True, text=True, timeout=spec.timeout_seconds
            )
        except subprocess.TimeoutExpired:
            return Trial(None, time.monotonic() - start, f"it was still running after {spec.timeout_seconds:g} s")
        except (FileNotFoundError, PermissionError) as exc:
            return Trial(None, 0.0, f"the command could not be started: {exc}")
        finally:
            gitio.worktree_remove(repo, tree)
    seconds = time.monotonic() - start
    output = proc.stdout + "\n" + proc.stderr
    if proc.returncode != 0:
        last = (proc.stderr.strip().splitlines() or ["no error message"])[-1][:300]
        return Trial(None, seconds, f"the command failed (exit code {proc.returncode}): {last}", output)
    score, problem = read_score(spec.score_pattern, output)
    return Trial(score, seconds, problem, output)


def compare_with_log(score: float, logged: float, gain: float) -> str:
    """How a trial score sits against the logged one: "same", "close", "off" or "wrong".

    "wrong" is a score that cannot be the same quantity: further away than the whole claimed gain, and
    different by a factor of three or in sign. "off" is further away than the claimed gain only.
    """
    diff = abs(score - logged)
    if diff <= 1e-6 * max(abs(score), abs(logged), 1e-300):
        return "same"
    if diff <= abs(gain):
        return "close"
    small, large = sorted((abs(score), abs(logged)))
    return "wrong" if score * logged <= 0 or large >= 3.0 * small else "off"


def check_seed_setting(repo: Path, spec: RunSpec, plan: list[tuple[str, str]]) -> str:
    """What is wrong with the seed setting, found without running anything. Empty if nothing is."""
    if spec.seed_how != "patch":
        return ""
    if not (spec.seed_file and spec.seed_pattern):
        return "seed method 'patch' needs a file and a pattern"
    for role, commit in plan:
        shown = gitio.git(repo, "show", f"{commit}:{spec.seed_file}", check=False)
        if shown.returncode != 0:
            return f"the seed file {spec.seed_file} does not exist in the {role} ({commit[:7]})"
        if not re.search(spec.seed_pattern, shown.stdout):
            return f"the seed pattern matches nothing in {spec.seed_file} of the {role} ({commit[:7]})"
    return ""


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
    If the first two runs of a variant both fail, the batch stops there: the rest would fail too.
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
                if k == 2 and any(all(r.score is None for r in records if r.role == role) for role, _ in plan):
                    break
                if k == 2 and final and any(all(r.final_score is None for r in records if r.role == role) for role, _ in plan):
                    break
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
