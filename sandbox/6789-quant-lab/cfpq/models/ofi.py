"""Order Flow Imbalance (Cont, Kukanov & Stoikov 2014).

e_n = 1{Pb_n ≥ Pb_{n-1}} qb_n − 1{Pb_n ≤ Pb_{n-1}} qb_{n-1} − 1{Pa_n ≤ Pa_{n-1}} qa_n + 1{Pa_n ≥ Pa_{n-1}} qa_{n-1}
OFI_k = Σ_{n∈k} e_n;  ΔP_k = β·OFI_k + ε_k, kỳ vọng β ≈ c/độ sâu.
Ước lượng: OLS (statsmodels) sai số HAC; kiểm định ngoài mẫu theo walk-forward.
Chống rò rỉ: OFI của khoảng k chỉ dùng cập nhật trong khoảng k; dự báo kỳ sau chỉ dùng OFI_k.
"""

from __future__ import annotations

import numpy as np
import statsmodels.api as sm

from ..backtest import walk_forward
from ..core import ModelError, envelope
from ..sim import l1_book

VERSION = "1.0.0"


def ofi_events(bid, ask, qb, qa) -> np.ndarray:
    bid, ask, qb, qa = map(lambda a: np.asarray(a, float), (bid, ask, qb, qa))
    if not (len(bid) == len(ask) == len(qb) == len(qa)) or np.any(ask < bid):
        raise ModelError("Dữ liệu L1 không hợp lệ (độ dài lệch hoặc ask < bid)")
    e = np.zeros(len(bid))
    e[1:] = ((bid[1:] >= bid[:-1]) * qb[1:] - (bid[1:] <= bid[:-1]) * qb[:-1]
             - (ask[1:] <= ask[:-1]) * qa[1:] + (ask[1:] >= ask[:-1]) * qa[:-1])
    return e


def aggregate(e, mid, bucket: int):
    """Khoảng k gồm sự kiện (k·b, (k+1)·b]; ΔP_k = mid[(k+1)b] − mid[k·b]. Không chồng lấn."""
    if bucket < 1:
        raise ModelError("bucket phải ≥ 1")
    k = (len(e) - 1) // bucket
    if k < 30:
        raise ModelError("Quá ít khoảng để hồi quy")
    O = e[1: k * bucket + 1].reshape(k, bucket).sum(1)
    edges = np.arange(k + 1) * bucket
    dP = mid[edges[1:]] - mid[edges[:-1]]
    return O, dP


def fit_impact(O, dP) -> dict:
    X = sm.add_constant(O)
    res = sm.OLS(dP, X).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    return {"alpha": float(res.params[0]), "beta": float(res.params[1]), "beta_se": float(res.bse[1]),
            "r2": float(res.rsquared)}


def run(params: dict, seed: int) -> dict:
    n = int(params.get("n", 60_000)); depth = float(params.get("depth", 50.0)); bucket = int(params.get("bucket", 50))
    book = l1_book(n, depth=depth, seed=seed)
    e = ofi_events(book["bid"], book["ask"], book["qb"], book["qa"])
    mid = (book["bid"] + book["ask"]) / 2
    O, dP = aggregate(e, mid, bucket)
    full = fit_impact(O, dP)
    oos_r2 = []
    for f in walk_forward(len(O), train=len(O) // 3, test=len(O) // 6):
        m = fit_impact(O[f.train], dP[f.train])
        pred = m["alpha"] + m["beta"] * O[f.test]
        ss = np.sum((dP[f.test] - dP[f.test].mean()) ** 2)
        oos_r2.append(1 - np.sum((dP[f.test] - pred) ** 2) / ss)
    # Dự đoán lý thuyết kiểm chứng được: β tỷ lệ nghịch độ sâu (β·D ≈ hằng số c).
    # Ghi chú: hệ số 'latent' của bộ mô phỏng KHÔNG phải β hồi quy, vì OFI còn gồm sự kiện làm mới hàng đợi khi giá nhảy.
    book2 = l1_book(n, depth=2 * depth, seed=seed)
    O2, dP2 = aggregate(ofi_events(book2["bid"], book2["ask"], book2["qb"], book2["qa"]),
                        (book2["bid"] + book2["ask"]) / 2, bucket)
    beta2 = fit_impact(O2, dP2)["beta"]
    ratio = full["beta"] / beta2
    checks = {"beta_positive": full["beta"] > 0,
              "beta_inverse_depth_scaling": 1.8 < ratio < 2.2,
              "oos_r2_positive": float(np.mean(oos_r2)) > 0}
    return envelope("ofi", VERSION, {**params, "seed": seed},
                    {**full, "c_equals_beta_times_depth": full["beta"] * depth, "beta_at_2x_depth": beta2,
                     "depth_ratio_beta": ratio, "oos_r2_mean": float(np.mean(oos_r2)), "n_buckets": len(O)},
                    checks)
