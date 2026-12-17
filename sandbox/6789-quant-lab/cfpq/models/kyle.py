"""Mô hình Kyle (1985) một kỳ — cân bằng tuyến tính.

v ~ N(p0, Σ0), nhà giao dịch nội gián đặt x = β(v - p0), nhiễu u ~ N(0, σu²), dòng lệnh y = x + u.
Nhà tạo lập định giá hiệu quả p = p0 + λ y. Cân bằng: β = σu/√Σ0, λ = √Σ0/(2σu).
Lợi nhuận kỳ vọng nội gián = √Σ0·σu/2; phương sai hậu nghiệm Σ1 = Σ0/2 (một nửa thông tin vào giá).
Điều kiện: Σ0 > 0, σu > 0. Kiểm chứng mô phỏng: hồi quy p trên y cho λ; E[v - p | y] = 0.
"""

from __future__ import annotations

import numpy as np

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


def equilibrium(sigma0_sq: float, sigma_u: float) -> dict:
    if sigma0_sq <= 0 or sigma_u <= 0:
        raise ModelError("Kyle cần Σ0 > 0 và σu > 0")
    s0 = np.sqrt(sigma0_sq)
    return {"beta": sigma_u / s0, "lambda": s0 / (2 * sigma_u), "insider_profit": s0 * sigma_u / 2,
            "posterior_var": sigma0_sq / 2}


def simulate(p0, sigma0_sq, sigma_u, n, seed=0) -> dict:
    eq = equilibrium(sigma0_sq, sigma_u)
    g = rng(seed)
    v = p0 + np.sqrt(sigma0_sq) * g.standard_normal(n)
    u = sigma_u * g.standard_normal(n)
    x = eq["beta"] * (v - p0)
    y = x + u
    p = p0 + eq["lambda"] * y
    return {"v": v, "u": u, "x": x, "y": y, "p": p, "eq": eq}


def best_response_profit(beta_dev, lam, sigma0_sq, sigma_u, p0=0.0, n=200_000, seed=0) -> float:
    """Lợi nhuận kỳ vọng của nội gián khi lệch β (giữ λ cố định): E[(v-p)x] = β Σ0 (1 - λβ)."""
    return beta_dev * sigma0_sq * (1 - lam * beta_dev)


def run(params: dict, seed: int) -> dict:
    p0 = float(params.get("p0", 100.0)); s0 = float(params.get("sigma0_sq", 4.0))
    su = float(params.get("sigma_u", 10.0)); n = int(params.get("n", 200_000))
    sim = simulate(p0, s0, su, n, seed)
    eq = sim["eq"]
    y, p, v, x = sim["y"], sim["p"], sim["v"], sim["x"]
    lam_hat = float(np.cov(p, y)[0, 1] / y.var(ddof=1))
    # λ hiệu quả: hồi quy v trên y
    lam_eff = float(np.cov(v, y)[0, 1] / y.var(ddof=1))
    profit = float(np.mean((v - p) * x))
    post_var = float(np.var(v - p))
    se_profit = float(np.std((v - p) * x) / np.sqrt(n))
    b = eq["beta"]; lam = eq["lambda"]
    grid = b * np.array([0.5, 0.9, 1.0, 1.1, 1.5])
    prof_grid = [best_response_profit(bb, lam, s0, su) for bb in grid]
    checks = {"price_efficient_lambda": abs(lam_eff - lam) / lam < 0.02,
              "insider_profit_match": abs(profit - eq["insider_profit"]) <= 4 * se_profit,
              "posterior_var_half": abs(post_var - s0 / 2) / (s0 / 2) < 0.02,
              "beta_is_best_response": int(np.argmax(prof_grid)) == 2}
    return envelope("kyle", VERSION, {**params, "seed": seed},
                    {**eq, "lambda_regression": lam_hat, "lambda_efficient_hat": lam_eff,
                     "insider_profit_sim": profit, "posterior_var_sim": post_var}, checks)
