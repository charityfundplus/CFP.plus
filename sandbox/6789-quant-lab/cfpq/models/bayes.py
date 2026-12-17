"""Hồi quy tuyến tính Bayes liên hợp Normal–Inverse-Gamma (NIG) • cập nhật tuần tự • dự báo Student-t.

Tiên nghiệm: β | σ² ~ N(m0, σ² V0), σ² ~ IG(a0, b0).
Hậu nghiệm: Vn = (V0⁻¹ + XᵀX)⁻¹, mn = Vn(V0⁻¹ m0 + Xᵀy), an = a0 + n/2,
            bn = b0 + ½(yᵀy + m0ᵀV0⁻¹m0 − mnᵀVn⁻¹mn).
Dự báo: y* ~ t_{2an}(x*ᵀmn, (bn/an)(1 + x*ᵀVn x*)).
Điều kiện: V0 xác định dương, a0>0, b0>0. Cập nhật tuần tự ≡ cập nhật một lần (kiểm thử).
"""

from __future__ import annotations

import numpy as np
from scipy import stats

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


class NIG:
    def __init__(self, m0, V0, a0=1.0, b0=1.0):
        self.m = np.asarray(m0, float); self.V = np.asarray(V0, float)
        self.a = float(a0); self.b = float(b0)
        if self.a <= 0 or self.b <= 0:
            raise ModelError("a0, b0 phải > 0")
        if not np.allclose(self.V, self.V.T) or np.linalg.eigvalsh(self.V).min() <= 0:
            raise ModelError("V0 phải đối xứng xác định dương")

    def update(self, X, y) -> "NIG":
        X = np.atleast_2d(np.asarray(X, float)); y = np.atleast_1d(np.asarray(y, float))
        V0i = np.linalg.inv(self.V)
        Vn = np.linalg.inv(V0i + X.T @ X)
        mn = Vn @ (V0i @ self.m + X.T @ y)
        an = self.a + len(y) / 2
        bn = self.b + 0.5 * (y @ y + self.m @ V0i @ self.m - mn @ np.linalg.inv(Vn) @ mn)
        out = NIG.__new__(NIG)
        out.m, out.V, out.a, out.b = mn, Vn, an, float(bn)
        return out

    def predictive(self, x):
        x = np.asarray(x, float)
        scale = np.sqrt(self.b / self.a * (1 + x @ self.V @ x))
        return stats.t(df=2 * self.a, loc=x @ self.m, scale=scale)

    def sigma2_mean(self) -> float:
        return self.b / (self.a - 1) if self.a > 1 else float("inf")


def beta_binomial(successes: int, trials: int, a0=1.0, b0=1.0) -> dict:
    """Hậu nghiệm tỷ lệ thắng (hit-rate) của tín hiệu."""
    if not 0 <= successes <= trials or a0 <= 0 or b0 <= 0:
        raise ModelError("Tham số Beta-Binomial không hợp lệ")
    post = stats.beta(a0 + successes, b0 + trials - successes)
    return {"mean": post.mean(), "ci95": post.interval(0.95), "p_gt_half": 1 - post.cdf(0.5)}


def run(params: dict, seed: int) -> dict:
    g = rng(seed)
    beta_true = np.asarray(params.get("beta_true", [0.0002, 0.8]), float)
    sigma = float(params.get("sigma", 0.01)); n = int(params.get("n", 2000))
    X = np.column_stack([np.ones(n), g.normal(0, 0.01, n)])
    y = X @ beta_true + g.normal(0, sigma, n)
    split = int(n * 0.7)
    prior = NIG(np.zeros(2), np.eye(2) * 1e6, 1e-3, 1e-3)
    post = prior.update(X[:split], y[:split])
    seq = prior
    for i in range(0, split, 100):
        seq = seq.update(X[i:i + 100], y[i:i + 100])
    ols = np.linalg.lstsq(X[:split], y[:split], rcond=None)[0]
    # độ phủ khoảng dự báo 90% ngoài mẫu
    cover = np.mean([post.predictive(X[i]).interval(0.9)[0] <= y[i] <= post.predictive(X[i]).interval(0.9)[1]
                     for i in range(split, n)])
    hits = int(np.sum(np.sign(X[split:] @ post.m) == np.sign(y[split:])))
    bb = beta_binomial(hits, n - split)
    checks = {"sequential_equals_batch": bool(np.allclose(seq.m, post.m, rtol=1e-6, atol=1e-10)),
              "vague_prior_approx_ols": bool(np.allclose(post.m, ols, rtol=1e-3, atol=1e-6)),
              "oos_coverage_90_within_4pct": abs(cover - 0.9) < 0.04}
    return envelope("bayes", VERSION, {**params, "seed": seed},
                    {"post_mean": post.m, "post_sigma2": post.sigma2_mean(), "ols": ols,
                     "oos_coverage_90": cover, "hit_rate": bb}, checks)
