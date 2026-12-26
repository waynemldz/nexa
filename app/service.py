"""Connects channels, the conversation flow and the database."""

import logging
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import NamedTuple

import httpx
from sqlalchemy import delete, exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import integration
from app.business import get_business
from app.channels import whatsapp
from app.channels.whatsapp import Incoming
from app.db import Appointment, Contact, Event, Message, Ticket, Usage, new_session, utcnow
from app.flow import Flow, Option, Reply
from app.messages import say
from app.settings import get_settings
from app.text import match_option

logger = logging.getLogger(__name__)

MAX_TEXT = 2000
SERVICE_WINDOW = timedelta(hours=24)


class RateLimiter:
    """Sliding one-minute window, in memory. Nexa runs as a single process."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def count(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:
                self._hits = defaultdict(
                    deque, {name: hits for name, hits in self._hits.items() if hits and hits[-1] > now - 60}
                )
            hits = self._hits[key]
            while hits and hits[0] <= now - 60:
                hits.popleft()
            hits.append(now)
            # Keep the memory of a flood small.
            if len(hits) > 500:
                hits.popleft()
            return len(hits)


limiter = RateLimiter()
# One customer's messages are handled one at a time; striping keeps memory constant.
_locks = [threading.Lock() for _ in range(256)]


class Outgoing(NamedTuple):
    message_id: int
    address: str
    text: str
    options: list[dict]


def mask(address: str) -> str:
    return f"…{address[-4:]}"


def _find_contact(db: Session, channel: str, incoming: Incoming) -> Contact:
    query = select(Contact).where(Contact.channel == channel)
    contact = db.scalar(query.where(Contact.address == incoming.address))
    if contact is None and incoming.bsuid:
        # Same customer, who now shows or hides the phone number.
        contact = db.scalar(query.where(Contact.bsuid == incoming.bsuid).limit(1))
        if contact:
            contact.address = incoming.address
    if contact is None:
        contact = Contact(channel=channel, address=incoming.address, data={}, state="new", name="")
        db.add(contact)
    contact.bsuid = incoming.bsuid or contact.bsuid
    if not contact.name and incoming.name:
        contact.name = " ".join(incoming.name.split())[:80]
    db.flush()
    return contact


def _typed_option(contact: Contact, channel: str, last: Message | None, text: str) -> str | None:
    """Let the customer type an option instead of tapping it."""
    if last is None or not last.options or contact.state in ("human", "stopped"):
        return None
    # Only the connector shows numbers. Elsewhere "8" while booking means 8 o'clock or the 8th.
    numbers = channel == "connector" or contact.state in ("idle", "guess", "delete_confirm")
    index = match_option(text, [option["title"] for option in last.options], numbers)
    return None if index is None else last.options[index]["id"]


def handle_incoming(channel: str, incoming: Incoming) -> None:
    lock = _locks[hash((channel, incoming.bsuid or incoming.address)) % len(_locks)]
    with lock:
        try:
            _handle(channel, incoming)
        except Exception:
            logger.exception("Could not process a message from %s", mask(incoming.address))


def _handle(channel: str, incoming: Incoming) -> None:
    settings, business = get_settings(), get_business()
    text = incoming.text.strip()[:MAX_TEXT]
    if not text and not incoming.option_id:
        return
    hits = limiter.count(f"{channel}:{incoming.address}")
    if hits > settings.messages_per_minute + 1:
        return

    with new_session() as db:
        contact = _find_contact(db, channel, incoming)
        last = db.scalar(
            select(Message)
            .where(Message.contact_id == contact.id, Message.author == "bot")
            .order_by(Message.id.desc())
            .limit(1)
        )
        # Channels repeat deliveries; the unique external id makes the repeat harmless.
        db.add(Message(contact_id=contact.id, author="customer", text=text, external_id=incoming.external_id))
        contact.last_customer_at = contact.last_activity_at = utcnow()
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return

        waiting_before = contact.human_since is not None
        flow = Flow(db, settings, business, contact)
        if hits > settings.messages_per_minute:
            replies = [Reply(say(business.language, "slow_down"))]
        else:
            option_id = incoming.option_id
            if option_id is None and not incoming.is_media:
                option_id = _typed_option(contact, channel, last, text)
            try:
                replies = flow.handle(text, option_id, incoming.is_media)
                db.flush()
            except Exception:
                logger.exception("Conversation error for %s", mask(incoming.address))
                db.rollback()
                flow.notifications.clear()
                flow.events.clear()
                replies = [
                    Reply(
                        say(business.language, "error"),
                        [Option(name, say(business.language, f"opt_{name}")) for name in ("human", "menu")],
                    )
                ]
        outgoing = [_queue(db, contact, "bot", reply.text, [vars(item) for item in reply.options]) for reply in replies]
        flow.events += _handoff_events(db, contact, waiting_before, text, bool(replies))
        integration.record(db, settings, contact, flow.events)
        db.commit()

    deliver(channel, outgoing)
    integration.wake.set()
    for notification in flow.notifications:
        notify(notification)


def _handoff_events(
    db: Session, contact: Contact, before: bool, text: str, bot_replied: bool
) -> list[tuple[str, dict]]:
    """What a connected platform needs to know, from the request until the conversation with the team ends."""
    after = contact.human_since is not None
    if before and after:
        return [("message.received", {"text": text, "bot_replied": bot_replied})]
    if after:
        rows = db.scalars(
            select(Message).where(Message.contact_id == contact.id).order_by(Message.id.desc()).limit(20)
        ).all()
        history = [{"author": row.author, "text": row.text, "at": row.created_at.isoformat()} for row in reversed(rows)]
        ticket = db.scalar(select(Ticket).where(Ticket.contact_id == contact.id).order_by(Ticket.id.desc()).limit(1))
        return [
            ("handoff.started", {"ticket": {"id": ticket.id, "description": ticket.description}, "history": history})
        ]
    if before and contact.state != "erased":
        return [("handoff.ended", {"stopped": contact.state == "stopped"})]
    return []


def _queue(db: Session, contact: Contact, author: str, text: str, options: list[dict] | None = None) -> Outgoing:
    message = Message(contact_id=contact.id, author=author, text=text, options=options or [], status="pending")
    db.add(message)
    db.flush()
    contact.last_activity_at = utcnow()
    return Outgoing(message.id, contact.address, text, message.options)


def deliver(channel: str, outgoing: list[Outgoing]) -> None:
    """Push to the Cloud API. The simulator and the connector collect their own messages."""
    if channel != "whatsapp":
        return
    settings = get_settings()
    list_button = say(get_business().language, "list_button")
    for item in outgoing:
        external_id = whatsapp.send(settings, item.address, item.text, item.options, list_button)
        with new_session() as db:
            if message := db.get(Message, item.message_id):
                message.status = "failed" if external_id is None else "sent"
                message.external_id = external_id or None
                db.commit()


def mark_failed(external_ids: list[str]) -> None:
    with new_session() as db:
        rows = db.execute(
            select(Message, Contact)
            .join(Contact)
            .where(Message.external_id.in_(external_ids), Message.author == "agent", Message.status != "failed")
        ).all()
        for message, contact in rows:
            data = {"message_id": message.id, "text": message.text}
            integration.record(db, get_settings(), contact, [("message.failed", data)])
        db.execute(update(Message).where(Message.external_id.in_(external_ids)).values(status="failed"))
        db.commit()
    integration.wake.set()


def agent_reply(contact_id: int, text: str) -> str | None:
    """Send a message written by the team, from the panel or from another platform.

    Returns an error code, or None on success.
    """
    with new_session() as db:
        contact = db.get(Contact, contact_id)
        if contact is None:
            return "not_found"
        if contact.state == "stopped":
            return "stopped"
        if contact.channel == "whatsapp" and utcnow() - contact.last_customer_at > SERVICE_WINDOW:
            return "window_closed"
        contact.state, contact.data, contact.human_since = "human", {}, utcnow()
        outgoing = _queue(db, contact, "agent", text)
        channel = contact.channel
        db.commit()
    deliver(channel, [outgoing])
    with new_session() as db:
        message = db.get(Message, outgoing.message_id)
        return "send_failed" if message and message.status == "failed" else None


def return_to_bot(contact_id: int) -> str | None:
    with new_session() as db:
        contact = db.get(Contact, contact_id)
        if contact is None:
            return "not_found"
        if contact.state != "human":
            # Nobody had answered yet, so there is nothing to announce.
            contact.human_since = None
            db.commit()
            return None
        contact.human_since = None
        flow = Flow(db, get_settings(), get_business(), contact)
        replies = flow.with_menu("human_ended")
        can_send = contact.channel != "whatsapp" or utcnow() - contact.last_customer_at <= SERVICE_WINDOW
        outgoing = (
            [_queue(db, contact, "bot", reply.text, [vars(item) for item in reply.options]) for reply in replies]
            if can_send
            else []
        )
        channel = contact.channel
        db.commit()
    deliver(channel, outgoing)
    return None


def notify(text: str) -> None:
    """Tell the team about something new. A failure here never affects the customer."""
    settings = get_settings()
    if settings.notify_webhook_url:
        try:
            httpx.post(settings.notify_webhook_url, json={"text": text}, timeout=10).raise_for_status()
        except httpx.HTTPError as error:
            logger.error("Notification webhook failed: %s", type(error).__name__)
    if settings.notify_whatsapp and settings.cloud_enabled:
        whatsapp.send(settings, settings.notify_whatsapp, text, [], "")


def cleanup() -> None:
    """Delete personal data that is older than the retention period."""
    limit = utcnow() - timedelta(days=get_business().privacy.retention_days)
    with new_session() as db:
        db.execute(delete(Message).where(Message.created_at < limit))
        db.execute(delete(Ticket).where(Ticket.status == "closed", Ticket.closed_at < limit))
        db.execute(delete(Appointment).where(Appointment.ends_at < limit))
        db.execute(delete(Event).where(Event.status != "pending", Event.created_at < utcnow() - timedelta(days=7)))
        db.execute(delete(Usage).where(Usage.day < limit.date().isoformat()))
        in_use = [exists().where(model.contact_id == Contact.id) for model in (Ticket, Appointment)]
        forgotten = select(Contact.id).where(Contact.last_activity_at < limit, *(~used for used in in_use))
        erased = select(Contact.id).where(
            Contact.state == "erased", Contact.last_activity_at < utcnow() - timedelta(minutes=10)
        )
        for query in (forgotten, erased):
            ids = list(db.scalars(query))
            db.execute(delete(Message).where(Message.contact_id.in_(ids)))
            db.execute(delete(Contact).where(Contact.id.in_(ids)))
        db.commit()
