"""Gateway 3.0 • giao việc chủ động theo giây (HG 21/12/2026 00:38Z, mục 1–5, 10).

Bộ giao việc chọn tác nhân cho từng việc QUEUED, sau khi kiểm tra bốn điều kiện trước khi giao:
1. Kết nối: tác nhân có nhịp tim trong `hb_ttl_s` giây gần nhất và chưa bị đánh dấu mất liên lạc.
2. Quyền: đúng nhánh của việc; việc có mission_key thì tác nhân phải có quyền executor của nhiệm vụ đó
   (quyền lấy từ token của chính tác nhân lúc gửi nhịp tim, không cấp quyền mới).
3. Năng lực: loại việc (kind) và các năng lực ghi trong payload.can nằm trong năng lực đã đăng ký.
4. Tài nguyên: còn chỗ lease (max_leases), còn hạn mức (P11), và tài nguyên báo trong nhịp tim đủ yêu cầu
   payload.tai_nguyen (ví dụ {"ram_mb": 512}).

Không giao cho tác nhân mất liên lạc. Thứ tự chọn: Team chủ nhà (cùng ID Số với việc) → dự phòng cùng Chương →
dự phòng cùng Nhóm (5 Nhóm) → dự phòng bất kỳ đủ điều kiện. Việc được giao với lease ngắn `accept_s`: tác nhân
phải xác nhận nhận việc; không xác nhận kịp hoặc từ chối → trả việc (không tính lượt thử), loại tác nhân đó cho
việc này và giao ngay Team dự phòng. Vòng đủ: giao → nhận → thực thi (renew/complete) → kiểm chứng độc lập
(review) → phản hồi về tác nhân (inbox.phan_hoi).

Điều phối theo sự kiện: mỗi nhịp tim, mỗi việc mới, mỗi lần trả việc đều gọi tick() ngay; vòng nền `chay_nen()`
gọi tick() mỗi `chu_ky_s` giây (mặc định 1 giây) để bắt các lần quá hạn. Không có chu kỳ giờ.

Không bao giờ tự ACK; không cấp ID, token hay quyền; không bật Worker thật. Chỉ Sandbox.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Callable

from ..sbt.model import vi_tri
from .core import Gateway3, GatewayError

TIERS = ("chu_nha", "du_phong_chuong", "du_phong_nhom", "du_phong")


class Dispatcher:
    def __init__(self, gw: Gateway3, hb_ttl_s: float = 15.0, accept_s: float = 10.0,
                 clock: Callable[[], float] | None = None, chu_ky_s: float = 0.0):
        """chu_ky_s > 0: vòng nền tick() mỗi chu_ky_s giây, tự bật ở nhịp tim đầu tiên (0 = chỉ theo sự kiện)."""
        if not 0 < accept_s <= gw.lease_s:
            raise GatewayError("accept_s phải trong (0, lease_s]")
        self.gw = gw
        self.hb_ttl_s = hb_ttl_s
        self.accept_s = accept_s
        self.clock = clock or gw.clock
        self.chu_ky_s = chu_ky_s
        self._lock = threading.RLock()
        self._res: dict[str, dict] = {}          # worker_id -> tài nguyên báo trong nhịp tim gần nhất
        self._missions: dict[str, frozenset | None] = {}   # worker_id -> nhiệm vụ executor (None = không giới hạn)
        self._down: set[str] = set()             # mất liên lạc (không xác nhận kịp) cho tới nhịp tim kế tiếp
        self._pending: dict[str, tuple[str, int, float]] = {}   # task_id -> (worker, fence, hạn xác nhận)
        self._excluded: dict[str, set[str]] = {}  # task_id -> tác nhân đã từ chối / quá hạn với việc này
        self._no_team: set[str] = set()          # việc đã ghi NO_ELIGIBLE_TEAM (ghi một lần cho tới khi giao được)
        self.metrics = {"giao": 0, "xac_nhan": 0, "tra_lai": 0, "qua_han": 0, "lease_qua_han": 0, "khong_co_team": 0,
                        "do_tre_giao_ms": []}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---------- nhịp tim ----------
    def heartbeat(self, worker_id: str, tai_nguyen: dict | None = None, missions=None) -> dict:
        """Tác nhân báo còn sống (mỗi vài giây). Trả hộp việc của tác nhân sau khi điều phối ngay."""
        if not self.gw.touch(worker_id):
            raise GatewayError("Tác nhân chưa đăng ký")
        if self.chu_ky_s > 0:
            self.chay_nen(self.chu_ky_s)     # vòng nền theo giây bật khi có tác nhân đầu tiên gửi nhịp tim
        with self._lock:
            self._res[worker_id] = {k: v for k, v in (tai_nguyen or {}).items()
                                    if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool)}
            self._missions[worker_id] = None if missions is None else frozenset(missions)
            self._down.discard(worker_id)
        self.tick()
        return self.inbox(worker_id)

    # ---------- kiểm tra trước khi giao ----------
    def readiness(self, w: dict, task: dict, now: float | None = None) -> dict:
        now = self.clock() if now is None else now
        p = task.get("payload") or {}
        need_caps = {task["kind"], *[c for c in (p.get("can") or []) if isinstance(c, str)]}
        need_res = {k: v for k, v in (p.get("tai_nguyen") or {}).items() if isinstance(v, (int, float))}
        res = self._res.get(w["worker_id"], {})
        mk = p.get("mission_key") or ""
        allowed = self._missions.get(w["worker_id"])
        room = self.gw._hm_room(w, now)
        checks = {
            "ket_noi": (now - w["last_seen"] <= self.hb_ttl_s) and w["worker_id"] not in self._down,
            # Giống hệt /claim: tác nhân bị giới hạn nhiệm vụ chỉ nhận việc CÓ nhiệm vụ nằm trong quyền executor của nó
            # (việc không gắn nhiệm vụ cũng không được giao). Không giới hạn (None) chỉ với operator/P2 như /claim.
            "quyen": (task.get("branch") in (None, w["branch"])) and (allowed is None or (bool(mk) and mk in allowed)),
            "nang_luc": need_caps <= set(w["capabilities"]),
            "tai_nguyen": (w["held"] < w["max_leases"] and room != 0
                           and all(res.get(k, float("-inf")) >= v for k, v in need_res.items())),
        }
        return {"ok": all(checks.values()), **checks}

    @staticmethod
    def tier(owner_sbt: str, sbt_id: str) -> str:
        """Tầng dự phòng theo vị trí trong Registry (quyết định HG 21/12 05:48Z), không theo chữ số đầu: 505 (Nhóm D • V,
        không Chương) và 58 (đặc cách) chỉ khớp Chương/Nhóm khi vị trí ghi trong Registry trùng nhau."""
        if sbt_id == owner_sbt:
            return "chu_nha"
        a, b = vi_tri(owner_sbt), vi_tri(sbt_id)
        if a["chuong"] is not None and a["chuong"] == b["chuong"]:
            return "du_phong_chuong"
        if a["nhom"] is not None and a["nhom"] == b["nhom"]:
            return "du_phong_nhom"
        return "du_phong"

    def choose(self, task: dict, workers: list[dict] | None = None, now: float | None = None) -> dict | None:
        now = self.clock() if now is None else now
        workers = self.gw.workers() if workers is None else workers
        excl = self._excluded.get(task["task_id"], set())
        best = None
        for w in workers:
            # Chỉ giao chủ động cho tác nhân đã gửi nhịp tim tới bộ giao việc (chế độ nhận đẩy). Tác nhân chỉ dùng
            # /claim (chế độ kéo cũ) không bị đổi hành vi.
            if w["worker_id"] not in self._res or w["worker_id"] in excl or not self.readiness(w, task, now)["ok"]:
                continue
            t = self.tier(task["owner_sbt"], w["sbt_id"])
            key = (TIERS.index(t), w["held"], -w["last_seen"], w["worker_id"])
            if best is None or key < best[0]:
                best = (key, w, t)
        return None if best is None else {"worker": best[1], "tier": best[2]}

    # ---------- điều phối ----------
    def _expire(self, now: float) -> int:
        n = 0
        for tid, (wid, fence, until) in list(self._pending.items()):
            if until > now:
                continue
            self._pending.pop(tid, None)
            if self.gw.release(tid, wid, fence, "ACCEPT_TIMEOUT"):
                self._excluded.setdefault(tid, set()).add(wid)
                self._down.add(wid)          # coi là mất liên lạc tới nhịp tim kế tiếp
                self.metrics["qua_han"] += 1
                n += 1
        return n

    def tick(self, limit: int = 200) -> dict:
        """Một lượt điều phối: thu hồi việc giao mà không được xác nhận, thu hồi lease quá hạn (tác nhân đã nhận
        rồi mất liên lạc: 6776 phát hiện 21/12/2026), rồi giao các việc QUEUED. Lease quá hạn đi qua cùng luật
        xếp lại/BLOCKED của Gateway (tính lượt thử, có backoff); fence cũ bị từ chối nên không thực thi trùng."""
        t0 = time.perf_counter()
        with self._lock:
            now = self.clock()
            expired = self._expire(now)
            reaped = self.gw.reap_expired()
            self.metrics["lease_qua_han"] += reaped
            given = 0
            if not self._res:                    # chưa có tác nhân nhận đẩy: không làm gì thêm
                return {"giao": 0, "qua_han_thu_hoi": expired, "lease_qua_han": reaped,
                        "ms": round((time.perf_counter() - t0) * 1000, 2)}
            workers = self.gw.workers()
            for task in self.gw.queued(limit):
                c = self.choose(task, workers, now)
                if c is None:
                    if task["task_id"] not in self._no_team:
                        self._no_team.add(task["task_id"])
                        self.metrics["khong_co_team"] += 1
                        self.gw._audit_tx("NO_ELIGIBLE_TEAM", task["task_id"],
                                          {"owner_sbt": task["owner_sbt"], "kind": task["kind"],
                                           "excluded": sorted(self._excluded.get(task["task_id"], set()))})
                    continue
                w = c["worker"]
                a = self.gw.assign(task["task_id"], w["worker_id"], self.accept_s,
                                   {"tier": c["tier"], "checks": "ket_noi,quyen,nang_luc,tai_nguyen"})
                if a is None:
                    continue
                self._no_team.discard(task["task_id"])
                self._pending[task["task_id"]] = (w["worker_id"], a["fence"], now + self.accept_s)
                w["held"] += 1
                given += 1
                self.metrics["giao"] += 1
                self.metrics["do_tre_giao_ms"].append(round((now - task["created"]) * 1000, 1))
                del self.metrics["do_tre_giao_ms"][:-1000]
        return {"giao": given, "qua_han_thu_hoi": expired, "lease_qua_han": reaped,
                "ms": round((time.perf_counter() - t0) * 1000, 2)}

    def submit(self, *a, **k) -> dict:
        """Nhận việc rồi điều phối ngay (không chờ chu kỳ)."""
        r = self.gw.submit(*a, **k)
        self.tick()
        return {**r, "task": self.gw.task(r["task_id"])["status"]}

    # ---------- phía tác nhân: nhận / từ chối / hộp việc ----------
    def accept(self, task_id: str, worker_id: str, fence: int) -> dict:
        r = self.gw.accept(task_id, worker_id, fence)
        with self._lock:
            self._pending.pop(task_id, None)
            self.metrics["xac_nhan"] += 1
        return r

    def decline(self, task_id: str, worker_id: str, fence: int, reason: str = "") -> dict:
        ok = self.gw.release(task_id, worker_id, fence, "DECLINED: " + reason)
        if not ok:
            raise GatewayError("Không trả được: tác nhân không giữ việc này với fence đó")
        with self._lock:
            self._pending.pop(task_id, None)
            self._excluded.setdefault(task_id, set()).add(worker_id)
            self.metrics["tra_lai"] += 1
        self.tick()
        t = self.gw.task(task_id)
        return {"task_id": task_id, "status": t["status"], "executor": t["executor"] if t["status"] == "LEASED" else None}

    def inbox(self, worker_id: str) -> dict:
        rows = self.gw.db.execute("SELECT task_id, kind, owner_sbt, fence, lease_until, payload FROM tasks "
                                  "WHERE status='LEASED' AND lease_owner=? ORDER BY created", (worker_id,)).fetchall()
        giao = [{"task_id": r["task_id"], "kind": r["kind"], "owner_sbt": r["owner_sbt"], "fence": r["fence"],
                 "lease_until": r["lease_until"], "payload": json.loads(r["payload"]),
                 "can_xac_nhan": r["task_id"] in self._pending} for r in rows]
        return {"worker_id": worker_id, "viec": giao, "phan_hoi": self.gw.feedback(worker_id, 20)}

    def report(self) -> dict:
        lat = sorted(self.metrics["do_tre_giao_ms"])
        pct = (lambda q: lat[min(len(lat) - 1, int(q * len(lat)))] if lat else None)
        now = self.clock()
        ws = self.gw.workers()
        return {**{k: v for k, v in self.metrics.items() if k != "do_tre_giao_ms"},
                "do_tre_giao_ms": {"p50": pct(0.5), "p95": pct(0.95), "so_mau": len(lat)},
                "cho_xac_nhan": len(self._pending),
                "tac_nhan": {"tong": len(ws), "lien_lac": sum((now - w["last_seen"] <= self.hb_ttl_s)
                                                               and w["worker_id"] not in self._down for w in ws)},
                "hb_ttl_s": self.hb_ttl_s, "accept_s": self.accept_s, "self_ack_possible": False}

    # ---------- vòng nền theo giây ----------
    def chay_nen(self, chu_ky_s: float = 1.0) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def loop():
            while not self._stop.wait(chu_ky_s):
                try:
                    self.tick()
                except Exception:      # pragma: no cover - vòng nền không được chết vì một lượt lỗi
                    pass
        self._thread = threading.Thread(target=loop, name="gw3-dispatch", daemon=True)
        self._thread.start()

    def dung(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
