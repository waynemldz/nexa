"""Secrets and deployment options. Everything about the business lives in config/business.yaml."""

import logging
import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    data_dir: Path = ROOT / "data"
    business_file: Path = ROOT / "config" / "business.yaml"
    knowledge_dir: Path = ROOT / "config" / "knowledge"
    database_url: str = ""
    admin_token: SecretStr = SecretStr("")

    # Official WhatsApp Cloud API
    whatsapp_access_token: SecretStr = SecretStr("")
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: SecretStr = SecretStr("")
    whatsapp_verify_token: SecretStr = SecretStr("")
    graph_api_version: str = "v26.0"

    # Unofficial QR code connector. Off while the token is empty.
    connector_token: SecretStr = SecretStr("")

    # None means "on until a real WhatsApp channel is configured".
    simulator_enabled: bool | None = None

    # The built-in team panel. None means "only while the simulator is on".
    panel_enabled: bool | None = None

    # Another platform that receives the events and answers through /api.
    integration_webhook_url: str = ""
    integration_secret: SecretStr = SecretStr("")

    ai_provider: str = Field(default="none", pattern="^(none|gemini|openai)$")
    ai_api_key: SecretStr = SecretStr("")
    ai_model: str = ""
    ai_base_url: str = ""
    ai_daily_limit_per_user: int = Field(default=40, ge=0)
    ai_daily_limit_total: int = Field(default=1000, ge=0)

    messages_per_minute: int = Field(default=20, ge=1)

    notify_whatsapp: str = ""
    notify_webhook_url: str = ""

    @property
    def cloud_enabled(self) -> bool:
        return bool(self.whatsapp_access_token.get_secret_value() and self.whatsapp_phone_number_id)

    @property
    def connector_enabled(self) -> bool:
        return bool(self.connector_token.get_secret_value())

    @property
    def simulator_on(self) -> bool:
        if self.simulator_enabled is None:
            return not (self.cloud_enabled or self.connector_enabled)
        return self.simulator_enabled

    @property
    def panel_on(self) -> bool:
        return self.simulator_on if self.panel_enabled is None else self.panel_enabled

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'nexa.db').as_posix()}"

    def validate_security(self) -> None:
        """Refuse to start in a state that would accept forged WhatsApp messages."""
        if self.cloud_enabled and not (
            self.whatsapp_app_secret.get_secret_value() and self.whatsapp_verify_token.get_secret_value()
        ):
            raise RuntimeError(
                "WHATSAPP_APP_SECRET and WHATSAPP_VERIFY_TOKEN are required with the WhatsApp Cloud API: "
                "without them anyone could send fake messages to the webhook."
            )
        if self.integration_webhook_url and not self.integration_secret.get_secret_value():
            raise RuntimeError(
                "INTEGRATION_SECRET is required with INTEGRATION_WEBHOOK_URL: "
                "your platform uses it to check that an event really came from Nexa."
            )
        if (self.cloud_enabled or self.connector_enabled) and not (self.panel_on or self.integration_webhook_url):
            raise RuntimeError(
                "Nobody would receive customers who ask for a person. "
                "Set INTEGRATION_WEBHOOK_URL to use your own platform, or PANEL_ENABLED=true to use the built-in panel."
            )
        for name in ("admin_token", "connector_token", "integration_secret"):
            value = getattr(self, name).get_secret_value()
            if value and len(value) < 16:
                raise RuntimeError(f"{name.upper()} must have at least 16 characters.")


def _load_or_create_admin_token(settings: Settings) -> str:
    path = settings.data_dir / "admin_token.txt"
    if path.exists() and (token := path.read_text(encoding="utf-8").strip()):
        return token
    token = secrets.token_urlsafe(24)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(token)
    return token


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.validate_security()
    if not settings.admin_token.get_secret_value():
        settings.admin_token = SecretStr(_load_or_create_admin_token(settings))
    return settings
