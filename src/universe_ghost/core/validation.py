"""Membership event validation for P046 UniverseGhost (SPEC 1.0.0).

Implements :func:`validate_membership`, the T003 validator
(IMPLEMENTATION_PLAN §4.3, §7 P046-T003). It enforces the frozen event
semantics of PROJECT_BOOK §6.1 / §7.1 — nothing else:

- ``ADD`` rows define the *first* membership interval of a symbol;
  ``REENTRY`` rows define a later interval after an ordinary exit.
  Both define a half-open interval ``[valid_from, valid_to)``.
- ``REMOVE`` / ``DELIST`` rows are exit-event records: ``valid_from``
  is the exit-effective day, ``valid_to`` must be empty, and
  ``valid_from`` must equal the previous membership interval's
  ``valid_to``.
- ``DELIST`` is terminal: no interval may start on or after the
  delisting day.
- Two intervals of the same symbol must never overlap on the same day;
  adjacent intervals ``[a, b)`` and ``[b, c)`` do *not* overlap, and day
  ``b`` belongs to the second interval only.
- Any unpaired exit event, duplicate event, or illegal re-entry is
  rejected and must not reach return analysis.

Field-level shape (types, enums, strict ISO dates, per-row
``valid_to > valid_from`` for interval rows, empty ``valid_to`` for
exit rows) is the T002 domain model's job
(:mod:`universe_ghost.domain.models`); this module validates
*cross-row* rules. Dict inputs are first passed through the domain
model so malformed rows surface as located errors instead of raising.

The validator is pure and deterministic: the same input always yields
the same report (errors sorted by row, then code), it never reads the
clock, the filesystem, or the network, and it never imports Oracle
code. Row numbers are 1-based positions in the input sequence, so a
CSV loader that passes rows in file order gets data-row positions
directly (add the header offset when reporting a file line number).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from pydantic import ValidationError as PydanticValidationError

from universe_ghost.domain.models import EventType, MembershipEvent

__all__ = [
    "ValidationError",
    "ValidationReport",
    "validate_membership",
]

# Exit rows (REMOVE/DELIST) are records, not intervals; interval rows
# (ADD/REENTRY) define [valid_from, valid_to). Same-day exit + re-entry
# is legal (adjacent intervals), so the validator must never rely on
# input order between rows that share a date — it sorts per symbol by
# valid_from and pairs exits to intervals by date.
_INTERVAL_EVENTS = (EventType.ADD, EventType.REENTRY)
_EXIT_EVENTS = (EventType.REMOVE, EventType.DELIST)

#: A date that sorts after every real date; used for open intervals.
_FAR_FUTURE: date = date.max


@dataclass(frozen=True)
class ValidationError:
    """One located validation failure.

    ``row`` is the 1-based position of the offending event in the input
    sequence (``None`` when the failure is not tied to a single row,
    e.g. a missing exit record implied by an interval). ``symbol`` and
    ``field`` name the security and column involved where known.
    """

    code: str
    message: str
    symbol: str | None = None
    row: int | None = None
    field: str | None = None


@dataclass(frozen=True)
class ValidationReport:
    """Deterministic result of :func:`validate_membership`.

    ``valid`` is True only when ``errors`` is empty. ``intervals`` holds
    the ADD/REENTRY interval rows of a valid input in deterministic
    order ``(symbol, valid_from, event_type)`` — the exact input T004's
    membership engine consumes. For invalid input ``intervals`` is
    empty: rejected events must not reach return analysis.
    """

    valid: bool
    errors: list[ValidationError] = field(default_factory=list)
    intervals: list[MembershipEvent] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)
    n_events: int = 0

    @property
    def n_intervals(self) -> int:
        """Number of membership intervals (ADD/REENTRY rows)."""
        return len(self.intervals)

    def codes(self) -> list[str]:
        """Sorted error codes (empty for a valid report)."""
        return sorted({error.code for error in self.errors})

    def raise_if_invalid(self) -> None:
        """Raise ``ValueError`` listing every error, or do nothing."""
        if self.valid:
            return
        detail = "; ".join(
            f"[row {error.row}] {error.code}: {error.message}"
            if error.row is not None
            else f"{error.code}: {error.message}"
            for error in self.errors
        )
        raise ValueError(f"invalid membership events: {detail}")


def _coerce_event(raw: object, row: int) -> tuple[MembershipEvent | None, ValidationError | None]:
    """Coerce one input item to a :class:`MembershipEvent`.

    Accepts model instances (used as-is) and plain dicts (validated
    through the frozen T002 model). Anything else, or a dict that fails
    field validation, becomes a located ``INVALID_ROW`` error.
    """
    if isinstance(raw, MembershipEvent):
        return raw, None
    if isinstance(raw, dict):
        try:
            return MembershipEvent.model_validate(raw), None
        except PydanticValidationError as exc:
            parts = []
            bad_field: str | None = None
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"])
                parts.append(f"{loc}: {err['msg']}")
                if bad_field is None:
                    bad_field = loc
            symbol = raw.get("symbol") if isinstance(raw.get("symbol"), str) else None
            return None, ValidationError(
                code="INVALID_ROW",
                message="; ".join(parts),
                symbol=symbol or None,
                row=row,
                field=bad_field,
            )
    return None, ValidationError(
        code="INVALID_ROW",
        message=f"event must be a MembershipEvent or dict, got {type(raw).__name__}",
        row=row,
    )


def validate_membership(events) -> ValidationReport:
    """Validate a sequence of membership events (PROJECT_BOOK §6.1/§7.1).

    ``events`` is an iterable of :class:`MembershipEvent` (or dicts in
    the same shape). Returns a deterministic :class:`ValidationReport`;
    it never raises for invalid *data* (only for a non-iterable input).
    """
    indexed: list[tuple[MembershipEvent, int]] = []
    errors: list[ValidationError] = []
    n_events = 0

    for position, raw in enumerate(events, start=1):
        n_events += 1
        event, error = _coerce_event(raw, position)
        if error is not None:
            errors.append(error)
        else:
            assert event is not None
            indexed.append((event, position))

    # Exact duplicates: the same (symbol, valid_from, valid_to,
    # event_type) twice. A same-day REMOVE + REENTRY pair is NOT a
    # duplicate — the event types differ — and is legal.
    seen: dict[tuple[str, date, date | None, EventType], int] = {}
    for event, row in indexed:
        key = (event.symbol, event.valid_from, event.valid_to, event.event_type)
        if key in seen:
            errors.append(
                ValidationError(
                    code="DUPLICATE_EVENT",
                    message=(
                        f"duplicate {event.event_type.value} row for "
                        f"{event.symbol} on {event.valid_from} "
                        f"(first seen at row {seen[key]})"
                    ),
                    symbol=event.symbol,
                    row=row,
                    field="event_type",
                )
            )
        else:
            seen[key] = row

    # Group per symbol; sort by valid_from (then valid_to, then event
    # type) so same-day rows are handled deterministically regardless
    # of input order.
    by_symbol: dict[str, list[tuple[MembershipEvent, int]]] = {}
    for event, row in indexed:
        by_symbol.setdefault(event.symbol, []).append((event, row))
    for rows in by_symbol.values():
        rows.sort(key=lambda pair: (
            pair[0].valid_from,
            pair[0].valid_to if pair[0].valid_to is not None else _FAR_FUTURE,
            pair[0].event_type.value,
        ))

    valid_intervals: list[MembershipEvent] = []

    for symbol in sorted(by_symbol):
        rows = by_symbol[symbol]
        interval_rows = [(e, r) for e, r in rows if e.event_type in _INTERVAL_EVENTS]
        exit_rows = [(e, r) for e, r in rows if e.event_type in _EXIT_EVENTS]

        # Defensive per-row checks the domain model normally enforces
        # (they can only fire for model_constructed events).
        for event, row in rows:
            if event.event_type in _EXIT_EVENTS and event.valid_to is not None:
                errors.append(
                    ValidationError(
                        code="EXIT_VALID_TO_NOT_EMPTY",
                        message=(
                            f"{event.event_type.value} row for {symbol} must "
                            f"have empty valid_to, got {event.valid_to}"
                        ),
                        symbol=symbol,
                        row=row,
                        field="valid_to",
                    )
                )
            if (
                event.event_type in _INTERVAL_EVENTS
                and event.valid_to is not None
                and event.valid_to <= event.valid_from
            ):
                errors.append(
                    ValidationError(
                        code="INTERVAL_END_NOT_AFTER_START",
                        message=(
                            f"{event.event_type.value} interval for {symbol} "
                            f"has valid_to {event.valid_to} not after "
                            f"valid_from {event.valid_from}"
                        ),
                        symbol=symbol,
                        row=row,
                        field="valid_to",
                    )
                )

        # --- Interval sequence rules ----------------------------------
        # First interval must be ADD; later intervals must be REENTRY.
        for position, (event, row) in enumerate(interval_rows):
            if position == 0 and event.event_type != EventType.ADD:
                errors.append(
                    ValidationError(
                        code="FIRST_INTERVAL_NOT_ADD",
                        message=(
                            f"first interval for {symbol} must be ADD, "
                            f"got {event.event_type.value} "
                            f"from {event.valid_from}"
                        ),
                        symbol=symbol,
                        row=row,
                        field="event_type",
                    )
                )
            elif position > 0 and event.event_type != EventType.REENTRY:
                errors.append(
                    ValidationError(
                        code="ADD_NOT_FIRST",
                        message=(
                            f"interval for {symbol} from {event.valid_from} "
                            f"must be REENTRY after a previous exit, "
                            f"got ADD"
                        ),
                        symbol=symbol,
                        row=row,
                        field="event_type",
                    )
                )

        # Overlap: sorted by start, an interval overlaps the previous
        # one iff it starts before the previous one ends. Adjacent
        # [a, b) and [b, c) do not overlap (start == previous end).
        # An open interval (valid_to None) ends at infinity.
        previous_end: date | None = None
        for event, row in interval_rows:
            if previous_end is not None and event.valid_from < previous_end:
                errors.append(
                    ValidationError(
                        code="OVERLAPPING_INTERVALS",
                        message=(
                            f"interval for {symbol} from {event.valid_from} "
                            f"overlaps the previous interval ending "
                            f"{previous_end}"
                        ),
                        symbol=symbol,
                        row=row,
                        field="valid_from",
                    )
                )
            end = event.valid_to if event.valid_to is not None else _FAR_FUTURE
            if previous_end is None or end > previous_end:
                previous_end = end

        # --- Exit pairing ---------------------------------------------
        # Every closed interval must be closed by exactly one exit row
        # whose valid_from equals the interval's valid_to; every exit
        # row must match such an interval. Pairing is by date, not by
        # input order, so a same-day REMOVE + REENTRY pair works in
        # either file order.
        closed_ends: dict[date, list[int]] = {}
        for index, (event, _row) in enumerate(interval_rows):
            if event.valid_to is not None:
                closed_ends.setdefault(event.valid_to, []).append(index)

        paired_interval: set[int] = set()
        delist_date: date | None = None
        for event, row in exit_rows:
            candidates = closed_ends.get(event.valid_from, [])
            match = next(
                (index for index in candidates if index not in paired_interval),
                None,
            )
            if match is None:
                errors.append(
                    ValidationError(
                        code="UNPAIRED_EXIT",
                        message=(
                            f"{event.event_type.value} for {symbol} on "
                            f"{event.valid_from} matches no preceding "
                            f"membership interval ending on that day"
                        ),
                        symbol=symbol,
                        row=row,
                        field="valid_from",
                    )
                )
            else:
                paired_interval.add(match)
                if event.event_type == EventType.DELIST:
                    if delist_date is None or event.valid_from < delist_date:
                        delist_date = event.valid_from

        for index, (event, row) in enumerate(interval_rows):
            if event.valid_to is not None and index not in paired_interval:
                errors.append(
                    ValidationError(
                        code="UNPAIRED_INTERVAL_END",
                        message=(
                            f"interval for {symbol} ending {event.valid_to} "
                            f"has no matching REMOVE/DELIST row on that day"
                        ),
                        symbol=symbol,
                        row=row,
                        field="valid_to",
                    )
                )

        # --- Delisting is terminal ------------------------------------
        if delist_date is not None:
            for event, row in interval_rows:
                if event.valid_from >= delist_date:
                    errors.append(
                        ValidationError(
                            code="REENTRY_AFTER_DELIST",
                            message=(
                                f"{event.event_type.value} for {symbol} from "
                                f"{event.valid_from} follows DELIST on "
                                f"{delist_date}; delisting is terminal"
                            ),
                            symbol=symbol,
                            row=row,
                            field="event_type",
                        )
                    )

        valid_intervals.extend(event for event, _row in interval_rows)

    errors.sort(key=lambda e: (
        e.row if e.row is not None else 0,
        e.code,
        e.message,
    ))
    valid_intervals.sort(key=lambda e: (
        e.symbol,
        e.valid_from,
        e.valid_to if e.valid_to is not None else _FAR_FUTURE,
        e.event_type.value,
    ))

    is_valid = not errors
    return ValidationReport(
        valid=is_valid,
        errors=errors,
        intervals=valid_intervals if is_valid else [],
        symbols=sorted(by_symbol),
        n_events=n_events,
    )
