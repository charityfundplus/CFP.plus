"""Báo cáo bằng phần mềm, không dùng SI AI: đọc tong-hop-*.json và su-co.jsonl của giam_sat.py, viết một báo cáo ngắn
(bao-cao-<ngày>.md + .json) cho 505. Chỉ đọc dữ liệu giám sát; không gọi mạng.
Dùng: python bao_cao.py [thư mục giám sát] [số giờ, mặc định 24]"""
import glob, json, os, sys, time


def tao(thu_muc, so_gio=24, now=None):
    now = now or time.time()
    moc = time.strftime("%Y%m%d-%H", time.gmtime(now - so_gio * 3600))
    tong, chu_ky, api_ms = {}, 0, []
    for p in sorted(glob.glob(os.path.join(thu_muc, "tong-hop-*.json"))):
        if os.path.basename(p)[9:20] < moc:
            continue
        try:
            th = json.load(open(p, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        chu_ky += th.get("so_chu_ky", 0)
        if th.get("api_ms"):
            api_ms.append(th["api_ms"]["p50"])
        for muc, c in (th.get("muc") or {}).items():
            t = tong.setdefault(muc, {"dat": 0, "loi": 0, "chua_do": 0})
            for k in t:
                t[k] += int(c.get(k, 0))
    su_co = []
    sc = os.path.join(thu_muc, "su-co.jsonl")
    if os.path.exists(sc):
        with open(sc, "rb") as f:
            for dong in f:
                try:
                    x = json.loads(dong.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    continue
                if str(x.get("luc", "")).replace("-", "").replace("T", "-")[:11] >= moc:
                    su_co.append({k: x.get(k) for k in ("luc", "muc", "tu", "sang")})
    cuoi = {}
    for x in sorted(su_co, key=lambda x: str(x["luc"])):
        cuoi[x["muc"]] = x["sang"]
    dang_loi = sorted(m for m, ok in cuoi.items() if ok is False)
    ty_le = {m: (round(100 * c["dat"] / (c["dat"] + c["loi"]), 1) if c["dat"] + c["loi"] else None) for m, c in tong.items()}
    return {"so_gio": so_gio, "so_chu_ky": chu_ky, "ty_le_dat_pct": ty_le, "su_co": len(su_co), "dang_loi": dang_loi,
            "api_ms_p50_theo_gio": api_ms[-24:], "chua_do": sorted(m for m, c in tong.items() if c["dat"] + c["loi"] == 0),
            "tao_luc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "si_ai": False}


def md(r):
    dong = [f"# Báo cáo vận hành Lenovo • {r['tao_luc']} • {r['so_gio']} giờ", "",
            f"- Chu kỳ giám sát: {r['so_chu_ky']}; sự cố đổi trạng thái: {r['su_co']}",
            f"- Đang lỗi: {', '.join(r['dang_loi']) or 'không'}",
            f"- Chưa đo (chờ quyền hoặc cấu hình): {', '.join(r['chua_do']) or 'không'}"]
    dong += [f"- {m}: {v}% đạt" for m, v in sorted(r["ty_le_dat_pct"].items()) if v is not None]
    dong += ["", "Tạo bằng phần mềm (bao_cao.py), không dùng SI AI. SANDBOX • Observe."]
    return "\n".join(dong) + "\n"


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else (os.environ.get("CFP_GIAM_SAT_DIR") or "state/giam-sat")
    r = tao(d, int(sys.argv[2]) if len(sys.argv) > 2 else 24)
    ngay = time.strftime("%Y%m%d", time.gmtime())
    open(os.path.join(d, f"bao-cao-{ngay}.json"), "w", encoding="utf-8").write(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
    open(os.path.join(d, f"bao-cao-{ngay}.md"), "w", encoding="utf-8").write(md(r))
    print(md(r))
