"""P3 • Sửa lỗ hổng 87783 phát hiện trên P2 5176d0a (người kiểm giả tự duyệt PASS) • Trang Website / Link Mẫu.

Phép thử tái hiện đúng các bước trong scripts/p2_review_probe.py của 87783 (17/12/2026) và đòi bị chặn.
"""

import pathlib

import pytest
from fastapi.testclient import TestClient

from cfpq.api import create_app
from cfpq.gw3 import KINDS, Gateway3, GatewayError
from cfpq.sbt import catalog
from cfpq.sbt.page import export_static, render_sbt_page
from cfpq.sbt.store import SbtStore

REPO = pathlib.Path(__file__).resolve().parents[3]
H = {"Authorization": "Bearer t"}
FAKE = "987654321987654321"


def test_87783_fake_reviewer_cannot_approve_even_in_compat_mode():
    c = TestClient(create_app("t", legacy_shared_token=True))
    kind = sorted(KINDS)[0]
    assert c.post("/gw3/workers", headers=H, json={"worker_id": "exec", "sbt_id": "6789", "branch": "6789",
                                                   "capabilities": [kind]}).status_code == 200
    tid = c.post("/gw3/tasks", headers=H, json={"kind": kind, "owner_sbt": "6789", "seed": 1}).json()["task_id"]
    assert c.post("/gw3/workers/exec/run-once", headers=H).json()["status"] == "REVIEW_REQUIRED"
    r = c.post("/gw3/workers", headers=H, json={"worker_id": "fake-reviewer", "sbt_id": FAKE, "branch": "6788",
                                                "capabilities": []})
    assert r.status_code == 409 and "không có trong danh mục" in r.json()["detail"]
    r = c.post(f"/gw3/tasks/{tid}/review", headers=H, json={"reviewer_worker": "fake-reviewer", "verdict": "PASS"})
    assert r.status_code == 409
    assert c.get(f"/gw3/tasks/{tid}", headers=H).json()["status"] == "REVIEW_REQUIRED"   # không thành PASS
    r = c.post("/gw3/workers", headers=H, json={"worker_id": "exec", "sbt_id": "6776", "branch": "6776",
                                                "capabilities": [kind]})
    assert r.status_code == 409 and "đã khoá" in r.json()["detail"]                       # không đổi danh tính
    assert c.get("/gw3/status", headers=H).json()["audit"]["ok"]


def test_core_identity_lock_and_catalog():
    cat = catalog.build(REPO)
    gw = Gateway3(known_ids=lambda i: i in cat and not cat[i]["conflict_range"])
    gw.register_worker("w", "6789", "6789", ["selftest"])
    gw.register_worker("w", "6789", "6789", ["selftest", "health_seir"])     # cùng danh tính: cập nhật được
    with pytest.raises(GatewayError, match="đã khoá"):
        gw.register_worker("w", "6788", "6789", ["selftest"])
    with pytest.raises(GatewayError, match="đã khoá"):
        gw.register_worker("w", "6789", "6788", ["selftest"])
    with pytest.raises(GatewayError, match="danh mục"):
        gw.register_worker("x", FAKE, "6788", [])
    with pytest.raises(GatewayError, match="danh mục"):
        gw.register_worker("x", "69111", "6788", [])                       # dải xung đột 69110–69119
    with pytest.raises(GatewayError, match="danh mục"):
        gw.submit("selftest", FAKE, {})


def test_without_catalog_identity_lock_still_holds():
    gw = Gateway3()
    gw.register_worker("w", "6789", "6789", ["selftest"])
    with pytest.raises(GatewayError, match="đã khoá"):
        gw.register_worker("w", FAKE, "6788", ["selftest"])


# ---------------- Website / Link Mẫu ----------------
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}


@pytest.fixture
def store():
    st = SbtStore("sqlite://", catalog.build(REPO))
    st.create_sbt("368", LEADS, actor_branch="6789")
    return st


def test_page_shows_link_mau_and_three_equal_branches(store):
    h = render_sbt_page(store.get_sbt("368"))
    assert "https://cfp.plus/368" in h and "SANDBOX PRACTICE GO • PRODUCTION NO GO" in h
    for b in ("6789 ⚛ Siêu Lượng Tử", "6788 🤖 Siêu Trí Tuệ", "6776 ⚙ Siêu Phần Mềm"):
        assert b in h
    assert "<form" not in h and "noindex" in h


def test_page_escapes_html(store):
    d = store.get_sbt("368")
    d["branches"]["6789"] = "<script>alert(1)</script>"
    h = render_sbt_page(d)
    assert "<script>" not in h and "&lt;script&gt;" in h


def test_export_static_never_overwrites(store, tmp_path):
    [p] = export_static(store, ["368"], tmp_path)
    assert p == tmp_path / "368" / "index.html" and "Siêu Bộ Tam 368" in p.read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        export_static(store, ["368"], tmp_path)


def test_page_route_read_only(tmp_path):
    app = create_app("op", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO), agent_auth=True)
    c = TestClient(app)
    OP = {"Authorization": "Bearer op", "X-CFP-Branch": "6789"}
    assert c.post("/sbt", json={"id": "368", "leads": LEADS}, headers=OP).status_code == 201
    r = c.get("/sbt/368/page", headers={"Authorization": "Bearer op"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "https://cfp.plus/368" in r.text
    assert c.get("/sbt/368/page").status_code in (401, 422)
    assert c.get("/sbt/99999999999/page", headers={"Authorization": "Bearer op"}).status_code == 404


# ---------------- 87783 lần 2: không bật CFPQ_SBT_DB thì fail-closed ----------------
def _env_app(monkeypatch, **env):
    from cfpq.api import app_from_env
    for k in ("CFPQ_SBT_DB", "CFPQ_REPO_ROOT", "CFPQ_HG_TOKEN", "CFPQ_GW3_DB"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CFPQ_API_TOKEN", "t")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return TestClient(app_from_env())


def test_service_without_sbt_db_refuses_shared_token_reviewer(monkeypatch):
    c = _env_app(monkeypatch)
    kind = sorted(KINDS)[0]
    for body in ({"worker_id": "exec", "sbt_id": "6789", "branch": "6789", "capabilities": [kind]},
                 {"worker_id": "rev", "sbt_id": "368", "branch": "6788", "capabilities": []}):
        r = c.post("/gw3/workers", headers=H, json=body)
        assert r.status_code == 503 and "CFPQ_SBT_DB" in r.json()["detail"]
    assert c.post("/gw3/tasks", headers=H, json={"kind": kind, "owner_sbt": "6789", "seed": 1}).status_code == 503
    assert c.post("/gw3/tasks/T-x/review", headers=H, json={"reviewer_worker": "rev", "verdict": "PASS"}).status_code == 503
    assert c.post("/gw3/workers/exec/run-once", headers=H).status_code == 503
    assert c.get("/gw3/status", headers=H).status_code == 200                   # đọc vẫn được
    assert c.get("/gw3/status", headers=H).json()["counts"].get("REVIEWED_PASS", 0) == 0


def test_service_with_sbt_db_needs_agent_token_for_review(monkeypatch, tmp_path):
    c = _env_app(monkeypatch, CFPQ_SBT_DB=f"sqlite:///{tmp_path / 'sbt.db'}", CFPQ_REPO_ROOT=str(REPO))
    r = c.post("/gw3/workers", headers=H, json={"worker_id": "rev", "sbt_id": "368", "branch": "6788",
                                                "capabilities": []})
    assert r.status_code == 403 and "token riêng" in r.json()["detail"]
    r = c.post("/gw3/tasks/T-x/review", headers=H, json={"reviewer_worker": "rev", "verdict": "PASS"})
    assert r.status_code == 403
