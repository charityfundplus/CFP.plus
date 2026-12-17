"""Giáo dục • Đào tạo • Chương 2 Con Người — Lý thuyết đáp ứng câu hỏi (IRT) 2PL.

P(đúng | θ) = 1 / (1 + exp(−a(θ − b))), a > 0.
Hàm thông tin câu hỏi: I(θ) = a² P (1 − P); sai số chuẩn năng lực ≈ 1/√ΣI(θ).
Ước lượng năng lực: EAP với tiên nghiệm N(0,1) trên lưới Gauss–Hermite (ngân hàng câu đã hiệu chuẩn).
Hiệu chuẩn câu hỏi: MML-EM (Bock–Aitkin) rút gọn. Dùng cho nghiên cứu và đào tạo; không xếp hạng cá nhân công khai.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"
DOMAIN = "education"
_NODES, _W = np.polynomial.hermite_e.hermegauss(41)
_W = _W / _W.sum()


def prob(theta, a, b):
    return 1 / (1 + np.exp(-np.asarray(a) * (np.asarray(theta)[..., None] - np.asarray(b))))


def info(theta, a, b):
    p = prob(theta, a, b)
    return (np.asarray(a) ** 2 * p * (1 - p)).sum(-1)


def simulate(n_people, a, b, seed=0):
    a = np.asarray(a, float)
    if np.any(a <= 0):
        raise ModelError("Độ phân biệt a phải > 0")
    g = rng(seed)
    theta = g.standard_normal(n_people)
    X = (g.random((n_people, len(a))) < prob(theta, a, b)).astype(int)
    return theta, X


def eap(X, a, b):
    X = np.asarray(X)
    if not set(np.unique(X)) <= {0, 1}:
        raise ModelError("Đáp án phải là 0/1")
    P = prob(_NODES, a, b)  # (q, items)
    ll = X @ np.log(P.T) + (1 - X) @ np.log(1 - P.T)  # (people, q)
    post = np.exp(ll - ll.max(1, keepdims=True)) * _W
    post /= post.sum(1, keepdims=True)
    m = post @ _NODES
    sd = np.sqrt(post @ _NODES ** 2 - m ** 2)
    return m, sd


def calibrate(X, iters=50):
    """MML-EM: E-bước hậu nghiệm trên lưới, M-bước tối đa hoá từng câu (a qua log để a>0)."""
    X = np.asarray(X, float)
    k = X.shape[1]
    a = np.ones(k); b = np.zeros(k)
    for _ in range(iters):
        P = prob(_NODES, a, b)
        ll = X @ np.log(P.T) + (1 - X) @ np.log(1 - P.T)
        post = np.exp(ll - ll.max(1, keepdims=True)) * _W
        post /= post.sum(1, keepdims=True)
        nq = post.sum(0); rq = post.T @ X  # (q,), (q, items)
        for j in range(k):
            def f(z):
                p = 1 / (1 + np.exp(-np.exp(z[0]) * (_NODES - z[1])))
                p = np.clip(p, 1e-12, 1 - 1e-12)
                return -(rq[:, j] * np.log(p) + (nq - rq[:, j]) * np.log(1 - p)).sum()
            r = minimize(f, [np.log(a[j]), b[j]], method="L-BFGS-B", bounds=[(-3, 2), (-6, 6)])
            a[j], b[j] = np.exp(r.x[0]), r.x[1]
    return a, b


def run(params: dict, seed: int) -> dict:
    g = rng(seed + 1)
    k = int(params.get("items", 25)); n = int(params.get("people", 3000))
    a = g.uniform(0.7, 2.0, k); b = g.normal(0, 1, k)
    theta, X = simulate(n, a, b, seed)
    a_hat, b_hat = calibrate(X[: n // 2], iters=int(params.get("em_iters", 30)))
    m, sd = eap(X[n // 2:], a_hat, b_hat)  # chấm điểm ngoài mẫu bằng ngân hàng đã hiệu chuẩn
    corr = float(np.corrcoef(m, theta[n // 2:])[0, 1])
    rmse = float(np.sqrt(np.mean((m - theta[n // 2:]) ** 2)))
    checks = {"b_recovered_corr_gt_0_95": float(np.corrcoef(b, b_hat)[0, 1]) > 0.95,
              "a_recovered_corr_gt_0_6": float(np.corrcoef(a, a_hat)[0, 1]) > 0.6,
              "oos_theta_corr_gt_0_85": corr > 0.85,
              "se_calibrated": abs(rmse / float(np.mean(sd)) - 1) < 0.2}
    return envelope("education_irt", VERSION, {**params, "seed": seed},
                    {"theta_corr_oos": corr, "theta_rmse_oos": rmse, "mean_posterior_sd": float(np.mean(sd)),
                     "test_info_at_0": float(info(np.array(0.0), a_hat, b_hat))}, checks, domain=DOMAIN)
