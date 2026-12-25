import pytest
from fastapi.routing import APIRoute

from app.business import Business
from app.settings import get_settings
from tests.conftest import ADMIN


def test_every_api_route_needs_the_password(client):
    from app.routes import router

    routes = [route for route in router.routes if isinstance(route, APIRoute) and route.path.startswith("/api/")]
    assert len(routes) >= 6
    for route in routes:
        path = route.path
        for name in ("contact_id", "ticket_id", "appointment_id"):
            path = path.replace(f"{{{name}}}", "1")
        for headers in ({}, {"Authorization": "Bearer "}, {"Authorization": "Bearer wrong"}):
            service_status = client.request(next(iter(route.methods)), path, headers=headers, json={}).status_code
            assert service_status in (401, 429), path


def test_password_guessing_is_slowed_but_the_owner_is_not_locked_out(client):
    codes = [client.get("/api/overview", headers={"Authorization": f"Bearer {n}"}).status_code for n in range(12)]
    assert codes[0] == 401 and codes[-1] == 429
    assert client.get("/api/overview", headers={"Authorization": f"Bearer {ADMIN}"}).status_code == 200


def test_simulator_is_closed_when_whatsapp_is_on(env, client):
    env.setattr(type(get_settings()), "cloud_enabled", property(lambda self: True))
    assert client.get("/simulator").status_code == 404
    assert client.get("/simulator/messages", params={"user": "a" * 32}).status_code == 404


def test_cloud_api_without_app_secret_does_not_start(env):
    env.setenv("WHATSAPP_ACCESS_TOKEN", "token")
    env.setenv("WHATSAPP_PHONE_NUMBER_ID", "555")
    with pytest.raises(RuntimeError, match="WHATSAPP_APP_SECRET"):
        get_settings()


def test_short_password_does_not_start(env):
    env.setenv("ADMIN_TOKEN", "admin")
    with pytest.raises(RuntimeError, match="ADMIN_TOKEN"):
        get_settings()


def test_password_is_created_once(env, tmp_path):
    env.setenv("ADMIN_TOKEN", "")
    first = get_settings().admin_token.get_secret_value()
    get_settings.cache_clear()
    assert len(first) >= 24 and get_settings().admin_token.get_secret_value() == first
    assert first not in repr(get_settings())


def test_large_bodies_and_headers(client):
    assert client.post("/webhook", content=b"x" * 1_000_001).status_code == 413
    response = client.get("/panel")
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert client.get("/openapi.json").status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"hours": {"mon": ["18:00-08:00"]}},
        {"hours": {"mon": ["08:00-12:00", "11:00-13:00"]}},
        {"hours": {"monday": ["08:00-12:00"]}},
        {"hours": {}},
        {"timezone": "Brasil"},
        {"plnas": []},
    ],
)
def test_mistakes_in_the_business_file_are_reported(change):
    valid = {"company": "A", "assistant_name": "B", "hours": {"mon": ["08:00-12:00"]}}
    Business.model_validate(valid)
    with pytest.raises(ValueError):
        Business.model_validate(valid | change)


def test_the_shipped_business_file_is_valid():
    import yaml

    from app.settings import ROOT

    Business.model_validate(yaml.safe_load((ROOT / "config" / "business.yaml").read_text(encoding="utf-8")))
