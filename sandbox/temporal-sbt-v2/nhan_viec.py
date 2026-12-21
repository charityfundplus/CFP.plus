"""Tác nhân Lenovo/VPS nhận việc theo quyền ở chế độ đẩy của Gateway 3.0 (bộ giao việc Lô 7 của Backend):
mỗi nhịp (mặc định 2 giây) gửi nhịp tim kèm tài nguyên, đọc hộp việc; với từng việc được giao: kiểm quyền và năng lực
tại máy (kind có module, nhiệm vụ nằm trong quyền, RAM còn đủ), đạt thì xác nhận rồi thực thi (gia hạn lease, nộp kèm
fence), không đạt thì từ chối kèm lý do để bộ giao việc chuyển ngay sang Team dự phòng (tự chuyển tuyến, không giao trùng).
Mọi bước ghi checkpoint. Chạy thật cần token tác nhân do Human Governance cấp và observe_only=false; mặc định không chạy."""
import time
import gw3_bridge


class CongTrongTienTrinh:
    """Cùng giao diện với GatewayHttp (heartbeat/accept/decline + complete/fail/renew) trên Dispatcher trong tiến trình,
    để kiểm thử và nghiệm thu khô không cần mạng hay token."""
    def __init__(self, disp):
        self.disp, self.gw = disp, disp.gw

    def heartbeat(self, worker_id, tai_nguyen=None):
        return self.disp.heartbeat(worker_id, tai_nguyen)

    def accept(self, task_id, worker_id, fence):
        return self.disp.accept(task_id, worker_id, fence)

    def decline(self, task_id, worker_id, fence, ly_do=""):
        return self.disp.decline(task_id, worker_id, fence, ly_do)


class NhanViec:
    def __init__(self, cong, worker_id, exec_for, nhiem_vu=None, tai_nguyen=None, ram_toi_thieu_gb=1.5,
                 nhat_ky=None, renew_every_s=60):
        """cong: GatewayHttp (thật) hoặc CongTrongTienTrinh. nhiem_vu: tập mission_key được phép tại máy (None = theo
        token phía máy chủ). tai_nguyen(): dict tài nguyên hiện tại (ram_trong_gb, cpu_pct, ...)."""
        self.cong, self.wid, self.exec_for, self.nv = cong, worker_id, exec_for, nhiem_vu
        self.tn = tai_nguyen or (lambda: {})
        self.ram_min, self.nk, self.renew = float(ram_toi_thieu_gb), nhat_ky, renew_every_s
        self.gw = getattr(cong, "gw", cong)   # GatewayHttp tự có complete/fail/renew
        self.dem = {"nhip": 0, "nhan": 0, "tu_choi": 0, "xong": 0, "loi": 0, "phan_hoi": 0}

    def _ly_do_tu_choi(self, v, tn):
        if self.exec_for(v["kind"]) is None:
            return f"máy này không có module {v['kind']}"
        mk = (v.get("payload") or {}).get("mission_key") or ""
        if self.nv is not None and mk not in self.nv:
            return "nhiệm vụ ngoài quyền tại máy"
        ram = tn.get("ram_trong_gb")
        if ram is None:   # 87783 (0018): máy không báo RAM thì tự đo tại máy, không dựa riêng vào phía máy chủ
            try:
                import worker_pool
                ram = worker_pool.ram_trong_gb()
            except Exception:
                return "không đo được RAM còn trống"
        if float(ram) < self.ram_min:
            return "RAM còn trống không đủ"
        return ""

    def mot_nhip(self):
        tn = self.tn()
        hop = self.cong.heartbeat(self.wid, tn)
        self.dem["nhip"] += 1
        self.dem["phan_hoi"] += len(hop.get("phan_hoi") or [])
        ket = []
        for v in hop.get("viec") or []:
            if not v.get("can_xac_nhan"):
                continue   # đã xác nhận ở nhịp trước hoặc đang chạy
            ly_do = self._ly_do_tu_choi(v, tn)
            if ly_do:
                r = self.cong.decline(v["task_id"], self.wid, v["fence"], ly_do)
                self.dem["tu_choi"] += 1
                if self.nk:
                    self.nk.ghi(v["task_id"], "tu_choi_chuyen_tuyen", ly_do=ly_do)
                ket.append({"task_id": v["task_id"], "viec": "tu_choi", "ly_do": ly_do, "sau": r.get("executor")})
                continue
            self.cong.accept(v["task_id"], self.wid, v["fence"])
            self.dem["nhan"] += 1
            if self.nk:
                self.nk.ghi(v["task_id"], "da_nhan", kind=v["kind"])
            t0 = time.perf_counter()
            r = gw3_bridge._execute(self.gw, {"task_id": v["task_id"], "payload": v.get("payload") or {},
                                                  "fence": v["fence"], "kind": v["kind"]},
                                    self.wid, self.exec_for(v["kind"]), self.renew)
            self.dem["xong" if r["status"] == "REVIEW_REQUIRED" else "loi"] += 1
            if self.nk:
                self.nk.ghi(v["task_id"], r["status"])
            ket.append({"task_id": v["task_id"], "viec": "thuc_thi", "status": r["status"],
                        "ms": round((time.perf_counter() - t0) * 1000, 2)})
        return ket

    def doi_soat(self):
        """Khởi động lại sau sự cố: việc nào checkpoint ghi đã nhận mà chưa xong thì hỏi Gateway trạng thái thật (chỉ đọc).
        Máy khác đã làm xong (lease hết hạn, bộ thu hồi giao lại) thì ghi nhận, KHÔNG chạy lại; còn đang chạy ở nơi khác
        hay chờ giao lại thì để Gateway quyết. Không bao giờ tự nộp kết quả cũ (fence cũ đằng nào cũng bị từ chối)."""
        if not self.nk:
            return []
        ra = []
        for c in self.nk.chua_xong():
            try:
                t = self.gw.task(c["key"])
            except Exception as e:
                ra.append({"task_id": c["key"], "gateway": "khong_doc_duoc", "loi": str(e)[:200]}); continue
            st = t.get("status")
            self.nk.ghi(c["key"], st, nguon="doi_soat", executor=t.get("executor"))
            ra.append({"task_id": c["key"], "gateway": st, "executor": t.get("executor"), "chay_lai": False})
        return ra
