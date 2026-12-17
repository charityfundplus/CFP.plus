"""P3 • Mặc định từ chối token chung • kiểm vượt quyền (Human Governance 17/12/2026, 22:05Z).

1. Mặc định Backend và Gateway 3.0 từ chối token chung (không cần cờ nào).
2. Xác thực riêng từng tác nhân: mỗi tác nhân chỉ làm được đúng quyền, đúng Siêu Bộ Tam, đúng nhánh, đúng danh tính.
Không nới tiêu chuẩn để đạt PASS: mỗi phép thử khẳng định mã lỗi cụ thể và trạng thái không đổi.
"""

import pathlib

import pytest
from fastapi.testclient import TestClient

from cfpq.api import create_app
from cfpq.gw3 import KINDS

REPO = pathlib.Path(__file__).resolve().parents[3]
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}
OP = {"Authorization": "Bearer op"}
KIND = sorted(KINDS)[0]


# ---------------- 1. mặc định từ chối token chung ----------------
def test_default_factory_denies_shared_token_gw3_writes():
    c = TestClient(create_app("op"))                                 # không cờ nào
    for path, body in (("/gw3/workers", {"worker_id": "w", "sbt_id": "368", "branch": "6789", "capabilities": [KIND]}),
                       ("/gw3/tasks", {"kind": KIND, "owner_sbt": "368", "seed": 1}),
                       ("/gw3/tasks/T-x/review", {"reviewer_worker": "w", "verdict": "PASS"}),
                       ("/gw3/tasks/T-x/result", {"worker_id": "w", "lease_id": "x", "output": {}}),
                       ("/gw3/workers/w/run-once", None), ("/gw3/workers/w/claim", None)):
        r = c.post(path, headers=OP, json=body) if body is not None else c.post(path, headers=OP)
        assert r.status_code == 503, (path, r.status_code, r.text)
        assert "fail-closed" in r.json()["detail"]
    assert c.get("/gw3/status", headers=OP).status_code == 200
    assert c.get("/gw3/status", headers=OP).json()["counts"] == {} or \
        sum(c.get("/gw3/status", headers=OP).json()["counts"].values()) == 0


def test_default_factory_with_backend_turns_on_agent_auth_and_denies_shared_token(tmp_path):
    c = TestClient(create_app("op", str(tmp_path / "g.db"), f"sqlite:///{tmp_path / 's.db'}", str(REPO)))
    assert c.app.state.agent_auth is not None                        # bật mặc định khi có backend
    r = c.post("/sbt", json={"id": "368", "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"})
    assert r.status_code == 201                                       # operator dựng SBT
    for path, body in (("/sbt/368/missions", {"title": "x"}),
                       ("/sbt/368/decisions", {"subject": "x"}),
                       ("/sbt/formations", {"kind": "TONG_TEAM_111", "host_team": "368", "name": "Tổng Team 111"})):
        r = c.post(path, json=body, headers={**OP, "X-CFP-Branch": "6789"})
        assert r.status_code == 403, (path, r.status_code, r.text)
        assert "token riêng" in r.json()["detail"]
    r = c.post("/gw3/workers", headers=OP, json={"worker_id": "Lead SLT", "sbt_id": "368", "branch": "6789",
                                                  "capabilities": [KIND]})
    assert r.status_code == 403


def test_backend_without_agent_auth_denies_shared_token_writes(tmp_path):
    c = TestClient(create_app("op", str(tmp_path / "g.db"), f"sqlite:///{tmp_path / 's.db'}", str(REPO),
                              agent_auth=False))
    r = c.post("/sbt", json={"id": "368", "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"})
    assert r.status_code == 503 and "fail-closed" in r.json()["detail"]
    assert c.get("/sbt/368", headers=OP).status_code == 404           # đọc vẫn được, không có gì được ghi


# ---------------- 2. vượt quyền với token riêng ----------------
@pytest.fixture
def env(tmp_path):
    c = TestClient(create_app("op", str(tmp_path / "g.db"), f"sqlite:///{tmp_path / 's.db'}", str(REPO),
                              hg_token="hg-s3cret"))
    sup = {b: [{"agent": f"{b}-SBT-{k}", "role": "hỗ trợ"} for k in range(2)] for b in LEADS}
    for i in ("368", "3680"):
        assert c.post("/sbt", json={"id": i, "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert c.put(f"/sbt/{i}/team", json={"support": sup}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200

    def tok(agent, sbt="368", branch="6789", **kw):
        r = c.post("/auth/agents", json={"agent": agent, "sbt_id": sbt, "branch": branch, **kw}, headers=OP)
        assert r.status_code in (200, 201), r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()
    return c, tok


def test_read_only_agent_cannot_propose(env):
    c, tok = env
    h, _ = tok("6789-SBT-0", scopes=["read"])
    assert c.get("/sbt/368", headers=h).status_code == 200
    assert c.post("/sbt/368/missions", json={"title": "x"}, headers=h).status_code == 403
    assert c.post("/sbt/368/decisions", json={"subject": "x"}, headers=h).status_code == 403


def test_propose_agent_cannot_execute_or_go_official(env):
    c, tok = env
    h, _ = tok("Lead SLT")
    r = c.post("/sbt/368/gw3/workers", json={"worker_id": "Lead SLT", "capabilities": [KIND]}, headers=h)
    assert r.status_code == 403
    r = c.post("/sbt/formations", json={"kind": "TONG_TEAM_111", "host_team": "368", "name": "Tổng Team 111",
                                        "dry_run": False}, headers=h)
    assert r.status_code == 403


def test_agent_cannot_grant_itself_hg_scope(env):
    c, tok = env
    h, cred = tok("Lead SLT")
    body = {"credential_id": cred["credential_id"], "scope": "execute_approved", "hg_ref": "HG-tu-cap"}
    for hh, code in ((h, 403), ({**h, "X-HG-Token": "sai"}, 403)):
        r = c.post("/auth/hg-grants", json=body, headers=hh)
        assert r.status_code == code, r.text      # thiếu hoặc sai X-HG-Token: 403
    assert c.post("/auth/agents", json={"agent": "Lead SLT", "sbt_id": "368", "branch": "6789"},
                  headers=h).status_code == 401                 # tác nhân không tự cấp token
    r = c.post("/sbt/368/gw3/workers", json={"worker_id": "Lead SLT", "capabilities": [KIND]}, headers=h)
    assert r.status_code == 403                                        # vẫn không chạy được


def test_agent_cannot_act_for_other_sbt_branch_or_agent(env):
    c, tok = env
    h, _ = tok("Lead SLT")
    assert c.post("/sbt/3680/missions", json={"title": "x"}, headers=h).status_code == 403     # SBT khác
    d = c.post("/sbt/368/decisions", json={"subject": "x"}, headers=h).json()["decision_key"]
    r = c.post(f"/sbt/decisions/{d}/votes", json={"voter": "Lead STT", "approve": True},
               headers={**h, "X-CFP-Branch": "6788"})                  # giả nhánh và người khác
    assert r.status_code == 403, r.text
    assert c.get(f"/sbt/decisions/{d}", headers=h).json()["outcome"] == "OPEN"


def test_token_for_non_member_refused(env):
    c, _ = env
    r = c.post("/auth/agents", json={"agent": "nguoi-la", "sbt_id": "368", "branch": "6789"}, headers=OP)
    assert r.status_code == 403, r.text


# ---------------- 3. không lộ sơ đồ API (87783, 17/12/2026 23:31Z) ----------------
@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_api_schema_and_docs_routes_are_off(path):
    c = TestClient(create_app("op"))
    assert c.get(path).status_code == 404, path                      # không token
    assert c.get(path, headers=OP).status_code == 404, path          # kể cả có token
    assert c.get("/health").status_code == 200                       # các đường khác vẫn chạy
