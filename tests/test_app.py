import pytest
from app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app(str(tmp_path / "test.db"))


def post(client, url, **data):
    client.get("/login")
    with client.session_transaction() as s:
        data["csrf"] = s["csrf"]
    return client.post(url, data=data)


def register(app, name):
    client = app.test_client()
    post(client, "/login", name=name, password="secret123", action="register")
    return client


TASK = dict(title="Pay bill", notes="", category="Work", priority="High", status="To do", due="2020-01-01")


def test_health_and_metrics(app):
    client = app.test_client()
    assert client.get("/health").get_json() == {"status": "ok"}
    assert b"app_requests_total" in client.get("/metrics").data


def test_login_required_and_csrf(app):
    client = app.test_client()
    assert client.get("/").status_code == 302
    assert client.post("/login", data={}).status_code == 400


def test_add_search_edit_delete(app):
    client = register(app, "asha")
    post(client, "/tasks", **TASK)
    assert b"Pay bill" in client.get("/?q=bill&priority=High").data
    assert b"Pay bill" not in client.get("/?status=Done").data
    post(client, "/tasks/1", **{**TASK, "title": "Pay rent"})
    assert b"Pay rent" in client.get("/export").data
    post(client, "/tasks/1/delete")
    assert b"Pay rent" not in client.get("/").data


def test_users_cannot_see_each_other(app):
    post(register(app, "asha"), "/tasks", **TASK)
    other = register(app, "ravi")
    assert b"Pay bill" not in other.get("/").data
    assert post(other, "/tasks/1/delete").status_code == 404


def test_back_office_is_admin_only(app, tmp_path, monkeypatch):
    assert register(app, "asha").get("/admin").status_code == 403
    assert register(app, "admin").get("/admin").status_code == 302
    monkeypatch.setenv("ADMIN_PASSWORD", "boss-pass-1")
    boss = create_app(str(tmp_path / "test.db")).test_client()
    post(boss, "/login", name="admin", password="boss-pass-1", action="login")
    assert b"asha" in boss.get("/admin").data
