from fastapi.testclient import TestClient

from creatoros.config import settings
from creatoros.main import app


def test_health_remains_public_in_production(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200


def test_private_api_rejects_missing_and_invalid_keys_in_production(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    client = TestClient(app)
    assert client.get("/agents").status_code == 401
    assert client.get("/agents", headers={"X-CreatorOS-Key": "wrong"}).status_code == 401


def test_private_api_accepts_valid_owner_key_in_production(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    client = TestClient(app)
    response = client.get(
        "/agents",
        headers={"X-CreatorOS-Key": "test-secret-key-that-is-long-enough-123456"},
    )
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_studio_unlock_and_research_handlers_are_registered_outside_project_submit():
    from pathlib import Path

    html = Path(__file__).resolve().parents[1].joinpath("static", "index.html").read_text(encoding="utf-8")
    research = html.index("document.getElementById('researchForm').addEventListener")
    create = html.index("document.getElementById('createForm').addEventListener")
    assert research < create
    assert "state.adminKey=key;" not in html
    assert "auth/register" in html
    assert "مفتاح إدارة CreatorOS" not in html


def test_browser_session_login_and_logout(monkeypatch):
    monkeypatch.setattr(settings, 'environment', 'production')
    monkeypatch.setattr(settings, 'api_key', 'test-secret-key-that-is-long-enough-123456')
    monkeypatch.setattr(settings, 'owner_email', 'owner@example.com')
    with TestClient(app, base_url='https://testserver') as client:
        login = client.post('/auth/session', json={'api_key': 'test-secret-key-that-is-long-enough-123456'})
        assert login.status_code == 200
        assert 'httponly' in login.headers['set-cookie'].lower()
        assert 'secure' in login.headers['set-cookie'].lower()
        assert client.get('/agents').status_code == 200
        assert client.delete('/auth/session').status_code == 200
        assert client.get('/agents').status_code == 401



def test_account_registration_login_and_owner_scoping(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    monkeypatch.setattr(settings, "owner_email", "owner@example.com")
    with TestClient(app, base_url="https://testserver") as client:
        registered = client.post("/auth/register", json={
            "email": "new-user@example.com", "password": "correct-horse-battery-2027"
        })
        assert registered.status_code == 201
        assert registered.json()["user"]["role"] == "user"
        assert client.get("/auth/me").json()["email"] == "new-user@example.com"
        created = client.post("/projects", json={"title": "Private project"}, headers={"origin": "https://testserver"})
        assert created.status_code == 201
        assert len(client.get("/projects").json()) >= 1
        client.delete("/auth/session")
        login = client.post("/auth/login", json={
            "email": "new-user@example.com", "password": "correct-horse-battery-2027"
        })
        assert login.status_code == 200
        assert client.get("/auth/me").json()["role"] == "user"
        assert client.post("/auth/login", json={
            "email": "new-user@example.com", "password": "wrong-password-123"
        }).status_code == 401
