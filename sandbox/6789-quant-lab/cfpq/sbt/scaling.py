"""Công thức nhân rộng Siêu Bộ Tam theo Registry gốc 1,558 (chỉ lập kế hoạch, không ghi, không cấp ID).

Nguồn: research/quantum-vault/evidence/6789-registry-coverage.json tại CFP.plus 28eeb03 (bản đồ 1,558 ô ID của
Registry gốc 8356163). Mỗi ô có vai trò (Chương, Con, Cháu, Ngày, Chuyên trách), Chương, Nhóm và trạng thái:
source_match (có nguồn), unbound (ô có trong Registry nhưng chưa gắn nguồn), review_overlap (chờ xem lại).

Công thức cho mỗi ID Số đủ điều kiện = đúng mẫu 368 đã dựng: 1 Siêu Bộ Tam (3 nhánh 6789/6788/6776, trưởng nhánh
"Chưa chỉ định"), 1 Team Siêu Bộ Tam, 1 Tổng Team 111 (DRY-RUN), Văn Phòng 10 Link Con, Evidence riêng.
Quy tắc: chỉ dùng ID có trong Registry; source_match dựng được (DRY-RUN) sau khi 368 được nghiệm thu;
unbound chỉ là khung chờ Human Governance gắn nguồn và tác nhân thật; review_overlap giữ lại. Không cấp ID mới.
Thiếu ở đâu thì ghi thiếu, không bù bằng ID tự đặt. SANDBOX PRACTICE GO • PRODUCTION NO GO.
"""

from __future__ import annotations

from collections import Counter

REGISTRY_1558_SHA256 = "413ca14a59624155ad43e6772351358efae5d6e1da9ab78fdcf519c1c04c8380"
TEMPLATE = {
    "mau": "368",
    "moi_id": ["1 Siêu Bộ Tam • 3 nhánh 6789, 6788, 6776 (trưởng nhánh Chưa chỉ định)",
               "1 Team Siêu Bộ Tam", "1 Tổng Team 111 Siêu Bộ Tam (DRY-RUN)",
               "Văn Phòng 10 Link Con 0–9; Link Con 7 do tác nhân thật khác nhánh kiểm",
               "Evidence riêng: báo cáo, gói bàn giao, chuỗi kiểm toán, SHA256"],
}
STATUS_ACTION = {
    "source_match": "DỰNG ĐƯỢC (DRY-RUN) sau khi 368 nghiệm thu",
    "unbound": "KHUNG • chờ Human Governance gắn nguồn và tác nhân thật",
    "review_overlap": "GIỮ LẠI • chờ Human Governance xem lại",
}


def _by_status(ids, records) -> dict:
    c = Counter(records[i]["status"] for i in ids)
    return {s: c.get(s, 0) for s in ("source_match", "unbound", "review_overlap")}


def _role(records, role) -> list[str]:
    return sorted((i for i, v in records.items() if v["roles"] and v["roles"][0] == role), key=lambda x: (len(x), x))


def plan(coverage: dict) -> dict:
    records, groups = coverage["records"], coverage["groups"]
    if len(records) != 1558:
        raise ValueError(f"Registry phải có 1558 ô, nhận {len(records)}")
    nhom = []
    for code, label in groups.items():
        ids = [i for i, v in records.items() if v["group"] == code or code in v.get("additional_groups", [])]
        nhom.append({"nhom": code, "ten": label or code, "so_o": len(ids), **_by_status(ids, records),
                     "ghi_chu": "Cổng công khai, không có ID trong Registry" if not ids else ""})
    chuong_ids = _role(records, "Chương")
    chuong = [{"id": i, "status": records[i]["status"], **_by_status(
        [k for k, v in records.items() if v["chapter"] == i], records)} for i in chuong_ids]
    ngay, con, chau, ct = (_role(records, r) for r in ("Ngày", "Con", "Cháu", "Chuyên trách"))
    held = sorted((i for i, v in records.items() if v["status"] == "review_overlap"), key=lambda x: (len(x), x))
    empty = [n["nhom"] for n in nhom if n["source_match"] == 0]
    ch_held = [i for i in chuong_ids if records[i]["status"] == "review_overlap"]
    targets = [
        {"muc": "5 Nhóm", "can": 5, "co_trong_registry": len(groups), "nguon": "groups",
         "ket_luan": f"Đủ {len(groups)} Nhóm. Nhóm chưa có ô có nguồn: {', '.join(empty) or 'không'}"
                     f"; ô đang xem lại: {', '.join(held) or 'không'}"},
        {"muc": "10 Chương", "can": 10, "co_trong_registry": len(chuong_ids), **_by_status(chuong_ids, records),
         "ket_luan": (f"Có ô Chương {chuong_ids[0]}–{chuong_ids[-1]}" if chuong_ids else "Không có ô Chương")
                     + (f"; giữ lại Chương {', '.join(ch_held)} (đang xem lại)" if ch_held else "")},
        {"muc": "366 Team Ngày", "can": 366, "co_trong_registry": len(ngay), **_by_status(ngay, records),
         "ket_luan": "Đủ 366 ô MMDD (có 0229) nhưng cả 366 đều unbound: dựng được khung DRY-RUN, "
                     "chưa có Team Ngày nào hoạt động tới khi Human Governance gắn nguồn và tác nhân"},
        {"muc": "249 × 10 × 10", "can": 249 * 10 * 10, "co_trong_registry": 0,
         "luoi_co_san": {"10 × 10 (Con 00–99)": len(con), "10 × 10 × 10 (Cháu 000–999)": len(chau)},
         "thieu": 249 * 10 * 10,
         "ket_luan": "Registry 1,558 không có trục 249; chỉ có lưới 10×10 và 10×10×10. Không tự đặt 249 gốc: "
                     "cần Human Governance chỉ danh mục 249 ID gốc có trong Registry hoặc phê duyệt bổ sung Registry"},
        {"muc": "200 Dự án gốc", "can": 200, "co_trong_registry": 0, "thieu": 200,
         "ung_vien_khong_tu_gan": {"Chuyên trách source_match": len(ct)},
         "ket_luan": "Registry 1,558 không có vai trò Dự án gốc. 82 ID Chuyên trách có nguồn nhưng không được "
                     "tự coi là Dự án gốc: cần Human Governance chỉ nguồn danh mục 200"},
    ]
    ready = sorted((i for i, v in records.items() if v["status"] == "source_match"), key=lambda x: (len(x), x))
    waves = [
        {"dot": 1, "dieu_kien": "87783 đạt và Anh nghiệm thu 368",
         "viec": "Dựng DRY-RUN theo mẫu 368 cho các ID source_match", "so_id": len(ready),
         "theo_vai_tro": dict(Counter(records[i]["roles"][0] for i in ready))},
        {"dot": 2, "dieu_kien": "Sau đợt 1",
         "viec": "Khung 366 Team Ngày (DRY-RUN, chưa hoạt động)", "so_id": len(ngay)},
        {"dot": 3, "dieu_kien": "Human Governance chỉ danh mục 249 gốc và 200 Dự án gốc",
         "viec": "Lưới 249 × 10 × 10 và 200 Dự án gốc", "so_id": 0},
    ]
    return {"nguon": {"tep": "research/quantum-vault/evidence/6789-registry-coverage.json @ 28eeb03",
                      "sha256_mong_doi": REGISTRY_1558_SHA256, "registry_commit": coverage.get("registry_commit")},
            "tong_o": len(records), "theo_trang_thai": _by_status(list(records), records),
            "cong_thuc": TEMPLATE, "hanh_dong_theo_trang_thai": STATUS_ACTION,
            "nhom": nhom, "chuong": chuong, "muc_tieu": targets, "dot": waves,
            "id_dung_duoc_dot_1": ready,
            "giu_lai": held,
            "nguyen_tac": ["Không cấp ID mới", "Không ghi Registry gốc", "Không áp dụng khi 87783 chưa đạt",
                           "Không dùng nhãn vai giả", "Kết quả đạt vẫn chờ Human Governance"],
            "trang_thai": "KẾ HOẠCH • chưa áp dụng"}
