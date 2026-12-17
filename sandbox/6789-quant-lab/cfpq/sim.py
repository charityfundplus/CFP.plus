"""Mô phỏng dữ liệu thị trường và các trạng thái (regime). Toàn bộ là DỮ LIỆU GIẢ LẬP."""

from __future__ import annotations

import numpy as np

from .core import ModelError, rng

# Trạng thái thị trường chuẩn hoá (lợi suất ngày): mu, sigma
REGIMES = {
    "calm": (0.0004, 0.008),
    "volatile": (0.0000, 0.020),
    "crisis": (-0.0020, 0.045),
}


def regime_returns(n: int, trans: np.ndarray, regimes=("calm", "volatile", "crisis"),
                   seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Chuỗi lợi suất chuyển trạng thái Markov. Trả về (returns, states)."""
    P = np.asarray(trans, float)
    k = len(regimes)
    if P.shape != (k, k) or np.any(P < 0) or not np.allclose(P.sum(1), 1.0):
        raise ModelError("Ma trận chuyển trạng thái phải vuông, không âm, tổng hàng = 1")
    g = rng(seed)
    mus = np.array([REGIMES[r][0] for r in regimes])
    sig = np.array([REGIMES[r][1] for r in regimes])
    s = np.empty(n, int)
    s[0] = 0
    u = g.random(n)
    cum = P.cumsum(1)
    for t in range(1, n):
        s[t] = min(int(np.searchsorted(cum[s[t - 1]], u[t])), k - 1)
    r = mus[s] + sig[s] * g.standard_normal(n)
    return r, s


def l1_book(n: int, depth: float = 50.0, tick: float = 0.01, impact: float | None = None,
            seed: int = 0) -> dict[str, np.ndarray]:
    """Sổ lệnh cấp 1 (bid/ask + khối lượng). Giá giữa dịch theo OFI với hệ số đã biết.

    impact: hệ số ẩn của bộ mô phỏng (mặc định tick/depth) — không phải β hồi quy OFI.
    Trả về dict các mảng: bid, ask, qb, qa và 'true_beta' (hệ số ẩn).
    """
    if depth <= 0 or tick <= 0:
        raise ModelError("depth, tick phải > 0")
    g = rng(seed)
    beta = tick / depth if impact is None else impact
    bid = np.empty(n); ask = np.empty(n); qb = np.empty(n); qa = np.empty(n)
    mid = 100.0
    bid[0], ask[0] = mid - tick / 2, mid + tick / 2
    qb[0] = qa[0] = depth
    latent = 0.0
    for t in range(1, n):
        # dòng lệnh ngẫu nhiên tác động lên khối lượng hai phía
        db = g.normal(0, depth * 0.3)
        da = g.normal(0, depth * 0.3)
        nb = qb[t - 1] + db
        na = qa[t - 1] + da
        latent += beta * (db - da) + g.normal(0, tick * 0.05)
        shift = np.round(latent / tick) * tick
        latent -= shift
        if shift != 0:
            mid += shift
            nb = abs(g.normal(depth, depth * 0.2))
            na = abs(g.normal(depth, depth * 0.2))
        bid[t], ask[t] = mid - tick / 2, mid + tick / 2
        qb[t], qa[t] = max(nb, 1.0), max(na, 1.0)
    return {"bid": bid, "ask": ask, "qb": qb, "qa": qa, "true_beta": np.array(beta)}
