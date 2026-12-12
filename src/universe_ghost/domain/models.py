"""Domain models for P046 UniverseGhost (SPEC 1.0.0, PROJECT_BOOK §6).

Frozen input contract (do not change column names or semantics):

- ``universe_membership.csv``: ``symbol, valid_from, valid_to, event_type``.
  ``ADD`` / ``REENTRY`` rows define a membership interval
  ``[valid_from, valid_to)``; ``REMOVE`` / ``DELIST`` rows are exit-event
  records whose ``valid_from`` is the exit-effective day and whose
  ``valid_to`` must be empty.
- ``returns.csv``: ``date, symbol, total_return``. ``(date, symbol)`` is
  unique; ``total_return`` must be a finite number >= -1.0.
- ``manifest.json``: see :mod:`universe_ghost.domain.schemas`.

These models validate *field-level* shape only (types, enums, ISO dates,
per-row bounds). Cross-row rules (interval overlap, exit pairing,
re-entry legality, duplicate keys) belong to the T003 validator, not here.
"""

from __future__ import annotations

import math
import re
from datetime import date
from enum import Enum

from pydantic import BaseModel, BeforeValidator, ConfigDict, field_validator, model_validator
from typing_extensions import Annotated

__all__ = [
    "EventType",
    "IsoDate",
    "OptionalIsoDate",
    "MembershipEvent",
    "DailyReturn",
]

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_iso_date(value: object) -> date:
    """Accept only ISO ``YYYY-MM-DD`` strings (or a real ``date``).

    Pydantic's default date parsing is lenient (it accepts e.g.
    ``20200101``); the frozen contract requires strict ISO format, so
    anything that is not an exact ``YYYY-MM-DD`` string is rejected.
    """
    if isinstance(value, date):
        return value
    if isinstance(value, str) and _ISO_DATE_RE.match(value):
        try:
            year, month, day = (int(part) for part in value.split("-"))
            return date(year, month, day)
        except ValueError:
            pass
    raise ValueError(f"date must be ISO YYYY-MM-DD, got {value!r}")


#: A date field that only accepts strict ISO ``YYYY-MM-DD`` input.
IsoDate = Annotated[date, BeforeValidator(_parse_iso_date)]


def _parse_optional_iso_date(value: object) -> date | None:
    """ISO date or empty (CSV empty ``valid_to`` means open-ended)."""
    if value is None:
        return None
    if isinstance(value, str) and value.strip() == "":
        return None
    return _parse_iso_date(value)


#: An optional date field that only accepts strict ISO ``YYYY-MM-DD``
#: input; an empty string (as read from CSV) means ``None``.
OptionalIsoDate = Annotated[date | None, BeforeValidator(_parse_optional_iso_date)]


def _non_empty_symbol(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("symbol must be a string")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("symbol must not be empty")
    return cleaned


NonEmptySymbol = Annotated[str, BeforeValidator(_non_empty_symbol)]


class EventType(str, Enum):
    """Membership event types (PROJECT_BOOK §6.1, frozen)."""

    ADD = "ADD"
    REENTRY = "REENTRY"
    REMOVE = "REMOVE"
    DELIST = "DELIST"


class MembershipEvent(BaseModel):
    """One row of ``universe_membership.csv``.

    - ``ADD``: first entry into the universe; defines ``[valid_from,
      valid_to)``.
    - ``REENTRY``: re-entry after a previous exit; defines
      ``[valid_from, valid_to)``.
    - ``REMOVE``: ordinary exit; ``valid_from`` is the exit-effective day,
      ``valid_to`` must be empty (``None``).
    - ``DELIST``: delisting; same shape as ``REMOVE``, and terminal
      (no re-entry afterwards — enforced by the T003 validator).
    """

    model_config = ConfigDict(extra="forbid")

    symbol: NonEmptySymbol
    valid_from: IsoDate
    valid_to: OptionalIsoDate = None
    event_type: EventType

    @model_validator(mode="after")
    def _check_valid_to(self) -> "MembershipEvent":
        # Cross-field rule: needs event_type + valid_from, both of which
        # are validated before this model-level check runs.
        if self.event_type in (EventType.REMOVE, EventType.DELIST):
            if self.valid_to is not None:
                raise ValueError(
                    f"{self.event_type.value} rows must have empty valid_to, "
                    f"got {self.valid_to!r}"
                )
        if self.event_type in (EventType.ADD, EventType.REENTRY) and self.valid_to is not None:
            if self.valid_to <= self.valid_from:
                raise ValueError(
                    "valid_to must be strictly after valid_from for "
                    f"{self.event_type.value} rows, got "
                    f"[{self.valid_from}, {self.valid_to})"
                )
        return self

    def is_interval_row(self) -> bool:
        """True for ADD/REENTRY rows, which define a membership interval."""
        return self.event_type in (EventType.ADD, EventType.REENTRY)

    def is_exit_row(self) -> bool:
        """True for REMOVE/DELIST rows, which are exit-event records."""
        return self.event_type in (EventType.REMOVE, EventType.DELIST)


class DailyReturn(BaseModel):
    """One row of ``returns.csv``.

    ``total_return`` is a single-day simple return as a decimal
    (``0.01`` = 1%). ``-1.0`` means wealth went to zero. Missing returns
    are never represented as ``0`` — a missing row is simply absent.
    """

    model_config = ConfigDict(extra="forbid")

    date: IsoDate
    symbol: NonEmptySymbol
    total_return: float

    @field_validator("total_return")
    @classmethod
    def _check_total_return(cls, value: float) -> float:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(f"total_return must be a number, got {value!r}")
        value = float(value)
        if not math.isfinite(value):
            raise ValueError(f"total_return must be finite, got {value!r}")
        if value < -1.0:
            raise ValueError(
                f"total_return must be >= -1.0, got {value!r}"
            )
        return value
