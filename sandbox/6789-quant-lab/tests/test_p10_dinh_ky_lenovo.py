"""6776 • việc định kỳ @lenovo_supervisor: đọc heartbeat Supervisor Lenovo, không phiên AI, không mạng."""
import importlib.util, json, pathlib
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _dk():
    spec = importlib.util.spec_from_file_location("dk10", ROOT / "scripts" / "dinh_ky.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def _hb(d, **kw):
    hb = {"t_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "mode": "Observe",
          "status": "GREEN", "version": "0.4.2.2", **kw}
    (d / "supervisor-heartbeat.json").write_text(json.dumps(hb), encoding="utf-8")


def test_dat_khi_heartbeat_moi_observe_green(tmp_path, monkeypatch):
    monkeypatch.setenv("CFP_LENOVO_STATE_DIR", str(tmp_path)); _hb(tmp_path)
    assert _dk().lenovo_supervisor("30")["ok"] is True


def test_khong_dat_khi_cu_enforce_yellow_sai_phien_ban(tmp_path, monkeypatch):
    monkeypatch.setenv("CFP_LENOVO_STATE_DIR", str(tmp_path))
    cu = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for kw, tu in (({"t_utc": cu}, "cũ"), ({"mode": "Enforce"}, "Observe"), ({"status": "YELLOW"}, "YELLOW"),
                   ({"version": "0.3"}, "phiên bản")):
        _hb(tmp_path, **kw)
        r = _dk().lenovo_supervisor("30")
        assert r["ok"] is False and any(tu in x for x in r["ly_do"]), (kw, r)


def test_bo_qua_ro_rang_khi_khong_o_lenovo(monkeypatch, tmp_path):
    monkeypatch.delenv("CFP_LENOVO_STATE_DIR", raising=False)
    r = _dk().lenovo_supervisor()
    assert r["ok"] is None and "Lenovo" in r["bo_qua"]
    rep = _dk().main("6776", tmp_path / "o")                      # cấu hình thật: các việc khác vẫn chạy
    assert rep["bo_qua"] == ["lenovo_supervisor_observe"]
    assert rep["viec"]["lenovo_supervisor_observe"]["ok"] is None
    monkeypatch.setenv("CFP_LENOVO_STATE_DIR", str(tmp_path))
    assert "không thấy" in _dk().lenovo_supervisor()["loi"]
