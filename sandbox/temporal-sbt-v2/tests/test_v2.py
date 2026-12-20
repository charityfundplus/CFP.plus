import os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "..")
sys.path.insert(0, BASE)
os.environ.setdefault("CFP_BACKEND_PATH", os.path.normpath(os.path.join(BASE, "..", "6789-quant-lab")))
from config import load_config, server_address
from registry import load_registry, summarize
from adapters import build_adapters
from schedules import schedule_specs
from workflows import retry_of, steps_of
import gw3_bridge

CSV = os.path.normpath(os.path.join(BASE, "../../10-tong-team-sbt-muse/16-ra-soat-14-tac-pham-2026-12-20.csv"))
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
            self.assertEqual(cham["cloud1"]["status"], "duplicate_blocked")
            self.assertEqual(cham["cloud"]["status"], "REVIEW_REQUIRED")   # cloud chạy lại và nộp được, một kết quả duy nhất

    def test_thieu_id_tac_nhan_thi_tu_choi(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = cfg_tmp(d); cfg["gw3"]["worker_sbt"] = ""
            with self.assertRaises(RuntimeError):
                gw3_bridge.register(cfg, gw3_bridge.open_gateway(cfg), "w", ["selftest"])

    def test_khong_co_kho_lease_rieng(self):
        self.assertFalse(os.path.exists(os.path.join(BASE, "lease.py")))
        self.assertNotIn("lease", load_config())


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


@unittest.skipUnless(os.path.exists(CSV), "CSV Registry 14 tác phẩm không có trong gói (nằm ngoài, chờ 87728)")
class TestRegistry(unittest.TestCase):
    def test_registry_that_14_tac_pham(self):
        self.assertEqual(summarize(load_registry(CSV))["tong_tac_pham"], 14)


if __name__ == "__main__":
    unittest.main()
