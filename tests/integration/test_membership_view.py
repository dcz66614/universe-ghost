"""Integration tests for the P046-T009 membership view (SPEC 1.0.0).

Tests the member timeline figure (``ui/charts.py``) and the
entry/exit table + drill-down logic (``ui/components.py``) against
the 40-security synthetic fixture
``fixtures/synthetic_40/universe_membership.csv`` (74 event rows).

The tests load the fixture CSV themselves (``csv`` + the frozen
``MembershipEvent`` model) in order to build the already-loaded
data objects the UI functions accept; the UI modules under test
never parse CSV (see ``test_ui_modules_do_not_import_io``). No
browser is started: only chart data (``fig.data``) and component
logic are exercised. Timeline bars are checked item by item
against the CSV intervals, including the half-open boundary rule
(PROJECT_BOOK §7.1: ``valid_from`` included, ``valid_to``
excluded) and the adjacent-interval / gap cases in the fixture.
"""

from __future__ import annotations

import csv
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from universe_ghost.core.membership import build_membership_timeline, universe_at
from universe_ghost.domain.models import EventType, MembershipEvent
from universe_ghost.ui import charts
from universe_ghost.ui import components
from universe_ghost.ui.charts import (
    EVENT_MARKERS,
    build_membership_timeline_figure,
    membership_intervals,
)
from universe_ghost.ui.components import (
    TABLE_COLUMNS,
    changes_to_dataframe,
    changes_to_rows,
    filter_membership_changes,
    symbol_detail,
)

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic_40"
MEMBERSHIP_CSV = FIXTURE_DIR / "universe_membership.csv"

#: Display end passed to the figure: open-ended intervals are drawn
#: up to this day (the returns panel ends 2021-12-31).
DISPLAY_END = date(2021, 12, 31)


def load_fixture_events() -> list[MembershipEvent]:
    """Read the fixture CSV into loaded MembershipEvent objects."""
    with MEMBERSHIP_CSV.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows, "fixture membership CSV must not be empty"
    return [MembershipEvent.model_validate(row) for row in rows]


def load_fixture_rows() -> list[dict]:
    """Raw fixture rows in file order (1-based source_row == index)."""
    with MEMBERSHIP_CSV.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def events():
    return load_fixture_events()


@pytest.fixture(scope="module")
def changes(events):
    return build_membership_timeline(events)


# ---------------------------------------------------------------------------
# Helpers to read plotted data back out of the figure (no rendering).
# ---------------------------------------------------------------------------


def figure_bars(figure):
    """Return [(symbol, start_date, end_date)] for the bar trace."""
    (bar,) = [trace for trace in figure.data if trace.name == "membership"]
    bars = []
    for symbol, base, width_ms in zip(bar.y, bar.base, bar.x):
        start = base.date() if isinstance(base, datetime) else date.fromisoformat(
            str(base)[:10]
        )
        end = start + timedelta(milliseconds=int(width_ms))
        bars.append((symbol, start, end))
    return bars


def figure_markers(figure):
    """Return {event_type: [(symbol, event_date)]} for marker traces."""
    markers: dict[str, list] = {}
    for trace in figure.data:
        if trace.name == "membership":
            continue
        points = []
        for symbol, point in zip(trace.y, trace.x):
            day = point.date() if isinstance(point, datetime) else date.fromisoformat(
                str(point)[:10]
            )
            points.append((symbol, day))
        markers[trace.name] = points
    return markers


# ---------------------------------------------------------------------------
# Timeline figure: item-by-item agreement with the CSV intervals.
# ---------------------------------------------------------------------------


def test_timeline_bars_match_csv_intervals_item_by_item(events):
    figure = build_membership_timeline_figure(events, display_end=DISPLAY_END)
    expected = sorted(
        (
            row["symbol"],
            date.fromisoformat(row["valid_from"]),
            date.fromisoformat(row["valid_to"])
            if row["valid_to"]
            else DISPLAY_END,
        )
        for row in load_fixture_rows()
        if row["event_type"] in ("ADD", "REENTRY")
    )
    plotted = sorted(figure_bars(figure))
    assert plotted == expected


def test_timeline_bar_count_is_interval_count(events):
    figure = build_membership_timeline_figure(events, display_end=DISPLAY_END)
    # 74 fixture rows minus 18 REMOVE minus 6 DELIST = 50 intervals.
    assert len(figure_bars(figure)) == 50
    assert len(membership_intervals(events)) == 50


def test_timeline_covers_all_40_symbols(events):
    figure = build_membership_timeline_figure(events, display_end=DISPLAY_END)
    symbols = {symbol for symbol, _, _ in figure_bars(figure)}
    assert symbols == {f"SYN{i:02d}" for i in range(1, 41)}
    assert len(symbols) == 40
    # First symbol at the top of the y axis.
    assert list(figure.layout.yaxis.categoryarray) == list(
        reversed(sorted(symbols))
    )


def test_timeline_boundary_days(events):
    figure = build_membership_timeline_figure(events, display_end=DISPLAY_END)
    bars = figure_bars(figure)
    by_symbol = {}
    for symbol, start, end in bars:
        by_symbol.setdefault(symbol, []).append((start, end))

    # Adjacent intervals [a, b) and [b, c): the first bar ends exactly
    # on the boundary day and the second starts exactly on it —
    # the boundary day belongs to the second interval only.
    assert by_symbol["SYN09"] == [
        (date(2020, 1, 1), date(2020, 7, 1)),
        (date(2020, 7, 1), DISPLAY_END),
    ]
    assert by_symbol["SYN39"] == [
        (date(2020, 2, 3), date(2020, 12, 1)),
        (date(2020, 12, 1), DISPLAY_END),
    ]
    # Gap case: REMOVE then REENTRY months later — no bar spans the gap.
    assert by_symbol["SYN29"] == [
        (date(2020, 1, 1), date(2020, 4, 1)),
        (date(2020, 11, 2), DISPLAY_END),
    ]
    # DELIST closes the interval on the delist day (valid_to excluded).
    assert by_symbol["SYN17"] == [(date(2020, 1, 1), date(2020, 10, 1))]
    # Late joiner starts on its ADD day.
    assert by_symbol["SYN21"] == [(date(2020, 6, 1), DISPLAY_END)]
    # Long-term survivor: single open interval from day one.
    assert by_symbol["SYN01"] == [(date(2020, 1, 1), DISPLAY_END)]


def test_timeline_event_markers_match_csv_events(events):
    figure = build_membership_timeline_figure(events, display_end=DISPLAY_END)
    markers = figure_markers(figure)
    assert set(markers) == {"ADD", "REENTRY", "REMOVE", "DELIST"}
    expected: dict[str, list] = {}
    for row in load_fixture_rows():
        expected.setdefault(row["event_type"], []).append(
            (row["symbol"], date.fromisoformat(row["valid_from"]))
        )
    for event_type, points in expected.items():
        assert sorted(markers[event_type]) == sorted(points)
    # Per-type counts from the fixture.
    assert {name: len(points) for name, points in markers.items()} == {
        "ADD": 40,
        "REENTRY": 10,
        "REMOVE": 18,
        "DELIST": 6,
    }
    # Same-day multiple changes: 2020-07-01 carries 4 REMOVEs + 4 REENTRYs.
    day_points = [
        point
        for points in markers.values()
        for point in points
        if point[1] == date(2020, 7, 1)
    ]
    assert len(day_points) == 8
    # DELIST markers sit on the delist day, the interval's valid_to.
    assert ("SYN17", date(2020, 10, 1)) in markers["DELIST"]
    assert ("SYN37", date(2021, 6, 1)) in markers["DELIST"]


def test_timeline_marker_styles_are_distinct():
    styles = {
        event_type: EVENT_MARKERS[event_type] for event_type in EventType
    }
    assert len({style[0] for style in styles.values()}) == 4
    assert len({style[1] for style in styles.values()}) == 4


def test_timeline_default_display_end_is_latest_event_date(events):
    figure = build_membership_timeline_figure(events)
    bars = {(symbol, start): end for symbol, start, end in figure_bars(figure)}
    # Every open-ended interval ends at the default display end
    # (the latest date in the fixture events, 2021-06-01).
    open_intervals = [
        row for row in membership_intervals(events) if row["end"] is None
    ]
    assert len(open_intervals) == 26  # 50 intervals minus 24 closed ones
    for row in open_intervals:
        assert bars[(row["symbol"], row["start"])] == date(2021, 6, 1)
    # A closed interval that happens to end on the same day keeps its
    # own end date (SYN37/38 close 2021-06-01); it is not "open".
    assert bars[("SYN37", date(2020, 1, 1))] == date(2021, 6, 1)


def test_timeline_rejects_empty_events_and_early_display_end(events):
    with pytest.raises(ValueError):
        build_membership_timeline_figure([])
    with pytest.raises(ValueError):
        build_membership_timeline_figure(events, display_end=date(2019, 1, 1))


def test_timeline_figure_has_no_external_urls(events):
    figure = build_membership_timeline_figure(events, display_end=DISPLAY_END)
    payload = figure.to_json()
    assert "http://" not in payload
    assert "https://" not in payload


def test_timeline_xaxis_is_explicit_date_axis(events):
    """Regression for GPT R1 P1-R1-01: the bar trace carries date
    bases with millisecond durations while the event markers carry
    dates. With no explicit axis type Plotly infers a linear axis
    from the numeric durations, the axis renders raw milliseconds
    (0, 10B, 20B, …) and the datetime markers never appear. The
    rendered axis must be a date axis, and every marker trace must
    share that same date coordinate system."""
    figure = build_membership_timeline_figure(events, display_end=DISPLAY_END)
    assert figure.layout.xaxis.type == "date"
    # The serialized figure (what the browser receives) must carry
    # the date type too, not rely on client-side inference.
    assert '"type":"date"' in figure.to_json().replace(" ", "")
    # Every trace must sit on that same x axis (default "x"), never
    # on a secondary axis the date type would not govern.
    for trace in figure.data:
        assert trace.xaxis in (None, "x"), trace.name
    # Every event-marker trace plots datetimes on that axis.
    marker_names = {event_type.value for event_type in EventType}
    marker_traces = [
        trace for trace in figure.data if trace.name in marker_names
    ]
    assert {trace.name for trace in marker_traces} == {
        "ADD",
        "REENTRY",
        "REMOVE",
        "DELIST",
    }
    for trace in marker_traces:
        assert trace.x, f"{trace.name} marker trace is empty"
        assert all(isinstance(point, datetime) for point in trace.x)
    # The membership bar trace bases are datetimes on the same axis.
    bar_trace = next(trace for trace in figure.data if trace.name == "membership")
    assert all(isinstance(point, datetime) for point in bar_trace.base)
    # Bar widths are millisecond durations on the date axis: each
    # width must equal (end - start) in ms for the CSV interval it
    # draws, so a unit regression (seconds/days) fails here.
    expected_widths = sorted(
        int(
            (
                datetime.combine(end, datetime.min.time())
                - datetime.combine(start, datetime.min.time())
            ).total_seconds()
            * 1000
        )
        for _, start, end in figure_bars(figure)
    )
    assert sorted(int(width) for width in bar_trace.x) == expected_widths
    # Markers must be visible, not merely present in the data.
    for trace in marker_traces:
        assert trace.visible in (None, True), trace.name


# ---------------------------------------------------------------------------
# Entry/exit table: rows, source rows, member counts.
# ---------------------------------------------------------------------------


def test_changes_table_has_one_row_per_fixture_event(changes):
    assert len(changes) == 74
    rows = changes_to_rows(changes)
    assert len(rows) == 74
    assert sorted(row["source_row"] for row in rows) == list(range(1, 75))


def test_changes_table_rows_match_source_csv_rows(changes):
    raw = load_fixture_rows()
    for row in changes_to_rows(changes):
        source = raw[row["source_row"] - 1]
        assert row["date"] == source["valid_from"]
        assert row["symbol"] == source["symbol"]
        assert row["event_type"] == source["event_type"]


def test_changes_table_member_counts_step_by_one(changes):
    rows = changes_to_rows(changes)
    previous_after = 0
    for row in rows:
        assert row["members_before"] == previous_after
        step = {"ADD": 1, "REENTRY": 1, "REMOVE": -1, "DELIST": -1}[
            row["event_type"]
        ]
        assert row["members_after"] == row["members_before"] + step
        previous_after = row["members_after"]
    # Final universe: 40 minus 4 removed (SYN13-16) minus 4 delisted
    # (SYN17-20) minus 4 removed (SYN25-28) minus 2 delisted (SYN37-38).
    assert rows[-1]["members_after"] == 26


def test_changes_table_counts_agree_with_universe_at(events, changes):
    rows = changes_to_rows(changes)
    by_day: dict[str, int] = {}
    for row in rows:
        by_day[row["date"]] = row["members_after"]
    assert by_day["2020-01-01"] == len(universe_at("2020-01-01", events)) == 30
    assert by_day["2020-07-01"] == len(universe_at("2020-07-01", events)) == 36
    assert by_day["2021-06-01"] == len(universe_at("2021-06-01", events)) == 26


def test_changes_dataframe_columns_and_empty_shape(changes):
    frame = changes_to_dataframe(changes)
    assert list(frame.columns) == TABLE_COLUMNS
    assert len(frame) == 74
    empty = changes_to_dataframe([])
    assert list(empty.columns) == TABLE_COLUMNS
    assert len(empty) == 0


# ---------------------------------------------------------------------------
# Filtering (date / symbol / event type).
# ---------------------------------------------------------------------------


def test_filter_by_symbol(changes):
    assert len(filter_membership_changes(changes, symbol="SYN17")) == 2
    assert len(filter_membership_changes(changes, symbol="SYN29")) == 3
    assert filter_membership_changes(changes, symbol="XXXX") == []


def test_filter_by_event_type(changes):
    assert len(filter_membership_changes(changes, event_type="DELIST")) == 6
    assert len(filter_membership_changes(changes, event_type="REMOVE")) == 18
    assert len(filter_membership_changes(changes, event_type="REENTRY")) == 10
    assert len(filter_membership_changes(changes, event_type=EventType.ADD)) == 40


def test_filter_by_date_is_inclusive_on_both_ends(changes):
    # 2020-10-01: exactly the 4 DELISTs; both bounds inclusive.
    day = filter_membership_changes(
        changes, start_date="2020-10-01", end_date="2020-10-01"
    )
    assert len(day) == 4
    assert {row.symbol for row in day} == {"SYN17", "SYN18", "SYN19", "SYN20"}
    # 2020-07-01: 4 REMOVEs + 4 REENTRYs.
    assert (
        len(
            filter_membership_changes(
                changes, start_date=date(2020, 7, 1), end_date=date(2020, 7, 1)
            )
        )
        == 8
    )
    with pytest.raises(ValueError):
        filter_membership_changes(
            changes, start_date="2020-07-02", end_date="2020-07-01"
        )
    with pytest.raises(ValueError):
        filter_membership_changes(changes, event_type="BOGUS")


def test_filter_combined_symbol_and_type(changes):
    rows = filter_membership_changes(
        changes, symbol="SYN09", event_type="REENTRY"
    )
    assert len(rows) == 1
    assert rows[0].date == date(2020, 7, 1)
    rows = filter_membership_changes(
        changes, symbol="SYN09", event_type=EventType.REMOVE
    )
    assert len(rows) == 1


# ---------------------------------------------------------------------------
# Drill-down: click a security -> its intervals and events.
# ---------------------------------------------------------------------------


def test_symbol_detail_gap_security(events, changes):
    detail = symbol_detail(events, changes, "SYN29")
    assert detail["symbol"] == "SYN29"
    assert detail["intervals"] == [
        {
            "symbol": "SYN29",
            "start": date(2020, 1, 1),
            "end": date(2020, 4, 1),
            "event_type": EventType.ADD,
        },
        {
            "symbol": "SYN29",
            "start": date(2020, 11, 2),
            "end": None,
            "event_type": EventType.REENTRY,
        },
    ]
    assert [row.event_type for row in detail["events"]] == [
        EventType.ADD,
        EventType.REMOVE,
        EventType.REENTRY,
    ]
    assert detail["coverage"] is None


def test_symbol_detail_survivor_and_unknown(events, changes):
    detail = symbol_detail(events, changes, "SYN01")
    assert len(detail["intervals"]) == 1
    assert detail["intervals"][0]["end"] is None
    assert len(detail["events"]) == 1
    unknown = symbol_detail(events, changes, "XXXX")
    assert unknown["intervals"] == []
    assert unknown["events"] == []
    assert unknown["coverage"] is None


def test_symbol_detail_carries_caller_supplied_coverage(events, changes):
    coverage = {"SYN29": {"member_days": 100, "missing_days": 0}}
    detail = symbol_detail(events, changes, "SYN29", coverage=coverage)
    assert detail["coverage"] == {"member_days": 100, "missing_days": 0}


# ---------------------------------------------------------------------------
# Module boundaries: UI never touches the CSV loader.
# ---------------------------------------------------------------------------


def test_ui_modules_do_not_import_io():
    import os
    import re
    import subprocess

    import_pattern = re.compile(
        r"^\s*(from\s+universe_ghost\.io\b|import\s+universe_ghost\.io\b)",
        re.MULTILINE,
    )
    for module in (charts, components):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert not import_pattern.search(source), module.__file__
        assert "csv_loader" not in source
    # Importing the UI modules must not pull the io package in.
    # This is verified in a fresh interpreter: in this pytest process
    # ``universe_ghost.io`` is already loaded by the CSV I/O tests
    # (pytest collects and imports every test module first), so
    # asserting on this process's ``sys.modules`` would couple the
    # assertion to collection order. A fresh process proves the real
    # property: importing the UI modules alone does not load io.
    repo_root = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo_root / "src")
    probe = (
        "import sys; "
        "import universe_ghost.ui.charts, universe_ghost.ui.components; "
        "assert 'universe_ghost.io' not in sys.modules, "
        "'importing UI pulled in universe_ghost.io'; "
        "assert 'universe_ghost.io.csv_loader' not in sys.modules, "
        "'importing UI pulled in universe_ghost.io.csv_loader'"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
