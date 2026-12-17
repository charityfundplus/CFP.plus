"""Cộng Đồng Chi Hội • Chương 5 — quy hoạch điểm phục vụ (trạm y tế, điểm hỗ trợ) bằng hàng đợi M/M/c.

ρ = λ/(cμ) < 1 (bắt buộc). Erlang C: P(chờ) = [ (cρ)^c / c! / (1−ρ) ] / [ Σ_{k<c} (cρ)^k/k! + (cρ)^c / c! / (1−ρ) ]
Thời gian chờ trung bình Wq = P(chờ) / (cμ − λ). Số quầy tối thiểu đạt mục tiêu P(chờ > t) = P(chờ)·e^{−(cμ−λ)t}.
Kiểm chứng bằng mô phỏng sự kiện rời rạc độc lập.
"""

from __future__ import annotations

import heapq
import math

import numpy as np

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"
DOMAIN = "community"


def erlang_c(lam: float, mu: float, c: int) -> float:
    if lam <= 0 or mu <= 0 or c < 1:
        raise ModelError("Cần λ > 0, μ > 0, c ≥ 1")
    a = lam / mu
    rho = a / c
    if rho >= 1:
        raise ModelError("Hệ thống không ổn định: ρ = λ/(cμ) ≥ 1")
    # tính trong log để tránh tràn số với c lớn
    terms = [k * math.log(a) - math.lgamma(k + 1) for k in range(c)]
    last = c * math.log(a) - math.lgamma(c + 1) - math.log(1 - rho)
    mx = max(terms + [last])
    s = sum(math.exp(t - mx) for t in terms)
    top = math.exp(last - mx)
    return top / (s + top)


def wq(lam, mu, c):
    return erlang_c(lam, mu, c) / (c * mu - lam)


def min_servers(lam, mu, t_target, p_target):
    """Số quầy nhỏ nhất sao cho P(chờ > t_target) ≤ p_target."""
    c = max(1, math.floor(lam / mu) + 1)
    while c < 10_000:
        if erlang_c(lam, mu, c) * math.exp(-(c * mu - lam) * t_target) <= p_target:
            return c
        c += 1
    raise ModelError("Không tìm được số quầy hợp lý")


def simulate(lam, mu, c, n_customers, seed=0) -> np.ndarray:
    g = rng(seed)
    arrivals = np.cumsum(g.exponential(1 / lam, n_customers))
    service = g.exponential(1 / mu, n_customers)
    free = [0.0] * c
    heapq.heapify(free)
    waits = np.empty(n_customers)
    for i, (t, s) in enumerate(zip(arrivals, service)):
        f = heapq.heappop(free)
        start = max(t, f)
        waits[i] = start - t
        heapq.heappush(free, start + s)
    return waits


def run(params: dict, seed: int) -> dict:
    lam = float(params.get("arrivals_per_hour", 30)); mu = float(params.get("served_per_hour_per_desk", 4))
    t_target = float(params.get("target_wait_hours", 0.25)); p_target = float(params.get("p_exceed", 0.1))
    c = min_servers(lam, mu, t_target, p_target)
    w_theory = wq(lam, mu, c)
    w = simulate(lam, mu, c, int(params.get("n", 200_000)), seed)[5000:]
    blocks = np.array_split(w, 40)
    se = float(np.std([b.mean() for b in blocks], ddof=1) / np.sqrt(40))
    p_exc = float(np.mean(w > t_target))
    checks = {"stable_rho_lt_1": lam / (c * mu) < 1,
              "wq_sim_matches_erlang_c_4se": abs(w.mean() - w_theory) <= 4 * se + 1e-9,
              "target_met_in_sim": p_exc <= p_target + 0.01,
              "c_minus_1_fails_target": c == 1 or lam / ((c - 1) * mu) >= 1 or
              erlang_c(lam, mu, c - 1) * math.exp(-((c - 1) * mu - lam) * t_target) > p_target}
    return envelope("community_queue", VERSION, {**params, "seed": seed},
                    {"desks_needed": c, "utilisation": lam / (c * mu), "p_wait": erlang_c(lam, mu, c),
                     "wq_hours_theory": w_theory, "wq_hours_sim": float(w.mean()), "p_wait_gt_target_sim": p_exc},
                    checks, domain=DOMAIN)
