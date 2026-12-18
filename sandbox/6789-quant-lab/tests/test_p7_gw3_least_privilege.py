"""ADDENDUM 01 (87783, 18/12/2026) • Gateway 3.0 với tài khoản CSDL riêng, quyền tối thiểu.

Lỗi gốc: mỗi lần kết nối/kết nối lại Gateway chạy CREATE SCHEMA + CREATE TABLE/INDEX, kiểm cột fence qua
information_schema (lọc theo quyền) rồi có thể ALTER TABLE → tài khoản không có quyền DDL không khởi động được.
Sửa: khởi động chỉ đọc pg_catalog; DDL chỉ qua migration owner; quyền vận hành tối thiểu, không mở rộng.

Phần 1 chạy ở mọi nơi (PostgreSQL giả lập ở tầng driver: mọi DDL của tài khoản hạn chế đều bị từ chối như PostgreSQL).
Phần 2 cần PostgreSQL thật: đặt CFPQ_TEST_PG_URL (tài khoản tạo được role) — chạy đúng hai tài khoản owner / vận hành.
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess
import sys
import pathlib

import pytest

import cfpq.gw3.core as core
from cfpq.gw3.core import RUNTIME_GRANTS, Gateway3, GatewayError, runtime_grant_sql

ROOT = pathlib.Path(__file__).resolve().parents[1]
PG = os.getenv("CFPQ_TEST_PG_URL")
_DDL = re.compile(r"^\s*(CREATE|ALTER|DROP|GRANT|REVOKE|TRUNCATE|COMMENT)\b", re.I)


# ---------------- Phần 1: driver giả lập PostgreSQL (không cần máy chủ) ----------------
class _InsufficientPrivilege(Exception):
    pass


class _Cur:
    def __init__(self, rows):
        self._rows = rows
        self.description = [type("C", (), {"name": "x"})()] if rows is not None else None

    def fetchall(self):
        return [tuple(r) for r in (self._rows or [])]


class _FakeConn:
    """Trả lời truy vấn pg_catalog theo trạng thái lược đồ; tài khoản hạn chế bị từ chối mọi DDL."""

    def __init__(self, state: dict, restricted: bool, log: list):
        self.state, self.restricted, self.log = state, restricted, log
        self.closed = self.broken = False

    def execute(self, sql, params=None):
        self.log.append(sql)
        if _DDL.match(sql):
            if self.restricted:
                raise _InsufficientPrivilege(f"permission denied: {sql[:40]}")
            self.state.update(schema=True, fence=True, tables={t: True for t in core.TABLES})
            return _Cur(None)
        if "to_regnamespace" in sql:
            return _Cur([[self.state["schema"]]])
        if "to_regclass" in sql and "pg_attribute" not in sql:
            t = params[0].split(".")[1]
            return _Cur([[self.state["tables"].get(t, False)]])
        if "pg_attribute" in sql:
            return _Cur([[1 if self.state["fence"] else 0]])
        return _Cur(None)            # SET search_path, advisory lock …

    def transaction(self):
        class _T:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False
        return _T()

    def close(self):
        self.closed = True


@pytest.fixture
def fake_pg(monkeypatch):
    def make(state: dict, restricted: bool):
        log: list = []
        fake = type("P", (), {})()
        fake.connect = lambda *a, **k: _FakeConn(state, restricted, log)
        fake.errors = type("E", (), {"InsufficientPrivilege": _InsufficientPrivilege})
        fake.IntegrityError = core.psycopg.IntegrityError if core.psycopg else Exception
        monkeypatch.setattr(core, "psycopg", fake)
        return log
    return make


COMPLETE = {"schema": True, "fence": True, "tables": {t: True for t in core.TABLES}}
URL = "postgresql://cfpq_gw3_app@db.example.invalid:5432/sandbox"


def test_restricted_role_starts_without_any_ddl(fake_pg):
    log = fake_pg(dict(COMPLETE, tables=dict(COMPLETE["tables"])), restricted=True)
    gw = Gateway3(URL, migrate=False)
    assert gw.backend == "postgresql"
    assert not [q for q in log if _DDL.match(q)]                         # không một lệnh DDL nào
    gw.db.conn.broken = True
    gw.db._ensure()                                                       # kết nối lại: vẫn không DDL
    assert not [q for q in log if _DDL.match(q)]
    assert "db.example.invalid" in gw.path and "cfpq_gw3_app" not in gw.path


def test_default_mode_also_skips_ddl_when_schema_complete(fake_pg):
    log = fake_pg(dict(COMPLETE, tables=dict(COMPLETE["tables"])), restricted=True)
    Gateway3(URL)                                                         # migrate=None mặc định
    assert not [q for q in log if _DDL.match(q)]


def test_missing_schema_with_migrate_false_gives_clear_error(fake_pg):
    fake_pg({"schema": False, "fence": False, "tables": {}}, restricted=True)
    with pytest.raises(GatewayError, match="migration bằng tài khoản owner"):
        Gateway3(URL, migrate=False)


def test_missing_fence_column_is_detected_via_pg_catalog(fake_pg):
    log = fake_pg(dict(COMPLETE, fence=False, tables=dict(COMPLETE["tables"])), restricted=True)
    with pytest.raises(GatewayError, match="không có quyền DDL"):
        Gateway3(URL)                                                     # thử migrate → bị từ chối → báo rõ
    assert not any("information_schema" in q for q in log)


def test_owner_migrates_when_needed(fake_pg):
    state = {"schema": False, "fence": False, "tables": {}}
    log = fake_pg(state, restricted=False)
    Gateway3(URL)
    assert state["schema"] and state["fence"] and any(q.startswith("CREATE SCHEMA") for q in log)


def test_runtime_grants_are_minimal_and_append_only():
    g = runtime_grant_sql("cfpq_gw3", "cfpq_gw3_app")
    blob = " ".join(g)
    assert "DELETE" not in blob and "TRUNCATE" not in blob and "ALL" not in blob and "CREATE" not in blob
    assert RUNTIME_GRANTS["audit"] == ("SELECT", "INSERT") and RUNTIME_GRANTS["reviews"] == ("SELECT", "INSERT")
    assert g[-1] == "GRANT USAGE ON SEQUENCE cfpq_gw3.audit_seq_seq TO cfpq_gw3_app"
    for bad in ("x; DROP TABLE tasks", "Role", "a-b"):
        with pytest.raises(GatewayError):
            runtime_grant_sql("cfpq_gw3", bad)


def test_runtime_grants_cover_every_statement_gateway_issues():
    """Đối chiếu tĩnh: mọi INSERT/UPDATE/DELETE trong core.py nằm trong quyền vận hành."""
    src = (ROOT / "cfpq" / "gw3" / "core.py").read_text(encoding="utf-8")
    need: dict[str, set] = {}
    for q in re.findall(r'"((?:INSERT INTO|UPDATE|DELETE FROM)\s+[a-z_]+)', src):
        verb, table = q.split()[0], q.split()[-1]
        need.setdefault(table, set()).add({"INSERT": "INSERT", "UPDATE": "UPDATE", "DELETE": "DELETE"}[verb])
    for t, verbs in need.items():
        assert t in RUNTIME_GRANTS and verbs <= set(RUNTIME_GRANTS[t]), (t, verbs)
    assert "ON CONFLICT(worker_id) DO UPDATE" in src and "UPDATE" in RUNTIME_GRANTS["workers"]


def test_migrate_script_prints_grants_without_connecting():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "migrate_gw3_pg.py"), "--print-grants",
                        "--runtime-role", "cfpq_gw3_app"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "GRANT SELECT, INSERT ON cfpq_gw3.audit TO cfpq_gw3_app" in r.stdout
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "migrate_gw3_pg.py")], capture_output=True, text=True,
                       timeout=60, env={k: v for k, v in os.environ.items() if k != "CFPQ_GW3_OWNER_URL"})
    assert r.returncode == 2


# ---------------- Phần 2: PostgreSQL thật, hai tài khoản ----------------
pg = pytest.mark.skipif(not PG, reason="cần CFPQ_TEST_PG_URL (Postgres cục bộ, tài khoản tạo được role)")


@pytest.fixture
def two_roles():
    import psycopg
    import psycopg.sql
    from psycopg.conninfo import conninfo_to_dict
    owner_url = PG.replace("postgresql+psycopg://", "postgresql://", 1)
    schema = "t_lp_" + secrets.token_hex(4)
    role, pw = "t_gw3_app_" + secrets.token_hex(3), secrets.token_urlsafe(18)
    with psycopg.connect(owner_url, autocommit=True) as c:
        # CREATE ROLE là lệnh tiện ích, máy chủ không nhận tham số ràng buộc ($1): đặt mật khẩu bằng chuỗi literal
        # do psycopg trích dẫn phía máy khách (sql.Literal), cùng role và cùng thuộc tính như trước.
        c.execute(psycopg.sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE")
                  .format(psycopg.sql.Identifier(role), psycopg.sql.Literal(pw)))
        dbname = conninfo_to_dict(owner_url).get("dbname")
        c.execute(f"GRANT CONNECT ON DATABASE {dbname} TO {role}")
        c.execute(f"REVOKE CREATE ON SCHEMA public FROM {role}")
    # Gateway3 nhận URL postgresql:// (is_pg_url); make_conninfo trả dạng "host=… user=…" nên bị coi là tệp SQLite.
    # Dựng URL theo đúng tên role vận hành, không phải tài khoản owner (cùng cách sửa T15 của Diễn đàn).
    from sqlalchemy.engine import make_url
    u = make_url(owner_url).set(username=role, password=pw)
    assert u.username == role and u.username != make_url(owner_url).username
    app_url = u.render_as_string(hide_password=False)
    with psycopg.connect(app_url) as c:
        assert c.execute("select current_user").fetchone()[0] == role
    yield owner_url, app_url, schema, role
    with psycopg.connect(owner_url, autocommit=True) as c:      # dọn tài nguyên kiểm thử tạm của chính bài này
        c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        c.execute(f"DROP OWNED BY {role}")
        c.execute(f"DROP ROLE IF EXISTS {role}")


@pg
def test_pg_least_privilege_full_lifecycle(two_roles, tmp_path):
    import psycopg
    owner_url, app_url, schema, role = two_roles
    with pytest.raises(GatewayError):
        Gateway3(app_url, pg_schema=schema, migrate=False)                # chưa migration → từ chối rõ ràng
    with pytest.raises(GatewayError, match="không có quyền DDL"):
        Gateway3(app_url, pg_schema=schema)                               # tài khoản vận hành không tự migrate được
    rep = core.migrate_pg(owner_url, schema, role)
    assert rep["after"]["complete"] and len(rep["grants"]) == 6
    assert core.migrate_pg(owner_url, schema, role)["after"]["complete"]  # idempotent
    gw = Gateway3(app_url, pg_schema=schema, migrate=False)
    gw.register_worker("w1", "6789", "6789", ["selftest"])
    gw.register_worker("w2", "6788", "6788", ["selftest"])
    tid = gw.submit("selftest", "6984", {"seed": 1})["task_id"]
    t = gw.claim("w1")
    gw.complete(tid, "w1", {"ok": True}, fence=t["fence"])
    assert gw.review(tid, "w2", "PASS") == "REVIEWED_PASS"
    assert gw.verify_audit()["ok"]
    gw.db.conn.close()
    gw.db._ensure()                                                       # kết nối lại bằng tài khoản vận hành
    assert gw.status()["counts"]["REVIEWED_PASS"] == 1
    b = gw.backup(tmp_path / "bk.db")                                     # sao lưu REPEATABLE READ chỉ đọc
    g2 = Gateway3.restore(b["file"], tmp_path / "restored.db")
    assert g2.task(tid)["status"] == "REVIEWED_PASS" and g2.verify_audit()["ok"]
    with psycopg.connect(app_url, autocommit=True) as c:                  # quyền tối thiểu được CSDL bảo đảm
        for bad in (f"UPDATE {schema}.audit SET data='x'", f"DELETE FROM {schema}.audit",
                    f"DELETE FROM {schema}.tasks", f"UPDATE {schema}.reviews SET verdict='FAIL'",
                    f"CREATE TABLE {schema}.x(i int)", f"TRUNCATE {schema}.tasks"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(bad)
