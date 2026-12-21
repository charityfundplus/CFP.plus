"""Chạy luồng nghiệm thu THẬT trên Lenovo khi (và chỉ khi) Human Governance đã duyệt riêng. Mặc định TỪ CHỐI.
Ba khoá phải mở cùng lúc: (1) config.yaml observe_only: false (anh sửa tay), (2) token tác nhân CFP_GW3_TOKEN do HG cấp
(chỉ ở biến môi trường, không ghi tệp), (3) --duyet <mã phê duyệt HG> ghi vào Evidence. Gateway chỉ là máy Sandbox https.
Tác nhân gửi nhịp tim, nhận việc theo quyền của token, xác nhận hoặc từ chối, thực thi, nộp kèm fence; 87783 kiểm chứng
riêng trên Gateway (tác nhân không tự kiểm, không tự ACK). Ghi checkpoint và Evidence.
Dùng: python chay_luong_that.py --duyet <ma> [--giay 120] [--nhip 2] [--toi-da 20] [--giao N --nhiem-vu <mission_key>] [evidence.json]
Thí điểm (HG 21/12/2026 05:16Z mục 5): tối đa 120 giây và 20 lượt xử lý; --giao N đưa N việc selftest vào ĐÚNG nhiệm vụ
(token có quyền propose), rồi nhận và xử lý; hết giờ hoặc đủ lượt thì dừng và thoát (Worker tắt).
Mã tác nhân: CFP_WORKER_ID (phải trùng tên tác nhân trong token)."""
import hashlib, json, os, sys, time
TRAN_GIAY, TRAN_LUOT = 120.0, 20      # trần thí điểm HG 21/12/2026 05:16Z mục 5
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def kiem_khoa(cfg, argv, env=os.environ):
    ly_do = []
    if cfg.get("observe_only", True) is not False:
        ly_do.append("config.yaml observe_only chưa là false")
    if not env.get("CFP_GW3_TOKEN"):
        ly_do.append("chưa có token tác nhân CFP_GW3_TOKEN do Human Governance cấp")
    ref = argv[argv.index("--duyet") + 1] if "--duyet" in argv and argv.index("--duyet") + 1 < len(argv) else ""
    ref = ref.strip()
    if not ref or ref.startswith("-"):   # 87783 (0018): "--duyet --giay 5" không được lấy "--giay" làm mã duyệt
        ref = ""
        ly_do.append("thiếu --duyet <mã phê duyệt Human Governance>")
    if not cfg["gw3"].get("url"):
        ly_do.append("chưa đặt CFP_GW3_URL (Gateway Sandbox)")
    return ref, ly_do


def chay(cfg, ref, giay=120.0, nhip=2.0, gw=None, exec_for=None, tai_nguyen=None, worker_id=None,
         toi_da=None, giao=0, nhiem_vu=""):
    import gw3_bridge, nhan_viec, checkpoint, giam_sat
    gw = gw or gw3_bridge.open_gateway(cfg)
    wid = worker_id or os.environ.get("CFP_WORKER_ID") or f"{cfg['temporal']['identity_prefix']}-{os.environ.get('SITE', 'lenovo')}-6776"
    exec_for = exec_for or (lambda k: gw3_bridge.executor_for(cfg, k))
    gw3_bridge.register(cfg, gw, wid, ["selftest"])
    nk = checkpoint.NhatKy(os.path.join(os.environ.get("CFP_LUONG_THAT_DIR") or os.path.join(HERE, "state", "luong-that"),
                                        "checkpoint.jsonl"))
    def tn():
        r = giam_sat.kiem_tai_nguyen(HERE)
        import worker_pool
        try:
            r["ram_trong_gb"] = round(worker_pool.ram_trong_gb(), 2)
        except Exception:
            pass
        return {k: float(v) for k, v in r.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    w = nhan_viec.NhanViec(gw, wid, exec_for, tai_nguyen=tai_nguyen or tn, nhat_ky=nk,
                           renew_every_s=float(cfg["gw3"]["renew_every_s"]))
    da_giao = []
    if giao:
        if not nhiem_vu:
            raise ValueError("--giao cần --nhiem-vu (mission_key của nhiệm vụ thí điểm)")
        sbt = str(cfg["gw3"]["worker_sbt"])
        goc = hashlib.sha256(f"{ref}|{wid}".encode()).hexdigest()[:8] + "-" + time.strftime("%Y%m%d%H%M%S", time.gmtime()) + "-" + os.urandom(3).hex()
        for i in range(int(giao)):
            t = gw.submit("selftest", sbt, {"seed": i + 1, "params": {"thi_diem": goc}, "mission_key": nhiem_vu}, idem_key=f"td-{goc}-{i + 1}")
            da_giao.append(t.get("task_id"))
    t0, viec = time.time(), []
    while time.time() - t0 < giay and (toi_da is None or len(viec) < toi_da):
        viec += w.mot_nhip()
        if toi_da is not None and len(viec) >= toi_da:
            break
        time.sleep(nhip)
    return {"loai": "luong_that_lenovo", "duyet_hg": ref, "worker_id": wid, "dem": w.dem, "viec": viec,
            "giay": giay, "giay_thuc": round(time.time() - t0, 1), "toi_da": toi_da, "nhiem_vu": nhiem_vu,
            "da_giao": da_giao, "tu_ack": False, "luc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def main(argv):
    from config import load_config
    cfg = load_config()
    ref, ly_do = kiem_khoa(cfg, argv)
    if ly_do:
        print(json.dumps({"tu_choi": ly_do}, ensure_ascii=False, indent=1))
        return 3
    giay = float(argv[argv.index("--giay") + 1]) if "--giay" in argv else TRAN_GIAY
    nhip = float(argv[argv.index("--nhip") + 1]) if "--nhip" in argv else 2.0
    toi_da = int(argv[argv.index("--toi-da") + 1]) if "--toi-da" in argv else TRAN_LUOT
    giao = int(argv[argv.index("--giao") + 1]) if "--giao" in argv else 0
    nv = argv[argv.index("--nhiem-vu") + 1].strip() if "--nhiem-vu" in argv and argv.index("--nhiem-vu") + 1 < len(argv) else ""
    sai = []
    if not 0 < giay <= TRAN_GIAY:
        sai.append(f"--giay phải trong (0, {TRAN_GIAY:g}]")
    if not 0 < toi_da <= TRAN_LUOT:
        sai.append(f"--toi-da phải trong [1, {TRAN_LUOT}]")
    if not 0 <= giao <= toi_da:
        sai.append("--giao phải trong [0, --toi-da]")
    if giao and (not nv or nv.startswith("-")):
        sai.append("--giao cần --nhiem-vu <mission_key>")
    if sai:
        print(json.dumps({"tu_choi": sai}, ensure_ascii=False, indent=1))
        return 3
    ev = chay(cfg, ref, giay, nhip, toi_da=toi_da, giao=giao, nhiem_vu=nv)
    out = json.dumps(ev, ensure_ascii=False, indent=1)
    print(out)
    tep = [a for a in argv if a.endswith(".json")]
    if tep:
        open(tep[-1], "w", encoding="utf-8").write(out + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
