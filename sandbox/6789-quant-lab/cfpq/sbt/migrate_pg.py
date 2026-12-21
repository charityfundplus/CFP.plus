"""Migration kho Siêu Bộ Tam + token tác nhân trên PostgreSQL, chạy bằng tài khoản OWNER, tách khỏi dịch vụ.

Cùng nguyên tắc với Gateway 3.0 (ADDENDUM 01): dịch vụ chạy bằng tài khoản vận hành quyền tối thiểu, không DDL; lược đồ do
migration này tạo. Cộng thêm, idempotent, không xoá gì. Đề xuất lưu bền 21/12/2026 (phần B1), chưa áp lên Supabase.

Tài khoản vận hành nhận đúng: USAGE trên schema; SELECT, INSERT, UPDATE trên các bảng của kho (mã không có lệnh DELETE);
USAGE, SELECT trên sequence; search_path mặc định của role = schema này. Không DELETE, TRUNCATE, DDL.
Mọi bảng bật RLS + FORCE với một policy cho riêng tài khoản vận hành. PUBLIC, anon, authenticated không có quyền nào.
"""
from __future__ import annotations

import re

from sqlalchemy import inspect, text

from .store import STORE_TABLES, Base, StoreError, make_engine

_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
RUNTIME_TABLE_PRIVS = ("SELECT", "INSERT", "UPDATE")
POLICY = "cfpq_sbt_runtime"


def all_tables() -> list[str]:
    """Bảng của kho SBT + token tác nhân (agent_auth dùng chung metadata)."""
    from .. import agent_auth  # noqa: F401  (đăng ký agent_credential, agent_hg_grant vào metadata)
    return sorted(Base.metadata.tables)


def _check(name: str, what: str) -> str:
    if not _NAME.match(name or ""):
        raise StoreError(f"Tên {what} PostgreSQL không hợp lệ: {name!r}")
    return name


def missing_tables(engine, tables=None) -> list[str]:
    """Bảng còn thiếu trong search_path hiện hành của kết nối (chỉ đọc catalog, không DDL)."""
    have = set(inspect(engine).get_table_names())
    return [t for t in (tables or all_tables()) if t not in have]


def runtime_sql(schema: str, role: str, tables: list[str]) -> list[str]:
    s, r = _check(schema, "schema"), _check(role, "role")
    out = [f"GRANT USAGE ON SCHEMA {s} TO {r}"]
    out += [f"GRANT {', '.join(RUNTIME_TABLE_PRIVS)} ON {s}.{t} TO {r}" for t in tables]
    out += [f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {s} TO {r}", f"ALTER ROLE {r} SET search_path = {s}"]
    return out


def migrate_sbt_pg(url: str, schema: str = "cfpq_sbt", runtime_role: str | None = None) -> dict:
    if not url.startswith(("postgresql://", "postgresql+psycopg://", "postgres://")):
        raise StoreError("migrate_sbt_pg chỉ dùng cho PostgreSQL")
    s = _check(schema, "schema")
    tables = all_tables()
    eng = make_engine(url.replace("postgres://", "postgresql+psycopg://", 1)
                      .replace("postgresql://", "postgresql+psycopg://", 1))
    try:
        with eng.begin() as c:
            c.exec_driver_sql(f"CREATE SCHEMA IF NOT EXISTS {s}")
            c.exec_driver_sql(f"SET LOCAL search_path TO {s}")
            Base.metadata.create_all(c)                                  # chỉ tạo bảng còn thiếu
            c.exec_driver_sql(f"REVOKE ALL ON SCHEMA {s} FROM PUBLIC")
            others = [x for (x,) in c.execute(text("SELECT rolname FROM pg_roles WHERE rolname IN "
                                                   "('anon','authenticated')"))]
            for t in tables:
                c.exec_driver_sql(f"ALTER TABLE {s}.{t} ENABLE ROW LEVEL SECURITY")
                c.exec_driver_sql(f"ALTER TABLE {s}.{t} FORCE ROW LEVEL SECURITY")
                c.exec_driver_sql(f"REVOKE ALL ON {s}.{t} FROM PUBLIC")
                for o in others:
                    c.exec_driver_sql(f"REVOKE ALL ON {s}.{t} FROM {o}")
            for o in others:
                c.exec_driver_sql(f"REVOKE ALL ON SCHEMA {s} FROM {o}")
            grants = []
            if runtime_role:
                r = _check(runtime_role, "role")
                grants = runtime_sql(s, r, tables)
                for g in grants:
                    c.exec_driver_sql(g)
                have = {t for (t,) in c.execute(text("SELECT tablename FROM pg_policies WHERE schemaname=:s AND "
                                                     "policyname=:p"), {"s": s, "p": POLICY})}
                for t in tables:
                    if t not in have:
                        c.exec_driver_sql(f"CREATE POLICY {POLICY} ON {s}.{t} FOR ALL TO {r} USING (true) "
                                          "WITH CHECK (true)")
            c.exec_driver_sql(f"SET LOCAL search_path TO {s}")
            have_tables = set(inspect(c).get_table_names(schema=s))
        return {"schema": s, "tables": tables, "missing": [t for t in tables if t not in have_tables],
                "runtime_role": runtime_role, "grants": grants, "rls": "ENABLE+FORCE", "revoked_from": others}
    finally:
        eng.dispose()
