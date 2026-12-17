"""Tạo lập thị trường Avellaneda–Stoikov (2008).

Giá bảo lưu: r = s − q γ σ² (T − t)
Tổng spread tối ưu: δa + δb = γ σ² (T − t) + (2/γ) ln(1 + γ/k)
Cường độ khớp: λ(δ) = A e^{−kδ}. Điều kiện: γ>0, σ>0, k>0, A>0, λ·dt ≪ 1 (xấp xỉ Bernoulli).
Mô phỏng: giá giữa Brown, khớp lệnh Poisson rời rạc, giới hạn tồn kho cứng. Chỉ SANDBOX — không gửi lệnh thật.
"""

from __future__ import annotations

import numpy as np

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


def quotes(s, q, t, T, gamma, sigma, k):
    if gamma <= 0 or sigma <= 0 or k <= 0 or not 0 <= t <= T:
        raise ModelError("A-S cần γ, σ, k > 0 và 0 ≤ t ≤ T")
    tau = T - t
    r = s - q * gamma * sigma ** 2 * tau
    spread = gamma * sigma ** 2 * tau + (2 / gamma) * np.log1p(gamma / k)
    return r - spread / 2, r + spread / 2, r, spread


def simulate(gamma=0.1, sigma=2.0, k=1.5, A=140.0, T=1.0, n=200, s0=100.0, q_max=50,
             strategy="as", fixed_spread=None, sigma_mult=1.0, k_mult=1.0, paths=500, seed=0) -> dict:
    dt = T / n
    if A * dt > 1:
        raise ModelError("A·dt > 1: bước thời gian quá thô cho xấp xỉ Bernoulli")
    g = rng(seed)
    sig_eff, k_eff = sigma * sigma_mult, k * k_mult
    pnl = np.empty(paths); qT = np.empty(paths); spreads = []
    for p in range(paths):
        s, q, cash = s0, 0, 0.0
        for i in range(n):
            t = i * dt
            bid, ask, r, spr = quotes(s, q, t, T, gamma, sigma, k)  # chiến lược dùng tham số đã hiệu chỉnh
            if strategy == "symmetric":
                half = (fixed_spread if fixed_spread is not None else spr) / 2
                bid, ask = s - half, s + half
            spreads.append(ask - bid)
            db, da = s - bid, ask - s
            lb = A * np.exp(-k_eff * db) * dt
            la = A * np.exp(-k_eff * da) * dt
            if q < q_max and g.random() < min(lb, 1.0):
                q += 1; cash -= bid
            if q > -q_max and g.random() < min(la, 1.0):
                q -= 1; cash += ask
            s += sig_eff * np.sqrt(dt) * (1 if g.random() < 0.5 else -1)
        pnl[p] = cash + q * s; qT[p] = q
    return {"pnl_mean": float(pnl.mean()), "pnl_std": float(pnl.std(ddof=1)), "q_abs_mean": float(np.abs(qT).mean()),
            "q_std": float(qT.std(ddof=1)), "avg_spread": float(np.mean(spreads)), "pnl": pnl}


def run(params: dict, seed: int) -> dict:
    kw = {k: params[k] for k in ("gamma", "sigma", "k", "A", "T", "n", "paths") if k in params}
    kw.setdefault("paths", 300)
    a = simulate(strategy="as", seed=seed, **kw)
    s = simulate(strategy="symmetric", fixed_spread=a["avg_spread"], seed=seed, **kw)
    shock = simulate(strategy="as", seed=seed, sigma_mult=float(params.get("shock_sigma_mult", 2.0)),
                     k_mult=float(params.get("shock_k_mult", 0.5)), **kw)
    ga, sg, kk = kw.get("gamma", 0.1), kw.get("sigma", 2.0), kw.get("k", 1.5)
    _, _, _, spread0 = quotes(100, 0, 0, kw.get("T", 1.0), ga, sg, kk)
    checks = {"as_lower_inventory_risk": a["q_std"] < s["q_std"],
              "as_lower_pnl_std": a["pnl_std"] < s["pnl_std"],
              "spread_formula_positive": spread0 > 0,
              "shock_increases_risk": shock["pnl_std"] > a["pnl_std"]}
    strip = lambda d: {k: v for k, v in d.items() if k != "pnl"}
    return envelope("avellaneda_stoikov", VERSION, {**params, "seed": seed},
                    {"as": strip(a), "symmetric_same_spread": strip(s), "as_under_liquidity_shock": strip(shock),
                     "spread_t0": spread0}, checks)
