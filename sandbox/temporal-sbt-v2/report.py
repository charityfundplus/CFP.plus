"""Báo cáo sinh từ dữ liệu thực tế: đếm file/trạng thái thật tại thời điểm chạy."""
import glob, os, time
from registry import load_registry, summarize

def build_report(cfg, base_dir=None):
    base = base_dir or os.path.dirname(__file__)
    csv_path = cfg["registry"]["csv_path"]
    if not os.path.isabs(csv_path):
        csv_path = os.path.normpath(os.path.join(base, csv_path))
    rows = load_registry(csv_path)
    s = summarize(rows)
    lang_dir = os.path.normpath(os.path.join(base, "../../06-da-ngon-ngu"))
    lang_files = {lang: len(glob.glob(os.path.join(lang_dir, lang, "*.txt")))
                  for lang in ("en", "es", "fr", "zh")}
    lines = [
        "# Báo cáo Temporal SBT V2 — dữ liệu thực tế",
        f"Sinh lúc: {time.strftime('%Y-%m-%d %H:%M:%S %Z')}",
        f"- Tác phẩm trong Registry CSV: {s['tong_tac_pham']}",
        f"- Có ID Số Sống thật: {s['co_id_that']} • Chờ Registry: {s['cho_registry']}",
        f"- WAV local: {s['wav_local'] if s['wav_local'] is not None else 'chưa có cột wav trong nguồn'}",
        f"- File lời đa ngôn ngữ thật: {lang_files} (tổng {sum(lang_files.values())})",
        f"- Mục tiêu 1.110 SBT: hiện có {s['tong_tac_pham']} hồ sơ tác phẩm, "
        f"còn thiếu {cfg['registry']['target_sbt'] - s['tong_tac_pham']} nút chờ Registry cấp ID thật",
        f"- Namespace: {cfg['temporal']['namespace']} • Task Queue: {len(cfg['task_queues'])}",
        f"- Server local: {cfg['temporal']['server_local']} • Server cloud: "
        f"{cfg['temporal']['server_cloud'] or 'CHƯA CẤU HÌNH (điểm nghẽn truy cập VPS Boston 2)'}",
        "- Schedule báo cáo giờ: paused chờ 505 duyệt" if cfg["schedules"]["bao_cao_theo_gio"]["paused"]
        else "- Schedule báo cáo giờ: đang bật",
        "- SANDBOX PRACTICE GO • PRODUCTION NO GO • chưa ACK",
    ]
    return "\n".join(lines) + "\n"

if __name__ == "__main__":
    from config import load_config
    print(build_report(load_config()))
