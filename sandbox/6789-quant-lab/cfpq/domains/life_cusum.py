"""Bảo vệ Sự Sống • Chương 1 — cảnh báo sớm bằng CUSUM Poisson (ca bệnh, sự cố, ô nhiễm…).

Phát hiện tăng tỷ lệ từ λ0 lên λ1 > λ0. Hệ số tham chiếu k = (λ1 − λ0)/ln(λ1/λ0).
S_t = max(0, S_{t−1} + x_t − k); báo động khi S_t ≥ h.
Hiệu năng: ARL0 (độ dài chạy trung bình khi bình thường — cao = ít báo động giả) và ARL1 (độ trễ phát hiện).
h được hiệu chỉnh bằng mô phỏng để đạt ARL0 mục tiêu. Chỉ là tín hiệu sàng lọc; cần con người xác minh.
"""

from __future__ import annotations

import numpy as np

from ..core import ModelError, envelope, rng

VERSION = "1.0.0"
DOMAIN = "life_protection"


def ref_k(l0, l1):
    if l0 <= 0 or l1 <= l0:
        raise ModelError("Cần 0 < λ0 < λ1")
    return (l1 - l0) / np.log(l1 / l0)


def cusum(x, k, h):
    S = 0.0; path = np.empty(len(x)); alarm = -1
    for t, v in enumerate(x):
        S = max(0.0, S + v - k)
        path[t] = S
        if alarm < 0 and S >= h:
            alarm = t
    return path, alarm


def run_lengths(lam, k, h, reps, seed, horizon=20_000):
    """Mô phỏng song song (vector hoá) độ dài chạy tới báo động đầu tiên."""
    g = rng(seed)
    S = np.zeros(reps); out = np.full(reps, float(horizon)); alive = np.ones(reps, bool)
    for t in range(1, horizon + 1):
        S[alive] = np.maximum(0.0, S[alive] + g.poisson(lam, alive.sum()) - k)
        hit = alive & (S >= h)
        out[hit] = t
        alive &= ~hit
        if not alive.any():
            break
    return out


def calibrate_h(l0, k, arl0_target, seed, reps=3000):
    """Chia đôi trên h với số ngẫu nhiên chung (cùng seed) → hàm đơn điệu, xác định."""
    lo, hi = 0.5, 50.0
    for _ in range(16):
        mid = (lo + hi) / 2
        if run_lengths(l0, k, mid, reps, seed).mean() < arl0_target:
            lo = mid
        else:
            hi = mid
    return hi


def run(params: dict, seed: int) -> dict:
    l0 = float(params.get("baseline_rate", 4.0)); l1 = float(params.get("outbreak_rate", 6.0))
    arl0_target = float(params.get("arl0_target", 365.0))
    k = ref_k(l0, l1)
    h = calibrate_h(l0, k, arl0_target, seed)
    arl0 = run_lengths(l0, k, h, 4000, seed + 7)
    arl1 = run_lengths(l1, k, h, 4000, seed + 8)
    # kịch bản: bình thường 200 ngày rồi bùng phát
    g = rng(seed + 9)
    x = np.concatenate([g.poisson(l0, 200), g.poisson(l1, 100)])
    _, alarm = cusum(x, k, h)
    se0 = arl0.std(ddof=1) / np.sqrt(len(arl0))
    checks = {"arl0_meets_target": arl0.mean() >= arl0_target - 3 * se0,
              "arl1_much_shorter": arl1.mean() < arl0.mean() / 10,
              "scenario_alarm_raised": alarm >= 0}
    return envelope("life_cusum", VERSION, {**params, "seed": seed},
                    {"k": k, "h": h, "arl0": float(arl0.mean()), "arl1": float(arl1.mean()),
                     "scenario_alarm_day": alarm, "scenario_change_day": 200}, checks, domain=DOMAIN)
