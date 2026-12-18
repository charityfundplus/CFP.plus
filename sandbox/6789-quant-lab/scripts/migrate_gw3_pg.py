"""Migration Gateway 3.0 trên PostgreSQL — chạy bằng tài khoản OWNER, tách khỏi dịch vụ (ADDENDUM 01, 87783).

Tạo lược đồ cộng thêm, idempotent, không xoá gì; cấp cho tài khoản vận hành ĐÚNG quyền tối thiểu:
  tasks, workers: SELECT, INSERT, UPDATE • reviews, audit: SELECT, INSERT (chỉ ghi thêm) • sequence audit: USAGE.
Không DELETE, không TRUNCATE, không DDL cho tài khoản vận hành. Dịch vụ chạy với CFPQ_GW3_MIGRATE=0.
Chuỗi kết nối KHÔNG truyền qua dòng lệnh (lộ trong lịch sử shell): đặt trong biến môi trường.

Ví dụ:  CFPQ_GW3_OWNER_URL=postgresql://<owner>@<host>:5432/<db> \
        python scripts/migrate_gw3_pg.py --schema cfpq_gw3 --runtime-role cfpq_gw3_app
        python scripts/migrate_gw3_pg.py --print-grants --schema cfpq_gw3 --runtime-role cfpq_gw3_app   (chỉ in SQL)
"""

import argparse
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.gw3.core import migrate_pg, runtime_grant_sql  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--schema", default="cfpq_gw3")
    ap.add_argument("--runtime-role", default=None)
    ap.add_argument("--url-env", default="CFPQ_GW3_OWNER_URL")
    ap.add_argument("--print-grants", action="store_true")
    a = ap.parse_args()
    if a.print_grants:
        print(";\n".join(runtime_grant_sql(a.schema, a.runtime_role or "cfpq_gw3_app")) + ";")
        return 0
    url = os.environ.get(a.url_env, "")
    if not url:
        print(f"Thiếu biến môi trường {a.url_env} (chuỗi kết nối tài khoản owner)", file=sys.stderr)
        return 2
    rep = migrate_pg(url, a.schema, a.runtime_role)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0 if rep["after"]["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
