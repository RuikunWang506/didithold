"""The made-up example in docs/SPEC.md section 3, computed with the spec's formulas (1 Dec 2026).

Run: uv run --no-project --with numpy --with scipy python docs/checks/spec_example.py
"""
import numpy as np
from scipy import integrate, stats
rng = np.random.default_rng(1)
phi, Phi = stats.norm.pdf, stats.norm.cdf
def m(N): return integrate.quad(lambda x: x*N*phi(x)*Phi(x)**(N-1), -12, 12, epsabs=1e-12)[0]
def p_pivot(t, N, nu, n=2_000_000):
    z = rng.standard_normal(n); w = rng.chisquare(nu, n)
    return 1 - np.mean(Phi(z + t*np.sqrt(w/nu))**N)
# made-up example: lower is better; baseline logged 1.0000, best logged 0.9700, N=125 scored tries
base_log, best_log, N = 1.0000, 0.9700, 125
G = base_log - best_log
b = np.array([0.9991, 1.0042, 0.9968, 1.0015, 0.9949])   # baseline reruns (validation)
w = np.array([0.9802, 0.9846, 0.9779, 0.9861, 0.9817])   # winner reruns (validation)
bf = np.array([1.0012, 1.0060, 0.9991, 1.0031, 0.9973])  # same runs, final test
wf = np.array([0.9841, 0.9879, 0.9822, 0.9893, 0.9850])
s = b.std(ddof=1); K = len(b); nu = K-1
print("s_base=%.5f  s_win=%.5f" % (s, w.std(ddof=1)))
print("sigma CI: %.5f..%.5f" % (s*np.sqrt(nu/stats.chi2.ppf(.975,nu)), s*np.sqrt(nu/stats.chi2.ppf(.025,nu))))
print("one-comparison threshold 2.326s=%.5f ; MDE 3.516s=%.5f" % (2.326*s, 3.516*s))
mN = m(N+1); print("m_%d=%.4f expected luck=%.5f  break-even sigma=%.5f" % (N+1, mN, s*mN, G/mN))
print("T=G/s=%.2f  p_pivot=%.4f" % (G/s, p_pivot(G/s, N, nu)))
def welch(x, y):  # gain = mean(y_baseline) - mean(x_winner), lower is better
    d = y.mean() - x.mean(); v1, v2 = x.var(ddof=1)/len(x), y.var(ddof=1)/len(y)
    se = np.sqrt(v1+v2); df = (v1+v2)**2/(v1**2/(len(x)-1)+v2**2/(len(y)-1)); t = stats.t.ppf(.975, df)
    return d, d-t*se, d+t*se, df
for name, x, y in (("replicated (validation)", w, b), ("final test", wf, bf)):
    d, lo, hi, df = welch(x, y); print("%s gain %.4f [%.4f, %.4f] df=%.1f  share %.0f%% [%.0f%%, %.0f%%]" % (name, d, lo, hi, df, 100*d/G, 100*lo/G, 100*hi/G))
# paired val-minus-final difference of gains: per-run pairing is within arm (same model both splits)
dv = (b - bf); dw = (w - wf)   # per-run val minus final, baseline and winner
diff = (b.mean()-w.mean()) - (bf.mean()-wf.mean())
se = np.sqrt(dv.var(ddof=1)/K + dw.var(ddof=1)/K); df = 2*K-2; t = stats.t.ppf(.975, df)
print("val-fit part %.4f [%.4f, %.4f]" % (diff, diff - t*se, diff + t*se))
print("seed luck part %.4f" % (G - (b.mean()-w.mean())))
for n in (10, 30, 100, 126, 300, 1000): print(n, round(m(n), 3), end=" | ")
