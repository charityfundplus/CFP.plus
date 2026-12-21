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

def _vo_huong(t):
    """Giá trị đơn trong config.yaml: chuỗi trong ngoặc kép, số, true/false, null, danh sách [..], bảng {..}."""
    t = t.strip()
    if t.startswith('"') and t.endswith('"') and len(t) >= 2:
        return t[1:-1]
    if t.startswith("'") and t.endswith("'") and len(t) >= 2:
        return t[1:-1]
    if t.startswith("[") and t.endswith("]"):
        return [_vo_huong(x) for x in _tach(t[1:-1])]
    if t.startswith("{") and t.endswith("}"):
        out = {}
        for x in _tach(t[1:-1]):
            k, _, v = x.partition(":")
            out[k.strip()] = _vo_huong(v)
        return out
    if t in ("true", "True"):
        return True
    if t in ("false", "False"):
        return False
    if t in ("null", "~", ""):
        return None
    for kieu in (int, float):
        try:
            return kieu(t)
        except ValueError:
            pass
    return t


def _tach(t):
    """Tách theo dấu phẩy ở mức ngoài cùng, bỏ qua dấu phẩy trong ngoặc kép hay ngoặc lồng."""
    phan, cur, sau, nhay = [], "", 0, None
    for ch in t:
        if nhay:
            cur += ch
            if ch == nhay:
                nhay = None
            continue
        if ch in "\"'":
            nhay = ch
        elif ch in "[{":
            sau += 1
        elif ch in "]}":
            sau -= 1
        elif ch == "," and sau == 0:
            phan.append(cur); cur = ""
            continue
        cur += ch
    if cur.strip():
        phan.append(cur)
    return phan


def _bo_chu_thich(dong):
    nhay = None
    for i, ch in enumerate(dong):
        if nhay:
            if ch == nhay:
                nhay = None
        elif ch in "\"'":
            nhay = ch
        elif ch == "#" and (i == 0 or dong[i - 1] in " \t"):
            return dong[:i]
    return dong


def doc_yaml_nho(text):
    """Bộ đọc YAML tối giản, đủ cho config.yaml của gói (bảng lồng theo thụt lề 2 khoảng, giá trị đơn, [..], {..}).
    Dùng khi máy không có PyYAML (Python của Backend 6789 trên Lenovo không có), để không phải cài thêm gói."""
    goc = {}
    chong = [(-1, goc)]
    for dong in text.splitlines():
        d = _bo_chu_thich(dong).rstrip()
        if not d.strip():
            continue
        thut = len(d) - len(d.lstrip(" "))
        k, sep, v = d.strip().partition(":")
        if not sep:
            raise ValueError(f"config.yaml: không đọc được dòng {dong!r}")
        while chong[-1][0] >= thut:
            chong.pop()
        cha = chong[-1][1]
        if v.strip() == "":
            moi = {}
            cha[k.strip()] = moi
            chong.append((thut, moi))
        else:
            cha[k.strip()] = _vo_huong(v)
    return goc


def load_config(path=None):
    # CFP_V2_CONFIG: tệp cấu hình riêng của lần thí điểm (bản sao config.yaml do lệnh thí điểm tạo sau khi HG duyệt);
    # tệp config.yaml trong kho giữ nguyên observe_only: true.
    path = path or os.environ.get("CFP_V2_CONFIG") or os.path.join(os.path.dirname(__file__), "config.yaml")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    return _expand(yaml.safe_load(text) if yaml is not None else doc_yaml_nho(text))

def server_address(cfg, site="local"):
    """Ưu tiên server hiện hữu theo site; cloud trống = điểm nghẽn, không bịa địa chỉ."""
    addr = cfg["temporal"].get(f"server_{site}", "")
    if not addr:
        raise RuntimeError(f"Chưa cấu hình Temporal server {site} (điểm nghẽn: chưa có quyền truy cập)")
    return addr
