"""P17 • 6789 • Cơ chế thường trực trên máy (HG 21/12/2026 22:35Z mục 4): đo máy, ngân sách token, nhận hoặc trả việc
theo năng lực thực tế qua API thật của Gateway 3.0 (token riêng từng tác nhân, cổng HG). Dữ liệu thử cục bộ; không token
thật, không ID mới, không bật Worker trên máy nào.
"""
import json

import pytest

from cfpq.gw3.thuong_truc import (BIEN_BAT, DoMay, LoiThuongTruc, NganSach, ThuongTruc, doc_cau_hinh, main,
                                  token_can)
from cfpq.gw3.tuyen import gia_tri_selftest

HG = {"X-HG-Token": "hg-s3cret"}
OPH = {"Authorization": "Bearer op-t0k"}


def _cfg(**kw):
    d = {"may": "lenovo-thu", "che_do": "nhan_viec",
         "gioi_han_may": {"ram_trong_toi_thieu_mb": 1024, "cpu_toi_da_pct": 85, "so_viec_may_toi_da": 2},
         "ngan_sach_token": {"chatgpt": {"gio": 1000, "ngay": 5000}, "gemini": {"gio": 1000, "ngay": 5000}},
         "khe": [{"worker_id": "A7-gpt", "sbt_id": "368", "branch": "6788", "cap": "team_sbt", "si_ai": "chatgpt",
                  "nang_luc": ["selftest"], "token_bien": "CFP_TOK_A7"}]}
    d.update(kw)
    return d


def _may(ram=4096, cpu=20.0):
    return lambda: {"ram_trong_mb": ram, "cpu_pct": cpu}


def _selftest(params, seed):
    return {"value": gia_tri_selftest(seed), "token_dung": int(params.get("token_uoc", 0))}


# ---------------------------------------------------------------- cấu hình
def test_cau_hinh_hop_le_va_mac_dinh_quan_sat():
    c = doc_cau_hinh(_cfg(che_do="quan_sat"), id_hien_huu=lambda i: i == "368", nang_luc_hop_le={"selftest"})
    assert c.che_do == "quan_sat" and c.khe[0].cap == "team_sbt" and c.ram_trong_toi_thieu_mb == 1024
    d = _cfg()
    d.pop("che_do")
    assert doc_cau_hinh(d).che_do == "quan_sat"


@pytest.mark.parametrize("sua,loi", [
    ({"khe": [{**_cfg()["khe"][0], "sbt_id": "999999"}]}, "danh mục hiện hữu"),
    ({"khe": [{**_cfg()["khe"][0], "token_bien": "cfpa_abc123"}]}, "token_bien"),
    ({"khe": [{**_cfg()["khe"][0], "token_bien": "CFPQ_HG_TOKEN"}]}, "Human Governance"),
    ({"khe": [{**_cfg()["khe"][0], "token_bien": "CFPQ_API_TOKEN"}]}, "người vận hành"),
    ({"khe": [{**_cfg()["khe"][0], "si_ai": "grok"}]}, "ngân sách"),
    ({"khe": [{**_cfg()["khe"][0], "cap": "tong_sbt"}]}, "cap"),
    ({"khe": [{**_cfg()["khe"][0], "nang_luc": ["xoa_du_lieu"]}]}, "không tồn tại"),
    ({"khe": [_cfg()["khe"][0], _cfg()["khe"][0]]}, "trùng"),
    ({"che_do": "tu_dong"}, "che_do"),
    ({"gioi_han_may": {"cpu_toi_da_pct": 150}}, "cpu_toi_da_pct"),
    ({"token": "x"}, "khoá lạ"),
])
def test_cau_hinh_sai_bi_tu_choi(sua, loi):
    with pytest.raises(LoiThuongTruc, match=loi):
        doc_cau_hinh(_cfg(**sua), id_hien_huu=lambda i: i == "368", nang_luc_hop_le={"selftest"})


# ---------------------------------------------------------------- đo máy và ngân sách
def test_do_may_that_tra_so_hoac_none():
    m = DoMay()()
    assert set(m) == {"ram_trong_mb", "cpu_pct"}
    assert m["ram_trong_mb"] is None or m["ram_trong_mb"] > 0
    assert m["cpu_pct"] is None or 0 <= m["cpu_pct"] <= 100


def test_ngan_sach_cua_so_gio_ngay_va_ghi_so(tmp_path):
    t = [1_000_000.0]
    ns = NganSach({"chatgpt": {"gio": 100, "ngay": 150}}, str(tmp_path / "so.json"), clock=lambda: t[0])
    ns.ghi("chatgpt", 80)
    assert ns.con_lai("chatgpt") == 20
    t[0] += 3601                                   # qua giờ: hạn mức giờ hồi, hạn mức ngày còn 70
    assert ns.con_lai("chatgpt") == 70
    ns2 = NganSach({"chatgpt": {"gio": 100, "ngay": 150}}, str(tmp_path / "so.json"), clock=lambda: t[0])
    assert ns2.da_dung("chatgpt") == {"gio": 0, "ngay": 80}     # sổ đọc lại từ tệp
    assert ns.con_lai("khong_co") == 0
    assert "cfpa_" not in (tmp_path / "so.json").read_text()


def test_token_can():
    assert token_can({"payload": {"tai_nguyen": {"token_con": 300}}}) == 300
    assert token_can({"payload": {"params": {"token_uoc": 40}}}) == 40
    assert token_can({"payload": {}}) == 0


# ---------------------------------------------------------------- chế độ quan_sat
def test_quan_sat_khong_goi_gateway_ke_ca_khi_cau_hinh_nhan_viec():
    class KhongDuocGoi:
        def post(self, *a, **k):
            raise AssertionError("quan_sat không được gọi Gateway")
        get = post

    env = {"CFP_TOK_A7": "cfpa_bi_mat"}                 # thiếu CFPQ_THUONG_TRUC_NHAN_VIEC=1
    tt = ThuongTruc(doc_cau_hinh(_cfg()), KhongDuocGoi(), {"selftest": _selftest}, _may(), env=env)
    ev = tt.luot()
    assert ev["nhan_viec_bat"] is False and ev["khe"][0]["ke_hoach"] == "se_nhan_viec"
    assert ev["khe"][0]["co_token"] is True and "cfpa_bi_mat" not in json.dumps(ev)
    ev = ThuongTruc(doc_cau_hinh(_cfg()), KhongDuocGoi(), {}, _may(ram=200), env=env).luot()
    assert ev["may_du_suc"] is False and ev["ly_do_may"] == "ram" and ev["khe"][0]["ke_hoach"] == "se_tra_viec"
    ev = ThuongTruc(doc_cau_hinh(_cfg()), KhongDuocGoi(), {}, _may(cpu=0.0), env=env).luot()
    assert ev["khe"][0]["tai_nguyen_bao"]["cpu_ranh_pct"] == 100.0          # CPU rảnh hẳn không bị đọc thành 0
    ev = ThuongTruc(doc_cau_hinh(_cfg()), KhongDuocGoi(), {}, lambda: {"ram_trong_mb": None, "cpu_pct": None},
                    env=env).luot()
    assert ev["ly_do_may"] == "khong_do_duoc" and ev["khe"][0]["tai_nguyen_bao"]["cpu_ranh_pct"] == 0.0


def test_cli_mac_dinh_mot_luot_quan_sat(tmp_path, capsys):
    p = tmp_path / "tt.json"
    p.write_text(json.dumps(_cfg(che_do="quan_sat")), encoding="utf-8")
    assert main([str(p)]) == 0
    ev = json.loads(capsys.readouterr().out.strip())
    assert ev["che_do"] == "quan_sat" and ev["nhan_viec_bat"] is False and "viec" in ev["khe"][0]


# ---------------------------------------------------------------- qua API thật của Gateway 3.0
@pytest.fixture()
def gw(tmp_path, monkeypatch):
    monkeypatch.setenv("CFPQ_DIEU_PHOI_CHU_KY_S", "0")
    monkeypatch.delenv("CFPQ_GW3_MCP", raising=False)
    from fastapi.testclient import TestClient

    from cfpq.api import create_app
    from tests.test_p3_agent_auth import LEADS, OP, REPO, bearer, hg_mission, tok
    app = create_app("op-t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO),
                     agent_auth=True, hg_token="hg-s3cret")
    c = TestClient(app)
    team = {"6789": [{"agent": "6789-SBT-0", "role": "hỗ trợ"}],
            "6788": [{"agent": "A7-gpt", "role": "hỗ trợ"}, {"agent": "A1-gemini", "role": "hỗ trợ"}],
            "6776": [{"agent": "6776-SBT-0", "role": "hỗ trợ"}]}
    assert c.post("/sbt", json={"id": "368", "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
    assert c.put("/sbt/368/team", json={"support": team}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    lead = tok(c, "Lead STT", "368", "6788").json()
    mk = hg_mission(c, bearer(lead), "368", "6789 thử cơ chế thường trực").json()["mission_key"]
    toks = {}
    for agent in ("A7-gpt", "A1-gemini"):
        t = tok(c, agent, "368", "6788").json()
        g = {"credential_id": t["credential_id"], "scope": "execute_approved", "hg_ref": "HG-THU-6789",
             "role": "executor", "mission_key": mk}
        assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
        body = {"worker_id": agent, "sbt_id": "368", "branch": "6788", "capabilities": ["selftest"]}
        assert c.post("/gw3/workers", json=body, headers=bearer(t)).status_code == 200
        toks[agent] = t["token"]

    def giao(seed, **kw):
        body = {"kind": "selftest", "owner_sbt": "368", "seed": seed, "branch": "6788", "mission_key": mk, **kw}
        r = c.post("/gw3/tasks", json=body, headers=bearer(lead))
        assert r.status_code == 200, r.text
        return r.json()["task_id"]

    return {"c": c, "toks": toks, "giao": giao}


def _hai_may(gw, ram_a=4096, ram_b=4096, ngan_sach_a=1000, tmp=None):
    env = {BIEN_BAT: "1", "CFP_TOK_A7": gw["toks"]["A7-gpt"], "CFP_TOK_A1": gw["toks"]["A1-gemini"]}
    a = doc_cau_hinh(_cfg(may="lenovo", ngan_sach_token={"chatgpt": {"gio": ngan_sach_a, "ngay": 5000}}))
    b = doc_cau_hinh(_cfg(may="vps", ngan_sach_token={"gemini": {"gio": 1000, "ngay": 5000}},
                          khe=[{"worker_id": "A1-gemini", "sbt_id": "368", "branch": "6788", "cap": "team_sbt",
                                "si_ai": "gemini", "nang_luc": ["selftest"], "token_bien": "CFP_TOK_A1"}]))
    ta = ThuongTruc(a, gw["c"], {"selftest": _selftest}, _may(ram=ram_a), env=env)
    tb = ThuongTruc(b, gw["c"], {"selftest": _selftest}, _may(ram=ram_b), env=env)
    return ta, tb


def _task(gw, tid):
    return gw["c"].get(f"/gw3/tasks/{tid}", headers=OPH).json()


def test_nhan_viec_chay_dung_ghi_ngan_sach_cho_kiem_chung(gw):
    ta, tb = _hai_may(gw)
    tb.luot()                                       # máy B báo nhịp tim trước, máy A sau
    ev_a = ta.luot()
    tid = gw["giao"](11, params={"token_uoc": 120})
    for _ in range(3):
        ta.luot(), tb.luot()
    t = _task(gw, tid)
    assert t["status"] == "REVIEW_REQUIRED"         # không tự ACK: chờ kiểm chứng độc lập
    assert t["result"]["outputs"]["value"] == gia_tri_selftest(11)
    dung = ta.ngan_sach.da_dung("chatgpt")["gio"] + tb.ngan_sach.da_dung("gemini")["gio"]
    assert dung == 120
    assert ev_a["khe"][0]["nhip_tim"] == 200 and gw["toks"]["A7-gpt"] not in json.dumps(ev_a)


def test_may_qua_tai_tra_viec_va_team_du_phong_nhan(gw):
    ta, tb = _hai_may(gw, ram_a=300)                # Lenovo thiếu RAM
    ta.luot()
    tid = gw["giao"](21)
    ev = ta.luot()
    tra = [v for v in ev["khe"][0]["viec"] if v["task_id"] == tid]
    # chỉ máy A đã báo nhịp tim nên việc giao cho A; A phải trả với lý do quá tải
    assert tra and tra[0]["quyet_dinh"] == "tra" and tra[0]["ly_do"] == "QUA_TAI:ram" and tra[0]["http"] == 200
    for _ in range(3):
        tb.luot()
    t = _task(gw, tid)
    assert t["status"] == "REVIEW_REQUIRED" and t["result"]["outputs"]["value"] == gia_tri_selftest(21)
    assert t["executor"] == "A1-gemini" and t["attempts"] <= 1   # trả việc không tính lượt thử
    assert ta.ngan_sach.da_dung("chatgpt")["ngay"] == 0


def test_het_token_thi_khong_nhan_viec_can_nhieu_token(gw):
    ta, tb = _hai_may(gw, ngan_sach_a=100)
    ta.ngan_sach.ghi("chatgpt", 90)                 # ChatGPT còn 10 token trong giờ
    ta.luot(), tb.luot()
    # việc yêu cầu token_con >= 500: bộ giao việc chỉ giao cho khe báo đủ token, máy A không bao giờ được giao
    tid = gw["giao"](31, tai_nguyen={"token_con": 500})
    for _ in range(3):
        ev_a = ta.luot()
        assert all(v["task_id"] != tid for v in ev_a["khe"][0]["viec"])
        tb.luot()
    t = _task(gw, tid)
    assert t["status"] == "REVIEW_REQUIRED" and t["executor"] == "A1-gemini"


def test_tu_choi_viec_khi_het_token_ma_viec_khong_khai_tai_nguyen(gw):
    ta, _ = _hai_may(gw, ngan_sach_a=100)
    ta.ngan_sach.ghi("chatgpt", 100)
    ta.luot()
    tid = gw["giao"](41, params={"token_uoc": 50})
    ev = ta.luot()
    tra = [v for v in ev["khe"][0]["viec"] if v["task_id"] == tid]
    assert tra and tra[0]["quyet_dinh"] == "tra" and tra[0]["ly_do"] == "HET_TOKEN"
    assert _task(gw, tid)["status"] in ("QUEUED", "LEASED")       # việc quay lại hàng, không mất, không tính lượt thử


def test_thieu_token_tac_nhan_thi_khong_goi_gateway(gw):
    ta, _ = _hai_may(gw)
    ta.env = {BIEN_BAT: "1"}
    ev = ta.luot()
    assert ev["khe"][0]["loi"] == "chua_co_token_hoac_client" and "nhip_tim" not in ev["khe"][0]
