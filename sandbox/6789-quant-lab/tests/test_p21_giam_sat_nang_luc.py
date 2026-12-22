"""P21 • 6788 • Giám sát năng lực nhận việc bằng phần mềm: báo theo sự kiện, tổng hợp mỗi giờ, không gọi SI AI."""
import json
import subprocess
import sys

import pytest

from scripts.giam_sat_nang_luc import GiamSat, base_ok, main, so_sanh, tom_tat


def _bd(team, kind, viec):
    return {"team": [{"sbt_id": s, "nhan_viec_duoc": n, "nhanh": {"6788": [{"ly_do": ly}]}} for s, n, ly in team],
            "theo_kind": kind, "viec_cho": viec, "tong": {"team": len(team)}}


def test_chi_bao_khi_thay_doi():
    a = tom_tat(_bd([("368", True, []), ("3680", True, [])], {"selftest": ["368", "3680"]}, []))
    b = tom_tat(_bd([("368", False, ["mat_lien_lac"]), ("3680", True, [])], {"selftest": ["3680"]}, []))
    da = set()
    assert so_sanh(a, a, 60, da) == []
    ev = so_sanh(a, b, 60, da)
    assert ev == [{"su_kien": "TEAM_MAT_NANG_LUC", "sbt_id": "368", "ly_do": ["mat_lien_lac"]}]
    c = tom_tat(_bd([("368", False, ["mat_lien_lac"]), ("3680", False, ["het_cho"])], {}, []))
    ev = so_sanh(b, c, 60, da)
    assert {"su_kien": "LOAI_VIEC_KHONG_TEAM", "kind": "selftest"} in ev
    assert so_sanh(c, a, 60, da)[0]["su_kien"] == "TEAM_CO_NANG_LUC"


def test_viec_khong_ai_nhan_bao_mot_lan_roi_bao_da_co_nguoi():
    v = lambda cho, n: [{"task_id": "t1", "kind": "kelly", "owner_sbt": "368", "cho_giay": cho,
                         "so_nguoi_nhan_duoc": n, "truot_dieu_kien": {"nang_luc": 2} if not n else {}}]
    da = set()
    s0 = tom_tat(_bd([], {}, v(10, 0)))
    s1 = tom_tat(_bd([], {}, v(70, 0)))
    assert so_sanh(s0, s0, 60, da) == []                               # chưa quá ngưỡng
    ev = so_sanh(s0, s1, 60, da)
    assert ev[0]["su_kien"] == "VIEC_KHONG_AI_NHAN" and ev[0]["truot_dieu_kien"] == {"nang_luc": 2}
    assert so_sanh(s1, s1, 60, da) == []                               # không báo lặp
    ev = so_sanh(s1, tom_tat(_bd([], {}, [])), 60, da)
    assert ev == [{"su_kien": "VIEC_DA_CO_NGUOI_NHAN", "task_id": "t1", "ly_do": "roi_hang_cho"}]


def test_mat_ket_noi_va_tong_hop_moi_gio(tmp_path):
    seq = [_bd([("368", True, [])], {"selftest": ["368"]}, []), None, None,
           _bd([("368", True, [])], {"selftest": ["368"]}, [])]
    t = [3600.0 * 100]
    gs = GiamSat(lambda: seq.pop(0), tmp_path, clock=lambda: t[0])
    gs.luot()
    t[0] += 10
    assert gs.luot()[0]["su_kien"] == "MAT_KET_NOI_GATEWAY"
    t[0] += 10
    assert gs.luot() == []
    t[0] += 3600
    assert gs.luot()[0]["su_kien"] == "CO_LAI_KET_NOI_GATEWAY"
    tong = list(tmp_path.glob("tong-hop-*Z.json"))
    assert len(tong) == 1
    d = json.loads(tong[0].read_text(encoding="utf-8"))
    assert d["si_ai_da_goi"] == 0 and d["su_kien_trong_gio"]["MAT_KET_NOI_GATEWAY"] == 1
    lines = (tmp_path / "su-kien.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["su_kien"] for x in lines][:2] == ["TEAM_CO_NANG_LUC", "LOAI_VIEC_CO_TEAM"]


@pytest.mark.parametrize("base,ok", [("https://cfp-forum-office-sandbox-p0.onrender.com/sbt-api", True),
                                     ("http://127.0.0.1:8010", True), ("https://cfp.plus/sbt-api", False),
                                     ("https://cfp-forum-office-sandbox-p0.onrender.com.x.io", False)])
def test_chi_sandbox(base, ok):
    assert base_ok(base) is ok


def test_khong_token_thi_dung(tmp_path, monkeypatch):
    monkeypatch.delenv("CFPQ_DOC_TOKEN", raising=False)
    monkeypatch.setenv("CFPQ_API_TOKEN", "x" * 40)      # token vận hành không được dùng thay token chỉ đọc
    assert main(["--base", "http://127.0.0.1:9", "--ra", str(tmp_path), "--mot-lan"]) == 4
    assert main(["--base", "https://cfp.plus", "--ra", str(tmp_path), "--mot-lan"]) == 5


def test_chi_thu_vien_chuan(tmp_path):
    """Chạy được trên máy chỉ có Python chuẩn: không import cfpq, numpy, httpx."""
    code = ("import sys,runpy; sys.argv=['x','--base','https://cfp.plus','--ra',r'%s','--mot-lan'];"
            "\ntry: runpy.run_path(r'%s', run_name='__main__')\nexcept SystemExit: pass\n"
            "bad=[m for m in ('cfpq','numpy','httpx','fastapi') if m in sys.modules]; print(bad)") % (
        tmp_path, __import__("pathlib").Path(__file__).resolve().parents[1] / "scripts" / "giam_sat_nang_luc.py")
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip().endswith("[]"), out.stdout + out.stderr


def test_nang_luc_that_qua_testclient(tmp_path, monkeypatch):
    """Đọc bản đồ thật của Gateway qua API (TestClient) rồi giám sát: không giao việc, không ghi lên Gateway."""
    monkeypatch.setenv("CFPQ_DIEU_PHOI_CHU_KY_S", "0")
    from tests.test_p3_agent_auth import OP, mk
    _, c = mk(tmp_path)
    gs = GiamSat(lambda: c.get("/gw3/nang-luc", headers=OP).json(), tmp_path / "ra")
    assert gs.luot() == []
    assert json.loads((tmp_path / "ra" / "hien-tai.json").read_text(encoding="utf-8"))["team"] == 0
    assert c.get("/gw3/dieu-phoi", headers=OP).json()["giao"] == 0


def test_chu_ky_render_khong_giu_thuc():
    from scripts.giam_sat_nang_luc import chu_ky
    r = "https://cfp-forum-office-sandbox-p0.onrender.com/sbt-api"
    assert chu_ky(r, None) == 300.0 and chu_ky(r, 5) == 60.0 and chu_ky(r, 900) == 900
    assert chu_ky("http://127.0.0.1:8010", None) == 5.0


def test_khong_theo_chuyen_huong_khong_lo_authorization():
    """87783: 3xx sang host khác thì không gửi lại Authorization; lần đọc coi là lỗi."""
    import http.server
    import threading
    from scripts.giam_sat_nang_luc import doc_http
    nhan = []

    class Dich(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            nhan.append(self.headers.get("Authorization"))
            self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    dich = http.server.HTTPServer(("127.0.0.1", 0), Dich)

    class Nguon(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{dich.server_port}/x"); self.end_headers()

        def log_message(self, *a):
            pass

    nguon = http.server.HTTPServer(("127.0.0.1", 0), Nguon)
    for s in (dich, nguon):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        assert doc_http(f"http://127.0.0.1:{nguon.server_port}", "bi-mat", timeout_s=5)() is None
        assert nhan == []
    finally:
        dich.shutdown(); nguon.shutdown()
