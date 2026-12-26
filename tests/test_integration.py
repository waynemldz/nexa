import json
from datetime import timedelta

import httpx
import pytest

from app import integration
from app.settings import get_settings

SECRET = "integration-secret-1"


@pytest.fixture
def platform(env):
    env.setenv("INTEGRATION_WEBHOOK_URL", "https://platform.example/nexa")
    env.setenv("INTEGRATION_SECRET", SECRET)
    # The tests deliver by hand instead of racing the background thread.
    env.setattr(integration, "delivery_loop", lambda stop: None)

    class Platform:
        status, received = 200, []

        def take(self):
            integration.deliver_pending()
            events, self.received = self.received, []
            return events

    fake = Platform()

    def post(url, content, headers, **_):
        assert headers["X-Nexa-Signature"] == integration.sign(SECRET, headers["X-Nexa-Timestamp"], content)
        if fake.status == "down":
            raise httpx.ConnectError("down")
        if fake.status == 200:
            fake.received.append(json.loads(content))
        return httpx.Response(fake.status, request=httpx.Request("POST", url))

    env.setattr(integration.httpx, "post", post)
    return fake


def ask_for_the_team(chat):
    chat.send("atendente")
    chat.send("a esteira não liga")


def types(events):
    return [event["type"] for event in events]


def test_a_conversation_handled_entirely_on_another_platform(platform, chat, admin):
    chat.send("oi")
    chat.send("quero falar com alguém")
    assert platform.take() == []
    chat.send("é sobre um pagamento")
    (started,) = platform.take()
    assert started["type"] == "handoff.started"
    assert started["data"]["ticket"] == {"id": 1, "description": "é sobre um pagamento"}
    assert started["data"]["history"][-2]["text"] == "é sobre um pagamento"
    contact = started["data"]["contact"]["id"]

    chat.send("quanto custa?")
    (message,) = platform.take()
    assert message["type"] == "message.received" and message["data"]["bot_replied"] is True

    admin.post(f"contacts/{contact}/messages", {"text": "Oi! Pode falar."})
    assert chat.read() == "Oi! Pode falar."
    assert chat.send("é a mensalidade") == ""
    (message,) = platform.take()
    assert (message["data"]["text"], message["data"]["bot_replied"]) == ("é a mensalidade", False)
    admin.post(f"contacts/{contact}/return-to-bot")
    assert "assistente virtual voltou" in chat.read()
    assert platform.take() == []


def test_the_customer_leaves_the_handoff(platform, chat, admin):
    ask_for_the_team(chat)
    admin.post("contacts/1/messages", {"text": "Oi!"})
    chat.send("menu")
    assert types(platform.take()) == ["handoff.started", "handoff.ended"]


def test_tickets_bookings_and_deletion(platform, chat):
    chat.send("agendar sexta às 14h")
    chat.send("Ana")
    chat.send("sim")
    chat.send("remarcar")
    chat.tap("05/03 14:00")
    chat.tap("Remarcar")
    chat.send("sexta às 15h")
    chat.send("sim")
    booked, canceled, again = platform.take()
    assert booked["data"]["appointment"]["starts_at"] == "2027-03-05T14:00:00-03:00"
    assert canceled["type"] == "appointment.canceled"
    assert canceled["data"]["appointment"]["id"] == booked["data"]["appointment"]["id"]
    assert again["type"] == "appointment.booked"

    chat.send("a esteira está com defeito e parou")
    chat.send("apagar meus dados")
    chat.tap("Apagar tudo")
    # What was not delivered yet is erased too.
    assert types(platform.take()) == ["contact.deleted"]


def test_events_wait_for_the_platform_and_keep_their_order(platform, chat):
    platform.status = "down"
    ask_for_the_team(chat)
    chat.send("quanto custa?")
    assert platform.take() == []
    platform.status = 503
    assert platform.take() == []
    platform.status = 200
    assert types(platform.take()) == ["handoff.started", "message.received"]


def test_a_refused_event_does_not_block_the_next_ones(platform, chat):
    ask_for_the_team(chat)
    platform.status = 422
    platform.take()
    platform.status = 200
    chat.send("quanto custa?")
    assert types(platform.take()) == ["message.received"]


def test_gives_up_after_a_day(platform, chat, clock, env):
    env.setattr(integration, "utcnow", lambda: clock.now)
    platform.status = "down"
    ask_for_the_team(chat)
    clock.now += timedelta(hours=25)
    platform.take()
    platform.status = 200
    assert platform.take() == []


def test_nothing_is_stored_without_an_integration(chat, client):
    from sqlalchemy import func, select

    from app.db import Event, new_session

    chat.send("atendente")
    with new_session() as db:
        assert db.scalar(select(func.count()).select_from(Event)) == 0


def cloud(env):
    for name, value in (
        ("ACCESS_TOKEN", "t"),
        ("PHONE_NUMBER_ID", "5"),
        ("APP_SECRET", "s"),
        ("VERIFY_TOKEN", "v"),
    ):
        env.setenv(f"WHATSAPP_{name}", value)


def test_whatsapp_needs_someone_to_receive_the_handoff(env):
    cloud(env)
    with pytest.raises(RuntimeError, match="PANEL_ENABLED"):
        get_settings()


def test_panel_is_off_with_an_integration_and_the_api_still_works(env, platform, client, admin):
    settings = get_settings()
    settings.simulator_enabled = False
    assert settings.panel_on is False
    assert client.get("/panel").status_code == 404
    assert admin.get("overview").status_code == 200
    settings.panel_enabled = True
    assert client.get("/panel").status_code == 200


def test_integration_needs_a_secret(env):
    env.setenv("INTEGRATION_WEBHOOK_URL", "https://platform.example/nexa")
    with pytest.raises(RuntimeError, match="INTEGRATION_SECRET"):
        get_settings()
