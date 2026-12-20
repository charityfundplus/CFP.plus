"""Healthcheck không gọi mạng ngoài: config, Registry CSV, lease DB, RAM/CPU máy hiện tại."""
import os, sys
try:
    import resource   # chỉ có trên Unix; Lenovo là Windows
except ImportError:
    resource = None
from config import load_config
from registry import load_registry, summarize

def check():
    cfg = load_config(); problems = []
    csv_path = cfg["registry"]["csv_path"]
    if not os.path.isabs(csv_path):
        csv_path = os.path.normpath(os.path.join(os.path.dirname(__file__), csv_path))
    try:
        s = summarize(load_registry(csv_path))
    except Exception as e:
        problems.append(f"Registry: {e}"); s = {}
    if not cfg["temporal"]["server_cloud"]:
        problems.append("Cloud VPS Boston 2: chưa cấu hình server (điểm nghẽn truy cập)")
    print(f"Registry: {s}")
    if resource is not None:
        print(f"RSS tiến trình: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.1f} MB")
    try:
        import gw3_bridge
        print(f"Gateway 3.0: {gw3_bridge.status_note(gw3_bridge.open_gateway(cfg))}")
    except Exception as e:
        problems.append(f"Gateway 3.0: {e}")
    print(f"Namespace: {cfg['temporal']['namespace']} • observe_only={cfg.get('observe_only', True)}")
    print(f"Hạn mức SI AI: {cfg['resources']['si_ai_quota']}")
    for p in problems: print("CẢNH BÁO:", p)
    return 0 if s else 1

if __name__ == "__main__":
    sys.exit(check())
