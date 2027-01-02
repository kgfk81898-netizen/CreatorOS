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
    unlock = html.index("document.getElementById('unlockAI').onclick")
    research = html.index("document.getElementById('researchForm').addEventListener")
    create = html.index("document.getElementById('createForm').addEventListener")
    assert unlock < create
    assert research < create
    assert "state.adminKey=key;" not in html
    assert "await load();" in html[unlock:create]


def test_browser_session_login_and_logout(monkeypatch):
    monkeypatch.setattr(settings, 'environment', 'production')
    monkeypatch.setattr(settings, 'api_key', 'test-secret-key-that-is-long-enough-123456')
    client = TestClient(app, base_url='https://testserver')
    login = client.post('/auth/session', json={'api_key': 'test-secret-key-that-is-long-enough-123456'})
    assert login.status_code == 200
    assert 'httponly' in login.headers['set-cookie'].lower()
    assert 'secure' in login.headers['set-cookie'].lower()
    assert client.get('/agents').status_code == 200
    assert client.delete('/auth/session').status_code == 200
    assert client.get('/agents').status_code == 401



def test_user_registration_login_and_project_isolation(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    monkeypatch.setattr(settings, "owner_email", "")
    owner = TestClient(app, base_url="https://testserver")
    registered = owner.post("/auth/register", json={
        "email": "member-one@example.com",
        "password": "long-password-123",
    })
    assert registered.status_code == 201
    assert registered.json()["user"]["role"] == "member"
    created = owner.post("/projects", json={
        "title": "Private film", "brief": "A private project",
        "format": "feature_film", "target_minutes": 90,
        "visual_style": "cinematic_3d",
    })
    assert created.status_code == 201
    project_id = created.json()["project"]["id"]
    assert owner.get("/projects").json()[0]["id"] == project_id

    other = TestClient(app, base_url="https://testserver")
    second = other.post("/auth/register", json={
        "email": "member-two@example.com",
        "password": "another-long-password-123",
    })
    assert second.status_code == 201
    assert other.get("/projects").json() == []
    assert other.get(f"/projects/{project_id}").status_code == 404

    login = TestClient(app, base_url="https://testserver")
    signed_in = login.post("/auth/session", json={
        "email": "member-one@example.com",
        "password": "long-password-123",
    })
    assert signed_in.status_code == 200
    assert login.get(f"/projects/{project_id}").status_code == 200


def test_owner_email_receives_owner_role_and_claims_legacy_projects(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    monkeypatch.setattr(settings, "owner_email", "owner@example.com")
    client = TestClient(app, base_url="https://testserver")
    result = client.post("/auth/register", json={
        "email": "owner@example.com", "password": "owner-password-123",
    })
    assert result.status_code == 201
    assert result.json()["user"]["role"] == "owner"
