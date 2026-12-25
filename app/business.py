"""Loads and validates config/business.yaml, the only file a business has to edit."""

from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.settings import get_settings

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class Strict(BaseModel):
    # A typo in the file must be an error, not a silently ignored option.
    model_config = ConfigDict(extra="forbid")


class Plan(Strict):
    name: str = Field(min_length=1)
    price: str = Field(min_length=1)
    description: str = ""


class Faq(Strict):
    question: str = Field(min_length=3)
    answer: str = Field(min_length=1)


class Appointments(Strict):
    enabled: bool = True
    duration_minutes: int = Field(default=60, ge=5, le=480)
    min_notice_hours: float = Field(default=2, ge=0)
    max_days_ahead: int = Field(default=30, ge=1, le=365)


class Handoff(Strict):
    return_to_bot_after_hours: float = Field(default=12, gt=0)


class Privacy(Strict):
    retention_days: int = Field(default=180, ge=1)


class Business(Strict):
    company: str = Field(min_length=1)
    assistant_name: str = Field(min_length=1)
    language: Literal["pt", "en"] = "pt"
    timezone: str = "America/Sao_Paulo"
    about: str = ""
    services: list[str] = []
    plans: list[Plan] = []
    hours: dict[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"], list[str]] = {}
    closed_dates: list[date] = []
    appointments: Appointments = Appointments()
    handoff: Handoff = Handoff()
    privacy: Privacy = Privacy()
    faq: list[Faq] = []

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except Exception as error:
            raise ValueError(f"unknown timezone: {value}") from error
        return value

    @model_validator(mode="after")
    def valid_hours(self) -> "Business":
        for day, ranges in self.hours.items():
            previous_end = time.min
            for start, end in map(parse_range, ranges):
                if start >= end or start < previous_end:
                    raise ValueError(f"hours.{day}: ranges must be in order and not overlap")
                previous_end = end
        if self.appointments.enabled and not any(self.hours.values()):
            raise ValueError("appointments need opening hours; fill in hours or disable appointments")
        return self

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def now(self) -> datetime:
        return datetime.now(self.tz)

    def ranges_on(self, day: date) -> list[tuple[time, time]]:
        if day in self.closed_dates:
            return []
        return [parse_range(value) for value in self.hours.get(WEEKDAYS[day.weekday()], [])]

    def is_open(self, moment: datetime | None = None) -> bool:
        if not self.hours:
            return True
        local = (moment or self.now()).astimezone(self.tz)
        return any(start <= local.time() < end for start, end in self.ranges_on(local.date()))

    def next_opening(self, moment: datetime | None = None) -> datetime | None:
        local = (moment or self.now()).astimezone(self.tz)
        for offset in range(60):
            day = local.date() + timedelta(days=offset)
            for start, _ in self.ranges_on(day):
                opening = datetime.combine(day, start, self.tz)
                if opening > local:
                    return opening
        return None


def parse_range(value: str) -> tuple[time, time]:
    try:
        start, end = value.split("-")
        return time.fromisoformat(start.strip()), time.fromisoformat(end.strip())
    except ValueError as error:
        raise ValueError(f'invalid hours "{value}"; use "08:00-18:00"') from error


@lru_cache
def get_business() -> Business:
    path = get_settings().business_file
    with open(path, encoding="utf-8") as file:
        return Business.model_validate(yaml.safe_load(file))
