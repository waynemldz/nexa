"""Official WhatsApp Cloud API: signature check, webhook parsing and sending."""

import hashlib
import hmac
import logging
import re
import time
from dataclasses import dataclass

import httpx

from app.settings import Settings

logger = logging.getLogger(__name__)

NOT_IN_TEST_LIST = 131030

# Meta's limits
MAX_BUTTONS, BUTTON_TITLE, BUTTON_BODY = 3, 20, 1024
MAX_ROWS, ROW_TITLE, ROW_DESCRIPTION, LIST_BODY = 10, 24, 72, 4096


@dataclass(frozen=True)
class Incoming:
    address: str
    external_id: str
    text: str = ""
    option_id: str | None = None
    name: str = ""
    bsuid: str | None = None
    is_media: bool = False


def valid_signature(secret: str, body: bytes, header: str | None) -> bool:
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.removeprefix("sha256=").encode())


def parse_webhook(payload: dict, phone_number_id: str) -> tuple[list[Incoming], list[str]]:
    """Return the customer messages and the ids of messages that failed to be delivered."""
    messages, failed = [], []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            if (value.get("metadata") or {}).get("phone_number_id") != phone_number_id:
                continue
            names = {}
            for contact in value.get("contacts") or []:
                name = (contact.get("profile") or {}).get("name", "")
                names |= {contact.get(key): name for key in ("wa_id", "user_id") if contact.get(key)}
            for status in value.get("statuses") or []:
                if status.get("status") == "failed" and status.get("id"):
                    failed.append(status["id"])
                    codes = [error.get("code") for error in status.get("errors") or []]
                    logger.error("WhatsApp did not deliver a message: code %s", ", ".join(map(str, codes)) or "unknown")
            for message in value.get("messages") or []:
                if parsed := _parse_message(message, names):
                    messages.append(parsed)
    return messages, failed


def _parse_message(message: dict, names: dict[str, str]) -> Incoming | None:
    # A customer with a WhatsApp username may hide the number; then only from_user_id comes.
    phone, bsuid = message.get("from"), message.get("from_user_id")
    address, external_id, kind = phone or bsuid, message.get("id"), message.get("type")
    if not address or not external_id or kind in ("reaction", "system"):
        return None
    text, option_id, is_media = "", None, False
    if kind == "text":
        text = (message.get("text") or {}).get("body", "")
    elif kind == "interactive":
        content = message.get("interactive") or {}
        chosen = content.get("button_reply") or content.get("list_reply") or {}
        text, option_id = chosen.get("title", ""), chosen.get("id")
    elif kind == "button":
        text = (message.get("button") or {}).get("text", "")
    else:
        caption = (message.get(kind) or {}).get("caption", "") if isinstance(message.get(kind), dict) else ""
        text, is_media = f"[{kind}] {caption}".strip(), True
    name = names.get(phone) or names.get(bsuid) or ""
    return Incoming(address, external_id, text, option_id, name, bsuid, is_media)


def build_body(address: str, text: str, options: list[dict], list_button: str) -> dict:
    # Phone numbers are digits only; anything else is a business-scoped user id.
    target = {"to": address} if re.fullmatch(r"\d+", address) else {"recipient": address}
    body = {"messaging_product": "whatsapp", "recipient_type": "individual", **target}
    fits_buttons = len(options) <= MAX_BUTTONS and len(text) <= BUTTON_BODY
    if not options or len(text) > LIST_BODY:
        return body | {"type": "text", "text": {"body": text[:4096], "preview_url": False}}
    if fits_buttons:
        buttons = [
            {"type": "reply", "reply": {"id": option["id"], "title": option["title"][:BUTTON_TITLE]}}
            for option in options
        ]
        interactive = {"type": "button", "body": {"text": text}, "action": {"buttons": buttons}}
    else:
        rows = []
        for option in options[:MAX_ROWS]:
            row = {"id": option["id"], "title": option["title"][:ROW_TITLE]}
            if option.get("description"):
                row["description"] = option["description"][:ROW_DESCRIPTION]
            rows.append(row)
        action = {"button": list_button[:BUTTON_TITLE], "sections": [{"title": list_button[:24], "rows": rows}]}
        interactive = {"type": "list", "body": {"text": text}, "action": action}
    return body | {"type": "interactive", "interactive": interactive}


def with_ninth_digit(address: str) -> str | None:
    """The current form of a Brazilian mobile number that WhatsApp still knows without the 9, or None."""
    return f"{address[:4]}9{address[4:]}" if re.fullmatch(r"55[1-9]\d[6-9]\d{7}", address) else None


def send(settings: Settings, address: str, text: str, options: list[dict], list_button: str) -> str | None:
    """Send one message and return its id, or None when it could not be sent."""
    url = f"https://graph.facebook.com/{settings.graph_api_version}/{settings.whatsapp_phone_number_id}/messages"
    headers = {"Authorization": f"Bearer {settings.whatsapp_access_token.get_secret_value()}"}
    body = build_body(address, text, options, list_button)
    for attempt in range(3):
        try:
            response = httpx.post(url, headers=headers, json=body, timeout=15)
        except httpx.ConnectError:
            logger.warning("WhatsApp unreachable (attempt %d)", attempt + 1)
        except httpx.HTTPError as error:
            # It may have been delivered: trying again could send it twice.
            logger.error("WhatsApp send failed: %s", type(error).__name__)
            return None
        else:
            if response.is_success:
                return (response.json().get("messages") or [{}])[0].get("id") or ""
            try:
                code = response.json().get("error", {}).get("code")
            except ValueError:
                code = None
            # A test number compares the exact digits with its list of allowed recipients.
            if code == NOT_IN_TEST_LIST and (complete := with_ninth_digit(address)):
                return send(settings, complete, text, options, list_button)
            logger.error("WhatsApp refused a message: HTTP %d, code %s", response.status_code, code)
            if response.status_code != 429 and response.status_code < 500:
                return None
        time.sleep(2**attempt)
    return None
