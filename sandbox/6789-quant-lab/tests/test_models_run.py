"""Luồng 2 + 3 • 10 module độc lập chạy trên dữ liệu mô phỏng, tái lập theo seed, kiểm chéo thư viện."""

import numpy as np
import pytest
from arch import arch_model

from cfpq.core import STATUS
from cfpq.models import REGISTRY, garch, hmm
from cfpq.sim import regime_returns

FAST = {"mc_es": {"n_sims": 100_000}, "avellaneda_stoikov": {"paths": 200}}


@pytest.mark.parametrize("name", sorted(REGISTRY))
@pytest.mark.parametrize("seed", [11, 2026])
def test_module_checks_pass(name, seed):
    r = REGISTRY[name].run(FAST.get(name, {}), seed)
    failed = [k for k, v in r["checks"].items() if not v]
    assert r["all_checks_pass"], f"{name} seed={seed} failed {failed}: {r['outputs']}"
    assert r["status"] == STATUS and r["live_trading"] is False
    assert len(r["input_sha256"]) == 64 and len(r["output_sha256"]) == 64


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_module_deterministic(name):
    a = REGISTRY[name].run(FAST.get(name, {}), 5)
    b = REGISTRY[name].run(FAST.get(name, {}), 5)
    assert a["output_sha256"] == b["output_sha256"]


def test_garch_matches_arch_package():
    r, _ = garch.simulate(2e-6, 0.08, 0.90, 4000, seed=9)
    mine = garch.fit(r)
    ref = arch_model(r * 100, mean="Constant", vol="GARCH", p=1, q=1, dist="normal", rescale=False).fit(disp="off")
    assert mine["alpha"] == pytest.approx(ref.params["alpha[1]"], abs=0.02)
    assert mine["beta"] == pytest.approx(ref.params["beta[1]"], abs=0.03)
    assert mine["omega"] * 1e4 == pytest.approx(ref.params["omega"], rel=0.35)


def test_garch_recovers_truth():
    r, _ = garch.simulate(2e-6, 0.08, 0.90, 8000, seed=4)
    p = garch.fit(r)
    assert p["alpha"] == pytest.approx(0.08, abs=0.025) and p["beta"] == pytest.approx(0.90, abs=0.035)


def test_hmm_on_three_regime_market():
    P = np.array([[0.97, 0.025, 0.005], [0.04, 0.94, 0.02], [0.02, 0.08, 0.90]])
    x, s = regime_returns(6000, P, seed=8)
    p = hmm.fit(x, k=3)
    assert np.all(np.diff(p["sd"]) > 0)
    assert p["sd"][0] == pytest.approx(0.008, rel=0.2) and p["sd"][2] == pytest.approx(0.045, rel=0.25)
    acc = (hmm.viterbi(x, p) == s).mean()
    assert acc > 0.8
