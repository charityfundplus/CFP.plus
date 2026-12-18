"""87783 (18/12): đường dẫn PostgreSQL hiển thị không bao giờ chứa mật khẩu, kể cả khi có @ trong tham số."""
import pytest

from cfpq.gw3.core import _redact

SECRET = "sieu-bi-mat"


@pytest.mark.parametrize("url,expect", [
    (f"postgresql://cfp:{SECRET}@localhost:55432/postgres?sslmode=disable", "postgresql://localhost:55432/postgres"),
    (f"postgresql://cfp:{SECRET}@db.example:5432/postgres?application_name=a@b",
     "postgresql://db.example:5432/postgres"),
    (f"postgresql+psycopg://cfp:{SECRET}@h/db?options=-c%20x%3Dy@z", "postgresql://h/db"),
    (f"postgresql://cfp:{SECRET}%40x@h:6543/db", "postgresql://h:6543/db"),
    (f"postgresql://h/db?password={SECRET}&user=cfp", "postgresql://h/db"),
    (f"postgresql://cfp:{SECRET}?q@h/db", "postgresql://h/db"),
])
def test_redact_keeps_only_host_port_db(url, expect):
    assert _redact(url) == expect


@pytest.mark.parametrize("url", [
    f"postgresql://cfp:sieu/{SECRET}@h/db",      # dấu / không mã hoá trong mật khẩu: libpq hiểu sai, phải che hết
    "postgresql://[",                           # hỏng
    f"postgresql://cfp:{SECRET}@h/db?options=-c%20x=y@z",   # libpq từ chối phân tích
    f"postgresql://{SECRET}@/db",               # không có máy chủ
])
def test_redact_hides_everything_when_unsure(url):
    out = _redact(url)
    assert SECRET not in out and "sieu" not in out and "@" not in out
