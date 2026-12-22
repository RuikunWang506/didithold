"""Known-answer tests for the statistics (docs/SPEC.md sections 7 and 8)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy import stats as sps

from didithold import stats


def test_orient():
    assert stats.orient(0.97, "lower") == -0.97
    assert stats.orient(0.97, "higher") == 0.97
    with pytest.raises(ValueError):
        stats.orient(1.0, "sideways")


# ---- expected largest of n normal draws ----------------------------------------------


def test_expected_max_exact_small_cases():
    # closed forms for n = 2 and n = 3
    assert stats.expected_max_normal(1) == 0.0
    assert stats.expected_max_normal(2) == pytest.approx(1 / math.sqrt(math.pi), abs=1e-9)
    assert stats.expected_max_normal(3) == pytest.approx(3 / (2 * math.sqrt(math.pi)), abs=1e-9)


@pytest.mark.parametrize("n, value", [(10, 1.5388), (100, 2.5076), (1000, 3.2414)])
def test_expected_max_table(n, value):
    assert stats.expected_max_normal(n) == pytest.approx(value, abs=5e-5)


def test_expected_max_against_simulation():
    rng = np.random.default_rng(11)
    sim = rng.standard_normal((200_000, 50)).max(axis=1).mean()
    assert stats.expected_max_normal(50) == pytest.approx(sim, abs=0.006)


def test_expected_max_large_n_and_bound():
    # never above sqrt(2 ln n), and still computable for a very long loop
    for n in (10, 1000, 100_000):
        m = stats.expected_max_normal(n)
        assert 0 < m < math.sqrt(2 * math.log(n))


def test_expected_luck_and_break_even_are_inverse():
    noise, n = 0.004, 125
    luck = stats.expected_luck(noise, n)
    assert luck == pytest.approx(noise * stats.expected_max_normal(126))
    assert stats.break_even_noise(luck, n) == pytest.approx(noise)


# ---- how surprising a claimed gain is ---------------------------------------------------


def test_luck_p_value_known_noise_against_simulation():
    rng = np.random.default_rng(5)
    n = 100
    e = rng.standard_normal((400_000, n + 1))
    claimed = e.max(axis=1) - e[:, 0]
    for g in (2.0, 3.0, 4.0, 5.0):
        assert stats.luck_p_value(g, 1.0, n) == pytest.approx(np.mean(claimed >= g), abs=0.004)


@pytest.mark.parametrize("n, crit", [(10, 3.463), (100, 4.309), (1000, 4.993)])
def test_luck_five_percent_thresholds_known_noise(n, crit):
    assert stats.luck_p_value(crit, 1.0, n) == pytest.approx(0.05, abs=0.0005)


def test_luck_p_value_single_try_matches_difference_of_two_runs():
    # one try against the baseline: the difference of two runs, noise sqrt(2)
    g = 1.3
    assert stats.luck_p_value(g, 1.0, 1) == pytest.approx(sps.norm.sf(g / math.sqrt(2)), abs=1e-6)


def test_luck_p_value_edges():
    assert stats.luck_p_value(0.0, 1.0, 100) == 1.0
    assert stats.luck_p_value(-1.0, 1.0, 100) == 1.0
    assert stats.luck_p_value(50.0, 1.0, 100, dof=4) < 1e-4
    with pytest.raises(ValueError):
        stats.luck_p_value(1.0, 0.0, 100)
    with pytest.raises(ValueError):
        stats.luck_p_value(1.0, 1.0, 0)


def test_measured_noise_makes_p_larger_and_converges():
    # uncertainty in the noise can only make the claim less surprising; with many reruns it vanishes
    known = stats.luck_p_value(5.0, 1.0, 100)
    assert stats.luck_p_value(5.0, 1.0, 100, dof=4) > stats.luck_p_value(5.0, 1.0, 100, dof=19) > known
    assert stats.luck_p_value(5.0, 1.0, 100, dof=5000) == pytest.approx(known, abs=0.001)


def test_luck_p_value_measured_noise_against_simulation():
    rng = np.random.default_rng(7)
    n, k, sims = 100, 5, 300_000
    e = rng.standard_normal((sims, n + 1))
    claimed = e.max(axis=1) - e[:, 0]
    s = rng.standard_normal((sims, k)).std(axis=1, ddof=1)
    ratio = claimed / s
    for t in (4.0, 7.0, 10.0):
        assert stats.luck_p_value(t, 1.0, n, dof=k - 1) == pytest.approx(np.mean(ratio >= t), abs=0.004)


@pytest.mark.slow
@pytest.mark.parametrize("n, k", [(10, 5), (100, 5), (1000, 5), (100, 3), (100, 10)])
def test_null_loops_are_called_luck_at_the_stated_rate(n, k):
    """A loop with no real improvement must be called 'larger than luck' 5% of the time, not more."""
    rng = np.random.default_rng(1000 * n + k)
    loops, sigma = 2000, 0.37
    e = sigma * rng.standard_normal((loops, n + 1))
    claimed = e.max(axis=1) - e[:, 0]
    s = (sigma * rng.standard_normal((loops, k))).std(axis=1, ddof=1)
    p = np.array([stats.luck_p_value(g, sd, n, dof=k - 1) for g, sd in zip(claimed, s)])
    rate = np.mean(p < 0.05)
    assert 0.039 <= rate <= 0.061, rate


@pytest.mark.slow
def test_treating_measured_noise_as_exact_inflates_false_alarms():
    """Documents why ``dof`` matters: with 5 reruns the plug-in test is wrong about 20% of the time."""
    rng = np.random.default_rng(3)
    n, k, loops = 100, 5, 2000
    e = rng.standard_normal((loops, n + 1))
    claimed = e.max(axis=1) - e[:, 0]
    s = rng.standard_normal((loops, k)).std(axis=1, ddof=1)
    p = np.array([stats.luck_p_value(g, sd, n) for g, sd in zip(claimed, s)])
    assert 0.16 <= np.mean(p < 0.05) <= 0.25


def test_claim_less_average_luck_is_below_the_true_gain_only_on_average():
    """E[claimed] - noise * m(N+1) never exceeds the winner's true gain on average (three planted cases).
    On average only: in a single loop it is often above the truth, which is why it is not shown as a bound."""
    rng = np.random.default_rng(9)
    n, sims = 100, 60_000
    m = stats.expected_max_normal(n + 1)
    cases = {
        "nothing helps": np.zeros(n + 1),
        "one try +3 sd": np.r_[0.0, 3.0, np.zeros(n - 1)],
        "ramp to 5 sd": np.r_[0.0, np.linspace(0, 5, n)],
    }
    for name, q in cases.items():
        scores = q + rng.standard_normal((sims, n + 1))
        w = scores.argmax(axis=1)
        claimed = scores[np.arange(sims), w] - scores[:, 0]
        true = q[w] - q[0]
        assert claimed.mean() - m <= true.mean() + 0.02, name


# ---- run noise ---------------------------------------------------------------------------


def test_noise_multipliers():
    # with the noise known exactly: the normal quantiles
    assert stats.see_step(1.0) == pytest.approx(2.326, abs=0.0005)
    assert stats.find_step(1.0) == pytest.approx(3.516, abs=0.0005)
    # with the noise measured from 5 reruns (4 degrees of freedom): Student's t
    x = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
    s = stats.summarize_noise(x)
    sd = x.std(ddof=1)
    assert s.sd == pytest.approx(sd)
    assert s.see_step / sd == pytest.approx(3.015, abs=0.001)
    assert s.find_step / sd == pytest.approx(4.299, abs=0.002)


@pytest.mark.parametrize("dof, multiplier", [(1, 8.93), (2, 4.13), (4, 3.01), (9, 2.59), (19, 2.45)])
def test_see_step_allows_for_a_measured_noise(dof, multiplier):
    """Finding 6 of the review: the multiplier that keeps the level at 5% for noise from dof + 1 runs."""
    assert stats.see_step(1.0, dof=dof) == pytest.approx(multiplier, abs=0.006)
    assert stats.see_step(1.0, dof=dof) == pytest.approx(sps.t.ppf(0.95, dof) * math.sqrt(2))
    assert stats.see_step(1.0, dof=100_000) == pytest.approx(stats.see_step(1.0), abs=1e-3)


@pytest.mark.slow
@pytest.mark.parametrize("k", [3, 5, 10])
def test_two_runs_of_the_same_code_rarely_look_like_a_step(k):
    """Two runs of the same code differ by more than see_step 5% of the time, not 12% (3 reruns) or 9% (5);
    a true step of find_step is seen four times in five."""
    rng = np.random.default_rng(k)
    n = 200_000
    s = rng.standard_normal((n, k)).std(axis=1, ddof=1)
    d = rng.standard_normal(n) - rng.standard_normal(n)
    assert np.mean(d > stats.see_step(1.0, dof=k - 1) * s) == pytest.approx(0.05, abs=0.003)
    assert np.mean(d > stats.see_step(1.0) * s) > 0.062  # what treating the noise as exact gave
    assert np.mean(d + stats.find_step(1.0, dof=k - 1) > stats.see_step(1.0, dof=k - 1) * s) == pytest.approx(0.8, abs=0.005)


@pytest.mark.parametrize("k, low, high", [(3, 0.52, 6.28), (5, 0.60, 2.87), (10, 0.69, 1.83)])
def test_noise_interval_factors(k, low, high):
    rng = np.random.default_rng(k)
    s = stats.summarize_noise(rng.standard_normal(k))
    assert s.sd_low / s.sd == pytest.approx(low, abs=0.005)
    assert s.sd_high / s.sd == pytest.approx(high, abs=0.005)


def test_noise_interval_coverage():
    rng = np.random.default_rng(21)
    sigma, hits, sets = 0.8, 0, 2000
    for _ in range(sets):
        s = stats.summarize_noise(sigma * rng.standard_normal(5))
        hits += s.sd_low <= sigma <= s.sd_high
    assert 0.936 <= hits / sets <= 0.964


def test_noise_needs_three_runs():
    with pytest.raises(ValueError):
        stats.summarize_noise([1.0, 2.0])


# ---- the rerun -----------------------------------------------------------------------------


def test_welch_matches_scipy():
    rng = np.random.default_rng(2)
    w, b = rng.normal(1.0, 0.3, 5), rng.normal(0.2, 1.1, 7)
    est = stats.welch_gain(w, b)
    ref = sps.ttest_ind(w, b, equal_var=False, alternative="greater")
    assert est.gain == pytest.approx(w.mean() - b.mean())
    assert est.p_value == pytest.approx(ref.pvalue)
    assert est.dof == pytest.approx(ref.df)
    # the one-sided 5% bound is the low end of the two-sided 90% interval,
    # and equally SciPy's own one-sided 95% bound
    assert est.lower_bound == pytest.approx(sps.ttest_ind(w, b, equal_var=False).confidence_interval(0.90).low)
    assert est.lower_bound == pytest.approx(ref.confidence_interval(0.95).low)
    two = sps.ttest_ind(w, b, equal_var=False).confidence_interval(0.95)
    assert (est.low, est.high) == pytest.approx((two.low, two.high))


def test_welch_hand_example():
    # worked by hand: means 3 and 1, variances 1 and 4, n = 4 each
    w, b = [2.0, 3.0, 3.0, 4.0], [-1.0, 0.0, 2.0, 3.0]
    est = stats.welch_gain(w, b)
    vw, vb = np.var(w, ddof=1) / 4, np.var(b, ddof=1) / 4
    assert est.gain == pytest.approx(2.0)
    assert est.se == pytest.approx(math.sqrt(vw + vb))
    assert est.dof == pytest.approx((vw + vb) ** 2 / (vw**2 / 3 + vb**2 / 3))


def test_welch_refuses_identical_reruns():
    with pytest.raises(ValueError, match="no variation"):
        stats.welch_gain([1.0, 1.0, 1.0], [0.5, 0.5, 0.5])
    # ten identical values whose computed spread is a rounding error, not zero
    same = [1.002549] * 10
    with pytest.raises(ValueError, match="no variation"):
        stats.welch_gain(same, [0.944272] * 10)


@pytest.mark.slow
@pytest.mark.parametrize("planted", [0.0, 1.5])
def test_rerun_interval_covers_the_planted_gain(planted):
    rng = np.random.default_rng(int(planted * 10) + 40)
    hits, false_alarms, sets = 0, 0, 4000
    for _ in range(sets):
        est = stats.welch_gain(planted + rng.standard_normal(5), 2.0 * rng.standard_normal(5))
        hits += est.low <= planted <= est.high
        false_alarms += est.lower_bound > planted
    assert 0.94 <= hits / sets <= 0.965
    assert 0.04 <= false_alarms / sets <= 0.062


def test_smallest_confirmable_gain():
    # more reruns confirm smaller gains
    g5, g20 = stats.smallest_confirmable_gain(1.0, 5), stats.smallest_confirmable_gain(1.0, 20)
    assert g20 < g5
    assert stats.smallest_confirmable_gain(1.0, 3) == pytest.approx(3.25, abs=0.01)
    assert g5 == pytest.approx(1.92, abs=0.01)
    assert stats.smallest_confirmable_gain(1.0, 10) == pytest.approx(1.21, abs=0.01)
    # a noisier winner needs a larger gain
    assert stats.smallest_confirmable_gain(3.0, 10, noise_other=1.0) > stats.smallest_confirmable_gain(1.0, 10)


@pytest.mark.slow
@pytest.mark.parametrize("k, winner_noise", [(3, 1.0), (5, 1.0), (10, 1.0), (5, 3.0), (10, 3.0)])
def test_the_confirmable_gain_is_confirmed_at_least_four_times_in_five(k, winner_noise):
    """Finding 9 of the review: the printed figure was optimistic for few reruns (real power 0.74 with 3)
    and for a winner noisier than the baseline (0.75 with 5). It must never be optimistic."""
    rng = np.random.default_rng(100 * k + int(winner_noise))
    g = stats.smallest_confirmable_gain(winner_noise, k, noise_other=1.0)
    found = np.mean(
        [
            stats.welch_gain(g + winner_noise * rng.standard_normal(k), rng.standard_normal(k)).lower_bound > 0
            for _ in range(6000)
        ]
    )
    assert 0.79 <= found <= 0.93, found


# ---- findings 2, 3 and 8 of the independent review (docs/REVIEW.md) -------------------------


@pytest.mark.parametrize(
    "n, dof, ratio",
    [(20, 4, 5.76), (20, 9, 4.49), (20, 19, 4.07), (20, None, 3.74), (100, 4, 6.99), (100, 9, 5.31), (100, 19, 4.75),
     (100, None, 4.31), (1000, 4, 8.52), (1000, 9, 6.33), (1000, 19, 5.59), (1000, None, 4.99)],
)
def test_luck_critical_ratio_table(n, dof, ratio):
    assert stats.luck_critical_ratio(n, dof) == pytest.approx(ratio, abs=0.006)
    assert stats.luck_p_value(stats.luck_critical_ratio(n, dof), 1.0, n, dof=dof) == pytest.approx(0.05, abs=1e-6)


def test_luck_lower_bound_agrees_with_the_p_value_and_is_not_clamped():
    rng = np.random.default_rng(6)
    for _ in range(200):
        n, dof = int(rng.integers(1, 2000)), int(rng.integers(1, 30))
        gain, noise = float(rng.uniform(0.01, 12)), float(rng.uniform(0.2, 3))
        bound = stats.luck_lower_bound(gain, noise, n, dof)
        p = stats.luck_p_value(gain, noise, n, dof=dof)
        if abs(p - 0.05) > 1e-4:
            assert (bound > 0) == (p < 0.05)  # above zero exactly when the claim is larger than luck
    assert stats.luck_lower_bound(1.0, 1.0, 100, 9) == pytest.approx(1.0 - 5.31, abs=0.006)  # negative, as it should be


@pytest.mark.slow
def test_luck_lower_bound_is_rarely_above_the_true_gain():
    """Finding 3: a lower bound must be below the truth in all but 5% of loops, whatever truly helped.
    The old figure (claim less average luck, clamped at zero) was above it in a quarter to a half."""
    rng = np.random.default_rng(5)
    n, k, sims = 100, 10, 20_000
    m, ratio = stats.expected_max_normal(n + 1), stats.luck_critical_ratio(n, k - 1)
    cases = {
        "nothing helps": np.zeros(n + 1),
        "one try better by 3": np.r_[0.0, 3.0, np.zeros(n - 1)],
        "steady ramp to 5": np.r_[0.0, np.linspace(0, 5, n)],
        "one try better by 8": np.r_[0.0, 8.0, np.zeros(n - 1)],
    }
    for name, q in cases.items():
        scores = q + rng.standard_normal((sims, n + 1))
        w = scores.argmax(axis=1)
        claimed = scores[np.arange(sims), w] - scores[:, 0]
        true = q[w] - q[0]
        s = rng.standard_normal((sims, k)).std(axis=1, ddof=1)
        assert np.mean(claimed - s * ratio > true) <= 0.06, name
    scores = rng.standard_normal((sims, n + 1))
    claimed = scores.max(axis=1) - scores[:, 0]
    s = rng.standard_normal((sims, k)).std(axis=1, ddof=1)
    assert np.mean(np.maximum(0.0, claimed - s * m) > 0) > 0.45  # the old figure, when nothing helped


@pytest.mark.slow
def test_tries_noisier_than_the_baseline_inflate_the_luck_benchmark():
    """Finding 2. Documents a limit: the benchmark uses one noise value for every try. If some tries are
    noisier than the baseline, luck is larger than it says and 'larger than luck' is wrong far more than 5%."""
    rng = np.random.default_rng(99)
    n, k, loops = 100, 10, 2500

    def rate(spread_of_tries) -> float:
        e0 = rng.standard_normal(loops)
        e = rng.standard_normal((loops, n)) * spread_of_tries
        claimed = np.maximum(e.max(axis=1) - e0, 0)
        s = rng.standard_normal((loops, k)).std(axis=1, ddof=1)
        return float(np.mean([stats.luck_p_value(g, sd, n, dof=k - 1) < 0.05 if g > 0 else False for g, sd in zip(claimed, s)]))

    assert 0.035 <= rate(np.ones((loops, n))) <= 0.065
    assert 0.11 <= rate(np.where(rng.random((loops, n)) < 0.1, 2.0, 1.0)) <= 0.19  # 1 try in 10 twice as noisy
    assert 0.33 <= rate(np.where(rng.random((loops, n)) < 0.1, 3.0, 1.0)) <= 0.46  # three times as noisy
    assert rate(np.full((loops, n), 0.7)) <= 0.03  # quieter tries: the benchmark is then cautious


def test_good_side_spread():
    rng = np.random.default_rng(2)
    spread, n_good = stats.good_side_spread(3.0 * rng.standard_normal(40_000))
    assert spread == pytest.approx(3.0, rel=0.03) and n_good == 20_000  # for normal noise it is the standard deviation
    # rare bad runs (far below the rest, in oriented scores) do not enter it
    steady = np.r_[np.linspace(-1, 1, 21), [-50.0, -60.0]]
    assert stats.good_side_spread(steady)[0] < 1.0 < steady.std(ddof=1)
    with pytest.raises(ValueError):
        stats.good_side_spread([1.0, 2.0, 3.0])


@pytest.mark.slow
def test_noise_interval_is_95_percent_only_for_normal_noise():
    """Finding 8. Documents a limit: with heavy tails or rare bad runs the interval for the noise is too
    narrow, and more reruns do not cure heavy tails."""
    rng = np.random.default_rng(20261201)

    def coverage(draw, k: int) -> float:
        x = draw((40_000, k))
        s = x.std(axis=1, ddof=1)
        dof = k - 1
        low = s * np.sqrt(dof / sps.chi2.ppf(0.975, dof))
        high = s * np.sqrt(dof / sps.chi2.ppf(0.025, dof))
        return float(np.mean((low <= 1.0) & (1.0 <= high)))

    assert coverage(rng.standard_normal, 10) == pytest.approx(0.95, abs=0.005)
    heavy = lambda size: rng.standard_t(3, size) / math.sqrt(3.0)  # noqa: E731  (unit standard deviation)
    assert 0.72 <= coverage(heavy, 10) <= 0.80 and coverage(heavy, 30) < coverage(heavy, 10)
    rare_bad = lambda size: (rng.standard_normal(size) - 10 * (rng.random(size) < 0.1)) / math.sqrt(10.0)  # noqa: E731
    assert coverage(rare_bad, 10) < 0.65


# ---- findings 9, 10, 11 of the independent review ---------------------------------------------


@pytest.mark.parametrize("dof, factor", [(1, 0.7979), (2, 0.8862), (4, 0.9400), (9, 0.9727), (19, 0.9869)])
def test_sd_bias_factor(dof, factor):
    assert stats.sd_bias_factor(dof) == pytest.approx(factor, abs=5e-5)


def test_expected_luck_allows_for_a_measured_noise_being_low_on_average():
    """Finding 10: a standard deviation from few runs is low on average, so luck was understated
    (by 6% with 5 reruns, 3% with 10, 20% with one pair)."""
    exact = stats.expected_luck(1.0, 100)
    assert stats.expected_luck(1.0, 100, 4) / exact == pytest.approx(1 / 0.9400, abs=1e-3)
    assert stats.expected_luck(1.0, 100, 9) / exact == pytest.approx(1 / 0.9727, abs=1e-3)
    assert stats.expected_luck(1.0, 100, 1) / exact == pytest.approx(1 / 0.7979, abs=1e-3)
    rng = np.random.default_rng(4)
    s = rng.standard_normal((200_000, 5)).std(axis=1, ddof=1)
    assert np.mean(s) == pytest.approx(0.94, abs=0.003)  # the bias itself
    assert np.mean([stats.expected_luck(x, 100, 4) for x in s[:20_000]]) == pytest.approx(exact, rel=0.01)


@pytest.mark.slow
@pytest.mark.parametrize("n", [3, 5, 10])
def test_mean_differs_from_zero_fires_five_percent_of_the_time(n):
    """Finding 11: the 'sets are not equally hard' flag used 2 standard errors for any n and fired on
    two equal sets 18% of the time with 3 runs, 12% with 5, 8% with 10."""
    rng = np.random.default_rng(n)
    x = rng.standard_normal((40_000, n))
    rate = np.mean([stats.mean_differs_from_zero(row) for row in x])
    assert rate == pytest.approx(0.05, abs=0.005)
    se = x.std(axis=1, ddof=1) / np.sqrt(n)
    assert np.mean(np.abs(x.mean(axis=1)) > 2.0 * se) > 0.07  # the old rule
    assert stats.mean_differs_from_zero([0.3, 0.3, 0.3]) and not stats.mean_differs_from_zero([0.0, 0.0])
    assert not stats.mean_differs_from_zero([1.0])
