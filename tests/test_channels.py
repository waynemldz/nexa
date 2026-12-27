import hashlib
import hmac
import json
from datetime import timedelta

import httpx
import pytest

from app.channels import whatsapp

SECRET = "app-secret"


@pytest.fixture
def meta(env):
    env.setenv("WHATSAPP_ACCESS_TOKEN", "token")
    env.setenv("WHATSAPP_PHONE_NUMBER_ID", "555")
    env.setenv("WHATSAPP_APP_SECRET", SECRET)
    env.setenv("WHATSAPP_VERIFY_TOKEN", "verify")
    env.setenv("PANEL_ENABLED", "true")
    env.setenv("NOTIFY_WHATSAPP", "5511900000000")
    sent = []

    def post(url, json, **_):
        sent.append(json)
        return httpx.Response(200, json={"messages": [{"id": f"out-{len(sent)}"}]}, request=httpx.Request("POST", url))

    env.setattr(whatsapp.httpx, "post", post)
    return sent


def deliver(client, message=None, secret=SECRET, number="555", contact=None, **value):
    value |= {"metadata": {"phone_number_id": number}}
    if message:
        value |= {"messages": [message], "contacts": [contact or {"wa_id": "5511999", "profile": {"name": "Ana Lima"}}]}
    body = json.dumps({"entry": [{"changes": [{"value": value}]}]}).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/webhook", content=body, headers={"X-Hub-Signature-256": signature}).status_code


def text(body, message_id="in-1"):
    return {"from": "5511999", "id": message_id, "type": "text", "text": {"body": body}}


def test_verification(meta, client):
    query = {"hub.mode": "subscribe", "hub.verify_token": "verify", "hub.challenge": "42"}
    assert client.get("/webhook", params=query).text == "42"
    assert client.get("/webhook", params=query | {"hub.verify_token": "no"}).status_code == 403


def test_signature_is_required(meta, client):
    assert deliver(client, text("oi"), secret="wrong") == 403
    assert client.post("/webhook", content=b"{}").status_code == 403
    assert (
        client.post("/webhook", content=b"{}", headers={"X-Hub-Signature-256": "sha256=é".encode()}).status_code == 403
    )
    assert meta == []


def test_menu_is_sent_with_buttons_and_repeats_are_ignored(meta, client):
    assert deliver(client, text("oi")) == 200
    assert deliver(client, text("oi")) == 200
    assert len(meta) == 1
    assert meta[0]["to"] == "5511999" and meta[0]["interactive"]["type"] == "button"
    assert "Olá, Ana!" in meta[0]["interactive"]["body"]["text"]


def test_buttons_and_team_notification(meta, client):
    reply = {"type": "list_reply", "list_reply": {"id": "human", "title": "Falar com atendente"}}
    deliver(client, {"from": "5511999", "id": "in-2", "type": "interactive", "interactive": reply})
    assert "Conte em uma mensagem" in meta[0]["text"]["body"]
    deliver(client, text("A esteira não liga", "in-3"))
    assert "Protocolo #1" in meta[1]["interactive"]["body"]["text"]
    assert meta[2]["to"] == "5511900000000"
    assert "Ana Lima" in meta[2]["text"]["body"] and "A esteira não liga" in meta[2]["text"]["body"]


def test_customer_who_hides_the_phone_number(meta, client, admin):
    contact = {"user_id": "BR.123", "profile": {"name": "Ana"}}
    message = {"from_user_id": "BR.123", "id": "in-3", "type": "text", "text": {"body": "oi"}}
    deliver(client, message, contact=contact)
    assert meta[0]["recipient"] == "BR.123" and "to" not in meta[0]
    # The number appears later: same conversation, not a new customer.
    deliver(client, text("oi", "in-4") | {"from_user_id": "BR.123"})
    assert meta[1]["to"] == "5511999"
    assert len(admin.get("overview").json()["contacts"]) == 1


def test_media_other_numbers_and_reactions(meta, client):
    deliver(client, {"from": "5511999", "id": "in-5", "type": "audio", "audio": {"id": "1"}})
    assert "só entendo mensagens de texto" in meta[0]["interactive"]["body"]["text"]
    deliver(client, {"from": "5511999", "id": "in-6", "type": "reaction", "reaction": {"emoji": "👍"}})
    deliver(client, text("oi", "in-7"), number="999")
    assert len(meta) == 1


def test_test_number_that_only_allows_the_ninth_digit(meta, client, admin, env):
    tried = []

    def post(url, json, **_):
        tried.append(json["to"])
        request = httpx.Request("POST", url)
        if json["to"] != "5511987654321":
            return httpx.Response(400, json={"error": {"code": 131030}}, request=request)
        return httpx.Response(200, json={"messages": [{"id": "out-9"}]}, request=request)

    env.setattr(whatsapp.httpx, "post", post)
    deliver(client, text("oi") | {"from": "551187654321"})
    assert tried == ["551187654321", "5511987654321"]
    assert admin.get("contacts/1").json()["messages"][-1]["status"] == "sent"
    # Someone really not on the list is tried once more at most.
    deliver(client, text("oi", "in-2") | {"from": "551187654322"})
    assert tried[2:] == ["551187654322", "5511987654322"]


def test_only_old_brazilian_mobile_numbers_get_the_ninth_digit():
    assert whatsapp.with_ninth_digit("551187654321") == "5511987654321"
    for other in ("5511987654321", "551132654321", "351912345678", "14155550100", "BR.123"):
        assert whatsapp.with_ninth_digit(other) is None


def test_failed_delivery_shows_in_the_panel(meta, client, admin, caplog):
    deliver(client, text("oi"))
    error = {"code": 131031, "title": "Business Account locked"}
    deliver(client, statuses=[{"id": "out-1", "status": "failed", "recipient_id": "5511999", "errors": [error]}])
    assert "code 131031" in caplog.text and "5511999" not in caplog.text
    deliver(client, statuses=[{"id": "out-1", "status": "failed"}])
    assert "code unknown" in caplog.text
    assert admin.get("contacts/1").json()["messages"][-1]["status"] == "failed"


def test_24_hour_window(meta, client, admin, clock):
    deliver(client, text("atendente"))
    clock.now += timedelta(hours=25)
    response = admin.post("contacts/1/messages", {"text": "oi"})
    assert (response.status_code, response.json()["detail"]) == (409, "window_closed")


def test_message_limits_match_meta():
    many = [{"id": str(index), "title": "x" * 40, "description": "y" * 90} for index in range(12)]
    listing = whatsapp.build_body("55", "text", many, "Ver opções")["interactive"]
    rows = listing["action"]["sections"][0]["rows"]
    assert len(rows) == 10 and len(rows[0]["title"]) == 24 and len(rows[0]["description"]) == 72
    assert whatsapp.build_body("55", "t" * 1025, many[:2], "Ver")["interactive"]["type"] == "list"


def test_every_option_title_fits_meta_limits():
    from app.messages import TEXTS

    for texts in TEXTS.values():
        titles = [value.replace("{weekday}", "Wednesday") for key, value in texts.items() if key.startswith("opt_")]
        assert all(len(title) <= 20 for title in titles), titles
        assert all(len(value) <= 72 for key, value in texts.items() if key.startswith("about_"))
    assert TEXTS["pt"].keys() == TEXTS["en"].keys()


def test_connector(env, client):
    assert client.post("/connector/outbox").status_code == 404
    from app.settings import SecretStr, get_settings

    get_settings().connector_token = SecretStr("c" * 20)
    assert client.post("/connector/outbox").status_code == 401
    headers = {"Authorization": "Bearer " + "c" * 20}
    body = {"id": "1", "address": "5511@c.us", "text": "oi", "name": "Ana"}
    assert client.post("/connector/messages", json=body, headers=headers).status_code == 200
    outbox = client.post("/connector/outbox", headers=headers).json()
    assert outbox[0]["address"] == "5511@c.us" and "*1.* Serviços e preços" in outbox[0]["text"]
    assert client.post("/connector/outbox", headers=headers).json() == []
    assert client.post(f"/connector/outbox/{outbox[0]['id']}/failed", headers=headers).status_code == 200
