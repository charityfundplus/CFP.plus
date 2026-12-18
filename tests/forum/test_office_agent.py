"""T1–T15 • đường SI AI của Văn Phòng 3374 bằng token Gateway 3.0, trên PostgreSQL thật (cục bộ).

Cần CFP_AGENT_TEST_PG_ADMIN (URL quản trị PG, vd postgresql+psycopg://postgres@/postgres?host=/tmp/rlslab&port=55432)
và CFP_GW3_SRC (thư mục sandbox/6789-quant-lab của nhánh Backend). Thiếu → bỏ qua cả tệp (không tính là đạt).
Mỗi lần chạy tạo 2 CSDL mới + 1 role chỉ đọc mật khẩu ngẫu nhiên, không chạm Supabase/Render/Production.
Token, mật khẩu chỉ nằm trong bộ nhớ tiến trình; T9 quét để chắc không ghi xuống CSDL.
"""
import os
import pathlib
import secrets
import sys
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

ADMIN = os.environ.get("CFP_AGENT_TEST_PG_ADMIN")
GW3 = os.environ.get("CFP_GW3_SRC")
pytestmark = pytest.mark.skipif(not (ADMIN and GW3), reason="cần PG cục bộ và mã Gateway 3.0 (xem docstring)")

from services.forum.app import Stores, create_app                                    # noqa: E402
from tests.forum.office_flow import CID, H, ok, register, run_flow                   # noqa: E402
from tests.forum.test_office_api import grant as office_grant                       # noqa: E402

BR = ("6789", "6788", "6776")


class Clock:
    """Giờ thật cộng độ lệch điều khiển được (để thử hết hạn mà không phải chờ)."""

    def __init__(self):
        self.offset = 0.0

    def __call__(self):
        return time.time() + self.offset


def _leads(i):
    return {b: f"SI-{b}@{i}" for b in BR}


def _support(i, drop=()):
    return {"support": {b: [{"agent": f"SI-{b}-ho-tro@{i}", "role": "hỗ trợ thử"}] for b in BR if b not in drop}
            | {b: [] for b in drop}}


@pytest.fixture(scope="module")
def w(tmp_path_factory):
    sys.path.insert(0, GW3)
    from cfpq.agent_auth import AgentAuth
    from cfpq.api import create_app as gw_app
    from cfpq.sbt.store import SbtStore
    from services.forum.office_agent import AgentGate, install, reader_grant_sql

    os.environ.update(CFP_FORUM_RL_AUTH_PER_MIN="1000", CFP_FORUM_RL_WRITE_PER_MIN="1000", CFP_FORUM_COOKIE_SECURE="0")
    tag = secrets.token_hex(4)
    sbt_db, off_db, reader = f"t15_sbt_{tag}", f"t15_off_{tag}", f"forum_agent_reader_{tag}"
    reader_pw = secrets.token_urlsafe(24)
    adm = create_engine(ADMIN, isolation_level="AUTOCOMMIT")
    with adm.connect() as c:
        c.exec_driver_sql(f"CREATE DATABASE {sbt_db}")
        c.exec_driver_sql(f"CREATE DATABASE {off_db}")
        # CREATE ROLE không nhận tham số ràng buộc ($1); token_urlsafe chỉ có [A-Za-z0-9_-] nên đặt literal an toàn
        assert reader_pw.replace("-", "").replace("_", "").isalnum()
        c.exec_driver_sql(f"CREATE ROLE {reader} LOGIN PASSWORD '{reader_pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
    base, _, q = ADMIN.partition("?")
    root = base.rsplit("/", 1)[0]
    sbt_url, off_url = f"{root}/{sbt_db}?{q}", f"{root}/{off_db}?{q}"
    repo = pathlib.Path(GW3).resolve().parents[1]

    # Gateway 3.0 + Backend SBT (người ghi = chủ CSDL). Token operator/HG là chuỗi ngẫu nhiên chỉ trong test.
    op, hg = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
    d = tmp_path_factory.mktemp("gw")
    gapp = gw_app(op, str(d / "gw3.db"), sbt_url, str(repo), hg_token=hg)
    g = TestClient(gapp)
    OP, HG = {"Authorization": f"Bearer {op}"}, {"X-HG-Token": hg}
    for i in ("368", "87783"):
        assert g.post("/sbt", json={"id": i, "leads": _leads(i)}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert g.put(f"/sbt/{i}/team", json=_support(i), headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    with create_engine(sbt_url).begin() as c:
        for s in reader_grant_sql(reader):
            c.exec_driver_sql(s)
    toks: list[str] = [op, hg, reader_pw]

    def issue(agent, sbt, branch, scopes=("read",), **kw):
        r = g.post("/auth/agents", json={"agent": agent, "sbt_id": sbt, "branch": branch, "scopes": list(scopes), **kw},
                   headers=OP)
        assert r.status_code == 201, r.text
        j = r.json()
        toks.append(j["token"])
        return {"Authorization": f"Bearer {j['token']}"}, j["credential_id"]

    def hg_grant(cid, role, mk, ttl=None):
        body = {"credential_id": cid, "scope": "execute_approved", "hg_ref": "HG-THU-CUC-BO-T15", "role": role,
                "mission_key": mk}
        if ttl:
            body["ttl_s"] = ttl
        return g.post("/auth/hg-grants", json=body, headers=HG)

    setup_h, setup_cid = issue("SI-6788@368", "368", "6788", scopes=("read", "propose"))   # chỉ để tạo nhiệm vụ

    def mission(title):
        """Chuẩn bị: tạo nhiệm vụ chỉ qua cổng HG (THIET-KE điểm 1, cách A của 87783). Token tác nhân không có
        write_noncanonical thì nhận 403; cấp tạm qua cổng HG, tạo, rồi thu hồi ngay."""
        assert g.post("/sbt/368/missions", json={"title": title}, headers=setup_h).status_code == 403
        gr = g.post("/auth/hg-grants", json={"credential_id": setup_cid, "scope": "write_noncanonical",
                                             "hg_ref": "HG-THU-CUC-BO-T15"}, headers=HG)
        assert gr.status_code == 200, gr.text
        r = g.post("/sbt/368/missions", json={"title": title}, headers=setup_h)
        assert g.post(f"/auth/hg-grants/{gr.json()['grant_id']}/revoke", headers=HG).status_code == 200
        assert r.status_code == 201, r.text
        # 87783: quyền đã mất thật sau thu hồi (lần gọi kế bị 403, không còn write_noncanonical)
        assert g.post("/sbt/368/missions", json={"title": title}, headers=setup_h).status_code == 403
        assert "write_noncanonical" not in gapp.state.agent_auth.principal_by_credential(setup_cid).scopes
        return r.json()["mission_key"]

    # Role chỉ đọc của Diễn đàn: SbtStore + AgentAuth trên đúng 6 bảng. Dựng URL theo đúng tên role chỉ đọc
    # (87783: thay chuỗi "postgres@" sẽ lặng lẽ giữ tài khoản quản trị nếu tên quản trị khác).
    reader_url = make_url(ADMIN).set(username=reader, password=reader_pw, database=sbt_db)
    assert reader_url.username == reader and reader_url.username != make_url(ADMIN).username
    reader_url = reader_url.render_as_string(hide_password=False)
    clk = Clock()
    rstore = SbtStore(reader_url, clock=clk)
    with rstore.engine.connect() as c:
        assert c.execute(text("select current_user")).scalar() == reader
    gate = AgentGate(AgentAuth(rstore, None))

    # Diễn đàn: auth + 2 diễn đàn SQLite tạm, Văn Phòng trên PG
    fd = tmp_path_factory.mktemp("forum")
    st = Stores(f"sqlite:///{fd / 'auth.db'}", {"sieu-bo-doi": f"sqlite:///{fd / 'a.db'}",
                                                "si-ai-hstdn": f"sqlite:///{fd / 'b.db'}"}, off_url)
    app = create_app(st)
    def walk(routes):                     # FastAPI mới gói router con trong _IncludedRouter (original_router)
        for r in routes:
            yield r
            if hasattr(r, "original_router"):
                yield from walk(r.original_router.routes)

    close_route = next(r for r in walk(app.routes) if getattr(r, "path", "") == "/api/office/tasks/{tid}/close")
    req = next(dd.call for dd in close_route.dependant.dependencies if dd.call.__name__ == "require_user")
    current_user = next(x.cell_contents for x in req.__closure__ if callable(x.cell_contents)
                        and getattr(x.cell_contents, "__name__", "") == "current_user")
    install(app, st.office, gate, current_user)
    gov, lead, rev, other, bot = (TestClient(app) for _ in range(5))
    ids = {"gov": register(gov, f"gov{tag}@example.org", "Governance"),
           "lead": register(lead, f"lead{tag}@example.org", "Lead"),
           "rev": register(rev, f"rev{tag}@example.org", "Reviewer"),
           "other": register(other, f"oth{tag}@example.org", "Người khác")}
    urls = {"office": off_url}
    office_grant(urls, st, ids["gov"], "governance")
    office_grant(urls, st, ids["rev"], "reviewer")
    flow = run_flow(gov, lead, rev, ids["lead"], ids["rev"], prefix=f"t15{tag}")
    n = {"k": 0}

    def task(title):
        n["k"] += 1
        body = {"pair_id": flow["pair"], "title": f"{title} {tag}", "acceptance": "Theo tiêu chí T1–T15",
                "reviewer_id": ids["rev"], "idempotency_key": f"t15-{tag}-{n['k']}", "refs": [f"registry:{CID}"]}
        return ok(lead.post("/api/office/tasks", json=body, headers=H), 201)["id"]

    def bind(tid, mk, ex, rv, who=None):
        return (who or lead).put(f"/api/office/agent/tasks/{tid}/binding",
                                 json={"mission_key": mk, "assignee_agent": ex, "reviewer_agent": rv}, headers=H)

    yield dict(g=g, OP=OP, HG=HG, issue=issue, hg_grant=hg_grant, mission=mission, clk=clk, gate=gate, app=app,
               bot=bot, lead=lead, gov=gov, rev=rev, other=other, ids=ids, flow=flow, task=task, bind=bind, toks=toks,
               sbt_url=sbt_url, off_url=off_url, reader_url=reader_url, reader=reader, st=st,
               setup_h=setup_h)
    st.dispose()
    rstore.engine.dispose()
    with adm.connect() as c:                       # dọn CSDL thử của chính lần chạy này
        c.exec_driver_sql(f"DROP DATABASE IF EXISTS {sbt_db} WITH (FORCE)")
        c.exec_driver_sql(f"DROP DATABASE IF EXISTS {off_db} WITH (FORCE)")
        c.exec_driver_sql(f"DROP ROLE IF EXISTS {reader}")


def run(w, h, tid, action, body=None):
    return w["bot"].post(f"/api/office/agent/tasks/{tid}/{action}", json=body or {}, headers={**H, **h})


EV = {"kind": "commit", "url": "https://github.com/charityfundplus/CFP.plus/commit/c4e205a", "sha": "c4e205a",
      "description": "Evidence thử T15"}


@pytest.fixture(scope="module")
def ex(w):
    """Người thực thi E (thành viên hỗ trợ nhánh 6789 của 368) + người kiểm chứng R (87783), token chỉ read."""
    eh, ec = w["issue"]("SI-6789-ho-tro@368", "368", "6789")
    rh, rc = w["issue"]("SI-6788@87783", "87783", "6788")
    return {"eh": eh, "ec": ec, "rh": rh, "rc": rc}


def test_t1_token_without_mission_grant(w, ex):
    mk = w["mission"]("T1")
    tid = w["task"]("T1")
    ok(w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6788@87783"), 200)
    assert run(w, ex["eh"], tid, "ack").status_code == 403


def test_t2_grant_on_other_mission(w, ex):
    mk, other = w["mission"]("T2"), w["mission"]("T2 khác")
    assert w["hg_grant"](ex["ec"], "executor", other).status_code == 200
    tid = w["task"]("T2")
    ok(w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6788@87783"), 200)
    assert run(w, ex["eh"], tid, "ack").status_code == 403


def test_t3_full_cycle_and_independent_review(w, ex):
    mk = w["mission"]("T3")
    assert w["hg_grant"](ex["ec"], "executor", mk).status_code == 200
    assert w["hg_grant"](ex["rc"], "reviewer", mk).status_code == 200
    tid = w["task"]("T3")
    ok(w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6788@87783"), 200)
    assert run(w, ex["rh"], tid, "ack").status_code == 403                    # người kiểm không làm thay
    for a in ("ack", "start"):
        assert run(w, ex["eh"], tid, a).status_code == 200, a
    assert run(w, ex["eh"], tid, "submit").status_code == 422                 # thiếu Evidence
    assert run(w, ex["eh"], tid, "evidence", EV).status_code == 201
    assert run(w, ex["eh"], tid, "submit").status_code == 200
    assert run(w, ex["eh"], tid, "review", {"decision": "ACCEPT", "notes": "tự kiểm"}).status_code == 403
    r = run(w, ex["rh"], tid, "review", {"decision": "ACCEPT", "notes": "Đạt tiêu chí, kiểm độc lập"})
    assert r.status_code == 201 and r.json()["status"] == "ACCEPTED"
    v = w["bot"].get(f"/api/office/agent/tasks/{tid}", headers=ex["eh"]).json()
    assert v["status"] == "ACCEPTED" and v["locked"] and v["evidence"][0]["sha"] == "c4e205a"
    w["t3"] = tid


def test_t4_same_agent_cannot_hold_both_roles(w, ex):
    mk = w["mission"]("T4")
    assert w["hg_grant"](ex["ec"], "executor", mk).status_code == 200
    assert w["hg_grant"](ex["ec"], "reviewer", mk).status_code == 403
    tid = w["task"]("T4")
    assert w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6789-ho-tro@368").status_code == 422


def test_t5_revocation_is_immediate(w, ex):
    mk = w["mission"]("T5")
    gr = w["hg_grant"](ex["ec"], "executor", mk).json()["grant_id"]
    tid = w["task"]("T5")
    ok(w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6788@87783"), 200)
    assert run(w, ex["eh"], tid, "ack").status_code == 200
    assert w["g"].post(f"/auth/hg-grants/{gr}/revoke", headers=w["HG"]).status_code == 200
    assert run(w, ex["eh"], tid, "start").status_code == 403                   # lần gọi kế, không khởi động lại
    h, c = w["issue"]("SI-6776@87783", "87783", "6776")
    assert w["bot"].get(f"/api/office/agent/tasks/{w['t3']}", headers=h).status_code == 404   # không liên quan
    assert w["g"].post(f"/auth/agents/{c}/revoke", headers=w["OP"]).status_code == 200
    assert w["bot"].get(f"/api/office/agent/tasks/{w['t3']}", headers=h).status_code == 401


def test_t6_expiry_grant_403_token_401(w):
    h, c = w["issue"]("SI-6776@368", "368", "6776")
    mk = w["mission"]("T6")
    assert w["hg_grant"](c, "executor", mk, ttl=60).status_code == 200
    tid = w["task"]("T6")
    ok(w["bind"](tid, mk, "SI-6776@368", "SI-6788@87783"), 200)
    clk = w["clk"]
    try:
        clk.offset = 61
        assert run(w, h, tid, "ack").status_code == 403                         # quyền nhiệm vụ hết hạn
        clk.offset = 3601
        assert run(w, h, tid, "ack").status_code == 401                         # token hết hạn
    finally:
        clk.offset = 0.0


def test_t7_human_cookie_flow_unchanged(w):
    out = run_flow(w["gov"], w["lead"], w["rev"], w["ids"]["lead"], w["ids"]["rev"], prefix=f"t7{uuid.uuid4().hex[:6]}")
    v = ok(w["lead"].get(f"/api/office/offices/{CID}"), 200)
    assert any(t["id"] == out["task"] and t["status"] == "ACCEPTED" for t in v["tasks"])


def test_t8_audit_names_credential_not_token(w, ex):
    with create_engine(w["off_url"]).connect() as c:
        rows = [r[0] for r in c.execute(text("select data from audit_log where ref=:r"), {"r": f"task:{w['t3']}"})]
    assert any(f"agent:SI-6789-ho-tro@368:{ex['ec']}" in r for r in rows)
    assert any(f"agent:SI-6788@87783:{ex['rc']}" in r for r in rows)


def test_t9_no_token_or_password_stored(w):
    found = []
    for url in (w["off_url"], w["sbt_url"]):
        with create_engine(url).connect() as c:
            tables = [r[0] for r in c.execute(text("select tablename from pg_tables where schemaname='public'"))]
            for t in tables:
                for row in c.execute(text(f'select * from "{t}"')):
                    s = " ".join(map(str, row))
                    found += [t for k in w["toks"] if k in s]
    assert found == [], found
    assert len(w["toks"]) >= 8


def _revoked(w, cid):
    """Audit thu hồi bên Gateway (chuỗi sbt_audit, CSDL chủ): (lý do, có token đó đã bị đánh dấu revoked)."""
    import json
    from cfpq.agent_auth import AgentCredential
    from cfpq.sbt.store import Audit
    st = w["g"].app.state.sbt_store
    with st._sm() as s:
        reasons = [json.loads(a.data).get("reason") for a in s.scalars(select(Audit).where(
            Audit.event == "AGENT_TOKEN_REVOKED")) if json.loads(a.data).get("credential_id") == cid]
        return reasons, s.get(AgentCredential, cid).revoked


def test_t10_offline_cap_and_one_live_token(w):
    h, c = w["issue"]("SI-6788-ho-tro@368", "368", "6788", scopes=("read", "offline_access"),
                      offline_reason="Thử hạn tối đa của token SI AI")
    mk = w["mission"]("T10")
    assert w["hg_grant"](c, "executor", mk).status_code == 200
    tid = w["task"]("T10")
    ok(w["bind"](tid, mk, "SI-6788-ho-tro@368", "SI-6788@87783"), 200)
    r = run(w, h, tid, "ack")
    assert r.status_code == 403 and "phạm vi thử" in r.json()["detail"]        # Gateway cắt 7 ngày, vẫn quá phạm vi thử
    assert w["g"].post(f"/auth/agents/{c}/revoke", headers=w["OP"]).status_code == 200
    h1, c1 = w["issue"]("SI-6788-ho-tro@368", "368", "6788")
    h2, c2 = w["issue"]("SI-6788-ho-tro@368", "368", "6788")                  # cấp lại khi token cũ còn sống
    # Gateway (ADDENDUM-12 điểm 4) thu hồi token cũ ngay khi cấp mới: token cũ 401, token mới dùng được
    r = w["bot"].get(f"/api/office/agent/tasks/{tid}", headers=h1)
    assert r.status_code == 401, r.text
    assert w["bot"].get(f"/api/office/agent/tasks/{tid}", headers=h2).status_code == 200
    reasons, revoked = _revoked(w, c1)
    assert revoked and reasons == ["cap_moi_thay_the"], reasons


def test_t11_si_ai_token_cannot_change_team_or_missions(w, ex):
    g = w["g"]
    r1 = g.put("/sbt/368/team", json=_support("368"), headers={**ex["eh"], "X-CFP-Branch": "6789"})
    r2 = g.post("/sbt/368/missions", json={"title": "tự tạo"}, headers={**ex["eh"], "X-CFP-Branch": "6789"})
    assert r1.status_code == 403 and r2.status_code == 403
    # Token có propose (mặc định của Gateway) không dùng được ở Văn Phòng
    r = w["bot"].get(f"/api/office/agent/tasks/{w['t3']}", headers=w["setup_h"])
    assert r.status_code == 403 and "read/offline_access" in r.json()["detail"]


def test_t12_leaving_team_loses_access_next_call(w):
    h, c = w["issue"]("SI-6776-ho-tro@368", "368", "6776")
    mk = w["mission"]("T12")
    assert w["hg_grant"](c, "executor", mk).status_code == 200
    tid = w["task"]("T12")
    ok(w["bind"](tid, mk, "SI-6776-ho-tro@368", "SI-6788@87783"), 200)
    assert run(w, h, tid, "ack").status_code == 200
    team = _support("368")
    team["support"]["6776"] = [{"agent": "SI-6776-ho-tro-2@368", "role": "thay thế"}]
    assert w["g"].put("/sbt/368/team", json=team, headers={**w["OP"], "X-CFP-Branch": "6788"}).status_code == 200
    # Gateway (ADDENDUM-12 điểm 2) thu hồi token của người rời Team gốc trong cùng giao dịch: lần gọi kế 401
    r = run(w, h, tid, "start")
    assert r.status_code == 401, r.text
    reasons, revoked = _revoked(w, c)
    assert revoked and reasons == ["roi_team"], reasons
    # đưa lại vào Team không hồi sinh token cũ
    assert w["g"].put("/sbt/368/team", json=_support("368"), headers={**w["OP"], "X-CFP-Branch": "6788"}).status_code == 200
    assert run(w, h, tid, "start").status_code == 401


def test_t12b_forum_layer_blocks_on_its_own(w):
    """Lớp chặn riêng của Diễn đàn (AgentGate.check), kiểm độc lập với Gateway: Gateway mới chặn trước (401) nên
    hai nhánh "hơn 1 token" và "không còn trong Team" không còn tới được qua HTTP. Ở đây dựng đúng hai trạng thái
    đó trên CSDL thử của chính lần chạy này rồi gọi lớp chặn của Diễn đàn."""
    from fastapi import HTTPException
    from cfpq.agent_auth import AgentCredential, Principal
    from services.forum.office_agent import AgentGate
    gate, st = w["gate"], w["g"].app.state.sbt_store
    h, c = w["issue"]("SI-6789@368", "368", "6789")                    # người dẫn dắt 6789, token read
    tok = h["Authorization"].split(" ", 1)[1]
    assert gate.check(tok).agent == "SI-6789@368"
    # (1) hơn 1 token còn sống: chèn thẳng một credential thứ hai như một Gateway không thu hồi token cũ
    extra = str(uuid.uuid4())
    with st._sm() as s, s.begin():
        row = s.get(AgentCredential, c)
        s.add(AgentCredential(credential_id=extra, token_sha256=secrets.token_hex(32), agent=row.agent,
                              sbt_id=row.sbt_id, branch=row.branch, scopes=row.scopes, offline_reason="",
                              expires=row.expires, created=row.created, revoked=False))
    with pytest.raises(HTTPException) as e:
        gate.check(tok)
    assert e.value.status_code == 403 and "hơn 1 token" in e.value.detail
    with st._sm() as s, s.begin():
        s.get(AgentCredential, extra).revoked = True                      # đánh dấu, không xoá
    assert gate.check(tok).agent == "SI-6789@368"

    # (2) không còn trong Team: Gateway giả trả principal (bỏ qua kiểm nhánh) cho một tác nhân không thuộc nhánh
    class GatewayGia:
        store = gate.store

        def principal(self, _tok):
            return Principal(c, "SI-khong-thuoc-team@368", "368", "6789", frozenset({"read"}))

    with pytest.raises(HTTPException) as e:
        AgentGate(GatewayGia(), clock=gate.clock).check(tok)
    assert e.value.status_code == 403 and "không còn trong Team" in e.value.detail


def test_t13_binding_only_by_assigner_and_locked_after_ack(w, ex):
    mk = w["mission"]("T13")
    assert w["hg_grant"](ex["ec"], "executor", mk).status_code == 200
    tid = w["task"]("T13")
    body = {"mission_key": mk, "assignee_agent": "SI-6789-ho-tro@368", "reviewer_agent": "SI-6788@87783"}
    r = w["bot"].put(f"/api/office/agent/tasks/{tid}/binding", json=body, headers={**H, **ex["eh"]})
    assert r.status_code == 403                                                   # SI AI không tự gắn
    assert w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6788@87783", who=w["other"]).status_code == 403
    ok(w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6788@87783"), 200)
    assert run(w, ex["eh"], tid, "ack").status_code == 200
    assert w["bind"](tid, mk, "SI-6788-ho-tro@368", "SI-6788@87783").status_code == 409   # đã khoá
    assert w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6788@87783", who=w["gov"]).status_code == 409


def test_t16_human_login_receipt_locks_binding(w, ex):
    """87783 (bb6a5f1): người nhận việc bằng đăng nhập trước thì việc cũng bị khoá, không đổi được người thực thi."""
    mk = w["mission"]("T16")
    assert w["hg_grant"](ex["ec"], "executor", mk).status_code == 200
    tid = w["task"]("T16")
    ok(w["bind"](tid, mk, "SI-6789-ho-tro@368", "SI-6788@87783"), 200)        # gắn khi việc còn mở
    ok(w["lead"].post(f"/api/office/tasks/{tid}/ack", json={"note": "nhận bằng đăng nhập"}, headers=H), 200)
    assert w["bind"](tid, mk, "SI-6788-ho-tro@368", "SI-6788@87783").status_code == 409            # người giao
    assert w["bind"](tid, mk, "SI-6788-ho-tro@368", "SI-6788@87783", who=w["gov"]).status_code == 409
    assert run(w, ex["eh"], tid, "ack").status_code == 409                          # SI AI không nhận lại
    assert run(w, ex["eh"], tid, "start").status_code == 409                        # không chen vào việc người nhận
    assert w["bot"].post(f"/api/office/agent/tasks/{tid}/evidence", json=EV,
                         headers={**H, **ex["eh"]}).status_code == 409
    tid2 = w["task"]("T16b")                                                         # chưa gắn, người nhận trước
    ok(w["lead"].post(f"/api/office/tasks/{tid2}/ack", json={"note": "nhận"}, headers=H), 200)
    assert w["bind"](tid2, mk, "SI-6789-ho-tro@368", "SI-6788@87783").status_code == 409
    view = w["bot"].get(f"/api/office/agent/tasks/{tid}", headers={**H, **ex["eh"]}).json()
    assert view["assignee_agent"] == "SI-6789-ho-tro@368" and view["status"] == "ACKED"


def test_t14_bearer_rejected_outside_whitelist(w, ex):
    b = w["bot"]
    t3 = w["t3"]
    calls = [("post", f"/api/office/tasks/{t3}/close", {"note": "đóng thử"}),
             ("post", "/api/office/tasks", {"pair_id": w["flow"]["pair"], "title": "x"}),
             ("post", f"/api/office/offices/{CID}/maintainers/1", None),
             ("post", f"/api/office/tasks/{t3}/ack", {}),
             ("get", f"/api/office/offices/{CID}", None),
             ("put", f"/api/office/agent/tasks/{t3}/binding", {})]
    codes = [getattr(b, m)(p, headers={**H, **ex["eh"]}, **({"json": j} if j is not None else {})).status_code
             for m, p, j in calls]
    assert codes == [403] * len(calls), codes


def test_t15_reader_role_least_privilege(w, ex):
    from sqlalchemy.exc import ProgrammingError
    e = create_engine(w["reader_url"])
    with e.connect() as c:                                     # đúng role chỉ đọc, không phải tài khoản quản trị
        assert c.execute(text("select current_user")).scalar() == w["reader"]
    assert w["gate"].auth.principal(ex["eh"]["Authorization"].split()[1]).agent == "SI-6789-ho-tro@368"
    denied = []
    for sql in ("insert into agent_credential(credential_id) values ('x')",
                "update agent_hg_grant set revoked=false",
                "delete from sbt_member",
                "select count(*) from sbt_audit",
                "select count(*) from sbt_office_entry",
                "select count(*) from sbt_mission"):
        with e.connect() as c:
            try:
                c.execute(text(sql))
            except ProgrammingError as x:
                denied.append("permission denied" in str(x))
    assert denied == [True] * 6, denied
    with create_engine(w["sbt_url"]).connect() as c:
        rows = c.execute(text("select table_name, privilege_type from information_schema.role_table_grants "
                              "where grantee=:r order by 1"), {"r": w["reader"]}).all()
    from services.forum.office_agent import READER_TABLES
    assert sorted({t for t, _ in rows}) == sorted(READER_TABLES) and {p for _, p in rows} == {"SELECT"}


def test_t17_chatgpt_readonly_template_internal(w):
    """Thử nội bộ mẫu nối ChatGPT (MAU-NOI-CHATGPT.md): tác nhân thử mang tên mô tả, chỉ quyền read.
    Đọc được việc gắn cho nó; mọi bước ghi bị chặn; hết hạn và thu hồi → 401. Không cấp token thật nào."""
    h, c = w["issue"]("SI-6788-ho-tro@87783", "87783", "6788", scopes=("read",))
    tid = w["task"]("T17 mau ChatGPT")
    mk = w["mission"]("T17")
    ok(w["bind"](tid, mk, "SI-6788-ho-tro@87783", "SI-6789-ho-tro@368"), 200)
    b = w["bot"]
    v = b.get(f"/api/office/agent/tasks/{tid}", headers={**H, **h})
    assert v.status_code == 200 and v.json()["assignee_agent"] == "SI-6788-ho-tro@87783", v.text
    assert b.get(f"/api/office/agent/tasks/{w['t3']}", headers={**H, **h}).status_code == 404   # việc không của nó
    for action in ("ack", "start", "submit", "review"):
        assert run(w, h, tid, action, {"decision": "ACCEPT", "notes": "thử"} if action == "review" else None
                   ).status_code == 403, action
    assert b.post(f"/api/office/agent/tasks/{tid}/evidence", json=EV, headers={**H, **h}).status_code == 403
    assert b.put(f"/api/office/agent/tasks/{tid}/binding", json={}, headers={**H, **h}).status_code == 403
    assert b.post("/api/office/tasks", json={"pair_id": w["flow"]["pair"], "title": "x"},
                  headers={**H, **h}).status_code == 403
    clk = w["clk"]
    try:
        clk.offset = 3601                                                       # token read mặc định 1 giờ
        assert b.get(f"/api/office/agent/tasks/{tid}", headers={**H, **h}).status_code == 401
    finally:
        clk.offset = 0.0
    assert b.get(f"/api/office/agent/tasks/{tid}", headers={**H, **h}).status_code == 200
    assert w["g"].post(f"/auth/agents/{c}/revoke", headers=w["OP"]).status_code == 200
    assert b.get(f"/api/office/agent/tasks/{tid}", headers={**H, **h}).status_code == 401
    with create_engine(w["off_url"]).connect() as cn:
        rows = " ".join(str(r[0]) for r in cn.execute(text("select data from audit_log")))
    assert h["Authorization"].split()[1] not in rows


def test_t18_bearer_split_and_deny_headers(w, ex):
    """87783: tách Bearer một cách cho cả hai nơi (hai dấu cách không lọt danh sách trắng); 403 có no-store + CSP."""
    tok = ex["eh"]["Authorization"].split()[1]
    b = w["bot"]
    for hv in (f"Bearer  {tok}", f"bearer {tok}", f"Bearer\t{tok}", f"  Bearer {tok}"):
        r = b.post("/api/office/tasks", json={"pair_id": w["flow"]["pair"], "title": "x"},
                   headers={**H, "Authorization": hv})
        assert r.status_code == 403 and "danh sách trắng" in r.text, (repr(hv), r.status_code)
        assert r.headers.get("cache-control") == "no-store"
        assert "default-src 'none'" in r.headers.get("content-security-policy", "")
        assert b.get(f"/api/office/agent/tasks/{w['t3']}", headers={"Authorization": hv}).status_code == 200


def test_t19_full_path_through_real_app_wiring(w, ex, monkeypatch):
    """Đi hết đường bằng token hợp lệ qua app thật: create_app với CFP_OFFICE_AGENT=1 + URL role chỉ đọc
    (cách gắn trong app.py), header X-CFP-Forum: 1, nhận → bắt đầu → Evidence → nộp → kiểm độc lập."""
    monkeypatch.setenv("CFP_OFFICE_AGENT", "1")
    monkeypatch.setenv("CFP_OFFICE_AGENT_SBT_DB", w["reader_url"])
    monkeypatch.setenv("CFPQ_GW3_SRC", GW3)
    app2 = create_app(w["st"])
    assert app2.state.office_agent == "on"
    lead2, bot2 = TestClient(app2), TestClient(app2)
    lead2.cookies.update(w["lead"].cookies)
    mk = w["mission"]("T19")
    assert w["hg_grant"](ex["ec"], "executor", mk).status_code == 200
    assert w["hg_grant"](ex["rc"], "reviewer", mk).status_code == 200
    tid = w["task"]("T19")
    ok(lead2.put(f"/api/office/agent/tasks/{tid}/binding",
                 json={"mission_key": mk, "assignee_agent": "SI-6789-ho-tro@368", "reviewer_agent": "SI-6788@87783"},
                 headers=H), 200)

    def go(h, action, body=None):
        return bot2.post(f"/api/office/agent/tasks/{tid}/{action}", json=body or {}, headers={**H, **h})

    assert go(ex["eh"], "ack").status_code == 200
    assert go(ex["eh"], "start").status_code == 200
    assert go(ex["eh"], "evidence", EV).status_code == 201
    assert go(ex["eh"], "submit").status_code == 200
    r = go(ex["rh"], "review", {"decision": "ACCEPT", "notes": "Kiểm độc lập qua app thật"})
    assert r.status_code == 201 and r.json()["status"] == "ACCEPTED"
    assert bot2.get(f"/api/office/agent/tasks/{tid}", headers=ex["eh"]).json()["status"] == "ACCEPTED"
    # cùng app thật: Bearer ngoài danh sách trắng vẫn 403
    assert bot2.post(f"/api/office/tasks/{tid}/close", json={}, headers={**H, **ex["eh"]}).status_code == 403
