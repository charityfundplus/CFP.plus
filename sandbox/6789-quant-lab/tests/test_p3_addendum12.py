"""ADDENDUM-12 điểm 1–4 • T10–T12 (+ cấp lại token) • Gateway 3.0, chạy trên SQLite và PostgreSQL.

T10 offline_access không vượt 7 ngày.
T11 token SI AI thường (thành viên hỗ trợ, read/propose) không sửa Team, không tạo nhiệm vụ. Token người dẫn dắt
    tạo được nhiệm vụ (chỉ nhân bản Team, không thêm bớt ai) nhưng không sửa thành viên Team nào (THIET-KE dòng 1).
G1/G8/G10 (87783, bản cb93586): người dẫn dắt không sửa nhánh khác, không bỏ người khỏi Team nhiệm vụ, không tự vào
    nhánh khác; một tác nhân chỉ thuộc một nhánh, áp cả cho đường operator và cổng HG.
T12 rời Team thì mất quyền ở lần gọi kế tiếp; cổng HG không cấp executor cho người đã rời Team nhiệm vụ.
T4  mỗi tác nhân một token còn hiệu lực cho mỗi Siêu Bộ Tam; giới hạn số lần cấp trong 24 giờ; mỗi lần cấp có audit.
Không cấp token thật. Không nới điều kiện của test cũ.
"""

import os
import pathlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from cfpq.agent_auth import AgentCredential, HgGrant, TOKEN_ISSUE_MAX, TTL_OFFLINE_MAX_S
from cfpq.api import create_app
from cfpq.sbt.store import Audit

REPO = pathlib.Path(__file__).resolve().parents[3]
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}
OP = {"Authorization": "Bearer op-t0k"}
HG = {"X-HG-Token": "hg-s3cret"}


def sup(drop: str = "") -> dict:
    return {"support": {b: [{"agent": f"{b}-SBT-{k}", "role": "hỗ trợ"} for k in range(2)
                            if f"{b}-SBT-{k}" != drop] for b in LEADS}}


PG = os.getenv("CFPQ_TEST_PG_URL")


@pytest.fixture(params=["sqlite"] + (["postgres"] if PG else []))
def dbk(request):
    return request.param


def mk(tmp_path, dbk="sqlite"):
    if dbk == "postgres":
        from tests.test_sbt_backend import _fresh_pg
        _fresh_pg().dispose()
        db = PG
    else:
        db = f"sqlite:///{tmp_path / 'sbt.db'}"
    app = create_app("op-t0k", str(tmp_path / "gw3.db"), db, str(REPO), agent_auth=True, hg_token="hg-s3cret")
    c = TestClient(app)
    for i in ("368", "3680"):
        assert c.post("/sbt", json={"id": i, "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert c.put(f"/sbt/{i}/team", json=sup(), headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    return app, c


def tok(c, agent, sbt="368", branch="6789", **kw):
    r = c.post("/auth/agents", json={"agent": agent, "sbt_id": sbt, "branch": branch, **kw}, headers=OP)
    assert r.status_code == 201, r.text
    return r.json()


def B(t):
    return {"Authorization": f"Bearer {t['token']}"}


def test_t10_offline_access_capped_at_7_days(tmp_path, dbk):
    _, c = mk(tmp_path, dbk)
    assert TTL_OFFLINE_MAX_S == 7 * 86400
    t = tok(c, "Lead SLT", scopes=["read", "offline_access"], offline_reason="Worker chạy đêm, không người trực",
            ttl_s=30 * 86400)
    assert t["expires"] - c.app.state.sbt_store.clock() <= 7 * 86400 + 1


def hg_writer(c, agent="6789-SBT-1", branch="6789"):
    """Tác nhân có write_noncanonical cấp qua cổng Human Governance (chuỗi HG chỉ có trong test)."""
    w = tok(c, agent, branch=branch)
    g = c.post("/auth/hg-grants", json={"credential_id": w["credential_id"], "scope": "write_noncanonical",
                                        "hg_ref": "HG-THU-505"}, headers=HG)
    assert g.status_code == 200, g.text
    return B(w)


def test_t11_support_member_cannot_edit_team_or_create_mission(tmp_path, dbk):
    _, c = mk(tmp_path, dbk)
    m = B(tok(c, "6789-SBT-0"))
    assert c.put("/sbt/368/team", json=sup(), headers=m).status_code == 403
    assert c.post("/sbt/368/missions", json={"title": "x"}, headers=m).status_code == 403
    lead = B(tok(c, "Lead SLT"))
    mk368 = c.post("/sbt/368/missions", json={"title": "Nhiệm vụ của người dẫn dắt"}, headers=lead)
    assert mk368.status_code == 201
    key = mk368.json()["mission_key"]
    assert c.put(f"/sbt/missions/{key}/team", json=sup(), headers=m).status_code == 403
    assert c.put(f"/sbt/missions/{key}/team", json=sup(), headers=lead).status_code == 403     # dẫn dắt: không sửa
    assert c.put("/sbt/368/team", json=sup(), headers=lead).status_code == 403                  # kể cả nhánh mình
    assert c.put("/sbt/3680/team", json=sup(), headers=lead).status_code == 403                 # SBT khác
    assert c.get("/sbt/368", headers=m).status_code == 200
    # qua cổng HG (write_noncanonical): tạo nhiệm vụ, sửa Team nhiệm vụ và Team gốc được
    w = hg_writer(c)
    assert c.post("/sbt/368/missions", json={"title": "qua HG"}, headers=w).status_code == 201
    assert c.put(f"/sbt/missions/{key}/team", json=sup(), headers=w).status_code == 200
    assert c.put("/sbt/368/team", json=sup(), headers=w).status_code == 200
    # operator vẫn đặt Team gốc như trước
    assert c.put("/sbt/368/team", json=sup(), headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200


def _team_events(st, ref="368"):
    with st._sm() as s:
        return [a.event for a in s.scalars(select(Audit).where(Audit.ref == ref))
                if a.event in ("TEAM_SET", "MISSION_TEAM_SET", "AGENT_TOKEN_REVOKED")]


def test_g1_lead_cannot_replace_other_branch(tmp_path, dbk):
    app, c = mk(tmp_path, dbk)
    st = app.state.sbt_store
    lead = B(tok(c, "Lead SLT", branch="6789"))
    victim = tok(c, "6788-SBT-0", branch="6788")
    before = _team_events(st)
    team = sup()
    team["support"]["6788"] = [{"agent": "6788-SBT-9", "role": "thay"}, {"agent": "6788-SBT-8", "role": "thay"}]
    assert c.put("/sbt/368/team", json=team, headers=lead).status_code == 403
    assert c.get("/sbt/368", headers=B(victim)).status_code == 200                  # thành viên 6788 giữ token
    assert c.get("/sbt/368", headers=lead).json()["team"]["6788"] == sup()["support"]["6788"]
    assert _team_events(st) == before                                                # không ghi gì
    assert st.verify_audit()["ok"]


def test_g8_lead_cannot_remove_member_from_mission_team(tmp_path, dbk):
    app, c = mk(tmp_path, dbk)
    st = app.state.sbt_store
    lead = B(tok(c, "Lead SLT", branch="6789"))
    key = c.post("/sbt/368/missions", json={"title": "Nhiệm vụ G8"}, headers=lead).json()["mission_key"]
    w0 = tok(c, "6776-SBT-0", branch="6776")
    gr = c.post("/auth/hg-grants", json={"credential_id": w0["credential_id"], "scope": "execute_approved",
                                         "hg_ref": "HG-THU-505", "role": "executor", "mission_key": key}, headers=HG)
    assert gr.status_code == 200, gr.text
    r = c.put(f"/sbt/missions/{key}/team", json=sup(drop="6776-SBT-0"), headers=lead)
    assert r.status_code == 403
    assert {"agent": "6776-SBT-0", "role": "hỗ trợ"} in c.get(f"/sbt/missions/{key}", headers=lead).json()["team"]["6776"]
    with st._sm() as s:
        assert not s.get(HgGrant, gr.json()["grant_id"]).revoked                     # quyền executor còn nguyên


def test_g10_lead_cannot_join_other_branch(tmp_path, dbk):
    app, c = mk(tmp_path, dbk)
    lead = B(tok(c, "Lead SLT", branch="6789"))
    team = sup()
    team["support"]["6788"].append({"agent": "Lead SLT", "role": "tự vào"})
    assert c.put("/sbt/368/team", json=team, headers=lead).status_code == 403
    # đường operator và cổng HG cũng không đưa người dẫn dắt 6789 vào nhánh 6788 (409, không ghi)
    assert c.put("/sbt/368/team", json=team, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 409
    assert c.put("/sbt/368/team", json=team, headers=hg_writer(c)).status_code == 409
    # vì thế operator không cấp được token nhánh 6788 cho người dẫn dắt 6789
    r = c.post("/auth/agents", json={"agent": "Lead SLT", "sbt_id": "368", "branch": "6788"}, headers=OP)
    assert r.status_code == 403


def test_one_agent_one_branch_everywhere(tmp_path, dbk):
    app, c = mk(tmp_path, dbk)
    st = app.state.sbt_store
    two = sup()
    two["support"]["6776"].append({"agent": "6789-SBT-0", "role": "hai nhánh"})
    opb = {**OP, "X-CFP-Branch": "6788"}
    r = c.put("/sbt/368/team", json=two, headers=opb)
    assert r.status_code == 409 and "một tác nhân chỉ thuộc một nhánh" in r.text
    w = hg_writer(c)
    assert c.put("/sbt/368/team", json=two, headers=w).status_code == 409
    key = c.post("/sbt/368/missions", json={"title": "Nhiệm vụ một nhánh"}, headers=w).json()["mission_key"]
    r = c.put(f"/sbt/missions/{key}/team", json=two, headers=w)
    assert r.status_code == 409 and "một tác nhân chỉ thuộc một nhánh" in r.text
    # người dẫn dắt nhánh này không vào hỗ trợ nhánh khác, ở Team nhiệm vụ cũng vậy
    lead_in = sup()
    lead_in["support"]["6789"].append({"agent": "Lead STT", "role": "dẫn dắt 6788"})
    assert c.put(f"/sbt/missions/{key}/team", json=lead_in, headers=w).status_code == 409
    assert c.put("/sbt/368/team", json=lead_in, headers=opb).status_code == 409
    assert st.verify_audit()["ok"]


def test_t12_leaving_team_revokes_token_next_call(tmp_path, dbk):
    app, c = mk(tmp_path, dbk)
    st = app.state.sbt_store
    t = tok(c, "6789-SBT-1")
    assert c.get("/sbt/368", headers=B(t)).status_code == 200
    assert c.put("/sbt/368/team", json=sup(drop="6789-SBT-1"), headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    assert c.get("/sbt/368", headers=B(t)).status_code == 401
    with st._sm() as s:
        row = s.get(AgentCredential, t["credential_id"])
        assert row is not None and row.revoked                                          # thu hồi, không xoá
        ev = [(a.event, a.data) for a in s.scalars(select(Audit))]
    assert any(e == "AGENT_TOKEN_REVOKED" and "roi_team" in d for e, d in ev)
    assert any(e == "TEAM_SET" and "6789-SBT-1" in d and "removed" in d for e, d in ev)
    assert st.verify_audit()["ok"]
    # đã rời Team gốc thì không được cấp token mới
    r = c.post("/auth/agents", json={"agent": "6789-SBT-1", "sbt_id": "368", "branch": "6789"}, headers=OP)
    assert r.status_code == 403


def test_t12_hg_gate_checks_mission_team(tmp_path, dbk):
    app, c = mk(tmp_path, dbk)
    st = app.state.sbt_store
    lead = B(tok(c, "Lead SLT"))
    key = c.post("/sbt/368/missions", json={"title": "Nhiệm vụ thử Team"}, headers=lead).json()["mission_key"]
    w0 = tok(c, "6789-SBT-0")
    g = {"credential_id": w0["credential_id"], "scope": "execute_approved", "hg_ref": "HG-THU-505",
         "role": "executor", "mission_key": key}
    gr = c.post("/auth/hg-grants", json=g, headers=HG)
    assert gr.status_code == 200, gr.text
    with st._sm() as s:
        assert not s.get(HgGrant, gr.json()["grant_id"]).revoked
    # bỏ 6789-SBT-0 khỏi Team nhiệm vụ → quyền execute_approved của nhiệm vụ đó bị thu hồi trong cùng giao dịch
    assert c.put(f"/sbt/missions/{key}/team", json=sup(drop="6789-SBT-0"),
                 headers=hg_writer(c, "6788-SBT-1", "6788")).status_code == 200
    with st._sm() as s:
        assert s.get(HgGrant, gr.json()["grant_id"]).revoked
    assert c.get("/sbt/368", headers=B(w0)).status_code == 200                        # vẫn trong Team gốc: còn đọc
    # cổng HG không cấp executor cho người không thuộc Team nhiệm vụ
    r = c.post("/auth/hg-grants", json=g, headers=HG)
    assert r.status_code == 403 and "Team của nhiệm vụ" in r.text


def test_t4_one_live_token_per_agent_and_issue_limit(tmp_path, dbk):
    app, c = mk(tmp_path, dbk)
    st = app.state.sbt_store
    t1 = tok(c, "6789-SBT-0")
    t2 = tok(c, "6789-SBT-0")
    assert c.get("/sbt/368", headers=B(t1)).status_code == 401                        # token cũ bị thay
    assert c.get("/sbt/368", headers=B(t2)).status_code == 200
    for _ in range(TOKEN_ISSUE_MAX - 2):
        tok(c, "6789-SBT-0")
    r = c.post("/auth/agents", json={"agent": "6789-SBT-0", "sbt_id": "368", "branch": "6789"}, headers=OP)
    assert r.status_code == 403 and "tối đa" in r.text
    with st._sm() as s:
        live = [x for x in s.scalars(select(AgentCredential).where(AgentCredential.agent == "6789-SBT-0"))
                if not x.revoked]
        issued = sum(1 for a in s.scalars(select(Audit)) if a.event == "AGENT_TOKEN_ISSUED"
                     and "6789-SBT-0" in a.data)
        dump = " ".join(a.data for a in s.scalars(select(Audit)))
    assert len(live) == 1 and issued == TOKEN_ISSUE_MAX
    assert t1["token"] not in dump and t2["token"] not in dump
    # sau 24 giờ thì cấp lại được
    real = st.clock
    st.clock = lambda: real() + 86401
    try:
        assert c.post("/auth/agents", json={"agent": "6789-SBT-0", "sbt_id": "368", "branch": "6789"},
                      headers=OP).status_code == 201
    finally:
        st.clock = real
