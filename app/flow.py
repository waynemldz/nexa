"""The conversation itself: takes one customer message and returns the replies."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import ai, booking
from app.business import WEEKDAYS as DAY_KEYS
from app.business import Business
from app.db import Appointment, Contact, Event, Message, Ticket, Usage, utcnow
from app.messages import WEEKDAYS as DAY_NAMES
from app.messages import format_day, format_day_period, format_period, format_when, say
from app.settings import Settings
from app.text import (
    Window,
    asks_about_waiting,
    describes_problem,
    detect_intent,
    exact_intent,
    gives_up_booking,
    guess_intent,
    is_question,
    is_yes,
    keywords,
    leave_intent,
    parse_when,
    parse_window,
    wants_all_day,
    wants_any_time,
    wants_next_week,
    wants_other_day,
    wants_other_time,
)

SLOTS_PER_PAGE = 7


@dataclass
class Option:
    id: str
    title: str
    description: str = ""


@dataclass
class Reply:
    text: str
    options: list[Option] = field(default_factory=list)


class Flow:
    def __init__(self, db: Session, settings: Settings, business: Business, contact: Contact):
        self.db = db
        self.settings = settings
        self.business = business
        self.contact = contact
        self.lang = business.language
        # What the team should hear about once the changes are saved.
        self.notifications: list[str] = []
        # The same, structured, for a connected platform: (type, data).
        self.events: list[tuple[str, dict]] = []

    # Helpers

    def say(self, key: str, **values) -> str:
        return say(self.lang, key, **values)

    def option(self, key: str) -> Option:
        return Option(key, self.say(f"opt_{key}"))

    def go(self, state: str, **data) -> None:
        self.contact.state = state
        self.contact.data = data

    def reply(self, key: str, *options: str, **values) -> list[Reply]:
        return [Reply(self.say(key, **values), [self.option(name) for name in options])]

    def menu_options(self) -> list[Option]:
        names = ["prices", "human"]
        if self.business.appointments.enabled:
            names.insert(1, "schedule")
            if booking.upcoming(self.db, self.contact):
                names.insert(2, "my_bookings")
        return [Option(name, self.say(f"opt_{name}"), self.say(f"about_{name}")) for name in names]

    def with_menu(self, key: str) -> list[Reply]:
        self.go("idle")
        return [Reply(self.say(key), self.menu_options())]

    def welcome(self) -> list[Reply]:
        first_name = self.contact.name.split()[0] if self.contact.name.strip() else ""
        text = self.say(
            "welcome",
            name=f", {first_name}" if first_name else "",
            assistant=self.business.assistant_name,
            company=self.business.company,
        )
        self.go("idle")
        return [Reply(text, self.menu_options())]

    # Entry point

    def handle(self, text: str, option_id: str | None = None, is_media: bool = False) -> list[Reply]:
        state = self.contact.state
        exact = None if option_id else exact_intent(text)

        # These work everywhere, including while a person is handling the conversation.
        if option_id == "delete_confirm" and state == "delete_confirm":
            return self.delete_everything()
        if exact == "delete_data":
            self.go("delete_confirm")
            return [Reply(self.say("delete_ask"), [Option("delete_confirm", self.say("opt_delete")), self.keep()])]
        if exact == "stop":
            self.go("stopped")
            self.contact.human_since = None
            return self.reply("stopped")
        if state == "stopped":
            return self.welcome() if exact == "menu" or option_id == "menu" else []
        if state == "human":
            return self.in_human_state(text, option_id)

        if is_media:
            # What the file is still reaches whoever will answer.
            return self.add_details(text) if self.waiting_ticket() else self.reply("media", "human", "menu")
        if option_id:
            return self.choose(option_id)
        if state == "guess":
            if is_yes(text):
                return self.choose(self.contact.data["option"])
            if exact == "bye":
                return self.with_menu("menu")
        if state in ("idle", "new", "erased", "delete_confirm", "guess"):
            return self.open_message(text, first=state in ("new", "erased"))

        # In the middle of a step, only clear commands leave it.
        exact = exact or leave_intent(text, is_name=state == "name")
        if exact == "menu":
            return self.with_menu("menu")
        if state == "confirm" and is_yes(text):
            return self.schedule_book()
        if exact in ("cancel_flow", "bye"):
            return self.with_menu("canceled")
        intent = detect_intent(text)
        if state == "describe":
            return self.describe(text, insists=intent == "human" and len(text.split()) <= 5)
        if intent == "human" and len(text.split()) <= 5:
            return self.start_human()
        handler = {
            "details": self.add_details,
            "schedule": self.schedule_text,
            "confirm": self.schedule_text,
            "name": self.schedule_name,
        }.get(state)
        return handler(text) if handler else self.open_message(text)

    def keep(self) -> Option:
        return Option("menu", self.say("opt_keep"))

    def choose(self, option_id: str) -> list[Reply]:
        """A tapped button. Old buttons stay on screen, so each one is checked again here."""
        name, _, value = option_id.partition(":")
        try:
            match name:
                case "menu":
                    return self.with_menu("menu")
                case "prices":
                    return self.prices()
                case "add_details":
                    ticket = self.db.get(Ticket, int(value))
                    if ticket and ticket.contact_id == self.contact.id and ticket.status == "open":
                        self.go("details", ticket=ticket.id)
                        return self.reply("details_ask", id=ticket.id)
                case "hours":
                    return self.opening_hours()
                case "human" | "support":
                    return self.start_human()
                case "schedule":
                    return self.schedule_days()
                case "day":
                    day, _, page = value.partition("|")
                    if page == "all":
                        return self.schedule_times(date.fromisoformat(day))
                    return self.schedule_times(
                        date.fromisoformat(day), page=int(page or 0), window=self.chosen_window()
                    )
                case "slot":
                    return self.schedule_pick(datetime.fromisoformat(value))
                case "confirm":
                    return self.schedule_book()
                case "my_bookings":
                    return self.my_bookings()
                case "booking" | "reschedule" | "cancel_booking":
                    return self.change_booking(name, int(value))
        except ValueError:
            pass
        return self.with_menu("menu")

    def open_message(self, text: str, first: bool = False) -> list[Reply]:
        intent = detect_intent(text)
        if self.waiting_ticket() and asks_about_waiting(text):
            return self.start_human()
        if intent == "menu" or (first and intent in (None, "thanks", "bye", "cancel_flow")):
            welcome = self.welcome()
            if first and intent is None and (answer := self.ask(text)):
                welcome.insert(0, Reply(answer))
            return welcome
        match intent:
            case "prices":
                return self.price_question(text)
            case "hours" if self.business.hours:
                return self.opening_hours()
            case "support" | "human":
                return self.pass_to_team(text) if describes_problem(text) else self.start_human()
            case "my_bookings":
                return self.my_bookings()
            case "schedule":
                self.go("idle")
                details = any(parse_when(text, self.business.now().date(), self.lang)) or parse_window(text)
                more = details or wants_any_time(text) or wants_next_week(text)
                return self.schedule_text(text) if more else self.schedule_days()
            case "thanks":
                return self.with_menu("thanks")
            case "bye" | "cancel_flow":
                self.go("idle")
                return self.reply("bye")
        self.go("idle")
        if answer := self.ask(text):
            return [Reply(answer, [self.option("human"), self.option("menu")])]
        if self.waiting_ticket():
            # Most likely more about what the team is about to answer.
            return self.start_human() if asks_about_waiting(text) else self.add_details(text)
        return self.not_understood(text)

    def not_understood(self, text: str) -> list[Reply]:
        guess = guess_intent(text)
        guess = "human" if guess == "support" else guess
        available = {
            "schedule": self.business.appointments.enabled,
            "my_bookings": bool(booking.upcoming(self.db, self.contact)),
            "hours": bool(self.business.hours),
        }
        if guess and available.get(guess, True):
            self.go("guess", option=guess)
            option = self.option(guess)
            others = [self.option(name) for name in ("human", "menu") if name != guess]
            return [Reply(self.say("guess", option=option.title), [option, *others])]
        # A real question deserves "I don't know"; anything else, "I didn't get it".
        key = "unknown" if is_question(text) else "not_understood"
        return [Reply(self.say(key), sorted(self.menu_options(), key=lambda option: option.id != "human"))]

    def ask(self, question: str) -> str | None:
        return ai.answer(self.db, self.settings, self.business, self.contact, question)

    # Prices

    def price_question(self, text: str) -> list[Reply]:
        """A question like "how much is delivery?" is not about the plans: look for a specific answer first."""
        generic = "preço preços valor valores plano planos quanto custa custam quais qual ver saber quero price prices"
        generic += " pricing plan plans how much cost what oi olá"
        known = " ".join([*self.business.services, *(plan.name for plan in self.business.plans)])
        specific = keywords(text) - keywords(generic) - keywords(known)
        if specific and (answer := self.ask(text)):
            self.go("idle")
            return [Reply(answer, [self.option("prices"), self.option("human"), self.option("menu")])]
        return self.prices()

    def prices(self) -> list[Reply]:
        self.go("idle")
        if not (self.business.plans or self.business.services):
            return self.reply("no_prices", "human", "menu")
        parts = [self.say("prices")]
        if self.business.services:
            parts.append("\n".join([self.say("services"), *(f"• {item}" for item in self.business.services)]))
        if self.business.plans:
            plans = [
                f"• *{plan.name}*: {plan.price}" + (f"\n  {plan.description}" if plan.description else "")
                for plan in self.business.plans
            ]
            parts.append("\n".join([self.say("plans"), *plans]))
        parts.append(self.say("prices_end"))
        names = ["schedule", "human"] if self.business.appointments.enabled else ["human"]
        return [Reply("\n\n".join(parts), [self.option(name) for name in [*names, "menu"]])]

    def opening_hours(self) -> list[Reply]:
        self.go("idle")
        days = [
            f"• {name.capitalize()}: {', '.join(self.business.hours.get(key, [])) or self.say('closed')}"
            for key, name in zip(DAY_KEYS, DAY_NAMES[self.lang], strict=True)
        ]
        names = ["schedule", "human"] if self.business.appointments.enabled else ["human"]
        options = [self.option(name) for name in [*names, "menu"]]
        return [Reply("\n".join([self.say("hours"), *days]), options)]

    # Appointments

    def schedule_days(
        self, key: str = "schedule_day", first: date | None = None, window: Window | None = None, **values
    ) -> list[Reply]:
        if not self.business.appointments.enabled:
            self.go("idle")
            return self.reply("schedule_off", "human", "menu")
        days = booking.free_days(self.db, self.business, first=first, window=window)
        if not days and (first or window):
            key, window = "schedule_period_none", None
            days = booking.free_days(self.db, self.business)
        if not days:
            self.go("idle")
            return self.reply("schedule_full", "human", "menu")
        self.go("schedule", replaces=self.contact.data.get("replaces"), window=self.pack(window))
        if window and key == "schedule_day":
            key, values = "schedule_day_period", {"period": format_period(self.lang, window)}
        options = [Option(f"day:{day.isoformat()}", format_day(self.lang, day)) for day in days]
        return [Reply(self.say(key, **values), [*options, self.option("menu")])]

    def schedule_times(
        self, day: date, key: str = "schedule_time", page: int = 0, window: Window | None = None
    ) -> list[Reply]:
        slots = booking.free_slots(self.db, self.business, day) if self.business.appointments.enabled else []
        if not slots:
            return self.schedule_days("schedule_day_full", day=format_day(self.lang, day))
        asked, all_slots = window, slots
        if window:
            inside = [slot for slot in slots if window[0] <= slot.time() < window[1]]
            if inside:
                slots = inside
            else:
                key, window = "schedule_period_full", None
        replaces = self.contact.data.get("replaces")
        page = page if 0 <= page * SLOTS_PER_PAGE < len(slots) else 0
        self.go("schedule", replaces=replaces, day=day.isoformat(), window=self.pack(window), page=page)
        shown = slots[page * SLOTS_PER_PAGE : (page + 1) * SLOTS_PER_PAGE]
        options = [Option(f"slot:{slot.isoformat()}", f"{slot:%H:%M}") for slot in shown]
        if (page + 1) * SLOTS_PER_PAGE < len(slots):
            options.append(Option(f"day:{day.isoformat()}|{page + 1}", self.say("opt_more")))
        if len(slots) < len(all_slots):
            weekday = format_day(self.lang, day).split(",")[0]
            options.append(Option(f"day:{day.isoformat()}|all", self.say("opt_all_times", weekday=weekday)))
        options.append(Option("schedule", self.say("opt_other_day")))
        heading = {
            "day": format_day_period(self.lang, day, window),
            "period_day": format_day_period(self.lang, day, asked),
        }
        return [Reply(self.say(key, **heading), options)]

    @staticmethod
    def pack(window: Window | None) -> list[str] | None:
        return [limit.isoformat() for limit in window] if window else None

    def chosen_window(self) -> Window | None:
        saved = self.contact.data.get("window")
        return (time.fromisoformat(saved[0]), time.fromisoformat(saved[1])) if saved else None

    def schedule_text(self, text: str) -> list[Reply]:
        if gives_up_booking(text):
            return self.with_menu("canceled")
        today = self.business.now().date()
        chosen = date.fromisoformat(self.contact.data["day"]) if self.contact.data.get("day") else None
        window = parse_window(text)
        day, moment = parse_when(text, today, self.lang)
        if (day or chosen) and not (moment or window) and wants_all_day(text):
            return self.schedule_times(day or chosen)
        if chosen and not (day or moment or window):
            if wants_other_day(text):
                return self.schedule_days(window=self.chosen_window())
            if wants_other_time(text):
                # Past the last page, start again with the whole day.
                page = self.contact.data.get("page", -1) + 1
                slots = booking.free_slots(self.db, self.business, chosen, self.chosen_window())
                more = page * SLOTS_PER_PAGE < len(slots)
                return self.schedule_times(
                    chosen, page=page if more else 0, window=self.chosen_window() if more else None
                )

        intent = detect_intent(text)
        if intent == "my_bookings" and not booking.upcoming(self.db, self.contact) and "cancel" in text.lower():
            # Nothing is booked yet: the customer is giving up on this booking.
            return self.with_menu("canceled")
        if intent in ("prices", "hours", "my_bookings"):
            return self.open_message(text)

        if window:
            # In "depois das 15h" the hour is a limit, not the choice.
            moment = None
        if day is None and not chosen and text.strip().isdecimal():
            # Asked for a day, "28" is the 28th and not an hour.
            day, moment = parse_when(f"dia {text}", today, "pt")
        day = day or (chosen if moment or window else None)

        if day and moment:
            start = datetime.combine(day, moment, self.business.tz)
            slots = booking.free_slots(self.db, self.business, day)
            # "às 3" at a place that is closed at 3 in the morning means 15:00.
            if start not in slots and moment.hour < 12 and start + timedelta(hours=12) in slots:
                start += timedelta(hours=12)
            return self.schedule_pick(start)
        window = window or self.chosen_window()
        if wants_any_time(text):
            first = day or chosen
            days = [first] if first else booking.free_days(self.db, self.business, 1, window=window)
            slots = booking.free_slots(self.db, self.business, days[0], window) if days else []
            return self.schedule_pick(slots[0]) if slots else self.schedule_days()
        if day:
            return self.schedule_times(day, window=window)
        if wants_next_week(text):
            return self.schedule_days(first=today + timedelta(days=7 - today.weekday()), window=window)
        if parse_window(text):
            return self.schedule_days(window=window)
        # Nothing understood: ask again without losing what was already chosen.
        if self.contact.state == "confirm":
            again = self.ask_confirmation()
            return [Reply(f"{self.say('schedule_confirm_help')}\n\n{again[0].text}", again[0].options)]
        if intent == "schedule":
            # "I want to book" again is a fresh start, not a mistake.
            return self.schedule_days(window=window)
        if chosen:
            return self.schedule_times(chosen, "schedule_time_not_understood", window=window)
        return self.schedule_days("schedule_day" if moment else "schedule_not_understood", window=window)

    def schedule_pick(self, start: datetime) -> list[Reply]:
        if start.tzinfo is None:
            raise ValueError("slot without timezone")
        start = start.astimezone(self.business.tz)
        enabled = self.business.appointments.enabled
        if not enabled or start not in booking.free_slots(self.db, self.business, start.date()):
            return self.schedule_times(start.date(), "schedule_taken")
        data = {"replaces": self.contact.data.get("replaces"), "day": start.date().isoformat()}
        self.go("confirm" if self.contact.name else "name", slot=start.isoformat(), **data)
        return self.ask_confirmation() if self.contact.name else self.reply("schedule_name")

    def schedule_name(self, text: str) -> list[Reply]:
        name = " ".join(text.split())[:80]
        if not any(char.isalpha() for char in name):
            return self.reply("schedule_name")
        self.contact.name = name
        self.contact.state = "confirm"
        return self.ask_confirmation()

    def ask_confirmation(self) -> list[Reply]:
        start = datetime.fromisoformat(self.contact.data["slot"])
        when = format_when(self.lang, start.astimezone(self.business.tz))
        options = [
            self.option("confirm"),
            Option(f"day:{self.contact.data['day']}", self.say("opt_other_time")),
            self.option("menu"),
        ]
        return [Reply(self.say("schedule_confirm", when=when, name=self.contact.name), options)]

    def schedule_book(self) -> list[Reply]:
        slot = self.contact.data.get("slot")
        if self.contact.state != "confirm" or not slot:
            return self.my_bookings()
        start = datetime.fromisoformat(slot).astimezone(self.business.tz)
        replaces = self.contact.data.get("replaces")
        appointment = booking.book(self.db, self.business, self.contact, self.contact.name, start, replaces)
        if appointment is None:
            return self.schedule_times(start.date(), "schedule_taken")
        when = format_when(self.lang, start)
        self.go("idle")
        self.notifications.append(f"📅 {when}\n{appointment.name}")
        if replaces:
            self.events.append(("appointment.canceled", {"appointment": {"id": replaces}}))
        self.events.append(("appointment.booked", {"appointment": self.appointment_data(appointment)}))
        return self.reply("schedule_booked", "menu", when=when, name=appointment.name)

    def appointment_data(self, item: Appointment) -> dict:
        zone = self.business.tz
        return {
            "id": item.id,
            "name": item.name,
            "starts_at": item.starts_at.astimezone(zone).isoformat(),
            "ends_at": item.ends_at.astimezone(zone).isoformat(),
        }

    def my_bookings(self) -> list[Reply]:
        self.go("idle")
        items = booking.upcoming(self.db, self.contact)
        if not items:
            names = ["schedule", "menu"] if self.business.appointments.enabled else ["menu"]
            return self.reply("bookings_none", *names)
        options = [Option(f"booking:{item.id}", self.short_when(item)) for item in items]
        return [Reply(self.say("bookings"), [*options, self.option("menu")])]

    def short_when(self, item: Appointment) -> str:
        local = item.starts_at.astimezone(self.business.tz)
        return f"{local:%d/%m} {local:%H:%M}" if self.lang == "pt" else f"{local:%b} {local.day}, {local:%H:%M}"

    def change_booking(self, action: str, appointment_id: int) -> list[Reply]:
        item = self.db.get(Appointment, appointment_id)
        valid = item and item.contact_id == self.contact.id and item.status == "booked"
        if not valid or item.starts_at <= utcnow():
            return self.my_bookings()
        when = format_when(self.lang, item.starts_at.astimezone(self.business.tz))
        if action == "booking":
            options = [
                Option(f"reschedule:{item.id}", self.say("opt_reschedule")),
                Option(f"cancel_booking:{item.id}", self.say("opt_cancel_booking")),
                self.option("menu"),
            ]
            return [Reply(self.say("booking_actions", when=when), options)]
        if action == "reschedule":
            # The old time is only released when the new one is confirmed.
            self.go("schedule", replaces=item.id)
            return self.schedule_days()
        item.status = "canceled"
        self.go("idle")
        self.notifications.append(f"❌ {when}\n{item.name}")
        self.events.append(("appointment.canceled", {"appointment": self.appointment_data(item)}))
        return self.reply("booking_canceled", "menu", when=when)

    # Human handoff

    def waiting_ticket(self) -> Ticket | None:
        """The request this customer is waiting for the team to answer."""
        if self.contact.human_since is None:
            return None
        return self.db.scalar(
            select(Ticket)
            .where(Ticket.contact_id == self.contact.id, Ticket.status == "open")
            .order_by(Ticket.id.desc())
            .limit(1)
        )

    def start_human(self) -> list[Reply]:
        """Ask what it is about first, so the team can answer right away."""
        if ticket := self.waiting_ticket():
            self.go("idle")
            return self.reply("human_waiting", "menu", id=ticket.id, when=self.when_team_answers())
        self.go("describe")
        return self.reply("human_ask")

    def describe(self, text: str, insists: bool) -> list[Reply]:
        if insists:
            # Asked twice: nobody has to explain themselves to reach a person.
            return self.pass_to_team(self.say("human_no_details"))
        if len(" ".join(text.split())) < 8 and not self.contact.data.get("asked_more"):
            self.go("describe", asked_more=True)
            return self.reply("human_short")
        return self.pass_to_team(text)

    def pass_to_team(self, text: str) -> list[Reply]:
        """Register the request and notify the team. The assistant keeps helping until someone answers."""
        if self.waiting_ticket():
            return self.add_details(text)
        ticket = Ticket(contact_id=self.contact.id, description=" ".join(text.split())[:2000])
        self.db.add(ticket)
        self.db.flush()
        self.go("idle")
        self.contact.human_since = utcnow()
        who = self.contact.name or self.contact.address
        self.notifications.append(f"🙋 #{ticket.id} {who}\n{ticket.description[:500]}")
        text = self.say(
            "human_passed", id=ticket.id, description=ticket.description[:300], when=self.when_team_answers()
        )
        return [Reply(text, [Option(f"add_details:{ticket.id}", self.say("opt_add_details")), self.option("menu")])]

    def add_details(self, text: str) -> list[Reply]:
        saved = self.contact.data.get("ticket")
        ticket = self.db.get(Ticket, saved) if saved else self.waiting_ticket()
        self.go("idle")
        if ticket is None or ticket.status != "open":
            return self.pass_to_team(text)
        ticket.description = f"{ticket.description}\n{' '.join(text.split())}"[:6000]
        self.events.append(("ticket.updated", {"ticket": {"id": ticket.id, "description": ticket.description}}))
        return self.reply("details_added", "menu", id=ticket.id)

    def when_team_answers(self) -> str:
        if self.business.is_open():
            return self.say("human_open")
        opening = self.business.next_opening()
        opens = self.say("human_opens", when=format_when(self.lang, opening)) if opening else ""
        return self.say("human_closed", opens=opens)

    def in_human_state(self, text: str, option_id: str | None) -> list[Reply]:
        """Someone is talking to the customer: stay silent, unless they leave or the team vanishes for hours."""
        if option_id == "menu" or (not option_id and leave_intent(text) == "menu"):
            self.contact.human_since = None
            return self.with_menu("menu")
        limit = timedelta(hours=self.business.handoff.return_to_bot_after_hours)
        if utcnow() - (self.contact.human_since or datetime.min.replace(tzinfo=UTC)) > limit:
            return self.with_menu("human_timeout")
        return []

    # Privacy

    def delete_everything(self) -> list[Reply]:
        for item in booking.upcoming(self.db, self.contact):
            when = format_when(self.lang, item.starts_at.astimezone(self.business.tz))
            self.notifications.append(f"❌ {when}")
        for model in (Message, Ticket, Appointment, Usage, Event):
            self.db.execute(delete(model).where(model.contact_id == self.contact.id))
        self.contact.name = ""
        self.contact.human_since = None
        # The contact row itself is removed by the cleanup job, after this reply is delivered.
        self.go("erased")
        self.events.append(("contact.deleted", {}))
        return self.reply("deleted")
