"""Luồng 8 • API chuẩn hoá cho Team SBT • an toàn: fail-closed, không giao dịch thật, không gọi mạng."""

import pathlib
import re

import pytest
from fastapi.testclient import TestClient

from cfpq import core
from cfpq.api import create_app

TOK = "test-token-not-secret"
H = {"Authorization": f"Bearer {TOK}"}


@pytest.fixture
def client():
    return TestClient(create_app(TOK))


def test_fail_closed_without_configured_token():
    c = TestClient(create_app(None))
    assert c.get("/models", headers=H).status_code == 503
    assert c.get("/health").status_code == 200


def test_wrong_token_401(client):
    assert client.get("/models", headers={"Authorization": "Bearer x"}).status_code == 401


def test_models_list(client):
    names = [m["name"] for m in client.get("/models", headers=H).json()["models"]]
    assert len(names) == 15 and {"health_seir", "space_orbit", "garch"} <= set(names)


def test_run_and_validation(client):
    r = client.post("/models/kyle/run", headers=H, json={"owner_id": "6789", "seed": 1, "params": {}})
    assert r.status_code == 200 and r.json()["all_checks_pass"] and r.json()["owner_id"] == "6789"
    assert client.post("/models/kyle/run", headers=H, json={"owner_id": "67a", "seed": 1}).status_code == 422
    assert client.post("/models/nope/run", headers=H, json={"owner_id": "6789", "seed": 1}).status_code == 404
    bad = client.post("/models/garch/run", headers=H, json={"owner_id": "6789", "seed": 1,
                                                          "params": {"alpha": 0.5, "beta": 0.6}})
    assert bad.status_code == 422


def test_work_order_never_self_ack(client):
    r = client.post("/work-order", headers=H, json={"work_order_id": "WO-TEST-1", "task": "almgren_chriss",
                                                   "requested_by": "6776", "seed": 3})
    assert r.status_code == 200
    assert r.json()["ack"].startswith("NOT_SELF_ACK")


def test_live_trading_hard_off():
    assert core.LIVE_TRADING_ENABLED is False


def test_no_network_or_broker_clients_in_source():
    src = pathlib.Path(__file__).resolve().parents[1] / "cfpq"
    banned = re.compile(r"^\s*(import|from)\s+(requests|urllib|http\.client|socket|aiohttp|httpx|websocket|ccxt|"
                        r"alpaca|ib_insync|binance)\b", re.M)
    hits = [p.name for p in src.rglob("*.py") if banned.search(p.read_text(encoding="utf-8"))]
    assert hits == []


def test_windows_scripts_never_delete_data():
    d = pathlib.Path(__file__).resolve().parents[1] / "deploy" / "windows"
    banned = re.compile(r"\b(Remove-Item|rm|del|rmdir|rd|Clear-Content|Format-Volume|Stop-Computer)\b", re.I)
    hits = {p.name: banned.findall(p.read_text(encoding="utf-8")) for p in d.glob("*.ps1")}
    assert len(hits) == 9 and all(not v for v in hits.values()), hits
