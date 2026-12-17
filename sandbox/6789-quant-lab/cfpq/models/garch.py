"""GARCH(1,1) với trung bình hằng.

r_t = μ + ε_t, ε_t = σ_t z_t, z ~ N(0,1)
σ²_t = ω + α ε²_{t-1} + β σ²_{t-1}
Điều kiện: ω > 0, α ≥ 0, β ≥ 0, α + β < 1 (dừng hiệp phương sai). Phương sai dài hạn ω/(1-α-β).
Dự báo h bước: σ²_{T+h} = σ̄² + (α+β)^{h-1}(σ²_{T+1} - σ̄²).
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


def check_params(omega: float, alpha: float, beta: float) -> None:
    if omega <= 0 or alpha < 0 or beta < 0 or alpha + beta >= 1:
        raise ModelError("GARCH(1,1) cần ω>0, α,β≥0, α+β<1")


def simulate(omega, alpha, beta, n, mu=0.0, seed=0, burn=500):
    check_params(omega, alpha, beta)
    g = rng(seed)
    z = g.standard_normal(n + burn)
    s2 = np.empty(n + burn); e = np.empty(n + burn)
    s2[0] = omega / (1 - alpha - beta)
    e[0] = np.sqrt(s2[0]) * z[0]
    for t in range(1, n + burn):
        s2[t] = omega + alpha * e[t - 1] ** 2 + beta * s2[t - 1]
        e[t] = np.sqrt(s2[t]) * z[t]
    return mu + e[burn:], s2[burn:]


def filter_var(r, mu, omega, alpha, beta, s2_0=None):
    e = np.asarray(r, float) - mu
    s2 = np.empty_like(e)
    s2[0] = e.var() if s2_0 is None else s2_0
    for t in range(1, len(e)):
        s2[t] = omega + alpha * e[t - 1] ** 2 + beta * s2[t - 1]
    return s2


def nll(theta, r):
    mu, omega, alpha, beta = theta
    if omega <= 0 or alpha < 0 or beta < 0 or alpha + beta >= 0.99999:
        return 1e10
    s2 = filter_var(r, mu, omega, alpha, beta)
    e = r - mu
    return 0.5 * np.sum(np.log(2 * np.pi) + np.log(s2) + e * e / s2)


def fit(r) -> dict:
    r = np.asarray(r, float)
    if len(r) < 250:
        raise ModelError("Cần ≥ 250 quan sát để ước lượng GARCH ổn định")
    # Chuẩn hoá thang đo: ω thô ~1e-6 làm bộ tối ưu kẹt tại điểm khởi tạo (lỗi đã phát hiện bởi kiểm thử chéo với `arch`).
    scale = 1.0 / r.std()
    y = r * scale
    v = y.var()
    best = None
    for a0, b0 in [(0.05, 0.90), (0.10, 0.80), (0.03, 0.95), (0.15, 0.70)]:
        x0 = [y.mean(), v * (1 - a0 - b0), a0, b0]
        res = minimize(nll, x0, args=(y,), method="SLSQP",
                       bounds=[(None, None), (1e-8, None), (0, 1), (0, 1)],
                       constraints=[{"type": "ineq", "fun": lambda t: 0.99999 - t[2] - t[3]}],
                       options={"maxiter": 1000, "ftol": 1e-10})
        if res.success and (best is None or res.fun < best.fun):
            best = res
    if best is None:
        raise ModelError("GARCH không hội tụ từ mọi điểm khởi tạo")
    mu_y, omega_y, alpha, beta = best.x
    mu, omega = mu_y / scale, omega_y / scale ** 2
    ll = -best.fun + len(r) * np.log(scale)
    return {"mu": mu, "omega": omega, "alpha": alpha, "beta": beta, "loglik": ll,
            "converged": bool(best.success), "persistence": alpha + beta,
            "uncond_var": omega / (1 - alpha - beta)}


def forecast(r, p: dict, h: int) -> np.ndarray:
    s2 = filter_var(r, p["mu"], p["omega"], p["alpha"], p["beta"])
    e_T = r[-1] - p["mu"]
    nxt = p["omega"] + p["alpha"] * e_T ** 2 + p["beta"] * s2[-1]
    pers = p["alpha"] + p["beta"]
    lr = p["omega"] / (1 - pers)
    return lr + pers ** np.arange(h) * (nxt - lr)


def run(params: dict, seed: int) -> dict:
    omega = float(params.get("omega", 2e-6)); alpha = float(params.get("alpha", 0.08))
    beta = float(params.get("beta", 0.90)); n = int(params.get("n", 3000))
    check_params(omega, alpha, beta)
    r, _ = simulate(omega, alpha, beta, n, seed=seed)
    p = fit(r)
    fc = forecast(r, p, int(params.get("h", 10)))
    checks = {"stationary": p["persistence"] < 1, "omega_pos": p["omega"] > 0,
              "converged": p["converged"],
              "recovers_alpha_beta": abs(p["alpha"] - alpha) < 0.04 and abs(p["beta"] - beta) < 0.06,
              "forecast_to_longrun": bool(
                  abs(fc[-1] - p["uncond_var"]) <= abs(fc[0] - p["uncond_var"]) + 1e-18)}
    return envelope("garch", VERSION, {**params, "seed": seed}, {**p, "forecast_var": fc}, checks)
