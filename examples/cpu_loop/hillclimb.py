"""A scripted keep-or-discard loop, standing in for an agent.

It follows the protocol of karpathy/autoresearch: change one thing in train.py, commit, run,
read the validation loss, keep the commit if the loss went down, otherwise `git reset`.
Every try is written to results.tsv, which git does not track. The random seed of training
stays at 42 throughout, as in autoresearch.

The proposer is a random one-step change of one hyperparameter. It is not a language model.
What it shares with an agent loop is the part didithold audits: many tries, one fixed
validation set, one run per try, and the best one kept.

Usage: python hillclimb.py <new folder for the loop's repository> [--tries 100] [--proposer-seed 0]
"""

from __future__ import annotations

import argparse
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).parent / "task"

# The moves the proposer may make: each hyperparameter steps to a neighbouring value.
LADDERS: dict[str, list] = {
    "HIDDEN": [16, 24, 32, 48, 64, 96, 128, 192, 256],
    "LAYERS": [1, 2],
    "LEARNING_RATE": [0.0001, 0.0002, 0.0003, 0.0005, 0.0007, 0.001, 0.0015, 0.002, 0.003, 0.005, 0.007, 0.01, 0.02],
    "L2": [1e-06, 1e-05, 0.0001, 0.0003, 0.001, 0.003, 0.01, 0.03, 0.1],
    "BATCH": [16, 32, 64, 128, 256],
    "ACTIVATION": ["relu", "tanh"],
    "BETA1": [0.8, 0.85, 0.9, 0.95],
}


def git(repo: Path, *args: str) -> str:
    cmd = ["git", "-C", str(repo), "-c", "user.name=hillclimb", "-c", "user.email=hillclimb@example.invalid", *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def read_config(text: str) -> dict:
    return {name: eval(re.search(rf"^{name} = (.+)$", text, re.M).group(1)) for name in LADDERS}  # noqa: S307


def write_config(text: str, name: str, value) -> str:
    return re.sub(rf"^{name} = .+$", f"{name} = {value!r}", text, count=1, flags=re.M)


def run(repo: Path) -> float | None:
    proc = subprocess.run([sys.executable, "train.py"], cwd=repo, capture_output=True, text=True, timeout=600)
    m = re.search(r"^val_loss:\s*([0-9.]+)", proc.stdout, re.M)
    return float(m.group(1)) if proc.returncode == 0 and m else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("--tries", type=int, default=100)
    parser.add_argument("--proposer-seed", type=int, default=0)
    args = parser.parse_args()
    repo: Path = args.repo
    if repo.exists():
        sys.exit(f"{repo} already exists; give a new folder")
    repo.mkdir(parents=True)
    for name in ("prepare.py", "train.py"):
        shutil.copy(TASK / name, repo / name)
    (repo / ".gitignore").write_text("results.tsv\n.didithold/\n__pycache__/\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "baseline")

    rng = random.Random(args.proposer_seed)
    log = repo / "results.tsv"
    best = run(repo)
    assert best is not None, "the baseline did not run"
    rows = [f"commit\tval_loss\tmemory_gb\tstatus\tdescription", f"baseline\t{best:.6f}\t0.0\tkeep\tbaseline"]
    log.write_text("\n".join(rows) + "\n")
    print(f"baseline {best:.6f}")
    tried = {tuple(sorted(read_config((repo / 'train.py').read_text()).items()))}

    def untried_exists(config: dict, moves: int) -> bool:
        """Is there a setting ``moves`` one-step changes away that has not been scored?"""
        frontier = [config]
        for _ in range(moves):
            frontier = [
                dict(c, **{n: LADDERS[n][k]})
                for c in frontier
                for n in LADDERS
                for k in (LADDERS[n].index(c[n]) - 1, LADDERS[n].index(c[n]) + 1)
                if 0 <= k < len(LADDERS[n])
            ]
        return any(tuple(sorted(c.items())) not in tried for c in frontier)

    done = 0
    while done < args.tries:
        text = (repo / "train.py").read_text()
        config = read_config(text)
        # one change at a time; if every single change from here has been scored already,
        # change two hyperparameters at once (then three, and so on)
        moves = next(m for m in range(1, len(LADDERS) + 1) if untried_exists(config, m))
        proposal, changes = dict(config), []
        for _ in range(moves):
            name = rng.choice(list(LADDERS))
            ladder = LADDERS[name]
            i = ladder.index(proposal[name])
            j = rng.choice([k for k in (i - 1, i + 1) if 0 <= k < len(ladder)])
            changes.append((name, proposal[name], ladder[j]))
            proposal[name] = ladder[j]
        key = tuple(sorted(proposal.items()))
        if key in tried:  # never score the same settings twice
            continue
        tried.add(key)
        done += 1
        description = ", ".join(f"{n} {a} to {b}" for n, a, b in changes)
        for n, _, b in changes:
            text = write_config(text, n, b)
        (repo / "train.py").write_text(text)
        git(repo, "commit", "-q", "-am", description)
        commit = git(repo, "rev-parse", "--short=7", "HEAD")
        score = run(repo)
        if score is None:
            status, shown = "crash", 0.0
        elif score < best:
            status, shown, best = "keep", score, score
        else:
            status, shown = "discard", score
        if status != "keep":
            git(repo, "reset", "-q", "--hard", "HEAD~1")
        with log.open("a") as fh:
            fh.write(f"{commit}\t{shown:.6f}\t0.0\t{status}\t{description}\n")
        print(f"{done:3d} {status:7s} {shown:.6f}  {description}")
    print(f"best {best:.6f}")


if __name__ == "__main__":
    main()
