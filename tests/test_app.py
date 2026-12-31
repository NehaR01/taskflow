import pytest
from app import create_app


@pytest.fixture
def client(tmp_path):
    return create_app(str(tmp_path / "test.db")).test_client()


def test_health(client):
    assert client.get("/health").get_json() == {"status": "ok"}


def test_add_update_delete(client):
    client.post("/tasks", data={"title": "Learn Docker"})
    assert b"Learn Docker" in client.get("/").data
    client.post("/tasks/1/status", data={"status": "Done"})
    assert b"selected>Done" in client.get("/").data
    client.post("/tasks/1/delete")
    assert b"Learn Docker" not in client.get("/").data


def test_bad_input(client):
    assert client.post("/tasks", data={"title": " "}).status_code == 400
    assert client.post("/tasks/99/delete").status_code == 404


def test_metrics(client):
    client.get("/health")
    assert b"app_requests_total" in client.get("/metrics").data
