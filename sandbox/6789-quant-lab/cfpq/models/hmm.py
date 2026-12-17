"""Hidden Markov Model Gauss (K trạng thái) • Baum–Welch có chuẩn hoá • Viterbi • lọc tiến.

CẢNH BÁO RÒ RỈ: xác suất 'smoothed' dùng dữ liệu tương lai — chỉ dùng 'filtered' cho quyết định tại t.
Điều kiện: hàng ma trận chuyển tổng = 1, σ_k > 0, log-likelihood EM không giảm.
"""

from __future__ import annotations

import numpy as np
from scipy import stats
from scipy.special import logsumexp

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"


def _emis(x, mu, sd):
    return stats.norm.pdf(x[:, None], mu[None, :], sd[None, :]) + 1e-300


def forward(x, pi, A, mu, sd):
    B = _emis(x, mu, sd)
    n, k = B.shape
    a = np.empty((n, k)); c = np.empty(n)
    a[0] = pi * B[0]; c[0] = a[0].sum(); a[0] /= c[0]
    for t in range(1, n):
        a[t] = (a[t - 1] @ A) * B[t]
        c[t] = a[t].sum(); a[t] /= c[t]
    return a, c, B


def filtered_probs(x, p) -> np.ndarray:
    """P(S_t | x_1..x_t) — nhân quả, dùng được ngoài mẫu."""
    return forward(np.asarray(x, float), p["pi"], p["A"], p["mu"], p["sd"])[0]


def fit(x, k: int = 2, n_iter: int = 200, tol: float = 1e-8) -> dict:
    x = np.asarray(x, float)
    if k < 2 or len(x) < 50 * k:
        raise ModelError("Cần k ≥ 2 và ≥ 50·k quan sát")
    # khởi tạo theo phân vị độ lớn (xác định, không ngẫu nhiên)
    order = np.argsort(np.abs(x - np.median(x)))
    chunks = np.array_split(order, k)
    mu = np.array([x[c].mean() for c in chunks]); sd = np.array([x[c].std() + 1e-8 for c in chunks])
    A = np.full((k, k), 0.05 / (k - 1)); np.fill_diagonal(A, 0.95)
    pi = np.full(k, 1 / k)
    lls = []
    for _ in range(n_iter):
        a, c, B = forward(x, pi, A, mu, sd)
        n = len(x)
        b = np.empty_like(a); b[-1] = 1.0
        for t in range(n - 2, -1, -1):
            b[t] = (A @ (B[t + 1] * b[t + 1])) / c[t + 1]
        gam = a * b; gam /= gam.sum(1, keepdims=True)
        xi = (a[:-1, :, None] * A[None] * (B[1:] * b[1:])[:, None, :]) / c[1:, None, None]
        pi = gam[0]
        A = xi.sum(0) / gam[:-1].sum(0)[:, None]
        A /= A.sum(1, keepdims=True)
        w = gam.sum(0)
        mu = (gam * x[:, None]).sum(0) / w
        sd = np.sqrt((gam * (x[:, None] - mu) ** 2).sum(0) / w) + 1e-10
        lls.append(float(np.log(c).sum()))
        if len(lls) > 1 and abs(lls[-1] - lls[-2]) < tol:
            break
    idx = np.argsort(sd)  # trạng thái 0 = biến động thấp
    return {"pi": pi[idx], "A": A[np.ix_(idx, idx)], "mu": mu[idx], "sd": sd[idx],
            "loglik_path": np.array(lls), "loglik": lls[-1], "iters": len(lls)}


def viterbi(x, p) -> np.ndarray:
    x = np.asarray(x, float)
    lB = np.log(_emis(x, p["mu"], p["sd"])); lA = np.log(p["A"] + 1e-300)
    n, k = lB.shape
    d = np.log(p["pi"] + 1e-300) + lB[0]; bp = np.zeros((n, k), int)
    for t in range(1, n):
        m = d[:, None] + lA
        bp[t] = m.argmax(0); d = m.max(0) + lB[t]
    s = np.empty(n, int); s[-1] = d.argmax()
    for t in range(n - 1, 0, -1):
        s[t - 1] = bp[t, s[t]]
    return s


def simulate(n, A, mu, sd, seed=0):
    g = rng(seed); A = np.asarray(A); k = len(mu)
    s = np.empty(n, int); s[0] = 0
    for t in range(1, n):
        s[t] = g.choice(k, p=A[s[t - 1]])
    return np.asarray(mu)[s] + np.asarray(sd)[s] * g.standard_normal(n), s


def run(params: dict, seed: int) -> dict:
    A = np.asarray(params.get("A", [[0.98, 0.02], [0.05, 0.95]]), float)
    mu = params.get("mu", [0.0005, -0.001]); sd = params.get("sd", [0.007, 0.025])
    n = int(params.get("n", 3000))
    if not np.allclose(A.sum(1), 1) or np.any(A < 0):
        raise ModelError("Ma trận chuyển không hợp lệ")
    x, s = simulate(n, A, mu, sd, seed)
    p = fit(x, k=len(mu))
    path = viterbi(x, p)
    true = (np.asarray(sd)[s] > min(sd)).astype(int)
    acc = float((path == true).mean())
    ll = p["loglik_path"]
    checks = {"rows_sum_one": bool(np.allclose(p["A"].sum(1), 1)),
              "em_monotone": bool(np.all(np.diff(ll) > -1e-6)), "sd_positive": bool(np.all(p["sd"] > 0)),
              "viterbi_accuracy_gt_0_85": acc > 0.85}
    return envelope("hmm", VERSION, {**params, "seed": seed},
                    {"A": p["A"], "mu": p["mu"], "sd": p["sd"], "loglik": p["loglik"], "iters": p["iters"],
                     "viterbi_accuracy": acc}, checks)
