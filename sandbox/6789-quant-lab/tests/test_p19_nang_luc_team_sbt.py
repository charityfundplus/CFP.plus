"""P19 • 6788 • Bản đồ năng lực nhận việc của các Team SBT (HG 21/12/2026 23:48Z). Chỉ đọc, không giao việc."""
from cfpq.gw3.core import Gateway3
from cfpq.gw3.dispatch import Dispatcher
from cfpq.gw3.nang_luc import ban_do


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _dung():
    c = Clock()
    gw = Gateway3(":memory:", clock=c, lease_s=60.0, backoff_s=2.0)
    return c, gw, Dispatcher(gw, hb_ttl_s=15.0, accept_s=5.0)


def _audit(gw):
    return gw.db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]


def test_team_nhan_duoc_va_ly_do_khi_khong():
    c, gw, d = _dung()
    gw.register_worker("368-a", "368", "6788", ["selftest"])
    gw.register_worker("3680-a", "3680", "6788", ["selftest", "kelly"], max_leases=2)
    gw.register_worker("6776-a", "6776", "6776", ["selftest"])            # chỉ kéo, không nhịp tim đẩy
    c.t += 20
    d.heartbeat("3680-a")
    d.heartbeat("368-a")
    c.t += 16                                                              # 368-a và 3680-a quá 15 giây
    d.heartbeat("3680-a")
    b = ban_do(d)
    t = {x["sbt_id"]: x for x in b["team"]}
    assert t["3680"]["nhan_viec_duoc"] and t["3680"]["nang_luc"] == ["kelly", "selftest"]
    assert not t["368"]["nhan_viec_duoc"]
    assert t["368"]["nhanh"]["6788"][0]["ly_do"] == ["mat_lien_lac"]
    assert t["6776"]["nhanh"]["6776"][0]["ly_do"] == ["mat_lien_lac", "chua_nhan_day"]
    assert t["368"]["nhanh_thieu"] == ["6776", "6789"]
    assert b["theo_kind"] == {"kelly": ["3680"], "selftest": ["3680"]}
    assert b["tong"]["team"] == 3 and b["tong"]["team_nhan_viec_duoc"] == 1


def test_viec_cho_chi_ra_nguoi_nhan_va_tang_khong_giao():
    c, gw, d = _dung()
    gw.register_worker("w9", "9", "6789", ["selftest"], max_leases=1)
    d.heartbeat("w9")
    gw.register_worker("w368", "368", "6789", ["selftest"])
    d.heartbeat("w368")
    # việc kelly: không ai có năng lực → nằm chờ; bản đồ nói rõ vì sao
    k = gw.submit("kelly", "368", {"seed": 1})
    # việc selftest nộp thẳng vào Gateway (không tick): bản đồ cho biết chủ nhà 368 nhận được, chưa giao
    s = gw.submit("selftest", "368", {"seed": 2})
    truoc = (_audit(gw), d.metrics["giao"])
    b = ban_do(d)
    v = {x["task_id"]: x for x in b["viec_cho"]}
    assert v[k["task_id"]]["so_nguoi_nhan_duoc"] == 0
    assert v[k["task_id"]]["truot_dieu_kien"]["nang_luc"] == 2 and v[k["task_id"]]["truot_dieu_kien"]["ket_noi"] == 0
    assert v[s["task_id"]]["nguoi_nhan_duoc"][0] == {"worker_id": "w368", "sbt_id": "368", "tang": "chu_nha"}
    assert v[s["task_id"]]["nguoi_nhan_duoc"][1]["tang"] == "du_phong"
    assert v[s["task_id"]]["chu_nha_nhan_duoc"] is True
    assert b["tong"]["viec_khong_ai_nhan"] == 1
    # chỉ đọc: không giao, không ghi kiểm toán, việc vẫn QUEUED
    assert (_audit(gw), d.metrics["giao"]) == truoc
    assert gw.task(s["task_id"])["status"] == "QUEUED"
    assert "payload" not in str(b["viec_cho"]) and "seed" not in str(b["viec_cho"])


def test_tac_nhan_bi_loai_va_gioi_han_nhiem_vu():
    c, gw, d = _dung()
    gw.register_worker("m1", "368", "6789", ["selftest"])
    d.heartbeat("m1", missions={"M-1"})
    free = gw.submit("selftest", "368", {"seed": 1})                      # không gắn nhiệm vụ
    b = ban_do(d)
    w = b["team"][0]["nhanh"]["6789"][0]
    assert w["gioi_han_nhiem_vu"] == 1 and w["nhan_viec_duoc"]
    v = b["viec_cho"][0]
    assert v["task_id"] == free["task_id"] and v["so_nguoi_nhan_duoc"] == 0 and v["truot_dieu_kien"]["quyen"] == 1


def test_http_nang_luc_chi_doc_va_can_quyen(tmp_path, monkeypatch):
    monkeypatch.setenv("CFPQ_DIEU_PHOI_CHU_KY_S", "0")
    from tests.test_p3_agent_auth import OP, mk
    _, c = mk(tmp_path)
    assert c.get("/gw3/nang-luc").status_code == 401
    r = c.get("/gw3/nang-luc", headers=OP)
    assert r.status_code == 200 and r.json()["chi_doc"] is True and r.json()["tong"]["team"] == 0
