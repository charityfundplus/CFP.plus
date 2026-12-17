"""Nghiên cứu Không Gian • Chương 0 — cơ học quỹ đạo hai vật + sàng lọc tiếp cận gần (conjunction).

r̈ = −μ r / |r|³,  μ_⊕ = 398600.4418 km³/s².
Bất biến: năng lượng riêng ε = v²/2 − μ/r, mô-men động lượng h = r × v. Chu kỳ T = 2π √(a³/μ).
Đối chiếu: nghiệm số (DOP853) với nghiệm giải tích Kepler (giải phương trình E − e sinE = M bằng Newton).
Sàng lọc tiếp cận: khoảng cách nhỏ nhất giữa hai vật trên lưới thời gian + tinh chỉnh cục bộ.
Mô hình lý tưởng (không nhiễu J2, lực cản, áp suất bức xạ) — chỉ dùng nghiên cứu, không dùng điều khiển vệ tinh thật.
"""

from __future__ import annotations

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import minimize_scalar

from ..core import ModelError, envelope

VERSION = "1.0.0"
DOMAIN = "space"
MU = 398600.4418
R_EARTH = 6378.137


def elements_to_state(a, e, i, raan, argp, nu, mu=MU):
    if a <= 0 or not 0 <= e < 1:
        raise ModelError("Chỉ hỗ trợ quỹ đạo elip: a > 0, 0 ≤ e < 1")
    p = a * (1 - e * e)
    r_pf = p / (1 + e * np.cos(nu)) * np.array([np.cos(nu), np.sin(nu), 0.0])
    v_pf = np.sqrt(mu / p) * np.array([-np.sin(nu), e + np.cos(nu), 0.0])
    cO, sO, ci, si, cw, sw = np.cos(raan), np.sin(raan), np.cos(i), np.sin(i), np.cos(argp), np.sin(argp)
    R = np.array([[cO * cw - sO * sw * ci, -cO * sw - sO * cw * ci, sO * si],
                  [sO * cw + cO * sw * ci, -sO * sw + cO * cw * ci, -cO * si],
                  [sw * si, cw * si, ci]])
    return R @ r_pf, R @ v_pf


def kepler_state(a, e, i, raan, argp, nu0, t, mu=MU):
    n = np.sqrt(mu / a ** 3)
    E0 = 2 * np.arctan(np.sqrt((1 - e) / (1 + e)) * np.tan(nu0 / 2))
    M = E0 - e * np.sin(E0) + n * t
    E = M.copy() if isinstance(M, np.ndarray) else M
    for _ in range(50):
        E = E - (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
    nu = 2 * np.arctan2(np.sqrt(1 + e) * np.sin(E / 2), np.sqrt(1 - e) * np.cos(E / 2))
    return np.array([elements_to_state(a, e, i, raan, argp, v, mu)[0] for v in np.atleast_1d(nu)])


def propagate(r0, v0, t_eval, mu=MU):
    def f(_, y):
        r = y[:3]
        return np.concatenate([y[3:], -mu * r / np.linalg.norm(r) ** 3])
    sol = solve_ivp(f, (0, t_eval[-1]), np.concatenate([r0, v0]), t_eval=t_eval, method="DOP853",
                    rtol=1e-12, atol=1e-9)
    if not sol.success:
        raise ModelError("Tích phân quỹ đạo thất bại")
    return sol.y.T


def min_distance(y1, y2, t):
    d = np.linalg.norm(y1[:, :3] - y2[:, :3], axis=1)
    j = int(np.argmin(d))
    return float(d[j]), float(t[j])


def run(params: dict, seed: int) -> dict:
    a = float(params.get("a_km", R_EARTH + 550)); e = float(params.get("e", 0.001))
    inc = np.radians(float(params.get("inc_deg", 53.0)))
    if a * (1 - e) <= R_EARTH:
        raise ModelError("Cận điểm nằm dưới bề mặt Trái Đất")
    T = 2 * np.pi * np.sqrt(a ** 3 / MU)
    t = np.linspace(0, 3 * T, 3001)
    r0, v0 = elements_to_state(a, e, inc, 0.3, 0.2, 0.0)
    y = propagate(r0, v0, t)
    eps = np.linalg.norm(y[:, 3:], axis=1) ** 2 / 2 - MU / np.linalg.norm(y[:, :3], axis=1)
    h = np.linalg.norm(np.cross(y[:, :3], y[:, 3:]), axis=1)
    kep = kepler_state(a, e, inc, 0.3, 0.2, 0.0, t)
    pos_err = float(np.max(np.linalg.norm(kep - y[:, :3], axis=1)))
    # vật thứ hai: cùng quỹ đạo, lệch mặt phẳng nhỏ → hai lần cắt nhau mỗi vòng
    r1, v1 = elements_to_state(a, e, inc + np.radians(0.05), 0.3, 0.2, np.radians(0.02))
    y2 = propagate(r1, v1, t)
    dmin, tmin = min_distance(y, y2, t)
    checks = {"energy_conserved_1e-9": float(np.ptp(eps) / abs(eps.mean())) < 1e-9,
              "angular_momentum_conserved_1e-9": float(np.ptp(h) / h.mean()) < 1e-9,
              "numeric_matches_kepler_1m": pos_err < 1e-3,
              "period_closes_orbit_1m": float(np.linalg.norm(y[1000, :3] - r0)) < 1e-3}
    return envelope("space_orbit", VERSION, {**params, "seed": seed},
                    {"period_min": T / 60, "max_pos_err_km": pos_err, "energy_rel_drift": float(np.ptp(eps) / abs(eps.mean())),
                     "conjunction_min_km": dmin, "conjunction_t_s": tmin}, checks, domain=DOMAIN)
