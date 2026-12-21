"""Migration kho Siêu Bộ Tam + token tác nhân trên PostgreSQL — chạy bằng tài khoản OWNER, tách khỏi dịch vụ.

Cộng thêm, idempotent, không xoá gì. Tài khoản vận hành nhận SELECT, INSERT, UPDATE trên các bảng, USAGE trên schema
và sequence, search_path mặc định = schema; RLS + FORCE trên mọi bảng; PUBLIC/anon/authenticated không có quyền.
Dịch vụ chạy với CFPQ_SBT_MIGRATE=0. Chuỗi kết nối KHÔNG truyền qua dòng lệnh: đặt trong biến môi trường.

Ví dụ:  CFPQ_SBT_OWNER_URL=postgresql://<owner>@<host>:5432/<db> \\
        python scripts/migrate_sbt_pg.py --schema cfpq_sbt --runtime-role cfpq_sbt_app
        python scripts/migrate_sbt_pg.py --print-grants --schema cfpq_sbt --runtime-role cfpq_sbt_app   (chỉ in SQL)
"""
import argparse
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.sbt.migrate_pg import all_tables, migrate_sbt_pg, runtime_sql  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--schema", default="cfpq_sbt")
    ap.add_argument("--runtime-role", default=None)
    ap.add_argument("--url-env", default="CFPQ_SBT_OWNER_URL")
    ap.add_argument("--print-grants", action="store_true")
    a = ap.parse_args()
    if a.print_grants:
        print("\n".join(s + ";" for s in runtime_sql(a.schema, a.runtime_role or "cfpq_sbt_app", all_tables())))
        return 0
    url = os.environ.get(a.url_env)
    if not url:
        print(f"Thiếu biến môi trường {a.url_env} (chuỗi kết nối owner)", file=sys.stderr)
        return 2
    print(json.dumps(migrate_sbt_pg(url, a.schema, a.runtime_role), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
