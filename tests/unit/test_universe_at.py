"""Unit tests for the T004 historical membership engine.

Covers PROJECT_BOOK §7.1 / §8.1 and IMPLEMENTATION_PLAN §4.2 / §7
P046-T004: half-open interval boundaries (``valid_from`` included,
``valid_to`` excluded), adjacent intervals, re-entry, same-day
changes, open intervals, empty input, the three-day hand-worked
example, illegal-input rejection, the membership-change timeline,
and a day-by-day parity check of all 30 Oracle scenarios against
``tests/fixtures/oracle_expected.json`` (read as JSON only — this
test never imports Oracle code).
"""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

import pytest

from universe_ghost.core.membership import (
    MembershipChange,
    build_membership_timeline,
    universe_at,
)
from universe_ghost.core.validation import validate_membership
from universe_ghost.domain.models import EventType, MembershipEvent

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "fixtures" / "synthetic_40"
EXPECTED = REPO_ROOT / "tests" / "fixtures" / "oracle_expected.json"


# --- Helpers ------------------------------------------------------------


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


def load_fixture_intervals():
    """Validated ADD/REENTRY intervals of the synthetic_40 fixture."""
    with open(FIXTURES / "universe_membership.csv", newline="") as handle:
        events = [MembershipEvent.model_validate(row) for row in csv.DictReader(handle)]
    report = validate_membership(events)
    assert report.valid, f"fixture must validate clean: {report.errors}"
    return report.intervals, events


# --- Half-open boundaries ----------------------------------------------


def test_start_day_included():
    intervals = [ev("AAA", "2020-01-01", "2020-01-03", "ADD")]
    assert universe_at("2020-01-01", intervals) == {"AAA"}
    assert universe_at(date(2020, 1, 1), intervals) == {"AAA"}


def test_end_day_excluded():
    intervals = [ev("AAA", "2020-01-01", "2020-01-03", "ADD")]
    assert universe_at("2020-01-02", intervals) == {"AAA"}
    assert universe_at("2020-01-03", intervals) == set()


def test_open_interval_has_no_end():
    intervals = [ev("BBB", "2018-01-01", None, "ADD")]
    assert universe_at("2018-01-01", intervals) == {"BBB"}
    assert universe_at("2030-12-31", intervals) == {"BBB"}


def test_before_start_day_excluded():
    intervals = [ev("CCC", "2020-07-01", None, "ADD")]
    assert universe_at("2020-06-30", intervals) == set()
    assert universe_at("2020-07-01", intervals) == {"CCC"}


def test_adjacent_intervals_do_not_overlap():
    # [a, b) and [b, c): day b belongs to the second interval only.
    intervals = [
        ev("AAA", "2018-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-30", "2021-01-01", "REENTRY"),
    ]
    assert universe_at("2020-06-29", intervals) == {"AAA"}
    assert universe_at("2020-06-30", intervals) == {"AAA"}
    assert universe_at("2020-12-31", intervals) == {"AAA"}
    assert universe_at("2021-01-01", intervals) == set()


def test_reentry_after_ordinary_exit():
    intervals = [
        ev("AAA", "2018-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-30", None, "REMOVE"),
        ev("AAA", "2021-01-01", "2022-01-01", "REENTRY"),
    ]
    assert universe_at("2020-06-30", intervals) == set()
    assert universe_at("2020-12-31", intervals) == set()
    assert universe_at("2021-01-01", intervals) == {"AAA"}
    assert universe_at("2022-01-01", intervals) == set()


def test_same_day_change():
    # Two symbols change on the same day; the day belongs to the new set.
    intervals = [
        ev("AAA", "2020-01-01", "2020-01-03", "ADD"),
        ev("BBB", "2020-01-01", None, "ADD"),
        ev("CCC", "2020-01-03", None, "ADD"),
    ]
    assert universe_at("2020-01-02", intervals) == {"AAA", "BBB"}
    assert universe_at("2020-01-03", intervals) == {"BBB", "CCC"}


def test_empty_input():
    assert universe_at("2020-01-01", []) == set()
    assert universe_at("2020-01-01", ()) == set()


def test_exit_rows_are_not_extra_intervals():
    # REMOVE / DELIST rows must not add membership (PROJECT_BOOK §6.1).
    intervals = [
        ev("AAA", "2018-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-30", None, "REMOVE"),
        ev("BBB", "2018-01-01", "2024-03-31", "ADD"),
        ev("BBB", "2024-03-31", None, "DELIST"),
    ]
    assert universe_at("2020-06-30", intervals) == {"BBB"}
    assert universe_at("2024-03-31", intervals) == set()
    assert universe_at("2024-03-30", intervals) == {"BBB"}


def test_dict_intervals_accepted():
    intervals = [
        {
            "symbol": "AAA",
            "valid_from": "2020-01-01",
            "valid_to": "2020-01-03",
            "event_type": "ADD",
        }
    ]
    assert universe_at("2020-01-02", intervals) == {"AAA"}


# --- Three-day hand-worked example (PROJECT_BOOK §8.1) ------------------


THREE_DAY = [
    ev("AAA", "2020-01-01", "2020-01-03", "ADD"),
    ev("AAA", "2020-01-03", None, "REMOVE"),
    ev("BBB", "2020-01-01", None, "ADD"),
    ev("CCC", "2020-01-02", None, "ADD"),
]


def test_three_day_hand_example():
    assert universe_at("2020-01-01", THREE_DAY) == {"AAA", "BBB"}
    assert universe_at("2020-01-02", THREE_DAY) == {"AAA", "BBB", "CCC"}
    assert universe_at("2020-01-03", THREE_DAY) == {"BBB", "CCC"}
    # Static snapshot pool: U(2020-01-03) held for the whole window.
    assert universe_at("2020-01-03", THREE_DAY) == {"BBB", "CCC"}


# --- Illegal input must raise, never silently return a wrong set --------


def test_overlapping_intervals_raise():
    intervals = [
        ev("AAA", "2020-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-01", None, "REENTRY"),
    ]
    with pytest.raises(ValueError, match="overlap"):
        universe_at("2020-06-15", intervals)


def test_duplicate_interval_raises():
    intervals = [
        ev("AAA", "2020-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-01-01", "2020-06-30", "ADD"),
    ]
    with pytest.raises(ValueError, match="duplicate"):
        universe_at("2020-02-01", intervals)


def test_malformed_date_raises():
    intervals = [ev("AAA", "2020-01-01", None, "ADD")]
    with pytest.raises(ValueError, match="ISO"):
        universe_at("2020-13-01", intervals)
    with pytest.raises(ValueError, match="ISO"):
        universe_at("20200101", intervals)
    with pytest.raises(ValueError, match="ISO"):
        universe_at(20200101, intervals)


def test_malformed_interval_row_raises():
    with pytest.raises(ValueError):
        universe_at("2020-01-01", [{"symbol": "AAA", "valid_from": "not-a-date"}])
    with pytest.raises(ValueError):
        universe_at("2020-01-01", [42])
    with pytest.raises(ValueError):
        universe_at("2020-01-01", None)


def test_open_interval_followed_by_second_interval_raises():
    # An open interval never ends, so a later interval must overlap it.
    intervals = [
        ev("AAA", "2020-01-01", None, "ADD"),
        ev("AAA", "2021-01-01", None, "REENTRY"),
    ]
    with pytest.raises(ValueError, match="overlap"):
        universe_at("2021-06-01", intervals)


# --- Membership-change timeline -----------------------------------------


def test_timeline_three_day_example():
    timeline = build_membership_timeline(THREE_DAY)
    # Chronological order; the REMOVE row (file row 2) takes effect
    # last, on 2020-01-03.
    assert [c.source_row for c in timeline] == [1, 3, 4, 2]
    # (date, symbol, event_type, before, after)
    assert timeline[0] == MembershipChange(
        date=date(2020, 1, 1), symbol="AAA", event_type=EventType.ADD,
        members_before=0, members_after=1, source_row=1,
    )
    assert timeline[1] == MembershipChange(
        date=date(2020, 1, 1), symbol="BBB", event_type=EventType.ADD,
        members_before=1, members_after=2, source_row=3,
    )
    assert timeline[2] == MembershipChange(
        date=date(2020, 1, 2), symbol="CCC", event_type=EventType.ADD,
        members_before=2, members_after=3, source_row=4,
    )
    assert timeline[3] == MembershipChange(
        date=date(2020, 1, 3), symbol="AAA", event_type=EventType.REMOVE,
        members_before=3, members_after=2, source_row=2,
    )


def test_timeline_same_day_remove_and_reentry():
    events = [
        ev("AAA", "2018-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-30", None, "REMOVE"),
        ev("AAA", "2020-06-30", "2021-01-01", "REENTRY"),
    ]
    timeline = build_membership_timeline(events)
    assert len(timeline) == 3
    assert timeline[1].event_type == EventType.REMOVE
    assert (timeline[1].members_before, timeline[1].members_after) == (1, 0)
    assert timeline[2].event_type == EventType.REENTRY
    assert (timeline[2].members_before, timeline[2].members_after) == (0, 1)


def test_timeline_same_day_reentry_listed_before_remove():
    # Same pair, but the file lists REENTRY before REMOVE (as the
    # synthetic_40 fixture does for SYN09 rows 11/12): the exit
    # must still apply first or the re-entry would see the symbol
    # as already a member.
    events = [
        ev("AAA", "2018-01-01", "2020-06-30", "ADD"),
        ev("AAA", "2020-06-30", "2021-01-01", "REENTRY"),
        ev("AAA", "2020-06-30", None, "REMOVE"),
    ]
    timeline = build_membership_timeline(events)
    assert [c.event_type for c in timeline] == [
        EventType.ADD, EventType.REMOVE, EventType.REENTRY,
    ]
    assert [c.source_row for c in timeline] == [1, 3, 2]
    assert (timeline[1].members_before, timeline[1].members_after) == (1, 0)
    assert (timeline[2].members_before, timeline[2].members_after) == (0, 1)


def test_timeline_sorted_by_date_not_file_order():
    events = [
        ev("CCC", "2020-01-02", None, "ADD"),
        ev("AAA", "2020-01-01", "2020-01-03", "ADD"),
        ev("AAA", "2020-01-03", None, "REMOVE"),
        ev("BBB", "2020-01-01", None, "ADD"),
    ]
    timeline = build_membership_timeline(events)
    assert [c.symbol for c in timeline] == ["AAA", "BBB", "CCC", "AAA"]
    assert [c.date for c in timeline] == [
        date(2020, 1, 1), date(2020, 1, 1),
        date(2020, 1, 2), date(2020, 1, 3),
    ]
    assert [c.source_row for c in timeline] == [2, 4, 1, 3]


def test_timeline_unpaired_exit_raises():
    events = [ev("AAA", "2020-01-03", None, "REMOVE")]
    with pytest.raises(ValueError, match="not a member"):
        build_membership_timeline(events)


def test_timeline_duplicate_add_raises():
    events = [
        ev("AAA", "2020-01-01", None, "ADD"),
        ev("AAA", "2020-01-02", None, "ADD"),
    ]
    # Illegal twice: the second ADD overlaps the open first interval,
    # and the end-of-day consistency check raises on that overlap.
    with pytest.raises(ValueError, match="overlap"):
        build_membership_timeline(events)


def test_timeline_empty_input():
    assert build_membership_timeline([]) == []


def test_timeline_matches_universe_at_every_day():
    # After the last event of each day, the running set must equal the
    # interval computation for that day (checked inside the function,
    # re-verified here from the outside on the full fixture).
    intervals, events = load_fixture_intervals()
    timeline = build_membership_timeline(events)
    assert len(timeline) == len(events) == 74
    days = sorted({c.date for c in timeline})
    for day in days:
        last = [c for c in timeline if c.date == day][-1]
        assert last.members_after == len(universe_at(day, intervals))


# --- Oracle parity: 30 scenarios, day-by-day member sets -----------------


def test_oracle_parity_all_scenarios_daily_members():
    """Every scenario's daily PIT set and snapshot static set (§8.3).

    Reads only ``tests/fixtures/oracle_expected.json``; no Oracle
    code is imported. 30 scenarios, 4,094 daily PIT sets + 30
    snapshot static sets = 4,124 set comparisons.
    """
    intervals, _events = load_fixture_intervals()
    expected = json.loads(EXPECTED.read_text())
    scenarios = expected["scenarios"]
    assert len(scenarios) == 30, f"expected 30 scenarios, got {len(scenarios)}"
    compared = 0
    mismatches: list[str] = []
    for scenario_id in sorted(scenarios):
        scenario = scenarios[scenario_id]
        for record in scenario["daily"]:
            got = universe_at(record["date"], intervals)
            want = set(record["pit_members"])
            compared += 1
            if got != want:
                mismatches.append(
                    f"{scenario_id} {record['date']}: got {sorted(got)}, "
                    f"want {sorted(want)}"
                )
        got_static = universe_at(scenario["snapshot_date"], intervals)
        want_static = set(scenario["static_members"])
        compared += 1
        if got_static != want_static:
            mismatches.append(
                f"{scenario_id} snapshot {scenario['snapshot_date']}: "
                f"got {sorted(got_static)}, want {sorted(want_static)}"
            )
    assert not mismatches, "; ".join(mismatches[:5])
    want_total = sum(len(s["daily"]) for s in scenarios.values()) + len(scenarios)
    assert compared == want_total == 4124, f"compared {compared} day-sets"


# ------------------------------------------------------------------
# Interval-index reuse — FIX-PERF-01
# ------------------------------------------------------------------

from universe_ghost.core.membership import (  # noqa: E402
    build_interval_index,
    universe_at_indexed,
)


def test_interval_index_matches_universe_at():
    intervals = [
        ev("AAA", "2020-01-01", "2020-01-03", "ADD"),
        ev("BBB", "2018-01-01", None, "ADD"),
        ev("CCC", "2020-06-30", "2021-01-01", "ADD"),
        ev("AAA", "2020-06-30", "2021-01-01", "REENTRY"),
    ]
    index = build_interval_index(intervals)
    for day in (
        "2019-12-31",
        "2020-01-01",
        "2020-01-02",
        "2020-01-03",
        "2020-06-29",
        "2020-06-30",
        "2020-07-01",
        "2021-01-01",
        "2030-12-31",
    ):
        assert universe_at_indexed(day, index) == universe_at(
            day, intervals
        )


def test_interval_index_rejects_bad_input():
    with pytest.raises(ValueError):
        build_interval_index([{"symbol": "AAA", "valid_from": "2020-13-01", "event_type": "ADD"}])


def test_universe_at_indexed_rejects_non_index():
    intervals = [ev("AAA", "2020-01-01", "2020-01-03", "ADD")]
    with pytest.raises(ValueError):
        universe_at_indexed("2020-01-01", intervals)
