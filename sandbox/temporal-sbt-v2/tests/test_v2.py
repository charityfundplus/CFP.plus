import json, os, sys, tempfile, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "..")
sys.path.insert(0, BASE); sys.path.insert(0, HERE)
os.environ.setdefault("CFP_BACKEND_PATH", os.path.normpath(os.path.join(BASE, "..", "6789-quant-lab")))
from config import load_config, server_address
from registry import load_registry, summarize
from adapters import build_adapters
from schedules import schedule_specs, schedule_payload
from workflows import retry_of, steps_of, step_payload
import gw3_bridge

CSV = os.environ.get("CFP_REGISTRY_CSV") or os.path.normpath(
    os.path.join(BASE, "../../10-tong-team-sbt-muse/16-ra-soat-14-tac-pham-2026-12-20.csv"))
OWNER = "6776"   # ID Số hiện hữu (nhánh 6776 trong Gateway 3.0), chỉ dùng trong kiểm thử


class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


def cfg_tmp(d):
    cfg = load_config()
    cfg["gw3"]["db"] = os.path.join(d, "gw3.db"); cfg["gw3"]["worker_sbt"] = OWNER
    return cfg


def step(key="cfp-6776-selftest-v1", seed=7):
    return {"kind": "selftest", "owner_sbt": OWNER, "idempotency_key": key, "params": {}, "seed": seed}


class TestGateway3Bridge(unittest.TestCase):
    def test_hai_tac_nhan_cung_khoa_chi_mot_lan_chay(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg); dem = []
            for w in ("w-local", "w-cloud"):
                gw3_bridge.register(cfg, gw, w, ["selftest"])
            ex = lambda p, s: dem.append(1) or {"all_checks_pass": True, "value": s}
            r1 = gw3_bridge.run_step(gw, step(), "w-local", ex)
            r2 = gw3_bridge.run_step(gw, step(), "w-cloud", ex)
            self.assertEqual(r1["status"], "REVIEW_REQUIRED")
            self.assertTrue(r2["status"].startswith("duplicate_"))
            self.assertEqual(len(dem), 1)
            self.assertEqual(r1["task_id"], r2["task_id"])

    def test_lease_het_han_ket_qua_cu_bi_tu_choi_khong_ghi_de(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); clk = Clock(); gw = gw3_bridge.open_gateway(cfg, clock=clk)
            for w in ("w-local", "w-cloud"):
                gw3_bridge.register(cfg, gw, w, ["selftest"])
            sel = lambda p, s: {"all_checks_pass": True, "value": s}
            cham = {}
            def ex_cham(p, s):      # tác nhân local chạy quá lease, cloud giành lại trong lúc đó
                clk.t += gw.lease_s + 1
                cham["cloud1"] = gw3_bridge.run_step(gw, step(), "w-cloud", sel)   # Gateway thu hồi, xếp lại có lùi
                clk.t += gw.backoff_s + 1
                cham["cloud"] = gw3_bridge.run_step(gw, step(), "w-cloud", sel)    # lần thử lại của Temporal
                return sel(p, s)
            with self.assertRaises(Exception) as cm:     # kết quả của local (lease đã hết) bị Gateway từ chối
                gw3_bridge.run_step(gw, step(), "w-local", ex_cham)
            msg = str(cm.exception)
            self.assertTrue("lease" in msg or "STALE_FENCE" in msg, msg)
            self.assertEqual(cham["cloud1"]["status"], "duplicate_queued")   # đã thu hồi, đang chờ lùi trước khi giao lại
            self.assertEqual(cham["cloud"]["status"], "REVIEW_REQUIRED")   # cloud chạy lại và nộp được, một kết quả duy nhất

    def test_temporal_chay_lai_buoc_da_xong_bao_xong_khong_lam_lai(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg); dem = []
            gw3_bridge.register(cfg, gw, "w-local", ["selftest"])
            ex = lambda p, s: dem.append(1) or {"all_checks_pass": True}
            r1 = gw3_bridge.run_step(gw, step("k-lai"), "w-local", ex)
            r2 = gw3_bridge.run_step(gw, step("k-lai"), "w-local", ex)      # Temporal thử lại cùng bước
            self.assertTrue(gw3_bridge.finished(r1)); self.assertTrue(gw3_bridge.finished(r2), r2)
            self.assertEqual(len(dem), 1)
            gw.db.execute("UPDATE tasks SET status='REVIEWED_FAIL' WHERE task_id=?", (r1["task_id"],))
            r3 = gw3_bridge.run_step(gw, step("k-lai"), "w-local", ex)
            self.assertFalse(gw3_bridge.finished(r3)); self.assertTrue(gw3_bridge.failed_review(r3), r3)
            self.assertEqual(len(dem), 1)                                 # không làm lại việc bị kiểm trượt
            ve = gw3_bridge.handoff_info(gw, r3, {**step("k-lai"), "task_queue": "cfp-6776-backend"})
            self.assertEqual((ve["owner_sbt"], ve["task_queue"]), (OWNER, "cfp-6776-backend"))
            self.assertTrue(ve["nguyen_nhan"])
            r4 = gw3_bridge.run_step(gw, step("k-lai-sua-1"), "w-local", ex)   # Team sửa, gửi lại khoá mới
            self.assertTrue(gw3_bridge.finished(r4), r4)

    def test_n1_moi_buoc_mang_ten_hang_viec(self):
        # 87783 n1 (b7): hàng việc không được trống ở bất kỳ đường nào vào bước.
        cfg = load_config()
        for spec in schedule_specs(cfg):
            p = schedule_payload(cfg, spec)
            self.assertEqual(p["task_queue"], cfg["task_queues"][spec["team"]])
            self.assertTrue(p["task_queue"])
            st = step_payload(p, 0, "selftest", "hang-khac")
            self.assertEqual(st["task_queue"], p["task_queue"])   # giữ hàng việc của Schedule
            self.assertEqual(st["idempotency_key"], f"{spec['id']}-0-selftest")
        st = step_payload({"idempotency_key": "k"}, 1, "selftest", "cfp-6776-backend")   # workflow gửi tay, thiếu tq
        self.assertEqual((st["task_queue"], st["idempotency_key"]), ("cfp-6776-backend", "k-1-selftest"))
        self.assertEqual(gw3_bridge.with_task_queue({"kind": "x"}, "cfp-6873-muse")["task_queue"], "cfp-6873-muse")
        self.assertEqual(gw3_bridge.with_task_queue({"task_queue": "cfp-505-dieu-phoi"}, "cfp-6873-muse")["task_queue"],
                         "cfp-505-dieu-phoi")

    def test_cau_hinh_lich_da_duyet(self):
        # 505 đồng ý 20/12 21:54Z (Sandbox): báo cáo giờ ở 505, rà soát Registry ở hàng việc 87728.
        q = {x["id"]: x["task_queue"] for x in schedule_specs(load_config())}
        self.assertEqual(q, {"cfp-bao_cao_theo_gio": "cfp-505-dieu-phoi", "cfp-ra_soat_registry": "cfp-87728-registry"})

    def test_lich_chay_tren_hang_viec_team_so_huu(self):
        # 87783 b8 (không chặn): lịch đặt theo hàng việc của Team sở hữu; thiếu team giữ 505; team lạ bị từ chối.
        cfg = load_config()
        cfg["schedules"]["ra_soat_registry"]["team"] = "registry_87728"
        spec = {x["id"]: x for x in schedule_specs(cfg)}
        self.assertEqual(spec["cfp-ra_soat_registry"]["task_queue"], cfg["task_queues"]["registry_87728"])
        self.assertEqual(schedule_payload(cfg, spec["cfp-ra_soat_registry"])["task_queue"], "cfp-87728-registry")
        del cfg["schedules"]["bao_cao_theo_gio"]["team"]
        self.assertEqual({x["id"]: x for x in schedule_specs(cfg)}["cfp-bao_cao_theo_gio"]["task_queue"],
                         cfg["task_queues"]["dieu_phoi_505"])
        cfg["schedules"]["bao_cao_theo_gio"]["team"] = "khong_co"
        with self.assertRaises(ValueError):
            schedule_specs(cfg)

    def test_registry_tu_choi_ten_trung_hoac_trong(self):
        with self.assertRaises(ValueError):
            summarize([{"ten": "A"}, {"ten": "A"}])
        with self.assertRaises(ValueError):
            summarize([{"ten": " "}])
        import unicodedata
        nfd = unicodedata.normalize("NFD", "Hồi Chuông Cảnh Báo")
        with self.assertRaises(ValueError):                         # 87783 b10: cùng tên, khác cách mã hoá dấu
            summarize([{"ten": "Hồi Chuông Cảnh Báo"}, {"ten": nfd}])
        for a, b in (("Bảo Vệ Sự Sống", "Bảo  Vệ   Sự Sống"), ("ALL WIN", "ALL\u00a0WIN"), ("ALL WIN", "ALL\tWIN ")):
            with self.assertRaises(ValueError):                     # 87783 sau b11: khác số khoảng trắng vẫn trùng
                summarize([{"ten": a}, {"ten": b}])
        self.assertEqual(summarize([{"ten": "  Bảo  Vệ Sự Sống "}])["tac_pham"], ["Bảo Vệ Sự Sống"])
        for cho in ("Chờ Registry", "CHỜ REGISTRY", unicodedata.normalize("NFD", "chờ Registry")):
            self.assertEqual(summarize([{"tac_pham": "A", "id_so_song": cho}])["co_id_that"], 0, cho)
        s = summarize([{"tac_pham": "A", "id_so_song": "chờ Registry", "wav": "WAV local", "phan_loai": "x"},
                       {"tac_pham": "B", "id_so_song": "12345", "wav": "", "phan_loai": "x"}])
        self.assertEqual((s["co_id_that"], s["cho_registry"], s["wav_local"]), (1, 1, 1))

    def test_ho_so_hai_may_khong_vi_pham_worker_tat(self):
        import kiem_may
        for ten, site in (("lenovo.env.mau", "lenovo"), ("vps.env.mau", "vps_boston2")):
            kq = kiem_may.kiem(os.path.join(BASE, "may", ten))
            self.assertEqual((kq["vi_pham"], kq["site"], kq["worker_chay"]), ([], site, False), kq)
            self.assertTrue(any("Human Governance" in c for c in kq["cho"]))
        self.assertTrue(any("kiểm kê" in c for c in kiem_may.kiem(os.path.join(BASE, "may", "vps.env.mau"))["cho"]))
        self.assertNotIn("CFP_GW3_URL", os.environ)                  # không để lại biến môi trường sau khi kiểm

    def test_ho_so_may_bat_vi_pham(self):
        import kiem_may
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "xau.env")
            with open(p, "w", encoding="utf-8") as f:
                f.write("TEAM=khong_co\nCFP_GW3_TOKEN=abc\nTEMPORAL_NAMESPACE=cfp-moi\n"
                        "CFP_GW3_URL=http://x.example\nCFP_WORKER_BRANCH=9999\nCFP_WORKER_SBT=abc\n")
            vp = " | ".join(kiem_may.kiem(p)["vi_pham"])
            for tu in ("bí mật", "namespace", "https", "6789/6788/6776", "task_queues", "ID Số"):
                self.assertIn(tu, vp)
            self.assertNotIn("abc", vp.replace("ID Số", ""))            # không in lại giá trị bí mật

    def test_0013_chan_csdl_truc_tiep_moi_dang(self):
        # 87783 (0013 không đạt): chỉ chặn postgresql:// là thiếu.
        with tempfile.TemporaryDirectory() as d:
            for db in ("postgres://u:p@h/db", "postgresql+psycopg://h/db", "POSTGRESQL://h/db", "pg://h/db",
                       "host=h dbname=x user=u", "sqlite:///x.db"):
                cfg = cfg_tmp(d); cfg["gw3"]["url"] = ""; cfg["gw3"]["db"] = db
                with self.assertRaises(RuntimeError, msg=db):
                    gw3_bridge.open_gateway(cfg)
                self.assertTrue(gw3_bridge.is_db_url(db), db)
            self.assertFalse(gw3_bridge.is_db_url(os.path.join(d, "gw3.db")))

    def test_0013_gateway_chi_dung_may_sandbox(self):
        h = gw3_bridge.GW3_HOST
        gw3_bridge.check_gw3_url(f"https://{h}", allow_loopback=False)
        gw3_bridge.check_gw3_url(f"https://{h}:443/", allow_loopback=False)
        for xau in (f"http://{h}", f"https://u:p@{h}", f"https://{h}:8443", f"https://{h}.evil.example",
                    "https://evil.example", f"https://evil.example/{h}", "http://127.0.0.1:8000"):
            with self.assertRaises(ValueError, msg=xau):
                gw3_bridge.check_gw3_url(xau, allow_loopback=False)
        with self.assertRaises(ValueError):
            gw3_bridge.check_gw3_url("https://u:p@127.0.0.1:9", allow_loopback=True)   # loopback cũng không có mật khẩu
        cfg = load_config(); cfg["gw3"]["url"] = "https://evil.example"
        with self.assertRaises(ValueError):
            gw3_bridge.open_gateway(cfg)

    def test_dieu_kien_4_worker_that_khong_di_loopback(self):
        # Điều kiện 4 trước khi cấp token: open_gateway mặc định không nhận http://localhost, http://127.0.0.1.
        for u in ("http://127.0.0.1:8000", "http://localhost:8000", "https://127.0.0.1", "http://[::1]:8000"):
            cfg = load_config(); cfg["gw3"]["url"] = u
            with self.assertRaises(ValueError, msg=u):
                gw3_bridge.open_gateway(cfg)
            with self.assertRaises(ValueError, msg=u):
                gw3_bridge.check_gw3_url(u)
        import inspect
        self.assertFalse(inspect.signature(gw3_bridge.open_gateway).parameters["_loopback_kiem_thu"].default)
        import activities
        self.assertNotIn("_loopback_kiem_thu", inspect.getsource(activities))   # đường chạy thật không bật loopback

    def test_0013_ho_so_may_chan_csdl_mat_khau_khoa_bi_mat(self):
        import kiem_may
        ca = {"CFP_GW3_DB=postgres://h/db": "CSDL", "TEMPORAL_SERVER_CLOUD=u:p@vps:7233": "@",
              "CFP_GW3_AUTH=x": "bí mật", "TEMPORAL_TLS_CERT_DATA=x": "bí mật", "TEMPORAL_TLS_KEY=x": "bí mật",
              "CFP_GW3_URL=https://evil.example": "CFP_GW3_URL", "CFP_GW3_URL=http://127.0.0.1:8000": "CFP_GW3_URL",
              "CFP_GW3_URL=https://u:p@" + gw3_bridge.GW3_HOST: "@", "LA_KHOA_LA=1": "cho phép"}
        with tempfile.TemporaryDirectory() as d:
            for dong, tu in ca.items():
                p = os.path.join(d, "h.env")
                with open(p, "w", encoding="utf-8") as f:
                    f.write("TEAM=phan_mem_6776\n" + dong + "\n")
                vp = " | ".join(kiem_may.kiem(p)["vi_pham"])
                self.assertIn(tu, vp, dong)
                self.assertNotIn("u:p", vp, dong)                          # không in lại mật khẩu

    def test_thoi_gian_ms_va_do_toc(self):
        # P0 21/12 mục 4: điều phối theo giây — mỗi bước có thời gian đo thật; đo toàn cục không lỗi, không trùng.
        import do_toc
        r = do_toc.do(40, 4)
        self.assertEqual((r["xong"], r["so_loi"], r["gateway"]), (40, 0, {"REVIEW_REQUIRED": 40}))
        self.assertLess(r["tong_ms"]["p95"], 1000)                         # dưới một giây mỗi bước điều phối
        self.assertIn("không phải năng lực", r["canh_bao"])
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg); gw3_bridge.register(cfg, gw, "w-local", ["selftest"])
            r1 = gw3_bridge.run_step(gw, step("k-tg"), "w-local", lambda p, s: {"all_checks_pass": True})
            r2 = gw3_bridge.run_step(gw, step("k-tg"), "w-local", lambda p, s: {"all_checks_pass": True})
            self.assertGreaterEqual(r1["thoi_gian_ms"]["tong"], r1["thoi_gian_ms"]["gui_den_nhan"])
            self.assertIn("tong", r2["thoi_gian_ms"])                       # nhánh trùng cũng có thời gian

    def test_dong_bo_backend_so_tung_tep(self):
        import dong_bo_backend as db, hashlib, io
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cfpq"))
            for ten, nd in (("a.py", b"x"), ("cfpq/b.py", b"y")):
                open(os.path.join(d, ten), "wb").write(nd)
            h = lambda b: hashlib.sha256(b).hexdigest()
            sums = f"{h(b'x')}  ./a.py\n{h(b'y')}  cfpq/b.py\n{h(b'z')}  cfpq/c.py\n"
            class R(io.BytesIO):
                def __enter__(self): return self
                def __exit__(self, *a): return False
            mo = lambda url, timeout: (self.assertIn("/charityfundplus/CFP.plus/165ebb7/", url), R(sums.encode()))[1]
            chuan, nguon = db.lay_chuan("165ebb7", opener=mo)
            r = db.so(chuan, d)
            self.assertEqual((nguon, r["khop"], r["thieu"], r["dong_bo"]), ("commit:165ebb7", 2, ["cfpq/c.py"], False))
            open(os.path.join(d, "a.py"), "wb").write(b"khac")
            self.assertEqual(db.so(chuan, d)["lech"], ["a.py"])
            for xau in ("main", "https://evil.example/x", "../SHA256SUMS"):
                with self.assertRaises(ValueError):
                    db.lay_chuan(xau, opener=mo)
            with self.assertRaises(ValueError):
                db.doc_sums(f"{h(b'x')}  ../../etc/passwd\n")

    def test_giam_sat_bang_code_su_co_theo_giay_gop_theo_gio(self):
        # P0 tinh gọn 21/12: kiểm heartbeat, API, kết nối, tài nguyên bằng code; sự cố ghi ngay, gộp theo giờ.
        import giam_sat as gs, json as js
        self.assertIn("raw.githubusercontent.com", gs.__doc__)               # mô tả nói đúng lần gọi GitHub mỗi giờ
        from datetime import datetime, timezone, timedelta
        with tempfile.TemporaryDirectory() as d:
            os.environ["CFP_LENOVO_STATE_DIR"] = d
            try:
                now = datetime.now(timezone.utc)
                def hb(**kw):
                    open(os.path.join(d, "supervisor-heartbeat.json"), "w").write(js.dumps(
                        {"t_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "mode": "Observe", "status": "GREEN", **kw}))
                hb(); self.assertTrue(gs.kiem_heartbeat()["ok"])
                hb(mode="Enforce"); self.assertFalse(gs.kiem_heartbeat()["ok"])
                hb(t_utc=(now - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")); self.assertFalse(gs.kiem_heartbeat()["ok"])
                open(os.path.join(d, "supervisor-heartbeat.json"), "w").write("[1]")
                self.assertFalse(gs.kiem_heartbeat()["ok"])
                os.remove(os.path.join(d, "supervisor-heartbeat.json"))          # Lenovo 21/12 04:00Z: chưa có tệp
                k = gs.kiem_heartbeat()
                self.assertEqual((k["ok"], k["thu_muc_co"], os.path.basename(k["tep"])), (False, True, "supervisor-heartbeat.json"))
                hb(t_utc=now.strftime("%Y-%m-%dT%H:%M:%S"))                    # không múi giờ: lỗi, không dừng
                self.assertFalse(gs.kiem_heartbeat()["ok"])
                kq = gs.mot_chu_ky("", lambda u: (200, 1.0, b"{}"))
                self.assertIs(kq["heartbeat"]["ok"], False)
                self.assertIn("phien_ban", kq)
                def no(*a): raise RuntimeError("hong")
                self.assertEqual(gs._an_toan(no)["ok"], False)
            finally:
                os.environ.pop("CFP_LENOVO_STATE_DIR", None)
            goi = []
            def get_tot(url):
                goi.append(url); return 200, 12.0, b'{"status": "ok", "version": "0.9", "build": "165ebb7abcdef0123"}'
            a = gs.kiem_api(get_tot)
            self.assertTrue(a["ok"]); self.assertEqual(a["duong_dan"]["/api/health"]["phien_ban"], "0.9")
            self.assertEqual(a["duong_dan"]["/api/health"]["build"], "165ebb7abcde")
            self.assertEqual(sorted(u.split(gw3_bridge.GW3_HOST)[1] for u in goi), ["/505/", "/api/health"])
            self.assertTrue(all(u.startswith("https://" + gw3_bridge.GW3_HOST + "/") for u in goi))
            def get_404(url): return (404, 5.0, b"") if url.endswith("/health") and "/api/" not in url else (200, 5.0, b"{}")
            self.assertTrue(gs.kiem_api(get_404)["ok"])                     # không gọi /health (404 trên Render)
            def get_hong(url): raise OSError("mat ket noi")
            self.assertFalse(gs.kiem_api(get_hong)["ok"])
            # Lenovo 21/12 04:00Z: Render gói free đang ngủ, lần đầu hết giờ, thử lại chờ 90 giây thì trả lời
            lan = []
            def get_ngu(url, timeout=30):
                lan.append(timeout)
                if len(lan) == 1:
                    raise TimeoutError("timed out")
                return 200, 31000.0, b'{"ok": true, "build": "9426fb8"}'
            a = gs.kiem_api(get_ngu)
            self.assertTrue(a["ok"]); self.assertTrue(a["phai_danh_thuc"]); self.assertEqual(lan[:2], [30, 90])
            def get_chet(url, timeout=30):
                raise TimeoutError("timed out")
            self.assertFalse(gs.kiem_api(get_chet)["ok"])
            with self.assertRaises(ValueError):
                gs._get("https://evil.example/health")                      # chỉ gọi máy Sandbox
            self.assertFalse(gs.kiem_temporal("vps.example:7233")["ok"])    # chỉ kiểm Temporal trên máy này
            self.assertIsNone(gs.kiem_hang_doi()["ok"])                     # chưa có token: không đoán
            so = gs.SoGhi(os.path.join(d, "gs"))
            mau = lambda luc, ok: {"luc": luc, "api": {"ok": ok, "duong_dan": {"/api/health": {"ok": ok, "ms": 10.0}}},
                                   "temporal": {"ok": True}, "hang_doi": {"ok": None}}
            so.ghi(mau("2026-12-21T00:00:00Z", True)); so.ghi(mau("2026-12-21T00:00:10Z", False))
            so.ghi(mau("2026-12-21T00:00:20Z", True)); so.ghi(mau("2026-12-21T01:00:00Z", True))
            su_co = [js.loads(x) for x in open(os.path.join(d, "gs", "su-co.jsonl"))]
            self.assertEqual([(x["muc"], x["tu"], x["sang"], x["luc"][11:]) for x in su_co],
                             [("api", True, False, "00:00:10Z"), ("api", False, True, "00:00:20Z")])
            th = js.load(open(os.path.join(d, "gs", "tong-hop-20261221-00.json")))
            self.assertEqual((th["so_chu_ky"], th["muc"]["api"], th["muc"]["hang_doi"]),
                             (3, {"dat": 2, "loi": 1, "chua_do": 0}, {"dat": 0, "loi": 0, "chua_do": 3}))
            self.assertTrue(gs.kiem_tai_nguyen(d)["dia_trong_gb"] >= 0)

    def test_checkpoint_song_qua_khoi_dong_lai_observe(self):
        import checkpoint as cp
        with tempfile.TemporaryDirectory() as d:
            nk = cp.NhatKy(os.path.join(d, "ck", "checkpoint.jsonl"))
            nk.ghi("a", "da_gui", payload=step("a")); nk.ghi("a", "REVIEW_REQUIRED", task_id="T1")
            nk.ghi("b", "da_gui", payload=step("b")); nk.ghi("c", "da_gui", payload=step("c")); nk.ghi("c", "tu_choi")
            with open(nk.path, "a", encoding="utf-8") as f:
                f.write('{"key": "d", "trang_tha')                          # mất điện giữa lúc ghi
            nk2 = cp.NhatKy(nk.path)                                         # khởi động lại: đọc lại từ đĩa
            self.assertEqual([x["key"] for x in nk2.chua_xong()], ["b"])
            ph = cp.phuc_hoi(nk2)
            self.assertEqual((ph["che_do"], ph["se_tiep_tuc"], ph["da_chay_lai"]), ("observe", ["b"], []))
            cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg); gw3_bridge.register(cfg, gw, "w-local", ["selftest"])
            dem = []
            ex = lambda k: (lambda p, s: dem.append(1) or {"all_checks_pass": True})
            ph2 = cp.phuc_hoi(nk2, gw, "w-local", ex, cho_phep_chay_lai=True)  # chỉ sau nghiệm thu
            self.assertEqual(ph2["da_chay_lai"], [{"key": "b", "status": "REVIEW_REQUIRED"}])
            self.assertEqual(cp.phuc_hoi(nk2, gw, "w-local", ex, cho_phep_chay_lai=True)["da_chay_lai"], [])
            self.assertEqual(len(dem), 1)                                    # không làm hai lần

    def test_checkpoint_cat_giua_ky_tu_co_dau(self):
        # 87783 (0017): dòng cắt giữa ký tự UTF-8 nhiều byte không làm hỏng việc đọc các dòng khác.
        import checkpoint as cp
        with tempfile.TemporaryDirectory() as d:
            nk = cp.NhatKy(os.path.join(d, "ck.jsonl"))
            nk.ghi("a", "da_gui", payload=step("a"), ghi_chu="ngoài")
            b = json.dumps({"key": "b", "trang_thai": "da_gui", "ghi_chu": "ngoài trời"}, ensure_ascii=False).encode()
            cat = b.index("ngo".encode()) + 4                                  # cắt giữa 3 byte của chữ "à"
            with open(nk.path, "ab") as f:
                f.write(b[:cat])
            self.assertEqual([x["key"] for x in cp.NhatKy(nk.path).chua_xong()], ["a"])
            nk.ghi("a", "REVIEW_REQUIRED")                                    # ghi tiếp sau dòng hỏng vẫn đọc được
            nk.ghi("c", "da_gui", payload=step("c"))
            self.assertEqual([x["key"] for x in cp.NhatKy(nk.path).chua_xong()], ["c"])
            with open(nk.path, "ab") as f:
                f.write(b"\xff\xfe[1,2]\n" + "null\n".encode())            # byte rác, JSON không phải bản ghi
            self.assertEqual([x["key"] for x in cp.NhatKy(nk.path).chua_xong()], ["c"])

    def test_nhom_worker_theo_ram_16gb(self):
        import worker_pool as wp
        self.assertEqual([wp.kich_thuoc(g) for g in (2, 4, 5.4, 5.5, 7, 8.5, 12, 16)], [0, 0, 0, 1, 2, 3, 4, 4])
        self.assertEqual(wp.kich_thuoc(10, {"toi_da": 2}), 2)
        with self.assertRaises(RuntimeError):
            wp.NhomWorker(None, "w", 0, None)                                # RAM không đủ: tạm ngưng, không chạy
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg)
            for i in range(3):
                gw3_bridge.register(cfg, gw, f"w-pool-{i}", ["selftest"])
            kq = wp.NhomWorker(gw, "w-pool", 3, lambda k: (lambda p, s: {"all_checks_pass": True})).chay(
                [step(f"p-{i}", seed=i) for i in range(12)])
            self.assertEqual(sorted(x["key"] for x in kq), sorted(f"p-{i}" for i in range(12)))
            self.assertEqual({x["status"] for x in kq}, {"REVIEW_REQUIRED"})
            self.assertGreater(wp.ram_trong_gb(), 0)

    def test_nghiem_thu_kho_mot_luong(self):
        import nghiem_thu_mot_luong as nt
        with tempfile.TemporaryDirectory() as d:
            ev = nt.chay(d)
        self.assertTrue(nt.dat(ev), ev)
        self.assertEqual((ev["worker_that"], ev["token_that"], ev["mang"]), (False, False, False))
        c = {x["wo"]: x for x in ev["ca"]}
        self.assertEqual(c["WO-NT-2"]["ly_do"], ["mission_key ngoài quyền"])
        self.assertEqual(c["WO-NT-3"]["phan_hoi"]["chuyen_ve"]["nguyen_nhan"], "kết quả giả lập thiếu trường bắt buộc (ca thử)")
        self.assertTrue(all(set(c[k]["ms"]) >= {"kiem_quyen", "giao_va_thuc_thi", "kiem_chung", "phan_hoi"}
                            for k in ("WO-NT-1", "WO-NT-3")))

    def test_giam_sat_co_cpu(self):
        import giam_sat as gs
        seq = iter([(100, 1000), (150, 1100)])
        self.assertEqual(gs.cpu_pct(0, mau=lambda: next(seq)), 50.0)
        self.assertIn("cpu_pct", gs.kiem_tai_nguyen("."))

    def test_bo_cai_windows_powershell(self):
        import shutil, subprocess
        pw = shutil.which("pwsh")
        if not pw:
            self.skipTest("máy này không có pwsh")
        r = subprocess.run([pw, "-NoProfile", "-File", os.path.join(BASE, "windows", "test-cai-dat.ps1")],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-1000:])
        self.assertIn("KET QUA: DAT", r.stdout)

    def _disp(self, gw):
        import sys as _s
        if not hasattr(gw, "touch"):
            self.skipTest("Gateway 3.0 chưa có bộ giao việc (cần Backend Lô 7 1ec7334)")
        from cfpq.gw3.dispatch import Dispatcher
        return Dispatcher(gw, hb_ttl_s=60, accept_s=10)

    def test_nhan_viec_theo_quyen_tu_choi_thi_chuyen_tuyen(self):
        # Chỉ đạo 21/12 01:32Z: tự nhận việc theo quyền, tự chuyển tuyến (bộ giao việc Lô 7 của Backend), không trùng.
        import nhan_viec as nv, checkpoint as cp
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg); disp = self._disp(gw)
            gw.register_worker("w-lenovo", "6776", "6776", ["selftest", "viec_la"], max_leases=1)
            gw.register_worker("w-du-phong", "6789", "6789", ["selftest", "viec_la"], max_leases=1)
            dem = []
            ok = lambda p, s: dem.append(p) or {"all_checks_pass": True}
            cong = nv.CongTrongTienTrinh(disp)
            nk = cp.NhatKy(os.path.join(d, "ck.jsonl"))
            lenovo = nv.NhanViec(cong, "w-lenovo", lambda k: ok if k == "selftest" else None,
                                 tai_nguyen=lambda: {"ram_trong_gb": 8.0}, nhat_ky=nk)
            du_phong = nv.NhanViec(cong, "w-du-phong", lambda k: ok, tai_nguyen=lambda: {"ram_trong_gb": 8.0})
            lenovo.mot_nhip(); du_phong.mot_nhip()                           # hai tác nhân báo còn sống
            t1 = disp.submit("selftest", "6776", {"mission_key": "m1", "params": {}, "seed": 1}, idem_key="nv-1")
            r1 = lenovo.mot_nhip()
            self.assertEqual([(x["viec"], x["status"]) for x in r1], [("thuc_thi", "REVIEW_REQUIRED")])
            self.assertEqual(gw.task(t1["task_id"])["executor"], "w-lenovo")   # chủ nhà nhận
            t2 = disp.submit("viec_la", "6776", {"mission_key": "m2", "params": {}, "seed": 2}, idem_key="nv-2")
            r2 = lenovo.mot_nhip()
            self.assertEqual((r2[0]["viec"], r2[0]["ly_do"], r2[0]["sau"]), ("tu_choi", "máy này không có module viec_la", "w-du-phong"))
            r3 = du_phong.mot_nhip()
            self.assertEqual([x["status"] for x in r3], ["REVIEW_REQUIRED"])
            self.assertEqual((gw.task(t2["task_id"])["executor"], len(dem)), ("w-du-phong", 2))   # chuyển tuyến, không trùng
            self.assertEqual(lenovo.mot_nhip(), [])                             # không nhận lại việc đã xong
            self.assertEqual([x["trang_thai"] for x in nk.doc()],
                             ["da_nhan", "REVIEW_REQUIRED", "tu_choi_chuyen_tuyen"])
            thieu_ram = nv.NhanViec(cong, "w-lenovo", lambda k: ok, tai_nguyen=lambda: {"ram_trong_gb": 0.5})
            disp.submit("selftest", "6776", {"mission_key": "m3", "params": {}, "seed": 3}, idem_key="nv-3")
            self.assertEqual(thieu_ram.mot_nhip()[0]["ly_do"], "RAM còn trống không đủ")
            chi_m9 = nv.NhanViec(cong, "w-du-phong", lambda k: ok, nhiem_vu={"m9"}, tai_nguyen=lambda: {"ram_trong_gb": 8.0})
            self.assertEqual(chi_m9.mot_nhip()[0]["ly_do"], "nhiệm vụ ngoài quyền tại máy")
            # 87783 (0018): máy không báo RAM thì tự đo; đo không được thì từ chối, không nhận mù
            import worker_pool as wp
            goc = wp.ram_trong_gb
            try:
                hai = [nv.NhanViec(cong, w, lambda k: ok, tai_nguyen=lambda: {}) for w in ("w-lenovo", "w-du-phong")]
                nhip = lambda: [x.get("ly_do") for m in hai for x in m.mot_nhip()]
                wp.ram_trong_gb = lambda: 0.4
                t4 = disp.submit("selftest", "6776", {"mission_key": "m4", "params": {}, "seed": 4}, idem_key="nv-4")
                self.assertEqual(set(nhip()), {"RAM còn trống không đủ"})
                self.assertEqual(gw.task(t4["task_id"])["status"], "QUEUED")          # không máy nào nhận mù
                def hong(): raise OSError("không đọc được")
                wp.ram_trong_gb = hong
                disp.submit("selftest", "6776", {"mission_key": "m5", "params": {}, "seed": 5}, idem_key="nv-5")
                self.assertEqual(set(nhip()), {"không đo được RAM còn trống"})
            finally:
                wp.ram_trong_gb = goc

    def test_bao_cao_bang_phan_mem(self):
        import bao_cao as bc, giam_sat as gs, json as js
        with tempfile.TemporaryDirectory() as d:
            so = gs.SoGhi(d)
            mau = lambda luc, ok: {"luc": luc, "api": {"ok": ok, "duong_dan": {"/api/health": {"ok": ok, "ms": 20.0}}},
                                   "temporal": {"ok": True}, "hang_doi": {"ok": None}}
            for i, ok in enumerate([True, False, False, True, False]):
                so.ghi(mau(f"2026-12-21T01:00:{i:02d}Z", ok))
            so.gop()
            import calendar, time as _t
            now = calendar.timegm(_t.strptime("2026-12-21T02:00:00Z", "%Y-%m-%dT%H:%M:%SZ"))
            r = bc.tao(d, 24, now=now)
            self.assertEqual((r["so_chu_ky"], r["su_co"], r["dang_loi"], r["chua_do"], r["si_ai"]),
                             (5, 3, ["api"], ["hang_doi"], False))
            self.assertEqual(r["ty_le_dat_pct"]["api"], 40.0)
            self.assertIn("Đang lỗi: api", bc.md(r))
            with open(os.path.join(d, "su-co.jsonl"), "ab") as f:
                f.write("{\"luc\": \"2026-12-21T01:5".encode() + "à".encode()[:1])  # dòng hỏng giữa ký tự
            self.assertEqual(bc.tao(d, 24, now=now)["su_co"], 3)

    def test_config_khong_co_pyyaml(self):
        # Lenovo 21/12 04:02Z: Python của Backend 6789 và Python hệ thống không có PyYAML → nghiệm thu khô KHÔNG ĐẠT.
        import config as cf
        goc = cf.yaml
        try:
            co = cf.load_config()
            cf.yaml = None
            khong = cf.load_config()
        finally:
            cf.yaml = goc
        self.assertEqual(khong, co)
        if goc is not None:
            t = open(os.path.join(BASE, "config.yaml"), encoding="utf-8").read()
            self.assertEqual(cf.doc_yaml_nho(t), goc.safe_load(t))

    def test_chay_phan_thieu_powershell(self):
        import shutil, subprocess
        pw = shutil.which("pwsh")
        if not pw:
            self.skipTest("máy này không có pwsh")
        r = subprocess.run([pw, "-NoProfile", "-File", os.path.join(BASE, "windows", "test-phan-thieu.ps1")],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-1000:])
        self.assertIn("KET QUA: DAT", r.stdout)

    def test_ps1_co_bom_cho_windows_powershell_51(self):
        # Lenovo 21/12 03:04Z: PS 5.1 đọc .ps1 không BOM theo ANSI nên tiếng Việt UTF-8 làm hỏng cú pháp (dòng 121, 122).
        import glob
        tep = sorted(glob.glob(os.path.join(BASE, "windows", "*.ps1")))
        self.assertTrue(tep)
        for p in tep:
            b = open(p, "rb").read()
            if any(x > 127 for x in b):
                self.assertTrue(b.startswith(b"\xef\xbb\xbf"), f"{os.path.basename(p)} có ký tự ngoài ASCII mà thiếu BOM UTF-8")
        self.assertIn("* -text", open(os.path.join(BASE, ".gitattributes"), encoding="utf-8").read())

    def test_cu_phap_ps1_nhu_windows_powershell_51(self):
        import shutil, subprocess
        pw = shutil.which("pwsh")
        if not pw:
            self.skipTest("máy này không có pwsh")
        r = subprocess.run([pw, "-NoProfile", "-File", os.path.join(BASE, "windows", "kiem-cu-phap-ps51.ps1")],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:])

    def test_goi_cai_mot_lenh_powershell(self):
        import shutil, subprocess
        pw = shutil.which("pwsh")
        if not pw:
            self.skipTest("máy này không có pwsh")
        r = subprocess.run([pw, "-NoProfile", "-File", os.path.join(BASE, "windows", "test-mot-lenh.ps1")],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-1000:])
        self.assertIn("KET QUA: DAT", r.stdout)

    def test_go_cai_dat_powershell(self):
        import shutil, subprocess
        pw = shutil.which("pwsh")
        if not pw:
            self.skipTest("máy này không có pwsh")
        r = subprocess.run([pw, "-NoProfile", "-File", os.path.join(BASE, "windows", "test-go-cai-dat.ps1")],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-1000:])
        self.assertIn("KET QUA: DAT", r.stdout)

    def test_doi_chieu_bon_loi_temporal_v2(self):
        # Chỉ đạo 21/12 01:40Z mục 1: bốn lỗi chặn của gói gốc, đối chiếu bằng phép thử chạy được trên mã hiện tại.
        import doi_chieu_bon_loi as dc
        ev = dc.chay()
        self.assertTrue(ev["dat"], json.dumps(ev, ensure_ascii=False)[:3000])
        b = ev["loi"]["1"]["b_may_treo"]
        self.assertEqual((b["ket_qua_cua"], b["ket_qua_tre"]), ("w-vps", False))     # kết quả muộn của máy treo bị từ chối
        self.assertEqual(ev["loi"]["2"]["chay_trung"], 0)

    def test_thi_diem_kho_team_tron_vong(self):
        # Chỉ đạo 21/12 01:40Z mục 6: nhận việc → xử lý → kiểm chứng → bàn giao → báo cáo, chạy khô.
        import thi_diem_team as td
        with tempfile.TemporaryDirectory() as d:
            ev = td.chay(d)
            self.assertEqual(len(os.listdir(os.path.join(d, "ban-giao"))), 4)
            self.assertFalse(os.path.exists(os.path.join(d, "gw3.db")))              # CSDL tạm không nằm trong Evidence
        self.assertTrue(ev["dat"], json.dumps(ev, ensure_ascii=False)[:3000])
        self.assertEqual((ev["worker_that"], ev["token_that"], ev["mang_ngoai"]), (False, False, False))

    def test_n2_nguyen_nhan_lay_dung_ghi_chu_kiem_chung(self):
        # 87783 n2 (b7): kiểm chính xác nội dung nguyên nhân, không chỉ khác rỗng (câu dự phòng luôn khác rỗng).
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg)
            gw3_bridge.register(cfg, gw, "w-local", ["selftest"])
            gw.register_worker("w-kiem", "87783", "6789", ["selftest"], max_leases=1)   # người kiểm độc lập
            ex = lambda p, s: {"all_checks_pass": True}
            r1 = gw3_bridge.run_step(gw, step("k-n2"), "w-local", ex)
            ve0 = gw3_bridge.handoff_info(gw, r1, step("k-n2"))   # chưa kiểm, chưa lỗi: đúng câu dự phòng
            self.assertEqual(ve0["nguyen_nhan"], "chưa có ghi chú kiểm chứng trong Gateway")
            self.assertEqual(ve0["task_queue"], gw3_bridge.CHUA_RO_HANG_VIEC)   # thiếu tq thì nói rõ, không để trống
            ghi_chu = "SHA256SUMS lệch 1 dòng (n2-kiem-that)"
            self.assertEqual(gw.review(r1["task_id"], "w-kiem", "FAIL", ghi_chu), "REVIEWED_FAIL")
            r2 = gw3_bridge.run_step(gw, step("k-n2"), "w-local", ex)
            self.assertTrue(gw3_bridge.failed_review(r2), r2)
            ve = gw3_bridge.handoff_info(gw, r2, gw3_bridge.with_task_queue(step("k-n2"), "cfp-6776-backend"))
            self.assertEqual(ve["nguyen_nhan"], ghi_chu)
            self.assertEqual((ve["task_queue"], ve["owner_sbt"], ve["task_id"]), ("cfp-6776-backend", OWNER, r1["task_id"]))
            gw.db.execute("UPDATE tasks SET last_error=? WHERE task_id=?", ("loi-thuc-thi-x", r1["task_id"]))
            gw.db.execute("DELETE FROM reviews WHERE task_id=?", (r1["task_id"],))   # chỉ trong DB thử: không còn ghi chú
            self.assertEqual(gw3_bridge.handoff_info(gw, r2, step("k-n2"))["nguyen_nhan"], "loi-thuc-thi-x")

    def test_thieu_id_tac_nhan_thi_tu_choi(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); cfg["gw3"]["worker_sbt"] = ""
            with self.assertRaises(RuntimeError):
                gw3_bridge.register(cfg, gw3_bridge.open_gateway(cfg), "w", ["selftest"])

    def test_khong_co_kho_lease_rieng(self):
        self.assertFalse(os.path.exists(os.path.join(BASE, "lease.py")))
        self.assertNotIn("lease", load_config())


class TestRegistryVaOverlap(unittest.TestCase):
    def test_id_khong_co_trong_registry_bi_tu_choi(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg)     # danh mục thật từ registry/ của kho
            gw3_bridge.register(cfg, gw, "w-local", ["selftest"])  # 6776 có trong danh mục
            with self.assertRaises(Exception) as cm:
                gw3_bridge.run_step(gw, {**step(), "owner_sbt": "99999999"}, "w-local", lambda p, s: {})
            self.assertIn("99999999", str(cm.exception))
            cfg2 = cfg_tmp(d); cfg2["gw3"]["worker_sbt"] = "99999999"
            with self.assertRaises(Exception):
                gw3_bridge.register(cfg2, gw, "w-bia", ["selftest"])

    def test_hai_tac_nhan_gui_cung_luc_khong_loi_overlap(self):
        import threading
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d)
            for vong in range(20):
                key = f"cfp-6776-selftest-v{vong}"; kq = []
                gws = [gw3_bridge.open_gateway(cfg) for _ in range(2)]
                for i, g in enumerate(gws):
                    gw3_bridge.register(cfg, g, f"w{i}", ["selftest"])
                rao = threading.Barrier(2)   # hai tác nhân gửi đúng cùng lúc (gọi submit trực tiếp: OVERLAP 40/40 vòng)
                def chay(i):
                    rao.wait()
                    try:
                        kq.append(gw3_bridge.run_step(gws[i], step(key), f"w{i}", lambda p, s: {"all_checks_pass": True})["status"])
                    except Exception as e:
                        kq.append("LOI:" + str(e)[:60])
                ts = [threading.Thread(target=chay, args=(i,)) for i in range(2)]
                [t.start() for t in ts]; [t.join() for t in ts]
                self.assertFalse([k for k in kq if k.startswith("LOI")], kq)
                self.assertEqual(kq.count("REVIEW_REQUIRED"), 1, kq)


class TestP9Renew(unittest.TestCase):
    def _gw(self, d, clk=None):
        cfg = cfg_tmp(d); gw = gw3_bridge.open_gateway(cfg, clock=clk) if clk else gw3_bridge.open_gateway(cfg)
        if not hasattr(gw, "renew"):
            self.skipTest("Gateway 3.0 chưa có renew (cần Backend P9 0f79ff1)")
        for w in ("w-local", "w-cloud"):
            gw3_bridge.register(cfg, gw, w, ["selftest"])
        return gw

    def test_gia_han_giu_lease_qua_buoc_dai(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            gw = self._gw(d); gw.lease_s = 0.6
            def dai(p, s):
                time.sleep(1.5); return {"all_checks_pass": True}   # dài hơn lease, có gia hạn
            r = gw3_bridge.run_step(gw, step(), "w-local", dai, renew_every_s=0.2)
            self.assertEqual(r["status"], "REVIEW_REQUIRED")

    def test_mat_lease_thi_dung_khong_nop(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            gw = self._gw(d); gw.lease_s = 0.5
            def dai(p, s):
                time.sleep(0.9)  # nhịp gia hạn 0.7 s > lease 0.5 s: lease hết hạn trước nhịp đầu
                return {"all_checks_pass": True}
            r = gw3_bridge.run_step(gw, step(), "w-local", dai, renew_every_s=0.7)
            self.assertEqual(r["status"], "lease_lost", r)
            self.assertNotEqual(gw.task(r["task_id"])["status"], "REVIEW_REQUIRED")

    def test_gui_lai_viec_da_xong_bang_khoa_moi(self):
        with tempfile.TemporaryDirectory() as d:
            gw = self._gw(d)
            ok = lambda p, s: {"all_checks_pass": True}
            self.assertEqual(gw3_bridge.run_step(gw, step("k-a"), "w-local", ok)["status"], "REVIEW_REQUIRED")
            body = {"mission_key": "k-a", "params": {}, "seed": 7}
            with self.assertRaises(Exception) as cm:      # Gateway P9 trả ALREADY_DONE khi idem_key mới, cùng nội dung
                gw.submit("selftest", OWNER, body, idem_key="k-b")
            self.assertTrue(str(cm.exception).startswith("ALREADY_DONE"))
            orig = gw.submit
            gw.submit = lambda k, o, b, idem_key=None, **kw: orig(k, o, body, idem_key=idem_key, **kw)
            self.assertEqual(gw3_bridge.run_step(gw, step("k-b"), "w-cloud", ok)["status"], "already_done")


class TestHttp(unittest.TestCase):
    """Client HTTP (không quyền CSDL trực tiếp) trên máy chủ giả lập các đường /gw3 của Backend."""
    def setUp(self):
        import fake_gw3_http
        self.d = tempfile.mkdtemp(); cfg = cfg_tmp(self.d)
        self.inner = gw3_bridge.open_gateway(cfg)
        self.srv = fake_gw3_http.serve(self.inner, "tok-kiem-thu", missions={"nv-1"})   # token chỉ có nhiệm vụ nv-1
        self.cfg = load_config(); self.cfg["gw3"]["worker_sbt"] = OWNER
        self.cfg["gw3"]["url"] = f"http://127.0.0.1:{self.srv.server_address[1]}"
        os.environ["CFP_GW3_TOKEN"] = "tok-kiem-thu"
    def tearDown(self):
        self.srv.shutdown(); os.environ.pop("CFP_GW3_TOKEN", None)

    def test_nhan_viec_qua_http_heartbeat_accept(self):
        import nhan_viec as nv, fake_gw3_http
        if not hasattr(self.inner, "touch"):
            self.skipTest("Gateway 3.0 chưa có bộ giao việc (cần Backend Lô 7)")
        from cfpq.gw3.dispatch import Dispatcher
        disp = Dispatcher(self.inner, hb_ttl_s=60, accept_s=10)
        srv = fake_gw3_http.serve(self.inner, "tok-kiem-thu", missions={"nv-1"}, disp=disp)
        try:
            self.cfg["gw3"]["url"] = f"http://127.0.0.1:{srv.server_address[1]}"
            g = gw3_bridge.open_gateway(self.cfg, _loopback_kiem_thu=True)
            gw3_bridge.register(self.cfg, g, "h-push", ["selftest"])
            w = nv.NhanViec(g, "h-push", lambda k: (lambda p, s: {"all_checks_pass": True}),
                            tai_nguyen=lambda: {"ram_trong_gb": 8.0, "cpu_pct": 12.5})
            self.assertEqual(w.mot_nhip(), [])                                   # nhịp tim đầu, chưa có việc
            disp.submit("selftest", OWNER, {"mission_key": "nv-1", "params": {}, "seed": 1}, idem_key="h-1")
            r = w.mot_nhip()
            self.assertEqual([x["status"] for x in r], ["REVIEW_REQUIRED"])
            disp.submit("selftest", OWNER, {"mission_key": "khac", "params": {}, "seed": 2}, idem_key="h-2")
            self.assertEqual(w.mot_nhip(), [])                                    # token không có nhiệm vụ đó: không được giao
        finally:
            srv.shutdown()

    def test_luong_that_ba_khoa_va_chay_khi_duoc_duyet(self):
        import chay_luong_that as ct, fake_gw3_http
        cfg = load_config()
        _, ld = ct.kiem_khoa(cfg, [], env={})
        self.assertEqual(len(ld), 4)                                             # mặc định: từ chối đủ bốn lý do
        cfg2 = load_config(); cfg2["observe_only"] = False; cfg2["gw3"]["url"] = "https://" + gw3_bridge.GW3_HOST
        self.assertEqual(ct.kiem_khoa(cfg2, ["--duyet", "HG-THU-1"], env={"CFP_GW3_TOKEN": "x"}), ("HG-THU-1", []))
        self.assertTrue(ct.kiem_khoa(cfg2, ["--duyet"], env={"CFP_GW3_TOKEN": "x"})[1])
        for sai in (["--duyet", "--giay", "5"], ["--duyet", "-x"], ["--duyet", "  "], ["--duyet", ""]):   # 87783 (0018)
            ref, ld = ct.kiem_khoa(cfg2, sai, env={"CFP_GW3_TOKEN": "x"})
            self.assertEqual((ref, ld), ("", ["thiếu --duyet <mã phê duyệt Human Governance>"]), sai)
        cfg3 = load_config(); cfg3["observe_only"] = "false"; cfg3["gw3"]["url"] = cfg2["gw3"]["url"]
        self.assertTrue(ct.kiem_khoa(cfg3, ["--duyet", "a"], env={"CFP_GW3_TOKEN": "x"})[1])   # chỉ false thật mới mở
        if not hasattr(self.inner, "touch"):
            self.skipTest("Gateway 3.0 chưa có bộ giao việc (cần Backend Lô 7)")
        from cfpq.gw3.dispatch import Dispatcher
        disp = Dispatcher(self.inner, hb_ttl_s=60, accept_s=10)
        srv = fake_gw3_http.serve(self.inner, "tok-kiem-thu", missions={"nv-1"}, disp=disp)
        try:
            self.cfg["gw3"]["url"] = f"http://127.0.0.1:{srv.server_address[1]}"
            g = gw3_bridge.open_gateway(self.cfg, _loopback_kiem_thu=True)
            os.environ["CFP_LUONG_THAT_DIR"] = self.d
            ct.chay(self.cfg, "HG-THU-1", giay=0.3, nhip=0.05, gw=g, worker_id="lenovo-that",
                    exec_for=lambda k: (lambda p, s: {"all_checks_pass": True}), tai_nguyen=lambda: {"ram_trong_gb": 8.0})
            t = disp.submit("selftest", OWNER, {"mission_key": "nv-1", "params": {}, "seed": 9}, idem_key="that-1")
            ev = ct.chay(self.cfg, "HG-THU-1", giay=0.3, nhip=0.05, gw=g, worker_id="lenovo-that",
                         exec_for=lambda k: (lambda p, s: {"all_checks_pass": True}), tai_nguyen=lambda: {"ram_trong_gb": 8.0})
            self.assertEqual((ev["duyet_hg"], ev["dem"]["xong"], ev["tu_ack"]), ("HG-THU-1", 1, False))
            self.assertEqual(self.inner.task(t["task_id"])["status"], "REVIEW_REQUIRED")   # chờ 87783, không tự kiểm
        finally:
            srv.shutdown(); os.environ.pop("CFP_LUONG_THAT_DIR", None)

    def test_thi_diem_giao_va_dung_dung_tran(self):
        """HG 21/12/2026 05:16Z mục 5: một nhiệm vụ selftest, tối đa 120 giây và 20 lượt, xong thì thoát."""
        import chay_luong_that as ct, fake_gw3_http
        cfg2 = load_config(); cfg2["observe_only"] = False; cfg2["gw3"]["url"] = "https://" + gw3_bridge.GW3_HOST
        env = {"CFP_GW3_TOKEN": "x"}
        for sai in (["--giay", "121"], ["--toi-da", "21"], ["--toi-da", "0"], ["--giao", "3"], ["--giao", "3", "--nhiem-vu", "--x"],
                    ["--toi-da", "2", "--giao", "3", "--nhiem-vu", "nv-1"]):
            with mock.patch.dict(os.environ, env), mock.patch("config.load_config", lambda *a: cfg2), \
                    mock.patch("builtins.print"):
                self.assertEqual(ct.main(["--duyet", "HG-THU"] + sai), 3, sai)
        if not hasattr(self.inner, "touch"):
            self.skipTest("Gateway 3.0 chưa có bộ giao việc (cần Backend Lô 7)")
        from cfpq.gw3.dispatch import Dispatcher
        disp = Dispatcher(self.inner, hb_ttl_s=60, accept_s=10)
        srv = fake_gw3_http.serve(self.inner, "tok-kiem-thu", missions={"nv-1"}, disp=disp)
        try:
            self.cfg["gw3"]["url"] = f"http://127.0.0.1:{srv.server_address[1]}"
            self.cfg["gw3"]["worker_sbt"] = OWNER
            g = gw3_bridge.open_gateway(self.cfg, _loopback_kiem_thu=True)
            os.environ["CFP_LUONG_THAT_DIR"] = self.d
            ok = lambda k: (lambda p, s: {"all_checks_pass": True})
            ev = ct.chay(self.cfg, "HG-THU-2", giay=5, nhip=0.02, gw=g, worker_id="lenovo-td", exec_for=ok,
                         tai_nguyen=lambda: {"ram_trong_gb": 8.0}, toi_da=2, giao=2, nhiem_vu="nv-1")
            self.assertEqual((len(ev["da_giao"]), ev["dem"]["xong"], len(ev["viec"]), ev["tu_ack"]), (2, 2, 2, False))
            self.assertLess(ev["giay_thuc"], 5)                                      # đủ lượt thì dừng, không chờ hết giờ
            for t in ev["da_giao"]:
                self.assertEqual(self.inner.task(t)["status"], "REVIEW_REQUIRED")   # chờ 87783 kiểm
            ev2 = ct.chay(self.cfg, "HG-THU-2", giay=5, nhip=0.02, gw=g, worker_id="lenovo-td", exec_for=ok,
                          tai_nguyen=lambda: {"ram_trong_gb": 8.0}, toi_da=1, giao=1, nhiem_vu="nv-1")
            self.assertEqual(ev2["dem"]["xong"], 1)                                   # lần chạy sau không trùng nội dung lần trước
        finally:
            srv.shutdown(); os.environ.pop("CFP_LUONG_THAT_DIR", None)

    def test_cau_hinh_thi_diem_qua_bien_moi_truong(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "thi-diem.yaml")
        goc = open(os.path.join(HERE, "..", "config.yaml"), encoding="utf-8").read()
        open(f, "w", encoding="utf-8").write(goc.replace("observe_only: true", "observe_only: false"))
        with mock.patch.dict(os.environ, {"CFP_V2_CONFIG": f}):
            self.assertIs(load_config()["observe_only"], False)
        self.assertIs(load_config()["observe_only"], True)                         # tệp trong kho giữ nguyên

    def test_mot_lan_chay_va_409_giu_thong_diep(self):
        import threading
        gws = [gw3_bridge.open_gateway(self.cfg, _loopback_kiem_thu=True) for _ in range(2)]
        self.assertEqual(gws[0].backend, "http")
        for i, g in enumerate(gws):
            gw3_bridge.register(self.cfg, g, f"h{i}", ["selftest"])
        kq, dem, rao = [], [], threading.Barrier(2)
        def chay(i):
            rao.wait(); kq.append(gw3_bridge.run_step(gws[i], {**step("k-http"), "mission_key": "nv-1"}, f"h{i}",
                                                      lambda p, s: dem.append(i) or {"all_checks_pass": True})["status"])
        ts = [threading.Thread(target=chay, args=(i,)) for i in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(kq.count("REVIEW_REQUIRED"), 1, kq)
        self.assertEqual(len(dem), 1, kq)          # việc chỉ chạy một lần
        with self.assertRaises(Exception) as cm:
            gws[0].complete("T-khong-co", "h0", {}, fence=1)
        self.assertIn("Không có việc", str(cm.exception))

    def test_thieu_hoac_sai_nhiem_vu_khong_bao_xong(self):
        g = gw3_bridge.open_gateway(self.cfg, _loopback_kiem_thu=True); gw3_bridge.register(self.cfg, g, "h9", ["selftest"])
        ok = lambda p, s: {"all_checks_pass": True}
        with self.assertRaises(RuntimeError):                       # thiếu mission_key: từ chối gửi
            gw3_bridge.run_step(g, step("k-thieu"), "h9", ok)
        r = gw3_bridge.run_step(g, {**step("k-sai", seed=9), "mission_key": "nv-khac"}, "h9", ok)
        self.assertFalse(gw3_bridge.finished(r), r)                 # không nhận được việc → chưa xong, phải thử lại
        r2 = gw3_bridge.run_step(g, {**step("k-dung", seed=10), "mission_key": "nv-1"}, "h9", ok)
        self.assertTrue(gw3_bridge.finished(r2), r2)

    def test_khong_mo_postgresql_truc_tiep_va_can_token(self):
        cfg = load_config(); cfg["gw3"]["url"] = ""; cfg["gw3"]["db"] = "postgresql://x@h/db"
        with self.assertRaises(RuntimeError):
            gw3_bridge.open_gateway(cfg)
        os.environ.pop("CFP_GW3_TOKEN", None)
        with self.assertRaises(ValueError):
            gw3_bridge.open_gateway(self.cfg, _loopback_kiem_thu=True)
        cfg2 = load_config(); cfg2["gw3"]["url"] = "http://may-khac.example:8000"
        os.environ["CFP_GW3_TOKEN"] = "x"
        with self.assertRaises(ValueError):       # chỉ https, trừ máy cục bộ
            gw3_bridge.open_gateway(cfg2)


class TestExecutorThat(unittest.TestCase):
    def test_selftest_cua_gateway(self):
        cfg = load_config()
        try:
            ex = gw3_bridge.executor_for(cfg, "selftest")
        except RuntimeError as e:
            self.skipTest(str(e))
        self.assertIn("all_checks_pass", ex({}, 7))


class TestWorkflowSchedule(unittest.TestCase):
    def test_payload_schedule_co_retry_va_khoa(self):
        cfg = load_config()
        self.assertTrue(all(s["paused"] for s in schedule_specs(cfg)))
        self.assertEqual(retry_of({"schedule": "x"})["maximum_attempts"], 5)   # thiếu retry vẫn chạy
        self.assertEqual(steps_of({}), ["selftest"])

    def test_observe_only_va_namespace_hien_co(self):
        cfg = load_config()
        self.assertTrue(cfg["observe_only"])
        self.assertEqual(cfg["temporal"]["namespace"], os.environ.get("TEMPORAL_NAMESPACE", "default"))
        with self.assertRaises(RuntimeError):
            server_address(cfg, "cloud")

    def test_adapter_dry_run_khong_gui(self):
        for _, ad in build_adapters(load_config()).items():
            r = ad.publish("bao_cao", {"x": 1})
            self.assertTrue(r.dry_run); self.assertFalse(r.sent)


class TestWindows(unittest.TestCase):
    def test_healthcheck_nap_duoc_khi_khong_co_resource(self):
        import importlib
        saved = sys.modules.get("resource"); sys.modules["resource"] = None
        try:
            sys.modules.pop("healthcheck", None)
            hc = importlib.import_module("healthcheck")
            self.assertIsNone(hc.resource)
        finally:
            if saved is not None: sys.modules["resource"] = saved
            else: sys.modules.pop("resource", None)
            sys.modules.pop("healthcheck", None)


@unittest.skipUnless(os.path.exists(CSV), "CSV Registry 14 tác phẩm không có (đặt CFP_REGISTRY_CSV tới danh sách nguồn)")
class TestRegistry(unittest.TestCase):
    def test_registry_that_14_tac_pham(self):
        s = summarize(load_registry(CSV))
        self.assertEqual(s["tong_tac_pham"], 14)
        self.assertEqual(len(set(s["tac_pham"])), 14)                       # 14 tên khác nhau
        self.assertEqual(s["co_id_that"] + s["cho_registry"], 14)
        if s["co_ho_so_nguon"] is not None:                                # danh sách nguồn Google Doc 20/12
            self.assertEqual(s["co_id_that"], 0)                            # chưa bài nào có ID Số: không tự gán
            self.assertEqual(s["co_ho_so_nguon"], 14)
            self.assertIsNone(s["wav_local"])                               # nguồn không có cột wav: không suy ra

    def test_bao_cao_chay_voi_csv_that(self):
        from report import build_report
        cfg = load_config(); cfg["registry"]["csv_path"] = CSV
        txt = build_report(cfg)
        self.assertIn("Tác phẩm trong Registry CSV: 14", txt)
        # 87783 b10: 14 tác phẩm không phải nút SBT; báo cáo không trừ vào 1.110 (10 Chương + 100 Con + 1.000 Cháu).
        self.assertNotIn("1.110", txt); self.assertNotIn("nút", txt)



class TestVanHanhNen(unittest.TestCase):
    """0023 (P0 21/12/2026 05:32Z): phát hiện theo giây, chống chạy trùng, cảnh báo ngay, phục hồi chỉ đề xuất."""
    def test_trung_lap_dem_dung_tien_trinh(self):
        import giam_sat as gs
        d = ['powershell.exe -File "C:\\x\\supervisor.ps1" -Mode Observe', "python.exe -m uvicorn cfpq.api:app_from_env --port 8000",
             "powershell -File register-supervisor-a95fa9e.ps1", "python C:\\w\\temporal-sbt-v2\\worker.py"]
        self.assertEqual(gs.kiem_trung_lap(dong=d)["dem"], {"supervisor": 1, "worker": 1, "backend_local": 1})
        self.assertTrue(gs.kiem_trung_lap(dong=d)["ok"])
        hai = gs.kiem_trung_lap(dong=d + [d[0], d[3], d[1]])
        self.assertFalse(hai["ok"]); self.assertEqual(len(hai["ly_do"]), 3)
        self.assertFalse(gs.kiem_trung_lap(dong=d[1:])["ok"])                   # không có Supervisor cũng là lỗi
        with mock.patch.dict(os.environ, {"CFP_KIEM_TRUNG": ""}):
            self.assertIsNone(gs.kiem_trung_lap()["ok"])

    def test_trung_lap_gop_cha_con_venv(self):
        """0024 (P0 16:03Z): Windows venv\\Scripts\\python.exe khởi động python gốc cùng lệnh; một Backend Local, không phải hai."""
        import giam_sat as gs
        lenh = "-m uvicorn cfpq.api:app_from_env --factory --host 127.0.0.1 --port 8000 --no-access-log"
        d = [(10, 4, 'powershell.exe -File "C:\\x\\supervisor.ps1" -Mode Observe'),
             (20, 1, "C:\\L\\venv-9eeb413\\Scripts\\python.exe " + lenh),
             (21, 20, "C:\\P\\Python312\\python.exe " + lenh)]
        kq = gs.kiem_trung_lap(dong=d)
        self.assertTrue(kq["ok"]); self.assertEqual(kq["dem"]["backend_local"], 1)
        self.assertEqual(kq["con_gop_voi_cha"], {"backend_local": 1})
        # hai Backend Local độc lập (cha không khớp mẫu) vẫn là trùng
        hai = gs.kiem_trung_lap(dong=d + [(30, 1, "C:\\K\\venv-khac\\Scripts\\python.exe " + lenh), (31, 30, "C:\\P\\Python312\\python.exe " + lenh)])
        self.assertFalse(hai["ok"]); self.assertEqual(hai["dem"]["backend_local"], 2)
        # con của một tiến trình KHÁC mẫu thì không được gộp
        la = gs.kiem_trung_lap(dong=d + [(40, 10, "python.exe " + lenh)])
        self.assertFalse(la["ok"]); self.assertEqual(la["dem"]["backend_local"], 2)

    def test_dong_lenh_co_pid_cha(self):
        import giam_sat as gs
        if os.name == "nt":
            self.skipTest("chỉ kiểm /proc trên Linux")
        ds = gs._dong_lenh()
        toi = [x for x in ds if x[0] == os.getpid()]
        self.assertEqual(len(toi), 1); self.assertEqual(toi[0][1], os.getppid())

    def test_lenh_powershell_doc_tien_trinh_tao_tab_that(self):
        """87783 b43: chạy ĐÚNG đuôi lệnh của giam_sat bằng pwsh trên đối tượng giả CIM; chuỗi nháy đơn với `t làm danh sách rỗng."""
        import giam_sat as gs, shutil, subprocess
        pw = shutil.which("pwsh") or shutil.which("powershell.exe")
        if not pw:
            self.skipTest("máy này không có PowerShell")
        gia = ("@([pscustomobject]@{ProcessId=20;ParentProcessId=1;CommandLine='C:\\L\\venv\\Scripts\\python.exe -m uvicorn cfpq.api:app_from_env --port 8000'},"
               "[pscustomobject]@{ProcessId=21;ParentProcessId=20;CommandLine='C:\\P\\python.exe -m uvicorn cfpq.api:app_from_env --port 8000'},"
               "[pscustomobject]@{ProcessId=10;ParentProcessId=4;CommandLine='powershell.exe -File C:\\x\\supervisor.ps1'}) | ")
        r = subprocess.run([pw, "-NoProfile", "-NonInteractive", "-Command", gia + gs.PS_DUOI_TIEN_TRINH],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        ds = gs._doc_tien_trinh(r.stdout)
        self.assertEqual([x[:2] for x in ds], [(20, 1), (21, 20), (10, 4)])
        kq = gs.kiem_trung_lap(dong=ds)
        self.assertEqual(kq["dem"], {"supervisor": 1, "worker": 0, "backend_local": 1}); self.assertTrue(kq["ok"])
        # đúng lỗi b43: chuỗi nháy đơn với `t không tạo Tab -> không dòng nào đọc được
        loi = subprocess.run([pw, "-NoProfile", "-NonInteractive", "-Command",
                              gia + "ForEach-Object { '{0}`t{1}`t{2}' -f $_.ProcessId, $_.ParentProcessId, $_.CommandLine }"],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(gs._doc_tien_trinh(loi.stdout), [])

    def test_khong_doc_duoc_tien_trinh_khong_coi_la_0(self):
        import giam_sat as gs, subprocess
        class R:
            def __init__(s, rc, out): s.returncode, s.stdout = rc, out
        for kq_gia in (R(1, ""), R(0, ""), R(0, "1234`t4`tpython x")):
            with mock.patch.object(gs.os, "name", "nt"), mock.patch.object(gs.subprocess, "run", return_value=kq_gia):
                self.assertIsNone(gs._dong_lenh())
                with mock.patch.dict(os.environ, {"CFP_KIEM_TRUNG": "1"}):
                    kq = gs.kiem_trung_lap(cache={})
            self.assertIsNone(kq["ok"]); self.assertIn("không đọc được", kq["ly_do"])
        with mock.patch.object(gs.os, "name", "nt"), mock.patch.object(gs.subprocess, "run", side_effect=OSError("x")):
            self.assertIsNone(gs._dong_lenh())

    def test_kho_chi_chua_tep_trong_sha256sums(self):
        """87783 b45: tệp chạy thử (state/, windows/lenovo-giam-sat.json) không được lẫn vào commit; mọi tệp git theo dõi trong
        gói phải có trong SHA256SUMS."""
        import shutil, subprocess
        if not shutil.which("git"):
            self.skipTest("không có git")
        r = subprocess.run(["git", "-C", BASE, "ls-files", "."], capture_output=True, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            self.skipTest("không phải bản git")
        theo_doi = {x.strip() for x in r.stdout.splitlines() if x.strip()} - {"SHA256SUMS"}
        sums = {l.split()[1].removeprefix("./") for l in open(os.path.join(BASE, "SHA256SUMS"), encoding="utf-8") if l.strip()}
        self.assertEqual(theo_doi - sums, set(), "tệp theo dõi nhưng không có trong SHA256SUMS")
        self.assertFalse(any(x.startswith("state/") or x.endswith("lenovo-giam-sat.json") for x in theo_doi))

    def test_phien_ban_liet_ke_tep(self):
        import giam_sat as gs, tempfile, hashlib
        with tempfile.TemporaryDirectory() as td:
            goc = os.path.join(td, "6789-quant-lab"); os.makedirs(goc)
            open(os.path.join(goc, "a.py"), "w").write("a"); open(os.path.join(goc, "b.py"), "w").write("khac")
            sums = os.path.join(td, "SUMS")
            h = lambda s: hashlib.sha256(s.encode()).hexdigest()
            open(sums, "w").write(f"{h('a')}  a.py\n{h('b')}  b.py\n{h('c')}  c.py\n")
            with mock.patch.dict(os.environ, {"CFP_BACKEND_PATH": goc}), mock.patch("dong_bo_backend.lay_chuan", lambda c: (__import__("dong_bo_backend").doc_sums(open(sums).read()), "tep:SUMS")):
                kq = gs.kiem_phien_ban("7082c57", cache={})
        self.assertEqual((kq["so_tep_chuan"], kq["khop"], kq["lech"], kq["thieu"]), (3, 1, 1, 1))
        self.assertEqual(kq["lech_tep"], ["b.py"]); self.assertEqual(kq["thieu_tep"], ["c.py"])

    def test_backend_local_chi_loopback(self):
        import giam_sat as gs
        self.assertFalse(gs.kiem_backend_local("http://10.0.0.1:8000")["ok"])
        self.assertFalse(gs.kiem_backend_local("https://127.0.0.1:8000")["ok"])
        self.assertIsNone(gs.kiem_backend_local("")["ok"])

    def test_heartbeat_tinh_bang_giay(self):
        import giam_sat as gs
        from datetime import datetime, timezone, timedelta
        d = tempfile.mkdtemp(); now = datetime(2026, 12, 21, 5, 40, tzinfo=timezone.utc)
        open(os.path.join(d, "supervisor-heartbeat.json"), "w", encoding="utf-8").write(json.dumps(
            {"t_utc": (now - timedelta(seconds=120)).strftime("%Y-%m-%dT%H:%M:%SZ"), "mode": "Observe", "status": "GREEN"}))
        with mock.patch.dict(os.environ, {"CFP_LENOVO_STATE_DIR": d, "CFP_HB_MAX_GIAY": "90"}):
            r = gs.kiem_heartbeat(now=now)
            self.assertFalse(r["ok"]); self.assertEqual(r["tuoi_giay"], 120)
        with mock.patch.dict(os.environ, {"CFP_LENOVO_STATE_DIR": d, "CFP_HB_MAX_GIAY": ""}):
            self.assertTrue(gs.kiem_heartbeat(now=now)["ok"])                     # mặc định cũ 30 phút giữ nguyên

    def test_canh_bao_ngay_va_khong_tu_phuc_hoi(self):
        import giam_sat as gs
        d = tempfile.mkdtemp(); so = gs.SoGhi(d)
        so.ghi({"luc": "2026-12-21T05:40:00Z", "heartbeat": {"ok": True}, "backend_local": {"ok": True}})
        cb = json.load(open(os.path.join(d, "canh-bao.json"), encoding="utf-8")); self.assertEqual(cb["so_loi"], 0)
        so.ghi({"luc": "2026-12-21T05:40:10Z", "heartbeat": {"ok": False}, "backend_local": {"ok": True}})
        cb = json.load(open(os.path.join(d, "canh-bao.json"), encoding="utf-8"))
        self.assertEqual((cb["so_loi"], cb["tu_phuc_hoi"]), (1, False))
        self.assertIn("CFP-Supervisor", cb["loi"]["heartbeat"]["phuc_hoi_de_xuat"])
        self.assertEqual(len(open(os.path.join(d, "su-co.jsonl"), encoding="utf-8").readlines()), 1)

if __name__ == "__main__":
    unittest.main()
