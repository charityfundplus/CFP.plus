"""Bộ giám sát bằng code cho Lenovo Local (Observe): không dùng SI AI, không sửa gì, không tự phục hồi.
Mỗi chu kỳ (mặc định 10 giây) kiểm: heartbeat Supervisor, API Render Sandbox, phiên bản Backend so với Render,
kết nối Temporal local, hàng đợi Gateway (cần token, chưa cấp thì ghi rõ), tài nguyên máy (CPU, RAM, ổ đĩa).
Sự cố (đổi từ đạt sang lỗi) ghi ngay vào su-co.jsonl kèm thời điểm, tính bằng giây; mỗi giờ gộp một tệp tong-hop-<giờ>.json.
Mạng: mỗi chu kỳ gọi https://cfp-forum-office-sandbox-p0.onrender.com (/api/health, /505/) và cổng Temporal trên máy này;
tối đa mỗi giờ một lần tải SHA256SUMS của commit Render từ https://raw.githubusercontent.com/charityfundplus/CFP.plus
(kiểm phiên bản Backend). Commit lấy từ trường build của /api/health, hoặc từ --commit nếu truyền.
Dùng: python giam_sat.py [--mot-lan] [--chu-ky 10] [--commit 165ebb7]
Biến: CFP_LENOVO_STATE_DIR (heartbeat Supervisor), CFP_GIAM_SAT_DIR (nơi ghi), CFP_BACKEND_PATH, TEMPORAL_SERVER_LOCAL.
0023 (P0 21/12/2026 05:32Z, vận hành nền): CFP_HB_MAX_GIAY (heartbeat tính bằng giây, ví dụ 90), CFP_BACKEND_LOCAL_URL
(chỉ http://127.0.0.1:<cổng>), CFP_KIEM_TRUNG=1 (đếm tiến trình Supervisor, Worker, Backend Local để chống chạy trùng).
Mỗi chu kỳ ghi canh-bao.json (các mục đang lỗi, kèm bước phục hồi ĐỀ XUẤT); không tự phục hồi (chưa bật trước nghiệm thu)."""
import json, os, re, shutil, socket, statistics, subprocess, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gw3_bridge

API = f"https://{gw3_bridge.GW3_HOST}"
DUONG_DAN_API = ("/api/health", "/505/")   # Render Sandbox: /health trả 404 (87783, 0016)


def _get(url, timeout=30):
    gw3_bridge.check_gw3_url(url.split("/", 3)[0] + "//" + url.split("/", 3)[2])   # chỉ máy Sandbox, https
    t0 = time.perf_counter()
    req = urllib.request.Request(url, headers={"User-Agent": "cfp-giam-sat-6776"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read(200_000)
        return r.status, round((time.perf_counter() - t0) * 1000, 1), body


def kiem_heartbeat(max_phut=30, now=None):
    d = os.environ.get("CFP_LENOVO_STATE_DIR", "")
    if not d:
        return {"ok": None, "ly_do": "chưa đặt CFP_LENOVO_STATE_DIR"}
    f = os.path.join(d, "supervisor-heartbeat.json")
    try:
        hb = json.loads(open(f, encoding="utf-8-sig").read())
        if not isinstance(hb, dict):
            raise ValueError("không phải đối tượng JSON")
        from datetime import datetime, timezone
        t = datetime.fromisoformat(str(hb.get("t_utc", "")).replace("Z", "+00:00"))
        tuoi = ((now or datetime.now(timezone.utc)) - t).total_seconds() / 60
    except (OSError, ValueError, TypeError, AttributeError) as e:   # TypeError: thời gian không có múi giờ (87783)
        # Lenovo 21/12 04:00Z: ghi rõ tệp đã tìm và thư mục có hay không, để biết Supervisor chưa đăng ký hay sai thư mục
        return {"ok": False, "ly_do": f"heartbeat không đọc được: {type(e).__name__}", "tep": f,
                "thu_muc_co": os.path.isdir(d)}
    mg = os.environ.get("CFP_HB_MAX_GIAY", "")
    if mg:   # 0023: phát hiện tính bằng giây (Supervisor ghi mỗi 30 giây)
        max_phut = float(mg) / 60
    ly_do = [x for x, sai in ((f"cũ {tuoi * 60:.0f} giây" if mg else f"cũ {tuoi:.0f} phút", not -5 <= tuoi <= max_phut),
                              (f"chế độ {hb.get('mode')!r}", hb.get("mode") != "Observe"),
                              (f"trạng thái {hb.get('status')!r}", hb.get("status") != "GREEN")) if sai]
    return {"ok": not ly_do, "tuoi_phut": round(tuoi, 1), "tuoi_giay": round(tuoi * 60), "ly_do": ly_do}


def _qua_han(e):
    import urllib.error
    return isinstance(e, TimeoutError) or "timeout" in type(e).__name__.lower() or (
        isinstance(e, urllib.error.URLError) and isinstance(getattr(e, "reason", None), TimeoutError))


def kiem_api(get=_get):
    """Render gói free ngủ sau 15 phút không có truy cập; lần đánh thức đầu có thể quá 30 giây (Lenovo 21/12 04:00Z).
    Hết giờ ở lần đầu thì thử lại một lần, chờ 90 giây, và ghi là đã phải đánh thức."""
    kq, danh_thuc = {}, False
    for p in DUONG_DAN_API:
        try:
            try:
                st, ms, body = get(API + p)
            except Exception as e:
                if not _qua_han(e) or danh_thuc:
                    raise
                danh_thuc = True
                st, ms, body = get(API + p, timeout=90)
            kq[p] = {"ok": st == 200, "ma": st, "ms": ms}
            if p == "/api/health" and st == 200:
                try:
                    h = json.loads(body)
                    kq[p]["phien_ban"] = h.get("version")
                    b = str(h.get("build") or "")
                    kq[p]["build"] = b[:12] if re.fullmatch(r"[0-9a-f]{7,40}", b) else None
                except (ValueError, AttributeError):
                    kq[p]["phien_ban"] = None
        except Exception as e:
            kq[p] = {"ok": False, "loi": type(e).__name__}
    return {"ok": all(v["ok"] for v in kq.values()), "duong_dan": kq, "phai_danh_thuc": danh_thuc}


def kiem_phien_ban(commit, cache={}):
    """So Backend trên máy với Render; chạy tối đa mỗi giờ một lần (đọc đĩa + một tệp nhỏ trên GitHub)."""
    goc = os.environ.get("CFP_BACKEND_PATH", "")
    if not commit or not goc:
        return {"ok": None, "ly_do": "chưa có commit Render hoặc CFP_BACKEND_PATH"}
    if cache.get("key") == (commit, goc) and time.time() - cache.get("t", 0) < 3600:
        return cache["kq"]
    import dong_bo_backend as db
    try:
        chuan, nguon = db.lay_chuan(commit)
        r = db.so(chuan, goc)
        kq = {"ok": r["dong_bo"], "nguon": nguon, "so_tep_chuan": r["so_tep_chuan"], "khop": r["khop"],
              "lech": len(r["lech"]), "thieu": len(r["thieu"]),
              # 0024 (P0 21/12/2026 16:03Z): tên từng tệp lệch/thiếu (đường dẫn tương đối trong 6789-quant-lab)
              "lech_tep": r["lech"][:30], "thieu_tep": r["thieu"][:30], "thu_muc_backend": os.path.basename(os.path.dirname(goc.rstrip("\\/")))}
    except Exception as e:
        kq = {"ok": False, "loi": type(e).__name__}
    cache.update(key=(commit, goc), t=time.time(), kq=kq)
    return kq


def kiem_temporal(addr=None):
    addr = addr if addr is not None else os.environ.get("TEMPORAL_SERVER_LOCAL", "localhost:7233")
    if not addr:
        return {"ok": None, "ly_do": "chưa có địa chỉ Temporal"}
    host, _, port = addr.rpartition(":")
    if host not in ("localhost", "127.0.0.1"):
        return {"ok": False, "ly_do": "chỉ kiểm Temporal trên máy này"}
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=3):
            return {"ok": True, "ms": round((time.perf_counter() - t0) * 1000, 1)}
    except (OSError, ValueError) as e:
        return {"ok": False, "loi": type(e).__name__}


def kiem_backend_local(url=None):
    """Backend Local (127.0.0.1) trả /health ok. Chỉ địa chỉ loopback."""
    url = url if url is not None else os.environ.get("CFP_BACKEND_LOCAL_URL", "")
    if not url:
        return {"ok": None, "ly_do": "chưa đặt CFP_BACKEND_LOCAL_URL"}
    import urllib.parse
    u = urllib.parse.urlparse(url)
    if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost"):
        return {"ok": False, "ly_do": "chỉ kiểm Backend Local trên 127.0.0.1"}
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=5) as r:
            h = json.loads(r.read(20_000) or b"{}")
        return {"ok": bool(h.get("ok")), "ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as e:
        return {"ok": False, "loi": type(e).__name__}


MAU_TIEN_TRINH = {"supervisor": r"(^|[\\/\" ])supervisor\.ps1",
                  "worker": r"temporal-sbt-v2[\\/](worker|chay_luong_that)\.py",
                  "backend_local": r"cfpq\.api:app_from_env"}


# 0024 (87783 b43): phần đuôi lệnh PowerShell tạo mỗi dòng "pid<TAB>pid cha<TAB>dòng lệnh". Tab tạo bằng [char]9 (chuỗi nháy
# đơn của PowerShell không hiểu `t). Tách riêng thành hằng để test chạy đúng chuỗi này bằng pwsh.
PS_DUOI_TIEN_TRINH = ("ForEach-Object { $t = [char]9; [string]$_.ProcessId + $t + [string]$_.ParentProcessId + $t + "
                      "[string]$_.CommandLine }")
PS_TIEN_TRINH = "Get-CimInstance Win32_Process | " + PS_DUOI_TIEN_TRINH


def _doc_tien_trinh(text):
    out = []
    for x in (text or "").splitlines():
        p = x.split("\t", 2)
        if len(p) == 3 and p[0].strip().isdigit() and p[1].strip().isdigit() and p[2].strip():
            out.append((int(p[0]), int(p[1]), p[2].strip()))
    return out


def _dong_lenh():
    """Tiến trình đang chạy: (pid, pid cha, dòng lệnh). Windows: một lần gọi CIM (chỉ đọc); Linux: /proc.
    0024: có pid cha để gộp cặp python venv (trình chuyển hướng) -> python gốc thành MỘT tiến trình.
    Không đọc được (PowerShell lỗi, không có dòng nào) -> None, KHÔNG coi là 0 tiến trình."""
    if os.name == "nt":
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", PS_TIEN_TRINH],
                               capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace")
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0:
            return None
        return _doc_tien_trinh(r.stdout) or None
    out = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                cl = open(f"/proc/{d}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace").strip()
                ppid = int(open(f"/proc/{d}/stat").read().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                continue
            if cl:
                out.append((int(d), ppid, cl))
    return out or None


def dem_tien_trinh(dong, mau):
    """Đếm tiến trình khớp mẫu; tiến trình con có cha CŨNG khớp cùng mẫu (vd python venv -> python gốc trên Windows)
    được tính chung với cha. Phần tử là (pid, cha, lệnh) hoặc chuỗi lệnh (khi đó mỗi dòng là một tiến trình)."""
    khop = [x for x in dong if re.search(mau, x[2] if isinstance(x, tuple) else x)]
    pids = {x[0] for x in khop if isinstance(x, tuple)}
    goc = [x for x in khop if not (isinstance(x, tuple) and x[1] in pids)]
    return len(goc), len(khop) - len(goc)


def kiem_trung_lap(dong=None, cache={}):
    """Chống chạy trùng: Supervisor đúng 1, Worker tối đa 1, Backend Local tối đa 1. Đọc lại mỗi 30 giây.
    0024: cặp cha-con cùng mẫu (python venv -> python gốc) tính là một; chỉ báo, không bao giờ tự dừng tiến trình."""
    if dong is None and os.environ.get("CFP_KIEM_TRUNG") != "1":
        return {"ok": None, "ly_do": "chưa bật CFP_KIEM_TRUNG"}
    if dong is None:
        if time.time() - cache.get("t", 0) < 30 and "kq" in cache:
            return cache["kq"]
        dong = _dong_lenh()
        if not dong:
            kq = {"ok": None, "ly_do": "không đọc được danh sách tiến trình (không coi là 0)"}
            cache.update(t=time.time(), kq=kq)
            return kq
    tinh = {k: dem_tien_trinh(dong, m) for k, m in MAU_TIEN_TRINH.items()}
    dem = {k: v[0] for k, v in tinh.items()}
    con_gop = {k: v[1] for k, v in tinh.items() if v[1]}
    ly_do = [x for x, sai in ((f"Supervisor {dem['supervisor']} tiến trình", dem["supervisor"] != 1),
                              (f"Worker {dem['worker']} tiến trình", dem["worker"] > 1),
                              (f"Backend Local {dem['backend_local']} tiến trình", dem["backend_local"] > 1)) if sai]
    kq = {"ok": not ly_do, "dem": dem, "ly_do": ly_do, "con_gop_voi_cha": con_gop}
    cache.update(t=time.time(), kq=kq)
    return kq


# Bước phục hồi ĐỀ XUẤT cho từng mục (chưa tự chạy: chỉ đạo 21/12/2026 05:16Z, chưa bật trước nghiệm thu)
PHUC_HOI = {"heartbeat": "Start-ScheduledTask CFP-Supervisor (Observe)",
            "backend_local": "Start-ScheduledTask CFP6789-API-Local",
            "temporal": "kiểm tiến trình temporal và cổng 7233; Supervisor Enforce chỉ khi anh duyệt",
            "trung_lap": "dừng bản thừa do người vận hành chọn; không tự dừng tiến trình",
            "api": "chờ Render thức (gói free), thử lại; quá 3 chu kỳ thì báo 6789",
            "tai_nguyen": "giảm tải: hoãn việc mới, báo 505"}


def kiem_hang_doi():
    return {"ok": None, "ly_do": "cần token tác nhân do Human Governance cấp; chưa đọc hàng đợi Gateway"}


def _cpu_mau():
    """(bận, tổng) tích luỹ của CPU; Windows qua GetSystemTimes, Linux qua /proc/stat."""
    if os.name == "nt":
        import ctypes
        ft = [ctypes.c_ulonglong() for _ in range(3)]
        ctypes.windll.kernel32.GetSystemTimes(*[ctypes.byref(x) for x in ft])
        ranh, nhan, nguoi = (x.value for x in ft)   # nhân (kernel) đã gồm thời gian rảnh
        return nhan + nguoi - ranh, nhan + nguoi
    v = [int(x) for x in open("/proc/stat").readline().split()[1:]]
    ranh = v[3] + (v[4] if len(v) > 4 else 0)
    return sum(v) - ranh, sum(v)


def cpu_pct(cua_so_s=0.25, mau=_cpu_mau):
    b1, t1 = mau(); time.sleep(cua_so_s); b2, t2 = mau()
    return round(100.0 * (b2 - b1) / (t2 - t1), 1) if t2 > t1 else 0.0


def kiem_tai_nguyen(goc="."):
    du = shutil.disk_usage(os.path.abspath(goc))
    kq = {"dia_trong_gb": round(du.free / 2**30, 1), "dia_dung_pct": round(100 * du.used / du.total, 1)}
    try:
        if os.name == "nt":
            import ctypes
            class M(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("pct", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in
                            ("tong", "trong", "pt", "pf", "vt", "vf", "ve")]
            m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            kq["ram_dung_pct"] = int(m.pct)
        else:
            mi = dict(l.split(":", 1) for l in open("/proc/meminfo") if ":" in l)
            tong, con = int(mi["MemTotal"].split()[0]), int(mi["MemAvailable"].split()[0])
            kq["ram_dung_pct"] = round(100 * (tong - con) / tong, 1)
    except Exception:
        pass
    try:
        kq["cpu_pct"] = cpu_pct()
    except Exception:
        pass
    kq["ok"] = kq["dia_dung_pct"] < 95 and kq.get("ram_dung_pct", 0) < 95 and kq.get("cpu_pct", 0) < 95
    return kq


def _an_toan(fn, *a):
    """Một phép kiểm hỏng không bao giờ làm dừng bộ giám sát: ghi thành lỗi của mục đó (87783, 0016)."""
    try:
        return fn(*a)
    except Exception as e:
        return {"ok": False, "loi": f"{type(e).__name__}: {str(e)[:120]}"}


def mot_chu_ky(commit="", get=_get):
    api = _an_toan(kiem_api, get)
    build = (api.get("duong_dan", {}).get("/api/health") or {}).get("build") if isinstance(api, dict) else None
    return {"luc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "heartbeat": _an_toan(kiem_heartbeat), "api": api,
            "phien_ban": _an_toan(kiem_phien_ban, commit or build or ""),
            "temporal": _an_toan(kiem_temporal), "hang_doi": _an_toan(kiem_hang_doi),
            "tai_nguyen": _an_toan(kiem_tai_nguyen), "backend_local": _an_toan(kiem_backend_local),
            "trung_lap": _an_toan(kiem_trung_lap)}


class SoGhi:
    """Ghi sự cố khi một mục đổi sang lỗi hoặc hết lỗi; gộp theo giờ. Chỉ ghi trong thư mục riêng."""
    def __init__(self, thu_muc):
        self.d = thu_muc; os.makedirs(thu_muc, exist_ok=True); self.truoc = {}; self.gio = None; self.mau = []

    def ghi(self, kq):
        for muc, v in kq.items():
            if muc == "luc":
                continue
            ok = v.get("ok")
            if muc in self.truoc and ok is not None and ok != self.truoc[muc]:
                with open(os.path.join(self.d, "su-co.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"luc": kq["luc"], "muc": muc, "tu": self.truoc[muc], "sang": ok,
                                        "chi_tiet": v}, ensure_ascii=False) + "\n")
            if ok is not None:
                self.truoc[muc] = ok
        loi = {m: {"chi_tiet": v, "phuc_hoi_de_xuat": PHUC_HOI.get(m, "")} for m, v in kq.items()
               if m != "luc" and isinstance(v, dict) and v.get("ok") is False}
        tam = os.path.join(self.d, "canh-bao.json.tmp")
        with open(tam, "w", encoding="utf-8") as f:   # ghi nguyên tử: người đọc không thấy tệp dở dang
            f.write(json.dumps({"luc": kq["luc"], "so_loi": len(loi), "loi": loi, "tu_phuc_hoi": False},
                               ensure_ascii=False, indent=1) + "\n")
        os.replace(tam, os.path.join(self.d, "canh-bao.json"))
        gio = kq["luc"][:13]
        if self.gio and gio != self.gio:
            self.gop()
        self.gio = gio; self.mau.append(kq)

    def gop(self):
        if not self.mau:
            return None
        tong = {}
        for kq in self.mau:
            for muc, v in kq.items():
                if muc != "luc":
                    t = tong.setdefault(muc, {"dat": 0, "loi": 0, "chua_do": 0})
                    t["dat" if v.get("ok") is True else "loi" if v.get("ok") is False else "chua_do"] += 1
        ms = [p["ms"] for kq in self.mau for p in (kq.get("api") or {}).get("duong_dan", {}).values() if "ms" in p]
        out = {"gio_utc": self.gio, "so_chu_ky": len(self.mau), "muc": tong,
               "api_ms": {"p50": statistics.median(ms), "max": max(ms)} if ms else None}
        p = os.path.join(self.d, f"tong-hop-{self.gio.replace(':', '').replace('-', '').replace('T', '-')}.json")
        open(p, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
        self.mau = []
        return p


def main(argv):
    chu_ky = float(argv[argv.index("--chu-ky") + 1]) if "--chu-ky" in argv else 10.0
    commit = argv[argv.index("--commit") + 1] if "--commit" in argv else ""
    so = SoGhi(os.environ.get("CFP_GIAM_SAT_DIR") or os.path.join(HERE, "state", "giam-sat"))
    while True:
        kq = mot_chu_ky(commit)
        so.ghi(kq)
        if "--mot-lan" in argv:
            so.gop()
            print(json.dumps(kq, ensure_ascii=False, indent=1))
            return 0
        time.sleep(max(1.0, chu_ky))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
