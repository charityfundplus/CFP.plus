"""P18 • 6789 • Gateway 3.0 và kho SBT đóng khi lỗi với cấu hình PostgreSQL sai (HG 21/12/2026 22:58Z).

Tái hiện của 6788 trên 3e9623c (mật khẩu giả): (1) chuỗi thiếu tiền tố postgresql:// (user:mk@host:5432, key=value) làm
Gateway mở SQLite; (2) tệp SQLite sinh ra mang mật khẩu trong tên; (3) bộ kiểm cấu hình chỉ báo lỗi khi có
CFPQ_REQUIRE_PG=1; (4) khoảng trắng đầu chuỗi hoặc scheme viết hoa làm dịch vụ lỗi thẳng thay vì báo cấu hình sai.
Các test dưới đây trượt trên 3e9623c và đạt sau bản sửa. Mật khẩu ở đây là giả.
"""
import os
import pathlib

import pytest

from cfpq import kho_ben_vung as kbv
from cfpq.core import ModelError
from cfpq.gw3.core import Gateway3, GatewayError
from cfpq.kho_url import phan_loai
from cfpq.sbt.store import make_engine

MK = "MkGia9x7Q"
SAI = [
    f"postgres.gmnsmggqvbwlgluvscfh:{MK}@aws-0-us-west-2.pooler.supabase.com:5432/postgres",   # thiếu tiền tố
    f"cfpq_gw3_app:{MK}@localhost:5432/postgres",
    f"//cfpq_gw3_app:{MK}@localhost:5432/postgres",
    f"host=localhost port=5432 user=cfpq_gw3_app password={MK} dbname=postgres",             # dạng key=value
    f"user=cfpq_gw3_app password={MK}",
    f" postgresql://cfpq_gw3_app:{MK}@localhost:5432/postgres",                               # khoảng trắng đầu
    f"postgresql://cfpq_gw3_app:{MK}@localhost:5432/postgres\n",                              # xuống dòng cuối
    f"\"postgresql://cfpq_gw3_app:{MK}@localhost:5432/postgres\"",                            # dán kèm dấu nháy
    f"POSTGRESQL://cfpq_gw3_app:{MK}@localhost:5432/postgres",                                # scheme hoa
    f"Postgres://cfpq_gw3_app:{MK}@localhost:5432/postgres",
    f"postgresql+psycopg2://cfpq_gw3_app:{MK}@localhost:5432/postgres",                       # driver khác
    f"sqlite:///cfpq_gw3_app:{MK}@localhost:5432/postgres",
    f"C:\\Users\\ai69\\{MK}@host:5432.db",
    "postgresql://",
]
DUNG = {
    ":memory:": "bo_nho", "sqlite://": "bo_nho", "sqlite:///:memory:": "bo_nho",
    "/var/data/gw3.sqlite": "sqlite", "gw3.db": "sqlite", "sqlite:///sbt.db": "sqlite",
    "C:\\Users\\ai69\\AppData\\Local\\CFP-HUB69\\backend-local\\gw3.db": "sqlite",
    "sqlite:///C:/Users/Diem Tran/gw3.db": "sqlite",
    "postgresql://u:p@h:5432/d?sslmode=require": "postgresql",
    "postgresql+psycopg://cfpq_sbt_app.ref:p%40x@aws-0-us-west-2.pooler.supabase.com:5432/postgres": "postgresql",
    "postgres://u@h/d": "postgresql",
}


@pytest.fixture()
def cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _khong_tep_mang_mat_khau(root: pathlib.Path):
    names = [str(p) for p in root.rglob("*")]
    assert not any(MK in n for n in names), names


@pytest.mark.parametrize("v", SAI)
def test_chuoi_sai_bi_phan_loai_khong_hop_le(v):
    assert phan_loai(v) == "khong_hop_le"


@pytest.mark.parametrize("v,loai", DUNG.items())
def test_chuoi_dung_giu_nguyen(v, loai):
    assert phan_loai(v) == loai


@pytest.mark.parametrize("v", SAI)
def test_gateway_dong_khi_loi_khong_mo_sqlite_khong_tao_tep(cwd, v):
    with pytest.raises(GatewayError) as e:
        Gateway3(v)
    assert MK not in str(e.value) and "không in ra" in str(e.value)
    assert list(cwd.iterdir()) == []                 # không tạo tệp nào, nhất là tệp mang mật khẩu trong tên
    _khong_tep_mang_mat_khau(cwd)


@pytest.mark.parametrize("v", SAI)
def test_kho_sbt_dong_khi_loi(cwd, v):
    with pytest.raises(ModelError) as e:
        make_engine(v)
    assert MK not in str(e.value)
    assert list(cwd.iterdir()) == []


def test_make_engine_khong_nhan_duong_dan_tran():
    with pytest.raises(ModelError):                  # kho SBT là URL SQLAlchemy: đường dẫn trần cũng là cấu hình sai
        make_engine("sbt.db")


@pytest.mark.parametrize("v", SAI)
@pytest.mark.parametrize("bien", ["CFPQ_GW3_DB", "CFPQ_SBT_DB"])
def test_danh_gia_bao_loi_khong_can_require_pg(v, bien):
    tt = kbv.danh_gia({bien: v})
    assert tt["loi_cau_hinh"] and tt["che_do_ben_vung"] is True and tt["nguon_chinh_thuc"] is False
    assert bien in tt["loi_cau_hinh"] and MK not in str(tt)
    assert tt["gw3" if bien == "CFPQ_GW3_DB" else "sbt"] == "khong_hop_le"


@pytest.mark.parametrize("v", SAI[:6] + SAI[8:10])
def test_dich_vu_tra_503_co_ly_do_khong_sap_khong_tao_tep(cwd, monkeypatch, v):
    from fastapi.testclient import TestClient

    from cfpq.api import asgi_from_env
    for k in ("CFPQ_REQUIRE_PG", "CFPQ_SBT_DB", "CFPQ_GW3_MIGRATE", "CFPQ_SBT_MIGRATE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CFPQ_API_TOKEN", "op-t0k")
    monkeypatch.setenv("CFPQ_GW3_DB", v)
    app = asgi_from_env()
    r = TestClient(app).get("/gw3/status", headers={"Authorization": "Bearer op-t0k"})
    assert r.status_code == 503
    body = r.json()
    assert "không in ra" in body["detail"] and body["kho"]["san_sang"] is False and body["kho"]["gw3"] == "khong_hop_le"
    assert MK not in r.text
    _khong_tep_mang_mat_khau(cwd)
    assert not [p for p in cwd.iterdir() if p.suffix not in (".db", ".sqlite")]


def test_gw3_status_bao_loai_kho_thuc_te(tmp_path):
    from fastapi.testclient import TestClient

    from cfpq.api import create_app
    from tests.test_p3_agent_auth import REPO
    app = create_app("op-t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO))
    s = TestClient(app).get("/gw3/status", headers={"Authorization": "Bearer op-t0k"}).json()
    assert s["kho_thuc_te"] == {"gw3": "sqlite", "sbt": "sqlite", "ben_vung": False}
    app = create_app("op-t0k", ":memory:", None, str(REPO))
    s = TestClient(app).get("/gw3/status", headers={"Authorization": "Bearer op-t0k"}).json()
    assert s["kho_thuc_te"] == {"gw3": "bo_nho", "sbt": None, "ben_vung": False}


def test_gateway_sqlite_url_dung_tep_dung_ten(cwd):
    g = Gateway3("sqlite:///gw3.db")
    g.status()
    assert (cwd / "gw3.db").is_file() and not (cwd / "sqlite:").exists()
    assert {n for n in os.listdir(cwd) if not n.endswith(("-wal", "-shm", "-journal"))} == {"gw3.db"}


# ---------------- 87783 góp ý 23:51Z: TLS kiểm chứng chỉ, pool nhỏ, CA Supabase trong kho ----------------
POOLER = "aws-0-us-west-2.pooler.supabase.com:5432/postgres"


@pytest.mark.parametrize("hau_to,loi", [
    ("", True), ("?sslmode=require", True), ("?sslmode=prefer", True), ("?sslmode=disable", True),
    ("?sslmode=verify-full&sslrootcert=config/supabase-prod-ca-2021.crt", False), ("?sslmode=verify-ca", False),
])
def test_che_do_ben_vung_doi_sslmode_kiem_chung_chi(hau_to, loi):
    env = {"CFPQ_GW3_DB": f"postgresql://cfpq_gw3_app.ref:{MK}@{POOLER}{hau_to}",
           "CFPQ_SBT_DB": f"postgresql+psycopg://cfpq_sbt_app.ref:{MK}@{POOLER}?sslmode=verify-full"}
    tt = kbv.danh_gia(env)
    assert bool(tt["loi_cau_hinh"]) is loi and MK not in str(tt)
    if loi:
        assert "CFPQ_GW3_DB" in tt["loi_cau_hinh"] and "verify-full" in tt["loi_cau_hinh"]
        assert tt["nguon_chinh_thuc"] is False


@pytest.mark.parametrize("url", ["postgresql://u@/d?host=/tmp/sock", "postgresql://u:p@localhost:5432/d",
                                 "postgresql://u:p@127.0.0.1:1/d", "postgresql+psycopg://u@/d?host=/var/run/postgresql"])
def test_ket_noi_cuc_bo_khong_can_tls(url):
    from cfpq.kho_url import loi_tls_pg
    assert loi_tls_pg(url) is None


def test_pool_sbt_qua_bien_moi_truong(monkeypatch):
    monkeypatch.setenv("CFPQ_SBT_POOL_SIZE", "2")
    monkeypatch.setenv("CFPQ_SBT_POOL_MAX_OVERFLOW", "1")
    eng = make_engine("postgresql+psycopg://u:p@127.0.0.1:1/d")
    assert eng.pool.size() == 2 and eng.pool._max_overflow == 1
    monkeypatch.setenv("CFPQ_SBT_POOL_SIZE", "50")
    with pytest.raises(ModelError, match="CFPQ_SBT_POOL_SIZE"):
        make_engine("postgresql+psycopg://u:p@127.0.0.1:1/d")


def test_ca_supabase_trong_kho_dung_sha256():
    import hashlib
    import ssl
    pem = (pathlib.Path(__file__).resolve().parents[1] / "config" / "supabase-prod-ca-2021.crt").read_text()
    assert hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest() == \
        "807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa"
