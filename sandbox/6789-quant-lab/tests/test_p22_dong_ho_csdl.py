"""Lô 25 (HG 22/12/2026 22:45Z mục 4): Local và Cloud dùng chung một kho; lease tính theo giờ máy chủ CSDL, không theo
đồng hồ từng máy. Hai Gateway cùng kho, hai bộ giao việc chạy đồng thời: không giao trùng. Chỉ mã + test, chưa đổi kết nối.
Phần PostgreSQL chạy khi đặt CFPQ_TEST_PG_URL (Postgres cục bộ)."""
import os
import threading
import time
import uuid

import pytest

from cfpq.gw3 import KINDS
from cfpq.gw3.core import DongHoCsdl, Gateway3, GatewayError, dong_ho_lam_moi_s

PG = os.getenv("CFPQ_TEST_PG_URL")
pg = pytest.mark.skipif(not PG, reason="cần CFPQ_TEST_PG_URL (Postgres cục bộ)")
KIND = sorted(KINDS)[0]


class _DbGia:
    """CSDL giả: giờ máy chủ = giờ thật + lech; có thể làm hỏng sau n lần."""
    def __init__(self, lech=0.0, hong_sau=None):
        self.lech, self.hong_sau, self.n = lech, hong_sau, 0

    def execute(self, sql, params=()):
        self.n += 1
        if self.hong_sau is not None and self.n > self.hong_sau:
            raise ConnectionError("mat ket noi")
        v = time.time() + self.lech

        class R:
            def fetchone(_s):
                return (v,)
        return R()


def test_dong_ho_theo_csdl_khu_lech_may():
    for lech_may in (-900.0, 0.0, 600.0):
        db = _DbGia(lech=0.0)
        d = DongHoCsdl(db, 30, may=lambda: time.time() + lech_may)
        assert db.n == 0                                    # khởi tạo không phát lệnh nào
        assert abs(d() - time.time()) < 0.5                 # máy lệch bao nhiêu thì giờ vẫn theo CSDL
        assert abs(d.lech_s + lech_may) < 0.5


def test_dong_ho_do_lai_dinh_ky_va_giu_lech_khi_mat_ket_noi():
    t = [0.0]
    db = _DbGia(lech=120.0, hong_sau=2)
    d = DongHoCsdl(db, 10, mono=lambda: t[0])
    d()
    assert d.so_lan_do == 1 and abs(d.lech_s - 120) < 0.5
    t[0] = 5.0; d()
    assert d.so_lan_do == 1                                  # chưa tới hạn đo lại
    t[0] = 11.0; d()
    assert d.so_lan_do == 2
    t[0] = 22.0; v = d()
    assert d.loi == "ConnectionError" and abs(v - (time.time() + 120)) < 0.5   # giữ độ lệch cũ, không đổi giờ đột ngột
    assert "mat ket noi" not in str(d.trang_thai())


def test_chua_do_duoc_lan_nao_thi_dung_gio_may_va_bao_loi():
    d = DongHoCsdl(_DbGia(lech=500.0, hong_sau=0), 30)
    assert abs(d() - time.time()) < 0.5 and d.trang_thai()["so_lan_do"] == 0 and d.loi == "ConnectionError"


def test_bien_lam_moi():
    assert dong_ho_lam_moi_s({}) == 30.0
    with pytest.raises(GatewayError):
        dong_ho_lam_moi_s({"CFPQ_GW3_DONG_HO_LAM_MOI_S": "x"})
    with pytest.raises(GatewayError):
        DongHoCsdl(_DbGia(), 0.5)


def test_sqlite_van_dung_dong_ho_may():
    g = Gateway3(":memory:")
    assert g.status()["dong_ho"] == {"nguon": "may"}
    g2 = Gateway3(":memory:", clock=lambda: 42.0)
    assert g2.clock() == 42.0


def _drop(s):
    import psycopg
    with psycopg.connect(PG.replace("postgresql+psycopg://", "postgresql://"), autocommit=True) as c:
        c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")


@pytest.fixture
def schema():
    s = "t_" + uuid.uuid4().hex[:12]
    yield s
    _drop(s)


@pg
def test_pg_mac_dinh_dung_gio_csdl(schema):
    g = Gateway3(PG, pg_schema=schema)
    g.clock()
    st = g.status()["dong_ho"]
    assert st["nguon"] == "csdl" and abs(st["lech_s"]) < 2 and st["loi"] is None


@pg
def test_pg_hai_may_lech_gio_khong_thu_hoi_lease_som(schema):
    """Local giữ lease 300 s. Cloud (máy nhanh 900 s) thu hồi: theo giờ CSDL thì không thu hồi; cách cũ (giờ máy) thì có."""
    local = Gateway3(PG, pg_schema=schema)
    cloud = Gateway3(PG, pg_schema=schema)
    cloud.clock = DongHoCsdl(cloud.db, 30, may=lambda: time.time() + 900)
    local.register_worker("wL", "6789", "6789", [KIND])
    tid = local.submit(KIND, "6789", {"seed": 1})["task_id"]
    lease = local.claim("wL")
    assert lease["task_id"] == tid
    assert cloud.reap_expired() == 0 and cloud.task(tid)["status"] == "LEASED"
    cu = Gateway3(PG, pg_schema=schema, clock=lambda: time.time() + 900)     # hành vi trước Lô 25
    assert cu.reap_expired() == 1 and cu.task(tid)["status"] == "QUEUED"      # thu hồi sớm → nguy cơ chạy trùng


@pg
def test_pg_hai_gateway_hai_bo_giao_viec_khong_giao_trung(schema):
    from cfpq.gw3.dispatch import Dispatcher
    a = Gateway3(PG, pg_schema=schema)
    b = Gateway3(PG, pg_schema=schema)
    da, db_ = Dispatcher(a, hb_ttl_s=60, accept_s=30), Dispatcher(b, hb_ttl_s=60, accept_s=30)
    for i, (gw, d) in enumerate(((a, da), (a, da), (b, db_), (b, db_))):
        gw.register_worker(f"w{i}", "6789", "6789", [KIND], max_leases=16)
    for i, (gw, d) in enumerate(((a, da), (a, da), (b, db_), (b, db_))):
        d.heartbeat(f"w{i}", {"ram_mb": 4096})
    for k in range(40):
        (a if k % 2 else b).submit(KIND, "6789", {"seed": k})
    loi = []

    def chay(d):
        try:
            for _ in range(5):
                d.tick()
        except Exception as e:          # pragma: no cover
            loi.append(e)
    ts = [threading.Thread(target=chay, args=(d,)) for d in (da, db_, da, db_)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not loi
    pa, pb = set(da._pending), set(db_._pending)
    assert not pa & pb                                       # không việc nào được hai bộ giao việc cùng giao
    leased = [t for t in a.list_tasks(limit=100) if t["status"] == "LEASED"]
    assert len(leased) == len(pa | pb) == 40
    assert a.verify_audit()["ok"] and b.verify_audit()["ok"]


# ---------------- phân bổ kết nối (connlimit 5 mỗi role vận hành) ----------------
def test_tuyen_va_ten_ket_noi():
    from cfpq.gw3.core import TUYEN, ten_ket_noi, tuyen_ket_noi
    assert tuyen_ket_noi({}) == "chua_dat" and ten_ket_noi("gw3", {"CFPQ_TUYEN": "giam_sat"}) == "cfpq-giam-sat-gw3"
    with pytest.raises(GatewayError):
        tuyen_ket_noi({"CFPQ_TUYEN": "lenovo"})
    # cfpq_sbt_app: Cloud 2 + Local 2 + một tiến trình giám sát hoặc sao lưu 1 = 5; cfpq_gw3_app: 1 mỗi tiến trình
    tong = sum(sum(TUYEN[t]) for t in ("cloud", "local")) + max(sum(TUYEN[t]) for t in ("giam_sat", "sao_luu"))
    assert tong == 5


def test_tuyen_sai_la_loi_cau_hinh():
    from cfpq import kho_ben_vung as kbv
    u = "postgresql://h/d?sslmode=verify-full"
    tt = kbv.danh_gia({"CFPQ_GW3_DB": u, "CFPQ_SBT_DB": u, "CFPQ_TUYEN": "x"})
    assert tt["loi_cau_hinh"] and tt["nguon_chinh_thuc"] is False and tt["tuyen"] is None
    assert kbv.danh_gia({"CFPQ_GW3_DB": u, "CFPQ_SBT_DB": u, "CFPQ_TUYEN": "cloud"})["tuyen"] == "cloud"


@pg
def test_pg_ten_ket_noi_va_pool_theo_tuyen(schema, monkeypatch):
    import psycopg
    from cfpq.sbt.store import make_engine
    monkeypatch.setenv("CFPQ_TUYEN", "local")
    for k in ("CFPQ_SBT_POOL_SIZE", "CFPQ_SBT_POOL_MAX_OVERFLOW"):
        monkeypatch.delenv(k, raising=False)
    g = Gateway3(PG, pg_schema=schema)
    assert g.status()["ket_noi"] == {"tuyen": "local", "gw3_so_ket_noi": 1}
    eng = make_engine(PG)
    assert eng.pool.size() == 1 and eng.pool._max_overflow == 1               # 2 kết nối tối đa cho tuyến Local
    with eng.connect():
        pass
    with psycopg.connect(PG.replace("postgresql+psycopg://", "postgresql://"), autocommit=True) as c:
        ten = {r[0] for r in c.execute("SELECT application_name FROM pg_stat_activity WHERE application_name LIKE 'cfpq-%'")}
    assert {"cfpq-local-gw3", "cfpq-local-sbt"} <= ten
    eng.dispose()
