"""Nghiệm thu khô MỘT luồng thực thi hoàn chỉnh, không token thật, không mạng, không Worker thật:
Work Order → kiểm quyền → giao (Gateway) → thực thi giả lập → kiểm chứng độc lập → phản hồi hai chiều, kèm checkpoint
và đo thời gian từng chặng. Có ca từ chối (thiếu quyền) và ca kiểm trượt (chuyển về Team phụ trách). Ghi Evidence JSON.
Dùng: python nghiem_thu_mot_luong.py [evidence.json]"""
import json, os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("CFP_BACKEND_PATH", os.path.normpath(os.path.join(HERE, "..", "6789-quant-lab")))
from config import load_config
import gw3_bridge, checkpoint, worker_pool

NHANH_TAC_NHAN, SBT_TAC_NHAN, SBT_KIEM = "6776", "6776", "87783"


def kiem_quyen(wo, quyen):
    """Quyền giả lập theo mẫu token đề xuất: một mission_key, đúng kind, đúng nhánh. Thiếu là từ chối, không giao."""
    ly_do = [x for x, sai in (("mission_key ngoài quyền", wo.get("mission_key") not in quyen["missions"]),
                              ("kind ngoài quyền", wo.get("kind") not in quyen["kinds"]),
                              ("owner_sbt không phải ID Số", not str(wo.get("owner_sbt", "")).isdigit())) if sai]
    return {"ok": not ly_do, "ly_do": ly_do}


def mot_luong(gw, wo, quyen, nk, phan_quyet="PASS", ghi_chu=""):
    t, ms = time.perf_counter(), {}
    def moc(ten): ms[ten] = round((time.perf_counter() - t) * 1000, 2)
    q = kiem_quyen(wo, quyen); moc("kiem_quyen")
    if not q["ok"]:
        nk.ghi(wo["ma"], "tu_choi", ly_do=q["ly_do"])
        return {"wo": wo["ma"], "ket_qua": "tu_choi_truoc_khi_giao", "ly_do": q["ly_do"], "ms": ms}
    p = {"kind": wo["kind"], "owner_sbt": wo["owner_sbt"], "idempotency_key": wo["ma"],
         "params": wo.get("params") or {}, "seed": wo.get("seed", 0), "task_queue": quyen["task_queue"]}
    pool = worker_pool.NhomWorker(gw, "w-lenovo", 1, lambda k: (lambda pa, s: {"all_checks_pass": True, "gia_lap": True}), nk)
    r = pool.chay([p])[0]; moc("giao_va_thuc_thi")
    if r["status"] != "REVIEW_REQUIRED":
        return {"wo": wo["ma"], "ket_qua": "loi_thuc_thi", "chi_tiet": r, "ms": ms}
    st = gw.review(r["task_id"], "w-87783", phan_quyet, ghi_chu); moc("kiem_chung")
    nk.ghi(wo["ma"], st, task_id=r["task_id"])
    phan_hoi = {"task_id": r["task_id"], "trang_thai": st}
    if st == "REVIEWED_FAIL":
        r2 = gw3_bridge.run_step(gw, p, "w-lenovo-0", lambda pa, s: {"all_checks_pass": True})
        phan_hoi["chuyen_ve"] = gw3_bridge.handoff_info(gw, r2, p)
    moc("phan_hoi")
    return {"wo": wo["ma"], "ket_qua": st, "phan_hoi": phan_hoi, "ms": ms}


def chay(thu_muc):
    cfg = load_config(); cfg["gw3"]["url"] = ""; cfg["gw3"]["db"] = os.path.join(thu_muc, "gw3.db")
    cfg["gw3"]["worker_sbt"] = SBT_TAC_NHAN
    gw = gw3_bridge.open_gateway(cfg)
    gw3_bridge.register(cfg, gw, "w-lenovo-0", ["selftest"])
    gw.register_worker("w-87783", SBT_KIEM, "6789", ["selftest"], max_leases=1)   # người kiểm độc lập, khác bên thực thi
    nk = checkpoint.NhatKy(os.path.join(thu_muc, "checkpoint.jsonl"))
    quyen = {"missions": {"WO-NT-1", "WO-NT-3"}, "kinds": {"selftest"}, "task_queue": cfg["task_queues"]["phan_mem_6776"]}
    ca = [mot_luong(gw, {"ma": "WO-NT-1", "kind": "selftest", "owner_sbt": SBT_TAC_NHAN, "mission_key": "WO-NT-1"}, quyen, nk),
          mot_luong(gw, {"ma": "WO-NT-2", "kind": "selftest", "owner_sbt": SBT_TAC_NHAN, "mission_key": "WO-KHAC"}, quyen, nk),
          mot_luong(gw, {"ma": "WO-NT-3", "kind": "selftest", "owner_sbt": SBT_TAC_NHAN, "mission_key": "WO-NT-3", "seed": 3},
                    quyen, nk, "FAIL", "kết quả giả lập thiếu trường bắt buộc (ca thử)")]
    # Khởi động lại giữa chừng: một bước đã gửi nhưng chưa xong → Observe chỉ báo, không tự chạy lại.
    nk.ghi("WO-NT-4", "da_gui", payload={"kind": "selftest", "owner_sbt": SBT_TAC_NHAN, "idempotency_key": "WO-NT-4",
                                         "params": {}, "seed": 4})
    ph = checkpoint.phuc_hoi(nk)
    return {"loai": "nghiem_thu_kho_mot_luong", "worker_that": False, "token_that": False, "mang": False,
            "luc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "ca": ca, "phuc_hoi_observe": ph,
            "kich_thuoc_nhom_16gb": {f"trong_{g}gb": worker_pool.kich_thuoc(g) for g in (3, 6, 8, 12)},
            "gateway": {x["status"]: x["c"] for x in gw.db.execute("SELECT status, COUNT(*) c FROM tasks GROUP BY status")}}


def dat(ev):
    c = {x["wo"]: x for x in ev["ca"]}
    return (c["WO-NT-1"]["ket_qua"] == "REVIEWED_PASS" and c["WO-NT-2"]["ket_qua"] == "tu_choi_truoc_khi_giao"
            and c["WO-NT-3"]["ket_qua"] == "REVIEWED_FAIL" and c["WO-NT-3"]["phan_hoi"]["chuyen_ve"]["task_queue"]
            and ev["phuc_hoi_observe"]["se_tiep_tuc"] == ["WO-NT-4"] and not ev["phuc_hoi_observe"]["da_chay_lai"]
            and ev["gateway"] == {"REVIEWED_PASS": 1, "REVIEWED_FAIL": 1})


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        ev = chay(d)
    ev["dat"] = bool(dat(ev))
    out = json.dumps(ev, ensure_ascii=False, indent=1)
    print(out)
    if len(sys.argv) > 1:
        open(sys.argv[1], "w", encoding="utf-8").write(out + "\n")
    sys.exit(0 if ev["dat"] else 1)
