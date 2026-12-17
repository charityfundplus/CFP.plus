"""P1 • Ứng dụng ngoài tài chính • hợp đồng cfp-gateway • phân loại năng lực tính toán."""

import math

import numpy as np
import pytest
from pydantic import BaseModel, Field

from cfpq.core import COMPUTE_CLASSES, ModelError, envelope
from cfpq.domains import REGISTRY, community_queue as cq, health_seir as seir, life_cusum as lc, space_orbit as so
from cfpq.gateway_adapter import ALL_MODELS, executor_registration, handle_work_order


# Bản sao trường của cfp-gateway main.py @ f530739cf7f53e8b6043d1633a95e27657b58481 (v0.5.7)
class GatewayExecutorResult(BaseModel):
    work_order_id: str = Field(min_length=1)
    status: str
    output: dict = Field(default_factory=dict)
    evidence: list[dict] = Field(default_factory=list)
    notes: str | None = None


class GatewayExecutorRegistration(BaseModel):
    executor_id: str = Field(min_length=1)
    name: str
    provider: str
    capabilities: list[str] = Field(default_factory=list)


@pytest.mark.parametrize("name", sorted(REGISTRY))
@pytest.mark.parametrize("seed", [11, 2026])
def test_domain_module_checks_pass(name, seed):
    r = REGISTRY[name].run({}, seed)
    assert r["all_checks_pass"], {k: v for k, v in r["checks"].items() if not v}
    assert r["domain"] != "finance" and r["compute_class"] == "CLASSICAL"


@pytest.mark.parametrize("fn", [
    lambda: seir.simulate(0.5, 0.2, 0.1, 100, [90, 0, 5, 0], 10),       # tổng ≠ N
    lambda: seir.simulate(-0.1, 0.2, 0.1, 100, [99, 0, 1, 0], 10),
    lambda: cq.erlang_c(10, 2, 5),                                      # ρ = 1
    lambda: lc.ref_k(5, 4),
    lambda: so.elements_to_state(7000, 1.2, 0, 0, 0, 0),                # hyperbol
    lambda: so.run({"a_km": 6000}, 1),                                  # dưới mặt đất
])
def test_domain_invalid_rejected(fn):
    with pytest.raises(ModelError):
        fn()


def test_seir_r0_below_one_no_epidemic():
    assert seir.final_size(0.9) == 0.0
    t, y = seir.simulate(0.09, 0.2, 0.1, 1e6, [1e6 - 10, 0, 10, 0], 400)
    assert y[3, -1] < 200


def test_erlang_c_single_server_equals_mm1():
    lam, mu = 3.0, 5.0
    assert cq.erlang_c(lam, mu, 1) == pytest.approx(lam / mu)          # M/M/1: P(chờ) = ρ
    assert cq.wq(lam, mu, 1) == pytest.approx(lam / (mu * (mu - lam)))


def test_orbit_period_formula():
    a = 42164.0
    assert 2 * math.pi * math.sqrt(a ** 3 / so.MU) / 3600 == pytest.approx(23.934, abs=1e-3)  # địa tĩnh


def test_qpu_lane_disabled_and_classes_known():
    assert COMPUTE_CLASSES == ("CLASSICAL", "QUANTUM_SIMULATION", "HYBRID_SIMULATION", "QPU")
    with pytest.raises(ModelError):
        envelope("x", "1", {}, {}, {"ok": True}, compute_class="QPU")
    with pytest.raises(ModelError):
        envelope("x", "1", {}, {}, {"ok": True}, compute_class="QUANTUM_ADVANTAGE")


def test_gateway_registration_matches_contract():
    reg = GatewayExecutorRegistration(**executor_registration())
    assert len([c for c in reg.capabilities if c.startswith("model:")]) == len(ALL_MODELS) == 15


def test_gateway_work_order_never_completed():
    wo = {"work_order_id": "WO-6789-T1", "source": "CMP", "target": "6789", "task": "health_seir",
          "payload": {"owner_id": "6789", "seed": 3, "params": {}}, "required_capability": "cfp.compute.sandbox"}
    out = GatewayExecutorResult(**handle_work_order(wo))
    # Gateway chỉ ghi COMPLETED khi status ∈ {PASS, COMPLETED, SUCCESS} → phải luôn tránh (không tự ACK)
    assert out.status == "REVIEW_REQUIRED" and out.status.upper() not in {"PASS", "COMPLETED", "SUCCESS"}
    assert out.output["all_checks_pass"] and any(e["type"] == "contract" for e in out.evidence)


@pytest.mark.parametrize("bad", [
    {"target": "9999"}, {"task": "rm_rf"}, {"payload": {"owner_id": "abc", "seed": 1}},
    {"payload": {"owner_id": "6789", "seed": -1}}, {"extra_field": 1},
])
def test_gateway_bad_work_orders_blocked(bad):
    wo = {"work_order_id": "WO-BAD", "target": "6789", "task": "kyle", "payload": {"owner_id": "6789", "seed": 1}}
    wo.update(bad)
    out = GatewayExecutorResult(**handle_work_order(wo))
    assert out.status == "BLOCKED"
