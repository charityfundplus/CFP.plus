"""Lô 24 (22/12/2026): danh mục ID theo Registry 9397 cho kho bền, không tự ghi danh mục khi chưa duyệt;
phủ Tổng Team theo vị trí Registry; hostaddr không được miễn TLS khi trỏ máy khác (87783)."""
import json
import pathlib

import pytest

from cfpq.core import ModelError
from cfpq.sbt import catalog
from tests.test_p3_agent_auth import REPO

F = catalog.REGISTRY_9397_FILE
PG = "postgresql://h/d?sslmode=verify-full"


def test_ban_chep_registry_9397_dung_cau_truc_sheet():
    d = json.loads(F.read_text(encoding="utf-8"))
    ids = [r["id"] for r in d["dong"]]
    stt = [r["stt"] for r in d["dong"]]
    assert len(ids) == len(set(ids)) == d["so_id"] == 140
    # Sheet A2:L143 = 142 dòng: STT 1 là nhãn "D • V", STT 100 để trống ID (Nhánh Con của 58) → 140 ID chữ số
    assert sorted(stt) == [s for s in range(2, 143) if s != 100]
    assert all(i.isdigit() for i in ids) and "D • V" not in ids
    for i in ("000", "135", "246", "789", "0", "9", "00", "99", "58", "505", "6789", "87783", "9397", "691141"):
        assert i in ids
    assert ids.count("58") == 1 and {r["stt"] for r in d["dong"] if r["id"] == "58"} == {40}
    assert {r["stt"] for r in d["dong"] if r["id"] == "505"} == {142}
    assert not set(ids) & {str(i) for i in range(69110, 69120)}            # không ID nào trong dải xung đột


def test_build_registry_9397_mang_nguon_stt_va_trang():
    c = catalog.build_registry_9397(repo_root=REPO)
    assert len(c) == 140
    assert c["505"]["sources"] == ["Registry 9397 (Registry_SBT_Co_So) — STT 142"]
    assert c["6789"]["has_page"] is True and not any(v["conflict_range"] for v in c.values())
    assert "478" not in c and "466" not in c and "368" not in c                # mã điều phối/ID kho mã không nạp
    kho_ma = catalog.build(REPO)
    assert len(set(kho_ma) - set(c)) > 0                                      # ID chỉ có trong kho mã: không nạp


def test_build_registry_9397_tu_choi_trung_va_lech_so(tmp_path):
    d = json.loads(F.read_text(encoding="utf-8"))
    d["dong"].append({"stt": 999, "id": "505"})
    p = tmp_path / "r.json"; p.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(ModelError, match="trùng"):
        catalog.build_registry_9397(p)
    d["dong"].pop(); d["so_id"] = 141
    p.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(ModelError, match="so_id"):
        catalog.build_registry_9397(p)
    d["so_id"] = 140; d["dong"][0]["id"] = "D • V"
    p.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(ModelError):
        catalog.build_registry_9397(p)


def test_chon_nguon():
    assert catalog.chon_nguon(None, True) == "registry_9397"
    assert catalog.chon_nguon(None, False) == "kho_ma"
    assert catalog.chon_nguon("registry_9397", False) == "registry_9397"
    with pytest.raises(ModelError, match="Registry 9397"):
        catalog.chon_nguon("kho_ma", True)
    with pytest.raises(ModelError):
        catalog.chon_nguon("216", False)


def test_danh_gia_kho_ben_chi_nhan_registry_9397():
    from cfpq import kho_ben_vung as kbv
    ok = kbv.danh_gia({"CFPQ_GW3_DB": PG, "CFPQ_SBT_DB": PG})
    assert ok["danh_muc_id"] == "registry_9397" and ok["nguon_chinh_thuc"] is True
    sai = kbv.danh_gia({"CFPQ_GW3_DB": PG, "CFPQ_SBT_DB": PG, "CFPQ_DANH_MUC_ID": "kho_ma"})
    assert sai["loi_cau_hinh"] and sai["nguon_chinh_thuc"] is False and sai["danh_muc_id"] is None
    assert kbv.danh_gia({})["danh_muc_id"] == "kho_ma"


def _status(app):
    from fastapi.testclient import TestClient
    return TestClient(app).get("/gw3/status", headers={"Authorization": "Bearer op-t0k"}).json()


def test_khong_ghi_danh_muc_vao_kho_khi_chua_duyet(tmp_path):
    from cfpq.api import create_app
    db = f"sqlite:///{tmp_path / 'sbt.db'}"
    app = create_app("op-t0k", ":memory:", db, str(REPO), danh_muc="registry_9397", nap_danh_muc=False)
    assert _status(app)["danh_muc_id"] == {"nguon": "registry_9397", "so_id": 140, "nap_vao_kho": False}
    from cfpq.sbt.store import SbtStore
    assert SbtStore(db).catalog_ids() == set()                                # chưa duyệt: không ghi dòng nào
    app = create_app("op-t0k", ":memory:", db, str(REPO), danh_muc="registry_9397", nap_danh_muc=True)
    ids = SbtStore(db).catalog_ids()
    assert len(ids) == 140 and "505" in ids and "478" not in ids
    assert _status(create_app("op-t0k", ":memory:", None, str(REPO)))["danh_muc_id"]["nguon"] == "kho_ma"


def test_app_from_env_kho_ben_mac_dinh_khong_nap(monkeypatch):
    import cfpq.api as api
    seen = {}
    monkeypatch.setattr(api, "create_app", lambda *a, **k: seen.update(k) or "app")
    for k in ("CFPQ_REQUIRE_PG", "CFPQ_DANH_MUC_ID", "CFPQ_NAP_DANH_MUC", "CFPQ_GW3_MIGRATE", "CFPQ_SBT_MIGRATE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CFPQ_GW3_DB", PG)
    monkeypatch.setenv("CFPQ_SBT_DB", PG)
    api.app_from_env()
    assert seen["danh_muc"] == "registry_9397" and seen["nap_danh_muc"] is False
    monkeypatch.setenv("CFPQ_NAP_DANH_MUC", "1")
    api.app_from_env()
    assert seen["nap_danh_muc"] is True
    monkeypatch.setenv("CFPQ_DANH_MUC_ID", "kho_ma")
    with pytest.raises(RuntimeError, match="Registry 9397"):
        api.app_from_env()


def test_phu_theo_registry():
    from cfpq.sbt.model import phu_theo_registry
    p = phu_theo_registry(["505", "58", "10", "135", "6789"])
    assert p["by_chapter"]["khong_chuong"] == 2 and p["by_chapter"]["1"] == 2 and p["by_chapter"]["6"] == 1
    assert p["by_chapter"]["5"] == 0                                         # 505 không tính Chương 5
    assert p["by_group"]["D • V"] == 1 and p["by_group"]["dac_cach"] == 1
    assert sum(p["by_chapter"].values()) == sum(p["by_group"].values()) == 5


@pytest.mark.parametrize("url,mien", [
    ("postgresql://localhost/d", True),
    ("postgresql://localhost/d?hostaddr=127.0.0.1", True),
    ("postgresql://localhost/d?hostaddr=::1", True),
    ("postgresql://localhost/d?hostaddr=10.0.0.5", False),
    ("postgresql://localhost/d?hostaddr=127.0.0.1,10.0.0.5", False),
])
def test_hostaddr_tro_may_khac_khong_duoc_mien_tls(url, mien):
    from cfpq.kho_url import loi_tls_pg
    assert (loi_tls_pg(url) is None) is mien
