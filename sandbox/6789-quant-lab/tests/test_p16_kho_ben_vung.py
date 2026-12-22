"""Lô 16 (21/12/2026): kho bền vững, đóng khi lỗi — không dùng kho tạm làm nguồn nhiệm vụ chính thức.

Quyết định Human Governance 21/12/2026 05:25Z mục 2: "Kiểm chứng dữ liệu không mất khi Render khởi động lại. Không sử dụng
kho tạm làm nguồn nhiệm vụ chính thức." Khi Gateway 3.0 / kho SBT trỏ PostgreSQL: cấu hình lẫn hoặc kho không kết nối được
→ /sbt-api trả 503 có lý do, Diễn đàn vẫn chạy, không tạo tệp SQLite nào; kho trở lại → tự lên, dữ liệu còn nguyên.
Phần cần PostgreSQL thật: đặt CFPQ_TEST_PG_URL (tài khoản tạo được role và cơ sở dữ liệu).
"""
from __future__ import annotations

import os
import pathlib
import secrets

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from cfpq import kho_ben_vung as kbv

REPO = pathlib.Path(__file__).resolve().parents[3]
PG = os.getenv("CFPQ_TEST_PG_URL")
OP = {"Authorization": "Bearer op-t0k"}
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}
DEAD = "postgresql+psycopg://u:mat-khau-thu@127.0.0.1:1/khong_co?connect_timeout=1"
ENV_KEYS = ("CFPQ_GW3_DB", "CFPQ_SBT_DB", "CFPQ_REQUIRE_PG", "CFPQ_GW3_MIGRATE", "CFPQ_SBT_MIGRATE",
            "CFPQ_REPO_ROOT", "CFPQ_HG_TOKEN", "CFPQ_UPGRADE_DB", "CFPQ_KHO_THU_LAI_S")


@pytest.fixture
def env(monkeypatch, tmp_path):
    for k in ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CFPQ_API_TOKEN", "op-t0k")
    monkeypatch.setenv("CFPQ_REPO_ROOT", str(REPO))
    monkeypatch.chdir(tmp_path)                       # tệp SQLite lỡ tạo bằng đường tương đối sẽ hiện ở đây
    return monkeypatch


def _files(p: pathlib.Path) -> list[str]:
    return sorted(str(x.relative_to(p)) for x in p.rglob("*"))


# ---------------- đánh giá cấu hình (không kết nối) ----------------
def test_danh_gia_rules():
    assert kbv.danh_gia({})["che_do_ben_vung"] is False                         # chạy thử cục bộ: như trước
    assert kbv.danh_gia({"CFPQ_GW3_DB": "/d/gw3.db"})["nguon_chinh_thuc"] is False
    lan = kbv.danh_gia({"CFPQ_GW3_DB": "/d/gw3.db", "CFPQ_SBT_DB": "postgresql+psycopg://h/d?sslmode=verify-full"})
    assert lan["che_do_ben_vung"] and lan["loi_cau_hinh"] and lan["gw3"] == "sqlite"
    assert kbv.danh_gia({"CFPQ_REQUIRE_PG": "1", "CFPQ_SBT_DB": "sqlite:///s.db"})["loi_cau_hinh"]
    assert kbv.danh_gia({"CFPQ_REQUIRE_PG": "1"})["gw3"] == "bo_nho"
    ok = kbv.danh_gia({"CFPQ_GW3_DB": "postgresql://h/d?sslmode=verify-full", "CFPQ_SBT_DB": "postgresql+psycopg://h/d?sslmode=verify-full"})
    assert ok["nguon_chinh_thuc"] and ok["loi_cau_hinh"] is None
    assert "h/d" not in str(lan) and "postgresql://" not in str(lan)             # không lộ URL


def test_migrate_defaults_least_privilege_in_durable_mode():
    assert kbv.mac_dinh_migrate(None, True) is False
    assert kbv.mac_dinh_migrate(None, False) is None
    assert kbv.mac_dinh_migrate("1", True) is True and kbv.mac_dinh_migrate("0", False) is False


# ---------------- cấu hình lẫn: không rơi về kho tạm ----------------
def test_mixed_config_refuses_and_creates_no_temp_store(env, tmp_path):
    from cfpq.api import app_from_env, asgi_from_env
    env.setenv("CFPQ_GW3_DB", "gw3.sqlite")
    env.setenv("CFPQ_SBT_DB", DEAD)
    with pytest.raises(RuntimeError, match="Cả hai phải là PostgreSQL"):
        app_from_env()
    c = TestClient(asgi_from_env())
    for r in (c.get("/health"), c.get("/gw3/status", headers=OP), c.post("/gw3/tasks", json={}, headers=OP)):
        assert r.status_code == 503 and "kho tạm" in r.json()["detail"]
    assert _files(tmp_path) == []                                               # không tệp SQLite nào được tạo
    env.delenv("CFPQ_SBT_DB")
    env.setenv("CFPQ_REQUIRE_PG", "1")                                          # đòi bền vững mà chỉ có tệp → cũng 503
    assert TestClient(asgi_from_env()).get("/health").status_code == 503
    assert _files(tmp_path) == []


def test_unreachable_pg_gives_503_not_crash_and_no_secret(env, tmp_path):
    from cfpq.api import asgi_from_env
    env.setenv("CFPQ_GW3_DB", DEAD)
    env.setenv("CFPQ_SBT_DB", DEAD)
    app = asgi_from_env()                                                       # trước Lô 16: ném lỗi, sập cả Diễn đàn
    _cho_xong(app)
    assert not app.san_sang
    r = TestClient(app).get("/health")
    assert r.status_code == 503 and r.headers["retry-after"] == "15"
    body = r.text
    assert "mat-khau-thu" not in body and "127.0.0.1" not in body and "khong_co" not in body
    assert r.json()["kho"]["gw3"] == "postgresql" and r.json()["kho"]["san_sang"] is False
    assert _files(tmp_path) == []


def test_forum_stays_up_when_store_down(env, tmp_path):
    import importlib
    import sys
    env.setenv("CFP_SANDBOX_EPHEMERAL", "1")
    env.setenv("CFP_SANDBOX_DIR", str(tmp_path / "forum"))
    env.setenv("CFPQ_MOUNT", "1")
    env.setenv("CFPQ_GW3_DB", DEAD)
    env.setenv("CFPQ_SBT_DB", DEAD)
    sys.path.insert(0, str(REPO))
    try:
        sys.modules.pop("services.forum.asgi", None)
        mod = importlib.import_module("services.forum.asgi")
    except Exception as e:          # môi trường kiểm thử quant không có phụ thuộc Diễn đàn
        pytest.skip(f"không nạp được Diễn đàn: {type(e).__name__}")
    finally:
        sys.path.remove(str(REPO))
    c = TestClient(mod.app)
    assert c.get("/sbt-api/health").status_code == 503
    assert c.get("/api/health").status_code == 200                             # Diễn đàn vẫn trả lời
    sys.modules.pop("services.forum.asgi", None)


def _cho_xong(app, s: float = 15.0):
    import time
    end = time.monotonic() + s
    while app.dang_dung and time.monotonic() < end:
        time.sleep(0.02)
    assert not app.dang_dung


def _cho_200(c, path: str, s: float = 20.0, **kw):
    import time
    end = time.monotonic() + s
    while True:
        r = c.get(path, **kw)
        if r.status_code == 200 or time.monotonic() > end:
            return r
        time.sleep(0.05)


# ---------------- Lô 17: dựng nền, không chặn mở cổng (sự cố deploy 21/12/2026 05:53Z) ----------------
def test_durable_mode_builds_in_background_and_never_blocks_startup():
    import threading
    import time
    cho = threading.Event()
    inner = FastAPI()
    inner.get("/health")(lambda: {"ok": True})

    def factory():
        cho.wait(10)                    # mô phỏng pooler chậm / không trả lời
        return inner
    tt = kbv.danh_gia({"CFPQ_REQUIRE_PG": "1", "CFPQ_GW3_DB": "postgresql://h/d?sslmode=verify-full", "CFPQ_SBT_DB": "postgresql://h/d?sslmode=verify-full"})
    t0 = time.monotonic()
    app = kbv.KhoBenVungApp(factory, tt)
    assert time.monotonic() - t0 < 0.5 and app.dang_dung and not app.san_sang   # khởi tạo không chờ kho
    c = TestClient(app)
    t0 = time.monotonic()
    r = c.get("/health")
    assert time.monotonic() - t0 < 0.5 and r.status_code == 503                # yêu cầu cũng không chờ
    assert "Đang kết nối" in r.json()["detail"] and r.json()["kho"]["dang_khoi_dong"] is True
    cho.set()
    assert _cho_200(c, "/health").status_code == 200 and app.san_sang


def test_pg_connect_timeout_default_and_url_override(monkeypatch):
    import psycopg

    from cfpq.gw3 import core
    from cfpq.sbt.store import make_engine
    seen = []
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: seen.append(k) or (_ for _ in ()).throw(
        psycopg.OperationalError("x")))
    for url, want in (("postgresql://u@h/d", 10), ("postgresql://u@h/d?connect_timeout=3", None)):
        with pytest.raises(psycopg.OperationalError):
            core._DB(url, "cfpq_gw3")
        assert seen[-1].get("connect_timeout") == want
    monkeypatch.setenv("CFPQ_PG_CONNECT_TIMEOUT", "999")
    assert core.pg_connect_timeout() == 120
    eng = make_engine("postgresql+psycopg://u@h/d")
    assert eng.dialect.name == "postgresql"


# ---------------- tự lên lại khi kho trở lại ----------------
class _Clock:
    t = 0.0

    def __call__(self):
        return self.t


def test_recovers_after_retry_window_without_restart():
    import psycopg
    clock, calls = _Clock(), []
    inner = FastAPI()
    inner.get("/health")(lambda: {"ok": True})

    def factory():
        calls.append(1)
        if len(calls) < 3:
            raise psycopg.OperationalError("connection refused")
        return inner
    tt = kbv.danh_gia({"CFPQ_REQUIRE_PG": "1", "CFPQ_GW3_DB": "postgresql://h/d?sslmode=verify-full", "CFPQ_SBT_DB": "postgresql://h/d?sslmode=verify-full"})
    app = kbv.KhoBenVungApp(factory, tt, thu_lai_s=15, clock=clock, nen=False)
    c = TestClient(app)
    assert c.get("/health").status_code == 503 and len(calls) == 1             # chưa hết thời gian chờ: không thử lại
    clock.t = 16
    assert c.get("/health").status_code == 503 and len(calls) == 2
    assert c.get("/health").status_code == 503 and len(calls) == 2
    clock.t = 40
    assert c.get("/health").status_code == 200 and len(calls) == 3 and app.san_sang
    assert c.get("/health").status_code == 200 and len(calls) == 3


def test_non_durable_mode_keeps_old_behaviour():
    tt = kbv.danh_gia({})

    def boom():
        raise ValueError("lỗi lập trình")
    with pytest.raises(ValueError):
        kbv.KhoBenVungApp(boom, tt)
    tt2 = kbv.danh_gia({"CFPQ_REQUIRE_PG": "1", "CFPQ_GW3_DB": "postgresql://h/d?sslmode=verify-full", "CFPQ_SBT_DB": "postgresql://h/d?sslmode=verify-full"})
    with pytest.raises(ValueError):                                             # lỗi không phải của kho: không che bằng 503
        kbv.KhoBenVungApp(boom, tt2, nen=False)
    app = kbv.KhoBenVungApp(boom, tt2)                                          # nền: vẫn đóng 503, ghi rõ tên lỗi
    _cho_xong(app)
    r = TestClient(app).get("/health")
    assert r.status_code == 503 and r.json()["kho"]["loi_gan_nhat"] == "ValueError"


def test_lost_connection_mid_request_is_503(tmp_path):
    import psycopg
    from sqlalchemy.exc import OperationalError

    from cfpq.api import create_app
    app = create_app("op-t0k", str(tmp_path / "g.db"), f"sqlite:///{tmp_path / 's.db'}", str(REPO), agent_auth=True)
    c = TestClient(app)
    assert c.get("/health").json()["kho"] == {"gw3": "sqlite", "sbt": "sqlite", "ben_vung": False}
    for exc in (psycopg.OperationalError("server closed the connection"),
                OperationalError("SELECT 1", {}, Exception("gone"))):
        def _down(*a, _e=exc, **k):
            raise _e
        app.state.gw3.status = _down
        r = c.get("/gw3/status", headers=OP)
        assert r.status_code == 503 and "không chuyển sang kho tạm" in r.json()["detail"]


# ---------------- PostgreSQL thật: hai tài khoản quyền tối thiểu, khởi động lại, mất kho, kho trở lại ----------------
pg = pytest.mark.skipif(not PG, reason="cần CFPQ_TEST_PG_URL (tài khoản tạo được role và cơ sở dữ liệu)")


@pytest.fixture
def supa_like():
    """CSDL tạm riêng mô phỏng Supabase sau Lô 15: cfpq_gw3 + cfpq_sbt, hai tài khoản vận hành NOLOGIN như hiện trạng."""
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    from sqlalchemy.engine import make_url
    owner = PG if PG.startswith("postgresql+psycopg://") else PG.replace("postgresql://", "postgresql+psycopg://", 1)
    raw = owner.replace("postgresql+psycopg://", "postgresql://", 1)
    db = "t_kbv_" + secrets.token_hex(4)
    gw_role, sbt_role = "t_gw3_app_" + secrets.token_hex(3), "t_sbt_app_" + secrets.token_hex(3)
    pw = {gw_role: secrets.token_urlsafe(18), sbt_role: secrets.token_urlsafe(18)}
    with psycopg.connect(raw, autocommit=True) as c:
        try:
            c.execute(f"CREATE DATABASE {db}")
        except psycopg.errors.InsufficientPrivilege:
            pytest.skip("tài khoản kiểm thử không tạo được cơ sở dữ liệu")
        for r in (gw_role, sbt_role):
            c.execute(f"CREATE ROLE {r} NOLOGIN PASSWORD '{pw[r]}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
            c.execute(f"GRANT CONNECT ON DATABASE {db} TO {r}")
    owner_db = make_url(owner).set(database=db).render_as_string(hide_password=False)
    with psycopg.connect(owner_db.replace("postgresql+psycopg://", "postgresql://", 1), autocommit=True) as c:
        for r in (gw_role, sbt_role):
            c.execute(f"REVOKE CREATE ON SCHEMA public FROM {r}")

    def url(role):
        return make_url(owner_db).set(username=role, password=pw[role]).render_as_string(hide_password=False)
    yield owner_db, url(gw_role), url(sbt_role), gw_role, sbt_role, raw
    with psycopg.connect(raw, autocommit=True) as c:          # dọn tài nguyên tạm của chính bài này
        c.execute(f"DROP DATABASE IF EXISTS {db} WITH (FORCE)")
        for r in (gw_role, sbt_role):
            c.execute(f"DROP ROLE IF EXISTS {r}")
    assert conninfo_to_dict(raw)


@pg
def test_pg_render_restart_persistence_and_store_outage(env, tmp_path, supa_like):
    import psycopg

    from cfpq.api import asgi_from_env
    from cfpq.gw3 import KINDS, core
    from cfpq.sbt.migrate_pg import migrate_sbt_pg
    owner_db, gw_url, sbt_url, gw_role, sbt_role, raw = supa_like
    core.migrate_pg(owner_db.replace("postgresql+psycopg://", "postgresql://", 1), "cfpq_gw3", gw_role)
    migrate_sbt_pg(owner_db, "cfpq_sbt", sbt_role)
    env.setenv("CFPQ_GW3_DB", gw_url.replace("postgresql+psycopg://", "postgresql://", 1))
    env.setenv("CFPQ_SBT_DB", sbt_url)
    env.setenv("CFPQ_REQUIRE_PG", "1")
    env.setenv("CFPQ_KHO_THU_LAI_S", "0")
    # Lô 24 (HG 22/12 02:59Z): kho bền chỉ nạp danh mục Registry 9397, và chỉ khi Human Governance duyệt (biến này)
    env.setenv("CFPQ_NAP_DANH_MUC", "1")
    env.delenv("CFPQ_DANH_MUC_ID", raising=False)

    # 1. Hiện trạng Supabase sau Lô 15: hai tài khoản NOLOGIN → 503, không tạo kho tạm, Diễn đàn không sập
    a0 = asgi_from_env()
    assert TestClient(a0).get("/health").status_code == 503 and _files(tmp_path) == []

    # 2. Human Governance bật LOGIN (mật khẩu do HG đặt; ở đây là mật khẩu tạm của bài kiểm) → tự lên, không khởi động lại
    with psycopg.connect(raw, autocommit=True) as c:
        for r in (gw_role, sbt_role):
            c.execute(f"ALTER ROLE {r} LOGIN")
    c1 = TestClient(a0)
    h = _cho_200(c1, "/health")
    assert h.status_code == 200, h.text
    assert h.json()["kho"] == {"gw3": "postgresql", "sbt": "postgresql", "ben_vung": True}
    # 368 chỉ có trong kho mã, không có trong Registry 9397 → kho bền từ chối, không ghi
    assert c1.post("/sbt", json={"id": "368", "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 409
    assert c1.post("/sbt", json={"id": "6873", "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
    tok = c1.post("/auth/agents", json={"agent": "Lead SLT", "sbt_id": "6873", "branch": "6789",
                                        "scopes": ["propose"]}, headers=OP)
    assert tok.status_code == 201, tok.text
    kind = sorted(KINDS)[0]
    t = c1.post("/gw3/tasks", json={"kind": kind, "owner_sbt": "6873", "seed": 16, "params": {}},
                headers={"Authorization": f"Bearer {tok.json()['token']}"})
    assert t.status_code in (200, 201), t.text
    task_id = t.json()["task_id"]
    st1 = c1.get("/gw3/status", headers=OP).json()

    # 3. "Render khởi động lại": tiến trình mới, cùng biến môi trường → nhiệm vụ, SBT, token còn nguyên
    c2 = TestClient(asgi_from_env())
    assert _cho_200(c2, "/gw3/status", headers=OP).status_code == 200
    st2 = c2.get("/gw3/status", headers=OP).json()
    assert st1["counts"]["QUEUED"] == 1 and st2["counts"] == st1["counts"] and st2["audit"] == st1["audit"]
    assert c2.get(f"/gw3/tasks/{task_id}", headers=OP).json()["task_id"] == task_id
    assert c2.get("/sbt/6873", headers=OP).status_code == 200
    assert c2.get("/sbt/audit/verify", headers=OP).json()["ok"]
    assert _files(tmp_path) == []                                               # suốt quá trình: không tệp kho tạm nào

    # 4. Kho mất giữa chừng (thu hồi đăng nhập + cắt phiên) → 503, không 500, không ghi nơi khác
    with psycopg.connect(raw, autocommit=True) as c:
        c.execute(f"ALTER ROLE {gw_role} NOLOGIN")
        c.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = %s", (gw_role,))
    r = c2.get("/gw3/status", headers=OP)
    assert r.status_code == 503, r.text
    assert _files(tmp_path) == []
    # Lô 21 (HG 21/12 23:15Z): việc mới gửi lúc mất kho cũng bị từ chối, không rơi về SQLite, không ghi nơi khác
    t_mat = c2.post("/gw3/tasks", json={"kind": kind, "owner_sbt": "6873", "seed": 17, "params": {}},
                    headers={"Authorization": f"Bearer {tok.json()['token']}"})
    assert t_mat.status_code == 503, t_mat.text
    assert _files(tmp_path) == []

    # 5. Kho trở lại → phục vụ lại, dữ liệu không mất, việc gửi lúc mất kho không xuất hiện ở đâu
    with psycopg.connect(raw, autocommit=True) as c:
        c.execute(f"ALTER ROLE {gw_role} LOGIN")
    assert c2.get(f"/gw3/tasks/{task_id}", headers=OP).status_code == 200
    st3 = c2.get("/gw3/status", headers=OP).json()
    assert st3["counts"] == st2["counts"]
    assert st3["kho_thuc_te"] == {"gw3": "postgresql", "sbt": "postgresql", "ben_vung": True}
    assert _files(tmp_path) == []
