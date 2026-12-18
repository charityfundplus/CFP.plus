"""P3 • Công thức nâng cấp 87788 • sổ tri thức 366 ngày • kiểm chứng nhiều vòng/lớp/hướng • hàng rào an toàn."""

import hashlib
import pathlib
import time
from datetime import datetime, timedelta, timezone

import pytest

from cfpq.core import ModelError
from cfpq.gw3 import Gateway3
from cfpq.sbt.model import CHAPTER_GROUP
from cfpq.upgrade.ledger import load_jsonl, save_jsonl
from cfpq.upgrade import (BRANCHES, DIMENSIONS, Ledger, classify, day_of_366, level_for, profile, requirements,
                          rollup, support_plan)

ROOT = pathlib.Path(__file__).resolve().parents[1]
ART = hashlib.sha256((ROOT / "evidence" / "model_runs.json").read_bytes()).hexdigest()   # hiện vật thật
T0 = datetime(2026, 12, 18, 9, 0, tzinfo=timezone(timedelta(hours=7)))
VERIFIERS = [("87783-A", "87783"), ("759-PLX", "759"), ("466-Gemini", "466")]
LAYER_ORDER = ["code", "test", "safety", "data", "ethics", "domain"]


def climb(led: Ledger, subject: str, branch: str, dim: str, L: int, start: int = 0):
    """Nộp L bằng chứng, mỗi bằng chứng kiểm ở 3 vòng (3 ngày), 3 người kiểm, lần lượt các lớp."""
    for k in range(start, L):
        ev = led.add_evidence(subject, branch, dim, f"bằng chứng #{k}", ART, f"builder-{branch}", T0 + timedelta(minutes=k))
        for r, (who, sbt) in enumerate(VERIFIERS):
            led.verify(ev["seq"], who, sbt, LAYER_ORDER[(k + r) % len(LAYER_ORDER)], "PASS", T0 + timedelta(days=r, hours=k))


def test_requirements_monotone():
    prev = requirements(1)
    for L in range(2, 10):
        cur = requirements(L)
        for k in ("evidence", "rounds", "verifiers", "verifier_sbts", "layers"):
            assert cur[k] >= prev[k]
        prev = cur
    assert requirements(4)["must_layers"] == ["safety"] and "ethics" in requirements(6)["must_layers"]
    assert requirements(7)["human_governance"] and not requirements(6)["human_governance"]


def test_climb_to_6_then_human_governance_gate(monkeypatch):
    led = Ledger()
    climb(led, "6984", "6789", "thuat_toan", 9)
    r = level_for(led, "6984", "6789", "thuat_toan")
    assert r["level"] == 6 and r["next"]["missing"] == ["human_governance"]
    monkeypatch.delenv("CFPQ_HG_TOKEN", raising=False)
    with pytest.raises(ModelError):
        led.hg_approve("6984", "6789", "thuat_toan", 7, "", T0)          # không có khoá → hệ thống không tự duyệt
    monkeypatch.setenv("CFPQ_HG_TOKEN", "human-held-test-key")
    with pytest.raises(ModelError):
        led.hg_approve("6984", "6789", "thuat_toan", 7, "guess", T0)
    led.hg_approve("6984", "6789", "thuat_toan", 9, "human-held-test-key", T0)
    assert level_for(led, "6984", "6789", "thuat_toan")["level"] == 9
    assert led.verify_chain()


def test_single_round_single_verifier_caps_low():
    led = Ledger()
    for k in range(9):
        ev = led.add_evidence("6984", "6788", "tri_thuc", f"#{k}", ART, "b", T0)
        led.verify(ev["seq"], "87783-A", "87783", "test", "PASS", T0)
    r = level_for(led, "6984", "6788", "tri_thuc")
    assert r["level"] == 1 and {"rounds", "verifiers", "verifier_sbts", "layers"} & set(r["next"]["missing"])


@pytest.mark.parametrize("who,sbt", [("x", "6984"), ("b", "87783")])
def test_no_self_verification(who, sbt):
    led = Ledger()
    ev = led.add_evidence("6984", "6776", "cong_cu", "c", ART, "b", T0)
    with pytest.raises(ModelError, match="Không độc lập"):
        led.verify(ev["seq"], who, sbt, "code", "PASS", T0)


def test_fail_and_revoke_lower_level_but_keep_history():
    led = Ledger()
    climb(led, "6984", "6789", "tu_phuc_hoi", 3)
    assert level_for(led, "6984", "6789", "tu_phuc_hoi")["level"] == 3
    led.verify(1, "275-CPL", "275", "domain", "FAIL", T0 + timedelta(days=5))
    assert level_for(led, "6984", "6789", "tu_phuc_hoi")["level"] == 2
    ev2 = next(e for e in led.entries if e["kind"] == "EVIDENCE" and e["seq"] != 1)
    led.revoke(ev2["seq"], "87783", "hiện vật không tái lập được", T0 + timedelta(days=6))
    assert level_for(led, "6984", "6789", "tu_phuc_hoi")["level"] == 1
    n = len(led.entries)
    assert sum(e["kind"] == "EVIDENCE" for e in led.entries) == 3 and led.verify_chain()   # không xoá gì
    led.entries[0]["claim"] = "sửa lén"
    assert not led.verify_chain() and len(led.entries) == n


@pytest.mark.parametrize("bad", [
    lambda l: l.add_evidence("69a", "6789", "tri_thuc", "c", ART, "b", T0),
    lambda l: l.add_evidence("6984", "9999", "tri_thuc", "c", ART, "b", T0),
    lambda l: l.add_evidence("6984", "6789", "phep_thuat", "c", ART, "b", T0),
    lambda l: l.add_evidence("6984", "6789", "tri_thuc", "c", "abc", "b", T0),
    lambda l: l.add_evidence("6984", "6789", "tri_thuc", "  ", ART, "b", T0),
])
def test_evidence_validation(bad):
    with pytest.raises(ModelError):
        bad(Ledger())


def test_366_day_calendar_vietnam_time():
    assert day_of_366(datetime(2028, 12, 31, 12, tzinfo=timezone.utc)) == 366                 # năm nhuận
    assert day_of_366(datetime(2026, 12, 31, 18, tzinfo=timezone.utc)) == 1                   # đã sang 1/1 giờ VN
    assert day_of_366(datetime(2026, 1, 1, 16, 59, tzinfo=timezone.utc)) == 1


def test_profile_weakest_branch_and_mutual_support_into_gw3():
    led = Ledger()
    climb(led, "6984", "6789", "thuat_toan", 5)
    climb(led, "6984", "6788", "thuat_toan", 4)
    climb(led, "6984", "6776", "thuat_toan", 1)
    prof = profile(led, "6984")
    assert prof["grid"]["thuat_toan"] == {"6789": 5, "6788": 4, "6776": 1}
    assert prof["sbt_level"]["thuat_toan"] == 1 and prof["overall"] == 0
    plan = support_plan(prof)
    assert plan == [{"subject": "6984", "dimension": "thuat_toan", "mentor_branch": "6789", "learner_branch": "6776",
                     "from_level": 1, "target_level": 2, "idem_key": "SUPPORT-6984-thuat_toan-6776-L2"}]
    gw = Gateway3()
    for p in plan + plan:                                                  # gửi hai lần → chỉ một việc
        gw.submit("selftest", p["subject"], {"seed": 1, "params": p}, idem_key=p["idem_key"], branch=p["mentor_branch"])
    assert gw.status()["counts"]["QUEUED"] == 1


def test_guard():
    assert classify("add_test", True, True)["decision"] == "SELF_ALLOWED"
    assert classify("add_test", True, False)["decision"] == "DENY_TESTS"
    assert classify("add_model", None, True)["decision"] == "DENY_TESTS"
    for a in ("grant_permission", "spend_money", "assign_new_id", "delete_data", "merge_main", "modify_guard",
              "deploy_production", "enable_qpu", "enable_live_trading", "approve_level_7_plus", "ack_final"):
        assert classify(a, True, True)["decision"] == "HUMAN_GOVERNANCE_REQUIRED"
    assert classify("self_replicate_outside_sandbox", True, True)["decision"] == "DENY_UNKNOWN"


def test_rollup_5_nhom_and_scale_24900():
    led = Ledger()
    real = ["0123456789", "1", "2", "6984", "7", "9"]                       # ID có trang trong kho
    for s in real[:3]:
        for b in BRANCHES:
            for d in DIMENSIONS:
                climb(led, s, b, d, 1)
    r = rollup(led, real, group_of=lambda s: CHAPTER_GROUP[s[0]])
    assert r["level_distribution"] == {0: 3, 1: 3}
    assert set(r["by_group"]) == {"000", "135", "246", "789"}
    synth = [f"{a:03d}{b}{c}" for a in range(249) for b in range(10) for c in range(10)]
    t = time.perf_counter()
    big = rollup(led, synth + real, group_of=lambda s: CHAPTER_GROUP[s[0]])
    assert big["subjects"] == 24_906 and time.perf_counter() - t < 10


def test_ledger_persist_roundtrip_no_overwrite(tmp_path):
    led = Ledger()
    climb(led, "6984", "6789", "cong_cu", 2)
    f = tmp_path / "ledger.jsonl"
    save_jsonl(led, f)
    with pytest.raises(ModelError):
        save_jsonl(led, f)
    back = load_jsonl(f)
    assert level_for(back, "6984", "6789", "cong_cu")["level"] == 2
    lines = f.read_text(encoding="utf-8").splitlines()
    f2 = tmp_path / "bad.jsonl"
    f2.write_text("\n".join([lines[0].replace("bằng chứng #0", "giả")] + lines[1:]), encoding="utf-8")
    with pytest.raises(ModelError, match="hỏng"):
        load_jsonl(f2)


def test_upgrade_api_readonly():
    from fastapi.testclient import TestClient
    from cfpq.api import create_app
    c = TestClient(create_app("t"))
    H = {"Authorization": "Bearer t"}
    f = c.get("/upgrade/formula", headers=H).json()
    assert len(f["dimensions"]) == 8 and f["levels"]["7"]["human_governance"] is True
    assert c.get("/upgrade/guard/merge_main", headers=H).json()["decision"] == "HUMAN_GOVERNANCE_REQUIRED"
    assert c.get("/upgrade/guard/add_test?tests_before=true&tests_after=true", headers=H).json()["decision"] == "SELF_ALLOWED"
