"""Văn Phòng cho ID đủ điều kiện làm chủ nhà (HG 20/12/2026 mục 4–5, 10), dùng danh mục ID của Backend.

Không cấp ID: chỉ ID có trong danh mục Backend, ngoài dải xung đột, có trang (368 theo HG 17/12/2026).
Đủ điều kiện ≠ đã mở Văn Phòng: /api/office/hosts ghi rõ hai trạng thái. Chỉ Human Governance mở Văn Phòng.
"""
import importlib.util
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert

from services.forum import hosts
from services.forum.app import Stores, create_app
from services.forum.office import roles_t
from tests.forum.office_flow import H, ok, register


def _backend_rule():
    hosts.backend_catalog()                                   # đưa Backend vào sys.path như khi chạy thật
    spec = importlib.util.spec_from_file_location("xuat_registry", hosts.BACKEND / "scripts" / "xuat_registry.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_same_rule_as_backend_export():
    m = _backend_rule()
    rows = m.build({"records": {}}, hosts.backend_catalog())
    assert {r["id"] for r in rows if r["co_the_lam_chu_nha"]} == set(hosts.eligible())
    assert m.HG_HOST_NO_PAGE == hosts.HG_HOST_NO_PAGE
    e = hosts.eligible()
    # 146 chủ nhà trước 21/12/2026 05:22Z + 3 trang ID theo HG phương án 3 (6776, 6789, 6788: có nguồn Registry)
    assert len(e) == 146 + 3 + 1 and {"368", "691181", "691121", "69", "6776", "6789", "6788", "58"} <= set(e)
    assert "69115" not in e and "99999999" not in e                       # dải xung đột / ID không có


@pytest.fixture(scope="module")
def w(tmp_path_factory):
    d = tmp_path_factory.mktemp("hosts")
    off = f"sqlite:///{d}/o.db"
    st = Stores(f"sqlite:///{d}/a.db", {"sieu-bo-doi": f"sqlite:///{d}/s.db", "si-ai-hstdn": f"sqlite:///{d}/h.db"}, off)
    app = create_app(st)
    gov, other = TestClient(app, base_url="https://testserver"), TestClient(app, base_url="https://testserver")
    g = register(gov, f"gov{uuid.uuid4().hex[:6]}@example.org", "Governance")
    register(other, f"oth{uuid.uuid4().hex[:6]}@example.org", "Người khác")
    with create_engine(off).begin() as c:
        c.execute(insert(roles_t).values(user_id=g, role="governance"))
    return {"gov": gov, "other": other}


def body(cid):
    return {"canonical_id": cid, "platform": "Sandbox CFP+", "specialties": "Văn Phòng chủ nhà"}


def test_open_offices_for_hosts_governance_only(w):
    gov, other = w["gov"], w["other"]
    assert other.post("/api/office/offices", json=body("368"), headers=H).status_code == 403
    o = ok(gov.post("/api/office/offices", json=body("368"), headers=H), 201)          # không có trang, theo HG
    assert o["office"]["canonical_id"] == "368" and o["taxonomy"]["chapter"]["id"] == "3"
    assert o["office"]["verification"] == "REGISTRY_LINKED_UNVERIFIED"
    o = ok(gov.post("/api/office/offices", json=body("691181"), headers=H), 201)
    assert o["office"]["display_name"] == "ChatGPT" and o["taxonomy"]["chapter"]["id"] == "6"
    assert gov.post("/api/office/offices", json=body("368"), headers=H).status_code == 409       # không mở trùng
    for bad in ("69115", "99999999"):                                                          # xung đột / không có
        assert gov.post("/api/office/offices", json=body(bad), headers=H).status_code == 422
    assert gov.get("/_internal/office/368/").status_code == 200


def test_hosts_list_separates_eligible_from_opened(w):
    h = w["gov"].get("/api/office/hosts").json()
    assert h["eligible"] == 146 + 3 + 1 and h["with_office"] == 2      # + 6776, 6789, 6788 (HG 05:22Z) + 58 (HG 05:48Z)
    by = {r["id"]: r for r in h["hosts"]}
    assert by["368"]["office"] and by["368"]["office_link"] == "/_internal/office/368/" and not by["368"]["has_page"]
    assert by["69"]["office"] is False and by["69"]["office_link"] is None and by["69"]["sandbox_link"] == "/69/"
