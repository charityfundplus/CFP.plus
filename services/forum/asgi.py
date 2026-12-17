"""ASGI entrypoint: uvicorn services.forum.asgi:app

Diễn đàn giữ nguyên. Backend SBT + Gateway 3.0 (sandbox/6789-quant-lab, gói `cfpq`) chỉ gắn thêm dưới tiền tố
`/sbt-api` khi đặt CFPQ_MOUNT=1 (mặc định tắt, nên deploy commit này mà không đặt biến thì hành vi không đổi).
Backend dùng cấu hình riêng của nó (CFPQ_API_TOKEN, CFPQ_SBT_DB, CFPQ_GW3_DB, CFPQ_REPO_ROOT); không dùng chung
cơ sở dữ liệu hay phiên đăng nhập của Diễn đàn. SANDBOX PRACTICE GO • PRODUCTION NO GO.
"""
import os
import sys
from pathlib import Path

from services.forum.app import create_app

app = create_app()

SBT_PREFIX = "/sbt-api"
if os.getenv("CFPQ_MOUNT") == "1":
    _pkg = Path(__file__).resolve().parents[2] / "sandbox" / "6789-quant-lab"
    if str(_pkg) not in sys.path:
        sys.path.insert(0, str(_pkg))
    from cfpq.api import app_from_env  # noqa: E402

    app.mount(SBT_PREFIX, app_from_env())
