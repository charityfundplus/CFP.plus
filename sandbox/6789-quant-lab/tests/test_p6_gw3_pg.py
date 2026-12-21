"""P6 • Gateway 3.0 lưu bền trên PostgreSQL (18/12/2026).

Chạy khi đặt CFPQ_TEST_PG_URL (Postgres cục bộ, không đụng CSDL Sandbox thật). Bỏ qua khi không đặt.

1. Toàn bộ phép thử Gateway 3.0 sẵn có (fencing, kiểm toán nộp bị từ chối, giới hạn ghi, vòng đời, HTTP) chạy lại
   nguyên văn trên PostgreSQL: mỗi Gateway3(":memory:") trong các phép thử đó được trỏ sang một schema PG mới.
   Không sửa phép thử nào; phép thử dùng tệp SQLite (sao lưu, di trú kho cũ) vẫn chạy trên SQLite.
2. Cùng một kịch bản với đồng hồ cố định cho ra CÙNG đầu chuỗi kiểm toán trên SQLite và PostgreSQL.
3. Hai phiên bản dịch vụ dùng chung một schema (như hai lần deploy chồng nhau): không giao trùng việc, chuỗi kiểm toán đúng.
4. Dữ liệu còn sau khi đóng và mở lại (lưu bền thật, không nằm trong /tmp).
5. Sao lưu từ PostgreSQL ra tệp SQLite có SHA256, khôi phục được, chuỗi kiểm toán khớp.
6. Không lộ mật khẩu CSDL qua thuộc tính path; schema sai tên bị từ chối.
"""
import os
import threading
import uuid

import pytest

from cfpq.gw3 import core as gw3core
from cfpq.gw3.core import Gateway3, GatewayError

PG = os.getenv("CFPQ_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG, reason="cần CFPQ_TEST_PG_URL (Postgres cục bộ)")

# Các phép thử Gateway 3.0 sẵn có, nhập nguyên văn để chạy lại trên PostgreSQL.
from tests.test_p0_gw3_fencing import *  # noqa: E402,F401,F403
from tests.test_p0_gw3_rejection_audit import *  # noqa: E402,F401,F403
from tests.test_p0_gw3_rejection_limits import *  # noqa: E402,F401,F403
from tests.test_sbt_gw3 import *  # noqa: E402,F401,F403
from tests.test_p6c_gw3_batch import *  # noqa: E402,F401,F403  (24.900 việc theo lô < 60s, chạy trên PG)
from tests.test_p9_gw3_lease_renew import *  # noqa: E402,F401,F403  (gia hạn lease, chống thực thi lại, 20/12)
from tests.test_p11_gw3_han_muc import *  # noqa: E402,F401,F403  (hạn mức SBT/nhánh/Team, 20/12)
from tests.test_p12_gw3_dispatch import *  # noqa: E402,F401,F403  (giao việc chủ động theo giây, 21/12)

# Bài 24.900 việc < 60 giây giữ nguyên, chạy trên SQLite (tests/test_sbt_gw3.py). Trên PostgreSQL
# mỗi lệnh là một lượt mạng nên thời gian phụ thuộc độ trễ, không phải thuật toán; không hạ ngưỡng
# để đạt PASS. Trên PostgreSQL, mốc 24.900 việc < 60 giây được kiểm qua đường gộp lô
# (test_gw3_batch_throughput_24900_tasks, cùng ngưỡng); đường từng việc được đo ở test_pg_throughput_measured.
test_gw3_throughput_24900_tasks = pytest.mark.skip(
    reason="ngưỡng 60 giây áp cho SQLite; PostgreSQL đo riêng, không hạ chuẩn")(test_gw3_throughput_24900_tasks)


def _drop(schemas):
    import psycopg
    with psycopg.connect(PG.replace("postgresql+psycopg://", "postgresql://"), autocommit=True) as c:
        for s in schemas:
            c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")       # chỉ schema thử nghiệm tạm trên Postgres cục bộ


@pytest.fixture(autouse=True)
def _memory_to_pg(monkeypatch):
    made = []
    real = Gateway3.__init__

    def init(self, path=":memory:", *a, **kw):
        if str(path) == ":memory:" and "pg_schema" not in kw:
            s = "t_" + uuid.uuid4().hex[:12]
            made.append(s)
            return real(self, PG, *a, pg_schema=s, **kw)
        return real(self, path, *a, **kw)

    monkeypatch.setattr(Gateway3, "__init__", init)
    yield
    if made:
        _drop(made)


@pytest.fixture
def schema():
    s = "t_" + uuid.uuid4().hex[:12]
    yield s
    _drop([s])


class _Clock:
    def __init__(self):
        self.t = 5000.0

    def __call__(self):
        self.t += 0.25
        return self.t


def _scenario(gw):
    gw.register_worker("w-368", "368", "6789", ["selftest"])
    gw.register_worker("w-rev", "87783", "6788", ["selftest"])
    a = gw.submit("selftest", "111", {"seed": 1})["task_id"]
    b = gw.submit("selftest", "111", {"seed": 2})["task_id"]
    c1 = gw.claim("w-368")
    gw.complete(c1["task_id"], "w-368", {"ok": 1}, fence=c1["fence"])
    with pytest.raises(GatewayError):
        gw.complete(c1["task_id"], "w-368", {"ok": 2}, fence=c1["fence"])
    c2 = gw.claim("w-368")
    gw.fail(c2["task_id"], "w-368", "thử lại", retryable=True, fence=c2["fence"])
    gw.review(a, "w-rev", "PASS", "kiểm độc lập")
    return a, b


def test_same_scenario_same_audit_head_on_sqlite_and_pg(schema, tmp_path):
    sq = Gateway3(str(tmp_path / "sq.db"), clock=_Clock())
    assert sq.backend == "sqlite"
    pg = Gateway3(PG, clock=_Clock(), pg_schema=schema)
    assert pg.backend == "postgresql"
    _scenario(sq)
    _scenario(pg)
    hs, hp = sq.verify_audit(), pg.verify_audit()
    assert hs["ok"] and hp["ok"] and hs["entries"] == hp["entries"] > 5
    assert hs["head"] == hp["head"]
    assert sq.status()["counts"] == pg.status()["counts"]


def test_data_survives_reconnect(schema):
    gw = Gateway3(PG, pg_schema=schema)
    _scenario(gw)
    head = gw.verify_audit()["head"]
    gw.db.close()
    again = Gateway3(PG, pg_schema=schema)                    # như một lần deploy mới đọc lại cùng CSDL
    chk = again.verify_audit()
    assert chk["ok"] and chk["head"] == head
    assert again.status()["counts"]["REVIEWED_PASS"] == 1


def test_two_instances_one_schema_never_double_lease(schema):
    a = Gateway3(PG, pg_schema=schema)
    b = Gateway3(PG, pg_schema=schema)                        # hai phiên bản dịch vụ chạy chồng nhau
    for i in range(6):
        a.register_worker(f"w{i}", "368", "6789", ["selftest"], max_leases=16)
    for i in range(30):
        (a if i % 2 else b).submit("selftest", "111", {"n": i})
    got, lock = [], threading.Lock()

    def run(gw, wid):
        while True:
            t = gw.claim(wid)
            if t is None:
                return
            with lock:
                got.append(t["task_id"])

    ts = [threading.Thread(target=run, args=((a, b)[i % 2], f"w{i}")) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(got) == 30 and len(set(got)) == 30             # mỗi việc giao đúng một lần
    assert a.verify_audit()["ok"] and b.verify_audit()["ok"]
    assert a.verify_audit()["head"] == b.verify_audit()["head"]


def test_backup_from_pg_restores_to_sqlite(schema, tmp_path):
    gw = Gateway3(PG, pg_schema=schema)
    _scenario(gw)
    bk = gw.backup(tmp_path / "gw3-pg.db")
    assert (tmp_path / "gw3-pg.db.sha256").read_text().split()[0] == bk["sha256"]
    restored = Gateway3.restore(tmp_path / "gw3-pg.db", tmp_path / "restored.db")
    assert restored.backend == "sqlite" and restored.verify_audit()["ok"]
    assert restored.status()["counts"] == gw.status()["counts"]
    ev = [r["event"] for r in restored.db.execute("SELECT event FROM audit ORDER BY seq")]
    assert ev[-2:] == ["BACKUP", "RESTORED"] or ev[-1] == "RESTORED"


def test_no_password_in_path_and_bad_schema_rejected(schema):
    url = "postgresql://cfp:sieu-bi-mat@localhost:55432/postgres?sslmode=disable"
    assert gw3core._redact(url) == "postgresql://localhost:55432/postgres"
    gw = Gateway3(PG, pg_schema=schema)
    assert "@" not in gw.path
    with pytest.raises(GatewayError, match="schema"):
        Gateway3(PG, pg_schema="x; DROP TABLE tasks")


def test_pg_tables_live_only_in_own_schema(schema):
    import psycopg
    Gateway3(PG, pg_schema=schema)
    with psycopg.connect(PG.replace("postgresql+psycopg://", "postgresql://")) as c:
        rows = c.execute("SELECT table_schema, table_name FROM information_schema.tables "
                         "WHERE table_name = ANY(%s)", (list(gw3core.TABLES),)).fetchall()
    mine = {t for s, t in rows if s == schema}
    assert mine == set(gw3core.TABLES)


def test_pg_throughput_measured(schema, capsys):
    """Đo tốc độ thật trên PostgreSQL với 2.490 việc (1/10 bài SQLite); chỉ kiểm đúng, không đặt ngưỡng mới."""
    import time as _t
    from tests.test_sbt_gw3 import drain as _drain
    gw = Gateway3(PG, pg_schema=schema)
    for b in ("6789", "6788", "6776"):
        gw.register_worker(f"{b}-w", b, b, ["selftest"])
    t = _t.perf_counter()
    for i in range(2490):
        gw.submit("selftest", "6789", {"seed": i}, idem_key=f"{i:05d}")
    assert _drain(gw, ["6789-w", "6788-w", "6776-w"]) == 2490
    el = _t.perf_counter() - t
    assert gw.status()["counts"]["REVIEW_REQUIRED"] == 2490 and gw.verify_audit()["entries"] == 3 + 2490 * 3
    with capsys.disabled():
        print(f"\n[PG] 2490 việc: {el:.1f}s, {el / 2490 * 1000:.2f} ms/việc")
    gw.db.close()


def test_pg_backup_is_one_consistent_snapshot(schema, tmp_path, monkeypatch):
    """87783 (18/12): một phiên bản khác ghi thêm việc giữa lúc sao lưu thì bản sao lưu vẫn nhất quán:
    số việc trong bảng tasks khớp số TASK_SUBMITTED trong chuỗi kiểm toán."""
    gw = Gateway3(PG, pg_schema=schema)
    other = Gateway3(PG, pg_schema=schema)
    for i in range(3):
        gw.submit("selftest", "6789", {"seed": i}, idem_key=f"k{i}")
    real_run, fired = gw.db._run, []

    def spy(sql, params=()):
        res = real_run(sql, params)
        if sql == "SELECT * FROM tasks" and not fired:
            fired.append(1)
            other.submit("selftest", "6789", {"seed": 99}, idem_key="giua-luc-sao-luu")
        return res
    monkeypatch.setattr(gw.db, "_run", spy)
    gw.backup(tmp_path / "b.sqlite")
    assert fired
    import sqlite3
    c = sqlite3.connect(tmp_path / "b.sqlite")
    tasks = c.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    submitted = c.execute("SELECT COUNT(*) FROM audit WHERE event='TASK_SUBMITTED'").fetchone()[0]
    c.close()
    assert tasks == submitted == 3
    r = Gateway3.restore(tmp_path / "b.sqlite", tmp_path / "r.sqlite")
    assert r.verify_audit()["ok"]
    gw.db.close(); other.db.close()
