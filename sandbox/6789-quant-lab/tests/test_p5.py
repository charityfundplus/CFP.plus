"""P5 • tự vận hành • phân định dữ liệu/quyền theo ID • ba lớp định danh • tách 87783 • nhân bản theo nhiệm vụ.

Bản hợp nhất 18/12/2026: định danh và quyền chạy trên AgentAuth duy nhất (nhánh Duet). Nhân bản theo nhiệm vụ theo
chỉ thị P6: không giới hạn cứng số lượng Team hỗ trợ."""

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
from tests.unified_env import Env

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
def env(tmp_path):
    e = Env(tmp_path)
    e.p = {
        "b6789": e.principal("B-SLT", "6789", "6789")[0],
        "b6984": e.principal("V-SLT", "6984", "6789")[0],
        "codex1": e.principal("A2-codex1", "691183", "6789", ("code",))[0],
        "codex2": e.principal("A3-codex2", "691183", "6788", ("code", "test"))[0],
        "gemini": e.principal("A1-gemini", "466", "6788", ("code", "domain"))[0],
        "lead": e.principal("L-87783", "87783", "6788", ("safety", "ethics"), revoke=True)[0],
    }
    e.svc.tok = e.p
    return e


@pytest.fixture
def svc(env):
    return env.svc


# ---------- mục 4: dữ liệu và quyền phân định theo ID ----------
def test_data_partitioned_by_id(svc):
    P = svc.tok
    svc.submit_evidence(P["b6789"], "6789", "6789", "tri_thuc", "c", ART, T0)
    with pytest.raises(ModelError, match="phân định theo ID"):
        svc.submit_evidence(P["b6789"], "6984", "6789", "tri_thuc", "c", ART, T0)
    with pytest.raises(ModelError, match="phân định theo ID"):
        svc.submit_evidence(P["b6984"], "6789", "6789", "tri_thuc", "c", ART, T0)
    svc.submit_evidence(P["b6984"], "6984", "6789", "tri_thuc", "c", ART, T0)


def test_token_only_for_real_member_and_existing_id(env):
    from cfpq.agent_auth import AuthError
    with pytest.raises(AuthError, match="không phải"):
        env.auth.issue("Kẻ lạ", "6789", "6789")
    with pytest.raises(Exception):
        env.store.create_sbt("999999999999", {"6789": "x", "6788": "y", "6776": "z"}, "6789")   # không cấp ID mới


# ---------- mục 7: ID Số chủ thể ≠ định danh phiên ≠ quyền kỹ thuật ----------
def test_identity_layers_and_two_sessions_one_subject(svc, env):
    P = svc.tok
    s1, s2 = P["codex1"].credential_id, P["codex2"].credential_id
    assert s1 != s2 and not s1.isdigit() and s1 not in env.cat and P["codex1"].sbt_id == P["codex2"].sbt_id == "691183"
    seqs = [svc.submit_evidence(P["b6789"], "6789", "6789", "thuat_toan", f"#{k}", ART, T0)["seq"] for k in range(4)]
    for k, q in enumerate(seqs):
        svc.verify(P["codex1"], q, "code", "PASS", T0 + timedelta(days=k % 2))
        svc.verify(P["codex2"], q, "test", "PASS", T0 + timedelta(days=1))
        svc.verify(P["lead"], q, "safety", "PASS", T0 + timedelta(days=1))
    r = level_for(svc.ledger, "6789", "6789", "thuat_toan")
    # Codex 1 + Codex 2 chung ID 691183 → MỘT hướng; cùng 87783 là hai hướng → cấp 4 nhờ 87783, không nhờ hai phiên
    assert r["have"]["verifier_sbts"] == 2 and r["level"] == 4
    assert {e.get("session") for e in svc.ledger.entries if e["kind"] == "VERIFY"} >= {s1, s2}


def test_same_sbt_cannot_verify_its_own_submission(env):
    sub, _ = env.principal("Codex-SPM", "691183", "6776")
    # Codex-SPM nộp cho chính 691183; Codex 2 (cùng 691183) kiểm → bị chặn (cùng chủ thể / cùng SBT bên nộp)
    q = env.svc.submit_evidence(sub, "691183", "6776", "cong_cu", "c", ART, T0)["seq"]
    with pytest.raises(ModelError, match="Không độc lập"):
        env.svc.verify(env.p["codex2"], q, "test", "PASS", T0)


# ---------- mục 8: tách 87783, bên xây dựng không tự nghiệm thu ----------
def test_acceptance_requires_87783_and_never_self_accepts(svc):
    P = svc.tok
    q = svc.submit_evidence(P["b6789"], "6789", "6789", "tri_thuc", "c", ART, T0)["seq"]
    assert svc.acceptance_status("6789")["status"] == "NOT_READY"
    svc.verify(P["gemini"], q, "domain", "PASS", T0)
    a = svc.acceptance_status("6789")
    assert a["status"] == "NOT_READY" and "87783" in a["missing"][0]["why"]
    svc.verify(P["lead"], q, "safety", "PASS", T0)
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
        assert a["scope_submit"] == [] and a["branch"] in ("6789", "6788", "6776")
    codex = [a for a in nine if a["slot"] in ("A2", "A3")]
    assert {a["entity_ref"] for a in codex} == {"691183"} and {a["proposed_sbt_id"] for a in codex} == {"691183"}
    assert sorted(a["slot"] for a in nine if a["entity_ref"] is None) == ["A4", "A6", "A9"]


# ---------- mục 2: nhân bản theo nhiệm vụ, ba nhánh ngang quyền, KHÔNG giới hạn cứng (chỉ thị P6) ----------
def test_spawn_mission_team_equal_branches_no_hard_limit():
    base = TeamSieuBoTam(SieuBoTam("6984", dict(LEADS)), {b: [Member(f"{b}-s1", "hỗ trợ")] for b in LEADS})
    t = spawn_mission_team(base, "yte-seir", {"6789": 2, "6788": 1, "6776": 1})
    assert len(t.support["6789"]) == 3 and len(base.support["6789"]) == 1
    for b in LEADS:                                                          # nhánh nào cũng nhân bản được
        spawn_mission_team(base, f"nv-{b}", {b: 2})
    big = spawn_mission_team(base, "khong-gioi-han", {"6776": 250})          # không trần, không tỷ lệ
    assert len(big.support["6776"]) == 251
    with pytest.raises(ModelError, match="mất cân bằng"):
        TeamSieuBoTam(base.sbt, big.support).validate()                      # Team GỐC vẫn giữ cân bằng ngang quyền
    with pytest.raises(ModelError):
        spawn_mission_team(base, "", {"6789": 1})


def test_persistent_mission_team_unbounded_but_base_team_balanced(env):
    sup = {b: [Member(f"{b}-core", "hỗ trợ")] for b in LEADS}
    env.store.set_team("6984", sup, "6789")
    mi = env.store.clone_mission("6984", "Bảo vệ Sự Sống • cảnh báo sớm", "6788")
    many = {**sup, "6788": [Member(f"6788-cusum-{k}", "nhân bản nhiệm vụ") for k in range(60)]}
    env.store.set_mission_team(mi["mission_key"], many, "6788")
    assert len(env.store.get_mission(mi["mission_key"])["team"]["6788"]) == 60
    with pytest.raises(ModelError, match="mất cân bằng"):
        env.store.set_team("6984", many, "6789")


# ---------- mục 5: chu kỳ tự vận hành ----------
def test_cycle_locates_assigns_coordinates_and_is_idempotent(svc):
    gw = Gateway3()
    P = svc.tok
    for k in range(3):
        q = svc.submit_evidence(P["b6789"], "6789", "6789", "cong_cu", f"#{k}", ART, T0)["seq"]
        svc.verify(P["gemini"], q, "code", "PASS", T0)
        svc.verify(P["codex2"], q, "test", "PASS", T0)
    svc.submit_evidence(P["b6789"], "6789", "6789", "tu_duy", "chưa kiểm", ART, T0)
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
