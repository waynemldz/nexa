"""Tells another platform what is happening, so its team can answer without the built-in panel."""

import hashlib
import hmac
import json
import logging
import threading
import time
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Contact, Event, new_session, utcnow
from app.settings import Settings, get_settings

logger = logging.getLogger(__name__)

GIVE_UP_AFTER = timedelta(hours=24)
MAX_WAIT = 300
wake = threading.Event()


def record(db: Session, settings: Settings, contact: Contact, events: list[tuple[str, dict]]) -> None:
    """Save events together with the change they describe, so neither exists without the other."""
    if not settings.integration_webhook_url:
        return
    who = {"id": contact.id, "name": contact.name, "address": contact.address, "channel": contact.channel}
    for kind, data in events:
        db.add(Event(contact_id=contact.id, type=kind, data={"contact": who, **data}))


def sign(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def _post(settings: Settings, event: Event) -> str:
    """Return the event's new status."""
    body = json.dumps(
        {"id": event.id, "type": event.type, "created_at": event.created_at.isoformat(), "data": event.data},
        ensure_ascii=False,
    ).encode()
    timestamp = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "X-Nexa-Timestamp": timestamp,
        "X-Nexa-Signature": sign(settings.integration_secret.get_secret_value(), timestamp, body),
    }
    try:
        response = httpx.post(settings.integration_webhook_url, content=body, headers=headers, timeout=10)
    except httpx.HTTPError as error:
        logger.warning("Integration unreachable: %s", type(error).__name__)
        return "pending"
    if response.is_success:
        return "sent"
    logger.warning("Integration answered HTTP %d to event %d (%s)", response.status_code, event.id, event.type)
    # Refused for good, unless the platform is only busy or its key is being fixed.
    temporary = response.status_code >= 500 or response.status_code in (401, 403, 404, 408, 425, 429)
    return "pending" if temporary else "failed"


def deliver_pending() -> bool:
    """Send waiting events in order. Returns False when the platform is not accepting them now."""
    settings = get_settings()
    while True:
        with new_session() as db:
            event = db.scalar(select(Event).where(Event.status == "pending").order_by(Event.id).limit(1))
        if event is None:
            return True
        status = _post(settings, event)
        if status == "pending" and utcnow() - event.created_at > GIVE_UP_AFTER:
            logger.error("Giving up on event %d (%s) after 24 hours", event.id, event.type)
            status = "failed"
        if status == "pending":
            return False
        with new_session() as db:
            # The customer may have erased their data while the event was being sent.
            if row := db.get(Event, event.id):
                row.status = status
                db.commit()


def delivery_loop(stop: threading.Event) -> None:
    wait = 1
    while not stop.is_set():
        wake.clear()
        try:
            delivered = deliver_pending()
        except Exception:
            logger.exception("Event delivery failed")
            delivered = False
        if delivered:
            wait = 1
            wake.wait(60)
        else:
            stop.wait(wait)
            wait = min(wait * 2, MAX_WAIT)
