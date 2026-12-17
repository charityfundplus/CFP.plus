"""Kiểm định ngoài mẫu theo thời gian • chống rò rỉ dữ liệu • chi phí giao dịch • cú sốc thanh khoản."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterator

import numpy as np

from .core import ModelError


@dataclass(frozen=True)
class Fold:
    train: np.ndarray
    test: np.ndarray


def walk_forward(n: int, train: int, test: int, step: int | None = None, embargo: int = 0,
                 expanding: bool = True) -> Iterator[Fold]:
    """Chia theo trình tự thời gian. Mọi chỉ số train < mọi chỉ số test, có khoảng cách embargo."""
    if min(train, test) <= 0 or embargo < 0 or n < train + embargo + test:
        raise ModelError("Tham số walk-forward không hợp lệ")
    step = test if step is None else step
    start = 0
    end_train = train
    while end_train + embargo + test <= n:
        tr = np.arange(start, end_train)
        te = np.arange(end_train + embargo, end_train + embargo + test)
        yield Fold(tr, te)
        end_train += step
        if not expanding:
            start += step


def assert_folds_causal(folds: list[Fold]) -> None:
    for f in folds:
        if f.train.max() >= f.test.min():
            raise ModelError("Rò rỉ: dữ liệu train chồng lên hoặc đi sau dữ liệu test")


def lookahead_probe(feature_fn: Callable[[np.ndarray], np.ndarray], x: np.ndarray,
                    checkpoints: int = 8, atol: float = 1e-10) -> dict:
    """Phát hiện nhìn trước (look-ahead): đặc trưng tại t tính trên x[:t+1] phải bằng tính trên toàn chuỗi.

    Nếu khác → hàm đặc trưng dùng dữ liệu tương lai. Trả về {'leak': bool, 'max_diff': float}.
    """
    full = np.asarray(feature_fn(x), float)
    n = len(x)
    idx = np.unique(np.linspace(n // 4, n - 2, checkpoints).astype(int))
    worst = 0.0
    for t in idx:
        part = np.asarray(feature_fn(x[: t + 1]), float)
        a, b = part[t], full[t]
        if np.isnan(a) and np.isnan(b):
            continue
        worst = max(worst, float(np.nanmax(np.abs(np.atleast_1d(a - b)))))
    return {"leak": bool(worst > atol), "max_diff": worst, "checkpoints": idx.tolist()}


def apply_costs(positions: np.ndarray, prices: np.ndarray, spread_bps: float = 5.0,
                impact_coef: float = 0.0, adv: float | None = None,
                shock: np.ndarray | None = None) -> dict:
    """PnL ròng sau chi phí: nửa spread + tác động căn bậc hai (impact_coef·σ·sqrt(|Δq|/ADV)).

    shock: mảng hệ số nhân chi phí theo thời gian (ví dụ 5.0 trong giai đoạn cú sốc thanh khoản).
    Vị thế tại t được giữ từ t đến t+1 (không nhìn trước).
    """
    q = np.asarray(positions, float)
    p = np.asarray(prices, float)
    if q.shape != p.shape:
        raise ModelError("positions và prices phải cùng độ dài")
    mult = np.ones_like(p) if shock is None else np.asarray(shock, float)
    dq = np.abs(np.diff(q, prepend=0.0))
    ret = np.diff(p, append=p[-1])  # pnl giữ vị thế q_t qua [t, t+1]
    gross = q * ret
    half_spread = 0.5 * spread_bps * 1e-4 * p * dq * mult
    impact = np.zeros_like(p)
    if impact_coef > 0:
        if not adv or adv <= 0:
            raise ModelError("Cần ADV > 0 khi dùng impact")
        sig = np.std(np.diff(np.log(p))) if len(p) > 2 else 0.0
        impact = impact_coef * sig * p * dq * np.sqrt(dq / adv) * mult
    cost = half_spread + impact
    net = gross - cost
    return {"gross_pnl": float(gross.sum()), "costs": float(cost.sum()), "net_pnl": float(net.sum()),
            "turnover": float(dq.sum()), "net_series": net}


def liquidity_shock(n: int, start: int, length: int, multiplier: float = 5.0) -> np.ndarray:
    m = np.ones(n)
    if multiplier < 1:
        raise ModelError("Hệ số cú sốc phải ≥ 1")
    m[start:start + length] = multiplier
    return m


def sharpe(x: np.ndarray, periods: int = 252) -> float:
    x = np.asarray(x, float)
    s = x.std(ddof=1)
    return float(np.sqrt(periods) * x.mean() / s) if s > 0 else 0.0
