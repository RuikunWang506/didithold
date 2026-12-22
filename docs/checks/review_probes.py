"""Probes behind docs/REVIEW.md (independent review of didithold's statistics, 1 Dec 2026).

Run from the repository root:  uv run python docs/checks/review_probes.py .
(needs numpy and scipy; takes a few minutes)

Each part is self-contained and prints the numbers quoted in the review. Parts:
  1  expected_max_normal and luck_p_value against independent calculations
  2  see_step with a measured noise; bias of s; luck_p_value edge cases; power of the confirmable gain;
     coverage of the interval for the noise under other noise shapes
  3  the CPU demo recomputed from its saved reruns
  4  unequal noise across tries; looking again with more reruns; same seeds for both variants
  5  the "cautious lower figure" against planted cases, and a stricter bound
  6  the winner's good-side spread in the CPU demo
This file changes nothing and is not part of the package.
"""
import sys
REPO = sys.argv[1] if len(sys.argv) > 1 else "."

# ============================== part 1 ==============================
print('\n######## part 1')
import sys, math, time
sys.path.insert(0, REPO + "/src")
import numpy as np
from scipy import stats, integrate
from didithold import stats as S

# P1: expected_max_normal for large n against an independent method
def ref_emax(n):
    # E[max] = int_0^inf (1 - F^n) dx - int_-inf^0 F^n dx on a dense grid
    x = np.linspace(-12, 12, 2_400_001)
    Fn = np.exp(n * stats.norm.logcdf(x))
    pos = x >= 0
    return np.trapezoid(1 - Fn[pos], x[pos]) - np.trapezoid(Fn[~pos], x[~pos])
print("P1 expected_max_normal: n, tool, reference, diff")
for n in [2, 10, 100, 1000, 10**4, 10**5, 10**6, 10**7, 10**9]:
    try:
        a = S.expected_max_normal(n)
    except Exception as e:
        a = float("nan"); print("  error", n, e)
    b = ref_emax(n)
    print(f"  {n:>10} {a:9.5f} {b:9.5f} {a-b:+.2e}")

# P2: luck_p_value against Monte Carlo, small dof and large N
rng = np.random.default_rng(1)
def mc_p(t, N, dof, reps=400_000):
    # T = (max(e1..eN) - e0)/s ; max of N normals sampled via inverse cdf of U^(1/N)
    u = rng.random(reps)
    mx = stats.norm.ppf(u ** (1.0 / N))
    e0 = rng.standard_normal(reps)
    G = np.maximum(mx - e0, 0)
    if dof is None:
        s = 1.0
    else:
        s = np.sqrt(rng.chisquare(dof, reps) / dof)
    return np.mean(G / s >= t)
print("P2 luck_p_value vs Monte Carlo (t, N, dof): tool, mc")
for (t, N, dof) in [(3.0, 100, None), (4.0, 100, 4), (4.0, 100, 2), (6.0, 100, 1), (20.0, 100, 1), (5.0, 1000, 9), (5.5, 100000, 9), (3.0, 5, 2), (8.0, 1000, 2)]:
    a = S.luck_p_value(t, 1.0, N, dof=dof)
    b = mc_p(t, N, dof)
    print(f"  t={t:<5} N={N:<7} dof={str(dof):<5} tool={a:.4f} mc={b:.4f}")

# ============================== part 2 ==============================
print('\n######## part 2')
import sys, json, math
sys.path.insert(0, REPO + "/src")
import numpy as np
from scipy import stats as sps
from didithold import stats as S
rng = np.random.default_rng(20261201)
z95 = sps.norm.ppf(0.95)

print("== A. see_step: chance that two runs of the SAME code differ by more than see_step (nominal 5%)")
print("   K   exact(t)  simulated   t-based multiplier (vs 2.326)   find_step power (nominal 80%)")
for K in (3, 5, 10, 20, 100):
    exact = sps.t.sf(z95, K - 1)
    x = rng.standard_normal((400_000, K)); s = x.std(1, ddof=1)
    d = rng.standard_normal(400_000) - rng.standard_normal(400_000)
    sim = np.mean(d > z95 * math.sqrt(2) * s)
    # power of a single comparison at a true step equal to find_step(sigma_true)... but find_step uses s:
    # P(d + step > see_step(s)) with step = 3.516*sigma (true)
    step = (z95 + sps.norm.ppf(0.8)) * math.sqrt(2)
    pw = np.mean(d + step > z95 * math.sqrt(2) * s)
    print(f"  {K:3d}  {exact:7.4f}  {sim:9.4f}   {sps.t.ppf(0.95, K-1)*math.sqrt(2):6.3f}                         {pw:6.3f}")

print("== A2. dof = 1 (published-log audit): see_step multiplier with t quantile:", sps.t.ppf(0.95, 1) * math.sqrt(2), "x s  (tool uses 2.326)")
print("   chance two identical-code runs differ by > 2.326 s when s has 1 dof:", sps.t.sf(z95, 1))

print("== B. E[s]/sigma (bias of the noise value used for 'expected luck')")
for K in (2, 3, 5, 10, 20):
    v = K - 1
    c4 = math.sqrt(2 / v) * math.gamma(K / 2) / math.gamma(v / 2)
    print(f"   K={K:2d} c4={c4:.4f}")

print("== C. luck_p_value, measured noise, N=1: must equal Student t tail P(T_v > t/sqrt2)")
for v in (1, 2, 4, 9):
    for t in (1.0, 3.0, 10.0, 100.0):
        a = S.luck_p_value(t, 1.0, 1, dof=v); b = sps.t.sf(t / math.sqrt(2), v)
        print(f"   v={v} t={t:6.1f} tool={a:.6f} exact={b:.6f} diff={a-b:+.1e}")

print("== C2. extreme inputs")
for args in [(1e-9, 1.0, 100, 4), (1e6, 1.0, 100, 1), (5.0, 1.0, 10**6, 9), (5.0, 1.0, 10**7, None), (0.5, 1.0, 3, 1), (3.0, 1e-12, 50, 4), (3e-12, 1e-12, 50, 4)]:
    try:
        print("  ", args, "->", S.luck_p_value(args[0], args[1], args[2], dof=args[3]))
    except Exception as e:
        print("  ", args, "-> ERROR", type(e).__name__, e)

print("== C3. monotone in t and in dof? random property check")
bad = 0
for _ in range(300):
    N = int(rng.integers(1, 5000)); v = int(rng.integers(1, 30)); t = float(rng.uniform(0.1, 30))
    p1 = S.luck_p_value(t, 1.0, N, dof=v); p2 = S.luck_p_value(t * 1.1, 1.0, N, dof=v); p3 = S.luck_p_value(t, 1.0, N, dof=v + 5)
    if not (0 <= p1 <= 1) or p2 > p1 + 1e-9: bad += 1
print("   violations:", bad)

print("== D. smallest_confirmable_gain: actual Welch power at that gain (nominal 0.80)")
for K in (2, 3, 5, 10):
    try:
        g = S.smallest_confirmable_gain(1.0, K)
    except Exception as e:
        print("   K", K, "ERROR", e); continue
    w = g + rng.standard_normal((200_000, K)); b = rng.standard_normal((200_000, K))
    vw, vb = w.var(1, ddof=1) / K, b.var(1, ddof=1) / K
    se = np.sqrt(vw + vb); dof = (vw + vb) ** 2 / (vw**2 / (K - 1) + vb**2 / (K - 1))
    pw = np.mean((w.mean(1) - b.mean(1)) / se > sps.t.ppf(0.95, dof))
    # winner 3x noisier, pooled sd as the report computes it
    print(f"   K={K:2d} gain={g:.3f} sigma  power (equal noise)={pw:.3f}")
for K in (5, 10):
    sw, sb = 3.0, 1.0
    pooled = math.sqrt((sw**2 + sb**2) / 2)
    g = S.smallest_confirmable_gain(pooled, K)
    w = g + sw * rng.standard_normal((200_000, K)); b = sb * rng.standard_normal((200_000, K))
    vw, vb = w.var(1, ddof=1) / K, b.var(1, ddof=1) / K
    se = np.sqrt(vw + vb); dof = (vw + vb) ** 2 / (vw**2 / (K - 1) + vb**2 / (K - 1))
    print(f"   K={K:2d} winner 3x noisier: power at the printed figure = {np.mean((w.mean(1) - b.mean(1)) / se > sps.t.ppf(0.95, dof)):.3f}")

print("== E. coverage of the 95% interval for the noise (chi-square), by noise shape")
def draw(kind, size):
    if kind == "normal": return rng.standard_normal(size)
    if kind == "t3": return rng.standard_t(3, size) / math.sqrt(3)
    if kind == "t5": return rng.standard_t(5, size) / math.sqrt(5 / 3)
    if kind == "lognormal":
        x = rng.lognormal(0, 1, size); return (x - math.exp(0.5)) / math.sqrt((math.e - 1) * math.e)
    if kind == "1-in-10 bad (10 sd)":
        x = rng.standard_normal(size) - 10 * (rng.random(size) < 0.1)
        return x / math.sqrt(1 + 100 * 0.1 * 0.9)
    if kind == "uniform": return rng.uniform(-math.sqrt(3), math.sqrt(3), size)
for kind in ("normal", "t5", "t3", "lognormal", "1-in-10 bad (10 sd)", "uniform"):
    row = []
    for K in (5, 10, 30):
        x = draw(kind, (100_000, K)); s2 = x.var(1, ddof=1)
        lo = np.sqrt((K - 1) * s2 / sps.chi2.ppf(0.975, K - 1)); hi = np.sqrt((K - 1) * s2 / sps.chi2.ppf(0.025, K - 1))
        row.append(np.mean((lo <= 1) & (1 <= hi)))
    print(f"   {kind:22s} K=5 {row[0]:.3f}  K=10 {row[1]:.3f}  K=30 {row[2]:.3f}")

# ============================== part 3 ==============================
print('\n######## part 3')
import sys, json, math, csv
sys.path.insert(0, REPO + "/src")
import numpy as np
from scipy import stats as sps
from didithold import stats as S
rng = np.random.default_rng(7)
D = REPO + "/docs/demo/cpu_loop/"
runs = [json.loads(l) for l in open(D + "runs_100_reruns.jsonl")]
b = {r["seed"]: r["score"] for r in runs if r["role"] == "baseline"}
w = {r["seed"]: r["score"] for r in runs if r["role"] == "winner"}
seeds = sorted(set(b) & set(w))
B = np.array([b[s] for s in seeds]); W = np.array([w[s] for s in seeds])
print("== CPU demo, 100 reruns (lower is better). seeds", seeds[0], "to", seeds[-1], "n =", len(seeds), "batches:", sorted({r['batch'] for r in runs}))
print("   baseline mean %.6f sd %.6f | winner mean %.6f sd %.6f median %.6f" % (B.mean(), B.std(ddof=1), W.mean(), W.std(ddof=1), np.median(W)))
gain = B.mean() - W.mean()
t = sps.ttest_ind(-W, -B, equal_var=False)
ci = t.confidence_interval(0.95)
print("   Welch gain %.6f  95%% CI %.6f to %.6f  (report: 0.059664, 0.046229 to 0.073099)" % (gain, ci.low, ci.high))
d = B - W
pt = sps.ttest_1samp(d, 0); pci = pt.confidence_interval(0.95)
print("   paired by seed: gain %.6f 95%% CI %.6f to %.6f" % (d.mean(), pci.low, pci.high))
print("   correlation of baseline and winner scores across the same seeds: pearson %.3f (p=%.2f), spearman %.3f (p=%.2f)" % (*sps.pearsonr(B, W), *sps.spearmanr(B, W)))
bs = np.array([rng.choice(B, 100).mean() - rng.choice(W, 100).mean() for _ in range(20000)])
print("   bootstrap 95%% CI %.6f to %.6f" % tuple(np.percentile(bs, [2.5, 97.5])))
# shape of the winner
srt = np.sort(W)
print("   winner sorted: best %.4f  q25 %.4f median %.4f q75 %.4f worst %.4f" % (srt[0], srt[24], np.median(W), srt[74], srt[-1]))
thr = np.median(W) + 3 * 1.4826 * np.median(np.abs(W - np.median(W)))
good = W[W <= thr]
print("   'good' winner runs (within 3 robust sd of the median): n=%d mean %.6f sd %.6f ; bad runs: %d" % (len(good), good.mean(), good.std(ddof=1), (W > thr).sum()))
G, logged_w, logged_b = 0.092398, 0.063262, 0.155660
print("   logged winner 0.063262: rank among the 100 winner reruns (1 = best):", 1 + (W < logged_w).sum(), " ; z within good cluster: %.2f" % ((good.mean() - logged_w) / good.std(ddof=1)))
print("   logged baseline 0.155660: z vs baseline reruns: %.2f (positive = logged run better than average)" % ((B.mean() - logged_b) / B.std(ddof=1)))
print("   normality of baseline reruns: Shapiro p=%.3f skew %.2f excess kurtosis %.2f" % (sps.shapiro(B).pvalue, sps.skew(B), sps.kurtosis(B)))
m = S.expected_max_normal(101)
print("   cautious lower figure from baseline noise: %.4f ; with winner's sd: %.4f ; replicated gain %.4f (CI upper %.4f)" % (G - B.std(ddof=1) * m, G - W.std(ddof=1) * m, gain, ci.high))
print("   luck p with baseline noise: %.2e ; with the winner's sd as the noise: %.3f ; with good-cluster sd: %.2e" % (S.luck_p_value(G, B.std(ddof=1), 100, dof=99), S.luck_p_value(G, W.std(ddof=1), 100, dof=99), S.luck_p_value(G, good.std(ddof=1), 100, dof=len(good) - 1)))
# coverage table in replicate.md
print("   K-subsample 95% Welch interval contains the 100-rerun gain:")
for K in (5, 10, 20, 30):
    hit = 0; reps = 20000
    for _ in range(reps):
        i = rng.choice(100, K, replace=False); j = rng.choice(100, K, replace=False)
        c = sps.ttest_ind(-W[i], -B[j], equal_var=False).confidence_interval(0.95)
        hit += c.low <= gain <= c.high
    print("     K=%d: %.0f%%" % (K, 100 * hit / reps))
# the 5-rerun file
r5 = [json.loads(l) for l in open(D + "runs_5_reruns.jsonl")]
b5 = np.array([r["score"] for r in r5 if r["role"] == "baseline"]); w5 = np.array([r["score"] for r in r5 if r["role"] == "winner"])
c5 = sps.ttest_ind(-w5, -b5, equal_var=False).confidence_interval(0.95)
print("   5 reruns: gain %.6f CI %.6f to %.6f (report 0.086015, 0.076760 to 0.095270); seeds" % (b5.mean() - w5.mean(), c5.low, c5.high), sorted({r['seed'] for r in r5}))
# kept steps with t-based see_step
rows = list(csv.DictReader(open(D + "results.tsv"), delimiter="\t"))
def counts(see):
    best = -float(rows[0]["val_loss"]); ks = kt = ds = dt = 0; small_sum = big_sum = 0.0
    for r in rows[1:]:
        if r["status"] == "crash": continue
        v = -float(r["val_loss"])
        if r["status"] == "keep":
            kt += 1; step = v - best
            if step < see: ks += 1; small_sum += step
            else: big_sum += step
            best = max(best, v)
        elif r["status"] == "discard":
            dt += 1; ds += (best - v) < see
    return ks, kt, ds, dt, small_sum, big_sum
for label, s, dof in (("5 reruns", b5.std(ddof=1), 4), ("100 reruns", B.std(ddof=1), 99)):
    z = counts(sps.norm.ppf(0.95) * math.sqrt(2) * s); tt = counts(sps.t.ppf(0.95, dof) * math.sqrt(2) * s)
    print(f"   step counts, {label}: normal quantile {z[0]}/{z[1]} kept inside noise (sum {z[4]:.4f}), {z[2]}/{z[3]} discards ; t quantile {tt[0]}/{tt[1]}, {tt[2]}/{tt[3]}")

# ============================== part 4 ==============================
print('\n######## part 4')
import sys, math
sys.path.insert(0, REPO + "/src")
import numpy as np
from scipy import stats as sps
from didithold import stats as S
rng = np.random.default_rng(99)
N, K, LOOPS = 100, 10, 3000
m = S.expected_max_normal(N + 1)

def luck_run(sd_tries, label):
    """Nothing truly helps. Try i has noise sd_tries[i] (baseline noise = 1, measured from K baseline reruns)."""
    e0 = rng.standard_normal(LOOPS)
    e = rng.standard_normal((LOOPS, N)) * sd_tries(LOOPS)
    G = np.maximum(e.max(1) - e0, 0)
    s = rng.standard_normal((LOOPS, K)).std(1, ddof=1)
    p = np.array([S.luck_p_value(g, sd, N, dof=K - 1) if g > 0 else 1.0 for g, sd in zip(G, s)])
    low = np.maximum(0, G - s * m)
    print(f"   {label:46s} 'larger than luck' {100*np.mean(p<0.05):5.1f}%   lower figure > 0 in {100*np.mean(low>0):5.1f}% of loops, mean {low.mean():.2f} sd units (true gain is 0)")

print("== F. Luck benchmark when tries are not all as noisy as the baseline (N=100, K=10, nothing helps)")
luck_run(lambda L: np.ones((L, N)), "all tries as noisy as the baseline")
luck_run(lambda L: np.where(rng.random((L, N)) < 0.1, 2.0, 1.0), "1 try in 10 twice as noisy")
luck_run(lambda L: np.where(rng.random((L, N)) < 0.1, 3.0, 1.0), "1 try in 10 three times as noisy")
luck_run(lambda L: np.exp(0.3 * rng.standard_normal((L, N))), "noise varies by try (lognormal, 0.3)")
luck_run(lambda L: np.exp(0.5 * rng.standard_normal((L, N))), "noise varies by try (lognormal, 0.5)")
luck_run(lambda L: np.full((L, N), 0.7), "all tries quieter than the baseline (0.7)")

print("== G. Looking again with more reruns (same seeds first), stopping at the first 'holds'. Nothing truly differs.")
SETS = 40000
x = rng.standard_normal((SETS, 40)); y = rng.standard_normal((SETS, 40))
def holds(k):
    w, b = x[:, :k], y[:, :k]
    vw, vb = w.var(1, ddof=1) / k, b.var(1, ddof=1) / k
    se = np.sqrt(vw + vb); dof = (vw + vb) ** 2 / (vw**2 / (k - 1) + vb**2 / (k - 1))
    return (w.mean(1) - b.mean(1)) / se > sps.t.ppf(0.95, dof)
for plan in ((10,), (5, 10), (5, 10, 20), (5, 10, 20, 40), (3, 5, 10, 20, 40)):
    any_ = np.zeros(SETS, bool)
    for k in plan: any_ |= holds(k)
    print(f"   looks at K = {plan}: 'holds' at some look in {100*any_.mean():.1f}% of sets")
# fresh batches (new seeds each time, e.g. nondeterministic code)
for looks in (2, 3, 5):
    print(f"   {looks} separate batches of 10 with new noise each: {100*(1-0.95**looks):.1f}% (1 - 0.95^{looks}; the single-look rate measured above is the base)")

print("== H. Same seeds for both variants: Welch (as the tool does) against a paired analysis, K = 10")
for rho in (-0.3, 0.0, 0.3, 0.6, 0.9):
    for true in (0.0, 1.0):
        c = rng.standard_normal((SETS, 10))
        w = true + math.sqrt(abs(rho)) * c * (1 if rho >= 0 else -1) + math.sqrt(1 - abs(rho)) * rng.standard_normal((SETS, 10))
        b = math.sqrt(abs(rho)) * c + math.sqrt(1 - abs(rho)) * rng.standard_normal((SETS, 10))
        k = 10
        vw, vb = w.var(1, ddof=1) / k, b.var(1, ddof=1) / k
        se = np.sqrt(vw + vb); dof = (vw + vb) ** 2 / (vw**2 / (k - 1) + vb**2 / (k - 1))
        welch = np.mean((w.mean(1) - b.mean(1)) / se > sps.t.ppf(0.95, dof))
        d = w - b
        paired = np.mean(d.mean(1) / (d.std(1, ddof=1) / math.sqrt(k)) > sps.t.ppf(0.95, k - 1))
        print(f"   correlation {rho:+.1f}, true gain {true:.0f} sd: 'holds' with Welch {100*welch:5.1f}%, paired {100*paired:5.1f}%")

print("== I. 'sets_differ' flag (|mean gap| > 2 standard errors) when the two sets are equally hard")
for n in (3, 5, 10, 20):
    print(f"   n={n:2d}: flagged {100*2*sps.t.sf(2.0, n-1):.1f}% of the time")

# ============================== part 5 ==============================
print('\n######## part 5')
import sys, math
sys.path.insert(0, REPO + "/src")
import numpy as np
from scipy import optimize
from didithold import stats as S
rng = np.random.default_rng(5)
print("published-log audit: p =", S.luck_p_value(0.028214, 0.000491, 124, dof=1), " known-noise p =", S.luck_p_value(0.028214, 0.000491, 124))
print("  break-even noise", S.break_even_noise(0.028214, 124), " expected luck", S.expected_luck(0.000491, 124))
N, K = 100, 10
m = S.expected_max_normal(N + 1)
tstar = optimize.brentq(lambda t: S.luck_p_value(t, 1.0, N, dof=K - 1) - 0.05, 0.5, 60)
print(f"N={N}, K={K}: m(N+1) = {m:.3f}; 5% point of (largest - baseline)/s = {tstar:.3f}")
sims = 40000
cases = {"nothing helps": np.zeros(N + 1), "one try +3 sd": np.r_[0.0, 3.0, np.zeros(N - 1)], "ramp to 5 sd": np.r_[0.0, np.linspace(0, 5, N)], "one try +8 sd": np.r_[0.0, 8.0, np.zeros(N - 1)]}
print("case: share of loops where the winner's TRUE gain is below the printed figure (a lower figure should rarely be above the truth)")
for name, q in cases.items():
    sc = q + rng.standard_normal((sims, N + 1)); wi = sc.argmax(1)
    G = sc[np.arange(sims), wi] - sc[:, 0]; true = q[wi] - q[0]
    s = rng.standard_normal((sims, K)).std(1, ddof=1)
    cur = np.maximum(0, G - s * m); new = np.maximum(0, G - s * tstar)
    print(f"   {name:15s} tool's figure above the truth: {100*np.mean(cur > true + 1e-12):5.1f}% (mean figure {cur.mean():.2f}, mean truth {true.mean():.2f}) | G - s*{tstar:.2f}: {100*np.mean(new > true + 1e-12):4.1f}% (mean {new.mean():.2f})")

# ============================== part 6 ==============================
print('\n######## part 6')
import json, math
import numpy as np
from didithold import stats as S
runs = [json.loads(l) for l in open(REPO + "/docs/demo/cpu_loop/runs_100_reruns.jsonl")]
B = np.array([r["score"] for r in runs if r["role"] == "baseline"]); W = np.array([r["score"] for r in runs if r["role"] == "winner"])
G = 0.092398
def good_side_sd(x):  # lower is better: spread of the runs better than the median, about the median
    med = np.median(x); g = x[x < med]
    return math.sqrt(np.mean((med - g) ** 2))
for name, x in (("baseline", B), ("winner", W)):
    print(f"   {name}: sd {x.std(ddof=1):.5f}  good-side spread {good_side_sd(x):.5f}")
s = good_side_sd(W)
print(f"   with the winner's good-side spread as the noise: luck {S.expected_luck(s, 100):.4f}, p = {S.luck_p_value(G, s, 100, dof=49):.2e}, claim minus average luck {G - S.expected_luck(s, 100):.4f}")
