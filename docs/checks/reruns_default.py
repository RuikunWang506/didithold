"""How many reruns should be the default? (written 1 Dec 2026)

Run: uv run python docs/checks/reruns_default.py

Jalaian and Dasari (NeurIPS 2026 workshop) report that estimating the noise from a five-run
calibration phase inflates the error of an accept rule from a nominal 5% to 12.1%, and that 20
runs hold nominal. This script measures, for this project's own tests, what the number of reruns
K does to (a) the false-alarm rate and (b) the smallest gain that can be confirmed.

Results are quoted in docs/methods/replicate.md.
"""

from __future__ import annotations

import numpy as np
from scipy import stats as sps

from didithold import stats

rng = np.random.default_rng(20261201)
SETS = 20_000


def draw(kind: str, size) -> np.ndarray:
    """Noise with mean 0 and standard deviation 1, of three shapes."""
    if kind == "normal":
        return rng.standard_normal(size)
    if kind == "heavy tails (t, 3 df)":
        return rng.standard_t(3, size) / np.sqrt(3.0)
    if kind == "skewed (lognormal)":
        x = rng.lognormal(0.0, 1.0, size)
        return (x - np.exp(0.5)) / np.sqrt((np.e - 1) * np.e)
    raise ValueError(kind)


print("A. Rerun check (winner against baseline, K reruns each), nothing truly different.")
print("   Share of sets where the check says 'holds' at a nominal 5%:")
print(f"   {'noise shape':26s} {'K':>3s} {'this tool (Welch t)':>20s} {'noise treated as exact':>24s}")
for kind in ("normal", "heavy tails (t, 3 df)", "skewed (lognormal)"):
    for k in (3, 5, 10, 20):
        w, b = draw(kind, (SETS, k)), draw(kind, (SETS, k))
        gain = w.mean(1) - b.mean(1)
        vw, vb = w.var(1, ddof=1) / k, b.var(1, ddof=1) / k
        se = np.sqrt(vw + vb)
        dof = (vw + vb) ** 2 / (vw**2 / (k - 1) + vb**2 / (k - 1))
        welch = np.mean(gain / se > sps.t.ppf(0.95, dof))
        plug = np.mean(gain / se > sps.norm.ppf(0.95))
        print(f"   {kind:26s} {k:3d} {100 * welch:19.1f}% {100 * plug:23.1f}%")

print()
print("B. Same, but the winner is three times as noisy as the baseline (normal noise).")
for k in (3, 5, 10, 20):
    w, b = 3.0 * draw("normal", (SETS, k)), draw("normal", (SETS, k))
    gain = w.mean(1) - b.mean(1)
    vw, vb = w.var(1, ddof=1) / k, b.var(1, ddof=1) / k
    se = np.sqrt(vw + vb)
    dof = (vw + vb) ** 2 / (vw**2 / (k - 1) + vb**2 / (k - 1))
    print(f"   K={k:2d}  Welch t {100 * np.mean(gain / se > sps.t.ppf(0.95, dof)):.1f}%")

print()
print("C. Luck benchmark over N=100 tries, nothing truly helps, noise measured from K baseline reruns.")
print(f"   {'noise shape':26s} {'K':>3s} {'this tool':>10s} {'noise treated as exact':>24s}")
LOOPS = 4000
for kind in ("normal", "heavy tails (t, 3 df)", "skewed (lognormal)"):
    for k in (3, 5, 10, 20):
        e = draw(kind, (LOOPS, 101))
        claimed = e.max(1) - e[:, 0]
        s = draw(kind, (LOOPS, k)).std(1, ddof=1)
        ours = np.mean([stats.luck_p_value(g, sd, 100, dof=k - 1) < 0.05 for g, sd in zip(claimed, s)])
        plug = np.mean([stats.luck_p_value(g, sd, 100) < 0.05 for g, sd in zip(claimed, s)])
        print(f"   {kind:26s} {k:3d} {100 * ours:9.1f}% {100 * plug:23.1f}%")

print()
print("D. What K buys: the smallest gain confirmed four times in five, in units of one run's noise,")
print("   the gain the luck benchmark needs over 100 tries, and how well the noise itself is known.")
print(f"   {'K':>3s} {'rerun check':>12s} {'luck benchmark':>15s} {'noise known within':>22s}")
for k in (3, 5, 10, 20, 30):
    confirm = stats.smallest_confirmable_gain(1.0, k)
    lo, hi = 0.0, 60.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if stats.luck_p_value(mid, 1.0, 100, dof=k - 1) > 0.05 else (lo, mid)
    ns = stats.summarize_noise(np.arange(k, dtype=float))
    print(f"   {k:3d} {confirm:11.2f}x {hi:14.2f}x {ns.sd_low / ns.sd:10.2f}x to {ns.sd_high / ns.sd:.2f}x")
