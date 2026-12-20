"""Kiểm hồ sơ máy (may/*.env.mau) trước khi dùng: chỉ đọc, không gọi mạng, không chạy Worker.
Vi phạm (thoát 1): có khoá bí mật trong tệp, observe_only khác true, namespace khác default, Gateway không https,
CSDL trực tiếp, nhánh lạ, TEAM không có hàng việc. Mục chờ (không lỗi): server, ID tác nhân chưa có."""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CAM = re.compile(r"(TOKEN|PASS|PWD|SECRET|PRIVATE|KEY|AUTH|CERT|CRED|COOKIE|SESSION|BEARER|SIGN|SALT|DSN)", re.I)
# Chỉ những khoá này được có trong hồ sơ máy; khoá khác là vi phạm (bí mật hay cấu hình lạ đều không lọt).
CHO_PHEP = {"SITE", "TEAM", "TEMPORAL_NAMESPACE", "TEMPORAL_SERVER_LOCAL", "TEMPORAL_SERVER_CLOUD", "CFP_GW3_URL",
            "CFP_GW3_DB", "CFP_WORKER_BRANCH", "CFP_WORKER_SBT", "CFP_BACKEND_PATH", "CFP_REPO_ROOT"}
KHOA = re.compile(r"^[A-Z][A-Z0-9_]*$")


def doc_ho_so(path):
    env, vi_pham = {}, []
    with open(path, encoding="utf-8") as f:
        for i, dong in enumerate(f, 1):
            dong = dong.strip()
            if not dong or dong.startswith("#"):
                continue
            if "=" not in dong:
                vi_pham.append(f"dòng {i}: không phải KHOA=GIATRI"); continue
            k, v = (x.strip() for x in dong.split("=", 1))
            if not KHOA.match(k):
                vi_pham.append(f"dòng {i}: tên khoá lạ"); continue
            if CAM.search(k):
                vi_pham.append(f"dòng {i}: {k} là bí mật, không ghi vào hồ sơ máy"); continue
            if k not in CHO_PHEP:
                vi_pham.append(f"dòng {i}: khoá {k} không nằm trong danh sách cho phép"); continue
            if "@" in v:   # 87783 (0013): không user:mật khẩu trong mọi địa chỉ
                vi_pham.append(f"dòng {i}: {k} chứa tên đăng nhập hoặc mật khẩu (@), không ghi vào hồ sơ máy"); continue
            env[k] = v
    return env, vi_pham


def kiem(path):
    env, vi_pham = doc_ho_so(path)
    cu = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        sys.path.insert(0, HERE)
        from config import load_config
        cfg = load_config()
    finally:
        for k, v in cu.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    if cfg.get("observe_only", True) is not True:
        vi_pham.append("observe_only phải là true (Worker tắt tới khi Human Governance cấp quyền)")
    if cfg["temporal"]["namespace"] != "default":
        vi_pham.append("namespace phải là default (chỉ đạo 20/12)")
    import gw3_bridge
    url = cfg["gw3"]["url"]
    if url:
        try:
            gw3_bridge.check_gw3_url(url, allow_loopback=False)
        except ValueError as e:
            vi_pham.append(f"CFP_GW3_URL: {e}")
    core = None
    try:   # luật is_pg_url của core khi có Backend; luật chặt của cầu nối luôn áp dụng
        gw3_bridge._import_backend(cfg); core = sys.modules.get("cfpq.gw3.core")
    except Exception:
        pass
    if gw3_bridge.is_db_url(cfg["gw3"]["db"], core):
        vi_pham.append("CFP_GW3_DB là địa chỉ CSDL: không mở CSDL trực tiếp từ máy Worker")
    if cfg["gw3"]["worker_branch"] not in ("6789", "6788", "6776"):
        vi_pham.append("CFP_WORKER_BRANCH phải thuộc 6789/6788/6776")
    team = env.get("TEAM", "")
    if team not in cfg["task_queues"]:
        vi_pham.append(f"TEAM {team!r} không có trong task_queues")
    sbt = cfg["gw3"]["worker_sbt"]
    if sbt and not sbt.isdigit():
        vi_pham.append("CFP_WORKER_SBT phải là ID Số hiện hữu")
    cho = []
    if not (cfg["temporal"]["server_local"] or cfg["temporal"]["server_cloud"]):
        cho.append("chưa có địa chỉ Temporal (VPS: chờ đối chiếu kiểm kê)")
    if not sbt:
        cho.append("chưa có ID Số tác nhân (chờ Human Governance chỉ định)")
    cho.append("token Gateway do Human Governance cấp, không nằm trong hồ sơ")
    return {"ho_so": os.path.basename(path), "site": env.get("SITE"),
            "hang_viec": cfg["task_queues"].get(team), "vi_pham": vi_pham, "cho": cho,
            "worker_chay": False}


if __name__ == "__main__":
    kq = [kiem(p) for p in (sys.argv[1:] or [os.path.join(HERE, "may", f) for f in ("lenovo.env.mau", "vps.env.mau")])]
    print(json.dumps(kq, ensure_ascii=False, indent=1))
    sys.exit(1 if any(k["vi_pham"] for k in kq) else 0)
