"""P20 • 6789 • Bộ giao việc xếp tầng dự phòng theo vị trí Registry, không theo chữ số đầu ID (6788 phát hiện 21/12 23:54Z).

Quyết định Human Governance 21/12/2026 05:48Z, đã ghi Registry 9397: 505 thuộc Nhóm D • V, không thuộc Chương 5;
58 đặc cách xuyên suốt 5 Nhóm • 10 Chương. Trước bản sửa, 505 bị xếp Chương 5 • Nhóm 135 và 58 cũng theo chữ số đầu.
"""
from cfpq.gw3.dispatch import Dispatcher
from cfpq.ops.orchestrator import locate
from cfpq.sbt.model import vi_tri

T = Dispatcher.tier


def test_vi_tri_theo_quyet_dinh_hg():
    assert vi_tri("505") == {"chuong": None, "nhom": "D • V", "dac_cach": False}
    assert vi_tri("58") == {"chuong": None, "nhom": None, "dac_cach": True}
    assert vi_tri("5") == {"chuong": "5", "nhom": "135", "dac_cach": False}         # ID khác giữ cách cũ
    assert vi_tri("368") == {"chuong": "3", "nhom": "135", "dac_cach": False}


def test_505_khong_phai_chuong_5_hay_nhom_135():
    assert T("505", "5") == "du_phong" and T("505", "500") == "du_phong" and T("505", "368") == "du_phong"
    assert T("5", "505") == "du_phong" and T("368", "505") == "du_phong"
    assert T("505", "505") == "chu_nha"


def test_58_dac_cach_khong_xep_theo_chu_so_dau():
    assert T("58", "5") == "du_phong" and T("58", "368") == "du_phong" and T("5", "58") == "du_phong"
    assert T("58", "58") == "chu_nha"


def test_id_khac_giu_nguyen_tang():
    assert T("368", "3") == "du_phong_chuong" and T("368", "135") == "du_phong_nhom" and T("368", "246") == "du_phong"


def test_dinh_vi_ops_theo_registry():
    assert locate("505")["group"] == "D • V" and locate("505")["chapter"] is None
    assert locate("58")["dac_cach"] is True and locate("58")["chapter"] is None
    assert locate("368") == {"id": "368", "chapter": "3", "chapter_name": "Ba Quỹ", "group": "135"}
