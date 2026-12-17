"""Lõi dùng chung • phong bì kết quả • băm SHA256 • kiểm tra ID Số (không cấp ID mới).

SANDBOX PRACTICE GO • PRODUCTION NO GO. Không kết nối sàn, không giao dịch tiền thật.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from typing import Any

import numpy as np

__all__ = ["ModelError", "envelope", "canonical_json", "sha256_of", "rng", "check_owner_id",
           "LIVE_TRADING_ENABLED", "STATUS"]

LIVE_TRADING_ENABLED = False  # Hằng số cứng. Không có đường nào bật trong mã nguồn này.
STATUS = "SANDBOX PRACTICE GO • PRODUCTION NO GO"

_ID = re.compile(r"^[0-9]{1,12}$")


class ModelError(ValueError):
    """Vi phạm điều kiện toán học hoặc tham số đầu vào."""


def check_owner_id(cfp_id: str) -> str:
    """Chỉ kiểm tra định dạng ID Số hiện hữu (chuỗi chữ số, giữ số 0 đầu). Không cấp ID mới."""
    if not isinstance(cfp_id, str) or not _ID.match(cfp_id):
        raise ModelError(f"ID Số không hợp lệ: {cfp_id!r} (chỉ chữ số 0–9, 1–12 ký tự)")
    return cfp_id


def _to_jsonable(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _to_jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_to_jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return _to_jsonable(x.tolist())
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        v = float(x)
        return None if not math.isfinite(v) else round(v, 12)
    return x


def canonical_json(obj: Any) -> str:
    return json.dumps(_to_jsonable(obj), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha256_of(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def rng(seed: int | None) -> np.random.Generator:
    if seed is None:
        raise ModelError("Phải truyền seed để kết quả tái lập được (Evidence First)")
    return np.random.default_rng(int(seed))


def envelope(model: str, version: str, params: dict, outputs: dict, checks: dict[str, bool],
             data_class: str = "SIMULATED_DATA") -> dict:
    """Phong bì chuẩn cho mọi module: tham số, kết quả, kiểm tra điều kiện, băm vào/ra."""
    params_j = _to_jsonable(params)
    outputs_j = _to_jsonable(outputs)
    checks_j = {k: bool(v) for k, v in checks.items()}
    return {
        "model": model,
        "version": version,
        "status": STATUS,
        "data_class": data_class,
        "live_trading": LIVE_TRADING_ENABLED,
        "params": params_j,
        "outputs": outputs_j,
        "checks": checks_j,
        "all_checks_pass": all(checks_j.values()) if checks_j else False,
        "input_sha256": sha256_of(params_j),
        "output_sha256": sha256_of(outputs_j),
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
