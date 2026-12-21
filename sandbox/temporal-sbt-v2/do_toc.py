"""Đo tốc độ điều phối thật của cầu nối Temporal V2 → Gateway 3.0 (gửi → nhận → xong), không gọi mạng.
Chạy trên Gateway trong tiến trình (SQLite tạm), việc selftest rỗng: đây là độ trễ của phần điều phối, KHÔNG phải năng lực
của Render/PostgreSQL hay của một SBT (chỉ đạo 22:24Z mục 12). Ghi Evidence JSON.
Dùng: python3 do_toc.py [so_viec] [so_tac_nhan] [tep_evidence.json]"""
import json, os, statistics, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("CFP_BACKEND_PATH", os.path.normpath(os.path.join(HERE, "..", "6789-quant-lab")))
from config import load_config
import gw3_bridge


def _pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))], 2)


def do(so_viec=200, so_tac_nhan=4, owner="6776"):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        cfg = load_config(); cfg["gw3"]["url"] = ""; cfg["gw3"]["db"] = os.path.join(d, "gw3.db")
        cfg["gw3"]["worker_sbt"] = owner
        gw = gw3_bridge.open_gateway(cfg)
        ten = [f"w-do-{i}" for i in range(so_tac_nhan)]
        for w in ten:
            gw3_bridge.register(cfg, gw, w, ["selftest"])
        ex = lambda p, s: {"all_checks_pass": True}
        kq, loi, khoa = [], [], threading.Lock()

        def chay(w, chi_so):
            for i in chi_so:
                p = {"kind": "selftest", "owner_sbt": owner, "idempotency_key": f"do-toc-{i}", "params": {}, "seed": i}
                try:
                    r = gw3_bridge.run_step(gw, p, w, ex)
                except Exception as e:
                    with khoa: loi.append(f"{type(e).__name__}: {str(e)[:120]}")
                    continue
                with khoa: kq.append(r)
        bat_dau = time.perf_counter()
        luong = [threading.Thread(target=chay, args=(w, range(i, so_viec, so_tac_nhan))) for i, w in enumerate(ten)]
        for t in luong: t.start()
        for t in luong: t.join()
        tong_s = time.perf_counter() - bat_dau
        xong = [r for r in kq if r["status"] == "REVIEW_REQUIRED"]
        tong = [r["thoi_gian_ms"]["tong"] for r in xong]
        nhan = [r["thoi_gian_ms"]["gui_den_nhan"] for r in xong]
        trang_thai = {}
        for r in kq:
            trang_thai[r["status"]] = trang_thai.get(r["status"], 0) + 1
        ban_ghi = gw.db.execute("SELECT status, COUNT(*) c FROM tasks GROUP BY status").fetchall()
        return {
            "loai_do": "cau_noi_temporal_v2_gw3_trong_tien_trinh_sqlite",
            "canh_bao": "Độ trễ điều phối trên một máy, việc rỗng; không phải năng lực Render/PostgreSQL hay của SBT",
            "so_viec": so_viec, "so_tac_nhan": so_tac_nhan, "xong": len(xong), "loi": loi[:5], "so_loi": len(loi),
            "trang_thai": trang_thai, "gateway": {x["status"]: x["c"] for x in ban_ghi},
            "tong_ms": {"p50": _pct(tong, 50), "p95": _pct(tong, 95), "max": round(max(tong), 2) if tong else None,
                        "tb": round(statistics.mean(tong), 2) if tong else None},
            "gui_den_nhan_ms": {"p50": _pct(nhan, 50), "p95": _pct(nhan, 95)},
            "thoi_gian_s": round(tong_s, 3), "viec_moi_giay": round(len(xong) / tong_s, 1) if tong_s else None,
            "python": sys.version.split()[0], "luc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    r = do(n, k)
    out = json.dumps(r, ensure_ascii=False, indent=1)
    print(out)
    if len(sys.argv) > 3:
        open(sys.argv[3], "w", encoding="utf-8").write(out + "\n")
    sys.exit(0 if r["xong"] == n and not r["so_loi"] else 1)
