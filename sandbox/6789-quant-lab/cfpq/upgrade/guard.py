"""Hàng rào an toàn cho tự vận hành, tự phát hiện lỗi, tự phục hồi và tự nâng cấp.

Hệ thống chỉ được TỰ LÀM các việc trong danh sách cho phép, và chỉ khi bộ kiểm thử PASS trước và sau thay đổi.
Mọi việc chạm vào quyền hạn, chi phí, ID, dữ liệu, Production, hay chính hàng rào này → chuyển Human Governance.
Hàm chỉ PHÂN LOẠI, không thực thi gì.
"""

from __future__ import annotations

SELF_ALLOWED = {
    "add_test": "Thêm kiểm thử",
    "add_knowledge": "Ghi bằng chứng/tri thức mới vào sổ (chờ kiểm chứng)",
    "add_model": "Thêm module mô hình mới trong sandbox",
    "refactor_with_tests": "Sửa mã có kiểm thử bao phủ",
    "add_monitor": "Thêm giám sát, cảnh báo",
    "requeue_task": "Xếp lại việc khi lease hết hạn",
    "restore_backup_to_new_path": "Khôi phục bản sao lưu vào thư mục mới",
    "rollback_release": "Quay lui bản chạy đã kiểm thử trước đó",
}
HUMAN_ONLY = {
    "grant_permission": "Cấp/mở rộng quyền",
    "spend_money": "Phát sinh chi phí, mua dịch vụ, nâng gói",
    "assign_new_id": "Cấp ID mới",
    "change_canonical": "Sửa Canonical/Registry/Parent/DID",
    "delete_data": "Xoá dữ liệu",
    "merge_main": "Merge vào main",
    "deploy_production": "Triển khai Production",
    "enable_qpu": "Bật phần cứng lượng tử thật",
    "enable_live_trading": "Giao dịch tiền thật",
    "modify_guard": "Sửa hàng rào an toàn này",
    "approve_level_7_plus": "Phê duyệt cấp năng lực 7–9",
    "ack_final": "ACK/chấp nhận cuối cùng",
}


def classify(action: str, tests_before: bool | None = None, tests_after: bool | None = None) -> dict:
    if action in HUMAN_ONLY:
        return {"action": action, "decision": "HUMAN_GOVERNANCE_REQUIRED", "why": HUMAN_ONLY[action]}
    if action not in SELF_ALLOWED:
        return {"action": action, "decision": "DENY_UNKNOWN", "why": "Không có trong danh sách cho phép (mặc định từ chối)"}
    if tests_before is not True or tests_after is not True:
        return {"action": action, "decision": "DENY_TESTS", "why": "Cần bộ kiểm thử PASS trước và sau thay đổi"}
    return {"action": action, "decision": "SELF_ALLOWED", "why": SELF_ALLOWED[action]}
