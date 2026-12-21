import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import register as reg  # noqa: E402
from app import security  # noqa: E402
from app.db import connect, init_db, tx  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security import hash_password  # noqa: E402

PASSWORD = "test-password-1"
security.N = 16  # a quick hash: the tests sign in hundreds of times
HASH = hash_password(PASSWORD)
SAMPLES = ROOT / "samples"


def seed_users(path):
    conn = connect(path)
    with tx(conn):
        conn.executemany("INSERT INTO users (username, full_name, role, password_hash) VALUES (?,?,?,?)", [
            ("admin", "Anna Beispiel", "admin", HASH), ("ben", "Ben Muster", "pm", HASH),
            ("clara", "Clara Probe", "pm", HASH), ("david", "David Beispiel", "pm", HASH)])
        conn.execute("UPDATE settings SET value = 'rules' WHERE key = 'engine'")
        conn.execute("UPDATE settings SET value = 'http://127.0.0.1:9' WHERE key = 'ollama_url'")
    return conn


@pytest.fixture
def conn(tmp_path):
    """A fresh database with one admin and three project managers."""
    init_db(tmp_path / "register.db")
    c = seed_users(tmp_path / "register.db")
    yield c
    c.close()


@pytest.fixture
def users(conn):
    return {u["username"]: u for u in conn.execute("SELECT * FROM users")}


def project_data(**changes):
    return {"title": "Testprojekt", "client": "Beispiel GmbH", "area_code": "02", "contract": "48.500,00",
            "start_date": "2027-03-01", "end_date": "2028-02-29", "status": "active", "payment_days": "30"} | changes


@pytest.fixture
def make(conn, users):
    """Create a project as a given user."""
    def _make(who="ben", **changes):
        with tx(conn):
            user = users[who]
            return reg.create_project(conn, user, reg.clean_project(
                conn, user, {"pm_id": user["id"]} | project_data(**changes)))
    return _make


class Browser:
    """A signed-in browser that sends the form token like the real pages do."""

    def __init__(self, app, username=None):
        self.http = TestClient(app, follow_redirects=False)
        self.token = self._token("/login")
        if username:
            reply = self.post("/login", username=username, password=PASSWORD)
            assert reply.status_code == 303
            self.token = self._token("/password")

    def _token(self, url):
        return re.search(r'name="csrf" value="([^"]+)"', self.http.get(url).text)[1]

    def get(self, url):
        return self.http.get(url)

    def post(self, url, files=None, **data):
        return self.http.post(url, data={"csrf": self.token} | data, files=files)


@pytest.fixture
def site(tmp_path):
    """The whole web app on an empty register: site('ben') returns Ben's browser."""
    app = create_app(tmp_path / "site")
    c = seed_users(app.state.db_path)

    def open_as(username=None):
        return Browser(app, username)
    open_as.app, open_as.conn = app, c
    yield open_as
    c.close()
