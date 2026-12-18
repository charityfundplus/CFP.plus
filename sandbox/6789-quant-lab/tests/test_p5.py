"""P5 • tự vận hành • phân định dữ liệu/quyền theo ID • ba lớp định danh • tách 87783 • nhân bản theo nhiệm vụ."""

import hashlib
import json
import pathlib
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from cfpq.core import ModelError
from cfpq.gw3 import Gateway3, drain
from cfpq.ops import format_report, locate, run_cycle
from cfpq.sbt import Member, SieuBoTam, TeamSieuBoTam, spawn_mission_team
from cfpq.upgrade import level_for
from cfpq.upgrade.service import UpgradeService, load_registry

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
VN = timezone(timedelta(hours=7))
T0 = datetime(2026, 12, 18, 9, tzinfo=VN)
ART = hashlib.sha256(b"a").hexdigest()
HG = "hg-test-key"
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}


@pytest.fixture(scope="module")
def registry():
    return load_registry(REPO, ROOT / "config" / "governance_codes.json")


@pytest.fixture
def svc(tmp_path, registry, monkeypatch):
    monkeypatch.setenv("CFPQ_HG_KEY", HG)
    s = UpgradeService(tmp_path / "u.db", registry)
    s.tok = {
        "b6789": s.register_agent(HG, "builder-6789", "builder", "6789", ["submit:6789", "submit:6788", "submit:6776"],
                                  scope=["6789"]),
        "b6984": s.register_agent(HG, "builder-6984", "builder", "6984", ["submit:6789"], scope=["6984"]),
        "codex1": s.register_agent(HG, "A2-codex1", "Codex 1", "691183", ["verify:code"], entity_ref="691183"),
        "codex2": s.register_agent(HG, "A3-codex2", "Codex 2", "691183", ["verify:code", "verify:test"],
                                   entity_ref="691183"),
        "gemini": s.register_agent(HG, "A1-gemini", "Gemini", "466", ["verify:code", "verify:domain"],
                                   entity_ref="691141"),
        "lead": s.register_agent(HG, "L-87783", "87783", "87783", ["verify:safety", "verify:ethics", "revoke"]),
    }
    return s


# ---------- mục 4: dữ liệu và quyền phân định theo ID ----------
def test_data_partitioned_by_id(svc):
    svc.submit_evidence(svc.tok["b6789"], "6789", "6789", "tri_thuc", "c", ART, T0)
    with pytest.raises(ModelError, match="phân định theo ID"):
        svc.submit_evidence(svc.tok["b6789"], "6984", "6789", "tri_thuc", "c", ART, T0)
    with pytest.raises(ModelError, match="phân định theo ID"):
        svc.submit_evidence(svc.tok["b6984"], "6789", "6789", "tri_thuc", "c", ART, T0)
    svc.submit_evidence(svc.tok["b6984"], "6984", "6789", "tri_thuc", "c", ART, T0)


def test_scope_must_exist_and_agent_id_not_numeric(svc):
    with pytest.raises(ModelError):
        svc.register_agent(HG, "x", "x", "466", ["verify:code"], scope=["999999999999"])
    with pytest.raises(ModelError, match="chữ số"):
        svc.register_agent(HG, "12345", "x", "466", ["verify:code"])
    with pytest.raises(ModelError, match="entity_ref"):
        svc.register_agent(HG, "x", "x", "466", ["verify:code"], entity_ref="999999999999")


# ---------- mục 7: ID Số chủ thể ≠ định danh phiên ≠ quyền kỹ thuật ----------
def test_identity_layers_and_two_sessions_one_subject(svc):
    t = svc.tok
    s1 = svc.start_session(t["codex1"], T0)
    s2 = svc.start_session(t["codex2"], T0)
    assert s1.startswith("S-") and not s1.isdigit() and s1 != s2
    assert s1 not in svc.registry and s2 not in svc.registry                # phiên không trùng ID Số
    with pytest.raises(ModelError, match="Phiên"):
        svc.verify(t["codex2"], 1, "code", "PASS", T0, session=s1)          # dùng phiên của tác nhân khác
    seqs = [svc.submit_evidence(t["b6789"], "6789", "6789", "thuat_toan", f"#{k}", ART, T0)["seq"] for k in range(4)]
    for k, q in enumerate(seqs):
        svc.verify(t["codex1"], q, "code", "PASS", T0 + timedelta(days=k % 2), session=s1)
        svc.verify(t["codex2"], q, "test", "PASS", T0 + timedelta(days=1), session=s2)
        svc.verify(t["lead"], q, "safety", "PASS", T0 + timedelta(days=1))
    r = level_for(svc.ledger, "6789", "6789", "thuat_toan")
    # Codex 1 + Codex 2 chung ID 691183 → tính là MỘT hướng; cùng 87783 là hai hướng → đạt cấp 4 nhờ 87783, không nhờ hai phiên
    assert r["have"]["verifier_sbts"] == 2 and r["level"] == 4
    assert any(e.get("session") == s1 for e in svc.ledger.entries)
    raw = svc.ledger.db.execute("SELECT group_concat(token_sha256) FROM agents").fetchone()[0]
    assert all(tok not in raw for tok in t.values())


def test_same_entity_cannot_verify_its_own_submission(svc, monkeypatch):
    tok = svc.register_agent(HG, "codex-builder", "Codex builder", "691183", ["submit:6776", "verify:test"],
                             scope=["6789"], entity_ref="691183")
    q = svc.submit_evidence(tok, "6789", "6776", "cong_cu", "c", ART, T0)["seq"]
    with pytest.raises(ModelError, match="cùng chủ thể hoặc cùng thực thể"):
        svc.verify(svc.tok["codex2"], q, "test", "PASS", T0)


# ---------- mục 8: tách 87783, bên xây dựng không tự nghiệm thu ----------
def test_acceptance_requires_87783_and_never_self_accepts(svc):
    t = svc.tok
    q = svc.submit_evidence(t["b6789"], "6789", "6789", "tri_thuc", "c", ART, T0)["seq"]
    assert svc.acceptance_status("6789")["status"] == "NOT_READY"
    svc.verify(t["gemini"], q, "domain", "PASS", T0)
    a = svc.acceptance_status("6789")
    assert a["status"] == "NOT_READY" and "87783" in a["missing"][0]["why"]
    svc.verify(t["lead"], q, "safety", "PASS", T0)
    a = svc.acceptance_status("6789")
    assert a["status"] == "READY_FOR_HUMAN_GOVERNANCE" and a["builder_self_acceptance_possible"] is False
    assert "ACCEPTED" not in json.dumps(a).replace("_ACCEPTANCE", "")


def test_agent_config_v2_registry_reconciliation(registry):
    cfg = json.loads((ROOT / "config" / "agents_wo_6789_qlab.json").read_text(encoding="utf-8"))
    nine = [a for a in cfg["agents"] if a["slot"].startswith("A")]
    lead = [a for a in cfg["agents"] if a["slot"] == "LEAD"]
    assert len(nine) == 9 and len(lead) == 1 and lead[0]["sbt_id"] == "87783"
    assert all(a["sbt_id"] != "87783" for a in nine)                         # 87783 tách khỏi 9 tác nhân
    for a in cfg["agents"]:
        assert a["entity_ref"] is None or a["entity_ref"] in registry
        assert a["entity_ref"] != "691121"                                    # bên xây dựng (Claude) bị loại
        assert a["scope_submit"] == []
    codex = [a for a in nine if a["slot"] in ("A2", "A3")]
    assert {a["entity_ref"] for a in codex} == {"691183"} and {a["proposed_sbt_id"] for a in codex} == {"691183"}
    assert sorted(a["slot"] for a in nine if a["entity_ref"] is None) == ["A4", "A6", "A9"]


# ---------- mục 2: nhân bản theo nhiệm vụ, ba nhánh ngang quyền ----------
def test_spawn_mission_team_equal_branches():
    base = TeamSieuBoTam(SieuBoTam("6984", dict(LEADS)), {b: [Member(f"{b}-s1", "hỗ trợ")] for b in LEADS})
    t = spawn_mission_team(base, "yte-seir", {"6789": 2, "6788": 1, "6776": 1})
    assert len(t.support["6789"]) == 3 and len(base.support["6789"]) == 1
    for b in LEADS:                                                          # nhánh nào cũng nhân bản được
        spawn_mission_team(base, f"nv-{b}", {b: 2})
    with pytest.raises(ModelError, match="mất cân bằng"):
        spawn_mission_team(base, "lech", {"6776": 5})
    with pytest.raises(ModelError, match="Human Governance"):
        spawn_mission_team(t, "qua-lon", {"6789": 12})


# ---------- mục 5: chu kỳ tự vận hành ----------
def test_cycle_locates_assigns_coordinates_and_is_idempotent(svc):
    gw = Gateway3()
    t = svc.tok
    for k in range(3):
        q = svc.submit_evidence(t["b6789"], "6789", "6789", "cong_cu", f"#{k}", ART, T0)["seq"]
        svc.verify(t["gemini"], q, "code", "PASS", T0)
        svc.verify(t["codex2"], q, "test", "PASS", T0)
    svc.submit_evidence(t["b6789"], "6789", "6788", "tu_duy", "chưa kiểm", ART, T0)
    vbl = {"code": ["A1-gemini"], "safety": ["L-87783"]}
    r1 = run_cycle(svc, gw, ["6789", "6984"], T0, vbl)
    assert r1["mode"] == "NORMAL"
    assert r1["steps"]["dinh_vi"][0] == {"id": "6789", "chapter": "6", "chapter_name": "Siêu Bộ Tam", "group": "246"}
    assert r1["steps"]["phan_cong"]["new"] == 2 and r1["steps"]["phoi_hop"]["support_tasks_new"] >= 1
    r2 = run_cycle(svc, gw, ["6789", "6984"], T0, vbl)
    assert r2["steps"]["phan_cong"]["new"] == 0 and r2["steps"]["phoi_hop"]["support_tasks_new"] == 0  # chống trùng
    txt = format_report(r2)
    assert "UTC+7" in txt and "NOT SELF-ACK" in txt


def test_cycle_self_heals_expired_lease_and_enters_safe_mode_on_tamper(svc):
    now = [1_000_000.0]
    gw = Gateway3(clock=lambda: now[0], lease_s=10)
    gw.register_worker("w", "6789", "6789", ["selftest"])
    gw.submit("selftest", "6789", {"seed": 1})
    gw.claim("w")
    now[0] += 11
    r = run_cycle(svc, gw, ["6789"], T0)
    assert r["steps"]["phat_hien_loi"]["expired_leases_requeued_or_blocked"] == 1
    gw.db.execute("UPDATE audit SET data='{}' WHERE seq=1")
    r = run_cycle(svc, gw, ["6789"], T0)
    assert r["mode"] == "SAFE_MODE" and "Human Governance" in format_report(r)


def test_locate_all_10_chapters():
    got = {locate(str(c) + "00")["group"] for c in range(10)}
    assert got == {"000", "135", "246", "789"}


# ---------- mục 6: nhân rộng — chu kỳ trên 366 + 200 + 24.900 việc ----------
def test_cycle_at_scale(svc):
    gw = Gateway3()
    for b in LEADS:
        gw.register_worker(f"{b}-w", b, b, ["selftest"])
    for d in range(1, 367):
        gw.submit("selftest", "366", {"seed": d}, idem_key=f"DAY-{d:03d}")
    for p in range(1, 201):
        gw.submit("selftest", "6789", {"seed": 10_000 + p}, idem_key=f"DA-{p:03d}")
    for a in range(249):
        for b in range(10):
            for c in range(10):
                gw.submit("selftest", "6789", {"seed": 100_000 + a * 100 + b * 10 + c}, idem_key=f"G{a:03d}{b}{c}")
    assert drain(gw, [f"{b}-w" for b in LEADS]) == 25_466
    r = run_cycle(svc, gw, ["6789"], T0)
    assert r["mode"] == "NORMAL" and r["gateway_counts"]["REVIEW_REQUIRED"] == 25_466


# ---------- mục 9: báo cáo theo giờ UTC+7 ----------
def test_hourly_report_script_runs():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "hourly_report.py")], capture_output=True, text=True,
                         cwd=ROOT, timeout=120)
    assert out.returncode == 0, out.stderr
    assert "UTC+7" in out.stdout and "Neo sổ 6789: KHỚP" in out.stdout and "Phân công kiểm chứng: mới" in out.stdout
