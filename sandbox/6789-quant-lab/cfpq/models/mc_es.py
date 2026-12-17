"""Monte Carlo VaR / Expected Shortfall cho danh mục.

Lỗ L = -w·R. Với mức tin cậy α (ví dụ 0.975):
  VaR_α = q_α(L),  ES_α = E[L | L ≥ VaR_α] = (1/(1-α)) ∫_α^1 VaR_u du.
Đối chiếu giải tích (chuẩn): ES = -μ_p + σ_p φ(z_α)/(1-α).
Đối chiếu giải tích (Student-t chuẩn hoá phương sai, df>2):
  ES = -μ_p + σ_p √((ν-2)/ν) · f_ν(t_α)/(1-α) · (ν + t_α²)/(ν-1).
"""

from __future__ import annotations

import numpy as np
from scipy import stats

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


def _check(alpha: float, cov: np.ndarray, df: float | None) -> None:
    if not 0.5 < alpha < 1:
        raise ModelError("alpha phải trong (0.5, 1)")
    if cov.ndim != 2 or cov.shape[0] != cov.shape[1] or not np.allclose(cov, cov.T):
        raise ModelError("Ma trận hiệp phương sai phải vuông và đối xứng")
    if np.linalg.eigvalsh(cov).min() < -1e-12:
        raise ModelError("Ma trận hiệp phương sai phải nửa xác định dương")
    if df is not None and df <= 2:
        raise ModelError("Student-t cần df > 2 để phương sai hữu hạn")


def var_es(losses: np.ndarray, alpha: float) -> tuple[float, float]:
    L = np.sort(np.asarray(losses, float))
    n = len(L)
    k = max(int(np.ceil(n * (1 - alpha))), 1)
    tail = L[n - k:]
    return float(L[n - k]), float(tail.mean())


def simulate_losses(mu, cov, w, n: int, dist: str = "normal", df: float | None = None,
                    seed: int = 0) -> np.ndarray:
    mu = np.asarray(mu, float); cov = np.asarray(cov, float); w = np.asarray(w, float)
    _check(0.9, cov, df if dist == "t" else None)
    g = rng(seed)
    vals, vecs = np.linalg.eigh(cov)
    A = vecs * np.sqrt(np.clip(vals, 0, None))
    z = g.standard_normal((n, len(mu))) @ A.T
    if dist == "t":
        chi = g.chisquare(df, size=(n, 1))
        z = z * np.sqrt(df / chi) * np.sqrt((df - 2) / df)
    elif dist != "normal":
        raise ModelError("dist phải là 'normal' hoặc 't'")
    R = mu + z
    return -(R @ w)


def analytic_es(mu_p: float, sigma_p: float, alpha: float, dist: str = "normal",
                df: float | None = None) -> tuple[float, float]:
    if dist == "normal":
        z = stats.norm.ppf(alpha)
        return -mu_p + sigma_p * z, -mu_p + sigma_p * stats.norm.pdf(z) / (1 - alpha)
    s = sigma_p * np.sqrt((df - 2) / df)
    t = stats.t.ppf(alpha, df)
    es = -mu_p + s * stats.t.pdf(t, df) / (1 - alpha) * (df + t * t) / (df - 1)
    return -mu_p + s * t, float(es)


def kupiec_pof(exceptions: int, n: int, alpha: float) -> dict:
    """Kiểm định tỷ lệ vượt VaR (Kupiec 1995). p = 1-α."""
    p = 1 - alpha
    x = exceptions
    phat = x / n
    def ll(q):
        q = min(max(q, 1e-12), 1 - 1e-12)
        return (n - x) * np.log(1 - q) + x * np.log(q)
    lr = -2 * (ll(p) - ll(phat))
    return {"lr": float(lr), "p_value": float(1 - stats.chi2.cdf(lr, 1)), "rate": phat, "expected": p}


def run(params: dict, seed: int) -> dict:
    mu = np.asarray(params.get("mu", [0.0005, 0.0003]), float)
    cov = np.asarray(params.get("cov", [[0.0004, 0.0001], [0.0001, 0.0002]]), float)
    w = np.asarray(params.get("weights", [0.6, 0.4]), float)
    alpha = float(params.get("alpha", 0.975))
    n = int(params.get("n_sims", 200_000))
    dist = params.get("dist", "normal")
    df = params.get("df")
    _check(alpha, cov, df if dist == "t" else None)
    if not 1_000 <= n <= 5_000_000:
        raise ModelError("n_sims trong [1e3, 5e6]")
    L = simulate_losses(mu, cov, w, n, dist, df, seed)
    v, es = var_es(L, alpha)
    mu_p, sig_p = float(mu @ w), float(np.sqrt(w @ cov @ w))
    av, aes = analytic_es(mu_p, sig_p, alpha, dist, df)
    # sai số chuẩn ES theo lô
    batches = np.array_split(L, 20)
    es_b = np.array([var_es(b, alpha)[1] for b in batches])
    se = float(es_b.std(ddof=1) / np.sqrt(len(es_b)))
    checks = {
        "es_ge_var": es >= v,
        "es_matches_analytic_4se": abs(es - aes) <= 4 * se + 1e-12,
        "cov_psd": True,
    }
    return envelope("mc_es", VERSION, {**params, "seed": seed},
                    {"var": v, "es": es, "analytic_var": av, "analytic_es": aes, "es_se": se,
                     "mu_p": mu_p, "sigma_p": sig_p}, checks)
