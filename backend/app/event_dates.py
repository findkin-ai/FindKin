"""Strict event dates. A calendar day has no browser time zone."""
from datetime import date, datetime, timezone
import os
import re
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, model_validator
from app.auth import Input
from app.core import now, valid

ZONE = ZoneInfo(os.getenv("FINDKIN_EVENT_ZONE", "Asia/Karachi"))
EARLIEST = date.fromisoformat(os.getenv("FINDKIN_FIRST_EVENT_DATE", "1900-01-01"))


class EventDate(Input):
    event_datetime: AwareDatetime | None = None
    event_time_precision: Literal["EXACT", "DATE_ONLY", "APPROXIMATE", "UNKNOWN"]

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, values):
        if not isinstance(values, dict) or values.get("event_datetime") is None:
            return values
        raw = values["event_datetime"]
        precision = values.get("event_time_precision")
        try:
            if not isinstance(raw, str):
                raise ValueError
            if precision == "EXACT":
                if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-](?:0\d|1[0-3]):[0-5]\d|[+-]14:00)",raw):
                    raise ValueError
                stamp = datetime.fromisoformat(raw).astimezone(timezone.utc)
            else:
                # Accept the original client's UTC-midnight format too.
                if not re.fullmatch(r"\d{4}-\d\d-\d\d(?:T00:00:00(?:\.0+)?(?:Z|\+00:00))?",raw):
                    raise ValueError
                stamp = datetime.fromisoformat(raw[:10]).replace(tzinfo=timezone.utc)
        except (ValueError, OverflowError):
            valid(False, "Enter a valid calendar date and time for the selected precision.", "INVALID_DATE")
        return {**values, "event_datetime": stamp}

    def check(self, kind):
        stamp = self.event_datetime
        if self.event_time_precision == "UNKNOWN":
            valid(stamp is None and kind == "MISSING",
                  "A found report needs the date the person was found." if kind == "FOUND"
                  else "Leave the date empty when selecting Unknown.", "INVALID_DATE")
            return
        valid(stamp is not None, "Select the date of the event.", "INVALID_DATE")
        current = now()
        exact = self.event_time_precision == "EXACT"
        valid(stamp <= current if exact else stamp.date() <= current.astimezone(ZONE).date(),
              "The date and time cannot be in the future.", "FUTURE_DATE")
        day = stamp.astimezone(ZONE).date() if exact else stamp.date()
        valid(day >= EARLIEST, f"Choose a date on or after {EARLIEST.isoformat()}.", "INVALID_DATE")
