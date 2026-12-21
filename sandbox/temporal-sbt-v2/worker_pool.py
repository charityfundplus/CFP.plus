"""Nhóm Worker chung cho Lenovo (16 GB RAM): một nhóm nhỏ luân phiên cho mọi SBT, không một tiến trình riêng cho mỗi SBT.
Kích thước theo RAM còn trống lúc chạy: giữ lại du_tru_gb cho Windows và Temporal, mỗi Worker tính gb_moi_worker,
tối đa toi_da. RAM còn trống dưới mức giữ lại thì kích thước 0: tạm ngưng nhận việc, không làm treo máy.
Nhóm chỉ chạy khi observe_only=false và có quyền do Human Governance cấp; mặc định không chạy."""
import queue, threading

MAC_DINH = {"toi_da": 4, "du_tru_gb": 4.0, "gb_moi_worker": 1.5}


def kich_thuoc(ram_trong_gb, cau_hinh=None):
    c = {**MAC_DINH, **(cau_hinh or {})}
    con = float(ram_trong_gb) - float(c["du_tru_gb"])
    if con < float(c["gb_moi_worker"]):
        return 0
    return max(0, min(int(c["toi_da"]), int(con // float(c["gb_moi_worker"]))))


def ram_trong_gb():
    import os
    if os.name == "nt":
        import ctypes
        class M(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("pct", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in
                        ("tong", "trong", "pt", "pf", "vt", "vf", "ve")]
        m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.trong / 2**30
    mi = dict(l.split(":", 1) for l in open("/proc/meminfo") if ":" in l)
    return int(mi["MemAvailable"].split()[0]) / 2**20


class NhomWorker:
    """Chạy các bước (payload) qua cầu nối Gateway bằng n luồng dùng chung; ghi checkpoint trước và sau mỗi bước."""
    def __init__(self, gw, ten_worker, n, exec_for, nhat_ky=None):
        if n < 1:
            raise RuntimeError("RAM còn trống không đủ cho Worker nào: tạm ngưng nhận việc")
        self.gw, self.ten, self.n, self.exec_for, self.nk = gw, ten_worker, n, exec_for, nhat_ky

    def chay(self, cac_buoc):
        import gw3_bridge
        q, kq, khoa = queue.Queue(), [], threading.Lock()
        for p in cac_buoc:
            q.put(p)

        def vong(i):
            wid = f"{self.ten}-{i}"
            while True:
                try:
                    p = q.get_nowait()
                except queue.Empty:
                    return
                if self.nk:
                    self.nk.ghi(p["idempotency_key"], "da_gui", payload=p)
                try:
                    r = gw3_bridge.run_step(self.gw, p, wid, self.exec_for(p["kind"]), exec_for=self.exec_for)
                except Exception as e:
                    r = {"status": "loi", "detail": f"{type(e).__name__}: {str(e)[:200]}"}
                if self.nk:
                    self.nk.ghi(p["idempotency_key"], r["status"], task_id=r.get("task_id"))
                with khoa:
                    kq.append({"key": p["idempotency_key"], "worker": wid, **r})
        luong = [threading.Thread(target=vong, args=(i,)) for i in range(self.n)]
        for t in luong: t.start()
        for t in luong: t.join()
        return kq
