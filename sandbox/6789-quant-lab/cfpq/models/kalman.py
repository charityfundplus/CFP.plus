"""Bộ lọc Kalman tuyến tính Gauss + làm trơn RTS • ứng dụng hệ số phòng hộ (beta) biến thiên.

x_t = F x_{t-1} + w_t,  w ~ N(0, Q)
y_t = H_t x_t + v_t,    v ~ N(0, R)
Dự đoán: x⁻ = F x, P⁻ = F P Fᵀ + Q. Cập nhật: S = H P⁻ Hᵀ + R, K = P⁻ Hᵀ S⁻¹.
Điều kiện: Q, R, P0 nửa xác định dương; S > 0. Với Q = 0 và tiên nghiệm khuếch tán → bình phương tối thiểu đệ quy (≡ OLS).
RTS (làm trơn) dùng dữ liệu tương lai: KHÔNG dùng cho quyết định tại t.
"""

from __future__ import annotations

import numpy as np

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


def _psd(M, name):
    M = np.atleast_2d(np.asarray(M, float))
    if not np.allclose(M, M.T) or np.linalg.eigvalsh(M).min() < -1e-12:
        raise ModelError(f"{name} phải đối xứng nửa xác định dương")
    return M


def kalman_filter(y, H, F, Q, R, x0, P0) -> dict:
    y = np.asarray(y, float); H = np.asarray(H, float)
    F = np.atleast_2d(F); Q = _psd(Q, "Q"); R = float(R); P = _psd(P0, "P0"); x = np.asarray(x0, float)
    if R <= 0:
        raise ModelError("R phải > 0")
    n, d = len(y), len(x)
    xf = np.empty((n, d)); Pf = np.empty((n, d, d)); xp = np.empty((n, d)); Pp = np.empty((n, d, d))
    innov = np.empty(n); S_all = np.empty(n); ll = 0.0
    for t in range(n):
        x = F @ x; P = F @ P @ F.T + Q
        xp[t], Pp[t] = x, P
        h = H[t]
        S = h @ P @ h + R
        if S <= 0:
            raise ModelError("Phương sai đổi mới S ≤ 0")
        e = y[t] - h @ x
        K = P @ h / S
        x = x + K * e
        P = P - np.outer(K, h @ P)
        P = 0.5 * (P + P.T)
        xf[t], Pf[t] = x, P
        innov[t], S_all[t] = e, S
        ll += -0.5 * (np.log(2 * np.pi * S) + e * e / S)
    return {"x_filt": xf, "P_filt": Pf, "x_pred": xp, "P_pred": Pp, "innov": innov, "S": S_all, "loglik": ll, "F": F}


def rts_smoother(kf: dict) -> np.ndarray:
    return rts_smoother_full(kf)[0]


def rts_smoother_full(kf: dict) -> tuple[np.ndarray, np.ndarray]:
    xf, Pf, xp, Pp, F = kf["x_filt"], kf["P_filt"], kf["x_pred"], kf["P_pred"], kf["F"]
    xs = xf.copy(); Ps = Pf.copy()
    for t in range(len(xf) - 2, -1, -1):
        C = Pf[t] @ F.T @ np.linalg.pinv(Pp[t + 1])
        xs[t] = xf[t] + C @ (xs[t + 1] - xp[t + 1])
        Ps[t] = Pf[t] + C @ (Ps[t + 1] - Pp[t + 1]) @ C.T
    return xs, Ps


def run(params: dict, seed: int) -> dict:
    g = rng(seed)
    n = int(params.get("n", 1500)); q = float(params.get("q", 1e-4)); r = float(params.get("r", 1e-4))
    x = g.normal(0, 0.01, n)
    beta = 1.0 + np.cumsum(g.normal(0, np.sqrt(q), n))
    y = beta * x + g.normal(0, np.sqrt(r), n)
    H = np.column_stack([np.zeros(n), x])
    kf = kalman_filter(y, H, np.eye(2), np.diag([1e-12, q]), r, np.zeros(2), np.eye(2) * 10)
    xs, Ps = rts_smoother_full(kf)
    z = kf["innov"] / np.sqrt(kf["S"])
    rmse_f = float(np.sqrt(np.mean((kf["x_filt"][200:, 1] - beta[200:]) ** 2)))
    rmse_s = float(np.sqrt(np.mean((xs[200:, 1] - beta[200:]) ** 2)))
    lag1 = float(np.corrcoef(z[100:-1], z[101:])[0, 1])
    checks = {"std_innov_var_near_1": abs(z[100:].var() - 1) < 0.15, "innov_lag1_white": abs(lag1) < 0.08,
              # Xác định (không phụ thuộc mẫu): phương sai hậu nghiệm làm trơn ≤ phương sai lọc.
              # RMSE từng mẫu có thể đảo chiều do sai số tự tương quan (đã quan sát 2/20 seed) nên chỉ báo cáo.
              "smoother_var_le_filter_var": bool(np.all(Ps[:, 1, 1] <= kf["P_filt"][:, 1, 1] + 1e-15))}
    return envelope("kalman", VERSION, {**params, "seed": seed},
                    {"loglik": kf["loglik"], "rmse_filtered": rmse_f, "rmse_smoothed": rmse_s,
                     "std_innov_var": float(z[100:].var()), "innov_lag1": lag1,
                     "beta_last_filtered": float(kf["x_filt"][-1, 1]), "beta_last_true": float(beta[-1])}, checks)
