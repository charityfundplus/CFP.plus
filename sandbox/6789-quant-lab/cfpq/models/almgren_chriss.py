"""Thực thi tối ưu Almgren–Chriss (2000), rời rạc.

τ = T/N, η̃ = η − γτ/2 (phải > 0), κ̃² = λσ²/η̃, cosh(κτ) − 1 = κ̃²τ²/2.
Quỹ đạo tồn kho: x_j = X · sinh(κ(T − t_j)) / sinh(κT), lệnh n_j = x_{j−1} − x_j.
E[chi phí] = ½γX² + ε Σ|n_j| + (η̃/τ) Σ n_j²;  Var = σ²τ Σ_{j=1}^{N} x_j².
Giới hạn λ → 0: TWAP tuyến tính. Quỹ đạo tối ưu cực tiểu E + λV (kiểm thử nhiễu loạn).
"""

from __future__ import annotations

import numpy as np

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


def _check(X, T, N, sigma, eta, gamma, lam):
    if X <= 0 or T <= 0 or N < 1 or sigma <= 0 or eta <= 0 or gamma < 0 or lam < 0:
        raise ModelError("Tham số Almgren–Chriss không hợp lệ")
    if eta - gamma * (T / N) / 2 <= 0:
        raise ModelError("η̃ = η − γτ/2 phải > 0")


def trajectory(X, T, N, sigma, eta, gamma, lam) -> np.ndarray:
    _check(X, T, N, sigma, eta, gamma, lam)
    tau = T / N
    eta_t = eta - gamma * tau / 2
    t = np.arange(N + 1) * tau
    if lam == 0:
        return X * (1 - t / T)
    kt2 = lam * sigma ** 2 / eta_t
    kappa = np.arccosh(1 + kt2 * tau ** 2 / 2) / tau
    if kappa * T > 700:
        raise ModelError("κT quá lớn (tràn số)")
    return X * np.sinh(kappa * (T - t)) / np.sinh(kappa * T)


def cost_moments(x, T, sigma, eta, gamma, eps=0.0) -> tuple[float, float]:
    N = len(x) - 1; tau = T / N
    n = -np.diff(x)
    eta_t = eta - gamma * tau / 2
    E = 0.5 * gamma * x[0] ** 2 + eps * np.abs(n).sum() + eta_t / tau * (n ** 2).sum()
    V = sigma ** 2 * tau * (x[1:] ** 2).sum()
    return float(E), float(V)


def simulate_cost(x, T, sigma, eta, gamma, s0=100.0, paths=20_000, eta_mult=None, seed=0) -> np.ndarray:
    """Chi phí thực hiện (implementation shortfall) mô phỏng; eta_mult: mảng hệ số cú sốc thanh khoản theo bước."""
    g = rng(seed)
    N = len(x) - 1; tau = T / N; n = -np.diff(x)
    em = np.ones(N) if eta_mult is None else np.asarray(eta_mult, float)
    xi = g.standard_normal((paths, N))
    S = s0 + sigma * np.sqrt(tau) * np.cumsum(xi, 1) - gamma * (x[0] - x[1:])  # giá sau tác động vĩnh viễn
    S_prev = np.column_stack([np.full(paths, s0), S[:, :-1]])
    exec_px = S_prev - (eta * em) * n / tau  # tác động tạm thời
    return x[0] * s0 - (exec_px * n).sum(1)


def run(params: dict, seed: int) -> dict:
    X = float(params.get("X", 1e6)); T = float(params.get("T", 5.0)); N = int(params.get("N", 50))
    sigma = float(params.get("sigma", 0.95)); eta = float(params.get("eta", 2.5e-6))
    gamma = float(params.get("gamma", 2.5e-7)); lam = float(params.get("lam", 2e-6))
    x = trajectory(X, T, N, sigma, eta, gamma, lam)
    E, V = cost_moments(x, T, sigma, eta, gamma)
    xt = trajectory(X, T, N, sigma, eta, gamma, 0.0)
    Et, Vt = cost_moments(xt, T, sigma, eta, gamma)
    g = rng(seed)
    obj = E + lam * V
    worse = 0
    for _ in range(50):
        pert = x.copy(); pert[1:-1] += g.normal(0, X * 0.01, N - 1)
        Ep, Vp = cost_moments(pert, T, sigma, eta, gamma)
        worse += (Ep + lam * Vp) >= obj - 1e-6 * abs(obj)
    sim = simulate_cost(x, T, sigma, eta, gamma, seed=seed)
    shock = np.ones(N); shock[N // 4: N // 2] = float(params.get("shock_mult", 5.0))
    sim_shock = simulate_cost(x, T, sigma, eta, gamma, eta_mult=shock, seed=seed)
    se = sim.std(ddof=1) / np.sqrt(len(sim))
    checks = {"boundary_conditions": abs(x[0] - X) < 1e-6 * X and abs(x[-1]) < 1e-6 * X,
              "monotone_selling": bool(np.all(np.diff(x) <= 1e-9)),
              "optimal_vs_perturbations": worse == 50,
              "twap_lower_cost_higher_var": Et <= E + 1e-9 and Vt >= V - 1e-9,
              "sim_mean_matches_E_4se": abs(sim.mean() - E) <= 4 * se,
              "shock_raises_cost": sim_shock.mean() > sim.mean()}
    return envelope("almgren_chriss", VERSION, {**params, "seed": seed},
                    {"E": E, "V": V, "E_twap": Et, "V_twap": Vt, "sim_mean_cost": float(sim.mean()),
                     "sim_std_cost": float(sim.std()), "shock_mean_cost": float(sim_shock.mean()),
                     "trajectory_head": x[:6]}, checks)
