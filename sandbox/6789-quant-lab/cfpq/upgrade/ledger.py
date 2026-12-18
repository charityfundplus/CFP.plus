"""Sổ tri thức 366 ngày • chỉ ghi thêm (append-only) • nối chuỗi băm.

Loại bản ghi:
  EVIDENCE   — một bằng chứng năng lực: chủ thể (ID Siêu Bộ Tam), nhánh, chiều năng lực, mô tả, SHA256 hiện vật
  VERIFY     — một lần kiểm chứng độc lập: người kiểm, Siêu Bộ Tam của người kiểm, lớp, PASS/FAIL, ngày vòng
  REVOKE     — thu hồi bằng chứng (không xoá; bằng chứng hết hiệu lực từ đây)
  HG_APPROVE — Human Governance phê duyệt cấp cao (7–9) cho một chiều năng lực
Không có thao tác xoá hay sửa. Ngày tính theo giờ Việt Nam (UTC+7), chỉ số ngày 1..366 trong năm.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import pathlib
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from ..core import ModelError, canonical_json

VN = timezone(timedelta(hours=7))
LAYERS = ("code", "test", "data", "domain", "safety", "ethics")
BRANCHES = ("6789", "6788", "6776")
DIMENSIONS = {
    "tri_thuc": "Tri thức",
    "nghien_cuu": "Năng lực nghiên cứu",
    "tu_duy": "Phương pháp tư duy",
    "thuat_toan": "Thuật toán",
    "cong_cu": "Công cụ",
    "tu_van_hanh": "Khả năng tự vận hành",
    "tu_phat_hien": "Tự phát hiện lỗi",
    "tu_phuc_hoi": "Tự phục hồi",
}
_ID = re.compile(r"^[0-9]{1,256}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
GENESIS = "0" * 64


def day_of_366(ts: datetime) -> int:
    """Chỉ số ngày trong chu kỳ 366 ngày theo giờ Việt Nam (1..366)."""
    return ts.astimezone(VN).timetuple().tm_yday


@dataclass
class Ledger:
    entries: list[dict] = field(default_factory=list)

    @property
    def head(self) -> str:
        return self.entries[-1]["hash"] if self.entries else GENESIS

    def _append(self, kind: str, body: dict, ts: datetime) -> dict:
        rec = {"seq": len(self.entries) + 1, "kind": kind, "ts": ts.astimezone(VN).isoformat(),
               "day": day_of_366(ts), **body}
        rec["prev"] = self.head
        rec["hash"] = hashlib.sha256((self.head + canonical_json(rec)).encode()).hexdigest()
        self.entries.append(rec)
        return rec

    def verify_chain(self) -> bool:
        prev = GENESIS
        for e in self.entries:
            body = {k: v for k, v in e.items() if k != "hash"}
            if e["prev"] != prev or hashlib.sha256((prev + canonical_json(body)).encode()).hexdigest() != e["hash"]:
                return False
            prev = e["hash"]
        return True

    def get(self, seq: int) -> dict:
        if not 1 <= seq <= len(self.entries):
            raise ModelError("Không có bản ghi")
        return self.entries[seq - 1]

    # ---------- ghi ----------
    def add_evidence(self, subject: str, branch: str, dimension: str, claim: str, artifact_sha256: str,
                     submitted_by: str, ts: datetime) -> dict:
        if not _ID.match(subject):
            raise ModelError("subject phải là ID Số hiện hữu")
        if branch not in BRANCHES or dimension not in DIMENSIONS:
            raise ModelError("Nhánh hoặc chiều năng lực không hợp lệ")
        if not _SHA.match(artifact_sha256):
            raise ModelError("artifact_sha256 phải là SHA256 (64 ký tự hex) của hiện vật kiểm chứng được")
        if not claim.strip():
            raise ModelError("Thiếu mô tả bằng chứng")
        return self._append("EVIDENCE", {"subject": subject, "branch": branch, "dimension": dimension,
                                         "claim": claim[:1000], "artifact_sha256": artifact_sha256,
                                         "submitted_by": submitted_by}, ts)

    def verify(self, evidence_seq: int, verifier: str, verifier_sbt: str, layer: str, verdict: str,
               ts: datetime, note: str = "", session: str = "") -> dict:
        ev = self.get(evidence_seq)
        if ev["kind"] != "EVIDENCE":
            raise ModelError("Chỉ kiểm chứng được bản ghi EVIDENCE")
        if layer not in LAYERS or verdict not in ("PASS", "FAIL"):
            raise ModelError("Lớp hoặc kết luận không hợp lệ")
        if not _ID.match(verifier_sbt):
            raise ModelError("verifier_sbt phải là ID Số")
        if verifier_sbt == ev["subject"] or verifier == ev["submitted_by"]:
            raise ModelError("Không độc lập: người kiểm thuộc chủ thể hoặc là người nộp bằng chứng")
        if any(e["kind"] == "VERIFY" and e["evidence"] == evidence_seq and e["verifier"] == verifier
               and e["layer"] == layer for e in self.entries):
            raise ModelError("Người kiểm đã kiểm lớp này của bằng chứng này")
        body = {"evidence": evidence_seq, "verifier": verifier, "verifier_sbt": verifier_sbt,
                "layer": layer, "verdict": verdict, "round": ts.astimezone(VN).date().isoformat(), "note": note[:500]}
        if session:
            body["session"] = session  # định danh phiên: KHÔNG phải ID Số
        return self._append("VERIFY", body, ts)

    def revoke(self, evidence_seq: int, by: str, reason: str, ts: datetime) -> dict:
        if self.get(evidence_seq)["kind"] != "EVIDENCE":
            raise ModelError("Chỉ thu hồi được EVIDENCE")
        return self._append("REVOKE", {"evidence": evidence_seq, "by": by, "reason": reason[:500]}, ts)

    def hg_approve(self, subject: str, branch: str, dimension: str, level: int, hg_key: str, ts: datetime) -> dict:
        """Chỉ Human Governance: cần khoá CFPQ_HG_TOKEN do con người giữ (hợp nhất 18/12: một khoá HG duy nhất cho
        toàn Backend, trước đây là CFPQ_HG_KEY). Hệ thống không tự tạo được bản ghi này."""
        expected = os.getenv("CFPQ_HG_TOKEN", "")
        if not expected or not hmac.compare_digest(hg_key, expected):
            raise ModelError("Thiếu hoặc sai khoá Human Governance — từ chối")
        if not 7 <= level <= 9:
            raise ModelError("Phê duyệt Human Governance chỉ dùng cho cấp 7–9")
        return self._append("HG_APPROVE", {"subject": subject, "branch": branch, "dimension": dimension,
                                           "level": level}, ts)


def save_jsonl(ledger: Ledger, path: str | pathlib.Path) -> str:
    """Ghi sổ ra JSONL (tệp mới; không ghi đè). Trả về SHA256 của tệp."""
    p = pathlib.Path(path)
    if p.exists():
        raise ModelError("Tệp đã tồn tại — không ghi đè (sổ chỉ ghi thêm; lưu bản mới với tên mới)")
    p.write_text("".join(canonical_json(e) + "\n" for e in ledger.entries), encoding="utf-8")
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_jsonl(path: str | pathlib.Path) -> Ledger:
    led = Ledger([json.loads(x) for x in pathlib.Path(path).read_text(encoding="utf-8").splitlines() if x.strip()])
    if not led.verify_chain():
        raise ModelError("Chuỗi băm của sổ bị hỏng — từ chối nạp")
    return led
