"""Danh mục ID HIỆN HỮU dùng cho Backend Siêu Bộ Tam (chỉ đọc, KHÔNG cấp ID mới).

Hai nguồn, mỗi ID mang theo nguồn của nó:
1. `existing_ids.load(repo)` — thư mục trang, registry/ai-entity-registry.json, registry/<ID>.md trong kho CFP.plus.
2. `GOVERNANCE_NAMED` — ID đã được nêu đích danh trong tài liệu CFP+ hoặc chỉ đạo của Human Governance nhưng
   KHÔNG có trang/registry trong `main` (ví dụ 368, 3680, 87783). Mỗi ID ghi rõ tài liệu nêu nó.

Có mặt trong danh mục ≠ đã được phê duyệt làm Siêu Bộ Tam. Danh mục chỉ chứng minh ID không do mã này tạo ra.
"""

from __future__ import annotations

import pathlib

from . import existing_ids

_PR261 = "PR #261 (sandbox/sbt-sync-20261204 @ bac74d2) AGENTS.md / docs/CFP-SBT-CONTENT.md"
_DIRECTIVE = "Chỉ đạo Human Governance 505 • 17/12/2026 (ba nhánh ngang quyền, kiểm chứng 87783)"

GOVERNANCE_NAMED: dict[str, str] = {
    "368": _PR261 + " — 368 • Dot, điều phối chung / Team chủ nhà",
    "3680": _PR261 + " — 3680 • Dot+, Chương 0 Nền Tảng & Không Gian",
    "8778": _PR261 + " — điều phối và Team Support",
    "87728": _PR261 + " — điều phối và Team Support",
    "87783": _PR261 + " — Feedback và kiểm tra chéo độc lập; " + _DIRECTIVE,
    "87788": _PR261 + " — Upgrade sau Evidence và phê duyệt",
    "6789": _DIRECTIVE + " — 6789 ⚛ Siêu Lượng Tử",
    "6788": _DIRECTIVE + " — 6788 🤖 Siêu Trí Tuệ",
    "6776": _DIRECTIVE + " — 6776 ⚙ Siêu Phần Mềm",
}


GOVERNANCE_FILE = pathlib.Path(__file__).resolve().parents[2] / "config" / "governance_codes.json"


def build(repo_root: str | pathlib.Path | None, governance_file: str | pathlib.Path | None = GOVERNANCE_FILE
          ) -> dict[str, dict]:
    """Trả {id: {"sources": [...], "has_page": bool, "conflict_range": bool}}.

    Hợp nhất 18/12/2026: thêm nguồn thứ ba `config/governance_codes.json` (mã điều phối theo chỉ thị 505, vd 466, 759,
    275, 478 của tác nhân kiểm chứng). Mỗi mã ghi rõ nguồn; vẫn không cấp ID mới.
    """
    import json

    out: dict[str, dict] = {}
    if repo_root is not None:
        out = {k: {**v, "sources": list(v["sources"])} for k, v in existing_ids.load(repo_root).items()}
    named = dict(GOVERNANCE_NAMED)
    if governance_file and pathlib.Path(governance_file).is_file():
        for code, label in json.loads(pathlib.Path(governance_file).read_text(encoding="utf-8"))["codes"].items():
            src = f"config/governance_codes.json — {label}"
            named[code] = named[code] + "; " + src if code in named else src
    for i, src in named.items():
        out.setdefault(i, {"sources": [], "has_page": False,
                           "conflict_range": i in existing_ids.CONFLICT_RANGE})
        out[i]["sources"].append(src)
    return out


# ---------------- Lô 24 (22/12/2026): danh mục theo Registry 9397 cho kho bền ----------------
# Chỉ đạo Human Governance (21/12 05:25Z, 22/12 02:59Z): đối chiếu danh mục ID với Registry 9397; không tự ghi 216 ID của
# kho mã khi chưa được duyệt. Kho bền (Supabase) chỉ nạp danh mục từ bản chép Registry 9397 trong config, và chỉ khi
# CFPQ_NAP_DANH_MUC=1 (đặt sau khi Human Governance duyệt). Không cấp ID: tệp chỉ chép ID đã có trong Sheet.
REGISTRY_9397_FILE = pathlib.Path(__file__).resolve().parents[2] / "config" / "registry_9397_ids.json"
NGUON_DANH_MUC = ("kho_ma", "registry_9397")


def build_registry_9397(registry_file: str | pathlib.Path = REGISTRY_9397_FILE,
                        repo_root: str | pathlib.Path | None = None) -> dict[str, dict]:
    """{id: {"sources", "has_page", "conflict_range"}} từ bản chép Registry 9397. has_page lấy từ kho mã nếu có."""
    import json

    from ..core import ModelError
    from .model import check_id

    d = json.loads(pathlib.Path(registry_file).read_text(encoding="utf-8"))
    trang = existing_ids.load(repo_root) if repo_root is not None else {}
    out: dict[str, dict] = {}
    for r in d["dong"]:
        i = check_id(r["id"])
        if i in out:
            raise ModelError(f"Registry 9397 chép trùng ID {i}")
        out[i] = {"sources": [f"Registry 9397 (Registry_SBT_Co_So) — STT {int(r['stt'])}"],
                  "has_page": bool(trang.get(i, {}).get("has_page")),
                  "conflict_range": i in existing_ids.CONFLICT_RANGE}
    if len(out) != int(d["so_id"]):
        raise ModelError(f"Registry 9397: so_id {d['so_id']} khác số dòng ID {len(out)}")
    return out


def chon_nguon(gia_tri: str | None, ben_vung: bool) -> str:
    """CFPQ_DANH_MUC_ID: chưa đặt → registry_9397 ở chế độ kho bền, kho_ma nếu không. Kho bền chỉ nhận registry_9397."""
    from ..core import ModelError
    if not gia_tri:
        return "registry_9397" if ben_vung else "kho_ma"
    if gia_tri not in NGUON_DANH_MUC:
        raise ModelError(f"CFPQ_DANH_MUC_ID phải là một trong {list(NGUON_DANH_MUC)}")
    if ben_vung and gia_tri != "registry_9397":
        raise ModelError("Chế độ kho bền chỉ nạp danh mục ID từ Registry 9397 (CFPQ_DANH_MUC_ID=registry_9397)")
    return gia_tri


def build_nguon(nguon: str, repo_root: str | pathlib.Path | None) -> dict[str, dict]:
    return build_registry_9397(repo_root=repo_root) if nguon == "registry_9397" else build(repo_root)
