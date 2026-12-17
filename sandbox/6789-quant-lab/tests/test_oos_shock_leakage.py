"""Luồng 4–6 • Ngoài mẫu theo thời gian • cú sốc thanh khoản & chi phí • rò rỉ dữ liệu / thiên lệch backtest."""

import numpy as np
import pandas as pd
import pytest

from cfpq.backtest import (apply_costs, assert_folds_causal, liquidity_shock, lookahead_probe, sharpe,
                           walk_forward)
from cfpq.core import ModelError
from cfpq.models import garch, hmm, kalman, mc_es
from cfpq.sim import regime_returns


# ---------- Luồng 4: ngoài mẫu theo trình tự thời gian ----------
def test_walk_forward_is_causal_with_embargo():
    folds = list(walk_forward(1000, train=300, test=100, embargo=5))
    assert len(folds) == 6
    assert_folds_causal(folds)
    assert all(f.test.min() - f.train.max() == 6 for f in folds)


def test_overlapping_folds_flagged():
    from cfpq.backtest import Fold
    with pytest.raises(ModelError):
        assert_folds_causal([Fold(np.arange(0, 10), np.arange(5, 15))])


def test_garch_oos_beats_constant_variance_qlike():
    r, _ = garch.simulate(2e-6, 0.10, 0.88, 4000, seed=21)
    tr, te = r[:2500], r[2500:]
    p = garch.fit(tr)
    s2 = garch.filter_var(r, p["mu"], p["omega"], p["alpha"], p["beta"])[2500:]  # 1 bước, chỉ dùng quá khứ
    const = tr.var()
    e2 = (te - p["mu"]) ** 2
    q_g = np.mean(np.log(s2) + e2 / s2)
    q_c = np.mean(np.log(const) + e2 / const)
    assert q_g < q_c


def test_garch_var_kupiec_oos():
    r, _ = garch.simulate(2e-6, 0.08, 0.90, 5000, seed=33)
    p = garch.fit(r[:2500])
    s2 = garch.filter_var(r, p["mu"], p["omega"], p["alpha"], p["beta"])[2500:]
    var99 = -(p["mu"] - 2.326348 * np.sqrt(s2))
    exc = int(np.sum(-r[2500:] > var99))
    kp = mc_es.kupiec_pof(exc, 2500, 0.99)
    assert kp["p_value"] > 0.01, kp


def test_hmm_filtered_oos_detects_crisis():
    P = np.array([[0.98, 0.02], [0.05, 0.95]])
    x, s = hmm.simulate(5000, P, [0.0005, -0.002], [0.007, 0.03], seed=17)
    p = hmm.fit(x[:3000])
    probs = hmm.filtered_probs(x, p)[3000:, 1]
    assert ((probs > 0.5) == (s[3000:] == 1)).mean() > 0.85


# ---------- Luồng 5: cú sốc thanh khoản và chi phí giao dịch ----------
def test_costs_and_liquidity_shock():
    g = np.random.default_rng(0)
    px = 100 * np.exp(np.cumsum(g.normal(0, 0.01, 1000)))
    pos = np.sign(g.normal(size=1000)) * 100
    base = apply_costs(pos, px, spread_bps=5, impact_coef=0.5, adv=1e5)
    sh = apply_costs(pos, px, spread_bps=5, impact_coef=0.5, adv=1e5,
                     shock=liquidity_shock(1000, 400, 100, 8.0))
    assert base["net_pnl"] < base["gross_pnl"]
    assert sh["costs"] > base["costs"] and sh["net_pnl"] < base["net_pnl"]
    assert sh["gross_pnl"] == pytest.approx(base["gross_pnl"])


def test_high_turnover_strategy_destroyed_by_costs():
    """Chiến lược đảo vị thế liên tục trên chuỗi ngẫu nhiên: lãi gộp ~0, lãi ròng âm rõ."""
    g = np.random.default_rng(1)
    px = 100 * np.exp(np.cumsum(g.normal(0, 0.005, 5000)))
    pos = np.where(np.arange(5000) % 2 == 0, 1.0, -1.0) * 10
    out = apply_costs(pos, px, spread_bps=10)
    assert out["net_pnl"] < out["gross_pnl"] - 0.5 * out["costs"]
    assert sharpe(out["net_series"]) < 0


# ---------- Luồng 6: rò rỉ dữ liệu và thiên lệch backtest ----------
def trailing_mean(x):
    return pd.Series(x).rolling(20, min_periods=1).mean().to_numpy()


def centered_mean(x):
    return pd.Series(x).rolling(21, center=True, min_periods=1).mean().to_numpy()


def test_lookahead_probe_detects_centered_window():
    x = np.random.default_rng(2).normal(size=1000)
    assert not lookahead_probe(trailing_mean, x)["leak"]
    assert lookahead_probe(centered_mean, x)["leak"]


def test_global_standardisation_is_leak():
    x = np.random.default_rng(3).normal(size=800).cumsum()
    leaky = lambda z: (z - z.mean()) / z.std()                     # dùng thống kê toàn mẫu
    assert lookahead_probe(leaky, x)["leak"]


def test_hmm_filtered_causal_smoothed_not():
    P = np.array([[0.97, 0.03], [0.05, 0.95]])
    x, _ = hmm.simulate(2000, P, [0, 0], [0.01, 0.03], seed=4)
    p = hmm.fit(x[:1000])
    assert not lookahead_probe(lambda z: hmm.filtered_probs(z, p)[:, 1], x, atol=1e-9)["leak"]


def test_kalman_filter_causal_rts_leaks():
    g = np.random.default_rng(5)
    n = 600
    xs = g.normal(0, 0.01, n)
    y = (1 + np.cumsum(g.normal(0, 0.01, n))) * xs + g.normal(0, 0.01, n)

    def kf(z, smooth=False):
        m = len(z)
        H = np.column_stack([np.zeros(m), xs[:m]])
        out = kalman.kalman_filter(z, H, np.eye(2), np.diag([1e-12, 1e-4]), 1e-4, np.zeros(2), np.eye(2))
        return (kalman.rts_smoother(out) if smooth else out["x_filt"])[:, 1]

    assert not lookahead_probe(kf, y)["leak"]
    assert lookahead_probe(lambda z: kf(z, True), y)["leak"]


def test_future_peeking_signal_is_too_good():
    """Phát hiện thiên lệch: tín hiệu dùng lợi suất ngày mai cho Sharpe phi thực tế; bản trễ đúng thì ~0."""
    r, _ = regime_returns(3000, np.eye(3) * 0.97 + 0.01, seed=6)
    px = 100 * np.exp(np.cumsum(r))
    future = np.sign(np.append(np.diff(np.log(px)), 0.0))          # nhìn trước
    honest = np.sign(np.append(0.0, np.diff(np.log(px))))          # chỉ dùng quá khứ
    s_f = sharpe(apply_costs(future, px, spread_bps=0)["net_series"])
    s_h = sharpe(apply_costs(honest, px, spread_bps=0)["net_series"])
    assert s_f > 10 and abs(s_h) < 2
