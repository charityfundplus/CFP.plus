"""P12 • mục 6 (Work Order chờ duyệt chưa có bên nhận) và mục 8 (thực hành Văn Phòng 146 + 1.110 SBT nền).
Không mạng, không dữ liệu thật trong kho: Work Order dùng tệp giả lập trong thư mục tạm."""
import json
import pathlib
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import phan_tich_work_order as wo  # noqa: E402
import thuc_hanh_146_1110 as th  # noqa: E402


def test_id_extraction_skips_program_counts():
    assert wo.ids_in("HUB 69 / CMP / 8778 / 6776") == ["69", "8778", "6776"]
    assert wo.ids_in("8778 • Team Support • chương trình 366 ngày") == ["8778"]
    assert wo.ids_in("CFP+ Global AI Directory • 100 Countries • Developer") == []
    assert wo.ids_in("6 / HUB 69 / CMP / 8778") == ["69", "8778", "6"]
    assert wo.ids_in("CFP-AI-280B • ChatGPT dedicated work lane") == []


def test_work_order_analysis_never_approves_and_routes_like_dispatcher(tmp_path):
    tsv = tmp_path / "wo.tsv"
    tsv.write_text("id\tdau_moi\ttiep_nhan_utc\n"
                   "MCP-A\tHUB 69 / CMP / 8778\t2026-11-29T12:56:36Z\n"
                   "MCP-B\t8778\t2026-11-30T15:11:35Z\n"
                   "MCP-C\tGemini\t2026-09-05T16:11:41Z\n", encoding="utf-8")
    tom = wo.main(tsv, tmp_path / "ra", now=datetime(2026, 12, 21, tzinfo=timezone.utc))
    assert tom["so_work_order"] == 3 and tom["cho_duyet"] == 3 and tom["co_nguoi_nhan"] == 0
    assert tom["khong_tu_duyet"] is True and tom["chi_nhac_ai_ngoai_khong_id"] == 1
    rows = {r["id"]: r for r in json.loads((tmp_path / "ra" / "phan_tich.json").read_text())["work_order"]}
    assert rows["MCP-A"]["de_xuat"] == {"team": "69", "bac": "chu_nha"}
    assert rows["MCP-B"]["de_xuat"]["bac"] == "du_phong_chuong" and rows["MCP-B"]["de_xuat"]["team"][0] == "8"
    assert rows["MCP-C"]["de_xuat"]["team"] is None
    assert all(r["trang_thai"].startswith("REVIEW_REQUIRED") and r["nguoi_nhan"] is None for r in rows.values())


def test_work_order_classification_by_id_capability_and_warnings(tmp_path):
    """HG 21/12/2026 01:32Z: phân loại 100 Work Order theo ID và năng lực thực tế, chỉ đề xuất, không tự duyệt."""
    tsv = tmp_path / "wo.tsv"
    tsv.write_text("id\tdau_moi\ttiep_nhan_utc\n"
                   "W1\tHUB 69 / CMP / 8778\t2026-11-29T12:56:36Z\n"
                   "W2\t8778\t2026-11-30T15:11:35Z\n"
                   "W3\t8778\t2026-11-30T15:06:22Z\n"
                   "W4\tClaude dedicated work lane\t2026-09-05T16:16:17Z\n"
                   "W5\tCMP • Global AI Directory • Claim/Ack Fast-Closure Gate\t2026-09-06T23:39:03Z\n"
                   "W6\t3366 / 9397 / 8778\t2026-12-01T04:14:51Z\n", encoding="utf-8")
    tom = wo.main(tsv, tmp_path / "ra", now=datetime(2026, 12, 21, tzinfo=timezone.utc))
    rows = {r["id"]: r for r in json.loads((tmp_path / "ra" / "phan_tich.json").read_text())["work_order"]}
    assert rows["W1"]["nhom"] == "A_co_id_chu_nha" and "dieu_phoi" in rows["W1"]["nang_luc"]
    assert rows["W2"]["nhom"] == "B_co_id_chua_chu_nha" and rows["W2"]["trung_dau_moi_voi"] == ["W3"]
    assert rows["W4"]["nhom"] == "C_lane_ai_ngoai" and any("token" in c for c in rows["W4"]["canh_bao"])
    assert rows["W5"]["nhom"] == "D_chu_de_chung_khong_id" and "xung đột luật không tự ACK" in rows["W5"]["canh_bao"]
    assert "ctttc" not in rows["W6"]["nang_luc"]                     # 3366 không phải "366 ngày"
    assert tom["co_dau_moi_trung"] == 2 and tom["khong_tu_duyet"] is True


def test_practice_146_hosts_1110_base_no_task_to_unreachable_team():
    rep = th.run(n_down=10)
    assert rep["id_chu_nha"] == 146 and rep["viec_giao_duoc"] == 1110
    assert rep["giao_cho_tac_nhan_mat_lien_lac"] == 0 and len(rep["mat_lien_lac_gia_lap"]) == 10
    assert rep["theo_chuong"] == {str(c): 111 for c in range(10)}
    assert rep["trang_thai_cuoi"]["REVIEWED_PASS"] == 1110 and rep["nhat_ky_toan_ven"] is True
    assert rep["tre_giao_ms"]["p95"] < 1000 and rep["thoi_gian_s"] < 60
