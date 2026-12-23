"""Kho vận hành: sự cố • tri thức tích luỹ • đề xuất nâng cấp • nhật ký nối chuỗi băm (SANDBOX).

Chỉ dùng Python chuẩn + SQLite (một tệp, không phí), chạy như nhau trên Windows, máy chủ riêng và đám mây.

Nguyên tắc Human Governance:
- Máy KHÔNG có đường nào tự duyệt đề xuất. Đề xuất chỉ đổi trạng thái qua `decide()` với token Human Governance
  (kiểm ở tầng API). Duyệt chỉ ghi quyết định (`applied=False`); áp dụng thay đổi là một bước riêng do con người làm.
- Sự cố không bao giờ được "ACK" bởi máy: chỉ OPEN → AUTO_RECOVERED (đã sửa tự động trong Sandbox) hoặc CLEARED
  (kiểm tra sau đó đạt lại). Không xoá dữ liệu: mọi bản ghi giữ lịch sử.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from typing import Any, Callable

from ..core import canonical_json

GENESIS = "0" * 64
SEVERITIES = ("OK", "INFO", "WARN", "CRITICAL")
INCIDENT_STATES = ("OPEN", "AUTO_RECOVERED", "CLEARED")
PROPOSAL_STATES = ("PROPOSED", "APPROVED", "REJECTED")

SCHEMA = """
CREATE TABLE IF NOT EXISTS journal(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, event TEXT NOT NULL, data TEXT NOT NULL,
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS check_runs(
  run_id TEXT PRIMARY KEY, ts REAL NOT NULL, overall TEXT NOT NULL, sandbox INTEGER NOT NULL, results TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS incidents(
  incident_id TEXT PRIMARY KEY, check_name TEXT NOT NULL, severity TEXT NOT NULL, status TEXT NOT NULL,
  first_seen REAL NOT NULL, last_seen REAL NOT NULL, occurrences INTEGER NOT NULL, detail TEXT NOT NULL,
  recovery TEXT, closed_ts REAL);
CREATE INDEX IF NOT EXISTS inc_by_check ON incidents(check_name, status);
CREATE TABLE IF NOT EXISTS occurrences(
  check_name TEXT NOT NULL, ts REAL NOT NULL, severity TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS knowledge(
  check_name TEXT NOT NULL, action TEXT NOT NULL, successes INTEGER NOT NULL, failures INTEGER NOT NULL,
  last_ts REAL NOT NULL, last_outcome TEXT NOT NULL, PRIMARY KEY(check_name, action));
CREATE TABLE IF NOT EXISTS proposals(
  proposal_id TEXT PRIMARY KEY, dedupe_key TEXT NOT NULL UNIQUE, ts REAL NOT NULL, title TEXT NOT NULL,
  rationale TEXT NOT NULL, evidence TEXT NOT NULL, risk TEXT NOT NULL, status TEXT NOT NULL,
  hg_ref TEXT, note TEXT, decided_ts REAL, applied INTEGER NOT NULL DEFAULT 0);
"""


class OpsError(ValueError):
    pass


class OpsStore:
    def __init__(self, path: str = ":memory:", clock: Callable[[], float] = time.time):
        self.path = str(path)
        self.clock = clock
        self._lock = threading.RLock()
        self.db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False, timeout=30)
        self.db.row_factory = sqlite3.Row
        if self.path != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    # ---------- giao dịch + nhật ký ----------
    def _tx(self):
        store = self

        class _T:
            def __enter__(self):
                store._lock.acquire()
                store.db.execute("BEGIN IMMEDIATE")
                return store.db

            def __exit__(self, et, ev, tb):
                try:
                    store.db.execute("ROLLBACK" if et else "COMMIT")
                finally:
                    store._lock.release()
                return False
        return _T()

    def _journal(self, db, event: str, data: dict) -> None:
        row = db.execute("SELECT hash FROM journal ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row["hash"] if row else GENESIS
        ts = self.clock()
        body = canonical_json({"ts": ts, "event": event, "data": data})
        h = hashlib.sha256((prev + body).encode()).hexdigest()
        db.execute("INSERT INTO journal(ts,event,data,prev_hash,hash) VALUES(?,?,?,?,?)",
                   (ts, event, canonical_json(data), prev, h))

    def verify_journal(self) -> dict:
        prev, n = GENESIS, 0
        with self._lock:
            rows = self.db.execute("SELECT * FROM journal ORDER BY seq").fetchall()
        for r in rows:
            body = canonical_json({"ts": r["ts"], "event": r["event"], "data": json.loads(r["data"])})
            if r["prev_hash"] != prev or hashlib.sha256((prev + body).encode()).hexdigest() != r["hash"]:
                return {"ok": False, "broken_at_seq": r["seq"], "checked": n}
            prev, n = r["hash"], n + 1
        return {"ok": True, "entries": n, "head": prev}

    # ---------- lượt kiểm tra ----------
    def record_run(self, results: list[dict], overall: str, sandbox: bool) -> str:
        rid = "R-" + uuid.uuid4().hex[:16]
        with self._tx() as db:
            db.execute("INSERT INTO check_runs VALUES(?,?,?,?,?)",
                       (rid, self.clock(), overall, int(sandbox), canonical_json(results)))
            self._journal(db, "CHECK_RUN", {"run_id": rid, "overall": overall, "sandbox": sandbox,
                                            "checks": {r["name"]: r["severity"] for r in results}})
        return rid

    def last_run(self) -> dict | None:
        with self._lock:
            r = self.db.execute("SELECT * FROM check_runs ORDER BY ts DESC, rowid DESC LIMIT 1").fetchone()
        if not r:
            return None
        return {**dict(r), "sandbox": bool(r["sandbox"]), "results": json.loads(r["results"])}

    # ---------- sự cố ----------
    def open_or_bump(self, check_name: str, severity: str, detail: str) -> dict:
        if severity not in ("WARN", "CRITICAL"):
            raise OpsError("Chỉ WARN/CRITICAL mới mở sự cố")
        now = self.clock()
        with self._tx() as db:
            db.execute("INSERT INTO occurrences VALUES(?,?,?)", (check_name, now, severity))
            r = db.execute("SELECT * FROM incidents WHERE check_name=? AND status='OPEN' "
                           "ORDER BY first_seen DESC LIMIT 1", (check_name,)).fetchone()
            if r:
                sev = severity if SEVERITIES.index(severity) > SEVERITIES.index(r["severity"]) else r["severity"]
                db.execute("UPDATE incidents SET last_seen=?, occurrences=occurrences+1, detail=?, severity=? "
                           "WHERE incident_id=?", (now, detail[:2000], sev, r["incident_id"]))
                iid = r["incident_id"]
            else:
                iid = "I-" + uuid.uuid4().hex[:16]
                db.execute("INSERT INTO incidents VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (iid, check_name, severity, "OPEN", now, now, 1, detail[:2000], None, None))
                self._journal(db, "INCIDENT_OPENED", {"incident_id": iid, "check": check_name, "severity": severity})
        return self.incident(iid)

    def mark_recovered(self, incident_id: str, action: str, outcome: dict) -> dict:
        with self._tx() as db:
            db.execute("UPDATE incidents SET status='AUTO_RECOVERED', recovery=?, closed_ts=? "
                       "WHERE incident_id=? AND status='OPEN'",
                       (canonical_json({"action": action, "outcome": outcome}), self.clock(), incident_id))
            self._journal(db, "INCIDENT_AUTO_RECOVERED", {"incident_id": incident_id, "action": action})
        return self.incident(incident_id)

    def note_recovery(self, incident_id: str, action: str, outcome: dict) -> None:
        """Ghi kết quả hành động (thất bại / bị bỏ qua) mà không đóng sự cố."""
        with self._tx() as db:
            db.execute("UPDATE incidents SET recovery=? WHERE incident_id=?",
                       (canonical_json({"action": action, "outcome": outcome}), incident_id))
            self._journal(db, "RECOVERY_NOTED", {"incident_id": incident_id, "action": action,
                                                 "ok": bool(outcome.get("ok"))})

    def clear(self, check_name: str) -> int:
        """Kiểm tra đạt lại → đóng sự cố OPEN của kiểm tra đó (CLEARED, không phải ACK)."""
        with self._tx() as db:
            rows = db.execute("SELECT incident_id FROM incidents WHERE check_name=? AND status='OPEN'",
                              (check_name,)).fetchall()
            for r in rows:
                db.execute("UPDATE incidents SET status='CLEARED', closed_ts=? WHERE incident_id=?",
                           (self.clock(), r["incident_id"]))
                self._journal(db, "INCIDENT_CLEARED", {"incident_id": r["incident_id"], "check": check_name})
        return len(rows)

    def incident(self, incident_id: str) -> dict:
        with self._lock:
            r = self.db.execute("SELECT * FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
        if not r:
            raise OpsError("Không có sự cố")
        d = dict(r)
        d["recovery"] = json.loads(d["recovery"]) if d["recovery"] else None
        return d

    def incidents(self, status: str | None = None, limit: int = 200) -> list[dict]:
        limit = max(1, min(int(limit), 1000))
        sql, args = "SELECT incident_id FROM incidents", ()
        if status:
            if status not in INCIDENT_STATES:
                raise OpsError(f"status phải thuộc {INCIDENT_STATES}")
            sql, args = sql + " WHERE status=?", (status,)
        with self._lock:
            ids = [r[0] for r in self.db.execute(sql + " ORDER BY last_seen DESC LIMIT ?", args + (limit,))]
        return [self.incident(i) for i in ids]

    def recent_occurrences(self, check_name: str, window_s: float) -> int:
        with self._lock:
            return self.db.execute("SELECT COUNT(*) FROM occurrences WHERE check_name=? AND ts>=?",
                                   (check_name, self.clock() - window_s)).fetchone()[0]

    # ---------- tri thức ----------
    def learn(self, check_name: str, action: str, ok: bool, outcome: str) -> dict:
        now = self.clock()
        with self._tx() as db:
            db.execute("INSERT INTO knowledge VALUES(?,?,?,?,?,?) ON CONFLICT(check_name, action) DO UPDATE SET "
                       "successes=successes+excluded.successes, failures=failures+excluded.failures, "
                       "last_ts=excluded.last_ts, last_outcome=excluded.last_outcome",
                       (check_name, action, int(ok), int(not ok), now, outcome[:500]))
            self._journal(db, "KNOWLEDGE", {"check": check_name, "action": action, "ok": ok})
        return self.knowledge_for(check_name, action)

    def knowledge_for(self, check_name: str, action: str) -> dict:
        with self._lock:
            r = self.db.execute("SELECT * FROM knowledge WHERE check_name=? AND action=?",
                                (check_name, action)).fetchone()
        return dict(r) if r else {"check_name": check_name, "action": action, "successes": 0, "failures": 0}

    def knowledge(self) -> list[dict]:
        with self._lock:
            rows = self.db.execute("SELECT * FROM knowledge ORDER BY last_ts DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            tot = d["successes"] + d["failures"]
            d["success_rate"] = round(d["successes"] / tot, 4) if tot else None
            out.append(d)
        return out

    # ---------- đề xuất nâng cấp (chờ Human Governance) ----------
    def propose(self, dedupe_key: str, title: str, rationale: str, evidence: dict[str, Any], risk: str) -> dict:
        """Tạo đề xuất một lần cho mỗi dedupe_key. Trạng thái khởi đầu luôn là PROPOSED."""
        with self._tx() as db:
            r = db.execute("SELECT proposal_id FROM proposals WHERE dedupe_key=?", (dedupe_key,)).fetchone()
            if r:
                return {**self._proposal(db, r["proposal_id"]), "duplicate": True}
            pid = "P-" + uuid.uuid4().hex[:16]
            db.execute("INSERT INTO proposals(proposal_id,dedupe_key,ts,title,rationale,evidence,risk,status) "
                       "VALUES(?,?,?,?,?,?,?,'PROPOSED')",
                       (pid, dedupe_key, self.clock(), title[:300], rationale[:2000], canonical_json(evidence), risk))
            self._journal(db, "PROPOSAL_CREATED", {"proposal_id": pid, "dedupe_key": dedupe_key})
            return {**self._proposal(db, pid), "duplicate": False}

    def decide(self, proposal_id: str, decision: str, hg_ref: str, note: str = "") -> dict:
        """Ghi quyết định Human Governance. Chỉ được gọi sau khi tầng API đã kiểm X-HG-Token hoặc tài liệu ký cfp-quyet-dinh/1 (cfpq.lo_ky).
        Không áp dụng thay đổi nào (applied luôn False)."""
        if decision not in ("APPROVED", "REJECTED"):
            raise OpsError("decision phải là APPROVED hoặc REJECTED")
        if not hg_ref.strip():
            raise OpsError("Cần mã quyết định Human Governance (hg_ref)")
        with self._tx() as db:
            r = db.execute("SELECT status FROM proposals WHERE proposal_id=?", (proposal_id,)).fetchone()
            if not r:
                raise OpsError("Không có đề xuất")
            if r["status"] != "PROPOSED":
                raise OpsError(f"Đề xuất đã có quyết định {r['status']} — không đổi lại")
            db.execute("UPDATE proposals SET status=?, hg_ref=?, note=?, decided_ts=? WHERE proposal_id=?",
                       (decision, hg_ref[:256], note[:2000], self.clock(), proposal_id))
            self._journal(db, "PROPOSAL_DECIDED", {"proposal_id": proposal_id, "decision": decision,
                                                   "hg_ref": hg_ref[:256]})
            return self._proposal(db, proposal_id)

    def _proposal(self, db, pid: str) -> dict:
        d = dict(db.execute("SELECT * FROM proposals WHERE proposal_id=?", (pid,)).fetchone())
        d["evidence"] = json.loads(d["evidence"])
        d["applied"] = bool(d["applied"])
        return d

    def proposals(self, status: str | None = None) -> list[dict]:
        with self._lock:
            sql, args = "SELECT proposal_id FROM proposals", ()
            if status:
                sql, args = sql + " WHERE status=?", (status,)
            ids = [r[0] for r in self.db.execute(sql + " ORDER BY ts DESC", args)]
            return [self._proposal(self.db, i) for i in ids]

    def summary(self) -> dict:
        with self._lock:
            inc = {s: 0 for s in INCIDENT_STATES}
            for r in self.db.execute("SELECT status, COUNT(*) c FROM incidents GROUP BY status"):
                inc[r["status"]] = r["c"]
            prop = {s: 0 for s in PROPOSAL_STATES}
            for r in self.db.execute("SELECT status, COUNT(*) c FROM proposals GROUP BY status"):
                prop[r["status"]] = r["c"]
            kn = self.db.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0]
        return {"incidents": inc, "proposals": prop, "knowledge_entries": kn, "journal": self.verify_journal()}
