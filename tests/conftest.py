from datetime import datetime
from itertools import count

import pytest
from fastapi.testclient import TestClient

from app import business, db, service, settings

ADMIN = "test-admin-token-123"
TEST_VARS = ("AI_", "WHATSAPP_", "NOTIFY_", "CONNECTOR_", "SIMULATOR_", "DATABASE_", "ADMIN_", "PANEL_", "INTEGRATION_")


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Isolated settings: never reads the developer's .env, data or business file."""
    import os

    for name in list(os.environ):
        if name.startswith(TEST_VARS):
            monkeypatch.delenv(name)
    monkeypatch.setitem(settings.Settings.model_config, "env_file", None)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    monkeypatch.setenv("KNOWLEDGE_DIR", str(tmp_path / "knowledge"))
    monkeypatch.setenv("BUSINESS_FILE", str(settings.ROOT / "tests" / "business.yaml"))

    def reset():
        for cached in (settings.get_settings, business.get_business, db.get_engine):
            cached.cache_clear()
        service.limiter = service.RateLimiter()

    reset()
    yield monkeypatch
    reset()


@pytest.fixture
def clock(env):
    """Monday, 2027-03-01, 09:00 in São Paulo."""

    class Clock:
        now = datetime(2027, 3, 1, 9, 0, tzinfo=business.ZoneInfo("America/Sao_Paulo"))

    env.setattr(business.Business, "now", lambda self: Clock.now)
    for module in ("app.db", "app.flow", "app.service", "app.booking", "app.routes"):
        env.setattr(f"{module}.utcnow", lambda: Clock.now.astimezone(db.UTC))
    return Clock


@pytest.fixture
def client(clock):
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


class Chat:
    ids = count(1)

    def __init__(self, client, user="a" * 32):
        self.client, self.user, self.after = client, user, 0

    def send(self, text="", option=None):
        body = {"user": self.user, "text": text, "option_id": option}
        assert self.client.post("/simulator/messages", json=body).status_code == 200
        return self.read()

    def read(self):
        rows = self.client.get("/simulator/messages", params={"user": self.user, "after": self.after}).json()
        self.after = rows["messages"][-1]["id"] if rows["messages"] else self.after
        self.replies = [row for row in rows["messages"] if row["author"] != "customer"]
        return "\n---\n".join(row["text"] for row in self.replies)

    def tap(self, title):
        option = next(item for item in self.replies[-1]["options"] if item["title"] == title)
        return self.send(option["title"], option["id"])

    @property
    def titles(self):
        return [item["title"] for item in self.replies[-1]["options"]]


@pytest.fixture
def chat(client):
    return Chat(client)


@pytest.fixture
def other_chat(client):
    return Chat(client, "b" * 32)


@pytest.fixture
def admin(client):
    class Admin:
        headers = {"Authorization": f"Bearer {ADMIN}"}

        def get(self, path):
            return client.get(f"/api/{path}", headers=self.headers)

        def post(self, path, body=None):
            return client.post(f"/api/{path}", headers=self.headers, json=body or {})

    return Admin()
