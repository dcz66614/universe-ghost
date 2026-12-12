"""Historical membership engine for P046 UniverseGhost (SPEC 1.0.0).

Implements :func:`universe_at` and :func:`build_membership_timeline`
(IMPLEMENTATION_PLAN §4.2, §7 P046-T004) on the frozen semantics of
PROJECT_BOOK §6.1 / §7.1:

- ``ADD`` / ``REENTRY`` rows define a membership interval
  ``[valid_from, valid_to)``; ``REMOVE`` / ``DELIST`` rows are
  exit-event records and are never treated as extra intervals.
- ``date == valid_from`` is included; ``date == valid_to`` is
  excluded. Adjacent intervals ``[a, b)`` and ``[b, c)`` do not
  overlap; day ``b`` belongs to the second interval only.
- Dates are ISO ``YYYY-MM-DD``; no system timezone and no current
  date are ever used to infer membership.

The implementation is written independently from the spec
pseudocode (plain per-symbol sorted interval scan); it does not
import Oracle code. Illegal input — malformed dates, an interval
whose ``valid_to`` does not follow ``valid_from``, a duplicate
interval, or two intervals of one symbol overlapping on the same day
— raises :class:`ValueError` instead of silently returning a wrong
set. Cross-row sequence rules (first interval must be ``ADD``,
exit pairing, delisting is terminal) belong to the T003 validator
(:mod:`universe_ghost.core.validation`); this module enforces only
what membership computation itself can decide.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from pydantic import ValidationError as PydanticValidationError

from universe_ghost.domain.models import EventType, MembershipEvent

__all__ = [
    "IntervalIndex",
    "MembershipChange",
    "build_interval_index",
    "build_membership_timeline",
    "universe_at",
    "universe_at_indexed",
]

_INTERVAL_EVENTS = (EventType.ADD, EventType.REENTRY)

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _coerce_date(value: object) -> date:
    """Accept a strict ISO ``YYYY-MM-DD`` string or a real ``date``."""
    if isinstance(value, date):
        return value
    if isinstance(value, str) and _ISO_DATE_RE.match(value):
        try:
            year, month, day = (int(part) for part in value.split("-"))
            return date(year, month, day)
        except ValueError:
            pass
    raise ValueError(f"date must be ISO YYYY-MM-DD or datetime.date, got {value!r}")


def _coerce_interval(raw: object, position: int) -> MembershipEvent:
    """Coerce one input item to a :class:`MembershipEvent`.

    Accepts model instances (used as-is) and plain dicts (validated
    through the frozen T002 model). Anything else, or a dict that
    fails field validation, raises a located ``ValueError``.
    """
    if isinstance(raw, MembershipEvent):
        return raw
    if isinstance(raw, dict):
        try:
            return MembershipEvent.model_validate(raw)
        except PydanticValidationError as exc:
            parts = "; ".join(
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                for err in exc.errors()
            )
            raise ValueError(f"invalid interval at position {position}: {parts}") from exc
    raise ValueError(
        f"interval at position {position} must be a MembershipEvent "
        f"or dict, got {type(raw).__name__}"
    )


def _index_intervals(intervals) -> dict[str, list[MembershipEvent]]:
    """Validate interval rows and group them per symbol, sorted by start.

    Only ``ADD`` / ``REENTRY`` rows are kept — ``REMOVE`` / ``DELIST``
    rows are exit records, not intervals (PROJECT_BOOK §6.1). Raises
    ``ValueError`` on a duplicate interval, an interval whose
    ``valid_to`` does not follow ``valid_from``, or two intervals of
    one symbol overlapping on the same day. Adjacent intervals
    (``[a, b)`` followed by ``[b, c)``) are legal and do not overlap.
    """
    if intervals is None:
        raise ValueError("intervals must be an iterable of membership events, got None")
    try:
        items = list(intervals)
    except TypeError as exc:
        raise ValueError(
            f"intervals must be an iterable of membership events, "
            f"got {type(intervals).__name__}"
        ) from exc

    by_symbol: dict[str, list[MembershipEvent]] = {}
    seen: set[tuple[str, date, date | None, EventType]] = set()
    for position, raw in enumerate(items, start=1):
        event = _coerce_interval(raw, position)
        if event.event_type not in _INTERVAL_EVENTS:
            # Exit-event record: used for validation and display, never
            # as an extra membership interval.
            continue
        key = (event.symbol, event.valid_from, event.valid_to, event.event_type)
        if key in seen:
            raise ValueError(
                f"duplicate {event.event_type.value} interval for "
                f"{event.symbol} on {event.valid_from} (position {position})"
            )
        seen.add(key)
        if event.valid_to is not None and event.valid_to <= event.valid_from:
            raise ValueError(
                f"interval for {event.symbol} has valid_to "
                f"{event.valid_to} not after valid_from {event.valid_from} "
                f"(position {position})"
            )
        by_symbol.setdefault(event.symbol, []).append(event)

    for symbol, rows in by_symbol.items():
        rows.sort(key=lambda e: (
            e.valid_from,
            e.valid_to if e.valid_to is not None else date.max,
            e.event_type.value,
        ))
        previous_end: date | None = None
        for event in rows:
            if previous_end is not None and event.valid_from < previous_end:
                raise ValueError(
                    f"intervals for {symbol} overlap on "
                    f"{event.valid_from}: interval starting "
                    f"{event.valid_from} begins before the previous "
                    f"interval ends {previous_end}"
                )
            end = event.valid_to if event.valid_to is not None else date.max
            if previous_end is None or end > previous_end:
                previous_end = end
    return by_symbol


def universe_at(query_date, intervals) -> set[str]:
    """Return the member set on ``query_date`` (PROJECT_BOOK §7.1).

    ``query_date`` is an ISO ``YYYY-MM-DD`` string or a
    :class:`datetime.date`. ``intervals`` is an iterable of
    :class:`MembershipEvent` (or dicts in the same shape); only
    ``ADD`` / ``REENTRY`` rows define intervals. Membership is the
    half-open rule ``valid_from <= date < valid_to`` (an empty
    ``valid_to`` means open-ended). Illegal input raises
    ``ValueError``; it is never silently mapped to a wrong set.

    This builds the interval index on every call. Callers that
    query many dates against the same intervals (e.g. one full
    analysis) should build the index once with
    :func:`build_interval_index` and reuse it through
    :func:`universe_at_indexed` instead — same result, one
    validation pass.
    """
    return universe_at_indexed(query_date, build_interval_index(intervals))


class IntervalIndex:
    """A validated, per-symbol interval index, built once.

    Returned by :func:`build_interval_index`; the index holds the
    sorted ``ADD`` / ``REENTRY`` intervals per symbol, with the
    same duplicate / overlap validation as :func:`_index_intervals`
    (the build step raises ``ValueError`` on illegal input).
    Querying through :func:`universe_at_indexed` never rebuilds
    or revalidates it. The index is treated as immutable by its
    users; it is not part of the frozen input contract.
    """

    __slots__ = ("by_symbol",)

    def __init__(self, by_symbol: dict[str, list[MembershipEvent]]) -> None:
        self.by_symbol = by_symbol


def build_interval_index(intervals) -> IntervalIndex:
    """Validate ``intervals`` once and return a reusable index.

    Accepts the same shapes as :func:`universe_at` (model
    instances or dicts); only ``ADD`` / ``REENTRY`` rows become
    intervals. Raises ``ValueError`` on illegal input, exactly
    as :func:`universe_at` does for a single query.
    """
    return IntervalIndex(_index_intervals(intervals))


def universe_at_indexed(query_date, index: IntervalIndex) -> set[str]:
    """Return the member set on ``query_date`` from a built index.

    Identical semantics to :func:`universe_at` (half-open
    ``valid_from <= date < valid_to``, open-ended when
    ``valid_to`` is empty) but without rebuilding the index:
    ``index`` must come from :func:`build_interval_index`.
    """
    if not isinstance(index, IntervalIndex):
        raise ValueError(
            "index must be an IntervalIndex from "
            "build_interval_index, got "
            f"{type(index).__name__}"
        )
    day = _coerce_date(query_date)
    by_symbol = index.by_symbol
    active: set[str] = set()
    for symbol, rows in by_symbol.items():
        for event in rows:
            if event.valid_from > day:
                break
            if event.valid_to is None or day < event.valid_to:
                active.add(symbol)
                break
    return active


@dataclass(frozen=True)
class MembershipChange:
    """One row of the membership-change (entry/exit) table.

    ``date`` is the day the event takes effect, ``symbol`` the
    security, ``event_type`` the frozen ``ADD`` / ``REENTRY`` /
    ``REMOVE`` / ``DELIST`` value, ``members_before`` /
    ``members_after`` the universe size immediately before / after
    this event is applied (events sharing a day are applied
    exit-first, then in file order, so the counts step through the
    day), and ``source_row`` the 1-based position of the event in
    the input sequence — the same numbering the T003 validator
    reports.
    """

    date: date
    symbol: str
    event_type: EventType
    members_before: int
    members_after: int
    source_row: int


def build_membership_timeline(events) -> list[MembershipChange]:
    """Build the membership-change timeline (PROJECT_BOOK §9.2 item 6).

    ``events`` is an iterable of :class:`MembershipEvent` (or dicts
    in the same shape), in file order. The timeline is sorted by
    effective date — exits before entries within a day, then file
    order — and carries the member count before / after each event
    plus the source row, for the UI timeline and the entry/exit
    table. An ``ADD`` / ``REENTRY`` adds its symbol on
    ``valid_from``; a ``REMOVE`` / ``DELIST`` removes it on
    ``valid_from``. Illegal input — an event adding a symbol that
    is already a member, an exit for a symbol that is not a member,
    or a day whose resulting member set disagrees with
    :func:`universe_at` — raises ``ValueError`` instead of
    producing a silently wrong table. Full sequence rules (first
    interval ``ADD``, exit pairing, delisting terminal) are the
    T003 validator's job; callers should validate first.
    """
    if events is None:
        raise ValueError("events must be an iterable of membership events, got None")
    try:
        items = list(events)
    except TypeError as exc:
        raise ValueError(
            f"events must be an iterable of membership events, "
            f"got {type(events).__name__}"
        ) from exc

    indexed: list[tuple[MembershipEvent, int]] = [
        (_coerce_interval(raw, position), position)
        for position, raw in enumerate(items, start=1)
    ]
    # Chronological order. Within a day, exit rows apply before entry
    # rows: a same-day REMOVE + REENTRY pair (either file order — the
    # fixture lists REENTRY before REMOVE) must step the count down
    # and back up, never add a symbol that is still counted as a
    # member. Input (file) order breaks remaining ties within a day.
    indexed.sort(key=lambda pair: (
        pair[0].valid_from,
        0 if pair[0].event_type not in _INTERVAL_EVENTS else 1,
        pair[1],
    ))

    intervals = [event for event, _ in indexed]
    # One index for the whole timeline: the per-day consistency
    # check below queries it once per distinct day instead of
    # rebuilding it each time (same result, same validation).
    interval_index = build_interval_index(intervals)
    timeline: list[MembershipChange] = []
    current: set[str] = set()
    for index, (event, source_row) in enumerate(indexed):
        members_before = len(current)
        if event.event_type in _INTERVAL_EVENTS:
            if event.symbol in current:
                raise ValueError(
                    f"{event.event_type.value} for {event.symbol} on "
                    f"{event.valid_from} (row {source_row}) adds a symbol "
                    f"that is already a member"
                )
            current.add(event.symbol)
        else:
            if event.symbol not in current:
                raise ValueError(
                    f"{event.event_type.value} for {event.symbol} on "
                    f"{event.valid_from} (row {source_row}) exits a symbol "
                    f"that is not a member"
                )
            current.discard(event.symbol)
        timeline.append(
            MembershipChange(
                date=event.valid_from,
                symbol=event.symbol,
                event_type=event.event_type,
                members_before=members_before,
                members_after=len(current),
                source_row=source_row,
            )
        )
        # After the last event of a day, the running set must equal the
        # interval computation for that day; anything else means the
        # events and the intervals disagree (e.g. a closed interval
        # with no matching exit row).
        is_last_of_day = (
            index + 1 == len(indexed)
            or indexed[index + 1][0].valid_from != event.valid_from
        )
        if is_last_of_day and current != universe_at_indexed(
            event.valid_from, interval_index
        ):
            raise ValueError(
                f"membership on {event.valid_from} after applying that "
                f"day's events disagrees with the interval computation; "
                f"events are inconsistent (unpaired interval end?)"
            )
    return timeline
