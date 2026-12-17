"""Tạo Evidence thực tế: chạy 10 module (seed cố định + quét độ ổn định), ghi phiên bản môi trường, băm SHA256.

Chạy: python scripts/make_evidence.py  (từ thư mục sandbox/6789-quant-lab)
"""

from __future__ import annotations

import hashlib
import importlib.metadata as md
import json
import pathlib
import platform
import sys
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cfpq.core import canonical_json  # noqa: E402
from cfpq.gateway_adapter import ALL_MODELS as REGISTRY  # noqa: E402

FAST = {"mc_es": {"n_sims": 100_000}, "avellaneda_stoikov": {"paths": 200}}
SWEEP = range(100, 120)


def main() -> None:
    out_dir = ROOT / "evidence"
    out_dir.mkdir(exist_ok=True)
    env = {"python": sys.version.split()[0], "platform": platform.platform()}
    for pkg in ("numpy", "scipy", "pandas", "statsmodels", "arch", "scikit-learn", "fastapi", "pytest"):
        try:
            env[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            env[pkg] = "NOT INSTALLED"
    runs, sweep = {}, {}
    for name, mod in REGISTRY.items():
        t0 = time.perf_counter()
        runs[name] = mod.run(FAST.get(name, {}), 42)
        runs[name]["runtime_s"] = round(time.perf_counter() - t0, 3)
        ok = [s for s in SWEEP if mod.run(FAST.get(name, {}), s)["all_checks_pass"]]
        sweep[name] = {"seeds": f"{SWEEP.start}..{SWEEP.stop - 1}", "pass": len(ok), "total": len(SWEEP)}
    report = {
        "title": "CFP+ 6789 Quant Lab • Model Run Evidence",
        "status": "SANDBOX PRACTICE GO • PRODUCTION NO GO • HUMAN GOVERNANCE REVIEW REQUIRED",
        "data_class": "SIMULATED_DATA (không dùng dữ liệu thị trường thật)",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": env,
        "runs_seed_42": runs,
        "stability_sweep": sweep,
    }
    path = out_dir / "model_runs.json"
    path.write_text(json.dumps(json.loads(canonical_json(report)), indent=2, ensure_ascii=False), encoding="utf-8")
    print(path, hashlib.sha256(path.read_bytes()).hexdigest())
    for k, v in sweep.items():
        print(f"{k:20s} seed42={'PASS' if runs[k]['all_checks_pass'] else 'FAIL'} sweep={v['pass']}/{v['total']}")


if __name__ == "__main__":
    main()
