"""P3 • Xác thực riêng từng tác nhân • scope tối thiểu read/propose • cổng Human Governance riêng.

Quyết định Human Governance 17/12/2026: mặc định read + propose; offline_access chỉ khi cần thiết;
execute_approved và write_noncanonical kiểm soát riêng theo Human Governance. Kiểm thử bám quyết định, không nới lỏng.
"""

import pathlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from cfpq.agent_auth import AgentCredential, TTL_DEFAULT_S, TTL_OFFLINE_MAX_S
from cfpq.api import create_app
from cfpq.sbt.store import Audit

REPO = pathlib.Path(__file__).resolve().parents[3]
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}
OP = {"Authorization": "Bearer op-t0k"}


def mk(tmp_path, hg="hg-s3cret"):
    app = create_app("op-t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO),
                     agent_auth=True, hg_token=hg)
    c = TestClient(app)
    sup = {b: [{"agent": f"{b}-SBT-{k}", "role": "hỗ trợ"} for k in range(2)] for b in LEADS}
    for i in ("368", "3680"):
        assert c.post("/sbt", json={"id": i, "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert c.put(f"/sbt/{i}/team", json={"support": sup}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    return app, c


def tok(c, agent, sbt, branch, **kw):
    r = c.post("/auth/agents", json={"agent": agent, "sbt_id": sbt, "branch": branch, **kw}, headers=OP)
    return r


def bearer(t):
    return {"Authorization": f"Bearer {t['token']}"}


def hg_mission(c, h, sbt_id, title, hg="hg-s3cret", **body):
    """Chuẩn bị: tạo nhiệm vụ qua cổng Human Governance (THIET-KE điểm 1, cách A của 87783).

    Cấp write_noncanonical tạm cho credential của `h`, tạo nhiệm vụ, rồi thu hồi ngay, nên sau đó quyền của
    credential trở lại như cũ. Chỉ là bước chuẩn bị của phép thử; điều kiện kiểm không đổi."""
    cid = c.app.state.agent_auth.principal(h["Authorization"].split(" ", 1)[1]).credential_id
    HGH = {"X-HG-Token": hg}
    g = c.post("/auth/hg-grants", json={"credential_id": cid, "scope": "write_noncanonical",
                                        "hg_ref": "HG-THU-TAO-NHIEM-VU"}, headers=HGH)
    assert g.status_code == 200, g.text
    r = c.post(f"/sbt/{sbt_id}/missions", json={"title": title, **body}, headers=h)
    assert c.post(f"/auth/hg-grants/{g.json()['grant_id']}/revoke", headers=HGH).status_code == 200
    assert "write_noncanonical" not in c.app.state.agent_auth.principal_by_credential(cid).scopes
    return r


def test_default_scopes_are_read_and_propose_only(tmp_path):
    _, c = mk(tmp_path)
    t = tok(c, "Lead SLT", "368", "6789").json()
    assert t["scopes"] == ["propose", "read"]
    assert t["expires"] - c.app.state.sbt_store.clock() <= TTL_DEFAULT_S + 1


@pytest.mark.parametrize("scope", ["execute_approved", "write_noncanonical"])
def test_hg_scopes_cannot_be_issued_by_operator(tmp_path, scope):
    _, c = mk(tmp_path)
    r = tok(c, "Lead SLT", "368", "6789", scopes=["read", scope])
    assert r.status_code == 403 and "Human Governance" in r.text


def test_offline_access_only_with_reason(tmp_path):
    _, c = mk(tmp_path)
    assert tok(c, "Lead SLT", "368", "6789", scopes=["read", "offline_access"]).status_code == 403
    t = tok(c, "Lead SLT", "368", "6789", scopes=["read", "offline_access"],
            offline_reason="Worker Windows SBT chạy theo giờ, không có người trực").json()
    assert t["expires"] - c.app.state.sbt_store.clock() <= TTL_OFFLINE_MAX_S + 1


def test_token_only_for_real_branch_member_and_stored_hashed(tmp_path):
    app, c = mk(tmp_path)
    assert tok(c, "6788-SBT-0", "368", "6789").status_code == 403         # sai nhánh
    assert tok(c, "Người lạ", "368", "6789").status_code == 403
    t = tok(c, "6789-SBT-0", "368", "6789").json()
    st = app.state.sbt_store
    with st._sm() as s:
        rows = list(s.scalars(select(AgentCredential)))
        dump = " ".join(a.data for a in s.scalars(select(Audit)))
    assert all(r.token_sha256 != t["token"] for r in rows) and t["token"] not in dump


def test_operator_cannot_act_as_agent(tmp_path):
    _, c = mk(tmp_path)
    h = {**OP, "X-CFP-Branch": "6789"}
    assert c.post("/sbt/368/missions", json={"title": "x"}, headers=h).status_code == 403
    assert c.post("/sbt/368/decisions", json={"subject": "x"}, headers=h).status_code == 403
    assert c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 1}, headers=OP).status_code == 403
    assert c.get("/sbt/368", headers=OP).status_code == 200                # đọc vẫn được


def test_agent_scoped_to_own_sbt_and_own_identity(tmp_path):
    _, c = mk(tmp_path)
    slt = bearer(tok(c, "Lead SLT", "368", "6789").json())
    assert c.post("/sbt/368/missions", json={"title": "Website Chương 0"}, headers=slt).status_code == 403
    assert hg_mission(c, slt, "368", "Website Chương 0").status_code == 201                # tạo qua cổng HG
    assert c.post("/sbt/3680/missions", json={"title": "x"}, headers=slt).status_code == 403
    assert c.post("/sbt", json={"id": "87783", "leads": LEADS}, headers=slt).status_code == 403
    d = c.post("/sbt/368/decisions", json={"subject": "Nhân rộng"}, headers=slt).json()
    # header tự khai nhánh khác bị bỏ qua: nhánh lấy từ token
    r = c.post(f"/sbt/decisions/{d['decision_key']}/votes", json={"voter": "Lead STT", "approve": True},
               headers={**slt, "X-CFP-Branch": "6788"})
    assert r.status_code == 403
    out = c.post(f"/sbt/decisions/{d['decision_key']}/votes", json={"voter": "Lead SLT", "approve": True},
                 headers={**slt, "X-CFP-Branch": "6788"}).json()
    assert out["votes"] == {"6789": True} and out["outcome"] == "OPEN"
    for b, lead in (("6788", "Lead STT"), ("6776", "Lead SPM")):
        h = bearer(tok(c, lead, "368", b).json())
        out = c.post(f"/sbt/decisions/{d['decision_key']}/votes", json={"voter": lead, "approve": True},
                     headers=h).json()
    assert out["outcome"] == "PASSED_3_3_CHO_HUMAN_GOVERNANCE"


def test_execute_requires_separate_hg_gate(tmp_path):
    _, c = mk(tmp_path)
    HG = {"X-HG-Token": "hg-s3cret"}
    sub = bearer(tok(c, "Lead SLT", "368", "6789").json())
    mk368 = hg_mission(c, sub, "368", "Nhiệm vụ thử").json()["mission_key"]
    w = tok(c, "6789-SBT-0", "368", "6789").json()
    body = {"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "capabilities": ["selftest"]}
    r = c.post("/gw3/workers", json=body, headers=bearer(w))
    assert r.status_code == 403 and "Human Governance" in r.text
    g = {"credential_id": w["credential_id"], "scope": "execute_approved", "hg_ref": "HG-505-20261217",
         "role": "executor", "mission_key": mk368}
    assert c.post("/auth/hg-grants", json=g, headers={**OP, "X-HG-Token": "op-t0k"}).status_code == 403
    assert c.post("/auth/hg-grants", json={**g, "hg_ref": ""}, headers=HG).status_code == 403
    assert c.post("/auth/hg-grants", json={**g, "scope": "propose"}, headers=HG).status_code == 403
    # HG 22:30Z: execute_approved phải có vai trò, đúng một nhiệm vụ và thời hạn
    assert c.post("/auth/hg-grants", json={**g, "role": ""}, headers=HG).status_code == 403
    assert c.post("/auth/hg-grants", json={**g, "mission_key": ""}, headers=HG).status_code == 403
    assert c.post("/auth/hg-grants", json={**g, "mission_key": "khong-co"}, headers=HG).status_code == 403
    assert c.post("/auth/hg-grants", json={**g, "ttl_s": 8 * 86400}, headers=HG).status_code == 403
    assert c.post("/auth/hg-grants", json={**g, "role": "reviewer"}, headers=HG).status_code == 403  # cùng SBT
    ok = c.post("/auth/hg-grants", json=g, headers=HG).json()
    assert "execute_approved" in ok["scopes"] and ok["role"] == "executor" and ok["mission_key"] == mk368
    assert c.post("/gw3/workers", json=body, headers=bearer(w)).status_code == 200
    # token của tác nhân này không đăng ký / chạy hộ tác nhân khác
    assert c.post("/gw3/workers", json={**body, "worker_id": "6789-SBT-1"}, headers=bearer(w)).status_code == 403
    assert c.post("/gw3/workers/6789-SBT-1/run-once", headers=bearer(w)).status_code == 403

    free = c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 2}, headers=sub).json()
    t = c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 3, "mission_key": mk368},
               headers=sub).json()
    assert c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "3680", "seed": 3},
                  headers=sub).status_code == 403
    r = c.post("/gw3/workers/6789-SBT-0/run-once", headers=bearer(w)).json()
    assert r["task_id"] == t["task_id"] and r["status"] == "REVIEW_REQUIRED"     # chỉ nhận việc của nhiệm vụ được cấp
    assert c.post("/gw3/workers/6789-SBT-0/run-once", headers=bearer(w)).json() == {"idle": True}
    assert c.get(f"/gw3/tasks/{free['task_id']}", headers=OP).json()["status"] == "QUEUED"
    # người thực hiện không tự kiểm chứng việc của mình
    self_rev = c.post(f"/gw3/tasks/{t['task_id']}/review", json={"reviewer_worker": "6789-SBT-0", "verdict": "PASS"},
                      headers=bearer(w))
    assert self_rev.status_code == 403

    rev = tok(c, "6788-SBT-1", "3680", "6788").json()
    assert c.post(f"/gw3/tasks/{t['task_id']}/review", json={"reviewer_worker": "6788-SBT-1", "verdict": "PASS"},
                  headers=bearer(rev)).status_code == 403                         # chưa có vai trò reviewer
    g2 = {"credential_id": rev["credential_id"], "scope": "execute_approved", "hg_ref": "HG-505-20261217",
          "role": "reviewer", "mission_key": mk368, "ttl_s": 3600}
    assert c.post("/auth/hg-grants", json={**g2, "role": "executor"}, headers=HG).status_code == 403  # khác SBT
    assert c.post("/auth/hg-grants", json=g2, headers=HG).status_code == 200
    c.post("/gw3/workers", json={"worker_id": "6788-SBT-1", "sbt_id": "3680", "branch": "6788",
                                 "capabilities": ["selftest"]}, headers=bearer(rev))
    assert c.post("/gw3/workers/6788-SBT-1/run-once", headers=bearer(rev)).status_code == 403   # kiểm chứng không thực hiện
    fake = c.post(f"/gw3/tasks/{t['task_id']}/review", json={"reviewer_worker": "6789-SBT-0", "verdict": "PASS"},
                  headers=bearer(rev))
    assert fake.status_code == 403                                     # không khai tên tác nhân khác
    real = c.post(f"/gw3/tasks/{t['task_id']}/review", json={"reviewer_worker": "6788-SBT-1", "verdict": "PASS"},
                  headers=bearer(rev)).json()
    assert real["status"] == "REVIEWED_PASS"


def test_exec_grant_expires_and_can_be_revoked(tmp_path):
    app, c = mk(tmp_path)
    HG = {"X-HG-Token": "hg-s3cret"}
    store = app.state.sbt_store
    sub = bearer(tok(c, "Lead SLT", "368", "6789").json())
    m = hg_mission(c, sub, "368", "Nhiệm vụ có hạn").json()["mission_key"]
    w = tok(c, "6789-SBT-0", "368", "6789").json()
    g = {"credential_id": w["credential_id"], "scope": "execute_approved", "hg_ref": "HG-505-20261217",
         "role": "executor", "mission_key": m, "ttl_s": 60}
    gid = c.post("/auth/hg-grants", json=g, headers=HG).json()["grant_id"]
    body = {"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "capabilities": ["selftest"]}
    assert c.post("/gw3/workers", json=body, headers=bearer(w)).status_code == 200
    assert c.post(f"/auth/hg-grants/{gid}/revoke", headers={"X-HG-Token": "sai"}).status_code == 403
    assert c.post(f"/auth/hg-grants/{gid}/revoke", headers=HG).json()["revoked"] is True
    assert c.post("/gw3/workers/6789-SBT-0/run-once", headers=bearer(w)).status_code == 403   # đã thu hồi
    gid2 = c.post("/auth/hg-grants", json=g, headers=HG).json()["grant_id"]
    assert gid2 != gid
    assert c.post("/gw3/workers/6789-SBT-0/run-once", headers=bearer(w)).json() == {"idle": True}
    real_clock = store.clock
    store.clock = lambda: real_clock() + 61                           # quá thời hạn 60 giây
    try:
        assert c.post("/gw3/workers/6789-SBT-0/run-once", headers=bearer(w)).status_code == 403
    finally:
        store.clock = real_clock


def test_hg_gate_closed_without_hg_token(tmp_path):
    _, c = mk(tmp_path, hg=None)
    w = tok(c, "6789-SBT-0", "368", "6789").json()
    r = c.post("/auth/hg-grants", json={"credential_id": w["credential_id"], "scope": "execute_approved",
                                        "hg_ref": "HG-1"}, headers={"X-HG-Token": "anything"})
    assert r.status_code == 503


def test_official_formation_needs_write_noncanonical(tmp_path):
    _, c = mk(tmp_path)
    t = tok(c, "Lead SLT", "368", "6789").json()
    body = {"kind": "TONG_TEAM_111", "host_team": "368", "name": "Tổng Team 111"}
    assert c.post("/sbt/formations", json={**body, "dry_run": False}, headers=bearer(t)).status_code == 403
    assert c.post("/sbt/formations", json=body, headers=bearer(t)).status_code == 201   # bản thử (dry_run) được


def test_expired_and_revoked_tokens_rejected(tmp_path):
    app, c = mk(tmp_path)
    st = app.state.sbt_store
    t = tok(c, "Lead SLT", "368", "6789", ttl_s=5).json()
    assert c.get("/sbt/368", headers=bearer(t)).status_code == 200
    real = st.clock
    st.clock = lambda: real() + 10
    try:
        assert c.get("/sbt/368", headers=bearer(t)).status_code == 401
    finally:
        st.clock = real
    t2 = tok(c, "Lead SLT", "368", "6789").json()
    assert c.post(f"/auth/agents/{t2['credential_id']}/revoke", headers=OP).json()["revoked"]
    assert c.get("/sbt/368", headers=bearer(t2)).status_code == 401
    with st._sm() as s:                                                # thu hồi không xoá bản ghi
        assert s.execute(text("select count(*) from agent_credential")).scalar() == 2
    with st._sm() as s:
        ev = [a.event for a in s.scalars(select(Audit))]
    assert "AGENT_TOKEN_REVOKED" in ev and st.verify_audit()["ok"]
