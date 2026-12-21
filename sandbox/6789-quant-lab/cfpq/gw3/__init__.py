"""Gateway 3.0 • lõi điều phối tự chủ (SANDBOX CANDIDATE).

Worker (KINDS, drain, run_once) nạp khi dùng tới: nó kéo theo các mô hình định lượng cần numpy, còn lõi Gateway
và bộ giao việc chỉ cần Python chuẩn (Gateway Local trên Lenovo, 21/12/2026).
"""

from .core import ACTIVE, STATUSES, Gateway3, GatewayError

__all__ = ["ACTIVE", "STATUSES", "Gateway3", "GatewayError", "KINDS", "drain", "run_once"]


def __getattr__(name: str):
    if name in ("KINDS", "drain", "run_once"):
        from . import worker
        return getattr(worker, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
