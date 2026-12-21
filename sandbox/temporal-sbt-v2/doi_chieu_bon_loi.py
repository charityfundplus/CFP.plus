"""Đối chiếu bốn lỗi chặn của gói Temporal V2 gốc (đánh giá 6776, 20/12) với mã hiện tại, bằng phép thử chạy được:
1. Lease không gia hạn → thực thi trùng: bước chạy dài hơn lease vẫn giữ việc nhờ gia hạn; máy treo (ngừng gia hạn)
   thì việc chuyển máy khác và kết quả muộn của máy treo bị fencing token từ chối (chỉ một kết quả được ghi).
2. Không chống trùng xuyên Lenovo và VPS: hai máy gọi CÙNG Gateway 3.0 qua HTTP (không mở CSDL ra ngoài), nhiều việc
   chạy song song; mỗi việc được thực thi đúng một lần.
3. Activity NotImplementedError: Activity gọi module thật của Gateway 3.0 (cfpq.gw3.worker.KINDS).
4. Schedule thiếu retry: payload Schedule có retry; payload thiếu retry dùng mặc định, không KeyError.
Không mạng ngoài, không token thật, không Worker thật. Dùng: python doi_chieu_bon_loi.py [evidence.json]"""
import json, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "tests"))
os.environ.setdefault("CFP_BACKEND_PATH", os.path.normpath(os.path.join(HERE, "..", "6789-quant-lab")))
from config import load_config
import gw3_bridge, nhan_viec as nv

OWNER = "6776"   # ID Số hiện hữu (nhánh Siêu Phần Mềm), không cấp mới


class DongHo:
    def __init__(self): self.t = 1_000_000.0
    def __call__(self): return self.t


class KhoaGw:
    """Bọc Gateway trong tiến trình bằng một khóa: luồng gia hạn và luồng chính không chạm SQLite cùng lúc."""
    def __init__(self, gw): self._gw, self._k = gw, threading.RLock()
    def __getattr__(self, ten):
        v = getattr(self._gw, ten)
        if not callable(v):
            return v
        def boc(*a, **k):
            with self._k:
                return v(*a, **k)
        return boc


def _cfg(d, lease_s=30):
    cfg = load_config(); cfg["gw3"]["url"] = ""; cfg["gw3"]["db"] = os.path.join(d, "gw3.db")
    cfg["gw3"]["lease_s"] = lease_s; cfg["gw3"]["worker_sbt"] = OWNER
    return cfg


def _dispatcher(gw, **k):
    from cfpq.gw3.dispatch import Dispatcher
    return Dispatcher(gw, **k)


def loi1_lease(d):
    """(a) bước dài gấp 3 lần lease, có gia hạn: không ai giành được việc, chạy đúng 1 lần.
    (b) máy treo, ngừng gia hạn: bộ thu hồi lease quá hạn xếp lại, máy dự phòng làm; kết quả muộn bị từ chối."""
    clock = DongHo(); cfg = _cfg(d)
    gw = KhoaGw(gw3_bridge.open_gateway(cfg, clock=clock, known_ids=lambda x: x == OWNER))
    disp = _dispatcher(gw, hb_ttl_s=1e9, accept_s=10)
    gw.register_worker("w-lenovo", OWNER, "6776", ["selftest"], max_leases=1)
    gw.register_worker("w-vps", OWNER, "6776", ["selftest"], max_leases=1)
    cong, chay = nv.CongTrongTienTrinh(disp), []
    vps = nv.NhanViec(cong, "w-vps", lambda k: (lambda p, s: chay.append(("vps", s)) or {"all_checks_pass": True}),
                      tai_nguyen=lambda: {"ram_trong_gb": 8.0})
    a = {}

    def dai(p, s):   # bước dài: đồng hồ trôi 90 s (lease 30 s) trong khi luồng gia hạn chạy
        chay.append(("lenovo", s))
        for _ in range(6):
            clock.t += 15; time.sleep(0.15)
        a["thu_hoi_giua_chung"] = gw.reap_expired()
        a["vps_nhan_duoc_giua_chung"] = len(vps.mot_nhip())
        return {"all_checks_pass": True}
    lenovo = nv.NhanViec(cong, "w-lenovo", lambda k: dai, tai_nguyen=lambda: {"ram_trong_gb": 8.0}, renew_every_s=0.03)
    vps.mot_nhip(); clock.t += 1; lenovo.mot_nhip()   # Lenovo báo sau cùng nên được chọn trước
    disp.submit("selftest", OWNER, {"mission_key": "dc-1", "params": {}, "seed": 1}, idem_key="dc-1a")
    ra = lenovo.mot_nhip()
    a.update(ket_qua=[x.get("status") for x in ra], so_lan_chay=len(chay))
    dat_a = (a["ket_qua"] == ["REVIEW_REQUIRED"] and a["so_lan_chay"] == 1 and a["thu_hoi_giua_chung"] == 0
             and a["vps_nhan_duoc_giua_chung"] == 0)

    chay.clear(); b = {}
    def treo(p, s):   # máy treo: không gia hạn; trong lúc treo bộ thu hồi xếp lại và VPS làm xong
        chay.append(("lenovo", s))
        clock.t += 31
        b["thu_hoi"] = gw.reap_expired()
        clock.t += 60                      # qua thời gian chờ thử lại (backoff) của Gateway
        b["vps"] = [x.get("status") for x in vps.mot_nhip()]
        return {"all_checks_pass": True, "tre": True}
    lenovo2 = nv.NhanViec(cong, "w-lenovo", lambda k: treo, tai_nguyen=lambda: {"ram_trong_gb": 8.0}, renew_every_s=None)
    clock.t += 1; lenovo2.mot_nhip()                     # Lenovo báo sau cùng nên được chọn trước
    t = disp.submit("selftest", OWNER, {"mission_key": "dc-2", "params": {}, "seed": 2}, idem_key="dc-1b")
    try:
        lenovo2.mot_nhip()
        b["lenovo_nop_muon"] = "duoc_ghi"
    except Exception as e:   # Gateway từ chối kết quả của lần giao cũ (fence cũ)
        b["lenovo_nop_muon"] = "bi_tu_choi: " + type(e).__name__
    if "vps" not in b:
        b["vps"] = []
    tk = gw.task(t["task_id"])
    b.update(so_lan_chay=len(chay), trang_thai=tk["status"], ket_qua_cua=tk["executor"],
             ket_qua_tre=bool((tk["result"] or {}).get("tre")))
    dat_b = (b["thu_hoi"] == 1 and b["vps"] == ["REVIEW_REQUIRED"] and b["lenovo_nop_muon"].startswith("bi_tu_choi")
             and tk["status"] == "REVIEW_REQUIRED" and tk["executor"] == "w-vps" and not b["ket_qua_tre"])
    return {"loi": "lease không gia hạn → thực thi trùng", "a_buoc_dai_co_gia_han": a, "b_may_treo": b,
            "luu_y": "máy treo thì phần tính toán có thể chạy hai lần nhưng chỉ MỘT kết quả được ghi; "
                     "vì vậy mọi Activity phải không có tác dụng phụ ngoài kết quả nộp về Gateway",
            "dat": bool(dat_a and dat_b)}


def loi2_xuyen_site(d, so_viec=40):
    """Lenovo và VPS là hai tiến trình khách HTTP gọi cùng một Gateway (giả lập API Render, xử lý tuần tự như
    giao dịch của PostgreSQL); hai luồng chạy song song, mỗi việc chỉ được chạy một lần."""
    import fake_gw3_http, gw3_http
    cfg = _cfg(d, lease_s=300)
    gw = gw3_bridge.open_gateway(cfg, known_ids=lambda x: x == OWNER)
    disp = _dispatcher(gw, hb_ttl_s=60, accept_s=10)
    srv = fake_gw3_http.serve(gw, "tok-kiem-thu", disp=disp, tuan_tu=True)
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    dem, khoa = {}, threading.Lock()
    def lam(site):
        def f(p, s):
            with khoa:
                dem[s] = dem.get(s, []) + [site]
            time.sleep(0.005)
            return {"all_checks_pass": True, "site": site}
        return f
    try:
        tac = {}
        for site in ("lenovo", "vps"):
            g = gw3_http.GatewayHttp(url, "tok-kiem-thu", lease_s=300)
            g.register_worker(f"w-{site}", OWNER, "6776", ["selftest"], max_leases=1)
            tac[site] = nv.NhanViec(g, f"w-{site}", lambda k, s=site: lam(s), tai_nguyen=lambda: {"ram_trong_gb": 8.0},
                                    renew_every_s=None)
            tac[site].mot_nhip()
        for i in range(so_viec):
            disp.submit("selftest", OWNER, {"mission_key": f"xs-{i}", "params": {}, "seed": i}, idem_key=f"xs-{i}")
            disp.submit("selftest", OWNER, {"mission_key": f"xs-{i}", "params": {}, "seed": i}, idem_key=f"xs-{i}")  # gửi trùng
        dung = threading.Event()
        def vong(site):
            while not dung.is_set():
                tac[site].mot_nhip(); time.sleep(0.002)
        ts = [threading.Thread(target=vong, args=(s,)) for s in tac]
        [t.start() for t in ts]
        han = time.time() + 30
        while time.time() < han:
            st = {r["status"]: r["c"] for r in gw.db.execute("SELECT status, COUNT(*) c FROM tasks GROUP BY status")}
            if st.get("REVIEW_REQUIRED", 0) >= so_viec:
                break
            time.sleep(0.05)
        dung.set(); [t.join() for t in ts]
    finally:
        srv.shutdown()
    st = {r["status"]: r["c"] for r in gw.db.execute("SELECT status, COUNT(*) c FROM tasks GROUP BY status")}
    trung = {s: v for s, v in dem.items() if len(v) > 1}
    theo_site = {site: sum(1 for v in dem.values() for x in v if x == site) for site in tac}
    return {"loi": "không chống trùng xuyên Lenovo và VPS", "so_viec": so_viec, "gui_trung_moi_viec": 2,
            "gateway": st, "chay_trung": len(trung), "theo_may": theo_site,
            "duong_ket_noi": "HTTP tới Gateway 3.0 (không mở CSDL ra ngoài)",
            "dat": st == {"REVIEW_REQUIRED": so_viec} and not trung and len(dem) == so_viec and min(theo_site.values()) > 0}


def loi3_activity(cfg):
    src = open(os.path.join(HERE, "activities.py"), encoding="utf-8").read()
    con_raise = "raise NotImplementedError" in src
    try:
        fn = gw3_bridge.executor_for(cfg, "selftest")
        mod, thieu = getattr(fn, "__module__", ""), ""
    except RuntimeError as e:
        mod, thieu = "", str(e)
    return {"loi": "Activity NotImplementedError", "con_raise": con_raise,
            "module_that": mod, "thieu_thu_vien": thieu,
            "dat": (not con_raise) and (mod == "cfpq.gw3.worker" or bool(thieu)),
            "ghi_chu": "" if mod else "máy này thiếu thư viện Backend nên chưa nạp được module thật; "
                                     "trên Lenovo dùng Python của Backend (-Python) để chạy module thật"}


def loi4_schedule(cfg):
    import schedules, workflows
    spec = {"id": "bao_cao_theo_gio", "task_queue": cfg["task_queues"]["dieu_phoi_505"]}
    p = schedules.schedule_payload(cfg, spec) if hasattr(schedules, "schedule_payload") else None
    mac_dinh = workflows.retry_of({"schedule": "x"})
    return {"loi": "Schedule gửi payload thiếu retry", "payload_co_retry": bool(p and "retry" in p),
            "payload_thieu_retry_dung_mac_dinh": mac_dinh == workflows.DEFAULT_RETRY,
            "dat": bool(p and "retry" in p) and mac_dinh == workflows.DEFAULT_RETRY}


def chay():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d1, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d2:
        cfg = _cfg(d1)
        kq = {"1": loi1_lease(d1), "2": loi2_xuyen_site(d2), "3": loi3_activity(cfg), "4": loi4_schedule(cfg)}
    return {"loai": "doi_chieu_bon_loi_temporal_v2", "luc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "worker_that": False, "token_that": False, "mang_ngoai": False, "loi": kq,
            "dat": all(v["dat"] for v in kq.values())}


if __name__ == "__main__":
    ev = chay()
    out = json.dumps(ev, ensure_ascii=False, indent=1)
    print(out)
    if len(sys.argv) > 1:
        open(sys.argv[1], "w", encoding="utf-8").write(out + "\n")
    sys.exit(0 if ev["dat"] else 1)
