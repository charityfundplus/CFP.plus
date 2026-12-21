"""Văn Phòng SI AI • unit + integration trên database thật.

Chế độ Postgres (giống Supabase: schemas_up.sql của #193 + 002_office.sql):
  CFP_FORUM_TEST_AUTH_DB, CFP_FORUM_TEST_DB_SIEU_BO_DOI, CFP_FORUM_TEST_DB_SI_AI_HSTDN,
  CFP_OFFICE_TEST_DB, CFP_FORUM_TEST_ADMIN_DB
Không có → SQLite tạm (bỏ qua các test quyền DB).
"""
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, text

from services.forum.app import Stores, create_app
from services.forum.office import roles_t
from services.forum.registry import Registry
from tests.forum.pgschema import schema_of, truncate_all
from tests.forum.office_flow import CID, H, SAMPLE, ok, register, run_flow


@pytest.fixture(scope="module")
def urls(tmp_path_factory):
    os.environ.update(CFP_FORUM_RL_AUTH_PER_MIN="1000", CFP_FORUM_RL_WRITE_PER_MIN="1000", CFP_FORUM_COOKIE_SECURE="0")
    env = {"auth": os.environ.get("CFP_FORUM_TEST_AUTH_DB"), "sieu-bo-doi": os.environ.get("CFP_FORUM_TEST_DB_SIEU_BO_DOI"),
           "si-ai-hstdn": os.environ.get("CFP_FORUM_TEST_DB_SI_AI_HSTDN"), "office": os.environ.get("CFP_OFFICE_TEST_DB")}
    admin = os.environ.get("CFP_FORUM_TEST_ADMIN_DB")
    if all(env.values()) and admin:
        truncate_all(admin, list(env.values()))
        env["admin"] = admin
        return env
    d = tmp_path_factory.mktemp("office")
    return {k: f"sqlite:///{d / (k + '.db')}" for k in env}


def stores(urls):
    return Stores(urls["auth"], {"sieu-bo-doi": urls["sieu-bo-doi"], "si-ai-hstdn": urls["si-ai-hstdn"]}, urls["office"])


def client(st):
    return TestClient(create_app(st))


def grant(urls, st, uid, role):
    eng = create_engine(urls["admin"], connect_args={"options": "-c search_path=cfp_office"}) if "admin" in urls else st.office
    with eng.begin() as c:
        if "admin" in urls:
            c.exec_driver_sql("SET LOCAL ROLE office_governance")
        c.execute(insert(roles_t).values(user_id=uid, role=role))


@pytest.fixture(scope="module")
def world(urls):
    st = stores(urls)
    gov, lead, rev, other = client(st), client(st), client(st), client(st)
    ids = {"gov": register(gov, f"gov{uuid.uuid4().hex[:6]}@example.org", "Governance"),
           "lead": register(lead, f"lead{uuid.uuid4().hex[:6]}@example.org", "Claude Lead"),
           "rev": register(rev, f"rev{uuid.uuid4().hex[:6]}@example.org", "ReviewSI"),
           "other": register(other, f"oth{uuid.uuid4().hex[:6]}@example.org", "Người Khác")}
    grant(urls, st, ids["gov"], "governance")
    grant(urls, st, ids["rev"], "reviewer")
    out = run_flow(gov, lead, rev, ids["lead"], ids["rev"])
    return {"st": st, "gov": gov, "lead": lead, "rev": rev, "other": other, "ids": ids, "out": out}


# ---------- unit: Registry chỉ đọc

def test_registry_chain_and_no_invented_ids():
    reg = Registry()
    assert [e["id"] for e in reg.chain("691121")] == ["911", "6911", "69112", "691121"]
    assert reg.get("999999999") is None
    assert reg.get("691183").type == "registry_record"  # hồ sơ md có sẵn, không suy diễn thêm


# ---------- integration: luồng xuyên suốt

def test_full_flow_and_reload_after_restart(world, urls):
    st2 = stores(urls)  # engine mới = khởi động lại
    c = client(st2)
    c.cookies = world["lead"].cookies  # người thực thi (maintainer) xem nhiệm vụ; khách không thấy (SEC-01)
    d = ok(c.get(f"/api/office/offices/{CID}"), 200)
    assert [x["id"] for x in d["registry_chain"]] == ["911", "6911", "69112", CID]
    assert d["taxonomy"]["group"]["code"] == "246" and d["taxonomy"]["chapter"]["id"] == "6"
    assert {b["name"] for b in d["brand"]} >= {"Claude", "Claude API", "Claude Code"}
    assert all(b["source_type"] == "CFP_PUBLIC_SOURCE" for b in d["brand"])
    t = d["tasks"][0]
    assert t["status"] == "ACCEPTED"
    assert [h["to_status"] for h in t["history"]] == ["QUEUED", "ACKED", "IN_PROGRESS", "IN_REVIEW", "ACCEPTED"]
    assert t["evidence"][0]["sha"] == "553e7a7" and t["reviews"][0]["decision"] == "ACCEPT"


def test_bidirectional_links(world):
    c, o = world["lead"], world["out"]
    ent = ok(c.get(f"/api/office/enterprises/{o['enterprise']}"), 200)
    assert {"ref": f"task:{o['task']}", "relation": "uses"} in ent["links"]["incoming"]
    assert {"ref": "registry:911", "relation": "located_in"} in ent["links"]["outgoing"]
    task_links = ok(c.get(f"/api/office/links?ref=task:{o['task']}"), 200)
    assert {f"enterprise:{o['enterprise']}", f"topic:{o['topic']}", f"dataset:{o['dataset']}",
            f"registry:{CID}", f"pair:{o['pair']}"} <= {x["ref"] for x in task_links["outgoing"]}
    topic = ok(c.get(f"/api/office/topics/{o['topic']}"), 200)
    assert topic["group"]["code"] == "246"
    assert {"ref": f"dataset:{o['dataset']}", "relation": "supports"} in topic["links"]["incoming"]


def test_search_by_chapter(world):
    c = world["other"]
    res = ok(c.get("/api/office/search", params={"q": "anthropic", "chapter": "7"}), 200)["results"]
    assert any(r["ref"].startswith("enterprise:") for r in res)
    res6 = ok(c.get("/api/office/search", params={"q": "claude"}), 200)["results"]
    assert any(r["ref"] == f"office:{CID}" for r in res6) and any(r["ref"].startswith("brand:") for r in res6)


# ---------- xác thực + phân quyền

def test_no_new_canonical_ids(world):
    g = world["gov"]
    r = g.post("/api/office/offices", json={**SAMPLE["office"], "canonical_id": "99999999"}, headers=H)
    assert r.status_code == 422 and "Registry" in r.json()["detail"]
    r = g.post("/api/office/offices", json={**SAMPLE["office"], "canonical_id": "69112"}, headers=H)  # developer
    assert r.status_code == 422
    r = world["lead"].post("/api/office/enterprises", json={**SAMPLE["enterprise"], "name": "X Corp", "country_id": "6911"},
                           headers=H)  # AI country ≠ country
    assert r.status_code == 422


def test_only_governance_opens_office(world):
    r = world["lead"].post("/api/office/offices", json={**SAMPLE["office"], "canonical_id": "691141"}, headers=H)
    assert r.status_code == 403
    assert TestClient(create_app(world["st"])).post("/api/office/offices", json=SAMPLE["office"], headers=H).status_code == 401


def test_brand_authorization_labels(world):
    lead, gov = world["lead"], world["gov"]
    item = {"kind": "service", "name": "Dịch vụ thử", "url": "https://www.anthropic.com/", "source_url": "https://www.anthropic.com/"}
    assert world["other"].post(f"/api/office/offices/{CID}/brand", json=item, headers=H).status_code == 403
    r = lead.post(f"/api/office/offices/{CID}/brand", json={**item, "source_type": "AUTHORIZED_PROMOTION",
                                                            "authorization_url": "https://www.anthropic.com/"}, headers=H)
    assert r.status_code == 403  # maintainer không tự gắn nhãn ủy quyền
    r = gov.post(f"/api/office/offices/{CID}/brand", json={**item, "source_type": "BRAND_CONFIRMED"}, headers=H)
    assert r.status_code == 422  # thiếu bằng chứng ủy quyền
    r = lead.post(f"/api/office/offices/{CID}/brand", json={**item, "url": "http://insecure.example"}, headers=H)
    assert r.status_code == 422


def test_duplicates_rejected(world):
    lead, o = world["lead"], world["out"]
    assert lead.post("/api/office/enterprises", json={**SAMPLE["enterprise"], "name": "  anthropic   PBC "},
                     headers=H).status_code == 409
    assert world["gov"].post(f"/api/office/offices/{CID}/brand", json={**SAMPLE["brand"][0], "name": "CLAUDE"},
                             headers=H).status_code == 409
    assert world["gov"].post("/api/office/offices", json=SAMPLE["office"], headers=H).status_code == 409
    again = lead.post("/api/office/tasks", json={"pair_id": o["pair"], "title": "Luồng Link Mẫu SI AI xuyên suốt",
                                                 "acceptance": "API + migration + test PASS; dữ liệu còn sau restart", "reviewer_id": world["ids"]["rev"],
                                                 "refs": [f"enterprise:{o['enterprise']}", f"topic:{o['topic']}", f"dataset:{o['dataset']}", f"registry:{CID}"],
                                                 "idempotency_key": f"office-flow-base-{world['ids']['lead']}"}, headers=H)
    assert again.status_code == 201 and again.json()["duplicate"] is True and again.json()["id"] == o["task"]


def test_task_state_machine_and_independent_review(world):
    lead, rev, other, ids, o = world["lead"], world["rev"], world["other"], world["ids"], world["out"]
    assert lead.post("/api/office/tasks", json={"pair_id": o["pair"], "title": "Tự review", "acceptance": "abc",
                                                "reviewer_id": ids["lead"], "idempotency_key": "self-review-1"},
                     headers=H).status_code == 422
    assert lead.post("/api/office/tasks", json={"pair_id": o["pair"], "title": "Reviewer không có vai trò",
                                                "acceptance": "abc", "reviewer_id": ids["other"],
                                                "idempotency_key": "no-role-1"}, headers=H).status_code == 422
    t = ok(lead.post("/api/office/tasks", json={"pair_id": o["pair"], "title": "Vòng sửa", "acceptance": "abc",
                                                "reviewer_id": ids["rev"], "idempotency_key": "rework-1"}, headers=H), 201)["id"]
    assert other.post(f"/api/office/tasks/{t}/ack", json={}, headers=H).status_code in (403, 404)  # 404 khi RLS 003 ẩn
    assert lead.post(f"/api/office/tasks/{t}/start", json={}, headers=H).status_code == 409  # phải ACK trước
    ok(lead.post(f"/api/office/tasks/{t}/ack", json={}, headers=H), 200)
    ok(lead.post(f"/api/office/tasks/{t}/start", json={}, headers=H), 200)
    assert lead.post(f"/api/office/tasks/{t}/submit", json={}, headers=H).status_code == 422  # chưa có Evidence
    ok(lead.post(f"/api/office/tasks/{t}/evidence", json={"kind": "url", "url": "https://example.org/a",
                                                         "description": "bản nháp"}, headers=H), 201)
    ok(lead.post(f"/api/office/tasks/{t}/submit", json={}, headers=H), 200)
    assert lead.post(f"/api/office/tasks/{t}/review", json={"decision": "ACCEPT", "notes": "tự duyệt"},
                     headers=H).status_code == 403
    ok(rev.post(f"/api/office/tasks/{t}/review", json={"decision": "CHANGES_REQUESTED", "notes": "Thiếu test"}, headers=H), 201)
    ok(lead.post(f"/api/office/tasks/{t}/start", json={}, headers=H), 200)
    ok(lead.post(f"/api/office/tasks/{t}/evidence", json={"kind": "test_report", "url": "https://example.org/b",
                                                         "description": "đã thêm test"}, headers=H), 201)
    ok(lead.post(f"/api/office/tasks/{t}/submit", json={}, headers=H), 200)
    ok(rev.post(f"/api/office/tasks/{t}/review", json={"decision": "ACCEPT", "notes": "Đạt"}, headers=H), 201)
    hist = [h["to_status"] for h in [x for x in ok(lead.get(f"/api/office/offices/{CID}"), 200)["tasks"] if x["id"] == t][0]["history"]]
    assert hist == ["QUEUED", "ACKED", "IN_PROGRESS", "IN_REVIEW", "CHANGES_REQUESTED", "IN_PROGRESS", "IN_REVIEW", "ACCEPTED"]


def test_wip_limit_five(urls, world):
    st = world["st"]
    os.environ["CFP_OFFICE_MAX_WIP"] = "2"
    try:
        lead = client(st)  # app mới đọc CFP_OFFICE_MAX_WIP=2
        lead.cookies = world["lead"].cookies
        made = []
        for i in range(3):
            t = ok(lead.post("/api/office/tasks", json={"pair_id": world["out"]["pair"], "title": f"Song song {i}",
                                                        "acceptance": "abc", "reviewer_id": world["ids"]["rev"],
                                                        "idempotency_key": f"wip-{i}-{uuid.uuid4().hex[:6]}"}, headers=H), 201)["id"]
            ok(lead.post(f"/api/office/tasks/{t}/ack", json={}, headers=H), 200)
            made.append(t)
        codes = [lead.post(f"/api/office/tasks/{t}/start", json={}, headers=H).status_code for t in made]
        assert codes == [200, 200, 409], codes
    finally:
        os.environ.pop("CFP_OFFICE_MAX_WIP", None)


def test_members_only_dataset(world):
    lead = world["lead"]
    d = ok(lead.post("/api/office/datasets", json={**SAMPLE["dataset"], "title": "Giáo trình nội bộ", "access": "members",
                                                  "version": "m1", "topic_id": world["out"]["topic"]}, headers=H), 201)["id"]
    anon = TestClient(create_app(world["st"]))
    assert anon.get(f"/api/office/datasets/{d}").status_code in (401, 404)  # 404 khi RLS 003 ẩn dòng
    assert not any(r["ref"] == f"dataset:{d}" for r in anon.get("/api/office/search", params={"q": "giáo trình"}).json()["results"])
    assert lead.get(f"/api/office/datasets/{d}").status_code == 200


def test_audit_log_and_access(world):
    o = world["out"]
    assert world["other"].get(f"/api/office/audit?ref=task:{o['task']}").status_code == 403
    ev = ok(world["rev"].get(f"/api/office/audit?ref=task:{o['task']}"), 200)["events"]
    assert [e["action"] for e in ev][:2] == ["task.create", "task.acked"] and ev[-1]["action"] == "task.accepted"


def test_csrf_required_on_office_writes(world):
    r = world["lead"].post("/api/office/topics", json=SAMPLE["topic"])
    assert r.status_code == 403


def test_office_ui_page(world):
    r = world["other"].get(f"/_internal/office/{CID}/")
    assert r.status_code == 200 and "noindex" in r.headers["x-robots-tag"]
    assert world["other"].get("/_internal/office/abc/").status_code == 404


# ---------- cô lập dữ liệu (chế độ Postgres / Supabase)

def _pg(urls):
    if "admin" not in urls:
        pytest.skip("chỉ áp dụng chế độ schema/role")


@pytest.mark.parametrize("role_key,target", [("sieu-bo-doi", ("office", "tasks")), ("si-ai-hstdn", ("office", "audit_log")),
                                             ("auth", ("office", "offices")), ("office", ("sieu-bo-doi", "posts")),
                                             ("office", ("si-ai-hstdn", "posts")), ("office", ("auth", "users"))])
def test_office_and_forums_cannot_cross(urls, world, role_key, target):
    _pg(urls)
    table = f"{schema_of(urls[target[0]])}.{target[1]}"
    eng = create_engine(urls[role_key])
    with eng.connect() as conn, pytest.raises(Exception) as ei:
        conn.execute(text(f"SELECT count(*) FROM {table}"))
    assert "permission denied" in str(ei.value)
    eng.dispose()


@pytest.mark.parametrize("sql", ["UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log",
                                 "DELETE FROM evidence", "UPDATE reviews SET decision = 'ACCEPT'",
                                 "INSERT INTO office_roles VALUES (999, 'governance')"])
def test_office_role_append_only_and_no_self_grant(urls, world, sql):
    _pg(urls)
    eng = create_engine(urls["office"])
    with eng.connect() as conn, pytest.raises(Exception) as ei:
        conn.execute(text(sql))
    assert "permission denied" in str(ei.value)
    eng.dispose()


def test_forum_data_untouched_by_office(urls, world):
    _pg(urls)
    total = 0
    for key in ("sieu-bo-doi", "si-ai-hstdn"):  # đếm bằng chính role của diễn đàn (RLS cho phép thấy)
        eng = create_engine(urls[key])
        with eng.connect() as conn:
            total += conn.execute(text("select count(*) from posts")).scalar_one()
            total += conn.execute(text("select count(*) from members")).scalar_one()
        eng.dispose()
    assert total == 0


def test_office_rows_visible_only_to_office_role(urls, world):
    _pg(urls)
    eng = create_engine(urls["office"])
    with eng.connect() as conn:
        rls_003 = conn.execute(text("select to_regprocedure('cfp_office.in_progress_count()') is not null")).scalar()
        conn.execute(text("select set_config('cfp.user_id', :u, false)"), {"u": str(world["ids"]["gov"])})
        assert conn.execute(text("select count(*) from tasks")).scalar_one() >= 1
        assert conn.execute(text("select count(*) from audit_log")).scalar_one() >= 1
        if rls_003:  # 003: không có danh tính → không thấy gì (fail-closed)
            conn.execute(text("select set_config('cfp.user_id', '', false)"))
            assert conn.execute(text("select count(*) from tasks")).scalar_one() == 0
    eng.dispose()


def test_migration_002_matches_code():
    """Migration Supabase phải khớp metadata trong code (phát hiện lệch schema)."""
    from pathlib import Path
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable
    from services.forum.office import md
    sql = (Path(__file__).resolve().parents[2] / "services/forum/sql/002_office.sql").read_text(encoding="utf-8")
    for t in md.sorted_tables:
        ddl = str(CreateTable(t, if_not_exists=True).compile(dialect=postgresql.dialect())).strip() + ";"
        assert ddl in sql, f"002_office.sql lệch với code ở bảng {t.name}"
    for t in md.sorted_tables:
        assert f"alter table cfp_office.{t.name} force row level security;" in sql
    assert "create policy office_governance_roles on cfp_office.office_roles" in sql


def test_groups_follow_directive():
    from services.forum.registry import GROUPS
    assert [g["code"] for g in GROUPS] == ["DV", "000", "135", "246", "789"]
    assert sorted(c for g in GROUPS for c in g["chapters"]) == [str(i) for i in range(10)]


# ---------- SecuritySI review PR #195 @ de09d85 • ma trận người dùng A/B

def _anon(world):
    return TestClient(create_app(world["st"]))


def test_sec01_office_view_hides_tasks_from_anonymous_and_unrelated(world):
    o = world["out"]
    for who, c in (("anonymous", _anon(world)), ("unrelated", world["other"])):
        d = ok(c.get(f"/api/office/offices/{CID}"), 200)
        assert d["tasks"] == [], who
        assert d["maintainers"] is None and d["can_edit"] is False, who
        assert all(set(p) == {"id", "canonical_id", "software"} for p in d["pairs"]), who
        assert "created_by" not in d["office"], who
        refs = {x["ref"] for x in d["links"]["incoming"] + d["links"]["outgoing"]}
        assert not any(r.startswith("task:") for r in refs), who
        ent = ok(c.get(f"/api/office/enterprises/{o['enterprise']}"), 200)
        assert not any(x["ref"].startswith("task:") for x in ent["links"]["incoming"]), who
        assert ok(c.get(f"/api/office/links?ref=task:{o['task']}"), 200) == {"outgoing": [], "incoming": []}, who


def test_sec01_participants_and_staff_see_tasks(world):
    o = world["out"]
    for who in ("lead", "rev", "gov"):
        tasks = ok(world[who].get(f"/api/office/offices/{CID}"), 200)["tasks"]
        assert any(t["id"] == o["task"] for t in tasks), who
        t = next(t for t in tasks if t["id"] == o["task"])
        assert t["evidence"] and t["reviews"] and t["history"], who
    assert ok(world["gov"].get(f"/api/office/offices/{CID}"), 200)["maintainers"]


def test_sec02_idempotency_checked_after_authorization(world, urls):
    o, ids = world["out"], world["ids"]
    key = f"office-flow-base-{ids['lead']}"  # khoá thật của nhiệm vụ đã có
    body = {"pair_id": o["pair"], "title": "Luồng Link Mẫu SI AI xuyên suốt", "acceptance": "API + migration + test PASS; dữ liệu còn sau restart",
            "refs": [f"enterprise:{o['enterprise']}", f"topic:{o['topic']}", f"dataset:{o['dataset']}", f"registry:{CID}"],
            "reviewer_id": ids["rev"], "idempotency_key": key}
    r = world["other"].post("/api/office/tasks", json=body, headers=H)  # người ngoài đoán đúng khoá
    assert r.status_code == 403 and "id" not in r.json()
    # Một maintainer khác của cùng Văn Phòng dùng lại khoá → 409, không lộ id/trạng thái.
    m2 = client(world["st"])
    m2_id = register(m2, f"m2{uuid.uuid4().hex[:6]}@example.org", "Maintainer 2")
    ok(world["gov"].post(f"/api/office/offices/{CID}/maintainers/{m2_id}", headers=H), 201)
    r = m2.post("/api/office/tasks", json=body, headers=H)
    assert r.status_code == 409 and "id" not in r.json() and "status" not in r.json()
    r = world["lead"].post("/api/office/tasks", json=body, headers=H)  # chính chủ gửi lại → nhận lại nhiệm vụ cũ
    assert r.status_code == 201 and r.json()["id"] == o["task"] and r.json()["duplicate"] is True


def test_sec04_members_dataset_object_acl(world):
    lead = world["lead"]
    d = ok(lead.post("/api/office/datasets", json={**SAMPLE["dataset"], "title": "Tài liệu nội bộ ACL", "access": "members",
                                                  "version": f"acl-{uuid.uuid4().hex[:6]}"}, headers=H), 201)["id"]
    # SEC-06: vai trò reviewer không còn quyền xem tài liệu nội bộ không liên quan.
    for who in ("other", "rev"):
        assert world[who].get(f"/api/office/datasets/{d}").status_code in (403, 404), who  # 404 dưới RLS 003
        assert not any(x["ref"] == f"dataset:{d}" for x in
                       world[who].get("/api/office/search", params={"q": "nội bộ acl"}).json()["results"]), who
    for who in ("lead", "gov"):
        assert world[who].get(f"/api/office/datasets/{d}").status_code == 200, who
    assert world["gov"].get("/api/office/search", params={"q": "nội bộ acl"}).json()["results"]


def test_sec04_link_creation_requires_ownership(world):
    o, other, lead = world["out"], world["other"], world["lead"]
    body = {"from_ref": f"enterprise:{o['enterprise']}", "to_ref": f"topic:{o['topic']}", "relation": "researched_in"}
    assert other.post("/api/office/links", json=body, headers=H).status_code == 403
    assert other.post("/api/office/links", json={**body, "from_ref": "registry:911"}, headers=H).status_code == 403
    assert lead.post("/api/office/links", json=body, headers=H).status_code == 201  # lead tạo doanh nghiệp này
    own = ok(other.post("/api/office/topics", json={"title": f"Chủ đề riêng {uuid.uuid4().hex[:6]}", "chapter": "6"},
                        headers=H), 201)["id"]
    hidden = ok(lead.post("/api/office/datasets", json={**SAMPLE["dataset"], "title": "Ẩn với người ngoài", "access": "members",
                                                       "version": f"h-{uuid.uuid4().hex[:6]}"}, headers=H), 201)["id"]
    r = other.post("/api/office/links", json={"from_ref": f"topic:{own}", "to_ref": f"dataset:{hidden}",
                                              "relation": "uses"}, headers=H)
    assert r.status_code == 422  # không liên kết tới mục mình không được xem
    assert other.post("/api/office/links", json={"from_ref": f"topic:{own}", "to_ref": f"enterprise:{o['enterprise']}",
                                                 "relation": "about"}, headers=H).status_code == 201


def test_sec04_task_links_need_participation(world):
    o = world["out"]
    body = {"from_ref": f"task:{o['task']}", "to_ref": f"topic:{o['topic']}", "relation": "about"}
    assert world["other"].post("/api/office/links", json=body, headers=H).status_code == 422  # task không hiển thị
    assert world["lead"].post("/api/office/links", json=body, headers=H).status_code == 201


# ---------- SecuritySI re-review @ 4ed670a: SEC-06 (quyền tối thiểu) + idempotency đồng thời

def test_sec06_reviewer_role_sees_only_assigned_tasks(world):
    o, ids = world["out"], world["ids"]
    # Nhiệm vụ mới giao cho reviewer khác (governance) → người có vai trò reviewer không được thấy.
    t = ok(world["lead"].post("/api/office/tasks", json={"pair_id": o["pair"], "title": "Không giao cho rev",
                                                        "acceptance": "abc", "reviewer_id": ids["gov"],
                                                        "idempotency_key": f"sec06-{uuid.uuid4().hex[:8]}"}, headers=H), 201)["id"]
    seen = {x["id"] for x in ok(world["rev"].get(f"/api/office/offices/{CID}"), 200)["tasks"]}
    assert o["task"] in seen and t not in seen
    assert world["rev"].get(f"/api/office/audit?ref=task:{t}").status_code == 403
    assert world["rev"].get(f"/api/office/audit?ref=task:{o['task']}").status_code == 200   # được chỉ định
    assert world["rev"].get(f"/api/office/audit?ref=office:{CID}").status_code == 403       # không phải nhiệm vụ
    assert world["lead"].get(f"/api/office/audit?ref=task:{t}").status_code == 200          # người thực thi
    assert world["other"].get(f"/api/office/audit?ref=task:{t}").status_code == 403
    assert world["gov"].get(f"/api/office/audit?ref=office:{CID}").status_code == 200


def test_sec06_unrelated_cannot_see_ids_of_participants(world):
    for who in ("other",):
        d = ok(world[who].get(f"/api/office/offices/{CID}"), 200)
        blob = str(d)
        assert "assignee_id" not in blob and "reviewer_id" not in blob and "lead_user_id" not in blob
        assert "created_by" not in blob


def test_task_refs_must_be_visible(world):
    hidden = ok(world["other"].post("/api/office/datasets", json={**SAMPLE["dataset"], "title": "Riêng người ngoài",
                                                                 "access": "members", "version": f"r-{uuid.uuid4().hex[:6]}"},
                                    headers=H), 201)["id"]
    r = world["lead"].post("/api/office/tasks", json={"pair_id": world["out"]["pair"], "title": "Tham chiếu ẩn",
                                                     "acceptance": "abc", "reviewer_id": world["ids"]["rev"],
                                                     "idempotency_key": f"hid-{uuid.uuid4().hex[:8]}",
                                                     "refs": [f"dataset:{hidden}"]}, headers=H)
    assert r.status_code == 422


def test_concurrent_same_idempotency_key_never_500(world):
    from concurrent.futures import ThreadPoolExecutor
    body = {"pair_id": world["out"]["pair"], "title": "Gửi đồng thời", "acceptance": "abc",
            "reviewer_id": world["ids"]["rev"], "idempotency_key": f"race-{uuid.uuid4().hex[:10]}"}
    clients = []
    for _ in range(4):
        c = client(world["st"])
        c.cookies = world["lead"].cookies
        clients.append(c)
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda c: c.post("/api/office/tasks", json=body, headers=H), clients))
    codes = [r.status_code for r in res]
    assert all(code == 201 for code in codes), codes
    assert len({r.json()["id"] for r in res}) == 1  # đúng một nhiệm vụ được tạo

def test_task_idempotency_cannot_bypass_office_authorization(world):
    """Replay keys must never reveal task receipts to an unrelated authenticated user."""
    payload = {"pair_id": world["out"]["pair"], "title": "Replay authorization regression",
               "acceptance": "Evidence required", "reviewer_id": world["ids"]["rev"],
               "idempotency_key": "replay-auth-regression", "refs": []}
    first = world["lead"].post('/api/office/tasks', json=payload, headers=H)
    assert first.status_code == 201
    other = world["other"].post('/api/office/tasks', json=payload, headers=H)
    assert other.status_code == 403
    duplicate = world["lead"].post('/api/office/tasks', json=payload, headers=H)
    assert duplicate.status_code == 201 and duplicate.json()['id'] == first.json()['id']
    for changed in ({"acceptance": "Different criteria"}, {"description": "Changed work"},
                    {"refs": ["registry:691121"]}):
        response = world["lead"].post('/api/office/tasks', json={**payload, **changed}, headers=H)
        assert response.status_code == 409


def test_task_comments_participants_only(world):
    """Trao đổi theo nhiệm vụ: người tham gia/staff ghi & đọc; người ngoài/khách không ghi, không thấy."""
    t = world["out"]["task"]
    ok(world["lead"].post(f"/api/office/tasks/{t}/comments", json={"body": "Đã cập nhật Evidence, nhờ xem lại."}, headers=H), 201)
    ok(world["rev"].post(f"/api/office/tasks/{t}/comments", json={"body": "Đã nhận, sẽ phản hồi."}, headers=H), 201)
    ok(world["gov"].post(f"/api/office/tasks/{t}/comments", json={"body": "Governance đã xem."}, headers=H), 201)
    assert world["other"].post(f"/api/office/tasks/{t}/comments", json={"body": "chen ngang"}, headers=H).status_code in (403, 404)
    assert _anon(world).post(f"/api/office/tasks/{t}/comments", json={"body": "khách"}, headers=H).status_code == 401
    assert world["lead"].post(f"/api/office/tasks/{t}/comments", json={"body": "   "}, headers=H).status_code == 422
    assert world["lead"].post(f"/api/office/tasks/{t}/comments", json={"body": "x"}).status_code == 403  # thiếu CSRF header
    before = next(x for x in ok(world["gov"].get(f"/api/office/offices/{CID}"), 200)["tasks"] if x["id"] == t)["status"]
    task = next(x for x in ok(world["gov"].get(f"/api/office/offices/{CID}"), 200)["tasks"] if x["id"] == t)
    notes = [h["note"] for h in task["history"] if h["to_status"] == "COMMENT"]
    assert notes == ["Đã cập nhật Evidence, nhờ xem lại.", "Đã nhận, sẽ phản hồi.", "Governance đã xem."]
    assert task["status"] == before == "ACCEPTED"  # trao đổi không đổi trạng thái
    assert "chen ngang" not in str(task["history"])
    audit = ok(world["gov"].get(f"/api/office/audit?ref=task:{t}"), 200)
    assert sum(1 for a in audit["events"] if a["action"] == "task.comment") == 3


def test_closure_after_independent_review(world):
    """Closure: chỉ sau ACCEPTED, chỉ governance/người giao việc, người thực thi không tự đóng."""
    lead, rev, gov, other, ids, o = world["lead"], world["rev"], world["gov"], world["other"], world["ids"], world["out"]
    t = ok(lead.post("/api/office/tasks", json={"pair_id": o["pair"], "title": "Closure", "acceptance": "abc",
                                                "reviewer_id": ids["rev"], "idempotency_key": "closure-1"}, headers=H), 201)["id"]
    close = lambda c: c.post(f"/api/office/tasks/{t}/close", json={"note": "Đóng sau nghiệm thu"}, headers=H)
    assert close(gov).status_code == 409  # chưa ACCEPTED
    ok(lead.post(f"/api/office/tasks/{t}/ack", json={}, headers=H), 200)
    ok(lead.post(f"/api/office/tasks/{t}/start", json={}, headers=H), 200)
    ok(lead.post(f"/api/office/tasks/{t}/evidence", json={"kind": "url", "url": "https://example.org/closure",
                                                         "description": "bằng chứng"}, headers=H), 201)
    ok(lead.post(f"/api/office/tasks/{t}/submit", json={}, headers=H), 200)
    ok(rev.post(f"/api/office/tasks/{t}/review", json={"decision": "ACCEPT", "notes": "Đạt"}, headers=H), 201)
    assert close(lead).status_code == 403  # người thực thi (cũng là người giao) không tự đóng
    assert close(rev).status_code == 403  # reviewer không phải người đóng
    assert close(other).status_code in (403, 404)
    assert close(_anon(world)).status_code == 401
    view = lambda c: next(x for x in ok(c.get(f"/api/office/offices/{CID}"), 200)["tasks"] if x["id"] == t)
    assert view(gov)["can_close"] is True and view(lead)["can_close"] is False
    assert ok(close(gov), 200)["status"] == "CLOSED"
    assert close(gov).status_code == 409  # không đóng hai lần
    task = view(lead)
    assert task["status"] == "CLOSED" and task["can_close"] is False
    assert [h["to_status"] for h in task["history"]][-2:] == ["ACCEPTED", "CLOSED"]
    ev = ok(gov.get(f"/api/office/audit?ref=task:{t}"), 200)["events"]
    assert [e["action"] for e in ev if e["action"] == "task.closed"] == ["task.closed"]


def _activate(world, key, who):
    from services.forum.app import members_t
    with world["st"].forums[key].begin() as c:
        c.execute(insert(members_t).values(user_id=world["ids"][who], user_name=who, role="member", status="active"))


def test_task_discussion_in_correct_forum_with_backlinks(world):
    """Nhiệm vụ → mở thảo luận ở đúng Diễn Đàn → phản hồi → quay lại nhiệm vụ; quyền và tách kho được giữ."""
    lead, rev, gov, other, o = world["lead"], world["rev"], world["gov"], world["other"], world["out"]
    t = o["task"]
    url = f"/api/office/tasks/{t}/discussions"
    sbd = {"forum": "sieu-bo-doi", "title": "Thảo luận nhiệm vụ", "body": "Nhờ góp ý cách kiểm thử."}
    hst = {"forum": "si-ai-hstdn", "title": "HSTDN cho nhiệm vụ", "body": "Dữ liệu doanh nghiệp", "hstdn": "Tập đoàn X"}
    # Chưa là thành viên diễn đàn → diễn đàn tự từ chối (không có bài, không có liên kết)
    assert lead.post(url, json=sbd, headers=H).status_code == 403
    assert lead.post(url, json=hst, headers=H).status_code == 403
    assert _anon(world).post(url, json=sbd, headers=H).status_code == 401
    assert lead.post(url, json={**sbd, "forum": "khac"}, headers=H).status_code == 422
    ok(lead.post("/api/forums/sieu-bo-doi/join", headers=H), 200)
    ok(other.post("/api/forums/sieu-bo-doi/join", headers=H), 200)
    assert other.post(url, json=sbd, headers=H).status_code == 404  # không thấy nhiệm vụ → không mở được
    d = ok(lead.post(url, json=sbd, headers=H), 201)
    assert d["forum"] == "sieu-bo-doi" and d["url"] == f"/_internal/forum/sieu-bo-doi/#post-{d['post_id']}"
    # Bài nằm ở đúng diễn đàn, có phản hồi qua API diễn đàn
    posts = ok(_anon(world).get("/api/forums/sieu-bo-doi/posts"), 200)["posts"]
    assert any(p["id"] == d["post_id"] and p["title"] == "Thảo luận nhiệm vụ" for p in posts)
    ok(other.post(f"/api/forums/sieu-bo-doi/posts/{d['post_id']}/comments", json={"body": "Góp ý: thêm test 401."}, headers=H), 201)
    # Liên kết ngược bài → nhiệm vụ: chỉ người xem được nhiệm vụ
    back = lambda c: ok(c.get("/api/office/forum-links?forum=sieu-bo-doi"), 200)["links"]
    assert {"post_id": d["post_id"], "task_id": t, "office_id": CID} in back(lead)
    assert {"post_id": d["post_id"], "task_id": t, "office_id": CID} in back(gov)
    assert back(other) == [] and back(_anon(world)) == []
    # Quay lại nhiệm vụ: thảo luận hiện trong nhiệm vụ cho người tham gia
    task = lambda c: next(x for x in ok(c.get(f"/api/office/offices/{CID}"), 200)["tasks"] if x["id"] == t)
    assert [x["ref"] for x in task(rev)["discussions"]] == [f"forum:sieu-bo-doi:{d['post_id']}"]
    # HSTDN: thành viên đã duyệt mở thảo luận; người không phải thành viên HSTDN không thấy ref HSTDN
    _activate(world, "si-ai-hstdn", "lead")
    h = ok(lead.post(url, json=hst, headers=H), 201)
    assert lead.post(url, json={**hst, "hstdn": None}, headers=H).status_code == 422  # quy tắc HSTDN của diễn đàn
    assert [x["forum"] for x in task(lead)["discussions"]] == ["sieu-bo-doi", "si-ai-hstdn"]
    assert [x["forum"] for x in task(rev)["discussions"]] == ["sieu-bo-doi"]  # rev không là thành viên HSTDN
    assert ok(rev.get("/api/office/forum-links?forum=si-ai-hstdn"), 200)["links"] == []
    assert not any(p["id"] == h["post_id"] and p["title"] == hst["title"]
                   for p in ok(_anon(world).get("/api/forums/sieu-bo-doi/posts"), 200)["posts"])  # không lẫn kho
    # Không tự tạo liên kết forum giả qua API links; audit đủ
    assert lead.post("/api/office/links", json={"from_ref": f"task:{t}", "to_ref": "forum:sieu-bo-doi:999",
                                                "relation": "discussion"}, headers=H).status_code == 422
    ev = ok(gov.get(f"/api/office/audit?ref=task:{t}"), 200)["events"]
    assert sum(1 for e in ev if e["action"] == "task.discussion") == 2


def test_board_buckets_follow_real_state_and_permissions(world, urls):
    """Bảng điều phối: RUNNING/IN_REVIEW/BLOCKED/REVIEWED theo trạng thái thật, lọc theo quyền người xem."""
    lead, rev, gov, other, ids, o = world["lead"], world["rev"], world["gov"], world["other"], world["ids"], world["out"]
    t = ok(lead.post("/api/office/tasks", json={"pair_id": o["pair"], "title": "Board", "acceptance": "abc",
                                                "reviewer_id": ids["rev"], "idempotency_key": "board-flow-1"}, headers=H), 201)["id"]
    item = lambda c: next((x for x in ok(c.get("/api/office/board"), 200)["tasks"] if x["id"] == t), None)
    assert item(lead)["bucket"] == "QUEUED"
    ok(lead.post(f"/api/office/tasks/{t}/ack", json={}, headers=H), 200)
    assert item(lead)["bucket"] == "RUNNING"
    ok(lead.post(f"/api/office/tasks/{t}/start", json={}, headers=H), 200)
    ok(lead.post(f"/api/office/tasks/{t}/evidence", json={"kind": "url", "url": "https://example.org/board",
                                                         "description": "bằng chứng"}, headers=H), 201)
    ok(lead.post(f"/api/office/tasks/{t}/submit", json={}, headers=H), 200)
    assert item(rev)["bucket"] == "IN_REVIEW"
    ok(rev.post(f"/api/office/tasks/{t}/review", json={"decision": "CHANGES_REQUESTED", "notes": "Sửa"}, headers=H), 201)
    b = item(lead)
    assert b["bucket"] == "BLOCKED" and b["reason"] == "Reviewer yêu cầu chỉnh sửa"
    ok(lead.post(f"/api/office/tasks/{t}/start", json={}, headers=H), 200)
    ok(lead.post(f"/api/office/tasks/{t}/submit", json={}, headers=H), 200)
    ok(rev.post(f"/api/office/tasks/{t}/review", json={"decision": "ACCEPT", "notes": "Đạt"}, headers=H), 201)
    b = item(gov)
    assert b["bucket"] == "REVIEWED" and b["evidence"] == 1 and b["review"]["decision"] == "ACCEPT"
    assert b["url"] == f"/_internal/office/{CID}/#task:{t}"
    # Quyền: khách rỗng; người ngoài không thấy; reviewer chỉ thấy việc được chỉ định
    guest = ok(_anon(world).get("/api/office/board"), 200)
    assert guest["viewer"] == "guest" and guest["tasks"] == [] and set(guest["counts"]) == {
        "QUEUED", "RUNNING", "IN_REVIEW", "BLOCKED", "REVIEWED"}
    assert item(other) is None
    assert ok(gov.get("/api/office/board"), 200)["viewer"] == "governance"
    board = ok(gov.get("/api/office/board"), 200)
    assert sum(board["counts"].values()) == len(board["tasks"])


def test_board_never_marks_reviewed_without_evidence(world, urls):
    """ACCEPTED/CLOSED nhưng thiếu Evidence hoặc Review độc lập → BLOCKED, không tính REVIEWED."""
    if urls["office"].startswith("postgresql"):
        pytest.skip("Ghi trực tiếp bỏ qua API chỉ làm trên SQLite (Postgres: RLS + quyền chặn ghi thẳng)")
    from services.forum.office import tasks_t
    lead, gov, ids, o = world["lead"], world["gov"], world["ids"], world["out"]
    t = ok(lead.post("/api/office/tasks", json={"pair_id": o["pair"], "title": "Board giả", "acceptance": "abc",
                                                "reviewer_id": ids["rev"], "idempotency_key": "board-forged"}, headers=H), 201)["id"]
    with world["st"].office.begin() as c:  # mô phỏng dữ liệu bị đổi trạng thái ngoài luồng
        c.execute(tasks_t.update().where(tasks_t.c.id == t).values(status="ACCEPTED"))
    b = next(x for x in ok(gov.get("/api/office/board"), 200)["tasks"] if x["id"] == t)
    assert b["bucket"] == "BLOCKED" and b["reason"] == "Thiếu execution evidence"


def test_ops_page_served_noindex(world):
    r = world["gov"].get("/_internal/ops/")
    assert r.status_code == 200 and "noindex" in r.headers.get("x-robots-tag", "")
    assert world["gov"].get("/_internal/ops/ops.js").status_code == 200


def test_sandbox_website_entry_points(world, urls, monkeypatch):
    """Khung website sandbox: trang tĩnh có sẵn (chỉ đọc) + thanh lối vào Siêu Bộ Đôi/Văn Phòng/Diễn Đàn."""
    from pathlib import Path
    c = _anon(world)
    root = Path(__file__).resolve().parents[2]
    for path, cid in (("/", None), ("/69/", "69"), (f"/{CID}/", CID)):
        r = c.get(path)
        assert r.status_code == 200 and "noindex" in r.headers["x-robots-tag"], path
        assert 'data-testid="sandbox-entry"' in r.text and 'href="/_internal/forum/sieu-bo-doi/"' in r.text
        assert "/_internal/site/sandbox.css" in r.text and "style=" not in r.text  # CSP style-src 'self'
        src = (root / (cid or "") / "index.html").read_text(encoding="utf-8")
        body = src.split("<body", 1)[1].split(">", 1)[1]
        assert body.strip()[:200] in r.text  # nội dung gốc giữ nguyên, chỉ chèn thêm
    assert f'href="/_internal/office/{CID}/"' in c.get(f"/{CID}/").text  # Văn Phòng cố định theo ID có sẵn
    assert 'href="/_internal/office/69/"' not in c.get("/69/").text  # 69 không phải Văn Phòng SI AI → không tự tạo
    assert c.get(f"/{CID}").status_code in (307, 308) or c.get(f"/{CID}", follow_redirects=False).status_code in (307, 308)
    for bad in ("/99999999/", "/abc/", "/%2e%2e%2fservices/", "/services/", "/1%2F..%2Fservices/"):
        assert c.get(bad).status_code == 404, bad
    assert "Disallow: /" in c.get("/robots.txt").text
    assert c.get("/_internal/site/sandbox.css").status_code == 200


def test_intro_page_bo_tam_co_dong(world, urls, monkeypatch):
    """HG 20/12/2026 mục 11: trang /bo-tam-co-dong/ chỉ đọc, có thanh lối vào sandbox, noindex; không mở route chữ khác."""
    from pathlib import Path
    c = _anon(world)
    r = c.get("/bo-tam-co-dong/")
    assert r.status_code == 200 and "noindex" in r.headers["x-robots-tag"]
    assert 'data-testid="sandbox-entry"' in r.text and "4498" in r.text and "6776" in r.text
    assert "<script" not in r.text.split('data-testid="sandbox-entry"')[0].split("<body", 1)[1]   # trang gốc không có script
    assert c.get("/bo-tam-co-dong", follow_redirects=False).status_code in (307, 308)
    for href in ("/", "/69/", "/_internal/catalog/", "/_internal/forum/sieu-bo-doi/", "/_internal/office/",
                 "/_internal/ops/", "/styles.css"):
        assert c.get(href).status_code == 200, href
    # Link Mẫu 368 trên Render là ảnh chụp /sbt-view/368/ (CFPQ_MOUNT=1); 368 không có thư mục trang nên
    # /_internal/linkmau/368/ là 404 — trang không được trỏ tới đó.
    assert 'href="/sbt-view/368/"' in r.text and "/_internal/linkmau/368/" not in r.text
    for bad in ("/bo-tam-khac/", "/services/", "/bo-tam-co-dong/../services/"):
        assert c.get(bad).status_code == 404, bad
    src = (Path(__file__).resolve().parents[2] / "bo-tam-co-dong" / "index.html").read_text(encoding="utf-8")
    assert src.split("<body", 1)[1].split(">", 1)[1].strip()[:200] in r.text


def test_intro_page_505_alias(world, urls, monkeypatch):
    """HG 20/12/2026 22:24Z mục 1, 8: /505/ là trang Trung Tâm Tổng Điều Phối, phục vụ từ thư mục có tên
    (trung-tam-tong-dieu-phoi/), không phải <ID>/index.html, nên danh sách 146 ID chủ nhà không đổi."""
    from pathlib import Path
    from services.forum import hosts
    root = Path(__file__).resolve().parents[2]
    c = _anon(world)
    r = c.get("/505/")
    assert r.status_code == 200 and "noindex" in r.headers["x-robots-tag"]
    assert 'data-testid="sandbox-entry"' in r.text and "Trung Tâm Tổng Điều Phối" in r.text
    assert c.get("/505", follow_redirects=False).status_code in (307, 308)
    assert c.get("/505", follow_redirects=False).headers["location"] == "/505/"
    assert c.get("/trung-tam-tong-dieu-phoi/").text == r.text
    # 505 chưa có nguồn Registry chính thức (unbound) nên không có trang ID; 146 + 3 trang ID HG 05:22Z + 58 đặc cách HG 05:48Z = 150 chủ nhà
    assert not (root / "505").exists() and "505" not in hosts.eligible() and len(hosts.eligible()) == 146 + 3 + 1
    for href in ("/69/", "/bo-tam-co-dong/", "/0123456789/", "/267/", "/_internal/ops/", "/_internal/office/",
                 "/_internal/forum/sieu-bo-doi/", "/_internal/catalog/"):
        assert c.get(href).status_code == 200, href
    for q in ("review", "../services", "//evil.example"):
        assert c.get("/505/", params={"_s": q}).text == r.text, q
    assert 'href="/505/"' in c.get("/69/").text


def test_route_params_not_query_injectable(world):
    """87783 (5289cd5): tham số mặc định của hàm route thành tham số truy vấn. ?_s= / ?_n= không được đổi file
    trả về hay chuyển hướng ra ngoài; site_page chỉ phục vụ index.html gốc, <ID số>/ và slug giới thiệu có tên."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    c = _anon(world)
    base = c.get("/bo-tam-co-dong/").text
    for q in ("review", "id", "sandbox/6789-quant-lab/linkmau-368", "../services", "/etc", "//evil.example",
              "https://evil.example"):
        r = c.get("/bo-tam-co-dong/", params={"_s": q})
        assert r.status_code == 200 and r.text == base, q
        r = c.get("/bo-tam-co-dong", params={"_s": q}, follow_redirects=False)
        assert r.status_code in (307, 308) and r.headers["location"] == "/bo-tam-co-dong/", q
    other = (root / "review" / "index.html").read_text(encoding="utf-8")[:200]
    assert other not in c.get("/bo-tam-co-dong/", params={"_s": "review"}).text
    for name in ("map", "linkmau"):
        good = c.get(f"/_internal/{name}/{name}.js")
        assert good.status_code == 200
        for q in ("../../../search", "agent", "office", "/etc/passwd"):
            r = c.get(f"/_internal/{name}/{name}.js", params={"_n": q})
            assert r.status_code == 200 and r.content == good.content, (name, q)
    for path in ("/review/", "/id/", "/sandbox/", "/../review/"):
        assert c.get(path).status_code == 404, path


def test_site_page_refuses_paths_outside_page_dirs(world):
    """Không đường dẫn mã hóa nào (..%2F, %2e%2e, /0/../) lấy được nội dung trang ngoài thư mục trang."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    secrets = [(root / d / "index.html").read_text(encoding="utf-8").split("<body", 1)[-1][:300]
               for d in ("review", "id")]
    c = _anon(world)
    for path in ("/review/index.html", "/id/", "/..%2Freview/", "/%2e%2e/review/", "/0/../review/",
                 "/bo-tam-co-dong/..%2Freview/", "/bo-tam-co-dong%2F..%2Freview/"):
        r = c.get(path)
        assert all(x not in r.text for x in secrets), path


def test_website_review_links_point_to_public_267(world):
    """Nút Review trên các trang ID số trỏ /267/ (CMP Review, công khai) thay cho /review/ (nội bộ, 404 trên
    Render Sandbox). Mọi liên kết nội bộ của 9 trang đã sửa mở được (không 404)."""
    import re as _re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    c = _anon(world)
    pages = sorted(d.name for d in root.iterdir() if d.is_dir() and _re.fullmatch(r"[0-9]{1,32}", d.name)
                   and (d / "index.html").is_file())
    assert pages
    for pid in pages:
        assert 'href="/review/"' not in (root / pid / "index.html").read_text(encoding="utf-8"), pid
    assert c.get("/267/").status_code == 200
    for pid in ("0", "2", "5", "69", "6910", "6911", "6984", "7", "8"):
        r = c.get(f"/{pid}/")
        assert r.status_code == 200 and 'href="/267/"' in r.text, pid
        for h in sorted(set(_re.findall(r'href="(/[^"#?]*)"', r.text))):
            assert c.get(h).status_code != 404, (pid, h)


def test_home_five_groups_show_d_and_v(world):
    """HG 20/12/2026 22:24Z mục 2: 5 Nhóm = D & V • 000 • 135 • 246 • 789. Trang chủ ghi "Nhóm D & V" như /69/,
    không còn thẻ "Nhóm 0"; thẻ vẫn dẫn tới /0/ như /69/."""
    c = _anon(world)
    for path in ("/", "/69/"):
        r = c.get(path)
        assert r.status_code == 200, path
        assert '<strong>Nhóm D &amp; V</strong>' in r.text and '<strong>Nhóm 0</strong>' not in r.text, path
        for g in ("000", "135", "246", "789"):
            assert f"<strong>Nhóm {g}</strong>" in r.text, (path, g)


def test_five_groups_grid_consistent_on_intro_pages(world):
    """HG 20/12/2026 22:24Z mục 2: lưới 5 Nhóm trên /, /69/, /000/, /0123456789/ và bảng Link Mẫu 368
    (/sbt-view/368/board.html, ảnh chụp tĩnh trong kho) dùng cùng tên D & V • 000 • 135 • 246 • 789
    và cùng cặp tên → liên kết: D & V → /505/ (HG 23:47Z), 000 → /000/. Nhóm 135/246/789 nếu có liên kết thì dẫn
    tới bản đồ /0123456789/ hoặc neo #nhom-N trên đó (HG 21/12/2026 05:48Z mục 4, phương án 2): không còn dẫn tới
    Chương đầu /1/ /2/ /7/, và /135/ /246/ /789/ giữ cho ID Cháu. Không còn "Nhóm V"/"Nhóm 0" hay "V • 0 • 135"."""
    import re
    c = _anon(world)
    card = re.compile(r'<(a|div) class="chapter-card"(?: id="[^"]*")?(?: href="([^"]*)")?><span class="chapter-id">'
                      r'([^<]*)</span><strong>Nhóm ([^<]*)</strong>')
    must = {"D &amp; V": "/505/", "000": "/000/"}
    allowed = {g: {"/0123456789/", f"/0123456789/#nhom-{g}"} for g in ("135", "246", "789")}
    m = c.get("/0123456789/").text
    for g in ("135", "246", "789"):
        assert m.count(f'id="nhom-{g}"') == 1                               # neo đích của đường dẫn Nhóm
    from pathlib import Path
    board = Path(__file__).resolve().parents[2] / "sandbox/6789-quant-lab/linkmau-368/368/board.html"
    pages = [(p, c.get(p)) for p in ("/", "/69/", "/000/", "/0123456789/")]
    pages.append(("/sbt-view/368/board.html", type("R", (), {"status_code": 200, "text": board.read_text(encoding="utf-8")})))
    for path, r in pages:
        assert r.status_code == 200, path
        assert "Nhóm V:" not in r.text, path
        assert "<strong>Nhóm V</strong>" not in r.text and "<strong>Nhóm 0</strong>" not in r.text, path
        assert "V • 0 • 135" not in r.text, path
        cards = {}
        for tag, href, cid, name in card.findall(r.text):
            if cid == name and (cid in must or cid in allowed):
                assert cid not in cards, (path, cid)
                cards[cid] = href if tag == "a" else None
        assert set(cards) == set(must) | set(allowed), (path, sorted(cards))
        for cid, href in must.items():
            assert cards[cid] == href, (path, cid, cards[cid])
        for cid, hrefs in allowed.items():
            assert cards[cid] is None or cards[cid] in hrefs, (path, cid, cards[cid])


def test_sandbox_website_flag_off(urls, monkeypatch):
    monkeypatch.setenv("CFP_SANDBOX_WEBSITE", "0")
    c = client(stores(urls))
    assert c.get("/").status_code == 404 and c.get(f"/{CID}/").status_code == 404
    assert c.get("/bo-tam-co-dong/").status_code == 404
    assert c.get("/api/health").status_code == 200


def test_central_update_two_child_links_see_new_version(world, tmp_path):
    """B • Cập nhật tập trung: nội dung gốc đổi MỘT lần → 2 link con (task refs + liên kết Văn Phòng) thấy version
    mới; ref/URL/ID không đổi; link không lưu bản sao. ID không có trong nguồn → 422 (không tự cấp)."""
    import shutil
    from pathlib import Path
    lead, gov, ids, o = world["lead"], world["gov"], world["ids"], world["out"]
    repo = Path(__file__).resolve().parents[2]
    ref = "catalog:8682"
    t = ok(lead.post("/api/office/tasks", headers=H, json={
        "pair_id": o["pair"], "title": "Dùng tài liệu gốc 8682", "acceptance": "đọc bản gốc", "reviewer_id": ids["rev"],
        "idempotency_key": "catalog-ref-1", "refs": [ref]}), 201)["id"]
    ok(gov.post("/api/office/links", headers=H, json={"from_ref": f"office:{CID}", "to_ref": ref, "relation": "references"}), 201)
    bad = lead.post("/api/office/tasks", headers=H, json={
        "pair_id": o["pair"], "title": "ID bịa", "acceptance": "abc", "reviewer_id": ids["rev"],
        "idempotency_key": "catalog-ref-bad", "refs": ["catalog:99999999"]})
    assert bad.status_code == 422

    def children(client):
        a = next(x for x in ok(client.get(f"/api/office/links?ref=task:{t}"), 200)["outgoing"] if x["ref"] == ref)
        b = next(x for x in ok(client.get(f"/api/office/offices/{CID}"), 200)["links"]["outgoing"] if x["ref"] == ref)
        return a["source"], b["source"]
    v1 = children(gov)
    assert v1[0] == v1[1] and v1[0]["canonical_url"] == "https://cfp.plus/8682/"
    # cập nhật nội dung gốc MỘT lần (bản sao repo tạm) rồi dựng lại chỉ mục như một lần deploy
    root = tmp_path / "repo"
    (root / "8682").mkdir(parents=True)
    page = (repo / "8682" / "index.html").read_text(encoding="utf-8")
    (root / "8682" / "index.html").write_text(page.replace("</title>", " • bản cập nhật</title>", 1), encoding="utf-8")
    for c in (lead, gov):
        c.app.state.catalog.reload(root)
    v2 = children(gov)
    assert v2[0] == v2[1] and v2[0]["version"] != v1[0]["version"] and v2[0]["title"].endswith("bản cập nhật")
    assert v2[0]["canonical_url"] == v1[0]["canonical_url"] and v2[0]["canonical_id"] == "8682"
    for c in (lead, gov):  # trả lại nguồn thật cho các test khác
        c.app.state.catalog.reload()


def test_closed_loop_hub_to_lesson_to_next_task(world):
    """Vòng khép kín (yêu cầu 6685795225), chỉ bằng API thật: HUB 69 → CMP 267 → Văn Phòng → Diễn Đàn →
    Siêu Bộ Đôi thực thi → Evidence → Review độc lập → nghiệm thu → Closure → bài học → nhiệm vụ tiếp theo."""
    lead, rev, gov, other, ids, o = world["lead"], world["rev"], world["gov"], world["other"], world["ids"], world["out"]
    from sqlalchemy.exc import IntegrityError
    try:
        _activate(world, "sieu-bo-doi", "lead")
    except IntegrityError:
        pass  # đã là thành viên từ test trước (world dùng chung cả module)
    t = ok(lead.post("/api/office/tasks", headers=H, json={
        "pair_id": o["pair"], "title": "Vòng khép kín", "acceptance": "đủ 12 bước", "reviewer_id": ids["rev"],
        "idempotency_key": "closed-loop-1"}), 201)["id"]
    loop = lambda c: ok(c.get(f"/api/office/tasks/{t}/loop"), 200)  # noqa: E731
    first = loop(lead)
    assert first["closed_loop"] is False and first["next_stage"] == "discussion"
    assert [s["key"] for s in first["stages"]][:3] == ["hub69", "cmp267", "office"]
    ok(lead.post(f"/api/office/tasks/{t}/discussions", headers=H, json={
        "forum": "sieu-bo-doi", "title": "Thảo luận vòng khép kín", "body": "Mở từ nhiệm vụ."}), 201)
    ok(lead.post(f"/api/office/tasks/{t}/ack", json={}, headers=H), 200)
    ok(lead.post(f"/api/office/tasks/{t}/start", json={}, headers=H), 200)
    ok(lead.post(f"/api/office/tasks/{t}/evidence", headers=H, json={
        "kind": "url", "url": "https://example.org/loop", "description": "bằng chứng"}), 201)
    ok(lead.post(f"/api/office/tasks/{t}/submit", json={}, headers=H), 200)
    assert lead.post(f"/api/office/tasks/{t}/lessons", headers=H, json={
        "title": "Bài học sớm", "chapter": "6", "summary": "chưa đóng thì chưa được ghi"}).status_code == 409
    ok(rev.post(f"/api/office/tasks/{t}/review", json={"decision": "ACCEPT", "notes": "Đạt"}, headers=H), 201)
    ok(gov.post(f"/api/office/tasks/{t}/close", json={"note": "Đóng"}, headers=H), 200)
    les = ok(lead.post(f"/api/office/tasks/{t}/lessons", headers=H, json={
        "title": "Bài học vòng khép kín", "chapter": "6", "summary": "Mở thảo luận trước khi thực thi giúp review nhanh."}), 201)
    assert loop(lead)["next_stage"] == "next"
    nxt = ok(lead.post("/api/office/tasks", headers=H, json={
        "pair_id": o["pair"], "title": "Nhiệm vụ tiếp theo", "acceptance": "dựa trên bài học", "reviewer_id": ids["rev"],
        "idempotency_key": "closed-loop-2", "refs": [f"task:{t}", les["ref"]]}), 201)["id"]
    done = loop(gov)
    assert done["closed_loop"] is True and done["next_stage"] is None, [s for s in done["stages"] if not s["done"]]
    by = {s["key"]: s for s in done["stages"]}
    assert by["review"]["detail"]["decision"] == "ACCEPT" and by["evidence"]["detail"]["count"] == 1
    assert by["lesson"]["detail"]["refs"] == [les["ref"]] and by["next"]["detail"]["refs"] == [f"task:{nxt}"]
    assert by["discussion"]["detail"]["posts"][0]["forum"] == "sieu-bo-doi"
    topic = ok(lead.get(f"/api/office/topics/{les['topic_id']}"), 200)
    assert topic["chapter"] == "6" and topic["field"] == "lesson"
    # quyền: người ngoài không xem được vòng, khách 401; audit có bước bài học
    assert other.get(f"/api/office/tasks/{t}/loop").status_code == 404
    assert _anon(world).get(f"/api/office/tasks/{t}/loop").status_code == 401
    assert other.post(f"/api/office/tasks/{t}/lessons", headers=H, json={
        "title": "x bài học", "chapter": "1", "summary": "người ngoài không được ghi"}).status_code == 404
    acts = [e["action"] for e in ok(gov.get(f"/api/office/audit?ref=task:{t}"), 200)["events"]]
    assert "task.lesson" in acts and "task.closed" in acts


# ---------- Link Mẫu phổ thông (issue #198 • P0.3): hồ sơ chung theo quyền, ID HOLD ghi rõ

def test_linkmau_universal_by_permission(world):
    guest = client(world["st"])
    g = ok(guest.get(f"/api/office/linkmau/{CID}"), 200)
    assert g["id"] == CID and g["canonical_url"] == f"https://cfp.plus/{CID}/" and g["office"]["exists"]
    assert g["status"]["code"] == "parent_hold" and g["status"]["hold"] and g["parent"]["verified"] is False
    assert [x["id"] for x in g["parent"]["chain"]] == ["911", "6911", "69112", CID]
    assert {x["id"]: x["hold"] for x in g["parent"]["chain"]}["69112"] is True
    assert g["tasks"] == [] and g["evidence"] == [] and g["reviews"] == [] and g["history"] == []  # khách: không thấy
    assert ok(world["other"].get(f"/api/office/linkmau/{CID}"), 200)["tasks"] == []  # người ngoài: không thấy
    lead = ok(world["lead"].get(f"/api/office/linkmau/{CID}"), 200)
    tid = world["out"]["task"]
    assert tid in [t["id"] for t in lead["tasks"]]
    assert any(e["task_id"] == tid for e in lead["evidence"]) and any(r["decision"] == "ACCEPT" for r in lead["reviews"])
    assert lead["history"] and lead["access"] in ("insider", "participant")
    h = ok(guest.get("/api/office/linkmau/69115"), 200)  # 69115 đang HOLD (Meta ↔ Microsoft AI)
    assert h["status"]["code"] == "hold_conflict" and h["status"]["hold"] and "HOLD" in h["status"]["label"]
    assert not h["office"]["exists"] and h["tasks"] == []
    assert guest.get("/api/office/linkmau/99999999").status_code == 404  # không tự cấp ID
    page = guest.get(f"/_internal/linkmau/{CID}/")
    assert page.status_code == 200 and "noindex" in page.headers["x-robots-tag"]
    assert guest.get("/_internal/linkmau/99999999/").status_code == 404


# ---------- Văn Phòng Siêu Bộ Đôi (tích hợp Canva): nút điều hướng dẫn đúng đích, trạng thái thật

def test_van_phong_sieu_bo_doi_buttons_real(world):
    guest = client(world["st"])
    d = ok(guest.get("/api/office/sieu-bo-doi"), 200)
    by = {e["id"]: e for e in d["entries"]}
    assert {"691121", "691151", "691181", "691191"} <= set(by)  # AI có trang ID trong Registry
    claude = by[CID]
    assert claude["pairs"] and claude["buttons"][0]["status"] == "open"  # Văn Phòng + Siêu Phần Mềm đã tạo thật
    assert claude["buttons"][0]["path"] == f"/_internal/office/{CID}/" and claude["id_status"] == "PARENT_HOLD"
    meta = by["691151"]
    assert meta["buttons"][0]["status"] == "not_connected" and meta["pairs"] == []  # không giả lập Văn Phòng
    assert {b["key"] for b in d["common"]} == {"nhiem-vu", "dien-dan-chung", "dien-dan-rieng", "kho-tri-thuc", "bang-chung", "ban-do"}
    assert {b["status"] for b in d["common"]} <= {"open", "login", "approval", "not_connected"}
    for b in d["common"] + [b for e in d["entries"] for b in e["buttons"]]:  # mọi nút dẫn tới trang có thật
        assert guest.get(b["path"]).status_code == 200, b
        assert b["url"].endswith(b["path"])
    assert [n["url"] for n in d["nav"]][:3] == ["https://cfp.plus/0123456789/", "https://cfp.plus/000/", "https://cfp.plus/69/"]
    assert len(d["nav"]) == 13  # + Chương 0–9 (trang đã xuất bản)
    page = guest.get("/_internal/van-phong-sieu-bo-doi/")
    assert page.status_code == 200 and "noindex" in page.headers["x-robots-tag"]


def test_registry_pages_tong_team_111_and_366_ngay(world):
    """HG 20/12/2026 22:24Z (mục 3, 4) và 23:42Z: Tổng Team 111 = 1 Tổng SBT (HOLD, chưa gán ID) + 10 Chương + 100 Con theo
    Registry; 82 Chuyên trách + 18 HOLD (không ID); 366 Team Ngày = 366 ID Ngày (MMDD) của Registry, DRY-RUN.
    10 Chương mỗi trang có đúng 10 Con của Chương đó, ghi nhóm theo Registry (Chương 0 thuộc Nhóm 000)."""
    import datetime
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    c = _anon(world)
    ids = lambda t: re.findall(r'data-id="([0-9]+)"', t)
    tt = c.get("/tong-team-111/")
    assert tt.status_code == 200 and "noindex" in tt.text and 'data-tong="HOLD"' in tt.text
    assert c.get("/tong-team-111", follow_redirects=False).headers["location"] == "/tong-team-111/"
    tiers = dict(re.findall(r'data-tier="([a-z-]+)"[^>]*>(.*?)</section>', tt.text, flags=re.S))
    assert ids(tiers["chuong"]) == [str(d) for d in range(10)]
    con = re.findall(r'data-tier="con" data-chapter="([0-9])">(.*?)</section>', tt.text, flags=re.S)
    assert [ch for ch, _ in con] == [str(d) for d in range(10)]
    for ch, blk in con:
        got = ids(blk)
        assert len(got) == 10 and all(len(i) == 2 and i[0] == ch for i in got), (ch, got)
    ct = ids(tiers["chuyen-trach"])
    assert len(ct) == 82 == len(set(ct)) and len(re.findall(r'data-hold="', tiers["chuyen-trach"])) == 18
    nd = c.get("/team-ngay-366/")
    assert nd.status_code == 200 and "noindex" in nd.text
    days = ids(nd.text)
    assert len(days) == 366 == len(set(days)) and len(re.findall(r'data-month="', nd.text)) == 12
    for d in days:
        datetime.date(2024, int(d[:2]), int(d[2:]))          # 2024 nhuận: 0229 hợp lệ, ngày sai sẽ lỗi
    # Thẻ chỉ là liên kết khi trang ID có thật trong kho; còn lại hiển thị trạng thái nguồn.
    for t in (tt.text, nd.text):
        for i in re.findall(r'<a class="chapter-card" href="/([0-9]+)/" data-id="', t):
            assert (root / i / "index.html").is_file(), i
        for i in re.findall(r'<div class="chapter-card" data-id="([0-9]+)"', t):
            assert not (root / i / "index.html").is_file(), i
    group = {"0": "000", "1": "135", "3": "135", "5": "135", "2": "246", "4": "246", "6": "246", "7": "789", "8": "789", "9": "789"}
    for ch in range(10):
        r = c.get(f"/{ch}/")
        blk = re.findall(r'<section class="section" data-registry="con" data-chapter="([0-9])">(.*?)</section>',
                         r.text, flags=re.S)
        assert len(blk) == 1 and blk[0][0] == str(ch), ch
        got = ids(blk[0][1])
        assert len(got) == 10 and all(len(i) == 2 and i[0] == str(ch) for i in got), (ch, got)
        gl = re.findall(r'data-group="([0-9]+)"', blk[0][1])
        assert gl == [group[str(ch)]], (ch, gl)
    for p in ("/505/", "/0123456789/"):
        t = c.get(p).text
        assert 'href="/tong-team-111/"' in t and 'href="/team-ngay-366/"' in t, p


def test_registry_pages_match_registry_1558():
    """Các phần sinh từ Registry khớp đúng Registry 1,558 (commit 28eeb03, SHA256 kiểm cứng); bỏ qua nếu kho không có
    commit đó (bản sao nông)."""
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    raw = subprocess.run(["git", "show", "28eeb03:research/quantum-vault/evidence/6789-registry-coverage.json"],
                         cwd=root, capture_output=True)
    if raw.returncode != 0:
        pytest.skip("kho không có commit 28eeb03")
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".json") as f:
        f.write(raw.stdout)
        f.flush()
        r = subprocess.run([sys.executable, str(root / "scripts" / "build_registry_pages.py"), f.name, "--check"],
                           capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_registry_pages_nen_1110_and_van_phong_146(world):
    """HG 21/12/2026 00:04Z: cây nền 1.110 = 10 Chương + 100 Con + 1.000 Cháu theo Registry (mỗi Con đúng 10 Cháu, Cháu bắt
    đầu bằng mã Con); Văn Phòng 146 ID chủ nhà = đúng danh sách hosts.eligible() của Backend, không thêm, không bớt."""
    import re
    from services.forum import hosts
    c = _anon(world)
    r = c.get("/nen-1110/")
    assert r.status_code == 200 and "noindex" in r.text
    secs = re.findall(r'<section class="section" data-chapter="([0-9])">(.*?)</section>', r.text, flags=re.S)
    assert [ch for ch, _ in secs] == [str(d) for d in range(10)]
    seen = set()
    for ch, blk in secs:
        cons = re.findall(r'<details data-con="([0-9]+)">(.*?)</details>', blk, flags=re.S)
        assert len(cons) == 10 and all(len(k) == 2 and k[0] == ch for k, _ in cons), ch
        for k, kb in cons:
            kids = re.findall(r'data-id="([0-9]+)"', kb)
            assert len(kids) == 10 and all(len(i) == 3 and i[:2] == k for i in kids), (k, kids)
            seen.update(kids)
    assert len(seen) == 1000
    v = c.get("/van-phong-146/")
    assert v.status_code == 200 and "noindex" in v.text
    got = re.findall(r'data-host="([0-9]+)"', v.text)
    assert len(got) == len(set(got)) == len(hosts.eligible()) == 146 + 3 + 1   # + 6776, 6789, 6788 (HG 05:22Z), 58 (HG 05:48Z)
    assert sorted(got, key=lambda x: (len(x), x)) == hosts.eligible()
    for i in got:
        assert f'href="/_internal/office/{i}/"' in v.text, i
    for p in ("/505/", "/0123456789/"):
        t = c.get(p).text
        assert 'href="/nen-1110/"' in t and 'href="/van-phong-146/"' in t, p


def test_hub69_formula_one_config_feeds_website_app_endpoint_module(world):
    """HG 21/12/2026 01:40Z mục 4, 01:42Z mục 1: một cấu hình theo ID sinh Website, App (manifest), endpoint Backend
    và Module; áp cho trang đã có thay vì viết riêng từng trang. Chỉ ID có nguồn, trường thiếu nguồn = None."""
    import re as _re
    import sys
    from pathlib import Path
    from services.forum import hosts
    from services.forum.san_pham import LINK_CON, MODULES
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sandbox" / "6789-quant-lab"))
    from cfpq.sbt.office import LINK_CON as OFFICE_LINK_CON
    assert [n for _, _, n in OFFICE_LINK_CON] == list(LINK_CON)
    c = _anon(world)
    cfg = c.get("/api/san-pham/6911").json()
    assert cfg["id"] == "6911" and cfg["chuong"] == "6" and cfg["nhom"] == "246"
    assert cfg["team_chu_nha"] == ("6911" if "6911" in hosts.eligible() else None)
    assert all(v["phu_trach"] is None for v in cfg["nhanh"].values()) and list(cfg["nhanh"]) == ["6789", "6788", "6776"]
    # 87783 (21/12/2026 06:09Z): khối Ba nhánh không ghi "chờ nguồn" cho nhánh đã có trang Registry; người phụ trách
    # chưa phân công ghi rõ là chưa phân công.
    assert {k: v["trang"] for k, v in cfg["nhanh"].items()} == {"6789": "/6789/", "6788": "/6788/", "6776": "/6776/"}
    assert [x["so"] for x in cfg["link_con"]] == list(range(10)) and cfg["live"] is False
    assert cfg["trang_thai_governance"].startswith("CHO_HG")
    # Không tự cấp ID: khoá không có trong Registry/trang đã xuất bản → 404 ở mọi đầu ra.
    for path in ("/api/san-pham/98765432109876", "/api/san-pham/98765432109876/manifest.webmanifest",
                 "/api/san-pham/khong-co/module/dinh-danh", "/api/san-pham/6911/module/khong-co"):
        assert c.get(path).status_code == 404, path
    # 505 và trang có tên của nó là một sản phẩm, một cấu hình; nhóm không suy theo chữ số đầu mà theo quyết định HG
    # (Nhóm D • V, 21/12/2026 07:57Z mục 5), không Chương.
    a, b = c.get("/api/san-pham/505").json(), c.get("/api/san-pham/trung-tam-tong-dieu-phoi").json()
    assert a == b and a["nhom"].startswith("D • V") and a["chuong"] is None and a["dau_ra"]["website"] == "/505/"
    assert c.get("/api/san-pham/tong-team-111").json()["id"] is None   # trang có tên, không được cấp ID
    m = c.get("/api/san-pham/6911/manifest.webmanifest")
    assert m.headers["content-type"].startswith("application/manifest+json")
    assert m.json()["start_url"] == "/6911/" and m.json()["cfp_phien_ban"] == cfg["phien_ban"]
    for ten in MODULES:
        r = c.get(f"/api/san-pham/6911/module/{ten}")
        assert r.status_code == 200 and f'data-module="{ten}"' in r.text and "<script" not in r.text
    for route, key in (("/6911/", "6911"), ("/69/", "69"), ("/505/", "505"), ("/nen-1110/", "nen-1110"),
                       ("/van-phong-146/", "van-phong-146"), ("/tong-team-111/", "tong-team-111"),
                       ("/team-ngay-366/", "team-ngay-366"), ("/bo-tam-co-dong/", "bo-tam-co-dong")):
        page = c.get(route).text
        api = c.get(f"/api/san-pham/{key}").json()
        assert f'data-phien-ban="{api["phien_ban"]}"' in page, route
        assert f'<link rel="manifest" href="{api["dau_ra"]["app_manifest"]}">' in page, route
        blk = page[page.index('data-testid="hub69-san-pham"'):]
        for h in sorted(set(_re.findall(r'href="(/[^"#?]*)"', blk))):
            assert c.get(h).status_code != 404, (route, h)


def test_hub69_master_template_batches_are_proposals_only(world):
    c = _anon(world)
    r = c.get("/api/san-pham/lo-trinh-duyet").json()
    assert "chưa được Human Governance duyệt" in r["mau_goc"]
    assert [x["lo"] for x in r["lo"]] == [1, 2, 3] and all(x["trang_thai"] == "CHO_HG_DUYET" for x in r["lo"])
    assert len(r["lo"][0]["trang"]) == 6 and len(r["lo"][1]["trang"]) == 10
    for lo in r["lo"]:
        for t in lo["trang"]:
            assert c.get(t["website"]).status_code == 200, t


def test_id_pages_6776_6789_6788_only_with_official_registry_source(world):
    """HG 21/12/2026 05:22Z phương án 3: thêm trang ID hiện hữu theo nguồn Registry chính thức; ID thiếu nguồn không có
    trang. 6776, 6789, 6788 (Chuyên trách, source_match, có mã điều phối HG) có trang, Link Mẫu, Văn Phòng, đủ điều kiện
    chủ nhà; 505 (unbound), 58 (unbound), 4498 (không có trong Registry), 500 (review_overlap) không được sinh trang."""
    import importlib.util
    import json as _json
    import subprocess
    from pathlib import Path
    from services.forum import hosts
    root = Path(__file__).resolve().parents[2]
    c = _anon(world)
    for i, ten in (("6776", "Siêu Phần Mềm"), ("6789", "Siêu Lượng Tử"), ("6788", "Siêu Trí Tuệ")):
        r = c.get(f"/{i}/")
        assert r.status_code == 200 and ten in r.text and 'data-id-nguon="source_match"' in r.text, i
        assert f'href="/_internal/linkmau/{i}/"' in r.text and "LIVE: NO" in r.text and i in hosts.eligible()
        assert 'data-testid="hub69-san-pham"' in r.text                       # một cấu hình theo ID (Lô 10)
    for i in ("505", "4498", "500", "135", "246", "789"):     # 505 giữ /505/; 4498 chờ Registry; /135 /246 /789 cho ID Cháu
        assert not (root / i / "index.html").exists(), i
    spec = importlib.util.spec_from_file_location("brp", root / "scripts" / "build_registry_pages.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    cov = subprocess.run(["git", "-C", str(root), "show",
                          "28eeb03:research/quantum-vault/evidence/6789-registry-coverage.json"],
                         capture_output=True).stdout
    if not cov:
        pytest.skip("cần commit 28eeb03 trong kho để đọc Registry 1,558")
    rec = _json.loads(cov)["records"]
    for i in ("505", "58", "4498", "500"):
        with pytest.raises(SystemExit):
            m.trang_id(i, rec)


def test_58_dac_cach_page_keeps_conflicting_sources(world):
    """HG 21/12/2026 05:48Z mục 1 và 5: 58 phương án A, đặc cách xuyên suốt 5 Nhóm • 10 Chương; dữ liệu xung đột giữ nguyên.
    Không mã con cho "Nhánh Con của 58", không nhân bản ID, Bộ Tam cơ động 4498 • 58 • 505 theo chức năng trong ba nhánh."""
    c = _anon(world)
    r = c.get("/58/")
    assert r.status_code == 200 and 'data-id-nguon="hg-dac-cach"' in r.text and "Luật Thép" in r.text
    assert "Registry_SBT_Co_So dòng 41" in r.text and "000 • Chương 0" in r.text            # nguồn 9397: giá trị cũ còn ghi
    # Sheet 9397 E41 đã ghi thật "Đặc cách • xuyên suốt 5 Nhóm • 10 Chương" (21/12/2026, 87728 nghiệm thu 23:17Z)
    assert "Chuyên Trách • Đặc cách • xuyên suốt 5 Nhóm • 10 Chương (ghi 21/12/2026" in r.text
    assert "Registry 1,558: Con • Chương 5 • Nhóm 135" in r.text                           # nguồn 1,558 giữ nguyên
    assert "dòng 101 (STT 100)" in r.text and "Nhánh Con của 58 • 135 • Chương 5" in r.text   # 87783 06:27Z
    assert "đúng một Team chủ nhà" in r.text and "không thêm chủ nhà\n" not in r.text
    for g in ("135", "246", "789"):
        assert f'href="/0123456789/#nhom-{g}"' in r.text and f'href="/{g}/"' not in r.text
    for k in range(10):
        assert f'href="/{k}/"' in r.text
    for b in ("6789", "6788", "6776"):
        assert f'href="/{b}/"' in r.text
    assert "LIVE: NO" in r.text and "không mã con" in r.text
    assert c.get("/_internal/linkmau/58/").status_code == 200


def test_ba_nhanh_block_consistent_with_registry_header(world):
    """87783 ghi chú Lô 17: trên /6776/, /6789/, /6788/ phần đầu ghi có nguồn Registry; khối Ba nhánh không được ghi
    "chờ nguồn" cho chính các nhánh đó."""
    import re
    c = _anon(world)
    for i in ("6776", "6789", "6788"):
        t = c.get(f"/{i}/").text
        m = re.search(r'data-module="ba-nhanh".*?</section>', t, re.S)
        assert m, i
        khoi = m.group(0)
        assert "chờ nguồn" not in khoi and "chưa phân công" in khoi, i
        for b in ("6789", "6788", "6776"):
            assert f'href="/{b}/"' in khoi, (i, b)


def test_58_dinh_danh_block_follows_dac_cach_decision(world):
    """87783 (21/12/2026 06:39Z): khối Định danh cuối /58/ không ghi Nhóm 135 • Chương 5 (trái quyết định đặc cách HG 05:48Z);
    nút dẫn Văn Phòng chủ nhà ghi đúng số chủ nhà thật."""
    import re
    from services.forum import hosts
    c = _anon(world)
    t = c.get("/58/").text
    m = re.search(r'data-module="dinh-danh".*?</section>', t, re.S)
    assert m
    khoi = m.group(0)
    assert "Đặc cách xuyên suốt 5 Nhóm • 10 Chương" in khoi
    assert "<dt>Nhóm</dt>" not in khoi and "<dt>Chương</dt>" not in khoi and "135" not in khoi
    cfg = c.get("/api/san-pham/58").json()
    assert cfg["nhom"] is None and cfg["chuong"] is None and cfg["dac_cach"]
    n = len(hosts.eligible())
    for p in ("/0123456789/", "/505/"):
        b = c.get(p).text
        assert f">Văn Phòng {n} ID chủ nhà</a>" in b and ">Văn Phòng 146 ID chủ nhà</a>" not in b, p
    other = c.get("/api/san-pham/6776").json()                      # ID thường vẫn suy Nhóm/Chương như trước
    assert other["dac_cach"] is None and other["chuong"] == "6"


def test_505_dinh_danh_block_is_nhom_d_v_not_chuong_5(world):
    """HG 21/12/2026 07:57Z mục 5: ID 505 thuộc Nhóm D • V, không thuộc Chương 5 (87783 ghi chú khối Định danh /505/)."""
    import re
    c = _anon(world)
    for p in ("/505/", "/trung-tam-tong-dieu-phoi/"):
        t = c.get(p).text
        m = re.search(r'data-module="dinh-danh".*?</section>', t, re.S)
        assert m, p
        khoi = m.group(0)
        assert "D • V" in khoi and "<dt>Chương</dt>" not in khoi and "Cộng Đồng" not in khoi, p
    cfg = c.get("/api/san-pham/505").json()
    assert cfg["chuong"] is None and cfg["ten_chuong"] is None and cfg["nhom"].startswith("D • V")
    other = c.get("/api/san-pham/6776").json()
    assert other["nhom_hg"] is None and other["chuong"] == "6"
