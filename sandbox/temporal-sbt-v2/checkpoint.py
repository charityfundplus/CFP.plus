"""Checkpoint của luồng thực thi trên Lenovo: nhật ký chỉ ghi thêm (JSONL, fsync từng dòng), sống qua mất mạng và khởi động lại.
Khi khởi động lại, chua_xong() cho biết bước nào đã gửi nhưng chưa xong. Gửi lại an toàn vì Gateway 3.0 khử trùng theo
idempotency_key (không làm hai lần). Chế độ Observe (mặc định): chỉ báo các bước sẽ tiếp tục, không tự chạy lại."""
import json, os, time

XONG = ("REVIEW_REQUIRED", "REVIEWED_PASS", "already_done", "duplicate_review_required", "duplicate_reviewed_pass",
        "ban_giao")
# dừng hẳn: chờ Team sửa, thiếu quyền, hoặc máy này đã từ chối để bộ giao việc chuyển sang Team dự phòng
DUNG = ("duplicate_reviewed_fail", "REVIEWED_FAIL", "tu_choi", "tu_choi_chuyen_tuyen")


class NhatKy:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)

    def ghi(self, key, trang_thai, **them):
        dong = json.dumps({"t": round(time.time(), 3), "key": key, "trang_thai": trang_thai, **them}, ensure_ascii=False)
        dau = ""
        if os.path.exists(self.path) and os.path.getsize(self.path):
            with open(self.path, "rb") as f:   # dòng trước bị cắt dở (mất điện): xuống dòng để dòng mới không dính vào
                f.seek(-1, os.SEEK_END)
                dau = "" if f.read(1) == b"\n" else "\n"
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(dau + dong + "\n"); f.flush(); os.fsync(f.fileno())

    def doc(self):
        """Đọc nhật ký; dòng cuối dở dang (mất điện giữa lúc ghi) bị bỏ qua, không làm hỏng các dòng trước."""
        out = []
        if not os.path.exists(self.path):
            return out
        with open(self.path, "rb") as f:   # đọc theo byte, giải mã từng dòng: dòng cắt giữa ký tự có dấu chỉ hỏng riêng nó
            for dong in f:
                try:
                    x = json.loads(dong.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    continue
                if isinstance(x, dict) and "key" in x and "trang_thai" in x:
                    out.append(x)
        return out

    def chua_xong(self):
        cuoi, payload = {}, {}
        for x in self.doc():
            cuoi[x["key"]] = x["trang_thai"]
            if "payload" in x:
                payload[x["key"]] = x["payload"]
        return [{"key": k, "trang_thai": v, "payload": payload.get(k)} for k, v in cuoi.items()
                if v not in XONG and v not in DUNG]


def phuc_hoi(nhat_ky, gw=None, worker_id=None, exec_for=None, cho_phep_chay_lai=False):
    """Observe: trả danh sách bước sẽ tiếp tục. cho_phep_chay_lai=True (chỉ sau nghiệm thu) mới gửi lại qua Gateway."""
    can = nhat_ky.chua_xong()
    if not cho_phep_chay_lai:
        return {"che_do": "observe", "se_tiep_tuc": [c["key"] for c in can], "da_chay_lai": []}
    import gw3_bridge
    da = []
    for c in can:
        if not c["payload"]:
            continue
        r = gw3_bridge.run_step(gw, c["payload"], worker_id, exec_for(c["payload"]["kind"]), exec_for=exec_for)
        nhat_ky.ghi(c["key"], r["status"], task_id=r.get("task_id"), nguon="phuc_hoi")
        da.append({"key": c["key"], "status": r["status"]})
    return {"che_do": "tiep_tuc", "se_tiep_tuc": [c["key"] for c in can], "da_chay_lai": da}
