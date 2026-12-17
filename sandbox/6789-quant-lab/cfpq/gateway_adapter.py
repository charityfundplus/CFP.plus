"""Bộ chuyển đổi Work Order ↔ Executor Result theo hợp đồng `charityfundplus/cfp-gateway`.

Đối chiếu tại `main` @ f530739cf7f53e8b6043d1633a95e27657b58481 (pyproject version 0.5.7), tệp `main.py`:
  WorkOrder      {work_order_id, source="CMP", target, task, payload, required_capability}
  ExecutorResult {work_order_id, status, output, evidence, notes}
  Gateway đặt gateway_status = "COMPLETED" khi status ∈ {PASS, COMPLETED, SUCCESS}, ngược lại "RESULT_RECEIVED".

Quy tắc CFP+ "không tự ACK": adapter luôn trả status = "REVIEW_REQUIRED" → Gateway ghi RESULT_RECEIVED,
không bao giờ COMPLETED. Kết quả kiểm tra nội bộ đặt trong output, không thay thế kiểm chứng độc lập (87783).

"Gateway 3.0": KHÔNG tìm thấy trong main và các nhánh p0/source-evidence-backend, p0/core-software-20261002,
review/master32-shared-platform → NOT VERIFIED. Adapter khớp hợp đồng hiện hữu 0.5.7.
Mô-đun thuần, không mở kết nối mạng. Việc gọi HTTP (đăng ký executor, lấy việc, gửi kết quả) do runner bên ngoài đảm nhiệm.
"""

from __future__ import annotations

from typing import Any

from .core import ModelError, check_owner_id, sha256_of
from .domains import REGISTRY as DOMAIN_REGISTRY
from .models import REGISTRY as FINANCE_REGISTRY

GATEWAY_CONTRACT = {"repo": "charityfundplus/cfp-gateway", "file": "main.py",
                    "sha": "f530739cf7f53e8b6043d1633a95e27657b58481", "version": "0.5.7"}
EXECUTOR_ID = "6789-quant-lab-sandbox"   # nhãn executor, không phải ID Số CFP+
CAPABILITY = "cfp.compute.sandbox"
ALL_MODELS = {**FINANCE_REGISTRY, **DOMAIN_REGISTRY}
WORK_ORDER_FIELDS = {"work_order_id", "source", "target", "task", "payload", "required_capability"}
RESULT_FIELDS = ("work_order_id", "status", "output", "evidence", "notes")


def executor_registration() -> dict:
    """Thân yêu cầu POST /api/executors/register (ExecutorRegistration)."""
    return {"executor_id": EXECUTOR_ID, "name": "CFP+ 6789 Quant & Compute Lab (SANDBOX)", "provider": "cfp-sbt-local",
            "capabilities": [CAPABILITY] + [f"model:{k}" for k in sorted(ALL_MODELS)]}


def handle_work_order(wo: dict[str, Any]) -> dict[str, Any]:
    """Thực thi một Work Order của Gateway và trả ExecutorResult. Lỗi đầu vào → status BLOCKED (không ném lỗi)."""
    unknown = set(wo) - WORK_ORDER_FIELDS - {"gateway_status", "received_at", "claimed_by", "claimed_at"}
    wid = str(wo.get("work_order_id", ""))
    try:
        if not wid:
            raise ModelError("Thiếu work_order_id")
        if unknown:
            raise ModelError(f"Trường lạ trong Work Order: {sorted(unknown)}")
        if str(wo.get("target")) != "6789":
            raise ModelError("target phải là 6789")
        task = wo.get("task")
        if task not in ALL_MODELS:
            raise ModelError(f"Không có module {task!r}")
        payload = wo.get("payload") or {}
        owner = check_owner_id(str(payload.get("owner_id", "")))
        seed = payload.get("seed")
        if not isinstance(seed, int) or not 0 <= seed < 2**32:
            raise ModelError("payload.seed phải là số nguyên 0..2^32−1")
        res = ALL_MODELS[task].run(payload.get("params") or {}, seed)
    except ModelError as e:
        return {"work_order_id": wid, "status": "BLOCKED", "output": {"error": str(e)},
                "evidence": [{"type": "contract", **GATEWAY_CONTRACT}], "notes": "Đầu vào không hợp lệ • không thực thi"}
    res["owner_id"] = owner
    evidence = [
        {"type": "model_run", "model": res["model"], "version": res["version"], "input_sha256": res["input_sha256"],
         "output_sha256": res["output_sha256"], "all_checks_pass": res["all_checks_pass"],
         "compute_class": res["compute_class"], "data_class": res["data_class"]},
        {"type": "result_envelope_sha256", "sha256": sha256_of(res)},
        {"type": "contract", **GATEWAY_CONTRACT},
    ]
    return {"work_order_id": wid, "status": "REVIEW_REQUIRED", "output": res, "evidence": evidence,
            "notes": "SANDBOX PRACTICE GO • PRODUCTION NO GO • NOT SELF-ACK • cần 87783 kiểm chứng độc lập"}
