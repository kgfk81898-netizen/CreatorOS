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


def test_account_registration_and_login(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "public_signup_enabled", True)
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    import asyncio
    from creatoros.db import init_db
    asyncio.run(init_db())
    client = TestClient(app, base_url="https://testserver")
    registered = client.post("/auth/register", json={"email": "film@example.com", "password": "correct-horse-battery-staple"})
    assert registered.status_code == 201
    assert registered.json()["user"]["email"] == "film@example.com"
    assert "httponly" in registered.headers["set-cookie"].lower()
    assert client.get("/projects").status_code == 200
    client.delete("/auth/session")
    assert client.get("/projects").status_code == 401
    logged_in = client.post("/auth/login", json={"email": "film@example.com", "password": "correct-horse-battery-staple"})
    assert logged_in.status_code == 200
    assert client.get("/projects").status_code == 200


def test_public_registration_is_closed_by_default(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "public_signup_enabled", False)
    client = TestClient(app, base_url="https://testserver")
    response = client.post("/auth/register", json={"email": "closed@example.com", "password": "correct-horse-battery-staple"})
    assert response.status_code == 403


def test_regular_user_cannot_call_owner_only_ai_or_provider_routes(monkeypatch):
    import asyncio
    from uuid import uuid4
    from creatoros.db import init_db

    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "public_signup_enabled", True)
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    asyncio.run(init_db())
    client = TestClient(app, base_url="https://testserver")
    email = f"security-{uuid4().hex}@example.com"
    registered = client.post("/auth/register", json={
        "email": email, "password": "correct-horse-battery-staple"
    })
    assert registered.status_code == 201

    assert client.get("/integrations").status_code == 200
    assert client.get("/ai/models").status_code == 403
    assert client.get("/ai/models/health").status_code == 403
    assert client.post("/research/search", json={"query": "cinema tools"}).status_code == 403
    assert client.post("/integrations/meshy/text-to-3d", json={"prompt": "test"}).status_code == 403


def test_regular_user_cannot_call_provider_status_or_history_routes(monkeypatch):
    import asyncio
    from uuid import uuid4
    from creatoros.db import init_db

    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "public_signup_enabled", True)
    monkeypatch.setattr(settings, "api_key", "test-secret-key-that-is-long-enough-123456")
    asyncio.run(init_db())
    client = TestClient(app, base_url="https://testserver")
    registered = client.post("/auth/register", json={
        "email": f"provider-{uuid4().hex}@example.com",
        "password": "correct-horse-battery-staple",
    })
    assert registered.status_code == 201
    assert client.get("/integrations").status_code == 200
    assert client.get("/integrations/meshy/tasks/arbitrary-task").status_code == 403
    assert client.get("/integrations/comfyui/queue").status_code == 403
    assert client.get("/integrations/comfy-router/models").status_code == 403
