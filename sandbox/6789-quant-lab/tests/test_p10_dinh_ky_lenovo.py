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


def test_heartbeat_sai_dang_chi_truot_viec_nay(tmp_path, monkeypatch):
    # 87783 (d085a0a) điểm 1: tệp hỏng hoặc không phải đối tượng JSON không làm dừng cả lượt kiểm.
    monkeypatch.setenv("CFP_LENOVO_STATE_DIR", str(tmp_path))
    f = tmp_path / "supervisor-heartbeat.json"
    for noi_dung in ("{hong", "[1, 2]", "\"GREEN\"", "null"):
        f.write_text(noi_dung, encoding="utf-8")
        r = _dk().lenovo_supervisor("30")
        assert r["ok"] is False and "heartbeat" in r["loi"], (noi_dung, r)
    f.write_text("[1, 2]", encoding="utf-8")
    rep = _dk().main("6776", tmp_path / "o")                      # cả lượt vẫn chạy hết, báo trượt đúng việc
    assert rep["viec"]["lenovo_supervisor_observe"]["ok"] is False and rep["dat"] is False
    assert len(rep["viec"]) > 1 and rep["bo_qua"] == []


def test_moi_viec_deu_bo_qua_thi_khong_dat(tmp_path, monkeypatch):
    # 87783 (d085a0a) điểm 3: nhánh chỉ có việc bỏ qua không được tính đạt.
    monkeypatch.delenv("CFP_LENOVO_STATE_DIR", raising=False)
    cfg = json.loads((ROOT / "config" / "sbt_mau.json").read_text(encoding="utf-8"))
    cfg["viec_dinh_ky"]["6776"] = [j for j in cfg["viec_dinh_ky"]["6776"] if j["lenh"][0] == "@lenovo_supervisor"]
    p = tmp_path / "cfg.json"; p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    rep = _dk().main("6776", tmp_path / "o", p)
    assert rep["bo_qua"] == ["lenovo_supervisor_observe"] and rep["dat"] is False


def test_mo_ta_khop_cach_xu_ly_thieu_bien():
    # 87783 (d085a0a) điểm 2: mô tả nói đúng là bỏ qua (ok=None), không nói "không đạt".
    doc = _dk().lenovo_supervisor.__doc__
    assert "BỎ QUA" in doc and "KHÔNG đạt, ghi rõ lý do" not in doc
