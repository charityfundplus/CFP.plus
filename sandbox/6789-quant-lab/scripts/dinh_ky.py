"""Việc định kỳ của một nhánh (SLT 6789, SPM 6776) theo config/sbt_mau.json, chạy tất định, không cần phiên AI.

Mỗi việc là một script có sẵn trong kho hoặc một phép kiểm dựng sẵn (@sha256sums, @ghim_lenovo). Kết quả ghi
ra <thư_mục_ra>/dinh-ky-<nhánh>.json; mã thoát 0 khi mọi việc đạt, 1 khi có việc không đạt.
Không ghi gì vào kho, không gọi mạng, không cần token, không đăng ký lịch (Task Scheduler/cron do người vận hành
bật sau khi HUB 69 được nghiệm thu).

Dùng:  python scripts/dinh_ky.py 6789 <thư_mục_ra_mới> [config/sbt_mau.json]
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
UTC7 = timezone(timedelta(hours=7))
_PIN = re.compile(r'^\s*"([^"]+)"\s*=\s*"([0-9a-f]{64})"\s*$')


def _sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sha256sums(path: str) -> dict:
    """Kiểm một tệp SHA256SUMS (định dạng sha256sum) so với tệp thật bên cạnh."""
    f = (ROOT / path).resolve()
    if ROOT not in f.parents:
        return {"ok": False, "loi": "đường dẫn ra ngoài thư mục Backend"}
    lech = []
    n = 0
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        h, name = line.split(None, 1)
        name = name.lstrip("*")
        n += 1
        t = f.parent / name
        if not t.is_file() or _sha(t) != h:
            lech.append(name)
    return {"ok": n > 0 and not lech, "so_tep": n, "lech": lech}


def ghim_lenovo(path: str) -> dict:
    """Bảng SHA256 ghim trong TAI-VA-CHAY.ps1 phải khớp tệp trong gói (lệnh một dòng của Lenovo dựa vào nó)."""
    f = (ROOT / path).resolve()
    if ROOT.parent not in f.parents:
        return {"ok": False, "loi": "đường dẫn ra ngoài thư mục sandbox"}
    base = f.parent.parent
    lech, n = [], 0
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        m = _PIN.match(line)
        if m:
            n += 1
            t = base / m.group(1)
            if not t.is_file() or _sha(t) != m.group(2):
                lech.append(m.group(1))
    return {"ok": n > 0 and not lech, "so_tep": n, "lech": lech}


BUILTIN = {"@sha256sums": sha256sums, "@ghim_lenovo": ghim_lenovo}


def run(job: dict, out: pathlib.Path) -> dict:
    lenh = [a.replace("{OUT}", str(out)) for a in job["lenh"]]
    if lenh[0].startswith("@"):
        if lenh[0] not in BUILTIN:
            return {"ok": False, "loi": f"không có phép kiểm {lenh[0]}"}
        try:
            return BUILTIN[lenh[0]](*lenh[1:])
        except (OSError, ValueError) as e:
            return {"ok": False, "loi": f"{type(e).__name__}: {e}"[:300]}
    script = (ROOT / lenh[0]).resolve()
    if script.parent != ROOT / "scripts" or not script.is_file():
        return {"ok": False, "loi": "chỉ chạy script có sẵn trong scripts/"}
    r = subprocess.run([sys.executable, str(script), *lenh[1:]], cwd=ROOT, capture_output=True, text=True,
                       timeout=1800, env={**os.environ, "PYTHONPATH": str(ROOT)})
    return {"ok": r.returncode == 0, "ma_thoat": r.returncode,
            "dong_cuoi": (r.stdout.strip().splitlines() or [""])[-1][:300]}


def main(branch: str, out: pathlib.Path, cfg_path: pathlib.Path | None = None) -> dict:
    cfg = json.loads((cfg_path or ROOT / "config" / "sbt_mau.json").read_text(encoding="utf-8"))
    jobs = cfg["viec_dinh_ky"].get(branch)
    if not jobs or branch not in cfg["nhanh"]:
        raise SystemExit(f"Nhánh {branch} không có việc định kỳ trong cấu hình")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} đã có dữ liệu, không ghi đè")
    out.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC7).isoformat(timespec="seconds")
    res = {j["ma"]: {"lich": j["lich"], **run(j, out)} for j in jobs}
    rep = {"nhanh": branch, "vai": cfg["nhanh"][branch], "bat_dau_utc7": started,
           "xong_utc7": datetime.now(UTC7).isoformat(timespec="seconds"), "viec": res,
           "dat": all(v["ok"] for v in res.values()),
           "ghi_chu": "Chạy tất định, không phiên AI, không token, không ghi kho. Không tự ACK: kết quả chờ kiểm chứng."}
    (out / f"dinh-ky-{branch}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return rep


if __name__ == "__main__":
    r = main(sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else None)
    print(json.dumps({"nhanh": r["nhanh"], "dat": r["dat"], "viec": {k: v["ok"] for k, v in r["viec"].items()}},
                     ensure_ascii=False))
    sys.exit(0 if r["dat"] else 1)
