# CFP+ • Sao lưu và kiểm tra tệp SQLite của Temporal (dùng bởi backup-temporal-db.ps1)
# backup: mở bản gốc CHỈ ĐỌC (mode=ro) rồi dùng SQLite Online Backup API -> bản sao nhất quán kể cả khi Temporal đang ghi.
# verify: PRAGMA integrity_check + đếm dòng từng bảng trên một tệp (bản sao hoặc bản khôi phục), không sửa gì.
# Chạy với python -I để không nạp mã lạ từ thư mục hiện tại.
import json
import os
import pathlib
import sqlite3
import sys
import time


def ro_uri(path):
    return pathlib.Path(path).resolve().as_uri() + "?mode=ro"


def table_counts(con):
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    out = {}
    for n in names:
        try:
            out[n] = con.execute('SELECT COUNT(*) FROM "%s"' % n.replace('"', '""')).fetchone()[0]
        except sqlite3.Error as e:
            out[n] = "error: %s" % e
    return out


def describe(path):
    con = sqlite3.connect(ro_uri(path), uri=True, timeout=30)
    try:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        journal = con.execute("PRAGMA journal_mode").fetchone()[0]
        return {"file": str(path), "bytes": os.path.getsize(path), "integrity": integrity, "journal_mode": journal, "tables": table_counts(con)}
    finally:
        con.close()


def backup(src, dest):
    if os.path.exists(dest):
        raise SystemExit("Đích đã tồn tại, không ghi đè: %s" % dest)
    t0 = time.time()
    s = sqlite3.connect(ro_uri(src), uri=True, timeout=30)
    d = sqlite3.connect(dest)
    try:
        with s:
            src_counts = table_counts(s)
        s.backup(d, pages=-1)
    finally:
        d.close()
        s.close()
    info = describe(dest)
    info["source"] = str(src)
    info["source_counts_at_backup"] = src_counts
    info["seconds"] = round(time.time() - t0, 2)
    return info


def main():
    if len(sys.argv) < 3:
        raise SystemExit("Dùng: cfp_sqlite_backup.py backup <src> <dest> | verify <db>")
    mode = sys.argv[1]
    if mode == "backup" and len(sys.argv) == 4:
        result = backup(sys.argv[2], sys.argv[3])
    elif mode == "verify":
        result = describe(sys.argv[2])
    else:
        raise SystemExit("Tham số không hợp lệ")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
