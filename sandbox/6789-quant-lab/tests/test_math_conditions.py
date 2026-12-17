"""Luồng 1 • Kiểm chứng phương trình và điều kiện toán học."""

import numpy as np
import pytest
from scipy import stats

from cfpq.core import ModelError
from cfpq.models import (almgren_chriss as ac, avellaneda_stoikov as asx, bayes, garch, hawkes, hmm,
                         kalman, kyle, mc_es, ofi)


# --- Điều kiện tham số bị vi phạm phải bị từ chối ---
@pytest.mark.parametrize("fn", [
    lambda: garch.check_params(1e-6, 0.5, 0.5),             # α+β = 1
    lambda: garch.check_params(-1, 0.1, 0.8),
    lambda: hawkes.check_params(0.5, 1.0, 1.0),             # α/β = 1
    lambda: hawkes.check_params(0.0, 0.1, 1.0),
    lambda: mc_es.run({"alpha": 0.4}, 1),
    lambda: mc_es.run({"cov": [[1, 2], [2, 1]]}, 1),        # không PSD
    lambda: mc_es.run({"dist": "t", "df": 2}, 1),
    lambda: kyle.equilibrium(0, 1),
    lambda: asx.quotes(100, 0, 0, 1, 0, 1, 1),
    lambda: asx.simulate(A=500, n=100, paths=1),           # A·dt > 1
    lambda: ac.trajectory(1e6, 1, 10, 1, 1e-9, 1e-6, 1e-6),  # η̃ ≤ 0
    lambda: bayes.NIG([0], [[0.0]]),
    lambda: kalman.kalman_filter([1.0], [[1.0]], [[1]], [[-1]], 1, [0], [[1]]),
    lambda: hmm.fit(np.zeros(10), 2),
    lambda: ofi.ofi_events([1, 2], [0, 3], [1, 1], [1, 1]),  # ask < bid
])
def test_invalid_params_rejected(fn):
    with pytest.raises(ModelError):
        fn()


def test_mc_es_normal_closed_form():
    v, es = mc_es.analytic_es(0.0, 1.0, 0.975)
    assert v == pytest.approx(1.959964, abs=1e-5)
    assert es == pytest.approx(stats.norm.pdf(1.959964) / 0.025, abs=1e-4)  # ≈ 2.3378


def test_mc_es_t_closed_form_vs_numeric():
    df, a = 5.0, 0.99
    _, es = mc_es.analytic_es(0.0, 1.0, a, "t", df)
    s = np.sqrt((df - 2) / df)
    q = np.linspace(a, 1 - 1e-9, 200_001)
    numeric = s * np.trapezoid(stats.t.ppf(q, df), q) / (1 - a)
    assert es == pytest.approx(numeric, rel=2e-3)


def test_mc_es_t_simulation_matches_analytic():
    r = mc_es.run({"dist": "t", "df": 4, "n_sims": 1_000_000}, 7)
    assert r["checks"]["es_matches_analytic_4se"]


def test_garch_forecast_converges_to_longrun():
    r, _ = garch.simulate(1e-6, 0.1, 0.85, 2000, seed=3)
    p = {"mu": 0.0, "omega": 1e-6, "alpha": 0.1, "beta": 0.85}
    fc = garch.forecast(r, p, 500)
    assert fc[-1] == pytest.approx(1e-6 / 0.05, rel=1e-6)


def test_hawkes_loglik_poisson_special_case():
    t = np.sort(np.random.default_rng(0).uniform(0, 100, 300))
    ll = hawkes.loglik((3.0, 0.0, 1.0), t, 100.0)
    assert ll == pytest.approx(300 * np.log(3.0) - 300.0, rel=1e-12)


def test_kyle_equilibrium_values():
    eq = kyle.equilibrium(4.0, 10.0)
    assert eq["beta"] == pytest.approx(5.0) and eq["lambda"] == pytest.approx(0.1)
    assert eq["insider_profit"] == pytest.approx(10.0) and eq["posterior_var"] == pytest.approx(2.0)


def test_as_reservation_and_spread():
    bid, ask, r, spr = asx.quotes(100, 3, 0.0, 1.0, 0.1, 2.0, 1.5)
    assert r == pytest.approx(100 - 3 * 0.1 * 4.0)
    assert spr == pytest.approx(0.1 * 4.0 + 20 * np.log1p(0.1 / 1.5))
    assert ask - bid == pytest.approx(spr)


def test_ac_zero_risk_aversion_is_twap_and_kappa_relation():
    x = ac.trajectory(1e6, 5, 50, 0.95, 2.5e-6, 2.5e-7, 0.0)
    assert np.allclose(np.diff(x), -1e6 / 50)
    x2 = ac.trajectory(1e6, 5, 50, 0.95, 2.5e-6, 2.5e-7, 1e-5)
    assert x2[0] == pytest.approx(1e6) and abs(x2[-1]) < 1e-6 and np.all(np.diff(x2) < 0)
    # risk-averse bán nhanh hơn TWAP ở đầu kỳ
    assert x2[1] < x[1]


def test_bayes_predictive_is_student_t():
    m = bayes.NIG(np.zeros(1), np.eye(1), 3.0, 2.0)
    d = m.predictive(np.array([1.0]))
    assert d.dist.name == "t" and d.kwds["df"] == pytest.approx(6.0)
    assert d.kwds["scale"] == pytest.approx(np.sqrt(2 / 3 * 2))


def test_kalman_static_equals_ols():
    g = np.random.default_rng(1)
    n = 400
    X = np.column_stack([np.ones(n), g.normal(size=n)])
    y = X @ [0.3, -1.2] + g.normal(0, 0.5, n)
    kf = kalman.kalman_filter(y, X, np.eye(2), np.zeros((2, 2)), 0.25, np.zeros(2), np.eye(2) * 1e8)
    ols = np.linalg.lstsq(X, y, rcond=None)[0]
    assert np.allclose(kf["x_filt"][-1], ols, atol=1e-5)


def test_ofi_event_formula_cases():
    # bid tăng: +qb_n ; ask giữ: −qa_n + qa_{n−1}
    e = ofi.ofi_events([10, 11], [12, 12], [5, 7], [4, 6])
    assert e[1] == 7 - 6 + 4


def test_rts_smoother_equals_joint_gaussian_posterior():
    """RTS phải trùng khớp tuyệt đối với hậu nghiệm Gauss đồng thời (tính bằng đại số tuyến tính trực tiếp)."""
    g = np.random.default_rng(0)
    n, q, r = 30, 1e-2, 1e-2
    x = g.normal(0, 1, n)
    beta = 1 + np.cumsum(g.normal(0, np.sqrt(q), n))
    y = beta * x + g.normal(0, np.sqrt(r), n)
    kf = kalman.kalman_filter(y, x[:, None], np.eye(1), [[q]], r, [1.0], [[1.0]])
    xs = kalman.rts_smoother(kf)[:, 0]
    L = np.tril(np.ones((n, n)))
    Cov = np.ones((n, n)) + L @ L.T * q
    Hm = np.diag(x)
    mean = 1 + Cov @ Hm.T @ np.linalg.solve(Hm @ Cov @ Hm.T + r * np.eye(n), y - x)
    assert np.allclose(xs, mean, atol=1e-10)
