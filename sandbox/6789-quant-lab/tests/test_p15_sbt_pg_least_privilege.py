"""B1 lưu bền (21/12/2026): kho Siêu Bộ Tam + token tác nhân trên PostgreSQL với tài khoản vận hành quyền tối thiểu.

Migration owner (scripts/migrate_sbt_pg.py) tạo lược đồ; dịch vụ chạy CFPQ_SBT_MIGRATE=0 không phát DDL. Tài khoản vận hành
chỉ SELECT, INSERT, UPDATE; không DELETE, TRUNCATE, DDL; RLS + FORCE mọi bảng; dữ liệu còn sau khi khởi động lại dịch vụ.
Phần cần PostgreSQL thật: đặt CFPQ_TEST_PG_URL (tài khoản tạo được role). Phần không cần máy chủ chạy ở mọi nơi.
"""
from __future__ import annotations

import os
import pathlib
import secrets

import pytest

from cfpq.sbt.migrate_pg import all_tables, runtime_sql
from cfpq.sbt.store import STORE_TABLES, SbtStore, StoreError

REPO = pathlib.Path(__file__).resolve().parents[3]
PG = os.getenv("CFPQ_TEST_PG_URL")
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}
OP = {"Authorization": "Bearer op-t0k"}


def test_runtime_grants_are_minimal_and_cover_every_table():
    sql = runtime_sql("cfpq_sbt", "cfpq_sbt_app", all_tables())
    assert set(STORE_TABLES) < set(all_tables()) and {"agent_credential", "agent_hg_grant"} <= set(all_tables())
    joined = " ".join(sql).upper()
    for bad in ("DELETE", "TRUNCATE", "CREATE", "ALL PRIVILEGES", "REFERENCES", "TRIGGER"):
        assert bad not in joined
    assert sum(s.startswith("GRANT SELECT, INSERT, UPDATE ON cfpq_sbt.") for s in sql) == len(all_tables())
    with pytest.raises(StoreError):
        runtime_sql("cfpq_sbt; drop", "x", [])


def test_sqlite_ignores_no_ddl_flag(tmp_path):
    s = SbtStore(f"sqlite:///{tmp_path / 's.db'}", migrate=False)     # SQLite là tệp cục bộ chính chủ: vẫn tự tạo bảng
    assert s.no_ddl is False and s.catalog_ids() == set()


pg = pytest.mark.skipif(not PG, reason="cần CFPQ_TEST_PG_URL (Postgres cục bộ, tài khoản tạo được role)")


@pytest.fixture
def two_roles():
    import psycopg
    import psycopg.sql
    from psycopg.conninfo import conninfo_to_dict
    from sqlalchemy.engine import make_url
    owner_url = PG if PG.startswith("postgresql+psycopg://") else PG.replace("postgresql://", "postgresql+psycopg://", 1)
    raw = owner_url.replace("postgresql+psycopg://", "postgresql://", 1)
    schema = "t_sbt_" + secrets.token_hex(4)
    role, pw = "t_sbt_app_" + secrets.token_hex(3), secrets.token_urlsafe(18)
    with psycopg.connect(raw, autocommit=True) as c:
        c.execute(psycopg.sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE")
                  .format(psycopg.sql.Identifier(role), psycopg.sql.Literal(pw)))
        c.execute(f"GRANT CONNECT ON DATABASE {conninfo_to_dict(raw).get('dbname')} TO {role}")
        c.execute(f"REVOKE CREATE ON SCHEMA public FROM {role}")
    app_url = make_url(owner_url).set(username=role, password=pw).render_as_string(hide_password=False)
    yield owner_url, app_url, schema, role
    with psycopg.connect(raw, autocommit=True) as c:          # dọn tài nguyên kiểm thử tạm của chính bài này
        c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        c.execute(f"DROP OWNED BY {role}")
        c.execute(f"DROP ROLE IF EXISTS {role}")


@pg
def test_pg_sbt_store_and_agent_tokens_least_privilege_persist(two_roles):
    import psycopg
    from fastapi.testclient import TestClient

    from cfpq.api import create_app
    from cfpq.sbt.migrate_pg import migrate_sbt_pg
    owner_url, app_url, schema, role = two_roles
    with pytest.raises(StoreError, match="migrate_sbt_pg"):               # chưa migration → từ chối rõ ràng, không DDL
        SbtStore(app_url, migrate=False)
    rep = migrate_sbt_pg(owner_url, schema, role)
    assert rep["missing"] == [] and len(rep["tables"]) == 14 and rep["rls"] == "ENABLE+FORCE"
    assert migrate_sbt_pg(owner_url, schema, role)["missing"] == []        # idempotent

    def app():
        return TestClient(create_app("op-t0k", ":memory:", app_url, str(REPO), agent_auth=True, hg_token="hg-s3cret",
                                     sbt_migrate=False))
    c = app()
    assert c.post("/sbt", json={"id": "368", "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
    sup = {b: [{"agent": f"{b}-SBT-1", "role": "hỗ trợ"}] for b in LEADS}
    assert c.put("/sbt/368/team", json={"support": sup}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    t = c.post("/auth/agents", json={"agent": "Lead SLT", "sbt_id": "368", "branch": "6789"}, headers=OP)
    assert t.status_code == 201, t.text
    cid = c.app.state.agent_auth.principal(t.json()["token"]).credential_id
    g = c.post("/auth/hg-grants", json={"credential_id": cid, "scope": "write_noncanonical", "hg_ref": "HG-THU"},
               headers={"X-HG-Token": "hg-s3cret"})
    assert g.status_code == 200, g.text
    m = c.post("/sbt/368/missions", json={"title": "Thử lưu bền"}, headers={"Authorization": f"Bearer {t.json()['token']}"})
    assert m.status_code in (200, 201), m.text
    assert c.post(f"/auth/hg-grants/{g.json()['grant_id']}/revoke", headers={"X-HG-Token": "hg-s3cret"}).status_code == 200
    assert c.get("/sbt/kich-hoat/368", headers=OP).status_code == 200
    # khởi động lại dịch vụ (tiến trình mới, cùng CSDL): SBT, Team, nhiệm vụ, token còn nguyên
    c2 = app()
    s = c2.get("/sbt/368", headers=OP).json()
    assert s["missions"][0]["title"] == "Thử lưu bền" and s["team"]["6789"]
    assert c2.app.state.agent_auth.principal(t.json()["token"]).credential_id == cid
    assert c2.get("/sbt/audit/verify", headers=OP).json()["ok"]
    with psycopg.connect(app_url.replace("postgresql+psycopg://", "postgresql://", 1), autocommit=True) as db:
        assert db.execute("show search_path").fetchone()[0] == schema
        rls = db.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE "
                         "n.nspname=%s AND c.relkind='r' AND c.relrowsecurity AND c.relforcerowsecurity",
                         (schema,)).fetchone()[0]
        assert rls == 14
        for bad in (f"DELETE FROM {schema}.sbt", f"DELETE FROM {schema}.agent_credential", f"TRUNCATE {schema}.sbt",
                    f"CREATE TABLE {schema}.x(i int)", f"ALTER TABLE {schema}.sbt ADD COLUMN z int",
                    f"DROP TABLE {schema}.sbt_audit"):
            with pytest.raises((psycopg.errors.InsufficientPrivilege,)):
                db.execute(bad)
