from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.business import Business
from app.db import Appointment, Contact, utcnow
from app.text import Window


def free_slots(db: Session, business: Business, day: date, window: Window | None = None) -> list[datetime]:
    """Bookable start times on a day, in the business timezone, optionally only in a part of the day."""
    rules = business.appointments
    now = business.now()
    earliest = now + timedelta(hours=rules.min_notice_hours)
    if day < now.date() or day > now.date() + timedelta(days=rules.max_days_ahead):
        return []

    midnight = datetime.combine(day, datetime.min.time(), business.tz)
    busy = db.execute(
        select(Appointment.starts_at, Appointment.ends_at).where(
            Appointment.status == "booked",
            Appointment.starts_at < midnight + timedelta(days=1),
            Appointment.ends_at > midnight,
        )
    ).all()

    length = timedelta(minutes=rules.duration_minutes)
    slots = []
    for opens, closes in business.ranges_on(day):
        start = datetime.combine(day, opens, business.tz)
        end_of_range = datetime.combine(day, closes, business.tz)
        while start + length <= end_of_range:
            if start >= earliest and not any(start < end and begin < start + length for begin, end in busy):
                slots.append(start)
            start += length
    return [slot for slot in slots if window is None or window[0] <= slot.time() < window[1]]


def free_days(
    db: Session, business: Business, limit: int = 8, first: date | None = None, window: Window | None = None
) -> list[date]:
    today = business.now().date()
    days = []
    for offset in range(business.appointments.max_days_ahead + 1):
        day = today + timedelta(days=offset)
        if first and day < first:
            continue
        if business.ranges_on(day) and free_slots(db, business, day, window):
            days.append(day)
            if len(days) == limit:
                break
    return days


def book(
    db: Session, business: Business, contact: Contact, name: str, start: datetime, replaces: int | None = None
) -> Appointment | None:
    """Book a slot, or return None when it is no longer free. Rescheduling is all-or-nothing."""
    if start not in free_slots(db, business, start.astimezone(business.tz).date()):
        return None
    try:
        with db.begin_nested():
            old = db.get(Appointment, replaces) if replaces else None
            if old and old.contact_id == contact.id and old.status == "booked":
                old.status = "canceled"
                db.flush()
            appointment = Appointment(
                contact_id=contact.id,
                name=name,
                starts_at=start.astimezone(UTC),
                ends_at=start.astimezone(UTC) + timedelta(minutes=business.appointments.duration_minutes),
            )
            db.add(appointment)
            db.flush()
        return appointment
    except IntegrityError:
        return None


def upcoming(db: Session, contact: Contact) -> list[Appointment]:
    return list(
        db.scalars(
            select(Appointment)
            .where(
                Appointment.contact_id == contact.id,
                Appointment.status == "booked",
                Appointment.starts_at > utcnow(),
            )
            .order_by(Appointment.starts_at)
            .limit(5)
        )
    )


def calendar_feed(db: Session, business: Business) -> str:
    """iCalendar text that Google Calendar, Outlook and Apple Calendar can subscribe to."""

    def escape(value: str) -> str:
        value = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
        return " ".join(value.split())

    stamp = "%Y%m%dT%H%M%SZ"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Nexa//Appointments//EN"]
    lines.append(f"X-WR-CALNAME:{escape(business.company)}")
    for item in db.scalars(select(Appointment).where(Appointment.status == "booked")):
        lines += [
            "BEGIN:VEVENT",
            f"UID:nexa-{item.id}@nexa",
            f"DTSTAMP:{item.created_at.strftime(stamp)}",
            f"DTSTART:{item.starts_at.strftime(stamp)}",
            f"DTEND:{item.ends_at.strftime(stamp)}",
            f"SUMMARY:{escape(item.name)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
