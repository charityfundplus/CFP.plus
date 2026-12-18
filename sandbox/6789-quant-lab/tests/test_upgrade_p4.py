"""P4 • Backend 87788 dùng chung • chủ thể thử nghiệm 6789 • phân quyền 9 tác nhân • toàn vẹn và phục hồi sổ."""

import hashlib
import json
import pathlib
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from cfpq.api import create_app
from cfpq.core import ModelError
from cfpq.gw3 import Gateway3
from cfpq.sbt import TONG_TEAM_SIZE, Member, SieuBoTam, TeamSieuBoTam, TongTeam, existing_ids
from cfpq.upgrade import Ledger, day_of_366, level_for
from cfpq.upgrade.store import PersistentLedger
from cfpq.upgrade.service import BUILDER_GROUP, UpgradeService, load_registry

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
GOV = ROOT / "config" / "governance_codes.json"
VN = timezone(timedelta(hours=7))
T0 = datetime(2026, 12, 18, 9, tzinfo=VN)
ART = hashlib.sha256(b"artifact").hexdigest()
HG = "human-held-test-key"
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}


@pytest.fixture(scope="module")
def registry():
    return load_registry(REPO, GOV)


@pytest.fixture
def svc(tmp_path, registry, monkeypatch):
    monkeypatch.setenv("CFPQ_HG_KEY", HG)
    s = UpgradeService(tmp_path / "up.db", registry, Gateway3())
    s.tok = {
        "builder": s.register_agent(HG, "builder-6789", "Claude builder", "6789",
                                    ["submit:6789", "submit:6788", "submit:6776"], scope=["6789"]),
        "gemini": s.register_agent(HG, "A1-gemini", "466 • Gemini", "466", ["verify:domain", "verify:code"]),
        "plx": s.register_agent(HG, "A4-perplexity", "759 • PLX", "759", ["verify:data", "verify:test"]),
        "lead": s.register_agent(HG, "L-87783", "87783", "87783", ["verify:safety", "verify:ethics", "revoke"]),
        "insider": s.register_agent(HG, "insider-6788", "6788 agent", "6788", ["verify:test"]),
    }
    return s


# ---------- Registry ----------
def test_registry_sources(registry):
    assert registry["6789"] == "directive" and registry["87783"] == "directive"
    assert registry["6984"] == "repo"


def test_agent_config_is_independent(registry):
    cfg = json.loads((ROOT / "config" / "agents_wo_6789_qlab.json").read_text(encoding="utf-8"))
    assert len([a for a in cfg["agents"] if a["slot"].startswith("A")]) == 9
    for a in cfg["agents"]:
        assert a["sbt_id"] is None or (a["sbt_id"] in registry and a["sbt_id"] not in BUILDER_GROUP)
        assert not any(r.startswith("submit:") for r in a["roles"])         # người kiểm không nộp bằng chứng
    allowed = {"slot", "agent_id", "label", "sbt_id", "roles", "entity_ref", "identity_note", "scope_submit",
               "proposed_sbt_id"}
    assert all(set(a) <= allowed for a in cfg["agents"])                    # không có token/bí mật


# ---------- danh tính & phân quyền ----------
def test_agent_registration_requires_hg_and_valid_roles(tmp_path, registry, monkeypatch):
    monkeypatch.setenv("CFPQ_HG_KEY", HG)
    s = UpgradeService(tmp_path / "u.db", registry)
    with pytest.raises(ModelError):
        s.register_agent("guess", "x", "x", "466", ["verify:code"])
    with pytest.raises(ModelError):
        s.register_agent(HG, "x", "x", "466", ["admin"])
    with pytest.raises(ModelError, match="không cấp mới"):
        s.register_agent(HG, "x", "x", "123456789012", ["verify:code"])
    tok = s.register_agent(HG, "x", "x", "466", ["verify:code"])
    raw = (tmp_path / "u.db").read_bytes()
    assert tok.encode() not in raw and hashlib.sha256(tok.encode()).hexdigest().encode() in raw
    s.deactivate_agent(HG, "x")
    with pytest.raises(ModelError):
        s.auth(tok)


def test_role_enforcement_and_independence(svc):
    t = svc.tok
    with pytest.raises(ModelError, match="quyền"):
        svc.submit_evidence(t["gemini"], "6789", "6789", "thuat_toan", "c", ART, T0)
    with pytest.raises(ModelError, match="không cấp mới"):
        svc.submit_evidence(t["builder"], "123456789012", "6789", "thuat_toan", "c", ART, T0)
    ev = svc.submit_evidence(t["builder"], "6789", "6789", "thuat_toan", "c", ART, T0)
    with pytest.raises(ModelError, match="quyền"):
        svc.verify(t["gemini"], ev["seq"], "safety", "PASS", T0)            # không có quyền lớp safety
    with pytest.raises(ModelError, match="nhóm xây dựng"):
        svc.verify(t["insider"], ev["seq"], "test", "PASS", T0)             # 6788 thuộc nhóm xây dựng
    with pytest.raises(ModelError, match="quyền"):
        svc.verify(t["builder"], ev["seq"], "code", "PASS", T0)
    with pytest.raises(ModelError, match="quyền"):
        svc.revoke(t["gemini"], ev["seq"], "x", T0)
    with pytest.raises(ModelError, match="Token"):
        svc.verify("forged-token", ev["seq"], "code", "PASS", T0)
    svc.verify(t["gemini"], ev["seq"], "code", "PASS", T0)
    assert level_for(svc.ledger, "6789", "6789", "thuat_toan")["level"] == 1


def test_service_climb_to_level_4_needs_safety_and_two_sbts(svc):
    t = svc.tok
    seqs = [svc.submit_evidence(t["builder"], "6789", "6789", "thuat_toan", f"#{k}", ART, T0)["seq"] for k in range(4)]
    for k, s in enumerate(seqs):
        svc.verify(t["gemini"], s, "code", "PASS", T0 + timedelta(days=k % 2))
        svc.verify(t["plx"], s, "test", "PASS", T0 + timedelta(days=1))
    r = level_for(svc.ledger, "6789", "6789", "thuat_toan")
    assert r["level"] == 3 and "layer:safety" in r["next"]["missing"]
    svc.verify(t["lead"], seqs[0], "safety", "PASS", T0 + timedelta(days=2))
    assert level_for(svc.ledger, "6789", "6789", "thuat_toan")["level"] == 4
    svc.revoke(t["lead"], seqs[1], "hiện vật không tái lập", T0 + timedelta(days=3))
    assert level_for(svc.ledger, "6789", "6789", "thuat_toan")["level"] == 3


def test_profile_pushes_support_tasks_idempotently(svc):
    t = svc.tok
    for k in range(3):
        s = svc.submit_evidence(t["builder"], "6789", "6789", "cong_cu", f"#{k}", ART, T0)["seq"]
        svc.verify(t["gemini"], s, "code", "PASS", T0)
        svc.verify(t["plx"], s, "test", "PASS", T0)
    p1 = svc.profile("6789")
    p2 = svc.profile("6789")
    assert p1["grid"]["cong_cu"]["6789"] == 3 and p1["support_plan"]
    assert all(x["duplicate"] for x in p2["support_tasks"])
    assert p1["formula"]["status"].startswith("SANDBOX_TRIAL")


# ---------- toàn vẹn ----------
def test_db_level_append_only(svc):
    svc.submit_evidence(svc.tok["builder"], "6789", "6776", "cong_cu", "c", ART, T0)
    with pytest.raises(sqlite3.DatabaseError):
        svc.ledger.db.execute("UPDATE ledger SET body='x' WHERE seq=1")
    with pytest.raises(sqlite3.DatabaseError):
        svc.ledger.db.execute("DELETE FROM ledger")
    svc.anchor(HG, "test", T0)
    with pytest.raises(sqlite3.DatabaseError):
        svc.ledger.db.execute("DELETE FROM anchors")
    with pytest.raises(ModelError):
        svc.anchor("guess", "x", T0)


def _honest(path):
    led = PersistentLedger(path)
    for k in range(5):
        led.add_evidence("6789", "6789", "tri_thuc", f"thật #{k}", ART, "b", T0 + timedelta(hours=k))
    return led


def test_whole_history_replacement_detected_by_published_anchor(tmp_path):
    led = _honest(tmp_path / "a.db")
    published = led.anchor("git:commit-xyz", T0)                          # neo đã công bố ra ngoài
    forged = PersistentLedger(tmp_path / "forged.db")                     # kẻ tấn công viết lại toàn bộ, chuỗi vẫn hợp lệ
    for k in range(5):
        forged.add_evidence("6789", "6789", "tri_thuc", f"giả #{k}", ART, "b", T0 + timedelta(hours=k))
    assert forged.verify_chain()
    assert forged.integrity()["ok"]                                       # không neo → không phát hiện được
    rep = forged.integrity([published])
    assert not rep["ok"] and rep["reason"] == "ANCHOR_MISMATCH"
    assert led.integrity([published])["ok"]


def test_anchor_mac_and_truncation(tmp_path, monkeypatch):
    monkeypatch.setenv("CFPQ_ANCHOR_KEY", "anchor-key-held-by-505")
    led = _honest(tmp_path / "a.db")
    a = led.anchor("505", T0)
    assert a["mac"] and led.integrity()["ok"]
    bad = {**a, "mac": "0" * 64}
    assert led.integrity([bad])["reason"] == "ANCHOR_MAC_INVALID"
    short = Ledger(led.entries[:3])                                       # cắt bớt lịch sử
    p = PersistentLedger(tmp_path / "short.db")
    for e in short.entries:
        p.db.execute("INSERT INTO ledger VALUES(?,?,?)", (e["seq"], e["hash"], json.dumps(e)))
        p.entries.append(e)
    assert p.integrity([a])["reason"] == "ANCHOR_MISMATCH"


def test_backup_restore_against_published_anchor(tmp_path):
    led = _honest(tmp_path / "a.db")
    pub = led.anchor("87783", T0)
    b = led.backup(tmp_path / "bk.db")
    r = PersistentLedger.restore(b["file"], tmp_path / "restored.db", [pub])
    assert r.head == led.head
    forged = PersistentLedger(tmp_path / "f.db")
    forged.add_evidence("6789", "6789", "tri_thuc", "giả", ART, "b", T0)
    fb = forged.backup(tmp_path / "fbk.db")
    with pytest.raises(ModelError, match="neo"):
        PersistentLedger.restore(fb["file"], tmp_path / "r2.db", [pub])
    assert (tmp_path / "a.db").exists()                                   # không xoá dữ liệu gốc


def test_reopen_detects_tampered_file(tmp_path):
    led = _honest(tmp_path / "a.db")
    led.db.close()
    con = sqlite3.connect(tmp_path / "a.db")
    con.execute("DROP TRIGGER ledger_no_update")                          # kẻ có quyền tệp gỡ trigger rồi sửa
    rec = json.loads(con.execute("SELECT body FROM ledger WHERE seq=2").fetchone()[0])
    rec["claim"] = "sửa lén"
    con.execute("UPDATE ledger SET body=? WHERE seq=2", (json.dumps(rec),))
    con.commit(); con.close()
    with pytest.raises(ModelError, match="toàn vẹn"):
        PersistentLedger(tmp_path / "a.db")


# ---------- chủ thể thử nghiệm 6789: sổ đã bàn giao ----------
def test_committed_6789_ledger_imports_and_matches_anchor(tmp_path):
    led = PersistentLedger.from_jsonl(ROOT / "evidence" / "upgrade_ledger_6789.jsonl", tmp_path / "imp.db")
    anchor = json.loads((ROOT / "evidence" / "upgrade_anchor_6789.json").read_text(encoding="utf-8"))
    assert led.integrity([anchor])["ok"] and len(led.entries) == 9
    kinds = {e["kind"] for e in led.entries}
    assert kinds == {"EVIDENCE"}                                          # chưa có kiểm chứng nào
    by_branch = {}
    for e in led.entries:
        assert e["subject"] == "6789" and "bên xây dựng" in e["submitted_by"]
        by_branch.setdefault(e["branch"], set()).add(e["dimension"])
    assert by_branch == {"6789": {"thuat_toan", "tri_thuc", "nghien_cuu"},
                         "6788": {"tu_duy", "tu_phat_hien", "nghien_cuu"},
                         "6776": {"cong_cu", "tu_van_hanh", "tu_phuc_hoi"}}
    assert all(level_for(led, "6789", b, d)["level"] == 0 for b, ds in by_branch.items() for d in ds)


# ---------- ba mô hình gốc trên Backend 87788 ----------
def test_team_and_tong_team_111_on_upgrade_backend(svc):
    ids = existing_ids.load(REPO)
    usable = sorted(i for i, v in ids.items() if v["has_page"] and not v["conflict_range"])[:TONG_TEAM_SIZE]
    mk = lambda i: TeamSieuBoTam(SieuBoTam(i, dict(LEADS)), {b: [Member(f"{b}-s", "hỗ trợ")] for b in LEADS})
    tp = svc.team_profile(mk(usable[0]))
    assert tp["support_team_size"] == {"6789": 1, "6788": 1, "6776": 1} and tp["overall"] == 0
    rr = svc.tong_team_rollup(TongTeam("DRY-RUN", "6789", [mk(i) for i in usable]), set(ids))
    assert rr["subjects"] == 111 and rr["level_distribution"] == {0: 111}


# ---------- tích luỹ 366 ngày ----------
def test_366_day_accumulation(tmp_path):
    led = PersistentLedger(tmp_path / "y.db")
    start = datetime(2028, 1, 1, 8, tzinfo=VN)
    t = time.perf_counter()
    for d in range(366):
        led.add_evidence("6789", ("6789", "6788", "6776")[d % 3], "tri_thuc", f"tri thức ngày {d + 1}", ART, "b",
                         start + timedelta(days=d))
    assert sorted({e["day"] for e in led.entries}) == list(range(1, 367))
    assert led.integrity()["ok"] and time.perf_counter() - t < 10
    led.db.close()
    assert PersistentLedger(tmp_path / "y.db").integrity()["entries"] == 366
    assert day_of_366(start + timedelta(days=365)) == 366


# ---------- API ----------
def test_upgrade_write_api_with_agent_tokens(svc):
    c = TestClient(create_app("svc", upgrade_service=svc))
    H = {"Authorization": "Bearer svc"}
    body = {"subject": "6789", "branch": "6789", "dimension": "thuat_toan", "claim": "api", "artifact_sha256": ART}
    assert c.post("/upgrade/evidence", headers={**H, "X-Agent-Token": svc.tok["gemini"]}, json=body).status_code == 403
    seq = c.post("/upgrade/evidence", headers={**H, "X-Agent-Token": svc.tok["builder"]}, json=body).json()["seq"]
    v = {"evidence_seq": seq, "layer": "test", "verdict": "PASS"}
    assert c.post("/upgrade/verify", headers={**H, "X-Agent-Token": svc.tok["insider"]}, json=v).status_code == 403
    assert c.post("/upgrade/verify", headers={**H, "X-Agent-Token": svc.tok["plx"]}, json=v).status_code == 200
    assert c.get("/upgrade/integrity", headers=H).json()["ok"]
    assert c.get("/upgrade/profile/6789", headers=H).json()["grid"]["thuat_toan"]["6789"] == 1
    assert c.post("/upgrade/verify", headers={"X-Agent-Token": svc.tok["plx"]}, json=v).status_code == 401
