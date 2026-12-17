"""Tác nhân thực thi trong tiến trình: nhận việc từ Gateway 3.0, chạy module, trả kết quả. Không gọi mạng."""

from __future__ import annotations

import traceback

from ..core import ModelError, envelope
from ..gateway_adapter import ALL_MODELS
from .core import Gateway3

SELFTEST_VERSION = "1.0.0"


def _selftest(params: dict, seed: int) -> dict:
    """Việc nhẹ để đo thông lượng hệ thống điều phối (không tính toán nặng)."""
    x = (seed * 6364136223846793005 + 1442695040888963407) % 2**64
    return envelope("selftest", SELFTEST_VERSION, {**params, "seed": seed}, {"value": x}, {"ok": True},
                    domain="system")


KINDS = {**{k: m.run for k, m in ALL_MODELS.items()}, "selftest": _selftest}


def run_once(gw: Gateway3, worker_id: str, missions=None) -> dict | None:
    t = gw.claim(worker_id) if missions is None else gw.claim(worker_id, missions)
    if t is None:
        return None
    p = t["payload"]
    fn = KINDS.get(t["kind"])
    try:
        if fn is None:
            raise ModelError(f"Không có module {t['kind']!r}")
        seed = p.get("seed")
        if not isinstance(seed, int):
            raise ModelError("payload.seed phải là số nguyên")
        res = fn(p.get("params") or {}, seed)
        gw.complete(t["task_id"], worker_id, res, fence=t["fence"])
        return {"task_id": t["task_id"], "status": "REVIEW_REQUIRED", "all_checks_pass": res["all_checks_pass"]}
    except ModelError as e:  # đầu vào sai → không thử lại
        return {"task_id": t["task_id"], "status": gw.fail(t["task_id"], worker_id, str(e), retryable=False, fence=t["fence"])}
    except Exception:  # lỗi bất ngờ → thử lại có lùi
        return {"task_id": t["task_id"], "status": gw.fail(t["task_id"], worker_id, traceback.format_exc(limit=3), fence=t["fence"])}


def drain(gw: Gateway3, worker_ids: list[str], max_rounds: int = 1_000_000) -> int:
    """Cho các tác nhân lần lượt nhận việc tới khi hết việc sẵn sàng. Trả về số việc đã xử lý."""
    done = 0
    for _ in range(max_rounds):
        progressed = False
        for w in worker_ids:
            if run_once(gw, w) is not None:
                done += 1
                progressed = True
        if not progressed:
            break
    return done
