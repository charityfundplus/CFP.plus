"""Thí điểm KHÔ một Team SBT trọn vòng: nhận việc → xử lý → kiểm chứng → bàn giao → báo cáo, trên bộ giao việc Lô 7 và
Gateway 3.0 hiện hữu (chạy trong tiến trình, CSDL tạm). Không mạng ngoài, không token, không Worker thật, không ID mới.
Team đề xuất: SBT 6776 (tác nhân Lenovo, tác nhân VPS dự phòng); kiểm chứng độc lập: 87783 (chỉ quyền kiểm).
Kiểm chứng là thật: 87783 chạy lại module với cùng tham số và seed rồi so output_sha256, khớp mới PASS.
Activity là module thật selftest của Gateway 3.0 khi máy có thư viện Backend; không có thì ghi rõ là giả lập.
Bốn ca: TD-1 trọn vòng; TD-2 Lenovo thiếu RAM từ chối → VPS dự phòng làm; TD-3 Lenovo tắt giữa chừng → lease hết hạn,
bộ thu hồi giao lại cho VPS, Lenovo khởi động lại đối soát checkpoint, không chạy lại; TD-4 kết quả sai → kiểm trượt,
chuyển về Team kèm nguyên nhân.
Dùng: python thi_diem_team.py [thu_muc_evidence]"""
import hashlib, json, os, shutil, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("CFP_BACKEND_PATH", os.path.normpath(os.path.join(HERE, "..", "6789-quant-lab")))
from config import load_config
import gw3_bridge, checkpoint, nhan_viec as nv, bao_cao

TEAM, KIEM = "6776", "87783"   # ID Số đã có
LENOVO, VPS, NGUOI_KIEM = "6776-lenovo-v2-worker", "6776-vps-v2-worker", "87783-kiem-chung"
NHIEM_VU = "thi-diem-lenovo-selftest"    # nhãn nhiệm vụ đề xuất (chưa có trong kho SBT, chờ HG duyệt)


class DongHo:
    def __init__(self): self.t = 2_000_000.0
    def __call__(self): return self.t


class MayTat(BaseException):
    """Giả lập Lenovo mất điện giữa lúc chạy (không phải lỗi của module)."""


def activity(cfg):
    try:
        return gw3_bridge.executor_for(cfg, "selftest"), "that"
    except RuntimeError as e:
        def gia_lap(params, seed):
            out = {"value": (seed * 6364136223846793005 + 1442695040888963407) % 2**64}
            return {"model": "selftest", "outputs": out, "all_checks_pass": True, "gia_lap": True,
                    "output_sha256": hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()}
        return gia_lap, "gia_lap: " + str(e)[:160]


def kiem_chung(gw, task_id, fn):
    """87783 chạy lại cùng tham số và seed, so output_sha256; không tin kết quả do bên thực thi tự báo."""
    t = gw.task(task_id)
    p = t["payload"]
    lai = fn(p.get("params") or {}, p.get("seed", 0))
    khop = (t["result"] or {}).get("output_sha256") == lai.get("output_sha256") and bool(lai.get("output_sha256"))
    ghi_chu = "chạy lại cùng seed, output_sha256 khớp" if khop else "chạy lại cùng seed, output_sha256 KHÔNG khớp"
    return gw.review(task_id, NGUOI_KIEM, "PASS" if khop else "FAIL", ghi_chu), ghi_chu


def ban_giao(gw, task_id, thu_muc, nk):
    t = gw.task(task_id)
    bg = {"task_id": task_id, "team": t["owner_sbt"], "kind": t["kind"], "trang_thai": t["status"],
          "nguoi_thuc_hien": t["executor"], "nguoi_kiem": NGUOI_KIEM,
          "output_sha256": (t["result"] or {}).get("output_sha256"), "noi_nhan": "505 điều phối (Văn Phòng chủ nhà 6776)"}
    os.makedirs(os.path.join(thu_muc, "ban-giao"), exist_ok=True)
    with open(os.path.join(thu_muc, "ban-giao", f"{task_id}.json"), "w", encoding="utf-8") as f:
        json.dump(bg, f, ensure_ascii=False, indent=1)
    nk.ghi(task_id, "ban_giao", output_sha256=bg["output_sha256"])
    return bg


def chay(thu_muc):
    # CSDL Gateway tạm nằm ngoài thư mục Evidence (Windows giữ khóa tệp SQLite tới khi tiến trình thoát)
    tam = tempfile.mkdtemp(prefix="cfp-thi-diem-")
    clock = DongHo()
    cfg = load_config(); cfg["gw3"]["url"] = ""; cfg["gw3"]["db"] = os.path.join(tam, "gw3.db")
    cfg["gw3"]["lease_s"] = 60
    fn, kieu = activity(cfg)
    gw = gw3_bridge.open_gateway(cfg, clock=clock, known_ids=lambda x: x in (TEAM, KIEM))
    from cfpq.gw3.dispatch import Dispatcher   # sau open_gateway: đường dẫn Backend đã nạp
    disp = Dispatcher(gw, hb_ttl_s=1e9, accept_s=10)
    for w, sbt, nhanh in ((LENOVO, TEAM, "6776"), (VPS, TEAM, "6776"), (NGUOI_KIEM, KIEM, "6789")):
        gw.register_worker(w, sbt, nhanh, ["selftest"], max_leases=1)
    cong = nv.CongTrongTienTrinh(disp)
    nk_l = checkpoint.NhatKy(os.path.join(thu_muc, "checkpoint-lenovo.jsonl"))
    nk_v = checkpoint.NhatKy(os.path.join(thu_muc, "checkpoint-vps.jsonl"))
    du = lambda: {"ram_trong_gb": 8.0}
    lenovo = nv.NhanViec(cong, LENOVO, lambda k: fn, nhiem_vu={NHIEM_VU}, tai_nguyen=du, nhat_ky=nk_l, renew_every_s=None)
    vps = nv.NhanViec(cong, VPS, lambda k: fn, nhiem_vu={NHIEM_VU}, tai_nguyen=du, nhat_ky=nk_v, renew_every_s=None)
    vps.mot_nhip(); clock.t += 1; lenovo.mot_nhip()    # cả hai báo còn sống; Lenovo báo sau nên là lựa chọn đầu
    giao = lambda ma, seed: disp.submit("selftest", TEAM, {"mission_key": NHIEM_VU, "params": {"wo": ma}, "seed": seed},
                                        idem_key=ma)["task_id"]
    ca = []

    def vong(ma, tid, t0, ms):
        st, ghi_chu = kiem_chung(gw, tid, fn); ms["kiem_chung"] = round((time.perf_counter() - t0) * 1000, 2)
        bg = ban_giao(gw, tid, thu_muc, nk_l); ms["ban_giao"] = round((time.perf_counter() - t0) * 1000, 2)
        return {"ca": ma, "task_id": tid, "nguoi_thuc_hien": bg["nguoi_thuc_hien"], "kiem_chung": st, "ghi_chu": ghi_chu,
                "ms": ms}

    # TD-1: trọn vòng trên Lenovo
    t0 = time.perf_counter(); ms = {}
    tid = giao("TD-1", 1); ms["giao"] = round((time.perf_counter() - t0) * 1000, 2)
    r = lenovo.mot_nhip(); ms["nhan_va_xu_ly"] = round((time.perf_counter() - t0) * 1000, 2)
    ca.append({**vong("TD-1", tid, t0, ms), "xu_ly": [x.get("status") for x in r]})

    # TD-2: Lenovo thiếu RAM → từ chối kèm lý do → VPS dự phòng làm
    t0 = time.perf_counter(); ms = {}
    lenovo.tn = lambda: {"ram_trong_gb": 0.5}
    clock.t += 1; tid = giao("TD-2", 2)
    tu_choi = lenovo.mot_nhip(); lenovo.tn = du
    r = vps.mot_nhip(); ms["chuyen_tuyen_va_xu_ly"] = round((time.perf_counter() - t0) * 1000, 2)
    ca.append({**vong("TD-2", tid, t0, ms), "tu_choi": [x.get("ly_do") for x in tu_choi], "xu_ly": [x.get("status") for x in r]})

    # TD-3: Lenovo tắt giữa chừng → lease hết hạn → thu hồi → VPS làm → Lenovo đối soát, không chạy lại
    t0 = time.perf_counter(); ms = {}
    clock.t += 1; lenovo.mot_nhip(); tid = giao("TD-3", 3)
    tat = nv.NhanViec(cong, LENOVO, lambda k: (lambda p, s: (_ for _ in ()).throw(MayTat())), nhiem_vu={NHIEM_VU},
                      tai_nguyen=du, nhat_ky=nk_l, renew_every_s=None)
    try:
        tat.mot_nhip()
    except MayTat:
        pass
    clock.t += 61; thu_hoi = gw.reap_expired()     # việc của bộ thu hồi lease quá hạn phía Backend
    clock.t += 60; r = vps.mot_nhip(); ms["thu_hoi_va_xu_ly_lai"] = round((time.perf_counter() - t0) * 1000, 2)
    lenovo_moi = nv.NhanViec(cong, LENOVO, lambda k: fn, nhiem_vu={NHIEM_VU}, tai_nguyen=du, nhat_ky=nk_l, renew_every_s=None)
    ds = lenovo_moi.doi_soat()
    ca.append({**vong("TD-3", tid, t0, ms), "thu_hoi": thu_hoi, "xu_ly": [x.get("status") for x in r], "doi_soat": ds})

    # TD-4: bên thực thi trả kết quả sai → 87783 kiểm trượt → chuyển về Team kèm nguyên nhân
    t0 = time.perf_counter(); ms = {}
    loi = lambda p, s: {**fn(p, s + 1), "all_checks_pass": True}     # lỗi giả lập: dùng nhầm seed
    sai = nv.NhanViec(cong, LENOVO, lambda k: loi, nhiem_vu={NHIEM_VU}, tai_nguyen=du, nhat_ky=nk_l, renew_every_s=None)
    clock.t += 1; sai.mot_nhip(); tid = giao("TD-4", 4); sai.mot_nhip()
    v = vong("TD-4", tid, t0, ms)
    v["chuyen_ve"] = gw3_bridge.handoff_info(gw, {"task_id": tid}, {"owner_sbt": TEAM, "kind": "selftest",
                                                                    "task_queue": cfg["task_queues"]["phan_mem_6776"],
                                                                    "idempotency_key": "TD-4"})
    ca.append(v)

    # Báo cáo bằng phần mềm
    gs = {x["status"]: x["c"] for x in gw.db.execute("SELECT status, COUNT(*) c FROM tasks GROUP BY status")}
    ev = {"loai": "thi_diem_kho_team_sbt", "team": TEAM, "kiem_chung": KIEM, "nhiem_vu": NHIEM_VU,
          "tac_nhan": {"thuc_thi": [LENOVO, VPS], "kiem": NGUOI_KIEM}, "activity": kieu,
          "luc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "worker_that": False, "token_that": False,
          "mang_ngoai": False, "ca": ca, "gateway": gs, "dieu_phoi": disp.report(),
          "dem": {"lenovo": lenovo.dem, "vps": vps.dem}}
    ev["dat"] = dat(ev)
    with open(os.path.join(thu_muc, "thi-diem-team.json"), "w", encoding="utf-8") as f:
        json.dump(ev, f, ensure_ascii=False, indent=1)
    with open(os.path.join(thu_muc, "thi-diem-team.md"), "w", encoding="utf-8") as f:
        f.write(md(ev))
    try:
        gw.db.close()
    except Exception:
        pass
    shutil.rmtree(tam, ignore_errors=True)
    return ev


def dat(ev):
    c = {x["ca"]: x for x in ev["ca"]}
    return bool(c["TD-1"]["kiem_chung"] == "REVIEWED_PASS" and c["TD-1"]["nguoi_thuc_hien"] == LENOVO
                and c["TD-2"]["tu_choi"] == ["RAM còn trống không đủ"] and c["TD-2"]["nguoi_thuc_hien"] == VPS
                and c["TD-2"]["kiem_chung"] == "REVIEWED_PASS"
                and c["TD-3"]["thu_hoi"] == 1 and c["TD-3"]["nguoi_thuc_hien"] == VPS
                and c["TD-3"]["kiem_chung"] == "REVIEWED_PASS"
                and [(d["gateway"], d["chay_lai"]) for d in c["TD-3"]["doi_soat"]] == [("REVIEW_REQUIRED", False)]
                and c["TD-4"]["kiem_chung"] == "REVIEWED_FAIL" and "KHÔNG khớp" in c["TD-4"]["chuyen_ve"]["nguyen_nhan"]
                and ev["gateway"] == {"REVIEWED_PASS": 3, "REVIEWED_FAIL": 1})


def md(ev):
    d = [f"# Thí điểm khô Team SBT {ev['team']} • {ev['luc']}", "",
         f"Kết quả: **{'ĐẠT' if ev['dat'] else 'KHÔNG ĐẠT'}**. Activity: {ev['activity']}. "
         "Không mạng ngoài, không token, không Worker thật.", "",
         "| Ca | Người làm | Kiểm chứng | Ghi chú |", "|---|---|---|---|"]
    for c in ev["ca"]:
        them = c.get("tu_choi") or (f"thu hồi {c['thu_hoi']}, đối soát không chạy lại" if "doi_soat" in c else "")
        d.append(f"| {c['ca']} | {c['nguoi_thuc_hien']} | {c['kiem_chung']} | {c['ghi_chu']}{'; ' + str(them) if them else ''} |")
    d += ["", f"Gateway: {ev['gateway']}"]
    return "\n".join(d) + "\n"


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else None
    if out:
        os.makedirs(out, exist_ok=True)
        ev = chay(out)
    else:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            ev = chay(d)
    print(md(ev))
    sys.exit(0 if ev["dat"] else 1)
