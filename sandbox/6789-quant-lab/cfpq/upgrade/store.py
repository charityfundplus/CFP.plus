"""Sổ tri thức bền vững (SQLite) • chống sửa/xoá ở tầng CSDL • neo đầu chuỗi chống thay thế toàn bộ lịch sử.

Ba lớp bảo vệ:
  1. Chuỗi băm từng bản ghi (Ledger.verify_chain) — phát hiện sửa một bản ghi.
  2. Trigger SQLite chặn UPDATE/DELETE trên bảng sổ và bảng neo — sổ chỉ ghi thêm ở tầng lưu trữ.
  3. NEO (anchor): (seq, head) được ghi riêng và công bố ra ngoài (commit Git, báo cáo 87783/505). Kẻ viết lại toàn bộ
     lịch sử và tính lại chuỗi vẫn qua được lớp 1, nhưng không khớp các neo đã công bố → bị phát hiện.
     Neo có thể kèm HMAC bằng khoá CFPQ_ANCHOR_KEY do Human Governance/505 giữ (tác nhân không có khoá).
Phục hồi: sao lưu tệp + SHA256; khôi phục vào đường dẫn mới và chỉ chấp nhận khi chuỗi + mọi neo đều khớp.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import shutil
import sqlite3
from datetime import datetime

from ..core import ModelError, canonical_json
from .ledger import Ledger

SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger(seq INTEGER PRIMARY KEY, hash TEXT NOT NULL UNIQUE, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS anchors(seq INTEGER NOT NULL, head TEXT NOT NULL, ts TEXT NOT NULL, mac TEXT,
                                   witness TEXT NOT NULL, PRIMARY KEY(seq, witness));
CREATE TRIGGER IF NOT EXISTS ledger_no_update BEFORE UPDATE ON ledger BEGIN SELECT RAISE(ABORT, 'ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS ledger_no_delete BEFORE DELETE ON ledger BEGIN SELECT RAISE(ABORT, 'ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS anchors_no_update BEFORE UPDATE ON anchors BEGIN SELECT RAISE(ABORT, 'anchors are append-only'); END;
CREATE TRIGGER IF NOT EXISTS anchors_no_delete BEFORE DELETE ON anchors BEGIN SELECT RAISE(ABORT, 'anchors are append-only'); END;
"""


def _mac(seq: int, head: str) -> str | None:
    key = os.getenv("CFPQ_ANCHOR_KEY", "")
    return hmac.new(key.encode(), f"{seq}:{head}".encode(), hashlib.sha256).hexdigest() if key else None


class PersistentLedger(Ledger):
    """Ledger có lưu bền; mọi ghi qua _append đều vào SQLite trong cùng giao dịch."""

    def __init__(self, path: str | pathlib.Path):
        super().__init__([])
        self.path = str(path)
        self.db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.entries = [json.loads(r[0]) for r in self.db.execute("SELECT body FROM ledger ORDER BY seq")]
        rep = self.integrity()
        if not rep["ok"]:
            raise ModelError(f"Sổ không toàn vẹn khi mở: {rep}")

    def _append(self, kind, body, ts):
        rec = super()._append(kind, body, ts)
        try:
            self.db.execute("INSERT INTO ledger VALUES(?,?,?)", (rec["seq"], rec["hash"], canonical_json(rec)))
        except Exception:
            self.entries.pop()
            raise
        return rec

    @classmethod
    def from_jsonl(cls, jsonl: str | pathlib.Path, db_path: str | pathlib.Path) -> "PersistentLedger":
        """Nạp sổ đã xuất (vd do bên xây dựng bàn giao) vào CSDL MỚI; chỉ nhận khi chuỗi băm toàn vẹn."""
        if pathlib.Path(db_path).exists():
            raise ModelError("CSDL đích đã tồn tại — không ghi đè")
        src = [json.loads(x) for x in pathlib.Path(jsonl).read_text(encoding="utf-8").splitlines() if x.strip()]
        if not Ledger(src).verify_chain():
            raise ModelError("Chuỗi băm của tệp nhập bị hỏng — từ chối")
        led = cls(db_path)
        for rec in src:
            led.db.execute("INSERT INTO ledger VALUES(?,?,?)", (rec["seq"], rec["hash"], canonical_json(rec)))
            led.entries.append(rec)
        return led

    # ---------- neo ----------
    def anchor(self, witness: str, ts: datetime) -> dict:
        """Ghi neo đầu chuỗi hiện tại. witness = nơi công bố (vd 'git:<commit>', '87783', '505')."""
        if not self.entries:
            raise ModelError("Sổ rỗng, chưa thể neo")
        seq, head = len(self.entries), self.head
        a = {"seq": seq, "head": head, "ts": ts.isoformat(), "mac": _mac(seq, head), "witness": witness[:200]}
        self.db.execute("INSERT INTO anchors VALUES(?,?,?,?,?)", (seq, head, a["ts"], a["mac"], a["witness"]))
        return a

    def anchors(self) -> list[dict]:
        return [dict(zip(("seq", "head", "ts", "mac", "witness"), r))
                for r in self.db.execute("SELECT * FROM anchors ORDER BY seq, witness")]

    def integrity(self, external_anchors: list[dict] | None = None) -> dict:
        """Kiểm chuỗi + mọi neo nội bộ + neo bên ngoài (nếu được cung cấp, vd từ báo cáo đã công bố)."""
        if not self.verify_chain():
            return {"ok": False, "reason": "CHAIN_BROKEN"}
        key_set = bool(os.getenv("CFPQ_ANCHOR_KEY"))
        for a in (self.anchors() if hasattr(self, "db") else []) + list(external_anchors or []):
            s = int(a["seq"])
            if s > len(self.entries) or self.entries[s - 1]["hash"] != a["head"]:
                return {"ok": False, "reason": "ANCHOR_MISMATCH", "anchor": a}
            if key_set and a.get("mac") and not hmac.compare_digest(a["mac"], _mac(s, a["head"])):
                return {"ok": False, "reason": "ANCHOR_MAC_INVALID", "anchor": a}
        return {"ok": True, "entries": len(self.entries), "head": self.head,
                "anchors": len(self.anchors()) + len(external_anchors or [])}

    # ---------- sao lưu / khôi phục ----------
    def backup(self, dest: str | pathlib.Path) -> dict:
        dest = pathlib.Path(dest)
        if dest.exists():
            raise ModelError("Tệp sao lưu đã tồn tại — không ghi đè")
        out = sqlite3.connect(str(dest))
        try:
            self.db.backup(out)
        finally:
            out.close()
        d = hashlib.sha256(dest.read_bytes()).hexdigest()
        pathlib.Path(str(dest) + ".sha256").write_text(f"{d}  {dest.name}\n", encoding="utf-8")
        return {"file": str(dest), "sha256": d, "head": self.head, "entries": len(self.entries)}

    @classmethod
    def restore(cls, backup_file, new_path, external_anchors: list[dict] | None = None) -> "PersistentLedger":
        src, dst = pathlib.Path(backup_file), pathlib.Path(new_path)
        exp = pathlib.Path(str(src) + ".sha256").read_text(encoding="utf-8").split()[0]
        if hashlib.sha256(src.read_bytes()).hexdigest() != exp:
            raise ModelError("SHA256 bản sao lưu không khớp — từ chối khôi phục")
        if dst.exists():
            raise ModelError("Đích khôi phục đã tồn tại — không ghi đè")
        shutil.copyfile(src, dst)
        led = cls(dst)
        rep = led.integrity(external_anchors)
        if not rep["ok"]:
            raise ModelError(f"Bản khôi phục không khớp neo đã công bố: {rep}")
        return led
