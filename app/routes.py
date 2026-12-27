import hashlib
import hmac
import json
import secrets
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text

from app import booking, service
from app.business import get_business
from app.channels.whatsapp import Incoming, parse_webhook, valid_signature
from app.db import Appointment, Contact, Message, Ticket, new_session, utcnow
from app.settings import Settings, get_settings

router = APIRouter()
STATIC = Path(__file__).parent / "static"


def same(received: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(received.encode(), expected.encode())


def _check_bearer(request: Request, authorization: str, expected: str) -> None:
    if same(authorization.removeprefix("Bearer "), expected):
        return
    client = request.client.host if request.client else "unknown"
    if service.limiter.count(f"login:{client}") > 10:
        raise HTTPException(429, "Too many attempts. Wait a minute.")
    raise HTTPException(401, "Invalid token")


def require_admin(request: Request, authorization: Annotated[str, Header()] = "") -> None:
    _check_bearer(request, authorization, get_settings().admin_token.get_secret_value())


def require_connector(request: Request, authorization: Annotated[str, Header()] = "") -> None:
    settings = get_settings()
    if not settings.connector_enabled:
        raise HTTPException(404)
    _check_bearer(request, authorization, settings.connector_token.get_secret_value())


def require_simulator() -> None:
    if not get_settings().simulator_on:
        raise HTTPException(404)


@router.get("/health")
def health():
    with new_session() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok"}


# WhatsApp Cloud API


@router.get("/webhook")
def verify_webhook(
    mode: Annotated[str, Query(alias="hub.mode")] = "",
    token: Annotated[str, Query(alias="hub.verify_token")] = "",
    challenge: Annotated[str, Query(alias="hub.challenge")] = "",
):
    if mode == "subscribe" and same(token, get_settings().whatsapp_verify_token.get_secret_value()):
        return PlainTextResponse(challenge)
    raise HTTPException(403)


@router.post("/webhook")
async def receive_webhook(request: Request, tasks: BackgroundTasks):
    settings = get_settings()
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")
    if not settings.cloud_enabled or not valid_signature(
        settings.whatsapp_app_secret.get_secret_value(), body, signature
    ):
        raise HTTPException(403)
    messages, failed = parse_webhook(json.loads(body), settings.whatsapp_phone_number_id)
    # Answer Meta right away and work afterwards, otherwise it repeats the delivery.
    if failed:
        tasks.add_task(service.mark_failed, failed)
    for message in messages:
        tasks.add_task(service.handle_incoming, "whatsapp", message)
    return {"status": "ok"}


# Simulator

SimulatorUser = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class SimulatorMessage(BaseModel):
    user: SimulatorUser
    text: str = Field(default="", max_length=service.MAX_TEXT)
    option_id: str | None = Field(default=None, max_length=200)


@router.get("/simulator", dependencies=[Depends(require_simulator)])
def simulator_page():
    return FileResponse(STATIC / "simulator.html")


@router.post("/simulator/messages", dependencies=[Depends(require_simulator)])
def simulator_send(message: SimulatorMessage, request: Request):
    client = request.client.host if request.client else "unknown"
    if service.limiter.count(f"simulator:{client}") > 60:
        raise HTTPException(429, "Too many messages")
    external_id = f"sim-{secrets.token_hex(12)}"
    service.handle_incoming("simulator", Incoming(message.user, external_id, message.text, message.option_id))
    return {"status": "ok"}


@router.get("/simulator/messages", dependencies=[Depends(require_simulator)])
def simulator_read(user: Annotated[str, Query(pattern=r"^[a-f0-9]{32}$")], after: int = 0):
    with new_session() as db:
        rows = db.scalars(
            select(Message)
            .join(Contact)
            .where(Contact.channel == "simulator", Contact.address == user, Message.id > after)
            .order_by(Message.id)
            .limit(100)
        ).all()
        for row in rows:
            row.status = "sent" if row.status == "pending" else row.status
        db.commit()
        business = get_business()
        return {
            "company": business.company,
            "assistant": business.assistant_name,
            "language": business.language,
            "panel": get_settings().panel_on,
            "messages": [_message(row) for row in rows],
        }


# QR code connector


class ConnectorMessage(BaseModel):
    id: str = Field(min_length=1, max_length=150)
    address: str = Field(min_length=3, max_length=100)
    text: str = Field(default="", max_length=20_000)
    name: str = Field(default="", max_length=200)
    is_media: bool = False


@router.post("/connector/messages", dependencies=[Depends(require_connector)])
def connector_receive(message: ConnectorMessage):
    service.handle_incoming(
        "connector",
        Incoming(message.address, f"qr-{message.id}", message.text, None, message.name, None, message.is_media),
    )
    return {"status": "ok"}


@router.post("/connector/outbox", dependencies=[Depends(require_connector)])
def connector_take():
    """Hand over the messages waiting to be sent. Each one is handed over once."""
    with new_session() as db:
        rows = db.execute(
            select(Message, Contact.address)
            .join(Contact)
            .where(Contact.channel == "connector", Message.status == "pending")
            .order_by(Message.id)
            .limit(20)
        ).all()
        result = []
        for message, address in rows:
            message.status = "sent"
            numbered = [
                f"*{index}.* {option['title']}" + (f": {option['description']}" if option["description"] else "")
                for index, option in enumerate(message.options, 1)
            ]
            content = message.text + ("\n\n" + "\n".join(numbered) if numbered else "")
            result.append({"id": message.id, "address": address, "text": content})
        db.commit()
        return result


@router.post("/connector/outbox/{message_id}/failed", dependencies=[Depends(require_connector)])
def connector_failed(message_id: int):
    with new_session() as db:
        message = db.get(Message, message_id)
        if message is None or db.get(Contact, message.contact_id).channel != "connector":
            raise HTTPException(404)
        message.status = "failed"
        db.commit()
    return {"status": "ok"}


# Team API, used by the built-in panel and by a connected platform


class AgentMessage(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class TicketStatus(BaseModel):
    status: Literal["open", "closed"]


ERRORS = {"not_found": 404, "stopped": 409, "window_closed": 409, "send_failed": 502}


def _raise_for(error: str | None) -> None:
    if error:
        raise HTTPException(ERRORS[error], error)


def _message(row: Message) -> dict:
    return {
        "id": row.id,
        "author": row.author,
        "text": row.text,
        "options": row.options,
        "status": row.status,
        "at": row.created_at.isoformat(),
    }


def _contact(row: Contact) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "address": row.address if row.channel != "simulator" else "",
        "channel": row.channel,
        "state": row.state,
        "with_team": row.human_since is not None,
        "last_activity_at": row.last_activity_at.isoformat(),
    }


def calendar_token(settings: Settings) -> str:
    """A separate read-only secret, so sharing the calendar never shares the panel."""
    key = settings.admin_token.get_secret_value().encode()
    return hmac.new(key, b"nexa-calendar", hashlib.sha256).hexdigest()[:40]


@router.get("/panel")
def panel_page():
    if not get_settings().panel_on:
        raise HTTPException(404)
    return FileResponse(STATIC / "panel.html")


@router.get("/api/overview", dependencies=[Depends(require_admin)])
def overview():
    business = get_business()
    with new_session() as db:
        contacts = db.scalars(
            select(Contact)
            .where(Contact.state != "erased")
            .order_by(Contact.human_since.is_not(None).desc(), Contact.last_activity_at.desc())
            .limit(100)
        ).all()
        last_ids = select(func.max(Message.id)).group_by(Message.contact_id)
        last = {
            row.contact_id: row
            for row in db.scalars(
                select(Message).where(Message.id.in_(last_ids), Message.contact_id.in_([c.id for c in contacts]))
            )
        }
        tickets = db.execute(
            select(Ticket, Contact.name)
            .join(Contact)
            .order_by((Ticket.status == "open").desc(), Ticket.id.desc())
            .limit(100)
        ).all()
        appointments = db.scalars(
            select(Appointment)
            .where(Appointment.status == "booked", Appointment.ends_at > utcnow())
            .order_by(Appointment.starts_at)
            .limit(200)
        ).all()
        return {
            "company": business.company,
            "language": business.language,
            "timezone": business.timezone,
            "calendar_path": f"/calendar/{calendar_token(get_settings())}.ics",
            "contacts": [
                _contact(row)
                | {
                    "preview": last[row.id].text[:80] if row.id in last else "",
                    # Someone asked for a person and the last word is still the customer's.
                    "waiting": row.human_since is not None and not (row.id in last and last[row.id].author == "agent"),
                }
                for row in contacts
            ],
            "tickets": [
                {
                    "id": row.id,
                    "contact_id": row.contact_id,
                    "name": name,
                    "description": row.description,
                    "status": row.status,
                    "at": row.created_at.isoformat(),
                }
                for row, name in tickets
            ],
            "appointments": [
                {"id": row.id, "contact_id": row.contact_id, "name": row.name, "at": row.starts_at.isoformat()}
                for row in appointments
            ],
        }


@router.get("/api/contacts/{contact_id}", dependencies=[Depends(require_admin)])
def read_contact(contact_id: int):
    with new_session() as db:
        contact = db.get(Contact, contact_id)
        if contact is None:
            raise HTTPException(404)
        rows = db.scalars(
            select(Message).where(Message.contact_id == contact_id).order_by(Message.id.desc()).limit(200)
        ).all()
        return _contact(contact) | {"messages": [_message(row) for row in reversed(rows)]}


@router.post("/api/contacts/{contact_id}/messages", dependencies=[Depends(require_admin)])
def send_agent_message(contact_id: int, message: AgentMessage):
    content = message.text.strip()
    if not content:
        raise HTTPException(422, "Empty message")
    _raise_for(service.agent_reply(contact_id, content))
    return {"status": "ok"}


@router.post("/api/contacts/{contact_id}/return-to-bot", dependencies=[Depends(require_admin)])
def finish_human(contact_id: int):
    _raise_for(service.return_to_bot(contact_id))
    return {"status": "ok"}


@router.post("/api/tickets/{ticket_id}", dependencies=[Depends(require_admin)])
def update_ticket(ticket_id: int, change: TicketStatus):
    with new_session() as db:
        ticket = db.get(Ticket, ticket_id)
        if ticket is None:
            raise HTTPException(404)
        ticket.status = change.status
        ticket.closed_at = utcnow() if change.status == "closed" else None
        contact = db.get(Contact, ticket.contact_id)
        db.flush()
        still_open = db.scalar(
            select(Ticket.id).where(Ticket.contact_id == contact.id, Ticket.status == "open").limit(1)
        )
        if not still_open and contact.state != "human":
            contact.human_since = None
        db.commit()
    return {"status": "ok"}


@router.post("/api/appointments/{appointment_id}/cancel", dependencies=[Depends(require_admin)])
def cancel_appointment(appointment_id: int):
    with new_session() as db:
        appointment = db.get(Appointment, appointment_id)
        if appointment is None:
            raise HTTPException(404)
        appointment.status = "canceled"
        db.commit()
    return {"status": "ok"}


@router.get("/calendar/{token}.ics")
def calendar(token: str):
    if not same(token, calendar_token(get_settings())):
        raise HTTPException(404)
    with new_session() as db:
        return Response(booking.calendar_feed(db, get_business()), media_type="text/calendar; charset=utf-8")
