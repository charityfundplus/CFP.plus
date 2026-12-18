"""Danh mục bằng chứng ĐỀ XUẤT cho từng nhánh × chiều năng lực, kèm SHA256 hiện vật thật trong kho.

Chưa ghi vào sổ vì chưa có ID chủ thể chính thức và chưa có kiểm chứng 87783 → cấp đã kiểm chứng hiện tại = 0.
Chạy từ sandbox/6789-quant-lab: python scripts/make_upgrade_catalog.py
"""

import hashlib
import json
import pathlib
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.core import canonical_json  # noqa: E402

CATALOG = [
    ("6789", "thuat_toan", "15 module mô hình có điều kiện toán học và đối chiếu công thức đóng", ["cfpq/models", "cfpq/domains"]),
    ("6789", "tri_thuc", "Phương trình và giới hạn ghi trong docstring từng module", ["cfpq/models", "cfpq/domains"]),
    ("6789", "nghien_cuu", "Lộ trình mô hình tiếp theo và phân loại compute_class", ["ROADMAP.md", "cfpq/core.py"]),
    ("6788", "tu_duy", "Kiểm định ngoài mẫu, dò nhìn trước, kiểm tra thống kê thay bằng kiểm tra xác định (F-02)", ["tests/test_oos_shock_leakage.py", "tests/test_math_conditions.py"]),
    ("6788", "tu_phat_hien", "Kiểm chéo thư viện phát hiện lỗi GARCH (F-01); quét 20 seed", ["tests/test_models_run.py", "evidence/model_runs.json"]),
    ("6788", "nghien_cuu", "Thiết kế phương pháp đánh giá năng lực: Công thức 87788 và sổ tri thức 366 ngày", ["cfpq/upgrade/formula.py", "cfpq/upgrade/ledger.py", "tests/test_upgrade.py"]),
    ("6776", "cong_cu", "API, adapter cfp-gateway 0.5.7, gói triển khai Windows", ["cfpq/api.py", "cfpq/gateway_adapter.py", "deploy/windows"]),
    ("6776", "tu_van_hanh", "Gateway 3.0: giao việc tự động, chống chồng chéo", ["cfpq/gw3", "evidence/sbt_gw3_evidence.json"]),
    ("6776", "tu_phuc_hoi", "Lease tự phục hồi, sao lưu/khôi phục SHA256, quay lui bản chạy, sổ bền chống sửa/xoá có neo", ["cfpq/gw3/core.py", "cfpq/upgrade/store.py", "deploy/windows/rollback.ps1"]),
]


def digest(rel: str) -> str:
    p = ROOT / rel
    files = sorted(x for x in (p.rglob("*") if p.is_dir() else [p]) if x.is_file() and "__pycache__" not in x.parts)
    h = hashlib.sha256()
    for f in files:
        h.update(f.relative_to(ROOT).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def main():
    basis = {"6789": "Siêu Lượng Tử ⚛️ — lõi mô hình, thuật toán, tri thức toán học",
             "6788": "Siêu Trí Tuệ 🤖 — kiểm định, phương pháp đánh giá, phát hiện sai lệch",
             "6776": "Siêu Phần Mềm ⚙️ — công cụ, vận hành, phục hồi"}
    items = [{"branch": b, "branch_basis": basis[b], "dimension": d, "claim": c,
              "artifacts": [{"path": a, "sha256": digest(a)} for a in arts],
              "verified_level_now": 0, "status": "PROPOSED • CHỜ 87783"} for b, d, c, arts in CATALOG]
    out = {"title": "Danh mục bằng chứng đề xuất • Công thức nâng cấp 87788",
           "status": "DRAFT • NOT SELF-ACK • HUMAN GOVERNANCE REVIEW REQUIRED",
           "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "subject_id": "6789",
           "subject_basis": "Đề xuất của 505 (chỉ thị P4, 2026-12-17): 6789 làm chủ thể thử nghiệm ban đầu; nguồn 'directive', chưa có trang trong kho",
           "items": items}
    p = ROOT / "evidence" / "upgrade_catalog.json"
    p.write_text(json.dumps(json.loads(canonical_json(out)), indent=2, ensure_ascii=False), encoding="utf-8")
    print(p, hashlib.sha256(p.read_bytes()).hexdigest(), len(items))


if __name__ == "__main__":
    main()
