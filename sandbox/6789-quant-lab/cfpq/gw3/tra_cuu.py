"""HUB 69 V9.0 • Tra cứu ID hiện hữu cho SI AI (chỉ đọc, KHÔNG cấp ID mới).

Lý do (24/12/2026): tuyến MCP mà ChatGPT 691181 thử trả NOT FOUND cho 505, 466, 6873, 87783, trong khi cả bốn đều có
trong Sheet Registry 9397 (505, 6873, 87783 ở Registry_SBT_Co_So; 466 và 6873 ở trang Ma trận nền tảng 111). Một kết
quả "không thấy" chỉ có nghĩa khi ghi rõ đã tìm ở những nguồn nào. Công cụ này:
- tra trong ba bản chép có trong kho mã: Registry_SBT_Co_So, Ma trận nền tảng 111, config/governance_codes.json;
- nếu có kho Siêu Bộ Tam, cho biết ID đã được dựng làm SBT trong kho chưa (Team chủ nhà theo quy tắc 1 ID = 1 host Team);
- trả "KHONG_TIM_THAY" kèm danh sách nguồn đã tìm, không bao giờ suy ra ID mới hay coi ID là đã mất.
29/12/2026 (87783): chỉ ID có dòng Team ở Registry_SBT_Co_So mới trả "CO". ID chỉ có ở Ma trận nền tảng 111 hoặc
mã điều phối (vd 691181 ChatGPT, 466 Gemini) trả "THAM_CHIEU": là ID tham chiếu, không dùng thay ID Team.
Mọi kết quả đều co_the_cap_grant false: có trong Registry không phải là quyền.
"""
from __future__ import annotations

import json
import pathlib
import re

_CFG = pathlib.Path(__file__).resolve().parents[2] / "config"
NGUON = {
    "registry_sbt_co_so": _CFG / "registry_9397_ids.json",
    "ma_tran_111": _CFG / "registry_9397_ma_tran_111.json",
    "governance_codes": _CFG / "governance_codes.json",
}
_ID = re.compile(r"^[0-9]{1,256}$")


def _doc(ten: str) -> dict:
    p = NGUON[ten]
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def tra_cuu(id_: str, sbt_store=None) -> dict:
    id_ = str(id_).strip()
    if not _ID.match(id_):
        raise ValueError("ID phải là chuỗi chữ số hiện hữu (không nhận tên hay nhãn nhóm)")
    co: list[dict] = []
    reg = _doc("registry_sbt_co_so")
    for r in reg.get("dong", []):
        if r["id"] == id_:
            co.append({"nguon": "Registry 9397 • Registry_SBT_Co_So", "stt": int(r["stt"]), "loai": "team"})
    mt = _doc("ma_tran_111")
    for r in mt.get("dong", []):
        if r["id"] == id_:
            co.append({"nguon": "Registry 9397 • HUB 69 • Ma trận nền tảng 111", "dong": r["dong"],
                       "nen_tang": r["nen_tang"], "loai": "tham_chieu_nen_tang"})
    gc = _doc("governance_codes").get("codes", {})
    if id_ in gc:
        co.append({"nguon": "config/governance_codes.json", "nhan": gc[id_], "loai": "ma_dieu_phoi"})
    kho = None
    if sbt_store is not None:
        try:
            s = sbt_store.get_sbt(id_)
            kho = {"da_dung_sbt": True, "trang_thai": s.get("status") or s.get("state")}
        except Exception:                      # chưa dựng trong kho này: không phải lỗi, chỉ ghi nhận
            kho = {"da_dung_sbt": False}
    return {
        "id": id_,
        "ket_luan": ("CO" if any(c["loai"] == "team" for c in co) else "THAM_CHIEU" if co else "KHONG_TIM_THAY"),
        "co_the_cap_grant": False,
        "co_trong": co,
        "da_tim": ["Registry 9397 • Registry_SBT_Co_So (bản chép " + str(reg.get("so_id", "?")) + " ID)",
                   "Registry 9397 • HUB 69 • Ma trận nền tảng 111 (bản chép)", "config/governance_codes.json"]
                  + (["kho Siêu Bộ Tam của Gateway này"] if sbt_store is not None else []),
        "kho_sbt": kho,
        "team_chu_nha": id_ if (kho or {}).get("da_dung_sbt") else None,
        "ghi_chu": ("Không thấy trong các bản chép trên không có nghĩa ID bị mất; đối chiếu trực tiếp Sheet 9397 "
                    "và Notion trước khi kết luận. Không cấp ID mới.") if not co else
                   ("Có dòng Team trong Registry 9397; chưa có nghĩa đã kích hoạt, đã xác minh chủ nhà hay có quyền."
                    if any(c["loai"] == "team" for c in co) else
                    "ID tham chiếu (nền tảng hoặc mã điều phối), không có dòng Team trong Registry_SBT_Co_So; "
                    "không dùng thay ID Team."),
    }
