"""Unit tests for the T003 membership event validator.

Covers PROJECT_BOOK §6.1 / §7.1 frozen event semantics and
IMPLEMENTATION_PLAN §4.3 / §7 P046-T003: every legal/illegal event
shape, exit pairing, overlap, re-entry, delisting termination, the
half-open boundary (``valid_to`` day excluded, adjacent intervals do
not overlap), duplicate rows, and error location (row / symbol /
field). The full synthetic_40 fixture (T002) must validate clean.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest

from universe_ghost.core.validation import (
    ValidationReport,
    validate_membership,
)
from universe_ghost.domain.models import EventType, MembershipEvent

# --- Helpers -------------------------------------------------------------


def ev(symbol, valid_from, valid_to, event_type):
    """Build one MembershipEvent from plain values."""
    return MembershipEvent.model_validate(
        {
            "symbol": symbol,
            "valid_from": valid_from,
            "valid_to": valid_to,
            "event_type": event_type,
        }
    )


def codes(report):
    return report.codes()


def rows_for(report, code):
    return [e.row for e in report.errors if e.code == code]


def _in_interval(intervals, symbol, day):
    """Half-open membership check, test-local (T004 owns universe_at)."""
    return any(
        i.symbol == symbol
        and i.valid_from <= day
        and (i.valid_to is None or day < i.valid_to)
        for i in intervals
    )


# --- Legal inputs --------------------------------------------------------


def test_single_open_add_is_valid():
    report = validate_membership([ev("AAA", "2020-01-01", None, "ADD")])
    assert report.valid
    assert report.errors == []
    assert report.n_events == 1
    assert report.n_intervals == 1
    assert report.symbols == ["AAA"]
    assert report.intervals[0].event_type == EventType.ADD


def test_closed_add_with_paired_remove_is_valid():
    events = [
        ev("AAA", "2020-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-30", None, "REMOVE"),
    ]
    report = validate_membership(events)
    assert report.valid
    assert report.n_intervals == 1


def test_closed_add_with_paired_delist_is_valid():
    events = [
        ev("BBB", "2018-01-01", "2024-03-31", "ADD"),
        ev("BBB", "2024-03-31", None, "DELIST"),
    ]
    report = validate_membership(events)
    assert report.valid


def test_spec_three_day_example_is_valid():
    """PROJECT_BOOK §8.1 membership table (AAA/ BBB / CCC)."""
    events = [
        ev("AAA", "2020-01-01", "2020-01-03", "ADD"),
        ev("AAA", "2020-01-03", None, "REMOVE"),
        ev("BBB", "2020-01-01", None, "ADD"),
        ev("CCC", "2020-01-02", None, "ADD"),
    ]
    report = validate_membership(events)
    assert report.valid
    assert report.n_intervals == 3
    assert report.symbols == ["AAA", "BBB", "CCC"]


def test_same_day_remove_then_reentry_adjacent_is_valid():
    """Adjacent [a, b) + [b, c): REMOVE and REENTRY share day b."""
    events = [
        ev("AAA", "2020-01-01", "2020-07-01", "ADD"),
        ev("AAA", "2020-07-01", None, "REMOVE"),
        ev("AAA", "2020-07-01", None, "REENTRY"),
    ]
    report = validate_membership(events)
    assert report.valid
    assert report.n_intervals == 2


def test_same_day_reentry_before_remove_in_file_order_is_valid():
    """Same pair as above, but the file lists REENTRY before REMOVE.

    The synthetic_40 fixture is sorted (symbol, valid_from,
    event_type), so REENTRY sorts before REMOVE on a shared day; the
    validator must pair by date, never by file order.
    """
    events = [
        ev("AAA", "2020-01-01", "2020-07-01", "ADD"),
        ev("AAA", "2020-07-01", None, "REENTRY"),
        ev("AAA", "2020-07-01", None, "REMOVE"),
    ]
    report = validate_membership(events)
    assert report.valid
    assert report.n_intervals == 2


def test_reentry_after_gap_is_valid():
    events = [
        ev("AAA", "2020-01-01", "2020-04-01", "ADD"),
        ev("AAA", "2020-04-01", None, "REMOVE"),
        ev("AAA", "2020-11-02", None, "REENTRY"),
    ]
    report = validate_membership(events)
    assert report.valid
    assert report.n_intervals == 2


def test_valid_to_day_excluded_and_adjacent_day_included():
    """Boundary rule (§7.1): date == valid_to is excluded from the
    first interval; date == valid_from of the next interval is in it."""
    events = [
        ev("AAA", "2020-01-01", "2020-07-01", "ADD"),
        ev("AAA", "2020-07-01", None, "REMOVE"),
        ev("AAA", "2020-07-01", None, "REENTRY"),
    ]
    report = validate_membership(events)
    assert report.valid
    boundary = date(2020, 7, 1)
    assert _in_interval(report.intervals, "AAA", date(2020, 6, 30))
    assert _in_interval(report.intervals, "AAA", boundary)
    # Day b belongs to exactly the second interval, not the first.
    assert report.intervals[0].valid_to == boundary
    assert not (
        report.intervals[0].valid_from <= boundary
        and report.intervals[0].valid_to is not None
        and boundary < report.intervals[0].valid_to
    )
    assert not _in_interval(report.intervals, "AAA", date(2019, 12, 31))


def test_empty_input_is_valid():
    report = validate_membership([])
    assert report.valid
    assert report.errors == []
    assert report.n_events == 0
    assert report.n_intervals == 0


def test_synthetic_40_fixture_validates_clean():
    """The whole T002 fixture (40 symbols, ADD/REENTRY/REMOVE/DELIST,
    adjacent and gap re-entries) must pass the validator."""
    path = (
        Path(__file__).resolve().parents[2]
        / "fixtures"
        / "synthetic_40"
        / "universe_membership.csv"
    )
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) > 0
    events = [MembershipEvent.model_validate(row) for row in rows]
    report = validate_membership(events)
    assert report.valid, report.errors
    assert report.symbols == [f"SYN{i:02d}" for i in range(1, 41)]
    assert report.n_events == len(rows)


def test_deterministic_report_for_same_input():
    events = [
        ev("AAA", "2020-01-01", "2020-07-01", "ADD"),
        ev("AAA", "2020-07-01", None, "REMOVE"),
        ev("AAA", "2020-07-01", None, "REENTRY"),
        ev("BBB", "2020-01-01", None, "ADD"),
    ]
    first = validate_membership(events)
    second = validate_membership(list(events))
    assert first == second
    # Input order must not change the verdict or the intervals.
    shuffled = validate_membership(list(reversed(events)))
    assert shuffled.valid == first.valid
    assert shuffled.intervals == first.intervals


# --- Illegal inputs ------------------------------------------------------


def test_first_interval_reentry_rejected():
    report = validate_membership([ev("AAA", "2020-01-01", None, "REENTRY")])
    assert not report.valid
    assert codes(report) == ["FIRST_INTERVAL_NOT_ADD"]
    assert report.intervals == []  # rejected: nothing reaches analysis
    error = report.errors[0]
    assert error.row == 1 and error.symbol == "AAA"
    assert error.field == "event_type"


def test_add_after_exit_must_be_reentry():
    events = [
        ev("AAA", "2020-01-01", "2020-04-01", "ADD"),
        ev("AAA", "2020-04-01", None, "REMOVE"),
        ev("AAA", "2020-11-02", None, "ADD"),  # must be REENTRY
    ]
    report = validate_membership(events)
    assert not report.valid
    assert codes(report) == ["ADD_NOT_FIRST"]
    assert rows_for(report, "ADD_NOT_FIRST") == [3]


def test_overlapping_intervals_rejected():
    """Second interval starts before the first one ends."""
    events = [
        ev("AAA", "2020-01-01", "2020-07-01", "ADD"),
        ev("AAA", "2020-06-30", None, "REENTRY"),
    ]
    report = validate_membership(events)
    assert not report.valid
    assert "OVERLAPPING_INTERVALS" in codes(report)
    assert rows_for(report, "OVERLAPPING_INTERVALS") == [2]


def test_reentry_while_inside_open_interval_rejected():
    events = [
        ev("AAA", "2020-01-01", None, "ADD"),
        ev("AAA", "2020-06-01", None, "REENTRY"),
    ]
    report = validate_membership(events)
    assert not report.valid
    assert "OVERLAPPING_INTERVALS" in codes(report)


def test_interval_closed_without_exit_row_rejected():
    """ADD has valid_to but no REMOVE/DELIST on that day."""
    events = [ev("AAA", "2020-01-01", "2020-06-30", "ADD")]
    report = validate_membership(events)
    assert not report.valid
    assert codes(report) == ["UNPAIRED_INTERVAL_END"]
    assert rows_for(report, "UNPAIRED_INTERVAL_END") == [1]
    assert report.errors[0].field == "valid_to"


def test_unpaired_remove_with_no_interval_rejected():
    report = validate_membership([ev("AAA", "2020-06-30", None, "REMOVE")])
    assert not report.valid
    assert codes(report) == ["UNPAIRED_EXIT"]
    assert report.errors[0].row == 1
    assert report.errors[0].symbol == "AAA"


def test_remove_date_must_match_interval_end():
    """REMOVE on 2020-06-29 does not close an interval ending 06-30."""
    events = [
        ev("AAA", "2020-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-29", None, "REMOVE"),
    ]
    report = validate_membership(events)
    assert not report.valid
    assert "UNPAIRED_EXIT" in codes(report)
    assert "UNPAIRED_INTERVAL_END" in codes(report)
    assert rows_for(report, "UNPAIRED_EXIT") == [2]
    assert rows_for(report, "UNPAIRED_INTERVAL_END") == [1]


def test_duplicate_event_rejected():
    row = ev("AAA", "2020-01-01", None, "ADD")
    report = validate_membership([row, row])
    assert not report.valid
    # The duplicate is located at row 2. The second copy is also a
    # second ADD and overlaps the first, so those codes legitimately
    # fire as well; DUPLICATE_EVENT is the primary finding.
    assert "DUPLICATE_EVENT" in codes(report)
    assert rows_for(report, "DUPLICATE_EVENT") == [2]
    assert report.errors[0].field == "event_type"


def test_duplicate_exit_row_rejected():
    """Two REMOVE rows for the same interval end: the second is unpaired."""
    events = [
        ev("AAA", "2020-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-30", None, "REMOVE"),
        ev("AAA", "2020-06-30", None, "REMOVE"),
    ]
    report = validate_membership(events)
    assert not report.valid
    assert "DUPLICATE_EVENT" in codes(report)
    assert "UNPAIRED_EXIT" in codes(report)


def test_reentry_after_delist_same_day_rejected():
    events = [
        ev("BBB", "2018-01-01", "2024-03-31", "ADD"),
        ev("BBB", "2024-03-31", None, "DELIST"),
        ev("BBB", "2024-03-31", None, "REENTRY"),
    ]
    report = validate_membership(events)
    assert not report.valid
    assert "REENTRY_AFTER_DELIST" in codes(report)
    assert rows_for(report, "REENTRY_AFTER_DELIST") == [3]


def test_reentry_after_delist_later_rejected():
    events = [
        ev("BBB", "2018-01-01", "2024-03-31", "ADD"),
        ev("BBB", "2024-03-31", None, "DELIST"),
        ev("BBB", "2025-01-01", None, "REENTRY"),
    ]
    report = validate_membership(events)
    assert not report.valid
    assert "REENTRY_AFTER_DELIST" in codes(report)


def test_add_after_delist_rejected():
    events = [
        ev("BBB", "2018-01-01", "2024-03-31", "ADD"),
        ev("BBB", "2024-03-31", None, "DELIST"),
        ev("BBB", "2025-01-01", None, "ADD"),
    ]
    report = validate_membership(events)
    assert not report.valid
    assert "REENTRY_AFTER_DELIST" in codes(report)


def test_exit_after_delist_is_unpaired():
    """DELIST already consumed the interval end; a later REMOVE has
    no interval to close."""
    events = [
        ev("BBB", "2018-01-01", "2024-03-31", "ADD"),
        ev("BBB", "2024-03-31", None, "DELIST"),
        ev("BBB", "2025-01-01", None, "REMOVE"),
    ]
    report = validate_membership(events)
    assert not report.valid
    assert "UNPAIRED_EXIT" in codes(report)


def test_errors_are_located_and_sorted_by_row():
    """Several bad rows: every error carries symbol + row, sorted."""
    events = [
        ev("AAA", "2020-06-30", None, "REMOVE"),  # row 1: unpaired
        ev("BBB", "2020-01-01", None, "REENTRY"),  # row 2: not ADD
        ev("CCC", "2020-01-01", "2020-06-30", "ADD"),  # row 3: no exit
    ]
    report = validate_membership(events)
    assert not report.valid
    assert [e.row for e in report.errors] == [1, 2, 3]
    assert all(e.symbol is not None for e in report.errors)
    assert {e.symbol for e in report.errors} == {"AAA", "BBB", "CCC"}


def test_invalid_dict_row_reports_row_and_field():
    """Dict inputs go through the T002 model; a bad date is a located
    INVALID_ROW error, not an exception."""
    events = [
        {"symbol": "AAA", "valid_from": "2020-01-01",
         "valid_to": None, "event_type": "ADD"},
        {"symbol": "AAA", "valid_from": "2020-13-01",
         "valid_to": None, "event_type": "ADD"},
    ]
    report = validate_membership(events)
    assert not report.valid
    assert codes(report) == ["INVALID_ROW"]
    assert report.errors[0].row == 2
    assert report.errors[0].field == "valid_from"


def test_exit_row_with_valid_to_in_dict_is_invalid_row():
    events = [
        {"symbol": "AAA", "valid_from": "2020-01-01",
         "valid_to": "2020-06-30", "event_type": "ADD"},
        {"symbol": "AAA", "valid_from": "2020-06-30",
         "valid_to": "2020-06-30", "event_type": "REMOVE"},
    ]
    report = validate_membership(events)
    assert not report.valid
    # The REMOVE row is rejected at the field level (row 2). Because
    # it never becomes an event, the ADD interval ending 2020-06-30
    # is also left without a paired exit — that consequence is correct.
    assert "INVALID_ROW" in codes(report)
    assert rows_for(report, "INVALID_ROW") == [2]
    assert "UNPAIRED_INTERVAL_END" in codes(report)


def test_raise_if_invalid_lists_errors():
    report = validate_membership([ev("AAA", "2020-06-30", None, "REMOVE")])
    with pytest.raises(ValueError, match="UNPAIRED_EXIT"):
        report.raise_if_invalid()


def test_raise_if_invalid_is_quiet_for_valid_input():
    report = validate_membership([ev("AAA", "2020-01-01", None, "ADD")])
    assert isinstance(report, ValidationReport)
    report.raise_if_invalid()  # must not raise
