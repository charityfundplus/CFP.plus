"""P4 • Văn Phòng Làm Việc Siêu Bộ Tam • 10 Link Con chức năng 0–9 chạy trên Backend (chỉ thị 18/12/2026 00:08Z).

Mỗi ID Số có hồ sơ, nhiệm vụ, quyền hạn, Team chủ nhà, tri thức, sản phẩm và Evidence riêng. Notion và Canva là nguồn
phụ: mọi phép thử ở đây chạy không mạng, không Notion, không Canva. Chỉ thêm, không sửa, không xoá; kiểm tra chéo phải
độc lập; không lưu bí mật; operator chỉ đọc.
"""
import pytest

from tests.test_p3_agent_auth import OP, bearer, mk, tok

SLOTS = range(10)


@pytest.fixture()
def env(tmp_path):
    app, c = mk(tmp_path)
    t = {b: bearer(tok(c, lead, "368", b).json()) for b, lead in
         (("6789", "Lead SLT"), ("6788", "Lead STT"), ("6776", "Lead SPM"))}
    t["other"] = bearer(tok(c, "Lead STT", "3680", "6788").json())       # Siêu Bộ Tam khác
    t["same_branch_mate"] = bearer(tok(c, "6789-SBT-0", "368", "6789").json())
    return c, t


def test_ten_link_con_exist_and_profile_has_every_part(env):
    c, t = env
    p = c.get("/sbt/368/office", headers=OP)
    assert p.status_code == 200
    d = p.json()
    assert [x["so"] for x in d["link_con"]] == list(SLOTS)
    assert [x["ten"].split(" • ")[0] for x in d["link_con"]] == [
        "Nâng Cấp", "Tri Thức", "Tìm Kiếm", "Nghiên Cứu", "Công Cụ", "Công Việc", "Thực Hành", "Kiểm Tra Chéo",
        "Thành Quả", "Phối Hợp"]
    for part in ("ho_so", "nhiem_vu", "quyen_han", "team_chu_nha", "tri_thuc", "san_pham", "evidence"):
        assert part in d
    assert d["team_chu_nha"]["host_team"] == "368" and d["ho_so"]["link_mau"]
    agents = {q["agent"] for q in d["quyen_han"]}
    assert {"Lead SLT", "Lead STT", "Lead SPM", "6789-SBT-0"} <= agents
    assert "token" not in str(d["quyen_han"]).lower().replace("token_", "")       # không lộ token hay băm
    assert "token_sha256" not in str(d)
    for n in SLOTS:
        r = c.get(f"/sbt/368/office/{n}", headers=OP)
        assert r.status_code == 200 and r.json()["so"] == n
    assert c.get("/sbt/368/office/10", headers=OP).status_code == 404


def test_write_read_review_flow_with_audit(env):
    c, t = env
    k = c.post("/sbt/368/office/1", json={"title": "Giáo trình Gateway 3.0", "body": "Fencing và kiểm toán"},
               headers=t["6789"])
    assert k.status_code == 201
    e = k.json()
    assert e["author"] == "Lead SLT" and e["branch"] == "6789" and len(e["content_sha256"]) == 64
    prod = c.post("/sbt/368/office/8", json={"title": "Báo cáo vòng 368", "ref": "/sbt/368/report"},
                  headers=t["6776"]).json()
    got = c.get("/sbt/368/office/1", headers=OP).json()["entries"]
    assert got[0]["pk"] == e["pk"] and got[0]["state"] == "CHƯA KIỂM TRA CHÉO"
    # kiểm tra chéo: khác người, khác nhánh
    rv = c.post(f"/sbt/368/office/entries/{e['pk']}/review", json={"verdict": "PASS", "note": "Đối chiếu đạt"},
                headers=t["6788"])
    assert rv.status_code == 201 and rv.json()["slot"] == 7 and rv.json()["ref"] == e["content_sha256"]
    # kiểm chéo từ Siêu Bộ Tam khác cũng được
    assert c.post(f"/sbt/368/office/entries/{prod['pk']}/review", json={"verdict": "FAIL", "note": "thiếu số liệu"},
                  headers=t["other"]).status_code == 201
    prof = c.get("/sbt/368/office", headers=OP).json()
    assert prof["tri_thuc"][0]["state"].startswith("ĐÃ KIỂM TRA CHÉO") and "Human Governance" in prof["tri_thuc"][0]["state"]
    assert prof["san_pham"][0]["state"] == "CÓ KIỂM TRA KHÔNG ĐẠT"
    assert prof["evidence"]["office_reviews"] == 2
    assert {x["so"]: x["muc"] for x in prof["link_con"]}[7] == 2
    au = c.get("/sbt/audit/verify", headers=OP).json()
    assert au["ok"] is True
    page = c.get("/sbt/368/office/page", headers=OP)
    assert page.status_code == 200 and "Văn Phòng Làm Việc" in page.text and 'data-testid="office-lc-9"' in page.text
    assert "noindex" in page.text and "Giáo trình Gateway 3.0" in page.text


def test_review_must_be_independent(env):
    c, t = env
    e = c.post("/sbt/368/office/3", json={"title": "Ghi chú nghiên cứu"}, headers=t["6789"]).json()
    url = f"/sbt/368/office/entries/{e['pk']}/review"
    assert c.post(url, json={"verdict": "PASS"}, headers=t["6789"]).status_code == 409             # tự kiểm
    assert c.post(url, json={"verdict": "PASS"}, headers=t["same_branch_mate"]).status_code == 409  # cùng nhánh, cùng SBT
    assert c.post(url, json={"verdict": "OK"}, headers=t["6788"]).status_code == 422
    assert c.post(url, json={"verdict": "PASS"}, headers=t["6788"]).status_code == 201
    assert c.post(url, json={"verdict": "PASS"}, headers=t["6788"]).status_code == 409             # kiểm hai lần
    rv = c.get("/sbt/368/office/7", headers=OP).json()["entries"][0]
    assert c.post(f"/sbt/368/office/entries/{rv['pk']}/review", json={"verdict": "PASS"},
                  headers=t["6776"]).status_code == 409                                             # kiểm một lượt kiểm


def test_permissions_operator_read_only_and_own_sbt_only(env):
    c, t = env
    body = {"title": "x"}
    assert c.post("/sbt/368/office/1", json=body, headers=OP).status_code == 403                    # operator chỉ đọc
    assert c.post("/sbt/368/office/1", json=body, headers=t["other"]).status_code == 403            # SBT khác
    assert c.post("/sbt/368/office/1", json=body).status_code in (401, 403)
    assert c.post("/sbt/368/office/7", json=body, headers=t["6789"]).status_code == 409            # 7 chỉ qua review
    assert c.post("/sbt/368/office/11", json=body, headers=t["6789"]).status_code == 409
    assert c.get("/sbt/368/office", headers={"Authorization": "Bearer sai"}).status_code == 401
    assert c.get("/sbt/9999999/office", headers=OP).status_code in (404, 409)


@pytest.mark.parametrize("secret", ["cfpa_abcdefghijklmnop", "Bearer abcdefghijkl", "ghp_" + "a" * 30,
                                    "-----BEGIN RSA PRIVATE KEY-----", "AKIAABCDEFGHIJKLMNOP"])
def test_no_secrets_stored(env, secret):
    c, t = env
    r = c.post("/sbt/368/office/4", json={"title": "API", "body": f"dùng {secret}"}, headers=t["6789"])
    assert r.status_code == 409 and "bí mật" in r.text
    assert c.get("/sbt/368/office/4", headers=OP).json()["entries"] == []


def test_append_only_supersede(env):
    c, t = env
    a = c.post("/sbt/368/office/0", json={"title": "v1"}, headers=t["6789"]).json()
    b = c.post("/sbt/368/office/0", json={"title": "v2", "supersedes": a["pk"]}, headers=t["6788"]).json()
    rows = {x["pk"]: x for x in c.get("/sbt/368/office/0", headers=OP).json()["entries"]}
    assert rows[a["pk"]]["state"] == "ĐÃ THAY" and rows[b["pk"]]["supersedes"] == a["pk"]
    assert c.post("/sbt/368/office/1", json={"title": "sai", "supersedes": a["pk"]},
                  headers=t["6789"]).status_code == 409                                             # khác Link Con
    for m in ("put", "patch", "delete"):
        assert getattr(c, m)(f"/sbt/368/office/0", headers=OP).status_code in (404, 405)


def test_live_slots_use_gateway3_and_mission(env):
    c, t = env
    mkey = c.post("/sbt/368/missions", json={"title": "Vòng 368"}, headers=t["6789"]).json()["mission_key"]
    assert c.post("/sbt/368/office/5", json={"title": "Điều phối", "mission_key": mkey},
                  headers=t["6789"]).status_code == 201
    other_m = c.post("/sbt/3680/missions", json={"title": "x"}, headers=t["other"]).json()["mission_key"]
    assert c.post("/sbt/368/office/5", json={"title": "sai", "mission_key": other_m},
                  headers=t["6789"]).status_code == 409
    task = c.post("/sbt/368/gw3/tasks", json={"kind": "selftest", "seed": 1, "mission_key": mkey}, headers=t["6789"])
    assert task.status_code == 200
    live5 = c.get("/sbt/368/office/5", headers=OP).json()["live"]
    assert [m["title"] for m in live5["missions"]] == ["Vòng 368"] and len(live5["gateway3_tasks"]) == 1
    assert "selftest" in c.get("/sbt/368/office/4", headers=OP).json()["live"]["gateway3_modules"]
    l7 = c.get("/sbt/368/office/7", headers=OP).json()["live"]
    assert l7["sbt_audit"]["ok"] and l7["gateway3_audit"]["ok"] and l7["gateway3_events"]
    assert c.get("/sbt/368/office/8", headers=OP).json()["live"]["report"]["tasks_total"] == 1


# ---------------- cùng luật trên SQLite và PostgreSQL ----------------
import os  # noqa: E402

from cfpq.sbt import catalog as _catalog  # noqa: E402
from cfpq.sbt.model import Member  # noqa: E402
from cfpq.sbt.office import Office, OfficeError  # noqa: E402
from cfpq.sbt.store import SbtStore  # noqa: E402
from tests.test_p3_agent_auth import LEADS, REPO  # noqa: E402

PG = os.getenv("CFPQ_TEST_PG_URL")


@pytest.fixture(params=["sqlite"] + (["postgres"] if PG else []))
def office(request):
    cat = _catalog.build(REPO)
    if request.param == "sqlite":
        st = SbtStore("sqlite://", cat)
    else:
        from tests.test_sbt_backend import _fresh_pg
        st = SbtStore(_fresh_pg(), cat)
    st.create_sbt("368", LEADS, "6789")
    st.set_team("368", {b: [Member(f"{b}-SBT-0", "hỗ trợ")] for b in LEADS}, "6788")
    return Office(st), st


def test_office_rules_same_on_every_database(office):
    of, st = office
    a = of.add("368", 1, "Tri thức", "nội dung", author="Lead SLT", author_sbt="368", branch="6789")
    with pytest.raises(OfficeError, match="Không độc lập"):
        of.review("368", a["pk"], "PASS", "", reviewer="6789-SBT-0", reviewer_sbt="368", branch="6789")
    with pytest.raises(OfficeError, match="không thuộc nhánh"):
        of.add("368", 2, "x", "", author="Lead SLT", author_sbt="368", branch="6788")
    r = of.review("368", a["pk"], "PASS", "đạt", reviewer="Lead STT", reviewer_sbt="368", branch="6788")
    b = of.add("368", 1, "Tri thức v2", "", author="Lead SPM", author_sbt="368", branch="6776", supersedes=a["pk"])
    rows = {x["pk"]: x for x in of.entries("368")}
    assert rows[a["pk"]]["state"] == "ĐÃ THAY" and rows[r["pk"]]["review_of"] == a["pk"]
    assert rows[b["pk"]]["state"] == "CHƯA KIỂM TRA CHÉO"
    assert of.counts("368")[1] == 2 and of.counts("368")[7] == 1
    v = st.verify_audit()
    assert v["ok"] and v["entries"] >= 5
