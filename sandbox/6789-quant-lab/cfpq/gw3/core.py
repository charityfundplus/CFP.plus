"""Gateway 3.0 • lõi điều phối tự chủ (SANDBOX CANDIDATE — chưa phải đặc tả chính thức).

Không phụ thuộc cfp-gateway cũ hay nền tảng riêng lẻ: Python chuẩn + SQLite (một tệp, không phí) là mặc định;
cùng mã chạy được trên PostgreSQL bất kỳ (đường dẫn postgresql://…) để lưu bền, trong schema riêng (mặc định cfpq_gw3).
Chức năng: tự động giao việc theo năng lực và nhánh • chống chồng chéo (khoá idempotency + khoá nội dung đang chạy
+ giới hạn lease mỗi tác nhân) • lease có hạn và tự phục hồi khi tác nhân chết • thử lại có lùi luỹ thừa • nhật ký
kiểm toán nối chuỗi băm • sao lưu/khôi phục có SHA256 • kiểm duyệt độc lập (người kiểm khác Siêu Bộ Tam thực thi).

Không bao giờ tự ACK: trạng thái cao nhất máy đạt được là REVIEWED_PASS / REVIEWED_FAIL. Quyết định cuối thuộc
Human Governance và nằm ngoài hệ thống này.

Vòng đời: QUEUED → LEASED → REVIEW_REQUIRED → REVIEWED_PASS | REVIEWED_FAIL
                    ↘ QUEUED (thử lại) ↘ BLOCKED (hết lượt / đầu vào sai)
"""

from __future__ import annotations

import collections
import hashlib
import heapq
import json
import pathlib
import os
import re
import shutil
import sqlite3
import threading
import time
import uuid
from typing import Any, Callable

from ..core import ModelError, canonical_json, sha256_of

STATUSES = ("QUEUED", "LEASED", "REVIEW_REQUIRED", "REVIEWED_PASS", "REVIEWED_FAIL", "BLOCKED")
ACTIVE = ("QUEUED", "LEASED")
# Đã xong (chờ kiểm hoặc đạt): cùng nội dung không được xếp lại để thực thi lần nữa. REVIEWED_FAIL, BLOCKED làm lại được.
DONE = ("REVIEW_REQUIRED", "REVIEWED_PASS")
DONE_SQL = "('REVIEW_REQUIRED','REVIEWED_PASS')"
BRANCHES = ("6789", "6788", "6776")
GENESIS = "0" * 64

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks(
  task_id TEXT PRIMARY KEY, idem_key TEXT NOT NULL UNIQUE, content_key TEXT NOT NULL,
  kind TEXT NOT NULL, owner_sbt TEXT NOT NULL, branch TEXT, payload TEXT NOT NULL,
  status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL,
  not_before REAL NOT NULL, lease_owner TEXT, lease_until REAL, executor TEXT, executor_sbt TEXT,
  result TEXT, last_error TEXT, created REAL NOT NULL, updated REAL NOT NULL,
  fence INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_per_content ON tasks(content_key) WHERE status IN ('QUEUED','LEASED');
CREATE INDEX IF NOT EXISTS by_status_created ON tasks(status, created, task_id);
CREATE TABLE IF NOT EXISTS workers(
  worker_id TEXT PRIMARY KEY, sbt_id TEXT NOT NULL, branch TEXT NOT NULL, capabilities TEXT NOT NULL,
  max_leases INTEGER NOT NULL, last_seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(
  task_id TEXT NOT NULL, reviewer TEXT NOT NULL, reviewer_sbt TEXT NOT NULL, verdict TEXT NOT NULL,
  note TEXT, ts REAL NOT NULL, PRIMARY KEY(task_id, reviewer));
CREATE TABLE IF NOT EXISTS audit(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, event TEXT NOT NULL, task_id TEXT,
  data TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS audit_by_task_event ON audit(task_id, event, ts);
"""


try:                                   # PostgreSQL là tuỳ chọn: chỉ cần khi CFPQ_GW3_DB là postgresql://…
    import psycopg
except ImportError:                    # pragma: no cover
    psycopg = None

_INTEGRITY: tuple = (sqlite3.IntegrityError,) + ((psycopg.IntegrityError,) if psycopg else ())
_PG_PREFIXES = ("postgresql://", "postgresql+psycopg://", "postgres://")
_SCHEMA_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
TABLES = ("tasks", "workers", "reviews", "audit")


# Lô 25 (HG 22/12 23:04Z): phân bổ kết nối. Mỗi role vận hành Supabase có connlimit 5, dùng chung cho mọi tuyến.
# cfpq_gw3_app: mỗi tiến trình Gateway giữ đúng 1 kết nối → Cloud 1, Local 1, giám sát 1, sao lưu 1, dự phòng 1 (nối lại).
# cfpq_sbt_app: Cloud 2 (1 + 1 tràn), Local 2 (1 + 1), giám sát / sao lưu 1 (1 + 0) → tổng 5.
# CFPQ_TUYEN đặt tên kết nối (application_name) để giám sát đếm theo tuyến trong pg_stat_activity, và chọn pool mặc định.
TUYEN = {"cloud": (1, 1), "local": (1, 1), "giam_sat": (1, 0), "sao_luu": (1, 0), "chua_dat": (1, 1)}


def tuyen_ket_noi(env: dict | None = None) -> str:
    v = (os.environ if env is None else env).get("CFPQ_TUYEN") or "chua_dat"
    if v not in TUYEN:
        raise GatewayError(f"CFPQ_TUYEN phải là một trong {sorted(k for k in TUYEN if k != 'chua_dat')}")
    return v


def ten_ket_noi(kho: str, env: dict | None = None) -> str:
    """application_name: chỉ chữ thường và gạch nối, không chứa thông tin máy hay người dùng."""
    return f"cfpq-{tuyen_ket_noi(env).replace('_', '-')}-{kho}"


def pg_connect_timeout() -> int:
    """Giây chờ tối đa khi mở kết nối PostgreSQL (CFPQ_PG_CONNECT_TIMEOUT, mặc định 10, từ 1 tới 120)."""
    try:
        v = int(os.environ.get("CFPQ_PG_CONNECT_TIMEOUT", "10"))
    except ValueError:
        v = 10
    return min(max(v, 1), 120)


def is_pg_url(path: str) -> bool:
    from ..kho_url import phan_loai
    return phan_loai(str(path)) == "postgresql"


def _redact(url: str) -> str:
    """Chỉ giữ máy chủ, cổng, tên CSDL; bỏ tên đăng nhập, mật khẩu và mọi tham số.

    Dựng lại từ bộ phân tích của libpq (không cắt chuỗi), nên dấu @ trong tham số hay mật khẩu không lọt ra.
    Nếu không chắc chắn đã loại hết bí mật thì trả về dạng che hoàn toàn."""
    hidden = "postgresql://[an]"
    try:
        from psycopg.conninfo import conninfo_to_dict
        d = conninfo_to_dict(url.replace("postgresql+psycopg://", "postgresql://", 1))
    except Exception:
        return hidden
    host, port, db = d.get("host") or "", d.get("port") or "", d.get("dbname") or ""
    out = f"postgresql://{host}{':' + port if port else ''}/{db}"
    secrets = [v for k, v in d.items() if k not in ("host", "port", "dbname") and v]
    if not host or "@" in out or any(len(v) >= 3 and v in out for v in secrets):
        return hidden
    return out


def _pg_schema_sql(schema: str) -> list[str]:
    ddl = SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
    ddl = re.sub(r"\bREAL\b", "DOUBLE PRECISION", ddl)
    return [f"CREATE SCHEMA IF NOT EXISTS {schema}"] + [x.strip() for x in ddl.split(";") if x.strip()]


class _Row(dict):
    """Dòng kết quả PostgreSQL đọc được như sqlite3.Row: r["cot"] và r[0], dict(r)."""

    def __init__(self, names, values):
        super().__init__(zip(names, values))
        self._v = tuple(values)

    def __getitem__(self, k):
        return self._v[k] if isinstance(k, int) else dict.__getitem__(self, k)


def _pg_rows(cursor):
    names = [c.name for c in (cursor.description or [])]
    return lambda values: _Row(names, values)


class _Result:
    def __init__(self, rows, rowcount: int = -1):
        self.rowcount = rowcount      # số dòng UPDATE/DELETE chạm tới (-1 nếu không áp dụng)
        self._rows = list(rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class DongHoCsdl:
    """Giờ theo máy chủ PostgreSQL cho lease, not_before, last_seen (Lô 25, HG 22/12 22:45Z mục 4).

    Local (Lenovo) và Cloud (Render) cùng một kho: mỗi Gateway tính lease theo đồng hồ của chính máy mình thì hai máy lệch
    giờ sẽ thu hồi lease sớm hoặc muộn (việc chạy hai lần; fence chỉ chặn được kết quả muộn). Ở đây giờ = time.time() cộng
    độ lệch đo bằng clock_timestamp() của PostgreSQL (lấy điểm giữa lượt đi và về), đo lại mỗi lam_moi_s giây.
    Mọi Gateway nối cùng kho vì vậy dùng chung một mốc giờ, sai số khoảng nửa thời gian một lượt mạng.
    Đo lại lỗi (kho mất kết nối): giữ độ lệch cũ, ghi tên lỗi; các thao tác ghi khi đó tự lỗi 503 như trước.
    Chưa đo được lần nào: độ lệch 0 (giờ máy, như trước Lô 25) và /gw3/status báo `so_lan_do` 0 kèm tên lỗi."""

    def __init__(self, db: "_DB", lam_moi_s: float = 30.0, may: Callable[[], float] = time.time,
                 mono: Callable[[], float] = time.monotonic):
        if not 1 <= lam_moi_s <= 3600:
            raise GatewayError("CFPQ_GW3_DONG_HO_LAM_MOI_S trong 1..3600 giây")
        self.db, self.lam_moi_s, self._may, self._mono = db, lam_moi_s, may, mono
        self.lech_s, self.rtt_ms, self.loi, self.so_lan_do = 0.0, None, None, 0
        self._lan_do: float | None = None   # đo ở lần dùng đầu tiên: khởi tạo Gateway không phát thêm lệnh nào

    def do(self) -> None:
        t0, m0 = self._may(), self._mono()
        r = self.db.execute("SELECT EXTRACT(EPOCH FROM clock_timestamp())").fetchone()[0]
        t1, m1 = self._may(), self._mono()
        self.lech_s = float(r) - (t0 + t1) / 2
        self.rtt_ms = round((m1 - m0) * 1000, 2)
        self._lan_do, self.loi = m1, None
        self.so_lan_do += 1

    def __call__(self) -> float:
        if self._lan_do is None or self._mono() - self._lan_do >= self.lam_moi_s:
            try:
                self.do()
            except Exception as e:          # giữ độ lệch cũ; không in thông điệp gốc (có thể chứa chi tiết kết nối)
                self.loi = type(e).__name__
                self._lan_do = self._mono()
        return self._may() + self.lech_s

    def trang_thai(self) -> dict:
        return {"nguon": "csdl", "lech_s": round(self.lech_s, 3), "rtt_ms": self.rtt_ms,
                "lam_moi_s": self.lam_moi_s, "so_lan_do": self.so_lan_do, "loi": self.loi}


def dong_ho_lam_moi_s(env: dict | None = None) -> float:
    v = (os.environ if env is None else env).get("CFPQ_GW3_DONG_HO_LAM_MOI_S", "30")
    try:
        return float(v)
    except ValueError:
        raise GatewayError("CFPQ_GW3_DONG_HO_LAM_MOI_S phải là số giây 1..3600") from None


class _DB:
    """Một kết nối dùng chung, an toàn đa luồng, cho SQLite hoặc PostgreSQL.

    BEGIN giữ khoá luồng tới COMMIT/ROLLBACK, nên hai yêu cầu đồng thời không lẫn giao dịch của nhau.
    PostgreSQL: mỗi giao dịch ghi lấy pg_advisory_xact_lock theo schema, tương đương BEGIN IMMEDIATE của SQLite
    (nhiều tiến trình/phiên bản dịch vụ vẫn tuần tự hoá phần ghi và chuỗi kiểm toán)."""

    def __init__(self, path: str, pg_schema: str):
        # HG 21/12/2026 22:58Z: đóng khi lỗi. Chuỗi kết nối viết sai (thiếu tiền tố, dạng key=value, khoảng trắng,
        # scheme hoa) KHÔNG còn bị hiểu là tệp SQLite: không mở kho tạm, không tạo tệp mang mật khẩu trong tên.
        from ..kho_url import phan_loai, THONG_BAO
        loai = phan_loai(str(path))
        if loai == "khong_hop_le":
            raise GatewayError("CFPQ_GW3_DB " + THONG_BAO)
        self.loai = loai
        self.pg = loai == "postgresql"
        self._lock = threading.RLock()
        self._tx_thread: int | None = None
        if self.pg:
            if psycopg is None:
                raise GatewayError("Cần gói psycopg để dùng PostgreSQL")
            if not _SCHEMA_NAME.match(pg_schema):
                raise GatewayError("Tên schema PostgreSQL không hợp lệ")
            self.schema = pg_schema
            self._url = path.replace("postgresql+psycopg://", "postgresql://", 1)
            self._key = int(hashlib.sha256(f"cfpq_gw3:{pg_schema}".encode()).hexdigest()[:15], 16)
            self._connect()
        else:
            p = str(path)
            p = ":memory:" if p in ("sqlite://", "sqlite:///:memory:") else p.removeprefix("sqlite:///")
            self.conn = sqlite3.connect(p, isolation_level=None, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row

    def _connect(self):
        # prepare_threshold=None: không dùng prepared statement (chạy được qua pooler); search_path cố định theo phiên.
        # ADDENDUM 01 (87783, 18/12): KHÔNG chạy DDL khi kết nối/kết nối lại — tài khoản vận hành quyền tối thiểu
        # không có CREATE. Lược đồ do migration riêng (tài khoản owner) tạo: migrate_pg() / scripts/migrate_gw3_pg.py.
        # Lô 17: thời hạn kết nối mặc định (không treo vô hạn khi pooler không trả lời); URL tự ghi thì giữ của URL.
        kw = {} if "connect_timeout" in self._url else {"connect_timeout": pg_connect_timeout()}
        if "application_name" not in self._url:
            kw["application_name"] = ten_ket_noi("gw3")          # Lô 25: giám sát đếm kết nối theo tuyến
        self.conn = psycopg.connect(self._url, autocommit=True, prepare_threshold=None, row_factory=_pg_rows, **kw)
        self.conn.execute(f"SET search_path TO {self.schema}")

    def pg_state(self) -> dict:
        """Trạng thái lược đồ đọc từ pg_catalog (không phụ thuộc quyền trên bảng, khác information_schema)."""
        r = self._run("SELECT to_regnamespace(?) IS NOT NULL", (self.schema,)).fetchone()
        tables = {t: self._run("SELECT to_regclass(?) IS NOT NULL", (f"{self.schema}.{t}",)).fetchone()[0]
                  for t in TABLES}
        fence = bool(tables["tasks"]) and bool(self._run(
            "SELECT count(*) FROM pg_attribute WHERE attrelid = to_regclass(?) AND attname = 'fence' "
            "AND attnum > 0 AND NOT attisdropped", (f"{self.schema}.tasks",)).fetchone()[0])
        return {"schema": bool(r[0]), "tables": {k: bool(v) for k, v in tables.items()}, "fence": fence,
                "complete": bool(r[0]) and all(tables.values()) and fence}

    def _ensure(self):
        if self.pg and self._tx_thread is None and (self.conn.closed or self.conn.broken):
            self._connect()           # tự nối lại khi mất kết nối, chỉ khi không có giao dịch dở

    def _run(self, sql: str, params=()):
        if self.pg:
            cur = self.conn.execute(sql.replace("?", "%s"), tuple(params) if params else None)
            return _Result(cur.fetchall() if cur.description else [], getattr(cur, "rowcount", -1))
        cur = self.conn.execute(sql, params)
        return _Result(cur.fetchall() if cur.description else [], getattr(cur, "rowcount", -1))

    def execute(self, sql: str, params=()):
        word = sql.strip().upper()
        if word.startswith("BEGIN"):
            self._lock.acquire()
            try:
                self._ensure()
                if self.pg:
                    # một lượt mạng cho cả hai lệnh; _key là số nguyên do mã tự tính, không lấy từ đầu vào
                    self.conn.execute(f"BEGIN; SELECT pg_advisory_xact_lock({int(self._key)})")
                else:
                    self.conn.execute("BEGIN IMMEDIATE")
            except BaseException:
                self._lock.release()
                raise
            self._tx_thread = threading.get_ident()
            return _Result([])
        if word in ("COMMIT", "ROLLBACK"):
            with self._lock:
                try:
                    return self._run(word)
                finally:
                    if self._tx_thread == threading.get_ident():
                        self._tx_thread = None
                        self._lock.release()
        with self._lock:
            self._ensure()
            return self._run(sql, params)

    def executemany(self, sql: str, rows: list) -> None:
        """Ghi nhiều dòng trong giao dịch đang mở (PG: một lượt gửi theo lô)."""
        if not rows:
            return
        with self._lock:
            self._ensure()
            if self.pg:
                with self.conn.cursor() as cur:
                    cur.executemany(sql.replace("?", "%s"), rows)
            else:
                self.conn.executemany(sql, rows)

    def executescript(self, script: str):
        """SQLite: tạo lược đồ (tệp cục bộ, chính chủ). PostgreSQL: DDL chỉ qua migrate_pg_ddl()."""
        with self._lock:
            if self.pg:
                raise GatewayError("PostgreSQL: DDL chỉ chạy qua migration (migrate_pg) bằng tài khoản owner")
            self.conn.executescript(script)

    def migrate_pg_ddl(self) -> None:
        """DDL cộng thêm, idempotent, dưới khoá advisory: schema, 4 bảng, chỉ mục, cột fence. Cần quyền owner."""
        with self._lock:
            with self.conn.transaction():
                self.conn.execute("SELECT pg_advisory_xact_lock(%s)", (self._key,))
                for stmt in _pg_schema_sql(self.schema):
                    self.conn.execute(stmt)
                self.conn.execute(f"ALTER TABLE {self.schema}.tasks ADD COLUMN IF NOT EXISTS "
                                  "fence INTEGER NOT NULL DEFAULT 0")

    def columns(self, table: str) -> set[str]:
        if self.pg:   # pg_catalog: thấy cột kể cả khi tài khoản không có quyền SELECT trên bảng
            return {r[0] for r in self._run("SELECT attname FROM pg_attribute WHERE attrelid = to_regclass(?) "
                                            "AND attnum > 0 AND NOT attisdropped", (f"{self.schema}.{table}",))}
        return {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}

    def close(self):
        self.conn.close()


class GatewayError(ModelError):
    pass


class _StaleFence(Exception):
    def __init__(self, current: int):
        self.current = current


class _NotLeaseHolder(Exception):
    """Nộp kết quả khi không giữ lease hợp lệ: việc không ở LEASED, tác nhân khác, hoặc lease đã hết hạn."""

    def __init__(self, reason: str):
        self.reason = reason


_ROLE_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
# Quyền tối thiểu của tài khoản vận hành (đối chiếu mọi câu lệnh trong Gateway3): không DELETE, không TRUNCATE,
# không DDL; reviews và audit chỉ ghi thêm (không UPDATE) → append-only được bảo đảm ở tầng CSDL.
RUNTIME_GRANTS = {
    "tasks": ("SELECT", "INSERT", "UPDATE"),
    "workers": ("SELECT", "INSERT", "UPDATE"),
    "reviews": ("SELECT", "INSERT"),
    "audit": ("SELECT", "INSERT"),
}


def runtime_grant_sql(schema: str, role: str) -> list[str]:
    if not _SCHEMA_NAME.match(schema) or not _ROLE_NAME.match(role):
        raise GatewayError("Tên schema hoặc role không hợp lệ")
    out = [f"GRANT USAGE ON SCHEMA {schema} TO {role}"]
    out += [f"GRANT {', '.join(p)} ON {schema}.{t} TO {role}" for t, p in RUNTIME_GRANTS.items()]
    out.append(f"GRANT USAGE ON SEQUENCE {schema}.audit_seq_seq TO {role}")   # BIGSERIAL của audit.seq
    return out


def migrate_pg(url: str, schema: str = "cfpq_gw3", runtime_role: str | None = None) -> dict:
    """Migration PostgreSQL (chạy bằng tài khoản OWNER, tách khỏi dịch vụ): tạo lược đồ cộng thêm, idempotent,
    không xoá gì; nếu có runtime_role thì cấp đúng quyền tối thiểu RUNTIME_GRANTS (không hơn)."""
    if not is_pg_url(url):
        raise GatewayError("migrate_pg chỉ dùng cho postgresql://")
    db = _DB(url, schema)
    try:
        before = db.pg_state()
        db.migrate_pg_ddl()
        grants = []
        if runtime_role:
            grants = runtime_grant_sql(schema, runtime_role)
            with db.conn.transaction():
                db.conn.execute("SELECT pg_advisory_xact_lock(%s)", (db._key,))
                for g in grants:
                    db.conn.execute(g)
        return {"schema": schema, "before": before, "after": db.pg_state(), "grants": grants}
    finally:
        db.close()



# ---------- hạn mức & năng lực SI AI (chỉ đạo 20/12/2026 21:41Z mục 3, đề xuất 6776) ----------
HAN_MUC_WINDOW_S = 3600.0
_HM_FIELDS = ("viec_moi_gio", "dong_thoi")


def _hm_limit(v: Any, where: str) -> dict:
    if not isinstance(v, dict) or set(v) - set(_HM_FIELDS) or not set(v) & set(_HM_FIELDS):
        raise GatewayError(f"han_muc.{where}: chỉ nhận {_HM_FIELDS}")
    out = {}
    for k in _HM_FIELDS:
        if k in v:
            x = v[k]
            if not isinstance(x, int) or isinstance(x, bool) or not 0 <= x <= 1_000_000:
                raise GatewayError(f"han_muc.{where}.{k} phải là số nguyên 0..1000000")
            out[k] = x
    return out


def load_han_muc(cfg: dict | None, known_ids: Callable[[str], bool] | None = None) -> dict | None:
    """Đọc khối "han_muc" của cấu hình chung (config/sbt_mau.json). Không có khối → không giới hạn (như trước).
    Phạm vi: mac_dinh_sbt (mỗi SBT thực thi), sbt (ghi đè theo ID), nhanh (6789/6788/6776), team (host → thành viên).
    Giới hạn: viec_moi_gio (số lần nhận việc trong 60 phút trượt), dong_thoi (việc đang LEASED cùng lúc).
    Mọi ID phải là ID Số hiện hữu (không cấp ID mới); khoá lạ bị từ chối để cấu hình sai không lặng lẽ mất tác dụng."""
    if cfg is None:
        return None
    if not isinstance(cfg, dict):
        raise GatewayError("han_muc phải là object")
    allowed = {"_ghi_chu", "mac_dinh_sbt", "sbt", "nhanh", "team"}
    if set(cfg) - allowed:
        raise GatewayError(f"han_muc: khoá lạ {sorted(set(cfg) - allowed)}")

    def _id(x: str, where: str) -> str:
        if not isinstance(x, str) or not re.fullmatch(r"[0-9]{1,32}", x):
            raise GatewayError(f"han_muc.{where}: '{x}' không phải ID Số")
        if known_ids is not None and not known_ids(x):
            raise GatewayError(f"han_muc.{where}: ID {x} không có trong danh mục hiện hữu (không cấp ID mới)")
        return x

    out = {"mac_dinh_sbt": _hm_limit(cfg["mac_dinh_sbt"], "mac_dinh_sbt") if "mac_dinh_sbt" in cfg else None,
           "sbt": {}, "nhanh": {}, "team": {}}
    for k, v in (cfg.get("sbt") or {}).items():
        out["sbt"][_id(k, "sbt")] = _hm_limit(v, f"sbt.{k}")
    for k, v in (cfg.get("nhanh") or {}).items():
        if k not in BRANCHES:
            raise GatewayError(f"han_muc.nhanh: nhánh {k} không thuộc {BRANCHES}")
        out["nhanh"][k] = _hm_limit(v, f"nhanh.{k}")
    for k, v in (cfg.get("team") or {}).items():
        _id(k, "team")
        if not isinstance(v, dict) or not isinstance(v.get("thanh_vien"), list) or not v["thanh_vien"]:
            raise GatewayError(f"han_muc.team.{k}: cần danh sách thanh_vien (ID Số hiện hữu)")
        members = frozenset(_id(m, f"team.{k}.thanh_vien") for m in v["thanh_vien"]) | {k}
        out["team"][k] = {"thanh_vien": members,
                          **_hm_limit({x: y for x, y in v.items() if x != "thanh_vien"}, f"team.{k}")}
    return out

class Gateway3:
    # Giới hạn dòng kiểm toán "nộp bị từ chối" cho cùng một việc (87783, 18/12, ghi chú thấp):
    # trong mỗi cửa sổ, quá REJECT_MAX dòng thì ghi một dòng REJECTIONS_THROTTLED rồi bỏ qua tới hết cửa sổ.
    # Lần nộp vẫn bị từ chối như cũ; chỉ số dòng ghi bị chặn.
    REJECT_WINDOW_S = 60.0
    REJECT_MAX = 10
    _REJECT_EVENTS = ("RESULT_REJECTED", "STALE_RESULT_REJECTED")

    def __init__(self, path: str | pathlib.Path = ":memory:", clock: Callable[[], float] | None = None,
                 lease_s: float = 300.0, backoff_s: float = 5.0,
                 known_ids: Callable[[str], bool] | None = None, pg_schema: str = "cfpq_gw3",
                 migrate: bool | None = None, han_muc: dict | None = None,
                 dong_ho_may: Callable[[], float] | None = None):
        """known_ids: hàm kiểm ID Số có trong danh mục hiện hữu (87783, 17/12: chặn đăng ký người kiểm với ID không tồn tại).
        path: tệp SQLite, ":memory:", hoặc postgresql://… (lưu bền; bảng nằm trong schema pg_schema).
        migrate (chỉ PostgreSQL, ADDENDUM 01): lược đồ đã đủ → KHÔNG phát lệnh DDL nào, chạy được với tài khoản quyền
        tối thiểu. Lược đồ thiếu: migrate=False → từ chối, báo chạy migration owner; None/True → thử migration (cần
        quyền owner; thiếu quyền → báo lỗi rõ, không chạy nửa chừng).
        clock: None (mặc định) → PostgreSQL dùng giờ máy chủ CSDL (DongHoCsdl, Lô 25), SQLite dùng time.time.
        clock đặt tường minh → dùng đúng đồng hồ đó (bài kiểm tất định), không căn theo CSDL.
        dong_ho_may (chỉ PostgreSQL, khi clock None): đồng hồ của máy chạy Gateway mà DongHoCsdl căn theo CSDL;
        mặc định time.time. Dùng để mô phỏng máy lệch giờ qua đúng cơ chế thật."""
        self.known_ids = known_ids
        self.han_muc = load_han_muc(han_muc, known_ids)   # None = không giới hạn (hành vi cũ)
        raw = str(path)
        self.clock = clock if clock is not None else time.time
        self.lease_s = lease_s
        self.backoff_s = backoff_s
        self.db = _DB(raw, pg_schema)
        self.backend = "postgresql" if self.db.pg else "sqlite"
        if clock is None and self.db.pg:
            self.clock = DongHoCsdl(self.db, dong_ho_lam_moi_s(), may=dong_ho_may or time.time)
        self.path = _redact(raw) if self.db.pg else raw       # không giữ mật khẩu CSDL trong thuộc tính công khai
        if not self.db.pg:
            self.db.execute("PRAGMA journal_mode=WAL" if raw != ":memory:" else "PRAGMA journal_mode=MEMORY")
            self.db.execute("PRAGMA foreign_keys=ON")
        if self.db.pg:
            st = self.db.pg_state()
            if not st["complete"]:
                if migrate is False:
                    raise GatewayError(f"Lược đồ {pg_schema} chưa đủ ({st}) — chạy migration bằng tài khoản owner: "
                                       "python scripts/migrate_gw3_pg.py (tài khoản vận hành không có quyền DDL)")
                try:
                    self.db.migrate_pg_ddl()
                except Exception as e:
                    if psycopg is not None and isinstance(e, psycopg.errors.InsufficientPrivilege):
                        raise GatewayError(f"Lược đồ {pg_schema} chưa đủ và tài khoản hiện tại không có quyền DDL — "
                                           "chạy migration bằng tài khoản owner (scripts/migrate_gw3_pg.py)") from None
                    raise
        else:
            self.db.executescript(SCHEMA)
            if "fence" not in self.db.columns("tasks"):   # di trú cộng thêm cho kho cũ (trước P0 fencing), không xoá gì
                self.db.execute("ALTER TABLE tasks ADD COLUMN fence INTEGER NOT NULL DEFAULT 0")

    # ---------- kiểm toán ----------
    def _audit(self, event: str, task_id: str | None, data: dict) -> None:
        row = self.db.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row["hash"] if row else GENESIS
        ts = self.clock()
        body = canonical_json({"ts": ts, "event": event, "task_id": task_id, "data": data})
        h = hashlib.sha256((prev + body).encode()).hexdigest()
        self.db.execute("INSERT INTO audit(ts,event,task_id,data,prev_hash,hash) VALUES(?,?,?,?,?,?)",
                        (ts, event, task_id, canonical_json(data), prev, h))

    def _audit_many(self, entries: list[tuple[str, str | None, dict]]) -> None:
        """Như _audit cho từng mục, theo đúng thứ tự: cùng công thức băm, mỗi dòng nối vào dòng trước."""
        if not entries:
            return
        row = self.db.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row["hash"] if row else GENESIS
        rows = []
        for event, task_id, data in entries:
            ts = self.clock()
            body = canonical_json({"ts": ts, "event": event, "task_id": task_id, "data": data})
            h = hashlib.sha256((prev + body).encode()).hexdigest()
            rows.append((ts, event, task_id, canonical_json(data), prev, h))
            prev = h
        self.db.executemany("INSERT INTO audit(ts,event,task_id,data,prev_hash,hash) VALUES(?,?,?,?,?,?)", rows)

    def verify_audit(self) -> dict:
        prev = GENESIS
        n = 0
        for r in self.db.execute("SELECT * FROM audit ORDER BY seq"):
            body = canonical_json({"ts": r["ts"], "event": r["event"], "task_id": r["task_id"],
                                   "data": json.loads(r["data"])})
            if r["prev_hash"] != prev or hashlib.sha256((prev + body).encode()).hexdigest() != r["hash"]:
                return {"ok": False, "broken_at_seq": r["seq"], "checked": n}
            prev = r["hash"]
            n += 1
        return {"ok": True, "entries": n, "head": prev}

    def _tx(self):
        self.db.execute("BEGIN IMMEDIATE")

    def _audit_tx(self, event: str, task_id: str | None, data: dict) -> None:
        """Ghi một dòng kiểm toán trong giao dịch riêng (giữ chuỗi băm đúng thứ tự khi có nhiều phiên bản)."""
        self._tx()
        try:
            self._audit(event, task_id, data)
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    # ---------- tác nhân ----------
    def register_worker(self, worker_id: str, sbt_id: str, branch: str, capabilities: list[str],
                        max_leases: int = 1) -> None:
        if branch not in BRANCHES:
            raise GatewayError(f"Nhánh phải thuộc {BRANCHES}")
        if not sbt_id.isdigit():
            raise GatewayError("sbt_id phải là ID Số hiện hữu")
        if self.known_ids is not None and not self.known_ids(sbt_id):
            raise GatewayError(f"sbt_id {sbt_id} không có trong danh mục ID hiện hữu (không cấp ID mới)")
        if not 1 <= max_leases <= 16:
            raise GatewayError("max_leases trong 1..16")
        self._tx()
        try:
            old = self.db.execute("SELECT sbt_id, branch FROM workers WHERE worker_id=?", (worker_id,)).fetchone()
            if old is not None and (old["sbt_id"], old["branch"]) != (sbt_id, branch):
                raise GatewayError(f"Danh tính {worker_id} đã khoá với {old['sbt_id']}/{old['branch']}, "
                                   "không đổi sang Siêu Bộ Tam hoặc nhánh khác")
            self.db.execute("INSERT INTO workers VALUES(?,?,?,?,?,?) ON CONFLICT(worker_id) DO UPDATE SET "
                            "sbt_id=excluded.sbt_id, branch=excluded.branch, capabilities=excluded.capabilities, "
                            "max_leases=excluded.max_leases, last_seen=excluded.last_seen",
                            (worker_id, sbt_id, branch, json.dumps(sorted(capabilities)), max_leases, self.clock()))
            self._audit("WORKER_REGISTERED", None, {"worker_id": worker_id, "sbt_id": sbt_id, "branch": branch,
                                                     "capabilities": sorted(capabilities)})
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    # ---------- giao việc ----------
    def submit(self, kind: str, owner_sbt: str, payload: dict, idem_key: str | None = None,
               branch: str | None = None, max_attempts: int = 3) -> dict:
        """Nhận việc. Cùng idem_key → trả việc cũ (không tạo trùng). Cùng nội dung đang chạy → từ chối OVERLAP."""
        if not owner_sbt.isdigit():
            raise GatewayError("owner_sbt phải là ID Số hiện hữu")
        if self.known_ids is not None and not self.known_ids(owner_sbt):
            raise GatewayError(f"owner_sbt {owner_sbt} không có trong danh mục ID hiện hữu")
        if branch is not None and branch not in BRANCHES:
            raise GatewayError(f"branch phải thuộc {BRANCHES}")
        content_key = sha256_of({"kind": kind, "owner": owner_sbt, "payload": payload})
        idem_key = idem_key or content_key
        old = self.db.execute("SELECT * FROM tasks WHERE idem_key=?", (idem_key,)).fetchone()
        if old:
            return {"task_id": old["task_id"], "status": old["status"], "duplicate": True}
        now = self.clock()
        tid = "T-" + uuid.UUID(int=int(hashlib.sha256((idem_key + str(now)).encode()).hexdigest()[:32], 16)).hex[:16]
        self._tx()
        try:
            done = self.db.execute(f"SELECT task_id, status FROM tasks WHERE content_key=? AND status IN {DONE_SQL} "
                                   "ORDER BY created LIMIT 1", (content_key,)).fetchone()
            if done:
                raise GatewayError(f"ALREADY_DONE: việc cùng nội dung đã xong ({done['task_id']}, {done['status']}) "
                                   "— không thực thi lại")
            self.db.execute("INSERT INTO tasks(task_id,idem_key,content_key,kind,owner_sbt,branch,payload,status,"
                            "max_attempts,not_before,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                            (tid, idem_key, content_key, kind, owner_sbt, branch, canonical_json(payload),
                             "QUEUED", max_attempts, now, now, now))
            self._audit("TASK_SUBMITTED", tid, {"kind": kind, "owner_sbt": owner_sbt, "branch": branch,
                                                 "content_key": content_key})
            self.db.execute("COMMIT")
        except _INTEGRITY as e:
            self.db.execute("ROLLBACK")
            raise GatewayError("OVERLAP: việc cùng nội dung đang chạy — chống chồng chéo") from e
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return {"task_id": tid, "status": "QUEUED", "duplicate": False}

    def _hm_scopes(self, sbt_id: str, branch: str) -> list[tuple[str, str, dict]]:
        """Các phạm vi hạn mức áp cho một tác nhân (SBT thực thi, nhánh, các Team có SBT đó)."""
        hm = self.han_muc
        if hm is None:
            return []
        out = []
        lim = hm["sbt"].get(sbt_id) or hm["mac_dinh_sbt"]
        if lim:
            out.append(("sbt", sbt_id, lim))
        if branch in hm["nhanh"]:
            out.append(("nhanh", branch, hm["nhanh"][branch]))
        for host, t in sorted(hm["team"].items()):
            if sbt_id in t["thanh_vien"]:
                out.append(("team", host, t))
        return out

    def _hm_json(self, field: str) -> str:
        return f"(data::json->>'{field}')" if self.db.pg else f"json_extract(data, '$.{field}')"

    def _hm_floor_seq(self, now: float) -> int:
        """Cận dưới seq của cửa sổ 60 phút (đo tải 20/12: quét cả bảng audit mỗi lần nhận việc làm chậm dần theo cỡ
        nhật ký). Mỗi lần chỉ dò tiếp từ cận cũ theo khoá chính. Đúng vì mọi dòng có seq nhỏ hơn cận cũ đã ngoài cửa sổ
        khi cận được tính, và cửa sổ chỉ trượt về sau."""
        start = now - HAN_MUC_WINDOW_S
        floor = getattr(self, "_hm_floor", 0)
        r = self.db.execute("SELECT MIN(seq) FROM audit WHERE seq>=? AND ts>=?", (floor, start)).fetchone()[0]
        if r is None:
            r = (self.db.execute("SELECT MAX(seq) FROM audit").fetchone()[0] or 0) + 1
        self._hm_floor = r
        return r

    def _hm_usage(self, scope: str, key: str, now: float, floor: int | None = None) -> dict:
        """Đang chạy (LEASED) và số lần nhận việc trong 60 phút trượt của một phạm vi. Đếm bằng SQL trên bảng có sẵn
        (tasks, workers, audit) — không thêm bảng, không đổi lược đồ, không cần quyền CSDL mới."""
        if scope == "sbt":
            ids = [key]
        elif scope == "team":
            ids = sorted(self.han_muc["team"][key]["thanh_vien"])
        else:
            ids = None
        if ids is None:
            cond, args = "w.branch=?", (key,)
        else:
            cond, args = f"w.sbt_id IN ({','.join('?' * len(ids))})", tuple(ids)
        running = self.db.execute(f"SELECT COUNT(*) FROM tasks t JOIN workers w ON w.worker_id=t.lease_owner "
                                  f"WHERE t.status='LEASED' AND {cond}", args).fetchone()[0]
        if floor is None:
            floor = self._hm_floor_seq(now)
        base = "SELECT COUNT(*) FROM audit WHERE seq>=? AND event='TASK_LEASED' AND ts>=?"
        if ids is None:
            hour = self.db.execute(f"{base} AND {self._hm_json('worker_id')} IN "
                                   "(SELECT worker_id FROM workers WHERE branch=?)",
                                   (floor, now - HAN_MUC_WINDOW_S, key)).fetchone()[0]
        else:
            hour = self.db.execute(f"{base} AND {self._hm_json('sbt_id')} IN ({','.join('?' * len(ids))})",
                                   (floor, now - HAN_MUC_WINDOW_S, *ids)).fetchone()[0]
        return {"dong_thoi": running, "viec_moi_gio": hour}

    def _hm_sync(self, now: float) -> None:
        """Bộ đếm "mỗi giờ" tăng dần cho đường nhận việc: chỉ đọc các dòng TASK_LEASED mới theo khoá chính (seq) rồi bỏ
        các dòng ra khỏi cửa sổ 60 phút, nên chi phí mỗi lần nhận việc không tăng theo cỡ nhật ký hay số việc trong giờ.
        Chỉ gọi trong giao dịch ghi (claim/claim_many giữ khoá ghi: SQLite BEGIN IMMEDIATE, PostgreSQL khoá tư vấn
        chung), nên mọi dòng seq nhỏ hơn đã được ghi xong trước khi đọc. /gw3/status đếm thẳng bằng SQL, không dùng bộ này."""
        c = getattr(self, "_hm_cache", None)
        start = now - HAN_MUC_WINDOW_S
        if c is None:
            c = self._hm_cache = {"last": self._hm_floor_seq(now) - 1, "heap": [],
                                  "sbt": collections.Counter(), "worker": collections.Counter()}
        rows = self.db.execute("SELECT seq, ts, data FROM audit WHERE seq>? AND event='TASK_LEASED' ORDER BY seq",
                               (c["last"],)).fetchall()
        for r in rows:
            d = json.loads(r["data"])
            if r["ts"] >= start:
                heapq.heappush(c["heap"], (r["ts"], r["seq"], d.get("worker_id"), d.get("sbt_id")))
                c["sbt"][d.get("sbt_id")] += 1
                c["worker"][d.get("worker_id")] += 1
            c["last"] = max(c["last"], r["seq"])
        if not rows:
            m = self.db.execute("SELECT MAX(seq) FROM audit").fetchone()[0]
            if m is not None:
                c["last"] = max(c["last"], m)
        h = c["heap"]
        while h and h[0][0] < start:
            _, _, wid, sid = heapq.heappop(h)
            c["sbt"][sid] -= 1
            c["worker"][wid] -= 1

    def _hm_room(self, w: Any, now: float) -> int | None:
        """Số việc tác nhân còn được nhận theo hạn mức (None = không giới hạn)."""
        scopes = self._hm_scopes(w["sbt_id"], w["branch"])
        if not scopes:
            return None
        self._hm_sync(now)
        c = self._hm_cache
        room = None
        for scope, key, lim in scopes:
            if scope == "nhanh":
                cond, args = "w.branch=?", (key,)
                wids = [r[0] for r in self.db.execute("SELECT worker_id FROM workers WHERE branch=?", (key,))]
                hour = sum(c["worker"][x] for x in wids)
            else:
                ids = [key] if scope == "sbt" else sorted(lim["thanh_vien"])
                cond, args = f"w.sbt_id IN ({','.join('?' * len(ids))})", tuple(ids)
                hour = sum(c["sbt"][x] for x in ids)
            running = self.db.execute(f"SELECT COUNT(*) FROM tasks t JOIN workers w ON w.worker_id=t.lease_owner "
                                      f"WHERE t.status='LEASED' AND {cond}", args).fetchone()[0]
            used = {"dong_thoi": running, "viec_moi_gio": hour}
            for f in _HM_FIELDS:
                if f in lim:
                    r = lim[f] - used[f]
                    room = r if room is None else min(room, r)
        return max(room, 0) if room is not None else None

    def han_muc_status(self) -> dict:
        """Báo cáo hạn mức cho /gw3/status: giới hạn và mức đang dùng của từng phạm vi đã cấu hình."""
        hm = self.han_muc
        if hm is None:
            return {"cau_hinh": False}
        now = self.clock()
        floor = self._hm_floor_seq(now)
        rows = []
        sbts = sorted(set(hm["sbt"]) | ({r["sbt_id"] for r in self.db.execute("SELECT sbt_id FROM workers")}
                                        if hm["mac_dinh_sbt"] else set()))
        items = [("sbt", k, hm["sbt"].get(k) or hm["mac_dinh_sbt"]) for k in sbts]
        items += [("nhanh", k, v) for k, v in sorted(hm["nhanh"].items())]
        items += [("team", k, v) for k, v in sorted(hm["team"].items())]
        for scope, key, lim in items:
            used = self._hm_usage(scope, key, now, floor)
            row = {"pham_vi": scope, "id": key}
            for f in _HM_FIELDS:
                if f in lim:
                    row[f] = {"gioi_han": lim[f], "dang_dung": used[f], "con_lai": max(lim[f] - used[f], 0)}
            if scope == "team":
                row["thanh_vien"] = sorted(lim["thanh_vien"])
            rows.append(row)
        return {"cau_hinh": True, "cua_so_s": HAN_MUC_WINDOW_S,
                "mac_dinh_sbt": hm["mac_dinh_sbt"], "pham_vi": rows}

    def claim(self, worker_id: str, missions: frozenset[str] | set[str] | None = None) -> dict | None:
        """Giao việc phù hợp nhất (cũ nhất, đúng năng lực, đúng nhánh) cho tác nhân; nguyên tử.
        missions: nếu có, chỉ nhận việc thuộc các nhiệm vụ này (quyền execute_approved theo nhiệm vụ)."""
        self._tx()
        try:
            w = self.db.execute("SELECT * FROM workers WHERE worker_id=?", (worker_id,)).fetchone()
            if not w:
                raise GatewayError("Tác nhân chưa đăng ký")
            self._reap_locked()          # P0 F2: tự thu hồi lease quá hạn ngay khi nhận việc, không chờ /gw3/reap
            now = self.clock()
            self.db.execute("UPDATE workers SET last_seen=? WHERE worker_id=?", (now, worker_id))
            held = self.db.execute("SELECT COUNT(*) FROM tasks WHERE status='LEASED' AND lease_owner=?",
                                   (worker_id,)).fetchone()[0]
            if held >= w["max_leases"]:
                self.db.execute("COMMIT")
                return None
            if self._hm_room(w, now) == 0:      # hết hạn mức SBT / nhánh / Team: không giao thêm (xem /gw3/status)
                self.db.execute("COMMIT")
                return None
            caps = json.loads(w["capabilities"])
            marks = ",".join("?" * len(caps)) or "''"
            extra, args = "", ()
            if missions is not None:
                ms = sorted(missions)
                col = "(payload::json->>'mission_key')" if self.db.pg else "json_extract(payload, '$.mission_key')"
                extra = f" AND {col} IN ({','.join('?' * len(ms)) or chr(39) * 2})"
                args = tuple(ms)
            row = self.db.execute(
                f"SELECT * FROM tasks WHERE status='QUEUED' AND not_before<=? AND kind IN ({marks}) "
                f"AND (branch IS NULL OR branch=?){extra} ORDER BY created, task_id LIMIT 1",
                (now, *caps, w["branch"], *args)).fetchone()
            if not row:
                self.db.execute("COMMIT")
                return None
            fence = row["fence"] + 1     # P0 F1: fencing token (như sqz/store.py), tăng mỗi lần giao
            self.db.execute("UPDATE tasks SET status='LEASED', lease_owner=?, lease_until=?, executor=?, "
                            "executor_sbt=?, updated=?, fence=? WHERE task_id=? AND status='QUEUED'",
                            (worker_id, now + self.lease_s, worker_id, w["sbt_id"], now, fence, row["task_id"]))
            self._audit("TASK_LEASED", row["task_id"], {"worker_id": worker_id, "sbt_id": w["sbt_id"],
                                                        "lease_until": now + self.lease_s, "fence": fence})
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return {**dict(row), "payload": json.loads(row["payload"]), "status": "LEASED", "fence": fence}

    def _own_lease(self, task_id: str, worker_id: str, fence: int | None) -> Any:
        r = self.db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if not r:
            raise GatewayError("Không có việc")
        if r["status"] != "LEASED":
            raise _NotLeaseHolder("NOT_LEASED")
        if r["lease_owner"] != worker_id:
            raise _NotLeaseHolder("NOT_LEASE_OWNER")
        if r["lease_until"] < self.clock():
            raise _NotLeaseHolder("LEASE_EXPIRED")
        if fence is None or isinstance(fence, bool) or fence != r["fence"]:
            raise _StaleFence(r["fence"])
        return r

    def _reject_stale(self, task_id: str, worker_id: str, fence, current: int) -> None:
        """Ghi lại lần nộp bị từ chối (giao dịch riêng, sau ROLLBACK) để Evidence thấy được."""
        self._tx()
        try:
            if self._rejection_slot(task_id):
                self._audit("STALE_RESULT_REJECTED", task_id,
                            {"worker_id": worker_id, "fence": fence, "current": current})
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        raise GatewayError(f"STALE_FENCE: fence {fence!r} không phải lần giao hiện tại — từ chối kết quả cũ")

    def record_rejected_result(self, task_id: str, worker_id: str, reason: str, fence=None) -> bool:
        """Ghi một lần nộp kết quả bị từ chối vào chuỗi kiểm toán (giao dịch riêng).

        Chỉ ghi khi việc có thật, để ID bịa không làm phình nhật ký. Không đổi trạng thái việc."""
        self._tx()
        try:
            if not self.db.execute("SELECT 1 FROM tasks WHERE task_id=?", (task_id,)).fetchone():
                self.db.execute("ROLLBACK")
                return False
            ok = self._rejection_slot(task_id)
            if ok:
                self._audit("RESULT_REJECTED", task_id, {"worker_id": worker_id, "reason": reason, "fence": fence})
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return ok

    def _rejection_slot(self, task_id: str) -> bool:
        """Trong giao dịch đang mở: còn được ghi dòng từ chối cho việc này không (giới hạn theo cửa sổ)."""
        since = self.clock() - self.REJECT_WINDOW_S
        n = self.db.execute("SELECT COUNT(*) FROM audit WHERE task_id=? AND event IN (?,?) AND ts>=?",
                            (task_id, *self._REJECT_EVENTS, since)).fetchone()[0]
        if n < self.REJECT_MAX:
            return True
        if not self.db.execute("SELECT 1 FROM audit WHERE task_id=? AND event='REJECTIONS_THROTTLED' AND ts>=?",
                               (task_id, since)).fetchone():
            self._audit("REJECTIONS_THROTTLED", task_id, {"window_s": self.REJECT_WINDOW_S, "max": self.REJECT_MAX})
        return False

    def _reject_not_holder(self, task_id: str, worker_id: str, fence, reason: str) -> None:
        self.record_rejected_result(task_id, worker_id, reason, fence)
        raise GatewayError(f"Tác nhân không giữ lease hợp lệ (hết hạn hoặc không phải chủ) • {reason}")

    def renew(self, task_id: str, worker_id: str, fence: int | None = None) -> dict:
        """Gia hạn lease (heartbeat của bước chạy dài, Temporal V2 gọi định kỳ). Chỉ chủ lease còn hạn, đúng fence;
        lease mới = bây giờ + lease_s (không cộng dồn). Ngừng heartbeat thì lease hết hạn và reap xếp lại như cũ."""
        self._tx()
        try:
            self._own_lease(task_id, worker_id, fence)
            until = self.clock() + self.lease_s
            self.db.execute("UPDATE tasks SET lease_until=?, updated=? WHERE task_id=?", (until, self.clock(), task_id))
            self._audit("LEASE_RENEWED", task_id, {"worker_id": worker_id, "fence": fence, "lease_until": until})
            self.db.execute("COMMIT")
        except _StaleFence as e:
            self.db.execute("ROLLBACK")
            self._reject_stale(task_id, worker_id, fence, e.current)
        except _NotLeaseHolder as e:
            self.db.execute("ROLLBACK")
            self._reject_not_holder(task_id, worker_id, fence, e.reason)
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return {"task_id": task_id, "lease_until": until, "fence": fence}

    def complete(self, task_id: str, worker_id: str, result: dict, fence: int | None = None) -> None:
        """fence: số nhận từ claim(); bắt buộc. Kết quả của lần giao cũ (kể cả cùng worker_id) bị từ chối."""
        self._tx()
        try:
            self._own_lease(task_id, worker_id, fence)
            self.db.execute("UPDATE tasks SET status='REVIEW_REQUIRED', result=?, lease_owner=NULL, lease_until=NULL, "
                            "updated=? WHERE task_id=?", (canonical_json(result), self.clock(), task_id))
            self._audit("TASK_RESULT", task_id, {"worker_id": worker_id, "result_sha256": sha256_of(result),
                                                 "fence": fence})
            self.db.execute("COMMIT")
        except _StaleFence as e:
            self.db.execute("ROLLBACK")
            self._reject_stale(task_id, worker_id, fence, e.current)
        except _NotLeaseHolder as e:
            self.db.execute("ROLLBACK")
            self._reject_not_holder(task_id, worker_id, fence, e.reason)
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    # ---------- đường gộp lô (P6c): cùng luật, cùng sự kiện kiểm toán từng việc, ít giao dịch hơn ----------
    BATCH_MAX = 5000

    def submit_many(self, items: list[dict]) -> list[dict]:
        """Nhận nhiều việc trong một giao dịch. Mỗi mục như submit(): kind, owner_sbt, payload, idem_key?, branch?,
        max_attempts?. Cùng idem_key → trả việc cũ. Cùng nội dung đang chạy → mục đó REJECTED (OVERLAP), các mục
        khác vẫn nhận. Mỗi việc mới có đúng một dòng TASK_SUBMITTED như submit()."""
        if not 1 <= len(items) <= self.BATCH_MAX:
            raise GatewayError(f"Số mục trong 1..{self.BATCH_MAX}")
        prepared = []
        for it in items:
            kind, owner, payload = it["kind"], it["owner_sbt"], it["payload"]
            branch, max_attempts = it.get("branch"), it.get("max_attempts", 3)
            if not owner.isdigit():
                raise GatewayError("owner_sbt phải là ID Số hiện hữu")
            if self.known_ids is not None and not self.known_ids(owner):
                raise GatewayError(f"owner_sbt {owner} không có trong danh mục ID hiện hữu")
            if branch is not None and branch not in BRANCHES:
                raise GatewayError(f"branch phải thuộc {BRANCHES}")
            ck = sha256_of({"kind": kind, "owner": owner, "payload": payload})
            prepared.append((kind, owner, payload, it.get("idem_key") or ck, ck, branch, max_attempts))
        out: list[dict | None] = [None] * len(prepared)
        self._tx()
        try:
            keys = [p[3] for p in prepared]
            old = {}
            for i in range(0, len(keys), 500):
                part = keys[i:i + 500]
                for r in self.db.execute(f"SELECT task_id, idem_key, status FROM tasks WHERE idem_key IN "
                                         f"({','.join('?' * len(part))})", part):
                    old[r["idem_key"]] = r
            cks = sorted({p[4] for p in prepared})
            active = set()
            for i in range(0, len(cks), 500):
                part = cks[i:i + 500]
                active |= {r["content_key"] for r in self.db.execute(
                    f"SELECT content_key FROM tasks WHERE status IN ('QUEUED','LEASED') AND content_key IN "
                    f"({','.join('?' * len(part))})", part)}
            done = set()
            for i in range(0, len(cks), 500):
                part = cks[i:i + 500]
                done |= {r["content_key"] for r in self.db.execute(
                    f"SELECT content_key FROM tasks WHERE status IN {DONE_SQL} AND content_key IN "
                    f"({','.join('?' * len(part))})", part)}
            rows, audits, seen = [], [], {}
            for n, (kind, owner, payload, idem, ck, branch, max_attempts) in enumerate(prepared):
                if idem in old:
                    out[n] = {"task_id": old[idem]["task_id"], "status": old[idem]["status"], "duplicate": True}
                    continue
                if idem in seen:
                    out[n] = {"task_id": seen[idem], "status": "QUEUED", "duplicate": True}
                    continue
                if ck in done:
                    out[n] = {"task_id": None, "status": "REJECTED", "duplicate": False,
                              "error": "ALREADY_DONE: việc cùng nội dung đã xong — không thực thi lại"}
                    continue
                if ck in active:
                    out[n] = {"task_id": None, "status": "REJECTED", "duplicate": False,
                              "error": "OVERLAP: việc cùng nội dung đang chạy — chống chồng chéo"}
                    continue
                now = self.clock()
                tid = "T-" + uuid.UUID(int=int(hashlib.sha256((idem + str(now)).encode()).hexdigest()[:32], 16)).hex[:16]
                rows.append((tid, idem, ck, kind, owner, branch, canonical_json(payload), "QUEUED",
                             max_attempts, now, now, now))
                audits.append(("TASK_SUBMITTED", tid, {"kind": kind, "owner_sbt": owner, "branch": branch,
                                                       "content_key": ck}))
                seen[idem], out[n] = tid, {"task_id": tid, "status": "QUEUED", "duplicate": False}
                active.add(ck)
            self.db.executemany("INSERT INTO tasks(task_id,idem_key,content_key,kind,owner_sbt,branch,payload,status,"
                                "max_attempts,not_before,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            self._audit_many(audits)
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return out  # type: ignore[return-value]

    def claim_many(self, worker_id: str, n: int, missions: frozenset[str] | set[str] | None = None) -> list[dict]:
        """Như claim() nhưng giao tối đa n việc (không vượt max_leases) trong một giao dịch, mỗi việc một fence
        và một dòng TASK_LEASED riêng."""
        if not 1 <= n <= 16:
            raise GatewayError("n trong 1..16")
        self._tx()
        try:
            w = self.db.execute("SELECT * FROM workers WHERE worker_id=?", (worker_id,)).fetchone()
            if not w:
                raise GatewayError("Tác nhân chưa đăng ký")
            self._reap_locked()
            now = self.clock()
            self.db.execute("UPDATE workers SET last_seen=? WHERE worker_id=?", (now, worker_id))
            held = self.db.execute("SELECT COUNT(*) FROM tasks WHERE status='LEASED' AND lease_owner=?",
                                   (worker_id,)).fetchone()[0]
            k = min(n, w["max_leases"] - held)
            room = self._hm_room(w, now)
            if room is not None:
                k = min(k, room)
            if k <= 0:
                self.db.execute("COMMIT")
                return []
            caps = json.loads(w["capabilities"])
            marks = ",".join("?" * len(caps)) or "''"
            extra, args = "", ()
            if missions is not None:
                ms = sorted(missions)
                col = "(payload::json->>'mission_key')" if self.db.pg else "json_extract(payload, '$.mission_key')"
                extra = f" AND {col} IN ({','.join('?' * len(ms)) or chr(39) * 2})"
                args = tuple(ms)
            picked = self.db.execute(
                f"SELECT * FROM tasks WHERE status='QUEUED' AND not_before<=? AND kind IN ({marks}) "
                f"AND (branch IS NULL OR branch=?){extra} ORDER BY created, task_id LIMIT ?",
                (now, *caps, w["branch"], *args, k)).fetchall()
            ups, audits, out = [], [], []
            for row in picked:
                fence = row["fence"] + 1
                ups.append((worker_id, now + self.lease_s, worker_id, w["sbt_id"], now, fence, row["task_id"]))
                audits.append(("TASK_LEASED", row["task_id"], {"worker_id": worker_id, "sbt_id": w["sbt_id"],
                                                               "lease_until": now + self.lease_s, "fence": fence}))
                out.append({**dict(row), "payload": json.loads(row["payload"]), "status": "LEASED", "fence": fence})
            self.db.executemany("UPDATE tasks SET status='LEASED', lease_owner=?, lease_until=?, executor=?, "
                                "executor_sbt=?, updated=?, fence=? WHERE task_id=? AND status='QUEUED'", ups)
            self._audit_many(audits)
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return out

    def complete_many(self, worker_id: str, results: list[tuple[str, dict, int | None]]) -> list[str]:
        """Nộp nhiều kết quả (task_id, result, fence) trong một giao dịch. Mục nào không còn giữ lease hợp lệ hoặc sai
        fence thì đi lại đường complete() riêng sau đó, nên vẫn bị từ chối và ghi kiểm toán như cũ.
        Trả về trạng thái từng mục: REVIEW_REQUIRED hoặc thông báo từ chối."""
        if not 1 <= len(results) <= 16:
            raise GatewayError("Số mục trong 1..16")
        ok_ids, retry, res = set(), [], ["REJECTED"] * len(results)
        self._tx()
        try:
            ids = [t for t, _, _ in results]
            rows = {r["task_id"]: r for r in self.db.execute(
                f"SELECT * FROM tasks WHERE task_id IN ({','.join('?' * len(ids))})", ids)}
            now = self.clock()
            ups, audits = [], []
            for i, (task_id, result, fence) in enumerate(results):
                r = rows.get(task_id)
                good = (r is not None and r["status"] == "LEASED" and r["lease_owner"] == worker_id
                        and r["lease_until"] >= now and fence is not None and not isinstance(fence, bool)
                        and fence == r["fence"] and task_id not in ok_ids)
                if not good:
                    retry.append((i, task_id, result, fence))
                    continue
                ok_ids.add(task_id)
                res[i] = "REVIEW_REQUIRED"
                ups.append((canonical_json(result), now, task_id))
                audits.append(("TASK_RESULT", task_id, {"worker_id": worker_id, "result_sha256": sha256_of(result),
                                                        "fence": fence}))
            self.db.executemany("UPDATE tasks SET status='REVIEW_REQUIRED', result=?, lease_owner=NULL, "
                                "lease_until=NULL, updated=? WHERE task_id=?", ups)
            self._audit_many(audits)
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        for i, task_id, result, fence in retry:
            try:
                self.complete(task_id, worker_id, result, fence=fence)
                res[i] = "REVIEW_REQUIRED"
            except GatewayError as e:
                res[i] = str(e)
        return res

    def fail(self, task_id: str, worker_id: str, error: str, retryable: bool = True, fence: int | None = None) -> str:
        self._tx()
        try:
            r = self._own_lease(task_id, worker_id, fence)
            st = self._retry_or_block(r, error[:500], retryable)
            self._audit("TASK_FAILED", task_id, {"worker_id": worker_id, "error": error[:500], "next": st,
                                                 "fence": fence})
            self.db.execute("COMMIT")
        except _StaleFence as e:
            self.db.execute("ROLLBACK")
            self._reject_stale(task_id, worker_id, fence, e.current)
        except _NotLeaseHolder as e:
            self.db.execute("ROLLBACK")
            self._reject_not_holder(task_id, worker_id, fence, e.reason)
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return st

    def _retry_or_block(self, r: Any, error: str, retryable: bool) -> str:
        attempts = r["attempts"] + 1
        if retryable and attempts < r["max_attempts"]:
            st, nb = "QUEUED", self.clock() + self.backoff_s * 2 ** (attempts - 1)
        else:
            st, nb = "BLOCKED", r["not_before"]
        self.db.execute("SAVEPOINT retry_or_block")   # PostgreSQL huỷ cả giao dịch khi lỗi; điểm lưu giữ phần trước
        try:
            self.db.execute("UPDATE tasks SET status=?, attempts=?, not_before=?, lease_owner=NULL, lease_until=NULL, "
                            "last_error=?, updated=? WHERE task_id=?",
                            (st, attempts, nb, error, self.clock(), r["task_id"]))
            self.db.execute("RELEASE SAVEPOINT retry_or_block")
        except _INTEGRITY:  # đã có bản cùng nội dung đang chạy → không xếp lại bản này
            self.db.execute("ROLLBACK TO SAVEPOINT retry_or_block")
            self.db.execute("RELEASE SAVEPOINT retry_or_block")
            st = "BLOCKED"
            self.db.execute("UPDATE tasks SET status='BLOCKED', attempts=?, lease_owner=NULL, lease_until=NULL, "
                            "last_error=?, updated=? WHERE task_id=?",
                            (attempts, error + " | OVERLAP khi xếp lại", self.clock(), r["task_id"]))
        return st

    def _reap_locked(self) -> int:
        rows = self.db.execute("SELECT * FROM tasks WHERE status='LEASED' AND lease_until<?",
                               (self.clock(),)).fetchall()
        for r in rows:
            st = self._retry_or_block(r, f"LEASE_EXPIRED ({r['lease_owner']})", True)
            self._audit("LEASE_EXPIRED", r["task_id"], {"worker_id": r["lease_owner"], "next": st,
                                                        "fence": r["fence"]})
        return len(rows)

    def reap_expired(self) -> int:
        """Tự phục hồi: lease quá hạn (tác nhân treo/mất kết nối) → xếp lại hoặc BLOCKED.
        claim() cũng tự gọi bước này; /gw3/reap giữ lại cho giám sát."""
        self._tx()
        try:
            n = self._reap_locked()
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return n

    # ---------- giao chủ động (HG 21/12/2026 00:38Z: Gateway chọn tác nhân, kiểm tra trước khi giao) ----------
    def touch(self, worker_id: str) -> bool:
        """Nhịp tim: cập nhật last_seen (không ghi kiểm toán để nhịp tim theo giây không làm phình nhật ký)."""
        n = self.db.execute("UPDATE workers SET last_seen=? WHERE worker_id=?", (self.clock(), worker_id)).rowcount
        return bool(n)

    def workers(self) -> list[dict]:
        """Chỉ đọc: tác nhân đã đăng ký + số lease đang giữ (cho bộ giao việc và giám sát)."""
        rows = self.db.execute("SELECT w.*, (SELECT COUNT(*) FROM tasks t WHERE t.status='LEASED' AND "
                               "t.lease_owner=w.worker_id) AS held FROM workers w ORDER BY w.worker_id").fetchall()
        return [{**dict(r), "capabilities": json.loads(r["capabilities"])} for r in rows]

    def queued(self, limit: int = 100) -> list[dict]:
        """Chỉ đọc: việc QUEUED đã tới giờ chạy, cũ nhất trước."""
        rows = self.db.execute("SELECT * FROM tasks WHERE status='QUEUED' AND not_before<=? "
                               "ORDER BY created, task_id LIMIT ?", (self.clock(), max(1, min(int(limit), 1000))))
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]

    def assign(self, task_id: str, worker_id: str, accept_s: float, meta: dict | None = None) -> dict | None:
        """Giao một việc QUEUED cho đúng một tác nhân đã qua kiểm tra trước khi giao. Nguyên tử: việc đã bị nhận
        hoặc chưa tới giờ → None. Lease ngắn accept_s: tác nhân phải xác nhận nhận việc (accept), nếu không bộ giao
        việc thu hồi và giao Team dự phòng. Ghi TASK_LEASED (để hạn mức đếm đúng) kèm dấu dispatched."""
        self._tx()
        try:
            w = self.db.execute("SELECT * FROM workers WHERE worker_id=?", (worker_id,)).fetchone()
            if not w:
                raise GatewayError("Tác nhân chưa đăng ký")
            now = self.clock()
            row = self.db.execute("SELECT * FROM tasks WHERE task_id=? AND status='QUEUED' AND not_before<=?",
                                  (task_id, now)).fetchone()
            if not row:
                self.db.execute("COMMIT")
                return None
            fence = row["fence"] + 1
            until = now + accept_s
            self.db.execute("UPDATE tasks SET status='LEASED', lease_owner=?, lease_until=?, executor=?, "
                            "executor_sbt=?, updated=?, fence=? WHERE task_id=? AND status='QUEUED'",
                            (worker_id, until, worker_id, w["sbt_id"], now, fence, task_id))
            self._audit("TASK_LEASED", task_id, {"worker_id": worker_id, "sbt_id": w["sbt_id"], "lease_until": until,
                                                 "fence": fence, "dispatched": True, **(meta or {})})
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return {**dict(row), "payload": json.loads(row["payload"]), "status": "LEASED", "fence": fence,
                "lease_until": until, "executor": worker_id, "executor_sbt": w["sbt_id"]}

    def accept(self, task_id: str, worker_id: str, fence: int | None) -> dict:
        """Tác nhân xác nhận đã nhận việc được giao: lease đổi sang thời hạn chạy đầy đủ (lease_s)."""
        self._tx()
        try:
            self._own_lease(task_id, worker_id, fence)
            until = self.clock() + self.lease_s
            self.db.execute("UPDATE tasks SET lease_until=?, updated=? WHERE task_id=?", (until, self.clock(), task_id))
            self._audit("TASK_ACCEPTED", task_id, {"worker_id": worker_id, "fence": fence, "lease_until": until})
            self.db.execute("COMMIT")
        except _StaleFence as e:
            self.db.execute("ROLLBACK")
            self._reject_stale(task_id, worker_id, fence, e.current)
        except _NotLeaseHolder as e:
            self.db.execute("ROLLBACK")
            self._reject_not_holder(task_id, worker_id, fence, e.reason)
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return {"task_id": task_id, "lease_until": until, "fence": fence}

    def release(self, task_id: str, worker_id: str, fence: int, reason: str) -> bool:
        """Trả việc chưa thực hiện về hàng đợi KHÔNG tính lượt thử (tác nhân từ chối hoặc không xác nhận kịp).
        Chỉ đúng chủ lease và đúng fence; fence tăng ở lần giao sau nên kết quả muộn của lần này bị từ chối."""
        self._tx()
        try:
            n = self.db.execute("UPDATE tasks SET status='QUEUED', lease_owner=NULL, lease_until=NULL, updated=? "
                                "WHERE task_id=? AND status='LEASED' AND lease_owner=? AND fence=?",
                                (self.clock(), task_id, worker_id, fence)).rowcount
            if n:
                self._audit("TASK_RELEASED", task_id, {"worker_id": worker_id, "fence": fence, "reason": reason[:200]})
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return bool(n)

    def feedback(self, worker_id: str, limit: int = 50) -> list[dict]:
        """Phản hồi hai chiều: kết quả kiểm chứng độc lập của các việc tác nhân này đã thực hiện (mới nhất trước)."""
        rows = self.db.execute("SELECT r.task_id, r.reviewer_sbt, r.verdict, r.note, r.ts, t.status FROM reviews r "
                               "JOIN tasks t ON t.task_id=r.task_id WHERE t.executor=? ORDER BY r.ts DESC LIMIT ?",
                               (worker_id, max(1, min(int(limit), 500))))
        return [dict(r) for r in rows]

    # ---------- kiểm duyệt độc lập ----------
    def review(self, task_id: str, reviewer_worker: str, verdict: str, note: str = "") -> str:
        if verdict not in ("PASS", "FAIL"):
            raise GatewayError("verdict phải là PASS hoặc FAIL")
        self._tx()
        try:
            r = self.db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            w = self.db.execute("SELECT * FROM workers WHERE worker_id=?", (reviewer_worker,)).fetchone()
            if not r or not w:
                raise GatewayError("Không có việc hoặc người kiểm chưa đăng ký")
            if r["status"] not in ("REVIEW_REQUIRED", "REVIEWED_PASS", "REVIEWED_FAIL"):
                raise GatewayError(f"Việc ở trạng thái {r['status']}, chưa thể kiểm duyệt")
            if reviewer_worker == r["executor"] or w["sbt_id"] in (r["executor_sbt"], r["owner_sbt"]):
                raise GatewayError("Không độc lập: người kiểm thuộc bên thực thi hoặc bên sở hữu")
            self.db.execute("INSERT INTO reviews VALUES(?,?,?,?,?,?)",
                            (task_id, reviewer_worker, w["sbt_id"], verdict, note[:2000], self.clock()))
            verdicts = [x["verdict"] for x in self.db.execute("SELECT verdict FROM reviews WHERE task_id=?", (task_id,))]
            st = "REVIEWED_FAIL" if "FAIL" in verdicts else "REVIEWED_PASS"
            self.db.execute("UPDATE tasks SET status=?, updated=? WHERE task_id=?", (st, self.clock(), task_id))
            self._audit("TASK_REVIEWED", task_id, {"reviewer": reviewer_worker, "reviewer_sbt": w["sbt_id"],
                                                   "verdict": verdict, "status": st})
            self.db.execute("COMMIT")
        except _INTEGRITY as e:
            self.db.execute("ROLLBACK")
            raise GatewayError("Người kiểm này đã kiểm việc này") from e
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return st

    # ---------- giám sát ----------
    def task(self, task_id: str) -> dict:
        r = self.db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if not r:
            raise GatewayError("Không có việc")
        d = dict(r)
        d["payload"] = json.loads(d["payload"])
        d["result"] = json.loads(d["result"]) if d["result"] else None
        d["reviews"] = [dict(x) for x in self.db.execute("SELECT * FROM reviews WHERE task_id=?", (task_id,))]
        return d

    def status(self) -> dict:
        now = self.clock()
        counts = {s: 0 for s in STATUSES}
        for r in self.db.execute("SELECT status, COUNT(*) c FROM tasks GROUP BY status"):
            counts[r["status"]] = r["c"]
        oldest = self.db.execute("SELECT MIN(created) FROM tasks WHERE status='QUEUED'").fetchone()[0]
        expired = self.db.execute("SELECT COUNT(*) FROM tasks WHERE status='LEASED' AND lease_until<?",
                                  (now,)).fetchone()[0]
        workers = self.db.execute("SELECT COUNT(*) FROM workers").fetchone()[0]
        return {"counts": counts, "oldest_queued_age_s": (now - oldest) if oldest else 0.0,
                "expired_leases": expired, "workers": workers, "audit": self.verify_audit(),
                "han_muc": self.han_muc_status(), "self_ack_possible": False,
                "dong_ho": self.clock.trang_thai() if isinstance(self.clock, DongHoCsdl) else {"nguon": "may"},
                "ket_noi": {"tuyen": tuyen_ket_noi(), "gw3_so_ket_noi": 1 if self.db.pg else 0}}

    def list_tasks(self, owner_sbt: str | None = None, limit: int = 200) -> list[dict]:
        """Chỉ đọc: việc mới nhất (của 1 Siêu Bộ Tam nếu có owner_sbt) kèm số lượt kiểm, cho bảng giao/nhận/kiểm chứng."""
        limit = max(1, min(int(limit), 1000))
        sql = ("SELECT t.task_id, t.kind, t.owner_sbt, t.branch, t.status, t.attempts, t.executor, t.executor_sbt,"
               " t.created, t.updated, (SELECT COUNT(*) FROM reviews r WHERE r.task_id=t.task_id) AS reviews"
               " FROM tasks t")
        args: tuple = ()
        if owner_sbt is not None:
            sql += " WHERE t.owner_sbt=?"
            args = (owner_sbt,)
        sql += " ORDER BY t.created DESC, t.task_id LIMIT ?"
        return [dict(r) for r in self.db.execute(sql, args + (limit,))]

    def audit_for(self, task_ids: list[str], limit: int = 200) -> list[dict]:
        """Chỉ đọc: dòng kiểm toán của các việc cho trước (mới nhất trước), làm Evidence cho Văn Phòng SBT."""
        ids = list(dict.fromkeys(task_ids))[:1000]
        if not ids:
            return []
        q = ",".join("?" * len(ids))
        rows = self.db.execute(f"SELECT seq, ts, event, task_id, data, hash FROM audit WHERE task_id IN ({q})"
                               " ORDER BY seq DESC LIMIT ?", (*ids, max(1, min(int(limit), 1000))))
        return [{**dict(r), "data": json.loads(r["data"])} for r in rows]

    # ---------- sao lưu / khôi phục ----------
    def backup(self, dest: str | pathlib.Path) -> dict:
        dest = pathlib.Path(dest)
        if dest.exists():
            raise GatewayError("Tệp sao lưu đã tồn tại — không ghi đè")
        out = sqlite3.connect(str(dest))
        try:
            if self.db.pg:      # PostgreSQL → bản sao lưu là tệp SQLite cùng lược đồ, khôi phục được ở bất kỳ đâu
                out.executescript(SCHEMA)
                with self.db._lock:
                    # Một ảnh chụp nhất quán cho cả bốn bảng: REPEATABLE READ, chỉ đọc, không chặn phần ghi
                    self.db._ensure()
                    self.db._run("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
                    try:
                        snap = {t: self.db._run(f"SELECT * FROM {t}").fetchall() for t in TABLES}
                    finally:
                        self.db._run("ROLLBACK")
                for t, rows in snap.items():
                    if rows:
                        cols = list(rows[0].keys())
                        out.executemany(f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                                        [tuple(r[c] for c in cols) for r in rows])
                out.commit()
            else:
                self.db.conn.backup(out)
        finally:
            out.close()
        digest = hashlib.sha256(dest.read_bytes()).hexdigest()
        pathlib.Path(str(dest) + ".sha256").write_text(f"{digest}  {dest.name}\n", encoding="utf-8")
        self._audit_tx("BACKUP", None, {"file": dest.name, "sha256": digest})
        return {"file": str(dest), "sha256": digest}

    @classmethod
    def restore(cls, backup_file: str | pathlib.Path, new_path: str | pathlib.Path, **kw) -> "Gateway3":
        src, dst = pathlib.Path(backup_file), pathlib.Path(new_path)
        expected = pathlib.Path(str(src) + ".sha256").read_text(encoding="utf-8").split()[0]
        if hashlib.sha256(src.read_bytes()).hexdigest() != expected:
            raise GatewayError("SHA256 bản sao lưu không khớp — từ chối khôi phục")
        if dst.exists():
            raise GatewayError("Đích khôi phục đã tồn tại — không ghi đè")
        shutil.copyfile(src, dst)
        gw = cls(dst, **kw)
        chk = gw.verify_audit()
        if not chk["ok"]:
            raise GatewayError(f"Chuỗi kiểm toán hỏng sau khôi phục: {chk}")
        gw._audit_tx("RESTORED", None, {"from": src.name, "sha256": expected})
        return gw
