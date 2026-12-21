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
    assert rep["id_chu_nha"] == 146 + 3 + 1 and rep["viec_giao_duoc"] == 1110   # + 6776, 6789, 6788 (HG 05:22Z), 58 (HG 05:48Z)
    assert rep["giao_cho_tac_nhan_mat_lien_lac"] == 0 and len(rep["mat_lien_lac_gia_lap"]) == 10
    assert rep["theo_chuong"] == {str(c): 111 for c in range(10)}
    assert rep["trang_thai_cuoi"]["REVIEWED_PASS"] == 1110 and rep["nhat_ky_toan_ven"] is True
    assert rep["tre_giao_ms"]["p95"] < 1000 and rep["thoi_gian_s"] < 60


def test_overall_processing_filters_group_a_and_matches_b_d_without_touching_orders(tmp_path):
    """HG 21/12/2026 01:37Z: nhóm A lọc trùng/lỗi thời/vượt quyền/vi phạm 58 thành nhãn trong bảng mới, danh sách hợp lệ
    chia lô <= 10; nhóm B có Team dự phòng cùng Chương; nhóm D khớp Link Mẫu hoặc để trống. Không đổi lệnh gốc."""
    rows = ["HUB 69 / CMP / 8778\t2026-11-29T13:06:15Z", "HUB 69 / CMP / 8778\t2026-11-29T13:36:44Z",
            "CFP+ 6911 • Hoa Kỳ • AI Child slot preprovision batch\t2026-09-05T15:06:29Z",
            "CMP • Standing Delegated Operating Authority for ChatGPT 691181\t2026-09-08T02:46:55Z",
            "6911 • Global AI Directory • Claim/Ack Fast-Closure Gate\t2026-09-06T23:39:03Z",
            "8778\t2026-11-30T14:59:53Z", "CMP • Governance • Work Order Cleanup\t2026-09-05T21:23:46Z"]
    rows += [f"CFP+ 6911 • Hoa Kỳ • việc {i}\t2026-09-05T1{i % 10}:00:00Z" for i in range(11)]
    tsv = tmp_path / "wo.tsv"
    tsv.write_text("id\tdau_moi\ttiep_nhan_utc\n" + "".join(f"W{i}\t{r}\n" for i, r in enumerate(rows)),
                   encoding="utf-8")
    before = tsv.read_bytes()
    tom = wo.main(tsv, tmp_path / "ra", now=datetime(2026, 12, 21, tzinfo=timezone.utc))
    xt = tom["xu_ly_tong_the"]
    r = {x["id"]: x for x in json.loads((tmp_path / "ra" / "phan_tich.json").read_text())["work_order"]}
    assert r["W0"]["loc_nhom_a"]["hop_le"] and not r["W1"]["loc_nhom_a"]["hop_le"]
    assert r["W1"]["loc_nhom_a"]["ly_do"][0].startswith("trung: cùng đầu mối với W0")
    assert r["W2"]["loc_nhom_a"]["ly_do"][0].startswith("vuot_quyen")
    assert r["W3"]["loc_nhom_a"]["ly_do"][0].startswith("vuot_quyen")
    assert any(x.startswith("vi_pham_58") for x in r["W4"]["loc_nhom_a"]["ly_do"])
    assert xt["nhom_a"]["hop_le"] + xt["nhom_a"]["loai_khoi_hang_doi"] == xt["nhom_a"]["tong"]
    assert all(len(lo["work_order"]) <= 10 for lo in xt["nhom_a"]["lo_trinh_duyet"])
    assert sum(len(lo["work_order"]) for lo in xt["nhom_a"]["lo_trinh_duyet"]) == xt["nhom_a"]["hop_le"]
    ung = r["W5"]["doi_chieu_nhom_b"]["ung_vien_du_phong"]["8778"]
    assert ung and all(h[0] == "8" for h in ung)
    assert r["W6"]["doi_chieu_nhom_d"]["ung_vien_chu_nha"] == []
    assert all(x["trang_thai"].startswith("REVIEW_REQUIRED") and x["nguoi_nhan"] is None for x in r.values())
    assert xt["lich_su_giu_nguyen"] and xt["khong_dong_lenh"] and xt["khong_tu_ack"] and xt["khong_cap_id"]
    assert tsv.read_bytes() == before


def test_group_a_four_way_check_gives_reasons_and_puts_clean_orders_first(tmp_path):
    """HG 21/12/2026 01:40Z mục 5: ưu tiên lệnh nhóm A không cảnh báo và không trùng; mỗi lệnh có lý do cho payload,
    quyền, năng lực, trùng. Payload chưa đọc được thì nói rõ, không giả là đã đối chiếu."""
    rows = ["HUB 69 / CMP / 8778\t2026-11-29T13:06:15Z", "HUB 69 / CMP / 8778\t2026-11-29T13:36:44Z",
            "ChatGPT 691181\t2026-09-06T10:00:00Z",
            "CFP+ 6911 • Hoa Kỳ • AI Child slot preprovision batch\t2026-09-05T15:06:29Z"]
    rows += [f"CFP+ 6911 • Hoa Kỳ • việc {i}\t2026-09-05T1{i % 10}:00:00Z" for i in range(11)]
    tsv = tmp_path / "wo.tsv"
    tsv.write_text("id\tdau_moi\ttiep_nhan_utc\n" + "".join(f"W{i}\t{r}\n" for i, r in enumerate(rows)),
                   encoding="utf-8")
    before = tsv.read_bytes()
    tom = wo.main(tsv, tmp_path / "ra", now=datetime(2026, 12, 21, tzinfo=timezone.utc))
    a = tom["xu_ly_tong_the"]["nhom_a"]
    r = {x["id"]: x for x in json.loads((tmp_path / "ra" / "phan_tich.json").read_text())["work_order"]}
    b = {k: v["doi_chieu_bon_mat"] for k, v in r.items() if v["nhom"] == "A_co_id_chu_nha"}
    assert len(b) == a["tong"] and a["uu_tien_34"] == 12 and a["payload_da_doi_chieu"] == 0
    assert all(v["payload"].startswith("chưa đối chiếu được") for v in b.values())
    assert all(v["quyen"] and v["nang_luc"] and v["trung"] and v["ket_luan"] for v in b.values())
    assert not b["W0"]["uu_tien_34"] and "đại diện" in b["W0"]["trung"] and "ứng viên" in b["W0"]["ket_luan"]
    assert b["W1"]["ket_luan"].startswith("loại khỏi hàng đợi") and not b["W3"]["uu_tien_34"]
    assert any("ChatGPT" in q for q in b["W2"]["quyen"]) and "khớp" in b["W2"]["nang_luc"][0]
    lo = a["lo_trinh_duyet"]
    assert [x["uu_tien_34"] for x in lo] == [True, True, False] and len(lo[0]["work_order"]) == 10
    assert lo[-1]["work_order"] == ["W0"] and sum(len(x["work_order"]) for x in lo) == a["hop_le"]
    rows_csv = (tmp_path / "ra" / "phan_tich.csv").read_text(encoding="utf-8").splitlines()
    assert rows_csv[0].endswith("uu_tien_34,quyen,nang_luc_ly_do,trung,payload,ket_luan")
    assert all(x["trang_thai"].startswith("REVIEW_REQUIRED") and x["nguoi_nhan"] is None for x in r.values())
    assert tsv.read_bytes() == before
