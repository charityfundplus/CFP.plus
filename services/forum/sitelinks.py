"""Cặp địa chỉ chính thức / Sandbox cho trang ID số (HG 20/12/2026 mục 2: Render là Website Sandbox chính).

`link` luôn là địa chỉ chính thức https://cfp.plus/{ID}/ (định danh, không đổi). `sandbox_link` là đường dẫn
tương đối /{ID}/ trên chính dịch vụ Sandbox, CHỈ khi khung website Sandbox đang bật (CFP_SANDBOX_WEBSITE ≠ "0")
và trang <ID>/index.html có thật trong kho — cùng điều kiện mà route /{ID}/ của app.py phục vụ. Không có trang
thì None (không dựng đường dẫn chết). Không cấp ID, không đổi Canonical.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

CANONICAL = "https://cfp.plus"
REPO_ROOT = Path(__file__).resolve().parents[2]
_CANON = re.compile(r"^https://(?:www\.)?cfp\.plus/(?:([0-9]{1,32})/)?$")


def website_on() -> bool:
    return os.environ.get("CFP_SANDBOX_WEBSITE", "1") != "0"


def sandbox_path(url: str | None) -> str | None:
    """https://cfp.plus/{ID}/ → /{ID}/ nếu Sandbox phục vụ được trang đó; ngược lại None."""
    if not isinstance(url, str) or not website_on():
        return None
    m = _CANON.match(url)
    if not m:
        return None
    cid = m.group(1)
    page = REPO_ROOT / cid / "index.html" if cid else REPO_ROOT / "index.html"
    return (f"/{cid}/" if cid else "/") if page.is_file() else None


def canonical(cid: str) -> str:
    return f"{CANONICAL}/{cid}/"


def with_sandbox(d: dict, key: str = "link", out: str = "sandbox_link") -> dict:
    """Bản sao của d có thêm `out` = sandbox_path(d[key])."""
    return {**d, out: sandbox_path(d.get(key))}
