"""Tự giám sát • phát hiện lỗi • tự khôi phục an toàn (chỉ Sandbox) • tích luỹ tri thức • đề xuất nâng cấp.

Dựng trên Gateway 3.0 và Backend Siêu Bộ Tam sẵn có (không có lõi giao việc thứ hai).

Hai mức hành động:
1. Hành động an toàn có sẵn (`ACTIONS`, auto_safe=True): không xoá, không ghi đè, không đổi quyền, không gọi mạng.
   Chỉ tự chạy khi `sandbox=True` (biến CFPQ_SANDBOX=1). Ngoài Sandbox: chỉ ghi sự cố và đề xuất.
2. Mọi thay đổi quan trọng (cấu hình, quyền, khôi phục từ bản sao lưu, thêm tác nhân…) chỉ thành ĐỀ XUẤT chờ
   Human Governance. Máy không có đường duyệt đề xuất.
"""

from __future__ import annotations

import pathlib
import shutil
import time
from dataclasses import dataclass
from typing import Any, Callable

from ..core import STATUS
from .knowledge import SEVERITIES, OpsStore

# Ngưỡng mặc định (đổi bằng tham số khi tạo Monitor; thay đổi ngưỡng thật là đề xuất chờ HG)
DEFAULTS = {
    "queue_age_warn_s": 3600.0,      # việc chờ quá 1 giờ
    "worker_stale_s": 1800.0,        # tác nhân im lặng quá 30 phút khi còn việc chờ
    "backup_max_age_s": 86400.0,     # bản sao lưu Gateway 3.0 cũ hơn 24 giờ
    "disk_min_free_mb": 200.0,
    "recur_threshold": 3,            # lặp lại >= 3 lần trong cửa sổ → đề xuất nâng cấp
    "recur_window_s": 86400.0,
}

# Gợi ý đề xuất theo kiểm tra (con người quyết định, máy không áp dụng)
PROPOSAL_RULES = {
    "gw3_expired_leases": ("Tác nhân thực thi hay treo hoặc mất kết nối",
                           "Xem lại sức khoẻ tác nhân thực thi và thời hạn lease (lease_s); cân nhắc thêm tác nhân "
                           "được Human Governance cấp quyền.", "THẤP: thay đổi cấu hình Sandbox"),
    "gw3_queue_age": ("Hàng đợi chậm, việc chờ quá lâu",
                      "Cấp thêm tác nhân thực thi theo ma trận execute_approved (cần HG) hoặc giảm tải giao việc.",
                      "TRUNG BÌNH: cần cấp quyền mới"),
    "gw3_blocked_tasks": ("Có việc bị chặn sau khi hết lượt thử",
                          "Rà soát lỗi đầu vào của các việc BLOCKED; sửa module hoặc dữ liệu giao việc.",
                          "THẤP: chỉ rà soát"),
    "gw3_audit_chain": ("Chuỗi kiểm toán Gateway 3.0 bị hỏng",
                        "Dừng nhận việc mới; khôi phục từ bản sao lưu có SHA256 (Gateway3.restore) vào tệp mới; "
                        "87783 kiểm chứng trước khi dùng lại.", "CAO: khôi phục dữ liệu"),
    "sbt_audit_chain": ("Chuỗi kiểm toán Backend Siêu Bộ Tam bị hỏng",
                        "Dừng ghi; khôi phục cơ sở dữ liệu SBT từ bản sao lưu; 87783 kiểm chứng.",
                        "CAO: khôi phục dữ liệu"),
    "sbt_invariants": ("Vi phạm bất biến 1 ID = 1 Team chủ nhà = 1 Link Mẫu",
                       "Đối chiếu Registry và bản ghi SBT; sửa bằng thay đổi được HG duyệt.", "CAO: dữ liệu Registry"),
    "gw3_backup_freshness": ("Sao lưu Gateway 3.0 không đều",
                             "Đặt lịch sao lưu định kỳ (Task Scheduler / cron) cho CFPQ_OPS_BACKUP_DIR.",
                             "THẤP: lịch chạy"),
    "disk_free": ("Ổ đĩa sắp đầy", "Chuyển sao lưu cũ sang nơi lưu trữ khác (không xoá) hoặc mở rộng ổ đĩa.",
                  "TRUNG BÌNH: có thể phát sinh chi phí — cần HG"),
    "workers_stale": ("Tác nhân im lặng khi còn việc chờ",
                      "Kiểm tra máy/tiến trình tác nhân; khởi động lại trong Sandbox bằng cfp_supervisor.",
                      "THẤP: vận hành"),
    "process_down": ("Tiến trình dịch vụ phải khởi động lại nhiều lần",
                     "Xem nhật ký lỗi khởi động; sửa mã hoặc cấu hình qua thay đổi được HG duyệt.",
                     "TRUNG BÌNH: sửa mã"),
}


@dataclass(frozen=True)
class Action:
    name: str
    title: str
    auto_safe: bool
    run: Callable[["Monitor"], dict]


def _act_reap(m: "Monitor") -> dict:
    n = m.gw.reap_expired()
    return {"ok": True, "requeued_or_blocked": n}


def _act_backup(m: "Monitor") -> dict:
    if m.backup_dir is None:
        return {"ok": False, "reason": "Chưa cấu hình CFPQ_OPS_BACKUP_DIR"}
    if m.gw.path == ":memory:":
        return {"ok": False, "reason": "Gateway 3.0 chạy trong bộ nhớ — không có tệp để sao lưu"}
    m.backup_dir.mkdir(parents=True, exist_ok=True)
    dest = m.backup_dir / f"gw3-{time.strftime('%Y%m%dT%H%M%S', time.gmtime(m.clock()))}-{int(m.clock() * 1000) % 1000:03d}.sqlite"
    out = m.gw.backup(dest)                    # không ghi đè: Gateway3.backup từ chối nếu tệp đã tồn tại
    return {"ok": True, "file": pathlib.Path(out["file"]).name, "sha256": out["sha256"]}


def _act_verify(m: "Monitor") -> dict:
    g = m.gw.verify_audit()
    s = m.sbt_store.verify_audit() if m.sbt_store is not None else {"ok": True, "skipped": True}
    return {"ok": bool(g["ok"] and s["ok"]), "gw3": g, "sbt": s}


ACTIONS: dict[str, Action] = {
    "reap_expired_leases": Action("reap_expired_leases", "Thu hồi lease quá hạn, xếp lại việc", True, _act_reap),
    "backup_gw3": Action("backup_gw3", "Sao lưu Gateway 3.0 (tệp mới + SHA256, không ghi đè)", True, _act_backup),
    "verify_audit": Action("verify_audit", "Kiểm lại chuỗi kiểm toán (chỉ đọc)", True, _act_verify),
}

# Kiểm tra nào có hành động tự khôi phục an toàn
AUTO_FOR = {"gw3_expired_leases": "reap_expired_leases", "gw3_backup_freshness": "backup_gw3"}


class Monitor:
    def __init__(self, gw, ops: OpsStore, sbt_store=None, sandbox: bool = False,
                 backup_dir: str | pathlib.Path | None = None, data_dir: str | pathlib.Path | None = None,
                 clock: Callable[[], float] = time.time, **thresholds: float):
        self.gw = gw
        self.ops = ops
        self.sbt_store = sbt_store
        self.sandbox = bool(sandbox)
        self.backup_dir = pathlib.Path(backup_dir) if backup_dir else None
        self.data_dir = pathlib.Path(data_dir) if data_dir else (
            pathlib.Path(gw.path).resolve().parent if gw.path != ":memory:" else pathlib.Path.cwd())
        self.clock = clock
        unknown = set(thresholds) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"Ngưỡng không tồn tại: {sorted(unknown)}")
        self.t = {**DEFAULTS, **thresholds}

    # ---------- các kiểm tra ----------
    def _checks(self) -> list[dict]:
        out: list[dict] = []

        def add(name: str, sev: str, detail: str, data: dict | None = None) -> None:
            out.append({"name": name, "severity": sev, "detail": detail, "data": data or {}})

        try:
            st = self.gw.status()
        except Exception as e:  # noqa: BLE001 — Gateway không đọc được là sự cố nghiêm trọng
            add("gw3_reachable", "CRITICAL", f"Không đọc được Gateway 3.0: {type(e).__name__}")
            return out
        add("gw3_reachable", "OK", "Gateway 3.0 đọc được", {"counts": st["counts"], "workers": st["workers"]})
        a = st["audit"]
        add("gw3_audit_chain", "OK" if a["ok"] else "CRITICAL",
            f"Chuỗi kiểm toán {a.get('entries', a.get('checked'))} mục" if a["ok"]
            else f"Chuỗi kiểm toán hỏng tại seq {a.get('broken_at_seq')}", a)
        ex = st["expired_leases"]
        add("gw3_expired_leases", "WARN" if ex else "OK", f"{ex} lease quá hạn", {"expired": ex})
        age = st["oldest_queued_age_s"]
        add("gw3_queue_age", "WARN" if age > self.t["queue_age_warn_s"] else "OK",
            f"Việc chờ lâu nhất {age:.0f} giây", {"oldest_queued_age_s": age})
        blk = st["counts"].get("BLOCKED", 0)
        add("gw3_blocked_tasks", "INFO" if blk else "OK", f"{blk} việc BLOCKED", {"blocked": blk})
        if st["counts"].get("QUEUED", 0):
            stale = self.gw.db.execute("SELECT COUNT(*) FROM workers WHERE last_seen<?",
                                       (self.clock() - self.t["worker_stale_s"],)).fetchone()[0]
            alive = st["workers"] - stale
            add("workers_stale", "WARN" if alive == 0 else "OK",
                f"{alive}/{st['workers']} tác nhân còn hoạt động khi có việc chờ", {"alive": alive, "stale": stale})
        else:
            add("workers_stale", "OK", "Không có việc chờ")
        if self.sbt_store is not None:
            try:
                s = self.sbt_store.verify_audit()
                add("sbt_audit_chain", "OK" if s["ok"] else "CRITICAL",
                    f"Chuỗi kiểm toán SBT {s.get('entries')} mục" if s["ok"] else "Chuỗi kiểm toán SBT hỏng", s)
                inv = self.sbt_store.check_all()
                add("sbt_invariants", "OK" if inv["ok"] else "CRITICAL",
                    f"{inv['sbt_count']} Siêu Bộ Tam, bất biến " + ("đạt" if inv["ok"] else "VI PHẠM"),
                    {"sbt_count": inv["sbt_count"], "errors": inv["errors"][:5]})
            except Exception as e:  # noqa: BLE001
                add("sbt_audit_chain", "CRITICAL", f"Không đọc được Backend SBT: {type(e).__name__}")
        if self.backup_dir is not None and self.gw.path != ":memory:":
            files = sorted(self.backup_dir.glob("gw3-*.sqlite")) if self.backup_dir.is_dir() else []
            newest = max((f.stat().st_mtime for f in files), default=None)
            age_b = None if newest is None else self.clock() - newest
            ok = age_b is not None and age_b <= self.t["backup_max_age_s"]
            add("gw3_backup_freshness", "OK" if ok else "WARN",
                "Chưa có bản sao lưu" if newest is None else f"Bản sao lưu mới nhất {age_b:.0f} giây trước",
                {"backups": len(files), "newest_age_s": age_b})
        else:
            add("gw3_backup_freshness", "INFO", "Chưa cấu hình thư mục sao lưu (CFPQ_OPS_BACKUP_DIR)")
        try:
            free_mb = shutil.disk_usage(self.data_dir).free / 1_048_576
            add("disk_free", "WARN" if free_mb < self.t["disk_min_free_mb"] else "OK",
                f"Còn trống {free_mb:.0f} MB", {"free_mb": round(free_mb, 1)})
        except OSError as e:
            add("disk_free", "WARN", f"Không đọc được dung lượng ổ đĩa: {type(e).__name__}")
        return out

    # ---------- một lượt giám sát ----------
    def run(self, auto_recover: bool | None = None) -> dict:
        """Chạy mọi kiểm tra; mở/đóng sự cố; tự khôi phục an toàn (chỉ Sandbox); ghi tri thức; sinh đề xuất."""
        auto = self.sandbox if auto_recover is None else (bool(auto_recover) and self.sandbox)
        results = self._checks()
        actions_taken: list[dict] = []
        new_proposals: list[str] = []
        for r in results:
            if r["severity"] in ("OK", "INFO"):
                cleared = self.ops.clear(r["name"])
                if cleared:
                    r["cleared_incidents"] = cleared
                continue
            inc = self.ops.open_or_bump(r["name"], r["severity"], r["detail"])
            r["incident_id"] = inc["incident_id"]
            act = AUTO_FOR.get(r["name"])
            if act:
                if auto:
                    outcome = self._safe_run(act)
                    actions_taken.append({"check": r["name"], "action": act, "outcome": outcome})
                    self.ops.learn(r["name"], act, bool(outcome.get("ok")), str(outcome)[:500])
                    if outcome.get("ok"):
                        self.ops.mark_recovered(inc["incident_id"], act, outcome)
                        r["auto_recovered"] = True
                    else:
                        self.ops.note_recovery(inc["incident_id"], act, outcome)
                        new_proposals += self._maybe_propose(r, force=True, why="Tự khôi phục thất bại", kind="autofail")
                else:
                    self.ops.note_recovery(inc["incident_id"], act,
                                           {"ok": False, "skipped": "Ngoài Sandbox: chỉ ghi sự cố, không tự sửa"})
            crit = r["severity"] == "CRITICAL"
            new_proposals += self._maybe_propose(r, force=crit, why="Lỗi nghiêm trọng" if crit else "",
                                                 kind="critical" if crit else "recur")
        overall = max((r["severity"] for r in results), key=SEVERITIES.index, default="OK")
        rid = self.ops.record_run(results, overall, self.sandbox)
        return {"run_id": rid, "overall": overall, "sandbox": self.sandbox, "auto_recover": auto,
                "results": results, "actions": actions_taken, "new_proposals": new_proposals,
                "status": STATUS, "self_ack_possible": False}

    def _safe_run(self, name: str) -> dict:
        try:
            return ACTIONS[name].run(self)
        except Exception as e:  # noqa: BLE001 — hành động thất bại được ghi lại, không làm sập giám sát
            return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}

    def _maybe_propose(self, r: dict, force: bool = False, why: str = "", kind: str = "recur") -> list[str]:
        """Một đề xuất cho mỗi (kiểm tra, loại, ngày): không sinh trùng khi lỗi tiếp tục lặp."""
        n = self.ops.recent_occurrences(r["name"], self.t["recur_window_s"])
        if not force and n < self.t["recur_threshold"]:
            return []
        title, rationale, risk = PROPOSAL_RULES.get(
            r["name"], (f"Sự cố lặp lại: {r['name']}", "Rà soát nguyên nhân gốc.", "CHƯA ĐÁNH GIÁ"))
        reason = why or f"Lặp lại {n} lần trong {self.t['recur_window_s'] / 3600:.0f} giờ"
        day = time.strftime("%Y%m%d", time.gmtime(self.clock()))
        p = self.ops.propose(f"{r['name']}:{kind}:{day}", f"{title} • {reason}", rationale,
                             {"check": r["name"], "severity": r["severity"], "detail": r["detail"],
                              "occurrences_in_window": n, "knowledge": self.ops.knowledge_for(
                                  r["name"], AUTO_FOR.get(r["name"], "-"))}, risk)
        return [] if p["duplicate"] else [p["proposal_id"]]

    def recover(self, name: str) -> dict:
        """Chạy tay một hành động an toàn (từ bảng điều phối). Chỉ trong Sandbox."""
        if name not in ACTIONS:
            raise KeyError(name)
        if not self.sandbox:
            raise PermissionError("Ngoài Sandbox: hành động khôi phục chỉ ở dạng đề xuất chờ Human Governance")
        out = self._safe_run(name)
        self.ops.learn("manual", name, bool(out.get("ok")), str(out)[:500])
        return out

    @staticmethod
    def actions() -> list[dict[str, Any]]:
        return [{"name": a.name, "title": a.title, "auto_safe": a.auto_safe} for a in ACTIONS.values()]
