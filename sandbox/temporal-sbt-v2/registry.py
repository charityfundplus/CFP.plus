"""Đọc Registry thật từ CSV 14 tác phẩm. Không ID giả, không số liệu cố định."""
import csv, os
from collections import Counter

def load_registry(csv_path):
    with open(csv_path, encoding="utf-8") as f:
        return list(csv.DictReader(f))

def summarize(rows):
    return {
        "tong_tac_pham": len(rows),
        "co_id_that": sum(1 for r in rows if r["id_so_song"].strip() and "chờ" not in r["id_so_song"]),
        "cho_registry": sum(1 for r in rows if "chờ" in r["id_so_song"]),
        "wav_local": sum(1 for r in rows if r["wav"].strip() == "WAV local"),
        "phan_loai": dict(Counter(r["phan_loai"] for r in rows)),
        "tac_pham": [r["tac_pham"] for r in rows],
    }
