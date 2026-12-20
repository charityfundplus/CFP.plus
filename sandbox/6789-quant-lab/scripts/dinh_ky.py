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


_VER = re.compile(r"^0\.4\.2(\.[0-9]+)*\Z")


def lenovo_supervisor(max_phut: str = "30") -> dict:
    """Supervisor Lenovo (6776): đọc heartbeat trong thư mục state (CFP_LENOVO_STATE_DIR), chỉ đọc, không gọi mạng.
    Đạt khi: heartbeat mới (≤ max_phut phút), chế độ Observe (chưa nghiệm thu thì không Enforce), trạng thái GREEN,
    phiên bản 0.4.2(.x). Thiếu CFP_LENOVO_STATE_DIR (máy khác Lenovo) thì BỎ QUA: ok=None kèm bo_qua, không tính
    đạt cũng không tính trượt; main() báo tên việc trong danh sách bo_qua. Heartbeat sai dạng thì KHÔNG đạt, các việc
    khác vẫn chạy."""
    d = os.environ.get("CFP_LENOVO_STATE_DIR", "")
    if not d:   # máy khác Lenovo: bỏ qua, ghi rõ; không tính là đạt
        return {"ok": None, "bo_qua": "chưa đặt CFP_LENOVO_STATE_DIR (việc này chỉ chạy trên Lenovo)"}
    f = pathlib.Path(d) / "supervisor-heartbeat.json"
    if not f.is_file():
        return {"ok": False, "loi": "không thấy supervisor-heartbeat.json"}
    try:   # 87783 (d085a0a): tệp sai dạng chỉ làm việc này trượt, không dừng cả lượt kiểm
        hb = json.loads(f.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        return {"ok": False, "loi": f"heartbeat không đọc được: {type(e).__name__}"}
    if not isinstance(hb, dict):
        return {"ok": False, "loi": f"heartbeat sai dạng: cần đối tượng JSON, gặp {type(hb).__name__}"}
    try:
        t = datetime.fromisoformat(str(hb.get("t_utc", "")).replace("Z", "+00:00"))
        tuoi = (datetime.now(timezone.utc) - t).total_seconds() / 60
    except ValueError:
        return {"ok": False, "loi": "t_utc không đọc được"}
    ly_do = []
    if not (-5 <= tuoi <= float(max_phut)):
        ly_do.append(f"heartbeat cũ {tuoi:.0f} phút")
    if hb.get("mode") != "Observe":
        ly_do.append(f"chế độ {hb.get('mode')!r}, cần Observe trước nghiệm thu")
    if hb.get("status") != "GREEN":
        ly_do.append(f"trạng thái {hb.get('status')!r}")
    if not _VER.match(str(hb.get("version", ""))):
        ly_do.append(f"phiên bản {hb.get('version')!r}")
    return {"ok": not ly_do, "tuoi_phut": round(tuoi, 1), "mode": hb.get("mode"), "status": hb.get("status"),
            "version": hb.get("version"), "ly_do": ly_do}


BUILTIN = {"@sha256sums": sha256sums, "@ghim_lenovo": ghim_lenovo, "@lenovo_supervisor": lenovo_supervisor}


def run(job: dict, out: pathlib.Path) -> dict:
    lenh = [a.replace("{OUT}", str(out)) for a in job["lenh"]]
    if lenh[0].startswith("@"):
        if lenh[0] not in BUILTIN:
            return {"ok": False, "loi": f"không có phép kiểm {lenh[0]}"}
        try:
            return BUILTIN[lenh[0]](*lenh[1:])
        except (OSError, ValueError, TypeError) as e:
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
           # 87783 (d085a0a): không việc nào thật sự chạy (mọi việc bỏ qua) thì không tính đạt.
           "dat": any(not v.get("bo_qua") for v in res.values())
                  and all(v["ok"] is True for v in res.values() if not v.get("bo_qua")),
           "bo_qua": sorted(k for k, v in res.items() if v.get("bo_qua")),
           "ghi_chu": "Chạy tất định, không phiên AI, không token, không ghi kho. Không tự ACK: kết quả chờ kiểm chứng."}
    (out / f"dinh-ky-{branch}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return rep


if __name__ == "__main__":
    r = main(sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else None)
    print(json.dumps({"nhanh": r["nhanh"], "dat": r["dat"], "bo_qua": r["bo_qua"],
                      "viec": {k: v["ok"] for k, v in r["viec"].items()}},
                     ensure_ascii=False))
    sys.exit(0 if r["dat"] else 1)
