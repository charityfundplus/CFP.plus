"""Ứng dụng ngoài tài chính — ưu tiên Y tế, Giáo dục, Đào tạo, Cộng Đồng, Bảo vệ Sự Sống, Không Gian.

Ánh xạ Chương là ĐỀ XUẤT theo cấu trúc 10 Chương HUB 69 hiện hành; không cấp ID mới, chờ Human Governance.
"""

from . import community_queue, education_irt, health_seir, life_cusum, space_orbit

REGISTRY = {
    "health_seir": health_seir,
    "education_irt": education_irt,
    "community_queue": community_queue,
    "life_cusum": life_cusum,
    "space_orbit": space_orbit,
}

TITLES = {
    "health_seir": "Y tế • Dịch tễ SEIR có tiêm chủng",
    "education_irt": "Giáo dục • Đào tạo • IRT 2PL (hiệu chuẩn MML-EM, chấm EAP)",
    "community_queue": "Cộng Đồng Chi Hội • Quy hoạch điểm phục vụ M/M/c (Erlang C)",
    "life_cusum": "Bảo vệ Sự Sống • Cảnh báo sớm CUSUM Poisson",
    "space_orbit": "Không Gian • Quỹ đạo hai vật + sàng lọc tiếp cận gần",
}

PROPOSED_CHAPTER = {
    "health_seir": "1 Sự Sống",
    "life_cusum": "1 Sự Sống",
    "education_irt": "2 Con Người",
    "community_queue": "5 Cộng Đồng Chi Hội",
    "space_orbit": "0 Không Gian",
}
