"""Đóng mọi engine sau mỗi test: role trên Supabase/#193 có CONNECTION LIMIT 20.

Engine vẫn dùng lại được sau dispose (tự mở kết nối mới), nên fixture dùng chung không bị ảnh hưởng.
"""
import pytest

from services.forum import app as forum_app

_created: list = []
_orig_init = forum_app.Stores.__init__


def _tracking_init(self, *a, **kw):
    _orig_init(self, *a, **kw)
    _created.append(self)


forum_app.Stores.__init__ = _tracking_init


@pytest.fixture(autouse=True)
def _dispose_engines():
    yield
    for st in _created:
        st.dispose()


@pytest.fixture()
def worker_env(tmp_path):
    import os
    from sqlalchemy import create_engine
    from services.forum import worker as W

    url, admin = os.environ.get("CFP_WORKER_TEST_DB"), os.environ.get("CFP_FORUM_TEST_ADMIN_DB")
    if url and admin:
        eng = W.engine_for(url)
        adm = create_engine(admin)
        with adm.begin() as c:  # dọn dữ liệu test (người vận hành), giữ schema/quyền
            c.exec_driver_sql("truncate cfp_worker.jobs, cfp_worker.logs, cfp_worker.heartbeats restart identity")
            c.exec_driver_sql("update cfp_worker.control set value = 'false' where key = 'paused'")
        yield {"eng": eng, "admin": admin, "pg": True}
        eng.dispose(); adm.dispose()
    else:
        u = f"sqlite:///{tmp_path / 'w.db'}"
        yield {"eng": W.engine_for(u), "admin": u, "pg": False}
