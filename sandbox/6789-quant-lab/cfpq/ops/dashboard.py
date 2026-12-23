"""Bảng điều phối CFP+ (web nhẹ, một trang, không thư viện ngoài, không CDN) trên Backend chung.

- Trang `/ops/` chỉ là khung giao diện: không chứa dữ liệu hay bí mật. Dữ liệu nạp qua `/ops/api/*` bằng token vận hành
  (CFPQ_API_TOKEN) mà người dùng dán vào trang; token chỉ lưu trong sessionStorage của tab.
- Giao việc đi qua API sẵn có `/sbt/{ID}/gw3/tasks` bằng token riêng của tác nhân (phạm vi propose) — bảng điều phối
  không có đường ghi việc riêng, không vượt quyền của Backend.
- Khôi phục chỉ các hành động an toàn, chỉ trong Sandbox. Quyết định đề xuất của Human Governance đi qua tài liệu ký
  cfp-quyet-dinh/1 (Lô 26, `POST /ops/api/proposals/{id}/decision-signed`, cùng khóa và sổ chống phát lại của lô ký),
  không cần CFPQ_HG_TOKEN. Cổng X-HG-Token cũ còn giữ cho tương thích: bỏ trống CFPQ_HG_TOKEN thì đóng (503).
- Đường dẫn trong trang đều tương đối, nên chạy được khi gắn dưới tiền tố (ví dụ /sbt-api của Diễn đàn).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import pathlib
from typing import Callable

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from ..core import STATUS
from .knowledge import OpsError, OpsStore
from .monitor import Monitor

_HTML_FILE = pathlib.Path(__file__).with_name("dashboard.html")


def _page() -> tuple[str, str]:
    html = _HTML_FILE.read_text(encoding="utf-8")
    start = html.index("<script>") + len("<script>")
    script = html[start:html.index("</script>", start)]
    digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()
    csp = (f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; connect-src 'self'; "
           "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return html, csp


class SignedDecisionIn(BaseModel):
    lo_b64: str = Field(min_length=4, max_length=90_000)
    sig: str = Field(min_length=40, max_length=8192)


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    hg_ref: str = Field(min_length=1, max_length=256)
    note: str = Field(default="", max_length=2000)


def build_ops_router(monitor: Monitor, ops: OpsStore, token: str | None, hg_token: str | None,
                     kinds: Callable[[], list[str]], version: str, lo_ky=None) -> APIRouter:
    r = APIRouter()

    def op_auth(authorization: str = Header(default="")) -> None:
        if not token:
            raise HTTPException(503, "Chưa cấu hình CFPQ_API_TOKEN — từ chối (fail-closed)")
        supplied = authorization.removeprefix("Bearer ").strip()
        if not supplied or not hmac.compare_digest(supplied, token):
            raise HTTPException(401, "Token vận hành không hợp lệ")

    def hg_auth(x_hg_token: str = Header(default="")) -> None:
        if not hg_token:
            raise HTTPException(503, "Cổng Human Governance chưa cấu hình (CFPQ_HG_TOKEN) — đóng")
        if not x_hg_token or not hmac.compare_digest(x_hg_token, hg_token):
            raise HTTPException(403, "X-HG-Token không hợp lệ")

    def ops_err(fn, *a, **k):
        try:
            return fn(*a, **k)
        except OpsError as e:
            raise HTTPException(409, str(e)) from e

    @r.get("/ops", include_in_schema=False)
    def ops_redirect() -> RedirectResponse:
        return RedirectResponse("ops/", status_code=307)          # tương đối: giữ tiền tố khi được gắn

    @r.get("/ops/", response_class=HTMLResponse)
    def ops_page() -> HTMLResponse:
        html, csp = _page()
        return HTMLResponse(html, headers={"Content-Security-Policy": csp, "X-Content-Type-Options": "nosniff",
                                           "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})

    @r.get("/ops/api/overview", dependencies=[Depends(op_auth)])
    def overview() -> dict:
        st = monitor.gw.status()
        last = ops.last_run()
        return {"status": STATUS, "version": version, "sandbox": monitor.sandbox,
                "auto_recover": monitor.sandbox, "gateway": st, "ops": ops.summary(),
                "last_check": None if last is None else {k: last[k] for k in ("run_id", "ts", "overall")},
                "hg_gate_open": bool(hg_token), "hg_lo_ky_configured": bool(lo_ky and (lo_ky()[1] or {}).get("bien_ky")), "self_ack_possible": False,
                "actions": Monitor.actions(), "kinds": sorted(kinds())}

    @r.get("/ops/api/tasks", dependencies=[Depends(op_auth)])
    def tasks(owner_sbt: str | None = None, limit: int = 200) -> dict:
        if owner_sbt is not None and not owner_sbt.isdigit():
            raise HTTPException(422, "owner_sbt phải là ID Số")
        return {"tasks": monitor.gw.list_tasks(owner_sbt, limit)}

    @r.get("/ops/api/tasks/{task_id}", dependencies=[Depends(op_auth)])
    def task(task_id: str) -> dict:
        from ..gw3 import GatewayError
        try:
            return monitor.gw.task(task_id)
        except GatewayError as e:
            raise HTTPException(404, str(e)) from e

    @r.get("/ops/api/incidents", dependencies=[Depends(op_auth)])
    def incidents(status: str | None = None) -> dict:
        return {"incidents": ops_err(ops.incidents, status)}

    @r.get("/ops/api/knowledge", dependencies=[Depends(op_auth)])
    def knowledge() -> dict:
        return {"knowledge": ops.knowledge()}

    @r.get("/ops/api/proposals", dependencies=[Depends(op_auth)])
    def proposals(status: str | None = None) -> dict:
        return {"proposals": ops.proposals(status)}

    @r.get("/ops/api/checks/last", dependencies=[Depends(op_auth)])
    def last_check() -> dict:
        return {"last": ops.last_run()}

    @r.post("/ops/api/checks/run", dependencies=[Depends(op_auth)])
    def run_checks() -> dict:
        return monitor.run()

    @r.post("/ops/api/recover/{action}", dependencies=[Depends(op_auth)])
    def recover(action: str) -> dict:
        try:
            return {"action": action, "outcome": monitor.recover(action)}
        except KeyError as e:
            raise HTTPException(404, f"Không có hành động {action!r}") from e
        except PermissionError as e:
            raise HTTPException(403, str(e)) from e

    @r.post("/ops/api/proposals/{proposal_id}/decision", dependencies=[Depends(hg_auth)])
    def decide(proposal_id: str, body: DecisionIn) -> dict:
        """Ghi quyết định Human Governance. Không áp dụng thay đổi (applied=False)."""
        return ops_err(ops.decide, proposal_id, body.decision, body.hg_ref, body.note)

    @r.post("/ops/api/proposals/{proposal_id}/decision-signed", dependencies=[Depends(op_auth)])
    def decide_signed(proposal_id: str, body: SignedDecisionIn) -> dict:
        """Quyết định Human Governance bằng tài liệu ký cfp-quyet-dinh/1 (không cần CFPQ_HG_TOKEN). Không áp dụng thay đổi."""
        authz, cfg = lo_ky() if lo_ky else (None, None)
        if authz is None or not cfg:
            raise HTTPException(503, "Backend chưa bật xác thực tác nhân và cổng lô ký — đóng")
        from ..api import b64_tai_lieu, loi_lo_ky_http
        from ..lo_ky import ap_quyet_dinh_ky

        def ghi(pid, decision, hg_ref, note):
            return ops.decide(pid, decision, hg_ref, note)
        return loi_lo_ky_http(ap_quyet_dinh_ky, authz, b64_tai_lieu(body.lo_b64), body.sig, cfg["bien_ky"], cfg["bien_ph"],
                              cfg["moi_truong"], ghi, proposal_id)

    @r.get("/ops/api/journal/verify", dependencies=[Depends(op_auth)])
    def journal() -> dict:
        return ops.verify_journal()

    return r
