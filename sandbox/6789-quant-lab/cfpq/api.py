"""API dùng chung cho các Team SBT • FastAPI • fail-closed khi thiếu token.

Định dạng Work Order theo mẫu `sqz/api.py` (nhánh pplx/6789-v0.2.1-review-r1), ghi là tương thích cfp-gateway.
Hợp đồng cfp-gateway 0.5.7 (main @ f530739): xem `gateway_adapter.py`. "Gateway 3.0": NOT VERIFIED (không tìm thấy).
Không có endpoint giao dịch, không gọi API trả phí, không truy cập mạng.
"""

from __future__ import annotations

import hmac
import os
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from . import __version__
from .core import STATUS, ModelError, check_owner_id
from .domains import PROPOSED_CHAPTER, TITLES as DOMAIN_TITLES
from .gateway_adapter import ALL_MODELS as REGISTRY, GATEWAY_CONTRACT, handle_work_order
from .models import TITLES as FINANCE_TITLES

TITLES = {**FINANCE_TITLES, **DOMAIN_TITLES}

MAX_PARAM_KEYS = 64


class RunIn(BaseModel):
    owner_id: str = Field(description="ID Số CFP+ hiện hữu của Team gửi (không cấp mới)")
    seed: int = Field(ge=0, le=2**32 - 1)
    params: dict[str, Any] = Field(default_factory=dict)


class Gw3WorkerIn(BaseModel):
    worker_id: str = Field(min_length=1, max_length=128)
    sbt_id: str = Field(pattern=r"^[0-9]{1,256}$")
    branch: str = Field(pattern="^(6789|6788|6776)$")
    capabilities: list[str] = Field(max_length=64)
    max_leases: int = Field(default=1, ge=1, le=16)


class Gw3TaskIn(BaseModel):
    kind: str
    owner_sbt: str = Field(pattern=r"^[0-9]{1,256}$")
    seed: int = Field(ge=0, le=2**32 - 1)
    params: dict[str, Any] = Field(default_factory=dict)
    idem_key: str | None = Field(default=None, max_length=128)
    branch: str | None = Field(default=None, pattern="^(6789|6788|6776)$")


class Gw3ResultIn(BaseModel):
    worker_id: str
    result: dict[str, Any] | None = None
    error: str | None = Field(default=None, max_length=2000)


class Gw3ReviewIn(BaseModel):
    reviewer_worker: str
    verdict: str = Field(pattern="^(PASS|FAIL)$")
    note: str = Field(default="", max_length=2000)


class WorkOrderIn(BaseModel):
    work_order_id: str = Field(max_length=128)
    source: str = "CMP"
    target: str = "6789"
    task: str  # tên module
    requested_by: str
    seed: int = Field(ge=0, le=2**32 - 1)
    payload: dict[str, Any] = Field(default_factory=dict)


def create_app(token: str | None, gw3_path: str = ":memory:", upgrade_service=None) -> FastAPI:
    from .gw3 import Gateway3, GatewayError, KINDS, run_once

    app = FastAPI(title="CFP+ 6789 Quant Lab (SANDBOX)", version=__version__)
    gw = Gateway3(gw3_path)
    svc = upgrade_service
    if svc is not None and svc.gw is None:
        svc.gw = gw

    def auth(authorization: str = Header(default="")) -> None:
        if not token:
            raise HTTPException(503, "Chưa cấu hình CFPQ_API_TOKEN — từ chối (fail-closed)")
        supplied = authorization.removeprefix("Bearer ").strip()
        if not supplied or not hmac.compare_digest(supplied, token):
            raise HTTPException(401, "Token không hợp lệ")

    def _run(name: str, owner: str, seed: int, params: dict) -> dict:
        if name not in REGISTRY:
            raise HTTPException(404, f"Không có module {name!r}")
        if len(params) > MAX_PARAM_KEYS:
            raise HTTPException(422, "Quá nhiều tham số")
        try:
            check_owner_id(owner)
            out = REGISTRY[name].run(params, seed)
        except ModelError as e:
            raise HTTPException(422, str(e)) from e
        out["owner_id"] = owner
        return out

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "status": STATUS, "version": __version__, "live_trading": False}

    @app.get("/models", dependencies=[Depends(auth)])
    def models() -> dict:
        return {"models": [{"name": k, "title": TITLES[k], "version": REGISTRY[k].VERSION,
                            "domain": getattr(REGISTRY[k], "DOMAIN", "finance"),
                            "proposed_chapter": PROPOSED_CHAPTER.get(k, "3 Ba Quỹ / 7 Doanh Nghiệp (đề xuất)"),
                            "compute_class": "CLASSICAL"} for k in REGISTRY]}

    @app.post("/gateway/execute", dependencies=[Depends(auth)])
    def gateway_execute(body: dict[str, Any]) -> dict:
        """Nhận nguyên Work Order của cfp-gateway, trả ExecutorResult (status REVIEW_REQUIRED hoặc BLOCKED)."""
        return handle_work_order(body)

    @app.get("/gateway/contract", dependencies=[Depends(auth)])
    def gateway_contract() -> dict:
        return GATEWAY_CONTRACT

    @app.post("/models/{name}/run", dependencies=[Depends(auth)])
    def run(name: str, body: RunIn) -> dict:
        return _run(name, body.owner_id, body.seed, body.params)

    @app.post("/work-order", dependencies=[Depends(auth)])
    def work_order(body: WorkOrderIn) -> dict:
        if body.target != "6789":
            raise HTTPException(422, "target phải là 6789")
        res = _run(body.task, body.requested_by, body.seed, body.payload)
        return {"work_order_id": body.work_order_id, "source": body.source, "target": body.target,
                "ack": "NOT_SELF_ACK • HUMAN GOVERNANCE REVIEW REQUIRED", "result": res}

    # ---------- Công thức nâng cấp 87788 (chỉ đọc) ----------
    @app.get("/upgrade/formula", dependencies=[Depends(auth)])
    def upgrade_formula() -> dict:
        from .upgrade import DIMENSIONS, LAYERS, requirements
        return {"dimensions": DIMENSIONS, "layers": list(LAYERS),
                "levels": {L: requirements(L) for L in range(1, 10)}, "status": "DRAFT • HUMAN GOVERNANCE REVIEW REQUIRED"}

    @app.get("/upgrade/guard/{action}", dependencies=[Depends(auth)])
    def upgrade_guard(action: str, tests_before: bool | None = None, tests_after: bool | None = None) -> dict:
        from .upgrade import classify
        return classify(action, tests_before, tests_after)

    # ---------- Backend 87788: ghi qua token riêng từng tác nhân (X-Agent-Token) ----------
    from datetime import datetime, timezone

    def _svc():
        if svc is None:
            raise HTTPException(503, "Chưa cấu hình sổ 87788 (CFPQ_UPGRADE_DB)")
        return svc

    def _u(fn, *a):
        try:
            return fn(*a)
        except ModelError as e:
            raise HTTPException(403 if ("quyền" in str(e) or "độc lập" in str(e) or "Token" in str(e)) else 422,
                                str(e)) from e

    @app.post("/upgrade/evidence", dependencies=[Depends(auth)])
    def up_evidence(body: dict[str, Any], x_agent_token: str = Header(default="")) -> dict:
        s = _svc()
        return _u(s.submit_evidence, x_agent_token, str(body.get("subject", "")), str(body.get("branch", "")),
                  str(body.get("dimension", "")), str(body.get("claim", "")), str(body.get("artifact_sha256", "")),
                  datetime.now(timezone.utc))

    @app.post("/upgrade/verify", dependencies=[Depends(auth)])
    def up_verify(body: dict[str, Any], x_agent_token: str = Header(default="")) -> dict:
        s = _svc()
        return _u(s.verify, x_agent_token, int(body.get("evidence_seq", 0)), str(body.get("layer", "")),
                  str(body.get("verdict", "")), datetime.now(timezone.utc), str(body.get("note", "")))

    @app.post("/upgrade/revoke", dependencies=[Depends(auth)])
    def up_revoke(body: dict[str, Any], x_agent_token: str = Header(default="")) -> dict:
        s = _svc()
        return _u(s.revoke, x_agent_token, int(body.get("evidence_seq", 0)), str(body.get("reason", "")),
                  datetime.now(timezone.utc))

    @app.get("/upgrade/profile/{subject}", dependencies=[Depends(auth)])
    def up_profile(subject: str) -> dict:
        return _svc().profile(subject)

    @app.get("/upgrade/integrity", dependencies=[Depends(auth)])
    def up_integrity() -> dict:
        return _svc().integrity()

    # ---------- Gateway 3.0 (sandbox candidate) ----------
    def _g(fn, *a, **k):
        try:
            return fn(*a, **k)
        except GatewayError as e:
            raise HTTPException(409, str(e)) from e

    @app.post("/gw3/workers", dependencies=[Depends(auth)])
    def gw3_worker(body: Gw3WorkerIn) -> dict:
        unknown = set(body.capabilities) - set(KINDS)
        if unknown:
            raise HTTPException(422, f"Năng lực không tồn tại: {sorted(unknown)}")
        _g(gw.register_worker, body.worker_id, body.sbt_id, body.branch, body.capabilities, body.max_leases)
        return {"ok": True}

    @app.post("/gw3/tasks", dependencies=[Depends(auth)])
    def gw3_submit(body: Gw3TaskIn) -> dict:
        if body.kind not in KINDS:
            raise HTTPException(404, f"Không có module {body.kind!r}")
        return _g(gw.submit, body.kind, body.owner_sbt, {"seed": body.seed, "params": body.params},
                  body.idem_key, body.branch)

    @app.post("/gw3/workers/{worker_id}/run-once", dependencies=[Depends(auth)])
    def gw3_run_once(worker_id: str) -> dict:
        return _g(run_once, gw, worker_id) or {"idle": True}

    @app.post("/gw3/workers/{worker_id}/claim", dependencies=[Depends(auth)])
    def gw3_claim(worker_id: str) -> dict:
        return _g(gw.claim, worker_id) or {"idle": True}

    @app.post("/gw3/tasks/{task_id}/result", dependencies=[Depends(auth)])
    def gw3_result(task_id: str, body: Gw3ResultIn) -> dict:
        if body.error is not None:
            return {"status": _g(gw.fail, task_id, body.worker_id, body.error)}
        _g(gw.complete, task_id, body.worker_id, body.result or {})
        return {"status": "REVIEW_REQUIRED"}

    @app.post("/gw3/tasks/{task_id}/review", dependencies=[Depends(auth)])
    def gw3_review(task_id: str, body: Gw3ReviewIn) -> dict:
        return {"status": _g(gw.review, task_id, body.reviewer_worker, body.verdict, body.note)}

    @app.get("/gw3/tasks/{task_id}", dependencies=[Depends(auth)])
    def gw3_task(task_id: str) -> dict:
        return _g(gw.task, task_id)

    @app.post("/gw3/reap", dependencies=[Depends(auth)])
    def gw3_reap() -> dict:
        return {"requeued_or_blocked": gw.reap_expired()}

    @app.get("/gw3/status", dependencies=[Depends(auth)])
    def gw3_status() -> dict:
        return gw.status()

    return app


def app_from_env() -> FastAPI:
    return create_app(os.getenv("CFPQ_API_TOKEN"), os.getenv("CFPQ_GW3_DB", ":memory:"))
