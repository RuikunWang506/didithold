"""A synthetic keep-or-discard loop with a known answer.

It builds a real git repository and a ``results.tsv`` in the format of karpathy/autoresearch:
every try is committed; a kept try stays; a discarded or crashed try is removed with
``git reset``; the log is not tracked. The "training script" prints a score that is the
variant's true quality plus noise that depends only on the seed and the variant, so:

- the true quality of every variant is known,
- the logged score is the run with the loop's fixed seed (42), as in a real fixed-seed loop,
- a rerun with another seed draws fresh noise.

Used by the tests and by the self-test. Lower scores are better, as for val_bpb.
"""

from __future__ import annotations

import random
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

LOOP_SEED = 42

TRAIN_TEMPLATE = '''"""Synthetic training script: prints a score. Lower is better."""
import os
import random
import sys

QUALITY = {quality!r}  # true gain over the baseline
VAL_FIT = {val_fit!r}  # how well this variant happens to suit the validation items (absent on other data)
TAG = {tag!r}  # which variant this is
SIGMA = {sigma!r}  # run noise
SEED = 42
{crash}
seed = int(os.environ.get("DIDITHOLD_SEED", SEED))
noise = random.Random(f"{{seed}}:{{TAG}}").gauss(0.0, SIGMA)
print(f"val_bpb: {{1.0 - QUALITY - VAL_FIT + noise:.6f}}")
if "--final" in sys.argv:  # the same trained model on data the loop never saw
    other_items = random.Random(f"{{seed}}:{{TAG}}:final").gauss(0.0, SIGMA / 4)
    final_score = 1.0 - QUALITY + noise + other_items
    print(f"final_bpb: {{final_score:.6f}}")
    if os.environ.get("DIDITHOLD_ITEMS"):
        # 200 items: each has its own difficulty, and each variant suits some items better than others
        offsets = [
            random.Random(f"item:{{i}}").gauss(0.0, 0.05) + random.Random(f"suits:{{TAG}}:{{i}}").gauss(0.0, 0.02)
            for i in range(200)
        ]
        centre = sum(offsets) / len(offsets)
        with open(os.environ["DIDITHOLD_ITEMS"], "w") as fh:
            fh.write("\\n".join(f"{{final_score + o - centre:.8f}}" for o in offsets) + "\\n")
'''

PREPARE = '''"""Fixed part of the synthetic task. The loop must not edit this file."""
METRIC = "val_bpb"
'''


def score_of(quality: float, tag: int, sigma: float, seed: int = LOOP_SEED, val_fit: float = 0.0) -> float:
    """The validation score the synthetic script prints, computed without running it."""
    noise = random.Random(f"{seed}:{tag}").gauss(0.0, sigma)
    return float(f"{1.0 - quality - val_fit + noise:.6f}")


@dataclass
class SyntheticLoop:
    repo: Path
    sigma: float
    baseline_quality: float = 0.0
    winner_quality: float = 0.0
    winner_val_fit: float = 0.0
    rows: list[dict] = field(default_factory=list)

    @property
    def true_gain(self) -> float:
        return self.winner_quality - self.baseline_quality


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=sim", "-c", "user.email=sim@example.invalid", *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def make_loop_repo(
    repo: Path,
    deltas: list[float | None],
    sigma: float,
    *,
    tau: float = 0.0,
    write_log: bool = True,
) -> SyntheticLoop:
    """Play a keep-if-better loop. ``deltas[i]`` is try i's true change in quality over the
    variant it was built on; ``None`` makes that try crash. ``tau`` is the spread of each
    variant's fit to the validation items: a gain that shows on the validation set only."""
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / ".gitignore").write_text("results.tsv\n.didithold/\n")
    (repo / "prepare.py").write_text(PREPARE)
    (repo / "train.py").write_text(TRAIN_TEMPLATE.format(quality=0.0, val_fit=0.0, tag=0, sigma=sigma, crash=""))
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "baseline")
    loop = SyntheticLoop(repo, sigma)
    base_score = score_of(0.0, 0, sigma)
    loop.rows.append({"commit": "baseline", "val_bpb": base_score, "status": "keep", "description": "baseline"})
    best_score, incumbent_quality, incumbent_fit = base_score, 0.0, 0.0
    for i, delta in enumerate(deltas, start=1):
        crash = 'raise RuntimeError("out of memory")' if delta is None else ""
        quality = incumbent_quality + (delta or 0.0)
        val_fit = float(f"{random.Random(f'fit:{i}').gauss(0.0, tau):.6f}") if tau else 0.0
        (repo / "train.py").write_text(
            TRAIN_TEMPLATE.format(quality=quality, val_fit=val_fit, tag=i, sigma=sigma, crash=crash)
        )
        _git(repo, "commit", "-q", "-am", f"try {i}")
        commit = _git(repo, "rev-parse", "--short=7", "HEAD")
        if delta is None:
            loop.rows.append({"commit": commit, "val_bpb": 0.0, "status": "crash", "description": f"try {i}"})
            _git(repo, "reset", "-q", "--hard", "HEAD~1")
            continue
        score = score_of(quality, i, sigma, val_fit=val_fit)
        if score < best_score:
            best_score, incumbent_quality, incumbent_fit = score, quality, val_fit
            loop.rows.append({"commit": commit, "val_bpb": score, "status": "keep", "description": f"try {i}"})
        else:
            loop.rows.append({"commit": commit, "val_bpb": score, "status": "discard", "description": f"try {i}"})
            _git(repo, "reset", "-q", "--hard", "HEAD~1")
    loop.winner_quality, loop.winner_val_fit = incumbent_quality, incumbent_fit
    if write_log:
        write_results_tsv(repo / "results.tsv", loop.rows)
    return loop


def write_results_tsv(path: Path, rows: list[dict], newline: str = "\n") -> None:
    lines = ["commit\tval_bpb\tmemory_gb\tstatus\tdescription"]
    lines += [f"{r['commit']}\t{r['val_bpb']:.6f}\t0.0\t{r['status']}\t{r['description']}" for r in rows]
    path.write_text(newline.join(lines) + newline)
