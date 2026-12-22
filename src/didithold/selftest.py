"""`didithold selftest`: the known-answer checks, run on the user's own machine.

Anyone can check the referee: each line states what should come out and what did. The same
checks, and many more, are in the test suite.
"""

from __future__ import annotations

import math

import numpy as np

from . import stats


def run(seed: int = 20261201, quick: bool = False) -> list[tuple[str, str, str, bool]]:
    """Each row: what is checked, what is expected, what was measured, and whether it is within range."""
    rng = np.random.default_rng(seed)
    rows: list[tuple[str, str, str, bool]] = []

    def add(what: str, expected: str, got: float, lo: float, hi: float, fmt: str = "{:.4f}") -> None:
        rows.append((what, expected, fmt.format(got), lo <= got <= hi))

    # the expected best of n draws
    add("expected best of 2 noise draws", "1/sqrt(pi) = 0.5642", stats.expected_max_normal(2), 0.56415, 0.56425)
    add("expected best of 100 noise draws", "2.5076", stats.expected_max_normal(100), 2.5075, 2.5077)
    add("expected best of 1000 noise draws", "3.2414", stats.expected_max_normal(1000), 3.2413, 3.2415)

    # a loop in which nothing helps must be called "larger than luck" 5% of the time
    loops = 400 if quick else 2000
    n, k = 100, 10
    e = rng.standard_normal((loops, n + 1))
    claimed = e.max(axis=1) - e[:, 0]
    s = rng.standard_normal((loops, k)).std(axis=1, ddof=1)
    p = np.array([stats.luck_p_value(g, sd, n, dof=k - 1) for g, sd in zip(claimed, s)])
    tol = 3.0 * math.sqrt(0.05 * 0.95 / loops)
    add(f"luck benchmark, nothing helps, {n} tries, noise from {k} reruns: false alarms", "5%", float(np.mean(p < 0.05)), 0.05 - tol, 0.05 + tol, "{:.1%}")

    # the rerun check: nothing differs -> 5% false alarms; a planted gain -> covered 95% of the time
    sets = 2000 if quick else 10000
    false_alarms = covered = 0
    planted = 1.5
    for _ in range(sets):
        null = stats.welch_gain(rng.standard_normal(k), 2.0 * rng.standard_normal(k))
        false_alarms += null.lower_bound > 0
        est = stats.welch_gain(planted + rng.standard_normal(k), 2.0 * rng.standard_normal(k))
        covered += est.low <= planted <= est.high
    tol = 3.0 * math.sqrt(0.05 * 0.95 / sets)
    add(f"rerun check, nothing differs, {k} reruns each: says 'holds'", "5%", false_alarms / sets, 0.05 - tol - 0.005, 0.05 + tol, "{:.1%}")
    add(f"rerun check, planted gain, {k} reruns each: interval contains it", "95%", covered / sets, 0.95 - tol, 0.95 + tol + 0.005, "{:.1%}")

    # the noise interval
    hits = 0
    for _ in range(sets):
        ns = stats.summarize_noise(0.8 * rng.standard_normal(k))
        hits += ns.sd_low <= 0.8 <= ns.sd_high
    add(f"noise interval from {k} reruns contains the true noise", "95%", hits / sets, 0.95 - tol, 0.95 + tol, "{:.1%}")

    # a known limit, shown and not hidden: a winner that fails one run in ten
    hits = 0
    for _ in range(sets):
        bad = rng.random(k) < 0.1
        est = stats.welch_gain(2.0 + rng.standard_normal(k) - 10.0 * bad, rng.standard_normal(k))
        hits += est.low <= 1.0 <= est.high
    rows.append(
        (
            f"KNOWN LIMIT: winner fails 1 run in 10, {k} reruns: interval contains the true gain",
            "below 95% (about 80%)",
            f"{hits / sets:.1%}",
            0.70 <= hits / sets < 0.95,
        )
    )
    return rows


def render(rows: list[tuple[str, str, str, bool]]) -> str:
    lines = ["| Check | Expected | Measured | Within range |", "|---|---|---|---|"]
    lines += [f"| {what} | {expected} | {got} | {'yes' if ok else 'NO'} |" for what, expected, got, ok in rows]
    return "\n".join(lines)
