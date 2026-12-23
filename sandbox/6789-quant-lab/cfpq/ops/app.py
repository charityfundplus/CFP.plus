"""Gắn lớp điều phối/tự giám sát vào Backend chung (cfpq.api.create_app) mà không xây lõi thứ hai.

Chạy giống nhau trên Windows, máy chủ riêng và đám mây: chỉ cần Python + các gói của Backend. Cấu hình qua biến môi trường:

| Biến | Ý nghĩa |
| --- | --- |
| CFPQ_API_TOKEN, CFPQ_SBT_DB, CFPQ_GW3_DB, CFPQ_REPO_ROOT, CFPQ_HG_TOKEN | như Backend (cfpq.api.app_from_env) |
| CFPQ_OPS_DB | tệp SQLite của kho vận hành (mặc định: ops.sqlite cạnh CFPQ_GW3_DB, hoặc bộ nhớ) |
| CFPQ_SANDBOX | "1" mới bật tự khôi phục an toàn; mặc định TẮT (chỉ cảnh báo + đề xuất) |
| CFPQ_OPS_BACKUP_DIR | thư mục sao lưu Gateway 3.0 (tệp mới + SHA256, không ghi đè) |

Khởi chạy: `uvicorn cfpq.ops.app:app_from_env --factory --host 127.0.0.1 --port 8765`
"""

from __future__ import annotations

import os
import pathlib

from fastapi import FastAPI

from .. import __version__
from .dashboard import build_ops_router
from .knowledge import OpsStore
from .monitor import Monitor


def attach_ops(app: FastAPI, token: str | None, ops_db: str = ":memory:", sandbox: bool = False,
               hg_token: str | None = None, backup_dir: str | None = None, **thresholds: float) -> FastAPI:
    gw = getattr(app.state, "gw3", None)
    if gw is None:
        raise RuntimeError("Ứng dụng không có app.state.gw3 — cần Backend cfpq.api.create_app")
    from ..gw3 import KINDS
    ops = OpsStore(ops_db)
    mon = Monitor(gw, ops, getattr(app.state, "sbt_store", None), sandbox=sandbox, backup_dir=backup_dir,
                  **thresholds)
    app.state.ops_store = ops
    app.state.ops_monitor = mon
    app.include_router(build_ops_router(mon, ops, token, hg_token, lambda: list(KINDS), __version__,
                                        lo_ky=lambda: (getattr(app.state, "agent_auth", None), getattr(app.state, "hg_lo_ky", None))))
    return app


def _default_ops_db() -> str:
    gw3 = os.getenv("CFPQ_GW3_DB", ":memory:")
    if gw3 == ":memory:":
        return ":memory:"
    return str(pathlib.Path(gw3).resolve().with_name("ops.sqlite"))


def app_from_env() -> FastAPI:
    from ..api import app_from_env as core_from_env
    app = core_from_env()
    return attach_ops(app, os.getenv("CFPQ_API_TOKEN") or None, os.getenv("CFPQ_OPS_DB") or _default_ops_db(),
                      sandbox=os.getenv("CFPQ_SANDBOX") == "1", hg_token=os.getenv("CFPQ_HG_TOKEN") or None,
                      backup_dir=os.getenv("CFPQ_OPS_BACKUP_DIR") or None)
