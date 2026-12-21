"""Gateway Local trên Lenovo (HG 21/12/2026 04:15Z: kiểm tương thích Python Backend 6789, hoàn thiện Gateway Local).

Lõi Gateway 3.0, bộ giao việc và danh mục SBT phải nạp và chạy được bằng Python chuẩn, không cần numpy; băm của
dữ liệu thường giống hệt khi có numpy. Mô hình định lượng vẫn cần numpy và báo lỗi rõ ràng khi thiếu.
"""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = {"a": [1, 2.5, True, None], "b": {"x": "Việt", "y": float("inf")}, "n": 7}

SCRIPT = r'''
import json, sys
sys.modules["numpy"] = None            # chặn numpy: import numpy sẽ báo ImportError
sys.path.insert(0, sys.argv[1])
from cfpq.core import ModelError, canonical_json, rng, sha256_of
from cfpq.gw3.core import Gateway3
from cfpq.gw3.dispatch import Dispatcher
import cfpq.gw3 as g
t = [1000.0]
gw = Gateway3(":memory:", clock=lambda: t[0], lease_s=60.0, backoff_s=2.0)
d = Dispatcher(gw, hb_ttl_s=15.0, accept_s=5.0)
gw.register_worker("w368", "368", "6789", ["selftest"])
d.heartbeat("w368")
r = d.submit("selftest", "368", {"seed": 1})
task = gw.task(r["task_id"])
d.accept(r["task_id"], "w368", task["fence"])
try:
    rng(1); rng_msg = None
except ModelError as e:
    rng_msg = str(e)
data = json.loads(sys.argv[2])
data["b"]["y"] = float("inf")
print(json.dumps({"numpy": "numpy" in sys.modules and sys.modules["numpy"] is not None,
                  "status": gw.task(r["task_id"])["status"], "executor": task["executor"],
                  "hash": sha256_of(data), "json": canonical_json(data), "rng": rng_msg,
                  "worker_loaded": "cfpq.gw3.worker" in sys.modules}))
'''


def test_gateway_local_runs_without_numpy_and_hashes_match():
    out = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT), json.dumps({**DATA, "b": {"x": "Việt", "y": 0}})],
                         capture_output=True, text=True, check=True, env={"PYTHONIOENCODING": "utf-8", "PATH": ""})
    r = json.loads(out.stdout)
    assert r["numpy"] is False and r["worker_loaded"] is False
    assert r["status"] == "LEASED" and r["executor"] == "w368"
    assert r["rng"] and "numpy" in r["rng"]
    from cfpq.core import canonical_json, sha256_of   # cùng dữ liệu, có numpy
    assert r["json"] == canonical_json(DATA) and r["hash"] == sha256_of(DATA)


def test_gw3_worker_names_still_importable_lazily():
    import cfpq.gw3 as g
    from cfpq.gw3.worker import KINDS, drain, run_once
    assert g.KINDS is KINDS and g.drain is drain and g.run_once is run_once
