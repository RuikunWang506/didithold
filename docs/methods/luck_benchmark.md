# Method note: the luck benchmark

Code: `didithold.stats.expected_max_normal`, `expected_luck`, `break_even_noise`, `luck_p_value`.
Tests: `tests/test_stats.py`. Spec: section 8a.

## What it is

A keep-if-better loop ends on the best of N + 1 logged scores (the baseline and N tries). Each logged score is the
variant's true quality plus the noise of one run. Even if no try truly helped, the best of many noisy scores beats the
baseline's score. The luck benchmark says how large that purely lucky "gain" is expected to be, and how surprising the
claimed gain is against it.

## Formulas

Scores are turned so that larger is better. Model: `score_i = q_i + e_i`, with `e_i` independent, normal, mean 0,
standard deviation `sigma`. Try 0 is the baseline. The claimed gain is `G = max(score_0..score_N) - score_0`.

**Expected largest of n standard normal draws.** The largest of n independent draws with density `f` and distribution
function `F` has density `n f(x) F(x)^(n-1)`. So

    m(n) = integral of x * n * phi(x) * Phi(x)^(n-1) dx

computed by numerical integration. Values: m(2) = 1/sqrt(pi) = 0.5642, m(3) = 3/(2 sqrt(pi)) = 0.8463,
m(10) = 1.5388, m(100) = 2.5076, m(1000) = 3.2414.

**Expected luck.** If all `q_i` are equal, `G = max(e_0..e_N) - e_0`, and since `e_0` has mean 0:

    E[G] = sigma * m(N + 1)

**A measured noise is low on average.** The sample standard deviation `s` from K runs has mean `c * sigma` with
`c = sqrt(2/v) * Gamma(K/2) / Gamma(v/2)`, `v = K - 1`: 0.940 for 5 runs, 0.973 for 10, 0.798 for one pair. Expected
luck is therefore computed from `s / c` (review finding 10; before 2 Dec 2026 it was understated by 6%, 3% and 20%
in those cases).

**Break-even noise.** `sigma* = G / m(N + 1)`: the run noise at which luck alone gives the claimed gain on average.
It needs no noise measurement.

**How surprising the claim is, noise known.** For G > 0, with `g = G / sigma`:

    p = P(max(e_1..e_N) - e_0 >= g) = 1 - integral of phi(z) * Phi(z + g)^N dz

(condition on the baseline's noise `z`; each of the N tries must then fall below `z + g`).

**Noise measured from K reruns.** Let `s` be the sample standard deviation of K reruns, with `v = K - 1` degrees of
freedom. Then `s / sigma` is distributed as `sqrt(W / v)` with `W` chi-square on `v` degrees of freedom, independent of
the loop's own runs. The test statistic is `t = G / s`, and under "no try helped"

    p = 1 - E[ Phi(Z + t * sqrt(W / v))^N ]        Z standard normal, W chi-square(v)

The inner integral uses the trapezoid rule on a grid of 601 points over [-9, 9]; the outer one uses 160-point
Gauss-Legendre quadrature in `log(s / sigma)`.

**A lower bound without reruns of the winner.** Let `t*` be the value at which the p-value above equals 0.05
(`luck_critical_ratio`). Then

    lower bound = G - s * t*

Under the model the winner's true gain is below this with probability at most 5%, whatever the true qualities of
the tries, because the winner's noise is never more than the largest of the noise draws. It is above zero exactly
when the claim is "larger than luck", so the two cannot disagree. It is not clamped at zero: a winner can be truly
worse than the baseline. Values of `t*`:

| Tries | noise from 5 reruns | 10 reruns | 20 reruns | noise known |
|---|---|---|---|---|
| 20 | 5.76 | 4.49 | 4.07 | 3.74 |
| 100 | 6.99 | 5.31 | 4.75 | 4.31 |
| 1000 | 8.52 | 6.33 | 5.59 | 4.99 |

The report shows this bound only when the winner has not been rerun. Once it has, the rerun's own bound needs
neither of the two assumptions below and is the one to read.

**What this replaced (2 Dec 2026).** The tool used to print `max(0, G - s * m(N + 1))` as a "cautious lower figure".
The statement behind it is true on average over many loops. In a single loop it was above the winner's true gain
51% of the time when nothing helped and 24% to 35% in ordinary planted cases, and the clamp at zero broke even the
average (independent review, `docs/REVIEW.md` finding 3). `E[true gain] >= E[G] - sigma * m(N + 1)` remains a correct
statement about averages and is still tested as one.

## Assumptions, and what happens when they fail

| Assumption | If it fails |
|---|---|
| Noise is normal | **The benchmark breaks.** Measured over 100 tries with nothing truly helping (`docs/checks/reruns_default.py`): 5% false alarms with normal noise; 19% to 33% with heavy tails (Student's t, 3 degrees of freedom); 49% to 67% with noise skewed towards good scores. More reruns do not fix it. |
| Noise is independent from try to try | With a fixed seed, near-identical variants share noise, so N tries act like fewer. The benchmark then overstates luck, which errs against the claim. |
| **Every try has the same noise as the baseline** | **The benchmark breaks, in the direction that hides luck.** A loop that keeps the best single run picks noisy settings. Nothing truly helping, 100 tries, 10 baseline reruns: called "larger than luck" 4.6% of the time when all tries are as noisy as the baseline; 14.9% when 1 try in 10 is twice as noisy; 39.6% when 1 in 10 is three times as noisy; 12.3% and 31.3% when noise varies by try (lognormal, 0.3 and 0.5); 1.5% when all tries are quieter (0.7 times). From the independent review, finding 2; `tests/test_stats.py` checks four of these. |
| N counts every try | Unlogged tries make the true luck larger. |

**What the tool does about unequal noise.** Once the winner has reruns, the benchmark uses the larger of two noise
values and prints both: the baseline's standard deviation, and the winner's spread on its good side (the runs better
than its median, about the median). Bad runs make no good luck, so the good side is the fair measure; for normal noise
it equals the standard deviation. Without reruns of the winner only the baseline's noise is known, and the report
says the figure assumes "normal noise, the same for every try".

Because of the first two rows, **the benchmark alone never gives the verdict `holds`**. It is safe in one direction: a
claim inside normal luck is inside heavier-tailed luck too. A claim outside it is reported as "larger than luck under
normal noise; rerun to confirm".

## Where the formulas were checked

- The density of the largest of n draws: MathWorld, "Order Statistic", equation 6 (the general order-statistic
  density, with r = N), and Wikipedia, "Order statistic", which gives the distribution function of the largest as
  `F(x)^n`. Read on 1 Dec 2026.
- m(2) and m(3): closed forms, checked against the integral to 1e-9 in the tests. The table values for n = 10, 100,
  1000 are from this project's own integration and agree with simulation; a published table (Tippett 1925) was **not**
  consulted.
- The p-value formulas were derived here. They are checked against simulation in the tests (to within 0.004), and
  the rate test confirms 5% false alarms for N = 10, 100, 1000 and K = 3, 5, 10.
- The same idea for Sharpe ratios is Bailey and López de Prado (2014), "The Deflated Sharpe Ratio". Its closed-form
  approximation `(1 - gamma) Phi^-1(1 - 1/N) + gamma Phi^-1(1 - 1/(N e))` gives 1.575, 2.531, 3.255 for N = 10, 100,
  1000, against the exact 1.539, 2.508, 3.241. That formula is quoted from a secondary source; the paper's PDF could
  not be read as text. This project uses the exact integral and does not rely on it.
- General theory of inference after picking a winner: Andrews, Kitagawa and McCloskey (2024), "Inference on
  Winners". Cited from memory; not read for this note and not relied on.
