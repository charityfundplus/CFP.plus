"""6788 • Kiểm tuyến liên lạc SI AI qua Gateway 3.0 (HG 21/12/2026 05:25Z mục 5, 05:28Z, 05:32Z).

Một tuyến SI AI chỉ được công nhận HOẠT ĐỘNG khi chứng minh đủ sáu bước bằng kết quả thật, không dựa trên báo cáo:
  1. ket_noi    tác nhân gửi nhịp tim bằng token của chính nó và nhận lại hộp việc (liên lạc chiều về)
  2. giao       bên giao việc tạo một việc thử có số ngẫu nhiên (nonce, seed) gắn đúng nhiệm vụ của tuyến
  3. nhan       việc được giao cho đúng tác nhân của tuyến và tác nhân xác nhận nhận việc (accept, fence)
  4. thuc_thi   tác nhân chạy việc; kết quả phải khớp giá trị tính lại độc lập từ seed (không tin lời tác nhân)
  5. tra        tác nhân nộp kết quả, việc chuyển REVIEW_REQUIRED (liên lạc chiều đi)
  6. kiem_chung người kiểm thuộc Siêu Bộ Tam khác tính lại và chấm PASS/FAIL; phản hồi về tới hộp việc tác nhân
Thiếu một bước = chưa công nhận. Tuyến chưa kết nối (bước 1 trượt) thì KHÔNG giao việc vào tuyến đó.

Chỉ dùng API Gateway 3.0 hiện hữu (không thêm đường, không cấp token, ID hay quyền, không tự ACK). Token đọc từ biến
môi trường do người vận hành đặt; không bao giờ ghi token vào Evidence. Client là bất kỳ đối tượng có .get/.post kiểu
httpx (TestClient trong thử cục bộ, httpx.Client(base_url=...) khi chạy trên Sandbox).
"""
from __future__ import annotations

import hashlib
import json
import secrets
import time
from typing import Any, Callable

BUOC = ("ket_noi", "giao", "nhan", "thuc_thi", "tra", "kiem_chung")
XONG = ("REVIEW_REQUIRED", "REVIEWED_PASS", "REVIEWED_FAIL", "FAILED", "DEAD")


def gia_tri_selftest(seed: int) -> int:
    """Tính lại độc lập kết quả việc thử selftest (cùng công thức của Gateway 3.0, viết lại ở đây để không dựa vào
    module của bên thực thi)."""
    return (seed * 6364136223846793005 + 1442695040888963407) % 2**64


def _bearer(tok: str | None) -> dict:
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def _js(r) -> Any:
    try:
        return r.json()
    except Exception:
        return None


def _ma(r) -> int:
    return int(getattr(r, "status_code", 0))


class TacNhanCucBo:
    """Bộ chuyển của tác nhân chạy cùng tiến trình (dùng cho thử cục bộ và cho tuyến máy như Lenovo/VPS khi được
    duyệt). Làm đúng phần của tác nhân: nhịp tim → nhận việc → accept → chạy → nộp kết quả. Có thể cấu hình hỏng
    (sai kết quả, không xác nhận) để chứng minh bộ kiểm không công nhận tuyến hỏng."""

    def __init__(self, worker_id: str, token: str, sai_ket_qua: bool = False, khong_nhan: bool = False):
        self.worker_id, self._tok = worker_id, token
        self.sai_ket_qua, self.khong_nhan = sai_ket_qua, khong_nhan

    def __call__(self, c, task_id: str) -> None:
        h = _bearer(self._tok)
        box = _js(c.post(f"/gw3/workers/{self.worker_id}/heartbeat", json={}, headers=h)) or {}
        viec = [v for v in box.get("viec", []) if v.get("task_id") == task_id]
        if not viec or self.khong_nhan:
            return
        v = viec[0]
        if _ma(c.post(f"/gw3/tasks/{task_id}/accept", json={"worker_id": self.worker_id, "fence": v["fence"]},
                      headers=h)) != 200:
            return
        seed = (v.get("payload") or {}).get("seed")
        val = gia_tri_selftest(seed) + (1 if self.sai_ket_qua else 0)
        out = {"value": val}
        res = {"model": "selftest", "outputs": out, "all_checks_pass": True,
               "output_sha256": hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()}
        c.post(f"/gw3/tasks/{task_id}/result", json={"worker_id": self.worker_id, "fence": v["fence"], "result": res},
               headers=h)


class TacNhanMCP:
    """Phần của tác nhân đi qua cổng MCP /gw3/mcp (cách Claude, ChatGPT, Perplexity, Grok, Gemini CLI, Copilot,
    agent Notion gọi): tools/call nhan_viec → xac_nhan_viec → nop_ket_qua. Chứng minh kênh MCP chạy đủ vòng."""

    def __init__(self, token: str, duong: str = "/gw3/mcp"):
        self._tok, self.duong, self._n = token, duong, 0

    def goi(self, c, ten: str, args: dict) -> dict:
        self._n += 1
        r = c.post(self.duong, json={"jsonrpc": "2.0", "id": self._n, "method": "tools/call",
                                     "params": {"name": ten, "arguments": args}}, headers=_bearer(self._tok))
        res = (_js(r) or {}).get("result") or {}
        return {"loi": res.get("isError", True), **(res.get("structuredContent") or {})}

    def __call__(self, c, task_id: str) -> None:
        box = self.goi(c, "nhan_viec", {})
        viec = [v for v in box.get("viec", []) if v.get("task_id") == task_id]
        if not viec:
            return
        v = viec[0]
        if self.goi(c, "xac_nhan_viec", {"task_id": task_id, "fence": v["fence"]})["loi"]:
            return
        out = {"value": gia_tri_selftest((v.get("payload") or {}).get("seed"))}
        res = {"model": "selftest", "outputs": out, "all_checks_pass": True, "kenh": "mcp",
               "output_sha256": hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()}
        self.goi(c, "nop_ket_qua", {"task_id": task_id, "fence": v["fence"], "result": res})


def kiem_tuyen(c, tuyen: dict, *, token_tac_nhan: str | None, token_giao: str | None, token_kiem: str | None,
               token_doc: str | None, tac_nhan: Callable | None = None, han_s: float = 60.0,
               clock: Callable[[], float] = time.time, ngu: Callable[[float], None] = time.sleep,
               nhip_s: float = 1.0) -> dict:
    """Kiểm một tuyến. `tuyen`: agent_id, sbt_id (Siêu Bộ Tam của việc), branch, mission_key, kiem_id (tác nhân kiểm
    chứng, Siêu Bộ Tam khác). `tac_nhan`: hàm làm phần của tác nhân (thử cục bộ); None = tác nhân thật tự làm
    trên Sandbox, bộ kiểm chỉ quan sát tới hạn `han_s`. Trả Evidence không chứa token."""
    t0 = clock()
    ev: dict = {"tuyen": tuyen.get("ten", tuyen["agent_id"]), "agent_id": tuyen["agent_id"],
                "sbt_id": tuyen["sbt_id"], "branch": tuyen["branch"], "mission_key": tuyen.get("mission_key"),
                "buoc": {b: {"dat": False} for b in BUOC}, "ket_luan": "CHUA_KET_NOI", "giao_viec": False,
                "bat_dau": t0}

    def ghi(b, dat, **kw):
        ev["buoc"][b] = {"dat": bool(dat), "t_s": round(clock() - t0, 3), **kw}

    # 1. kết nối: phải có token của chính tác nhân và nhịp tim trả 200 (không giao vào tuyến chưa có liên lạc)
    if not token_tac_nhan:
        ghi("ket_noi", False, ly_do="chưa có token tác nhân (chờ gói duyệt Human Governance)")
        return _ket(ev, clock, t0)
    r = c.post(f"/gw3/workers/{tuyen['agent_id']}/heartbeat", json={}, headers=_bearer(token_tac_nhan))
    if _ma(r) != 200:
        ghi("ket_noi", False, ma=_ma(r), ly_do="nhịp tim bị từ chối hoặc không tới được Gateway")
        return _ket(ev, clock, t0)
    ghi("ket_noi", True, ma=200)

    # 2. giao việc thử, có nonce: không thể trả lời trước hay chép từ lần khác
    nonce = secrets.token_hex(8)
    seed = secrets.randbelow(2**31)
    body = {"kind": "selftest", "owner_sbt": tuyen["sbt_id"], "seed": seed, "branch": tuyen["branch"],
            "params": {"kiem_tuyen": nonce}, "idem_key": f"kiem-tuyen-{nonce}"}
    if tuyen.get("mission_key"):
        body["mission_key"] = tuyen["mission_key"]
    r = c.post("/gw3/tasks", json=body, headers=_bearer(token_giao))
    tid = (_js(r) or {}).get("task_id")
    if _ma(r) != 200 or not tid:
        ghi("giao", False, ma=_ma(r), ly_do="Gateway không nhận việc thử")
        return _ket(ev, clock, t0)
    ev["giao_viec"] = True
    ev["task_id"], ev["nonce"], ev["seed"] = tid, nonce, seed
    ghi("giao", True)

    # 3–5. tác nhân làm phần của mình (cục bộ) hoặc bộ kiểm chờ tác nhân thật làm, quan sát bằng quyền đọc
    if tac_nhan is not None:
        tac_nhan(c, tid)
    t = {}
    while True:
        t = _js(c.get(f"/gw3/tasks/{tid}", headers=_bearer(token_doc))) or {}
        if t.get("status") in XONG or clock() - t0 >= han_s:
            break
        ngu(nhip_s)
    ev["trang_thai_cuoi"] = t.get("status")
    nhan = t.get("executor") == tuyen["agent_id"] and (t.get("fence") or 0) >= 1 and t.get("status") in XONG
    ghi("nhan", nhan, executor=t.get("executor"))
    out = ((t.get("result") or {}).get("outputs") or {}).get("value")
    khop = out == gia_tri_selftest(seed)
    ghi("thuc_thi", nhan and khop, gia_tri_dung=khop)
    ghi("tra", nhan and t.get("status") == "REVIEW_REQUIRED")
    if not ev["buoc"]["tra"]["dat"]:
        return _ket(ev, clock, t0)

    # 6. kiểm chứng độc lập: người kiểm tự tính lại từ seed, không đọc lời khai của tác nhân
    verdict = "PASS" if khop else "FAIL"
    r = c.post(f"/gw3/tasks/{tid}/review", json={"reviewer_worker": tuyen["kiem_id"], "verdict": verdict,
                                                  "note": f"6788 kiem tuyen: tinh lai tu seed, nonce {nonce}"},
               headers=_bearer(token_kiem))
    st = (_js(r) or {}).get("status")
    ghi("kiem_chung", _ma(r) == 200 and st == "REVIEWED_PASS", ma=_ma(r), status=st, verdict=verdict)
    if ev["buoc"]["kiem_chung"]["dat"]:          # phản hồi phải về tới hộp việc của tác nhân (liên lạc hai chiều)
        box = _js(c.post(f"/gw3/workers/{tuyen['agent_id']}/heartbeat", json={},
                         headers=_bearer(token_tac_nhan))) or {}
        ve = any(p.get("task_id") == tid and p.get("verdict") == "PASS" for p in box.get("phan_hoi", []))
        ev["buoc"]["kiem_chung"]["phan_hoi_ve_tac_nhan"] = ve
        ev["buoc"]["kiem_chung"]["dat"] = ve
    return _ket(ev, clock, t0)


def _ket(ev: dict, clock, t0) -> dict:
    dat = [b for b in BUOC if ev["buoc"][b]["dat"]]
    if len(dat) == len(BUOC):
        ev["ket_luan"] = "HOAT_DONG"
    elif not ev["buoc"]["ket_noi"]["dat"]:
        ev["ket_luan"] = "CHUA_KET_NOI"
    else:
        ev["ket_luan"] = "CHUA_DAT:" + next(b for b in BUOC if not ev["buoc"][b]["dat"])
    ev["tong_s"] = round(clock() - t0, 3)
    ev.pop("bat_dau", None)
    s = json.dumps(ev, sort_keys=True, ensure_ascii=False)
    if "cfpa_" in s or "Bearer" in s:              # không bao giờ để lọt token vào Evidence
        raise RuntimeError("Evidence chứa chuỗi giống token: dừng, không ghi")
    return ev
