"""Nạp config.yaml + ghi đè biến môi trường ${VAR:-default}. Không gọi mạng."""
import os, re
try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

def _expand(v):
    if isinstance(v, str):
        def rep(m):
            return os.environ.get(m.group(1), m.group(2) or "")
        return re.sub(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}", rep, v)
    if isinstance(v, dict):
        return {k: _expand(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_expand(x) for x in v]
    return v

def load_config(path=None):
    path = path or os.path.join(os.path.dirname(__file__), "config.yaml")
    if yaml is None:
        raise RuntimeError("Thiếu PyYAML — xem requirements.txt, không tự cài trùng")
    with open(path, encoding="utf-8") as f:
        return _expand(yaml.safe_load(f))

def server_address(cfg, site="local"):
    """Ưu tiên server hiện hữu theo site; cloud trống = điểm nghẽn, không bịa địa chỉ."""
    addr = cfg["temporal"].get(f"server_{site}", "")
    if not addr:
        raise RuntimeError(f"Chưa cấu hình Temporal server {site} (điểm nghẽn: chưa có quyền truy cập)")
    return addr
