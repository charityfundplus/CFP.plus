"""Đọc Registry thật từ CSV 14 tác phẩm. Không ID giả, không số liệu cố định.
Nhận hai dạng CSV: bản rà soát cũ (tac_pham, id_so_song, wav, phan_loai) và danh sách nguồn Google Doc
(stt, ten, ho_so_google_doc_id, trang_thai_loi; 20/12/2026). Cột nào không có thì báo None (chưa có trong nguồn),
không tự suy ra; bài không có ID Số Sống tính là chờ Registry, không cấp ID mới."""
import csv, unicodedata
from collections import Counter


def load_registry(csv_path):
    with open(csv_path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _nfc(v):
    # NFC + gộp mọi khoảng trắng liên tiếp (kể cả tab, khoảng trắng không ngắt) thành một (87783 sau b11).
    return " ".join(unicodedata.normalize("NFC", v or "").split())


def _ten(r):
    return _nfc(r.get("tac_pham") or r.get("ten"))


def _id(r):
    # 87783 b10: "Chờ Registry", "CHỜ" hay dấu mã hoá khác đều là chưa có ID (so không phân biệt hoa thường, NFC).
    v = _nfc(r.get("id_so_song"))
    return v if v and "chờ" not in v.casefold() else ""


def summarize(rows):
    cols = set(rows[0]) if rows else set()
    ten = [_ten(r) for r in rows]
    if any(not t for t in ten):
        raise ValueError("Registry CSV có dòng thiếu tên tác phẩm")
    if len({t.casefold() for t in ten}) != len(ten):   # NFC + không phân biệt hoa thường (87783 b10)
        raise ValueError("Registry CSV có tên tác phẩm trùng")
    return {
        "tong_tac_pham": len(rows),
        "co_id_that": sum(1 for r in rows if _id(r)),
        "cho_registry": sum(1 for r in rows if not _id(r)),
        "wav_local": sum(1 for r in rows if (r.get("wav") or "").strip() == "WAV local") if "wav" in cols else None,
        "phan_loai": dict(Counter(r["phan_loai"] for r in rows)) if "phan_loai" in cols else None,
        "co_ho_so_nguon": sum(1 for r in rows if (r.get("ho_so_google_doc_id") or "").strip())
                          if "ho_so_google_doc_id" in cols else None,
        "tac_pham": ten,
    }
