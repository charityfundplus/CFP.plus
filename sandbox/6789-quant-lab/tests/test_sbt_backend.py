"""Backend thực tế Siêu Bộ Tam • Team SBT • Tổng Team 111 — lưu bền, API, ngang quyền 3/3, nối Gateway 3.0.

Chạy trên SQLite (mặc định). Đặt CFPQ_TEST_PG_URL để chạy cùng bộ kiểm thử trên Postgres cục bộ.
Mọi ID dùng ở đây có trong danh mục hiện hữu (kho CFP.plus + ID nêu trong PR #261 / chỉ đạo). Không cấp ID mới.
"""

import os
import pathlib
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from cfpq.api import create_app
from cfpq.core import ModelError
from cfpq.sbt import TONG_TEAM_SIZE, Member, catalog
from cfpq.sbt.store import Audit, SbtStore, StoreError, make_engine

REPO = pathlib.Path(__file__).resolve().parents[3]
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}
SUPPORT = {b: [Member(f"{b}-SBT-{k}", "hỗ trợ chuyên sâu") for k in range(2)] for b in LEADS}
PG = os.getenv("CFPQ_TEST_PG_URL")


@pytest.fixture(scope="module")
def cat():
    return catalog.build(REPO)


@pytest.fixture(scope="module")
def usable(cat):
    return sorted(i for i, v in cat.items() if v["has_page"] and not v["conflict_range"])


def _fresh_pg():
    eng = create_engine(PG)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public"))
    return eng


@pytest.fixture(params=["sqlite"] + (["postgres"] if PG else []))
def store(request, cat):
    if request.param == "sqlite":
        return SbtStore("sqlite://", cat)
    return SbtStore(_fresh_pg(), cat)


# ---------------- danh mục: không cấp ID mới ----------------
def test_catalog_has_governance_named_ids_with_sources(cat):
    for i in ("368", "3680", "87783", "6789", "6788", "6776"):
        assert i in cat and cat[i]["sources"], i
    assert any("PR #261" in s for s in cat["368"]["sources"])


def test_unknown_and_conflict_range_ids_refused(store):
    with pytest.raises(StoreError, match="không được cấp mới"):
        store.create_sbt("99999999", LEADS, "6789")
    with pytest.raises(StoreError, match="vùng xung đột"):
        store.create_sbt("69111", LEADS, "6789")
    assert store.check_all()["sbt_count"] == 0


# ---------------- 1 Siêu Bộ Tam ----------------
def test_one_sbt_persisted_with_one_id_rule(store):
    s = store.create_sbt("368", LEADS, "6776", chapter="0")
    assert s["host_team"] == s["id"] == "368"
    assert s["link_mau"] == s["website"] == "https://cfp.plus/368"
    assert s["branches"] == LEADS and s["chapter"] == "0"
    with pytest.raises(StoreError, match="đã là Siêu Bộ Tam"):
        store.create_sbt("368", LEADS, "6789")
    assert store.check_all()["ok"]


@pytest.mark.parametrize("leads", [
    {"6789": "a", "6788": "b"},                       # thiếu nhánh
    {"6789": "X", "6788": "X", "6776": "Y"},          # một tác nhân dẫn hai nhánh
    {"6789": "a", "6788": "b", "6776": ""},
])
def test_sbt_rejects_bad_branches(store, leads):
    with pytest.raises(ModelError):
        store.create_sbt("368", leads, "6789")


def test_actor_must_be_one_of_three_branches(store):
    with pytest.raises(StoreError):
        store.create_sbt("368", LEADS, "9999")


# ---------------- quyết định ngang quyền 3/3 ----------------
def test_decision_needs_all_three_branches_and_is_never_acked(store):
    store.create_sbt("368", LEADS, "6789")
    d = store.propose("368", "Mở Team nhiệm vụ Chương 0", "6788")
    k = d["decision_key"]
    assert store.vote(k, "6789", True, "Lead SLT")["outcome"] == "OPEN"
    with pytest.raises(StoreError, match="Chỉ tác nhân dẫn dắt"):
        store.vote(k, "6788", True, "Lead SLT")                      # nhánh này không bầu thay nhánh khác
    with pytest.raises(StoreError, match="đã bỏ phiếu"):
        store.vote(k, "6789", True, "Lead SLT")
    store.vote(k, "6788", True, "Lead STT")
    out = store.vote(k, "6776", True, "Lead SPM")
    assert out["outcome"] == "PASSED_3_3_CHO_HUMAN_GOVERNANCE" and "NOT_SELF_ACK" in out["ack"]
    d2 = store.propose("368", "Đề xuất khác", "6776")["decision_key"]
    store.vote(d2, "6788", True, "Lead STT")
    assert store.vote(d2, "6776", False, "Lead SPM")["outcome"] == "REJECTED"
    with pytest.raises(StoreError, match="đã kết thúc"):
        store.vote(d2, "6789", True, "Lead SLT")


# ---------------- 1 Team Siêu Bộ Tam • Team trong Team • nhân bản theo nhiệm vụ ----------------
def test_team_and_mission_clone_keep_history(store):
    store.create_sbt("368", LEADS, "6789")
    with pytest.raises(StoreError, match="chưa có thành viên"):
        store.clone_mission("368", "Chưa có Team", "6789")
    store.set_team("368", SUPPORT, "6789")
    t = store.get_sbt("368")["team"]
    assert {b: len(v) for b, v in t.items()} == {"6776": 2, "6788": 2, "6789": 2}
    m1 = store.clone_mission("368", "Nhiệm vụ Website Chương 0", "6788")
    assert m1["team"] == t and m1["cloned_from"] == ""
    new = {b: [Member(f"{b}-M1-{k}", "nhiệm vụ") for k in range(3)] for b in LEADS}
    store.set_mission_team(m1["mission_key"], new, "6776")
    m2 = store.clone_mission("368", "Nhiệm vụ con", "6776", from_mission=m1["mission_key"])
    assert {b: len(v) for b, v in m2["team"].items()} == {"6776": 3, "6788": 3, "6789": 3}
    assert store.get_sbt("368")["team"] == t                         # Team gốc không đổi
    unbalanced = {**SUPPORT, "6789": [Member(f"x{k}", "r") for k in range(7)]}
    with pytest.raises(ModelError, match="mất cân bằng"):
        store.set_team("368", unbalanced, "6789")
    store.set_team("368", new, "6789")                               # thay Team: bản cũ còn trong CSDL
    with store._sm() as s:
        from cfpq.sbt.store import TeamMember
        from sqlalchemy import select
        rows = list(s.scalars(select(TeamMember).where(TeamMember.sbt_id == "368", TeamMember.scope == "")))
    assert len(rows) == 6 + 9 and sum(r.superseded for r in rows) == 6
    assert store.agent_in_branch("368", "6789", "6789-M1-0") and not store.agent_in_branch("368", "6788", "6789-M1-0")


# ---------------- 1 Tổng Team 111 ----------------
def test_tong_team_111_on_existing_ids(store, usable):
    ids = usable[:TONG_TEAM_SIZE]
    assert store.bulk_create(ids, LEADS, "6776") == 111
    f = store.create_formation("TONG_TEAM_111", "368", "Tổng Team 111 (DRY-RUN)", "6789")
    assert f["capacity"] == 111 and f["status"] == "DANG_LAP" and f["dry_run"]
    store.add_to_formation("TONG_TEAM_111", "368", ids[:100], "6788")
    with pytest.raises(StoreError, match="Trùng"):
        store.add_to_formation("TONG_TEAM_111", "368", ids[99:105], "6788")
    f = store.add_to_formation("TONG_TEAM_111", "368", ids[100:], "6776")
    assert f["count"] == 111 and f["status"] == "DU_SUC_CHUA_CHO_HUMAN_GOVERNANCE"
    assert sum(f["coverage_by_first_digit"]["by_chapter"].values()) == 111
    with pytest.raises(StoreError, match="Vượt sức chứa"):
        store.add_to_formation("TONG_TEAM_111", "368", [usable[111]], "6789")
    with pytest.raises(StoreError, match="không tạo trùng"):
        store.create_formation("TONG_TEAM_111", "368", "lặp", "6789")
    with pytest.raises(StoreError, match="danh mục"):
        store.create_formation("TONG_TEAM_111", "99999999", "chủ nhà lạ", "6789")
    assert store.check_all()["ok"]


def test_bulk_create_refuses_new_ids(store, usable):
    with pytest.raises(StoreError, match="không được cấp mới"):
        store.bulk_create([usable[0], "99999999"], LEADS, "6789")
    assert store.check_all()["sbt_count"] == 0                        # cả giao dịch bị từ chối


def test_db_unique_constraint_backs_one_id_rule(store):
    store.create_sbt("368", LEADS, "6789")
    from cfpq.sbt.store import Sbt
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        with store._tx() as s:                                         # đi vòng qua lớp Python: CSDL vẫn chặn
            s.add(Sbt(id="3680", host_team="3680", link_mau="https://cfp.plus/368", website="x", created=0))


# ---------------- kiểm toán ----------------
def test_audit_chain_detects_tampering(store):
    store.create_sbt("368", LEADS, "6789")
    store.set_team("368", SUPPORT, "6788")
    v = store.verify_audit()
    assert v["ok"] and v["entries"] == 2
    with store._tx() as s:
        a = s.get(Audit, 1)
        a.data = a.data.replace("Lead SLT", "Kẻ giả")
    v = store.verify_audit()
    assert not v["ok"] and v["broken_at_seq"] == 1


def test_file_db_survives_restart(tmp_path, cat):
    url = f"sqlite:///{tmp_path / 'sbt.db'}"
    SbtStore(url, cat).create_sbt("368", LEADS, "6789")
    again = SbtStore(url, cat)
    assert again.get_sbt("368")["link_mau"] == "https://cfp.plus/368" and again.verify_audit()["ok"]


# ---------------- quy mô (mục 8): 366 • 200 • 249×10×10 ----------------
def test_scale_formations_with_dry_run_ids(cat):
    """Đo quy mô: 24.900 ID tổng hợp CHỈ trong CSDL bộ nhớ của kiểm thử, không ghi vào registry hay tệp."""
    synth = {str(9_000_000_000 + k): {"sources": ["DRY-RUN kiểm thử quy mô"], "has_page": False,
                                       "conflict_range": False} for k in range(24_900)}
    st = SbtStore("sqlite://", {**cat, **synth})
    ids = sorted(synth)
    t0 = time.perf_counter()
    st.bulk_create(ids, LEADS, "6776")
    t_create = time.perf_counter() - t0
    for kind, host, n in (("TEAM_NGAY_366", "368", 366), ("DU_AN_GOC_200", "3680", 200),
                          ("LUOI_249x10x10", "368", 24_900)):
        st.create_formation(kind, host, kind + " (DRY-RUN)", "6789")
        f = st.add_to_formation(kind, host, ids[:n], "6788")
        assert f["count"] == n and f["status"] == "DU_SUC_CHUA_CHO_HUMAN_GOVERNANCE"
    t0 = time.perf_counter()
    chk = st.check_all()
    t_check = time.perf_counter() - t0
    assert chk["ok"] and chk["sbt_count"] == 24_900
    assert st.grid_cell("LUOI_249x10x10", 1) == (0, 0, 1) and st.grid_cell("LUOI_249x10x10", 24_900) == (248, 9, 10)
    assert t_create < 60 and t_check < 60
    print(f"\nQUY_MO bulk_create_24900={t_create:.2f}s check_all={t_check:.2f}s")


# ---------------- API dùng chung + Gateway 3.0 (chế độ tương thích token chung, chỉ trong test cô lập) ----------------
@pytest.fixture
def client(tmp_path):
    app = create_app("t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO),
                     agent_auth=False, legacy_shared_token=True)
    return TestClient(app)


H = {"Authorization": "Bearer t0k"}


def hb(b):
    return {**H, "X-CFP-Branch": b}


def test_api_fail_closed_and_branch_header(client):
    assert client.get("/sbt/368").status_code == 401
    r = client.post("/sbt", json={"id": "368", "leads": LEADS}, headers=H)
    assert r.status_code == 422 and "X-CFP-Branch" in r.text
    assert client.post("/sbt", json={"id": "368", "leads": LEADS}, headers=hb("1234")).status_code == 422
    assert TestClient(create_app(None, sbt_db="sqlite://")).get("/sbt/368", headers=H).status_code == 503


def test_api_end_to_end_sbt_team_mission_gw3(client):
    assert client.get("/sbt/catalog/87783", headers=H).json()["sources"]
    assert client.post("/sbt", json={"id": "99999999", "leads": LEADS}, headers=hb("6789")).status_code == 409
    for i, ch in (("368", "0"), ("3680", "0")):
        assert client.post("/sbt", json={"id": i, "leads": LEADS, "chapter": ch}, headers=hb("6789")).status_code == 201
    sup = {b: [{"agent": f"{b}-SBT-{k}", "role": "hỗ trợ"} for k in range(2)] for b in LEADS}
    assert client.put("/sbt/368/team", json={"support": sup}, headers=hb("6788")).status_code == 200
    assert client.put("/sbt/3680/team", json={"support": sup}, headers=hb("6776")).status_code == 200
    m = client.post("/sbt/368/missions", json={"title": "Website Chương 0"}, headers=hb("6776")).json()
    assert client.get(f"/sbt/missions/{m['mission_key']}", headers=H).json()["sbt_id"] == "368"

    # Gateway 3.0 chỉ nhận SBT có thật + tác nhân đúng nhánh
    assert client.post("/gw3/workers", json={"worker_id": "x", "sbt_id": "6984", "branch": "6789",
                                             "capabilities": ["selftest"]}, headers=H).status_code == 409
    assert client.post("/sbt/368/gw3/workers", json={"worker_id": "6788-SBT-0", "branch": "6789",
                                                      "capabilities": ["selftest"]}, headers=H).status_code == 403
    assert client.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "6984", "seed": 1},
                       headers=H).status_code == 409
    ok = client.post("/sbt/368/gw3/workers", json={"worker_id": "6789-SBT-0", "branch": "6789",
                                                    "capabilities": ["selftest"]}, headers=H)
    assert ok.status_code == 200
    client.post("/sbt/3680/gw3/workers", json={"worker_id": "6788-SBT-1", "branch": "6788",
                                                "capabilities": ["selftest"]}, headers=H)
    t = client.post("/sbt/368/gw3/tasks", json={"kind": "selftest", "seed": 7, "mission_key": m["mission_key"]},
                    headers=H).json()
    again = client.post("/sbt/368/gw3/tasks", json={"kind": "selftest", "seed": 7, "mission_key": m["mission_key"]},
                        headers=H).json()
    assert again["duplicate"] and again["task_id"] == t["task_id"]   # chống chồng chéo
    assert client.post("/gw3/workers/6789-SBT-0/run-once", headers=H).json()["status"] == "REVIEW_REQUIRED"
    rv = client.post(f"/gw3/tasks/{t['task_id']}/review", json={"reviewer_worker": "6788-SBT-1", "verdict": "PASS"},
                     headers=H).json()
    assert rv["status"] == "REVIEWED_PASS"                            # kiểm duyệt bởi SBT khác, không tự ACK

    d = client.post("/sbt/368/decisions", json={"subject": "Nhân rộng"}, headers=hb("6789")).json()
    for b, lead in LEADS.items():
        out = client.post(f"/sbt/decisions/{d['decision_key']}/votes", json={"voter": lead, "approve": True},
                          headers=hb(b)).json()
    assert out["outcome"] == "PASSED_3_3_CHO_HUMAN_GOVERNANCE"
    assert client.get("/sbt/invariants", headers=H).json()["ok"]
    assert client.get("/sbt/audit/verify", headers=H).json()["ok"]
    assert client.get("/gw3/status", headers=H).status_code == 200
