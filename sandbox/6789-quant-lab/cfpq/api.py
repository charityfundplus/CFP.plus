"""API dùng chung cho các Team SBT • FastAPI • fail-closed khi thiếu token.

Định dạng Work Order theo mẫu `sqz/api.py` (nhánh pplx/6789-v0.2.1-review-r1), ghi là tương thích cfp-gateway.
Tương thích HUB 69 / Gateway 3.0: CHƯA KIỂM CHỨNG (chưa đọc được kho cfp-gateway).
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
from .models import REGISTRY, TITLES

MAX_PARAM_KEYS = 64


class RunIn(BaseModel):
    owner_id: str = Field(description="ID Số CFP+ hiện hữu của Team gửi (không cấp mới)")
    seed: int = Field(ge=0, le=2**32 - 1)
    params: dict[str, Any] = Field(default_factory=dict)


class WorkOrderIn(BaseModel):
    work_order_id: str = Field(max_length=128)
    source: str = "CMP"
    target: str = "6789"
    task: str  # tên module
    requested_by: str
    seed: int = Field(ge=0, le=2**32 - 1)
    payload: dict[str, Any] = Field(default_factory=dict)


def create_app(token: str | None) -> FastAPI:
    app = FastAPI(title="CFP+ 6789 Quant Lab (SANDBOX)", version=__version__)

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
        return {"models": [{"name": k, "title": TITLES[k], "version": REGISTRY[k].VERSION} for k in REGISTRY]}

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

    return app


def app_from_env() -> FastAPI:
    return create_app(os.getenv("CFPQ_API_TOKEN"))
