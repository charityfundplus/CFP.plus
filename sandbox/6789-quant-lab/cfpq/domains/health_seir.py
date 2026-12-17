"""Y tế • Chương 1 Sự Sống — mô hình dịch tễ SEIR có tiêm chủng.

dS/dt = −β S I / N − ν S,  dE/dt = β S I / N − σ E,  dI/dt = σ E − γ I,  dR/dt = γ I + ν S
R0 = β/γ (không phụ thuộc σ). Ngưỡng miễn dịch cộng đồng: 1 − 1/R0.
Kích thước cuối (ν = 0): s∞ = exp(−R0 (1 − s∞)) — giống SIR.
Điều kiện: β, σ, γ > 0, ν ≥ 0, N > 0, S0+E0+I0+R0 = N. Bảo toàn dân số là kiểm tra bắt buộc.
Chỉ phục vụ nghiên cứu, đào tạo — không phải công cụ chẩn đoán hay khuyến nghị y khoa.
"""

from __future__ import annotations

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from ..core import ModelError, envelope

VERSION = "1.0.0"
DOMAIN = "health"


def check(beta, sigma, gamma, nu, N, y0):
    if min(beta, sigma, gamma) <= 0 or nu < 0 or N <= 0:
        raise ModelError("SEIR cần β, σ, γ > 0, ν ≥ 0, N > 0")
    if np.any(np.asarray(y0) < 0) or not np.isclose(np.sum(y0), N):
        raise ModelError("Điều kiện đầu phải không âm và tổng = N")


def simulate(beta, sigma, gamma, N, y0, days, nu=0.0):
    check(beta, sigma, gamma, nu, N, y0)

    def f(_, y):
        S, E, I, R = y
        inf = beta * S * I / N
        return [-inf - nu * S, inf - sigma * E, sigma * E - gamma * I, gamma * I + nu * S]

    t = np.arange(days + 1)
    sol = solve_ivp(f, (0, days), y0, t_eval=t, method="LSODA", rtol=1e-9, atol=1e-6)
    if not sol.success:
        raise ModelError("Tích phân ODE thất bại")
    return t, sol.y


def final_size(R0: float) -> float:
    """Tỷ lệ cuối cùng từng nhiễm (1 − s∞) khi bắt đầu gần như toàn bộ dân số nhạy cảm."""
    if R0 <= 1:
        return 0.0
    return 1 - brentq(lambda s: s - np.exp(-R0 * (1 - s)), 1e-12, 1 - 1e-9)


def run(params: dict, seed: int) -> dict:
    beta = float(params.get("beta", 0.5)); sigma = float(params.get("sigma", 1 / 5.2))
    gamma = float(params.get("gamma", 1 / 7)); N = float(params.get("N", 1e6))
    nu = float(params.get("nu", 0.0)); days = int(params.get("days", 720))
    I0 = float(params.get("I0", 10.0))
    y0 = [N - I0, 0.0, I0, 0.0]
    t, y = simulate(beta, sigma, gamma, N, y0, days, nu)
    R0 = beta / gamma
    attack = y[3, -1] / N
    fs = final_size(R0)
    peak = int(np.argmax(y[2]))
    checks = {"population_conserved": bool(np.allclose(y.sum(0), N, rtol=1e-6)),
              "non_negative": bool(np.all(y > -1e-6 * N)),
              "final_size_matches_theory": nu > 0 or abs(attack - fs) < 2e-3}
    return envelope("health_seir", VERSION, {**params, "seed": seed},
                    {"R0": R0, "herd_immunity_threshold": max(0.0, 1 - 1 / R0), "attack_rate": attack,
                     "final_size_theory": fs, "peak_day": peak, "peak_infected": float(y[2, peak])},
                    checks, domain=DOMAIN)
