"""Numerical checks behind docs/SPEC.md sections 7 and 8 (written 1 Dec 2026).

Run: uv run --no-project --with numpy --with scipy python docs/checks/spec_formulas.py
These become proper tests in phase 2.
"""
import numpy as np
from scipy import integrate, stats
rng = np.random.default_rng(0)
phi, Phi = stats.norm.pdf, stats.norm.cdf

def m(N):  # expected max of N iid N(0,1)
    f = lambda x: x * N * phi(x) * Phi(x) ** (N - 1)
    return integrate.quad(f, -12, 12, epsabs=1e-12)[0]
print("m_N:", {N: round(m(N), 4) for N in (2, 3, 10, 100, 101, 1000)})
print("1/sqrt(pi)=%.4f 3/(2sqrt(pi))=%.4f" % (1/np.sqrt(np.pi), 1.5/np.sqrt(np.pi)))
# Blom and Bailey-LdP approximations
g = 0.5772156649
for N in (10, 100, 1000):
    blom = stats.norm.ppf((N - 0.375) / (N + 0.25))
    blp = (1 - g) * stats.norm.ppf(1 - 1 / N) + g * stats.norm.ppf(1 - 1 / (N * np.e))
    print(N, "blom %.4f  bailey-ldp %.4f" % (blom, blp))

def p_known(gs, N):  # P(M_N - Z0 >= g)
    return 1 - integrate.quad(lambda z: phi(z) * Phi(z + gs) ** N, -12, 12)[0]
def p_pivot(t, N, nu, n=400_000):
    z = rng.standard_normal(n); w = rng.chisquare(nu, n)
    return 1 - np.mean(Phi(z + t * np.sqrt(w / nu)) ** N)
# Monte Carlo check of p_known
N = 100; sims = 200_000
e = rng.standard_normal((sims, N + 1)); G = e.max(1) - e[:, 0]
for gs in (2.0, 3.0, 4.0):
    print("g=%.1f formula %.4f  MC %.4f" % (gs, p_known(gs, N), np.mean(G >= gs)))
print("E[G] null MC %.4f vs m_{N+1} %.4f" % (G.mean(), m(N + 1)))
# critical values: gain needed (in sd units) for p=0.05, sigma known
from scipy.optimize import brentq
for N in (10, 100, 1000):
    print("N=%d crit g (p=.05, sigma known) %.3f" % (N, brentq(lambda x: p_known(x, N) - 0.05, 0, 10)))
# false-positive rate of pivotal test with K=5 reruns
K = 5; nu = K - 1; N = 100; sims = 4000
e = rng.standard_normal((sims, N + 1)); G = e.max(1) - e[:, 0]
s = rng.standard_normal((sims, K)).std(1, ddof=1)
T = G / s
# critical value of T at 5% by big simulation
big = 400_000
eb = rng.standard_normal((big, N + 1)); Gb = eb.max(1) - eb[:, 0]; sb = rng.standard_normal((big, K)).std(1, ddof=1)
crit = np.quantile(Gb / sb, 0.95)
print("pivot crit T (N=100,K=5) %.3f ; p_pivot(crit) %.4f ; FPR on fresh sims %.4f" % (crit, p_pivot(crit, N, nu), np.mean(T >= crit)))
# naive plug-in (treat s as sigma) FPR
gcrit = brentq(lambda x: p_known(x, N) - 0.05, 0, 10)
print("naive plug-in FPR (K=5) %.4f" % np.mean(T >= gcrit))
# chi-square CI factors for sigma, K=5 and K=10
for K in (3, 5, 10):
    nu = K - 1
    print("K=%d sigma CI factors %.2f..%.2f" % (K, np.sqrt(nu / stats.chi2.ppf(.975, nu)), np.sqrt(nu / stats.chi2.ppf(.025, nu))))
# conservative bound: planted effects; E[q_w - q_0] >= E[G] - m_{N+1}
N = 100; sims = 100_000
for label, q in (("null", np.zeros(N + 1)), ("one +3sd", np.r_[0, 3, np.zeros(N - 1)]), ("ramp to 5sd", np.r_[0, np.linspace(0, 5, N)])):
    sc = q + rng.standard_normal((sims, N + 1)); w = sc.argmax(1)
    G = sc[np.arange(sims), w] - sc[:, 0]; true = q[w] - q[0]
    print("%-12s E[G]=%.3f E[true]=%.3f bias=%.3f  E[G]-m=%.3f" % (label, G.mean(), true.mean(), (G - true).mean(), G.mean() - m(N + 1)))
print("z thresholds: 1.645*sqrt2=%.3f  (1.645+0.842)*sqrt2=%.3f" % (1.6449 * 2 ** .5, (1.6449 + 0.8416) * 2 ** .5))
