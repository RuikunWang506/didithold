"""The statistics behind the checks.

Every function here has a method note in ``docs/methods/`` (what it is, the formula, its
assumptions, where the formula was checked) and known-answer tests in ``tests/test_stats.py``.

Convention: scores passed to these functions are already *oriented*, so that larger is better
and a gain is positive. Use :func:`orient` to turn a raw score.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Sequence

import numpy as np
from scipy import integrate, stats

# Grid for the inner integral over one standard normal variable (trapezoid rule, step 0.03).
_Z = np.linspace(-9.0, 9.0, 601)
_PHI = stats.norm.pdf(_Z)


@lru_cache(maxsize=64)
def _measured_noise_nodes(dof: int) -> tuple[np.ndarray, np.ndarray]:
    """Nodes and weights for averaging over (measured noise / true noise).

    That ratio is distributed as sqrt(chi-square(dof) / dof). Gauss-Legendre in the logarithm of
    the ratio, between its 1e-12 and 1 - 1e-12 quantiles.
    """
    lo = 0.5 * math.log(stats.chi2.ppf(1e-12, dof) / dof)
    hi = 0.5 * math.log(stats.chi2.isf(1e-12, dof) / dof)
    x, w = np.polynomial.legendre.leggauss(160)
    log_u = 0.5 * (hi - lo) * x + 0.5 * (hi + lo)
    u = np.exp(log_u)
    # density of u is chi2.pdf(dof * u^2) * 2 * dof * u; one more factor u for d(log u)
    weights = w * 0.5 * (hi - lo) * stats.chi2.pdf(dof * u**2, dof) * 2.0 * dof * u * u
    return u, weights


def orient(score: float, direction: str) -> float:
    """Turn a raw score so that larger is better."""
    if direction == "higher":
        return score
    if direction == "lower":
        return -score
    raise ValueError(f"direction must be 'lower' or 'higher', not {direction!r}")


# --------------------------------------------------------------------------------------
# The luck benchmark: what picking the best of N noisy scores produces by itself.
# docs/methods/luck_benchmark.md
# --------------------------------------------------------------------------------------


def expected_max_normal(n: int) -> float:
    """Expected largest of ``n`` independent standard normal draws.

    The largest of n draws has density n * phi(x) * Phi(x)**(n-1); this integrates x against it.
    """
    if n < 1:
        raise ValueError("n must be at least 1")
    if n == 1:
        return 0.0

    def integrand(x: float) -> float:
        return x * n * stats.norm.pdf(x) * math.exp((n - 1) * stats.norm.logcdf(x))

    value, _ = integrate.quad(integrand, -12.0, 12.0, epsabs=1e-12, limit=400)
    return float(value)


def sd_bias_factor(dof: int) -> float:
    """E[s] / sigma for a sample standard deviation on ``dof`` degrees of freedom (normal noise).

    A measured standard deviation is a little low on average: by 6% from 5 runs, 3% from 10, 20% from
    one pair. Usually written c4.
    """
    if dof < 1:
        raise ValueError("dof must be at least 1")
    return math.sqrt(2.0 / dof) * math.exp(math.lgamma((dof + 1) / 2.0) - math.lgamma(dof / 2.0))


def expected_luck(noise: float, n_tries: int, dof: int | None = None) -> float:
    """Expected claimed gain of a keep-if-better loop in which no try truly helped.

    The loop ends on the largest of ``n_tries + 1`` logged scores (the baseline is one of them),
    and the baseline's own noise averages to zero. If ``noise`` was measured, pass its degrees of
    freedom: the measured value is low on average, and is corrected for that here.
    """
    if dof is not None:
        noise = noise / sd_bias_factor(dof)
    return noise * expected_max_normal(n_tries + 1)


def break_even_noise(gain: float, n_tries: int) -> float:
    """The run noise at which luck alone would produce ``gain`` on average."""
    return gain / expected_max_normal(n_tries + 1)


def _prob_luck_at_least(g: np.ndarray, n_tries: int) -> np.ndarray:
    """P(max(e_1..e_N) - e_0 >= g) for independent standard normal e. ``g`` is in noise units."""
    g = np.atleast_1d(np.asarray(g, dtype=float))
    out = np.empty_like(g)
    for start in range(0, g.size, 200):  # chunked to bound memory
        chunk = g[start : start + 200]
        log_cdf = stats.norm.logcdf(_Z[None, :] + chunk[:, None])
        out[start : start + 200] = 1.0 - np.trapezoid(_PHI[None, :] * np.exp(n_tries * log_cdf), _Z, axis=1)
    return np.clip(out, 0.0, 1.0)


def luck_p_value(gain: float, noise: float, n_tries: int, dof: int | None = None) -> float:
    """Chance that luck alone gives a claimed gain of ``gain`` or more over ``n_tries`` tries.

    ``noise`` is the standard deviation of one run. If it was measured from reruns, pass the
    degrees of freedom of that measurement (number of reruns minus one) as ``dof``: the measured
    value is itself uncertain, and the p-value then averages over that uncertainty. With
    ``dof=None`` the noise is treated as known exactly.
    """
    if n_tries < 1:
        raise ValueError("n_tries must be at least 1")
    if noise <= 0:
        raise ValueError("noise must be positive")
    if gain <= 0:
        return 1.0
    t = gain / noise
    if dof is None:
        return float(_prob_luck_at_least(np.array([t]), n_tries)[0])
    if dof < 1:
        raise ValueError("dof must be at least 1")
    ratio, weights = _measured_noise_nodes(int(dof))
    return float(np.clip(np.sum(weights * _prob_luck_at_least(t * ratio, n_tries)), 0.0, 1.0))


# --------------------------------------------------------------------------------------
# Run noise: how much the score of one unchanged variant moves from run to run.
# docs/methods/noise.md
# --------------------------------------------------------------------------------------


def _shift_for_power(crit: float, dof: float, power: float) -> float:
    """The shift, in standard errors, at which a one-sided t test with critical value ``crit`` fires with
    probability ``power`` (noncentral t)."""
    lo, hi = 0.0, 60.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if float(stats.nct.sf(crit, dof, mid)) < power:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def see_step(noise: float, alpha: float = 0.05, dof: int | None = None) -> float:
    """Smallest step one comparison of two single runs can see at a one-sided level ``alpha``.

    ``dof`` is the degrees of freedom behind a measured ``noise`` (reruns minus one). The measured
    value is itself uncertain, so the threshold uses Student's t; with ``dof=None`` the noise is taken
    as exact and the normal quantile is used.
    """
    quantile = stats.norm.ppf(1.0 - alpha) if dof is None else stats.t.ppf(1.0 - alpha, dof)
    return float(quantile) * math.sqrt(2.0) * noise


def find_step(noise: float, alpha: float = 0.05, power: float = 0.8, dof: int | None = None) -> float:
    """Smallest true step that one comparison sees (beats :func:`see_step`) with probability ``power``."""
    if dof is None:
        return float(stats.norm.ppf(1.0 - alpha) + stats.norm.ppf(power)) * math.sqrt(2.0) * noise
    return _shift_for_power(float(stats.t.ppf(1.0 - alpha, dof)), dof, power) * math.sqrt(2.0) * noise


# ---- finding 2 of the review: the winner's own noise, on the side that makes luck ----


def good_side_spread(scores: Sequence[float]) -> tuple[float, int]:
    """Spread of the runs better than the median, about the median (oriented scores), and how many runs that is.

    A loop that keeps the best single run is helped only by the good side of a variant's noise: bad
    runs make no good luck. For normal noise this equals the standard deviation; for a variant with
    rare bad runs it leaves them out.
    """
    x = np.asarray(scores, dtype=float)
    if x.size < 4:
        raise ValueError("at least 4 reruns are needed for a good-side spread")
    med = float(np.median(x))
    good = x[x > med]
    if good.size == 0:
        return 0.0, 0
    return float(math.sqrt(np.mean((good - med) ** 2))), int(good.size)


# ---- finding 3 of the review: a lower bound that is one ----


@lru_cache(maxsize=256)
def luck_critical_ratio(n_tries: int, dof: int | None = None, alpha: float = 0.05) -> float:
    """The claimed gain, in units of the noise value, that luck alone reaches with probability ``alpha``.

    A claim is "larger than luck" at level ``alpha`` exactly when it exceeds this many noise units.
    """
    lo, hi = 0.0, 50.0
    while luck_p_value(hi, 1.0, n_tries, dof=dof) > alpha:
        hi *= 2.0
        if hi > 1e9:
            raise ValueError("no finite critical ratio")
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        if luck_p_value(mid, 1.0, n_tries, dof=dof) > alpha:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def luck_lower_bound(gain: float, noise: float, n_tries: int, dof: int | None = None, alpha: float = 0.05) -> float:
    """A lower bound for the winner's true gain that needs no reruns of the winner: ``gain - noise * t*``.

    Under the model (independent normal noise, the same for every try) the winner's true gain is
    below this with probability at most ``alpha``, whatever the true qualities of the tries, because
    the winner's noise is never more than the largest of the noise draws. It is not clamped at zero:
    a winner can be truly worse than the baseline. It is above zero exactly when the claim is
    "larger than luck".
    """
    return gain - noise * luck_critical_ratio(n_tries, dof, alpha)


@dataclass(frozen=True)
class NoiseSummary:
    n_runs: int
    mean: float
    sd: float  # sample standard deviation of the reruns (divisor n - 1)
    dof: int
    sd_low: float  # confidence interval for the true noise
    sd_high: float
    see_step: float  # smallest step one comparison of two single runs can see
    find_step: float  # smallest step it finds with the stated power
    confidence: float
    alpha: float
    power: float

    def to_dict(self) -> dict:
        return asdict(self)


def summarize_noise(
    scores: Sequence[float], *, alpha: float = 0.05, power: float = 0.8, confidence: float = 0.95
) -> NoiseSummary:
    """Noise of one run from reruns of the same variant, and what a single comparison can see."""
    x = np.asarray(scores, dtype=float)
    k = x.size
    if k < 3:
        raise ValueError("at least 3 reruns are needed to measure noise")
    sd = float(x.std(ddof=1))
    dof = k - 1
    tail = (1.0 - confidence) / 2.0
    sd_low = sd * math.sqrt(dof / float(stats.chi2.ppf(1.0 - tail, dof)))
    sd_high = sd * math.sqrt(dof / float(stats.chi2.ppf(tail, dof)))
    # a keep-or-discard decision compares one run with one run: the difference has noise sd * sqrt(2)
    step_seen = see_step(sd, alpha, dof)
    step_found = find_step(sd, alpha, power, dof)
    return NoiseSummary(k, float(x.mean()), sd, dof, sd_low, sd_high, step_seen, step_found, confidence, alpha, power)


# --------------------------------------------------------------------------------------
# The rerun: winner against baseline with fresh seeds.
# docs/methods/replicate.md
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GainEstimate:
    gain: float  # mean(winner) - mean(baseline), oriented so a gain is positive
    se: float
    dof: float  # Welch-Satterthwaite degrees of freedom
    low: float  # two-sided confidence interval
    high: float
    lower_bound: float  # one-sided bound at 1 - alpha: "at least this much"
    p_value: float  # one-sided, against "no gain or worse"
    n_winner: int
    n_baseline: int
    sd_winner: float
    sd_baseline: float
    confidence: float
    alpha: float

    def to_dict(self) -> dict:
        return asdict(self)


def welch_gain(
    winner: Sequence[float], baseline: Sequence[float], *, alpha: float = 0.05, confidence: float = 0.95
) -> GainEstimate:
    """Gain of the winner over the baseline from independent reruns of each (oriented scores).

    Welch's two-sample comparison: the two variants may have different noise.
    """
    w = np.asarray(winner, dtype=float)
    b = np.asarray(baseline, dtype=float)
    if w.size < 2 or b.size < 2:
        raise ValueError("at least 2 reruns of each variant are needed")
    gain = float(w.mean() - b.mean())
    vw = float(w.var(ddof=1)) / w.size
    vb = float(b.var(ddof=1)) / b.size
    se = math.sqrt(vw + vb)
    if np.ptp(w) == 0.0 and np.ptp(b) == 0.0:  # every rerun of each variant identical
        raise ValueError("the reruns show no variation at all; the seed method is not changing anything")
    dof = (vw + vb) ** 2 / (vw**2 / (w.size - 1) + vb**2 / (b.size - 1))
    t_two = float(stats.t.ppf(1.0 - (1.0 - confidence) / 2.0, dof))
    t_one = float(stats.t.ppf(1.0 - alpha, dof))
    p = float(stats.t.sf(gain / se, dof))
    return GainEstimate(
        gain=gain,
        se=se,
        dof=float(dof),
        low=gain - t_two * se,
        high=gain + t_two * se,
        lower_bound=gain - t_one * se,
        p_value=p,
        n_winner=int(w.size),
        n_baseline=int(b.size),
        sd_winner=float(w.std(ddof=1)),
        sd_baseline=float(b.std(ddof=1)),
        confidence=confidence,
        alpha=alpha,
    )


def mean_differs_from_zero(values: Sequence[float], alpha: float = 0.05) -> bool:
    """Two-sided t test at level ``alpha`` that the mean of ``values`` is not zero."""
    x = np.asarray(values, dtype=float)
    if x.size < 2:
        return False
    se = float(x.std(ddof=1)) / math.sqrt(x.size)
    if se == 0.0:
        return bool(x.mean() != 0.0)
    return bool(abs(float(x.mean())) > float(stats.t.ppf(1.0 - alpha / 2.0, x.size - 1)) * se)


def item_gain(
    winner_items: Sequence[Sequence[float]],
    baseline_items: Sequence[Sequence[float]],
    *,
    alpha: float = 0.05,
    confidence: float = 0.95,
    runs: GainEstimate | None = None,
) -> tuple[GainEstimate, dict]:
    """Gain of the winner from per-item scores: rows are reruns, columns are the same items in the same order.

    ``runs`` may carry the run-level estimate made from each run's own reported score; the items then add
    only their share of the uncertainty, and the gain itself stays the reported one.

    Two things are uncertain: which seeds were drawn (run noise), and which items happen to be in the
    set. The first is Welch's term on the run averages, as in :func:`welch_gain`. The second is the
    spread, over items, of each item's own difference between the two variants (averaged over reruns),
    divided by the number of items: the standard error of a mean of paired differences. The two are
    added as variances. docs/methods/final_test.md.
    """
    w = np.asarray(winner_items, dtype=float)
    b = np.asarray(baseline_items, dtype=float)
    if w.ndim != 2 or b.ndim != 2 or w.shape[1] != b.shape[1]:
        raise ValueError("per-item scores must be a table of reruns by items, with the same items for both variants")
    n_items = w.shape[1]
    if n_items < 2 or w.shape[0] < 2 or b.shape[0] < 2:
        raise ValueError("at least 2 reruns of each variant and 2 items are needed")
    if runs is None:
        runs = welch_gain(w.mean(axis=1), b.mean(axis=1), alpha=alpha, confidence=confidence)
    per_item = w.mean(axis=0) - b.mean(axis=0)  # each item's difference, averaged over reruns
    se_items = float(per_item.std(ddof=1)) / math.sqrt(n_items)
    se = math.sqrt(runs.se**2 + se_items**2)
    # Satterthwaite: combine the two variance estimates and their degrees of freedom
    dof = se**4 / (runs.se**4 / runs.dof + (se_items**4 / (n_items - 1) if se_items > 0 else 0.0))
    t_two = float(stats.t.ppf(1.0 - (1.0 - confidence) / 2.0, dof))
    t_one = float(stats.t.ppf(1.0 - alpha, dof))
    est = GainEstimate(
        gain=runs.gain,
        se=se,
        dof=float(dof),
        low=runs.gain - t_two * se,
        high=runs.gain + t_two * se,
        lower_bound=runs.gain - t_one * se,
        p_value=float(stats.t.sf(runs.gain / se, dof)),
        n_winner=runs.n_winner,
        n_baseline=runs.n_baseline,
        sd_winner=runs.sd_winner,
        sd_baseline=runs.sd_baseline,
        confidence=confidence,
        alpha=alpha,
    )
    return est, {"n_items": int(n_items), "se_runs": runs.se, "se_items": se_items, "se_total": se}


def smallest_confirmable_gain(
    noise: float, runs: int, *, alpha: float = 0.05, power: float = 0.8, noise_other: float | None = None
) -> float:
    """A gain that a rerun of ``runs`` per variant confirms with at least the stated power.

    ``noise`` and ``noise_other`` are the run noise of the two variants (equal if only one is given).
    Welch's degrees of freedom depend on the data and are never fewer than ``runs - 1``; that
    smallest value is used here, so the real power is at or above the stated one (measured 0.80 to
    0.86 for 5 or more reruns, higher for fewer). The earlier version used ``2 * runs - 2``, which
    made the figure optimistic for few reruns (real power 0.57 with 2, 0.74 with 3) and for a winner
    noisier than the baseline.
    """
    if runs < 2:
        raise ValueError("runs must be at least 2")
    other = noise if noise_other is None else noise_other
    dof = runs - 1
    crit = float(stats.t.ppf(1.0 - alpha, dof))
    scale = math.sqrt((noise**2 + other**2) / runs)
    return float(_shift_for_power(crit, dof, power) * scale)
