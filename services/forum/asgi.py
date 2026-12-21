"""ASGI entrypoint: uvicorn services.forum.asgi:app

Diễn đàn giữ nguyên. Backend SBT + Gateway 3.0 (sandbox/6789-quant-lab, gói `cfpq`) chỉ gắn thêm dưới tiền tố
`/sbt-api` khi đặt CFPQ_MOUNT=1 (mặc định tắt, nên deploy commit này mà không đặt biến thì hành vi không đổi).
Backend dùng cấu hình riêng của nó (CFPQ_API_TOKEN, CFPQ_SBT_DB, CFPQ_GW3_DB, CFPQ_REPO_ROOT); không dùng chung
cơ sở dữ liệu hay phiên đăng nhập của Diễn đàn. SANDBOX PRACTICE GO • PRODUCTION NO GO.

Cũng khi CFPQ_MOUNT=1: `/sbt-view/` phục vụ ảnh chụp tĩnh, chỉ đọc của Link Mẫu 368 (sandbox/6789-quant-lab/linkmau-368,
dựng bằng scripts/export_linkmau_368_snapshot.py, có SHA256SUMS). Không token, không ghi, không đọc cơ sở dữ liệu,
gắn noindex. Gắn trước các tuyến `/{cid}/` của Diễn đàn để không bị che.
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
    from cfpq.api import asgi_from_env  # noqa: E402

    # Lô 16: kho bền vững chưa sẵn sàng → /sbt-api trả 503, Diễn đàn vẫn chạy, không rơi về kho tạm
    _kho = asgi_from_env()
    app.mount(SBT_PREFIX, _kho)
    app.state.sbt_api = _kho        # /api/health báo kho của /sbt-api có sẵn sàng hay không (HG 21/12 22:58Z)

    from starlette.routing import Mount  # noqa: E402
    from starlette.staticfiles import StaticFiles  # noqa: E402

    class _NoIndexStatic(StaticFiles):
        async def get_response(self, path, scope):
            r = await super().get_response(path, scope)
            r.headers["X-Robots-Tag"] = "noindex, nofollow"
            r.headers["Cache-Control"] = "no-store"
            return r

    VIEW_PREFIX = "/sbt-view"
    _view = _pkg / "linkmau-368"
    if _view.is_dir():
        app.router.routes.insert(0, Mount(VIEW_PREFIX, app=_NoIndexStatic(directory=str(_view), html=True)))
