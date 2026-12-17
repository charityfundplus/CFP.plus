"""Quá trình Hawkes một chiều, nhân mũ.

λ(t) = μ + Σ_{t_i<t} α e^{-β(t - t_i)}
Điều kiện dừng: tỷ số rẽ nhánh n = α/β < 1; cường độ trung bình dài hạn μ/(1-n).
Log-likelihood (đệ quy Ozaki): A_i = e^{-β(t_i-t_{i-1})}(1 + A_{i-1}), A_1 = 0
  ℓ = Σ log(μ + α A_i) - μT - (α/β) Σ (1 - e^{-β(T - t_i)}).
Kiểm định: định lý đổi thang thời gian — Λ(t_i) - Λ(t_{i-1}) ~ Exp(1) i.i.d.
"""

from __future__ import annotations

import numpy as np
from scipy import stats
from scipy.optimize import minimize

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


def check_params(mu, alpha, beta):
    if mu <= 0 or alpha < 0 or beta <= 0 or alpha / beta >= 1:
        raise ModelError("Hawkes cần μ>0, α≥0, β>0, α/β<1")


def simulate(mu, alpha, beta, T, seed=0, max_events=2_000_000) -> np.ndarray:
    """Thuật toán làm mỏng của Ogata."""
    check_params(mu, alpha, beta)
    g = rng(seed)
    t, excite, ev = 0.0, 0.0, []
    while True:
        lam_bar = mu + excite
        w = g.exponential(1 / lam_bar)
        t += w
        if t > T:
            break
        excite *= np.exp(-beta * w)
        if g.random() * lam_bar <= mu + excite:
            ev.append(t)
            excite += alpha
            if len(ev) > max_events:
                raise ModelError("Vượt giới hạn sự kiện an toàn")
    return np.asarray(ev)


def loglik(theta, t, T):
    mu, alpha, beta = theta
    if mu <= 0 or alpha < 0 or beta <= 0:
        return -np.inf
    dt = np.diff(t, prepend=t[0])
    A = np.zeros(len(t))
    for i in range(1, len(t)):
        A[i] = np.exp(-beta * dt[i]) * (1 + A[i - 1])
    return float(np.sum(np.log(mu + alpha * A)) - mu * T - alpha / beta * np.sum(1 - np.exp(-beta * (T - t))))


def fit(t, T) -> dict:
    t = np.asarray(t, float)
    if len(t) < 100:
        raise ModelError("Cần ≥ 100 sự kiện")
    if np.any(np.diff(t) < 0) or t[-1] > T:
        raise ModelError("Thời điểm sự kiện phải tăng dần và ≤ T")
    f = lambda z: -loglik(np.exp(z), t, T)
    rate = len(t) / T
    best = None
    for n0 in (0.2, 0.5, 0.8):
        for b0 in (0.5, 2.0, 8.0):
            z0 = np.log([rate * (1 - n0), n0 * b0, b0])
            r = minimize(f, z0, method="L-BFGS-B")
            if best is None or r.fun < best.fun:
                best = r
    mu, alpha, beta = np.exp(best.x)
    return {"mu": mu, "alpha": alpha, "beta": beta, "branching": alpha / beta, "loglik": -best.fun,
            "converged": bool(best.success)}


def compensator_gaps(t, mu, alpha, beta) -> np.ndarray:
    t = np.asarray(t, float)
    Lam = np.empty(len(t)); S = 0.0; prev = 0.0; cum = 0.0
    for i, ti in enumerate(t):
        d = ti - prev
        cum += mu * d + (alpha / beta) * S * (1 - np.exp(-beta * d))
        S = S * np.exp(-beta * d) + 1.0
        Lam[i] = cum; prev = ti
    return np.diff(Lam, prepend=0.0)


def run(params: dict, seed: int) -> dict:
    mu = float(params.get("mu", 0.5)); alpha = float(params.get("alpha", 0.8)); beta = float(params.get("beta", 1.6))
    T = float(params.get("T", 4000.0))
    check_params(mu, alpha, beta)
    t = simulate(mu, alpha, beta, T, seed)
    p = fit(t, T)
    gaps = compensator_gaps(t, p["mu"], p["alpha"], p["beta"])
    ks = stats.kstest(gaps, "expon")
    checks = {"stationary_branching_lt_1": p["branching"] < 1, "converged": p["converged"],
              "time_rescaling_ks_p_gt_0_01": ks.pvalue > 0.01,
              "mean_rate_consistent": abs(len(t) / T - p["mu"] / (1 - p["branching"])) / (len(t) / T) < 0.15}
    return envelope("hawkes", VERSION, {**params, "seed": seed},
                    {**p, "n_events": len(t), "empirical_rate": len(t) / T, "ks_pvalue": ks.pvalue}, checks)
