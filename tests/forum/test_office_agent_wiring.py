"""Nối services/forum/office_agent.py vào app.py: TẮT mặc định, chỉ bật bằng CFP_OFFICE_AGENT=1 + CFP_OFFICE_AGENT_SBT_DB.

Chạy trên SQLite tạm, không cần PG, không token thật. Bài PG đầy đủ (T1–T16) ở test_office_agent.py.
"""
from __future__ import annotations

import pathlib

import pytest
from fastapi.testclient import TestClient

from services.forum.app import Stores, create_app

GW3 = pathlib.Path(__file__).resolve().parents[2] / "sandbox" / "6789-quant-lab"
WL_MSG = "chỉ danh sách trắng"


def _app(tmp_path, monkeypatch, flag=None, sbt_db=None):
    for k in ("CFP_OFFICE_AGENT", "CFP_OFFICE_AGENT_SBT_DB"):
        monkeypatch.delenv(k, raising=False)
    if flag is not None:
        monkeypatch.setenv("CFP_OFFICE_AGENT", flag)
    if sbt_db is not None:
        monkeypatch.setenv("CFP_OFFICE_AGENT_SBT_DB", sbt_db)
    st = Stores(f"sqlite:///{tmp_path / 'auth.db'}", {"sieu-bo-doi": f"sqlite:///{tmp_path / 'a.db'}",
                                                     "si-ai-hstdn": f"sqlite:///{tmp_path / 'b.db'}"},
                f"sqlite:///{tmp_path / 'office.db'}")
    return create_app(st)


def _paths(app):
    def walk(routes):
        for r in routes:
            yield r
            if hasattr(r, "original_router"):
                yield from walk(r.original_router.routes)
    return {getattr(r, "path", "") for r in walk(app.routes)}


def test_default_off_no_agent_routes_no_bearer_middleware(tmp_path, monkeypatch):
    app = _app(tmp_path, monkeypatch)
    assert app.state.office_agent == "off"
    assert not any(p.startswith("/api/office/agent/") for p in _paths(app))
    with TestClient(app) as c:
        assert c.get("/api/office/agent/tasks/1", headers={"Authorization": "Bearer cfpa_x"}).status_code == 404
        r = c.post("/api/office/tasks/1/close", json={}, headers={"Authorization": "Bearer cfpa_x"})
        assert WL_MSG not in r.text
        assert r.status_code in (401, 403)


def test_flag_without_db_stays_closed(tmp_path, monkeypatch):
    app = _app(tmp_path, monkeypatch, flag="1")
    assert app.state.office_agent.startswith("off")
    assert not any(p.startswith("/api/office/agent/") for p in _paths(app))


def test_other_flag_values_stay_off(tmp_path, monkeypatch):
    app = _app(tmp_path, monkeypatch, flag="true", sbt_db=f"sqlite:///{tmp_path / 'sbt.db'}")
    assert app.state.office_agent == "off"


@pytest.mark.skipif(not (GW3 / "cfpq" / "agent_auth.py").exists(), reason="cần mã Gateway 3.0 trong kho")
def test_flag_on_mounts_agent_routes_and_whitelist(tmp_path, monkeypatch):
    app = _app(tmp_path, monkeypatch, flag="1", sbt_db=f"sqlite:///{tmp_path / 'sbt.db'}")
    assert app.state.office_agent == "on"
    paths = _paths(app)
    assert "/api/office/agent/tasks/{tid}" in paths
    with TestClient(app) as c:
        r = c.get("/api/office/agent/tasks/1", headers={"Authorization": "Bearer cfpa_khong-hop-le"})
        assert r.status_code == 401
        assert c.get("/api/office/agent/tasks/1").status_code == 401
        for method, path in (("POST", "/api/office/tasks/1/close"), ("POST", "/api/office/tasks"),
                             ("GET", "/api/office/tasks")):
            r = c.request(method, path, json={}, headers={"Authorization": "Bearer cfpa_x"})
            assert r.status_code == 403 and WL_MSG in r.text, (method, path, r.status_code)
        # Gắn nhiệm vụ chỉ bằng phiên người, không bằng token
        r = c.post("/api/office/agent/tasks/1/binding", json={}, headers={"Authorization": "Bearer cfpa_x"})
        assert r.status_code == 403
