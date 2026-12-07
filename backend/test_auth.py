import pytest
from fastapi.testclient import TestClient

import database
from main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "auth_test.db")
    database.create_database()

    with TestClient(app) as test_client:
        yield test_client


def test_default_admin_login_and_me_and_logout(client):
    res = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200
    data = res.json()
    assert data["token"]
    assert data["user"]["username"] == "admin"
    assert data["user"]["role"] == "admin"

    headers = {"Authorization": f"Bearer {data['token']}"}
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "admin"

    logout = client.post("/auth/logout", headers=headers)
    assert logout.status_code == 200

    me_after = client.get("/auth/me", headers=headers)
    assert me_after.status_code == 401


def test_register_duplicate_and_bad_password(client):
    res = client.post("/auth/register", json={"username": "alice", "password": "password123"})
    assert res.status_code == 201
    assert res.json()["user"]["username"] == "alice"

    dup = client.post("/auth/register", json={"username": "ALICE", "password": "password123"})
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "USERNAME_TAKEN"

    bad = client.post("/auth/login", json={"username": "alice", "password": "wrong"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_browser_sessions_endpoint_requires_auth(client):
    unauth = client.get("/sessions", headers={"Origin": "http://localhost:5173"})
    assert unauth.status_code == 401

    login = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    token = login.json()["token"]

    authed = client.get(
        "/sessions",
        headers={"Origin": "http://localhost:5173", "Authorization": f"Bearer {token}"},
    )
    assert authed.status_code == 200
    assert authed.json() == {"items": []}
