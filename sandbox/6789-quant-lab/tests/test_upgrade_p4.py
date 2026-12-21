"""P4 • Backend 87788 dùng chung • chủ thể thử nghiệm 6789 • phân quyền 9 tác nhân • toàn vẹn và phục hồi sổ.

Bản hợp nhất 18/12/2026: phần xác thực chạy trên AgentAuth duy nhất (nhánh Duet); mọi khẳng định bảo vệ của P4
giữ nguyên hoặc chặt hơn (token gắn SBT + nhánh, quyền kiểm chứng do HG cấp theo lớp, có hạn)."""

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
from tests.unified_env import Env

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
GOV = ROOT / "config" / "governance_codes.json"
VN = timezone(timedelta(hours=7))
T0 = datetime(2026, 12, 18, 9, tzinfo=VN)
ART = hashlib.sha256(b"artifact").hexdigest()
HG = "human-held-test-key"
from tests.unified_env import HG as HG_U  # noqa: E402
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}


@pytest.fixture(scope="module")
def registry():
    return load_registry(REPO, GOV)


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    e.p = {
        "builder": e.principal("B-SLT", "6789", "6789"),
        "gemini": e.principal("A1-gemini", "466", "6788", ("domain", "code")),
        "plx": e.principal("A4-perplexity", "759", "6788", ("data", "test")),
        "lead": e.principal("L-87783", "87783", "6788", ("safety", "ethics"), revoke=True),
        "insider": e.principal("B-STT", "6789", "6788"),
    }
    return e


# ---------- Registry ----------
def test_registry_sources(registry):
    assert registry["87783"] == "directive" and registry["87788"] == "directive"
    assert registry["6789"] == "repo"        # có trang ID theo Registry từ 21/12/2026 05:22Z (HG phương án 3)
    assert registry["6984"] == "repo"


def test_agent_config_is_independent(registry):
    cfg = json.loads((ROOT / "config" / "agents_wo_6789_qlab.json").read_text(encoding="utf-8"))
    assert len([a for a in cfg["agents"] if a["slot"].startswith("A")]) == 9
    for a in cfg["agents"]:
        assert a["sbt_id"] is None or (a["sbt_id"] in registry and a["sbt_id"] not in BUILDER_GROUP)
        assert not any(r.startswith("submit:") for r in a["roles"])         # người kiểm không nộp bằng chứng
    allowed = {"slot", "agent_id", "label", "sbt_id", "roles", "entity_ref", "identity_note", "scope_submit",
               "proposed_sbt_id", "branch"}
    assert all(set(a) <= allowed for a in cfg["agents"])                    # không có token/bí mật


# ---------- danh tính & phân quyền (AgentAuth hợp nhất) ----------
def test_verify_grants_only_through_hg_gate(env):
    from cfpq.agent_auth import AuthError
    t = env.auth.issue("A1-gemini", "466", "6788", scopes=["read", "propose"])
    with pytest.raises(AuthError, match="Human Governance"):
        env.auth.issue("A1-gemini", "466", "6788", scopes=["verify_evidence"])
    with pytest.raises(AuthError):
        env.auth.hg_grant("guess", t["credential_id"], "verify_evidence", "HG-1", role="code")
    with pytest.raises(AuthError, match="lớp"):
        env.auth.hg_grant(HG_U, t["credential_id"], "verify_evidence", "HG-1", role="everything")
    with pytest.raises(AuthError, match="hg_ref"):
        env.auth.hg_grant(HG_U, t["credential_id"], "verify_evidence", "", role="code")
    with pytest.raises(AuthError, match="7 ngày"):
        env.auth.hg_grant(HG_U, t["credential_id"], "verify_evidence", "HG-1", role="code", ttl_s=8 * 86400)
    env.auth.hg_grant(HG_U, t["credential_id"], "verify_evidence", "HG-1", role="code")
    p = env.auth.principal(t["token"])
    assert "verify_evidence" in p.scopes and p.evidence_layers() == {"code"}
    raw = (pathlib.Path(env.store.engine.url.database)).read_bytes()
    assert t["token"].encode() not in raw and hashlib.sha256(t["token"].encode()).hexdigest().encode() in raw


def test_role_enforcement_and_independence(env):
    P = {k: v[0] for k, v in env.p.items()}
    with pytest.raises(ModelError, match="quyền propose|phân định"):
        env.svc.submit_evidence(P["gemini"], "6789", "6789", "thuat_toan", "c", ART, T0)
    with pytest.raises(ModelError, match="không cấp mới"):
        env.svc.submit_evidence(P["builder"], "123456789012", "6789", "thuat_toan", "c", ART, T0)
    with pytest.raises(ModelError, match="phân định"):
        env.svc.submit_evidence(P["builder"], "6789", "6788", "thuat_toan", "c", ART, T0)   # sai nhánh của token
    ev = env.svc.submit_evidence(P["builder"], "6789", "6789", "thuat_toan", "c", ART, T0)
    assert ev["submitted_by"] == "B-SLT@6789/6789"
    with pytest.raises(ModelError, match="lớp safety"):
        env.svc.verify(P["gemini"], ev["seq"], "safety", "PASS", T0)
    with pytest.raises(ModelError, match="quyền verify_evidence"):
        env.svc.verify(P["insider"], ev["seq"], "test", "PASS", T0)
    with pytest.raises(ModelError, match="quyền revoke_evidence"):
        env.svc.revoke(P["gemini"], ev["seq"], "x", T0)
    r = env.svc.verify(P["gemini"], ev["seq"], "code", "PASS", T0)
    assert r["session"] == P["gemini"].credential_id and not r["session"].isdigit()
    assert level_for(env.svc.ledger, "6789", "6789", "thuat_toan")["level"] == 1


def test_builder_group_member_with_hg_grant_still_blocked(env):
    p, _ = env.principal("B-STT", "6789", "6788", ("test",))           # dù HG lỡ cấp, nhóm xây dựng vẫn bị chặn
    ev = env.svc.submit_evidence(env.p["builder"][0], "6789", "6789", "tri_thuc", "c", ART, T0)
    with pytest.raises(ModelError, match="nhóm xây dựng"):
        env.svc.verify(p, ev["seq"], "test", "PASS", T0)


def test_service_climb_to_level_4_needs_safety_and_two_sbts(env):
    P = {k: v[0] for k, v in env.p.items()}
    seqs = [env.svc.submit_evidence(P["builder"], "6789", "6789", "thuat_toan", f"#{k}", ART, T0)["seq"]
            for k in range(4)]
    for k, s in enumerate(seqs):
        env.svc.verify(P["gemini"], s, "code", "PASS", T0 + timedelta(days=k % 2))
        env.svc.verify(P["plx"], s, "test", "PASS", T0 + timedelta(days=1))
    r = level_for(env.svc.ledger, "6789", "6789", "thuat_toan")
    assert r["level"] == 3 and "layer:safety" in r["next"]["missing"]
    env.svc.verify(P["lead"], seqs[0], "safety", "PASS", T0 + timedelta(days=2))
    assert level_for(env.svc.ledger, "6789", "6789", "thuat_toan")["level"] == 4
    env.svc.revoke(P["lead"], seqs[1], "hiện vật không tái lập", T0 + timedelta(days=3))
    assert level_for(env.svc.ledger, "6789", "6789", "thuat_toan")["level"] == 3


def test_profile_pushes_support_tasks_idempotently(env):
    P = {k: v[0] for k, v in env.p.items()}
    for k in range(3):
        s = env.svc.submit_evidence(P["builder"], "6789", "6789", "cong_cu", f"#{k}", ART, T0)["seq"]
        env.svc.verify(P["gemini"], s, "code", "PASS", T0)
        env.svc.verify(P["plx"], s, "test", "PASS", T0)
    p1 = env.svc.profile("6789")
    p2 = env.svc.profile("6789")
    assert p1["grid"]["cong_cu"]["6789"] == 3 and p1["support_plan"]
    assert all(x["duplicate"] for x in p2["support_tasks"])
    assert p1["formula"]["status"].startswith("SANDBOX_TRIAL")


def test_db_level_append_only_and_hg_anchor(env):
    env.svc.submit_evidence(env.p["builder"][0], "6789", "6789", "cong_cu", "c", ART, T0)
    with pytest.raises(sqlite3.DatabaseError):
        env.svc.ledger.db.execute("UPDATE ledger SET body='x' WHERE seq=1")
    with pytest.raises(sqlite3.DatabaseError):
        env.svc.ledger.db.execute("DELETE FROM ledger")
    env.svc.anchor(HG_U, "test", T0)
    with pytest.raises(sqlite3.DatabaseError):
        env.svc.ledger.db.execute("DELETE FROM anchors")
    with pytest.raises(ModelError):
        env.svc.anchor("guess", "x", T0)


# ---------- toàn vẹn ----------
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
def test_team_and_tong_team_111_on_upgrade_backend(env):
    ids = existing_ids.load(REPO)
    usable = sorted(i for i, v in ids.items() if v["has_page"] and not v["conflict_range"])[:TONG_TEAM_SIZE]
    mk = lambda i: TeamSieuBoTam(SieuBoTam(i, dict(LEADS)), {b: [Member(f"{b}-s", "hỗ trợ")] for b in LEADS})
    tp = env.svc.team_profile(mk(usable[0]))
    assert tp["support_team_size"] == {"6789": 1, "6788": 1, "6776": 1} and tp["overall"] == 0
    rr = env.svc.tong_team_rollup(TongTeam("DRY-RUN", "6789", [mk(i) for i in usable]), set(ids))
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


# ---------- API (token riêng cfpa_… của AgentAuth) ----------
def test_upgrade_write_api_with_agent_tokens(tmp_path):
    app = create_app("op", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO), agent_auth=True,
                     hg_token=HG_U, upgrade_db=str(tmp_path / "up.db"))
    c = TestClient(app)
    OP = {"Authorization": "Bearer op"}
    for i in ("6789", "466"):
        leads = {"6789": f"{i}-SLT", "6788": f"{i}-STT", "6776": f"{i}-SPM"}
        assert c.post("/sbt", json={"id": i, "leads": leads}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
    tb = c.post("/auth/agents", json={"agent": "6789-SLT", "sbt_id": "6789", "branch": "6789"}, headers=OP).json()
    tv = c.post("/auth/agents", json={"agent": "466-STT", "sbt_id": "466", "branch": "6788"}, headers=OP).json()
    B = lambda t: {"Authorization": f"Bearer {t['token']}"}
    body = {"subject": "6789", "branch": "6789", "dimension": "thuat_toan", "claim": "api", "artifact_sha256": ART}
    assert c.post("/upgrade/evidence", headers=OP, json=body).status_code == 403          # token chung không ghi sổ
    assert c.post("/upgrade/evidence", headers=B(tv), json=body).status_code == 403
    seq = c.post("/upgrade/evidence", headers=B(tb), json=body).json()["seq"]
    v = {"evidence_seq": seq, "layer": "test", "verdict": "PASS"}
    assert c.post("/upgrade/verify", headers=B(tv), json=v).status_code == 403            # chưa có quyền HG
    g = {"credential_id": tv["credential_id"], "scope": "verify_evidence", "hg_ref": "HG-API-1", "role": "test"}
    assert c.post("/auth/hg-grants", json=g, headers={"X-HG-Token": "sai"}).status_code == 403
    assert c.post("/auth/hg-grants", json=g, headers={"X-HG-Token": HG_U}).status_code == 200
    assert c.post("/upgrade/verify", headers=B(tv), json=v).status_code == 200
    assert c.get("/upgrade/integrity", headers=OP).json()["ok"]
    assert c.get("/upgrade/profile/6789", headers=OP).json()["grid"]["thuat_toan"]["6789"] == 1
    assert c.get("/upgrade/acceptance/6789", headers=OP).json()["status"] == "NOT_READY"
    assert c.post("/upgrade/anchor", json={"witness": "x"}, headers={"X-HG-Token": "sai"}).status_code == 403
    assert c.post("/upgrade/anchor", json={"witness": "git"}, headers={"X-HG-Token": HG_U}).status_code == 200


def test_upgrade_db_refuses_without_agent_auth(tmp_path):
    with pytest.raises(ValueError):
        create_app("op", ":memory:", None, str(REPO), upgrade_db=str(tmp_path / "up.db"))


def test_office_link_con_shows_87788_and_hub69(tmp_path):
    app = create_app("op", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO), agent_auth=True,
                     hg_token=HG_U, upgrade_db=str(tmp_path / "up.db"))
    c = TestClient(app)
    OP = {"Authorization": "Bearer op"}
    leads = {"6789": "S", "6788": "T", "6776": "P"}
    assert c.post("/sbt", json={"id": "368", "leads": leads}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
    s0 = c.get("/sbt/368/office/0", headers=OP).json()
    s7 = c.get("/sbt/368/office/7", headers=OP).json()
    s9 = c.get("/sbt/368/office/9", headers=OP).json()
    blob = json.dumps([s0, s7, s9], ensure_ascii=False)
    assert "cong_thuc_87788" in blob and "so_tri_thuc_87788" in blob and "https://cfp.plus/69" in blob
    page = c.get("/sbt/368/office/page", headers=OP).text
    assert 'href="https://cfp.plus/69"' in page and page.count('data-testid="office-lc-') == 10
