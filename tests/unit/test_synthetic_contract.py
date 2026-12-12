"""Contract tests for the T002 synthetic generator (PROJECT_BOOK §8.2).

Checks: fixed-seed determinism (byte-identical regeneration, and the
committed fixtures match a fresh run), the 40-symbol coverage list,
member-day completeness of the legal fixtures, and that the
invalid-by-design error examples actually carry their defects.

The membership reconstruction used here is a small independent loop
written for the test only; it is not production code and the T005
Oracle remains the authoritative independent check.
"""

import csv
import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import pytest

from universe_ghost.domain.models import DailyReturn, MembershipEvent
from universe_ghost.domain.schemas import (
    INPUT_SCHEMA_ID,
    manifest_from_file,
)
from universe_ghost.synthetic.generator import (
    COVERAGE,
    DEFAULT_SEED,
    PANEL_END,
    PANEL_START,
    SCENARIOS,
    SYMBOLS,
    build_membership_events,
    build_returns,
    coverage_summary,
    generate_all,
    generate_error_examples,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic_40"

EXPECTED_FILES = (
    "universe_membership.csv",
    "returns.csv",
    "manifest.json",
    "scenarios.json",
)


def _read_csv(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _member_days(events):
    """(date, symbol) pairs that are members, from ADD/REENTRY intervals."""
    intervals = defaultdict(list)
    for event in events:
        if event.is_interval_row():
            intervals[event.symbol].append((event.valid_from, event.valid_to))
    days = set()
    day = PANEL_START
    from datetime import timedelta

    while day < PANEL_END:
        if day.weekday() < 5:
            for symbol, spans in intervals.items():
                if any(start <= day and (end is None or day < end) for start, end in spans):
                    days.add((day, symbol))
        day += timedelta(days=1)
    return days


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --- Fixture presence and schema validity --------------------------------


def test_fixture_files_exist():
    for name in EXPECTED_FILES:
        assert (FIXTURES / name).is_file(), f"missing fixture {name}"


def test_membership_csv_parses_as_schema_models():
    rows = _read_csv(FIXTURES / "universe_membership.csv")
    events = [MembershipEvent.model_validate(row) for row in rows]
    assert len(events) == 74
    assert {event.symbol for event in events} == set(SYMBOLS)
    assert Counter(e.event_type.value for e in events) == {
        "ADD": 40,
        "REENTRY": 10,
        "REMOVE": 18,
        "DELIST": 6,
    }


def test_returns_csv_parses_as_schema_models():
    rows = _read_csv(FIXTURES / "returns.csv")
    returns = [DailyReturn.model_validate(row) for row in rows]
    assert len(returns) == 15606
    assert len({(r.date, r.symbol) for r in returns}) == len(returns)
    assert all(math.isfinite(r.total_return) and r.total_return >= -1.0 for r in returns)


def test_manifest_valid_and_hashes_match_csvs():
    manifest = manifest_from_file(FIXTURES / "manifest.json")
    assert manifest.schema == INPUT_SCHEMA_ID
    assert manifest.return_basis == "total_return"
    assert manifest.delisting_returns_included == "unknown"
    raw = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    assert raw["sha256"]["universe_membership.csv"] == _sha256(FIXTURES / "universe_membership.csv")
    assert raw["sha256"]["returns.csv"] == _sha256(FIXTURES / "returns.csv")
    assert raw["generator"]["seed"] == DEFAULT_SEED
    assert raw["generator"]["symbols"] == 40


# --- Determinism ------------------------------------------------------------


def test_regeneration_is_byte_identical(tmp_path):
    first = generate_all(tmp_path / "a")
    second = generate_all(tmp_path / "b")
    assert first["sha256"] == second["sha256"]
    for name in EXPECTED_FILES:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_committed_fixtures_match_fresh_generation(tmp_path):
    generate_all(tmp_path / "fresh")
    for name in EXPECTED_FILES:
        assert _sha256(tmp_path / "fresh" / name) == _sha256(FIXTURES / name), name


def test_different_seed_changes_output(tmp_path):
    generate_all(tmp_path / "seeded", seed=1)
    assert _sha256(tmp_path / "seeded" / "returns.csv") != _sha256(FIXTURES / "returns.csv")


# --- 40-symbol coverage (PROJECT_BOOK §8.2) --------------------------------


def test_coverage_checklist_matches_generator_plan():
    summary = coverage_summary()
    assert set(summary) == set(COVERAGE)
    for category, symbols in COVERAGE.items():
        assert summary[category] == sorted(symbols), category
    assert len(set().union(*COVERAGE.values())) == 40


def test_all_event_types_present_and_delist_is_terminal():
    events = build_membership_events()
    by_symbol = defaultdict(list)
    for event in events:
        by_symbol[event.symbol].append(event)
    assert {e.event_type.value for e in events} == {"ADD", "REENTRY", "REMOVE", "DELIST"}
    for symbol in COVERAGE["delist"]:
        last = max(by_symbol[symbol], key=lambda e: e.valid_from)
        assert last.event_type.value == "DELIST"
        assert not any(
            e.valid_from > last.valid_from for e in by_symbol[symbol]
        ), symbol


def test_adjacent_boundaries_exist():
    events = build_membership_events()
    by_symbol = defaultdict(list)
    for event in events:
        by_symbol[event.symbol].append(event)
    adjacent = 0
    for symbol in COVERAGE["adjacent_boundary"]:
        spans = sorted(
            (e.valid_from, e.valid_to)
            for e in by_symbol[symbol]
            if e.is_interval_row()
        )
        assert len(spans) == 2
        assert spans[0][1] == spans[1][0], symbol  # [a,b) + [b,c)
        assert any(
            e.event_type.value == "REENTRY" and e.valid_from == spans[0][1]
            for e in by_symbol[symbol]
        ), symbol
        adjacent += 1
    assert adjacent == 6


def test_same_day_multiple_changes_exist():
    events = build_membership_events()
    per_day = Counter(e.valid_from for e in events)
    multi_days = {day: count for day, count in per_day.items() if count >= 3}
    assert date(2020, 7, 1) in multi_days  # 4 REMOVE + 4 REENTRY
    assert multi_days[date(2020, 7, 1)] == 8
    assert multi_days[date(2020, 10, 1)] == 4  # 4 DELIST
    assert multi_days[date(2020, 6, 1)] == 4  # 4 ADD
    assert len(multi_days) >= 4


def test_long_term_survivors_span_full_panel():
    events = build_membership_events()
    by_symbol = defaultdict(list)
    for event in events:
        by_symbol[event.symbol].append(event)
    for symbol in COVERAGE["long_term_survivor"]:
        spans = [
            (e.valid_from, e.valid_to)
            for e in by_symbol[symbol]
            if e.is_interval_row()
        ]
        assert spans[0][0] == PANEL_START and spans[-1][1] is None, symbol


# --- Returns completeness and regimes --------------------------------------


def test_legal_returns_cover_every_member_day_exactly():
    events = build_membership_events()
    expected = _member_days(events)
    rows = _read_csv(FIXTURES / "returns.csv")
    actual = {(date.fromisoformat(r["date"]), r["symbol"]) for r in rows}
    assert actual == expected
    assert len(actual) == 15606


def test_opposite_return_paths_have_expected_signs():
    rows = _read_csv(FIXTURES / "returns.csv")
    by_symbol = defaultdict(list)
    for row in rows:
        by_symbol[row["symbol"]].append((row["date"], float(row["total_return"])))
    for symbol in ("SYN33", "SYN34"):  # early-bad, late-good
        early = statistics.mean(v for d, v in by_symbol[symbol] if d < "2021-01-01")
        late = statistics.mean(v for d, v in by_symbol[symbol] if d >= "2021-01-01")
        assert early < 0 < late, symbol
    for symbol in ("SYN35", "SYN36"):  # early-good, late-bad
        early = statistics.mean(v for d, v in by_symbol[symbol] if d < "2021-01-01")
        late = statistics.mean(v for d, v in by_symbol[symbol] if d >= "2021-01-01")
        assert early > 0 > late, symbol


def test_delist_negative_path():
    # Pooled across the four delisted symbols: a single symbol's 31-day
    # window is noise-dominated (sigma 0.02), so the contract asserts
    # the pooled pre-delist drift, not each symbol's window mean.
    rows = _read_csv(FIXTURES / "returns.csv")
    by_symbol = defaultdict(list)
    for row in rows:
        by_symbol[row["symbol"]].append((row["date"], float(row["total_return"])))
    pre_all: list[float] = []
    earlier_all: list[float] = []
    for symbol in ("SYN17", "SYN18", "SYN19", "SYN20"):
        pre_all += [v for d, v in by_symbol[symbol] if d >= "2020-08-19"]
        earlier_all += [v for d, v in by_symbol[symbol] if d < "2020-08-19"]
    assert statistics.mean(pre_all) < 0
    assert statistics.mean(pre_all) < statistics.mean(earlier_all)


def test_build_returns_is_deterministic_in_memory():
    assert [r.model_dump() for r in build_returns()] == [
        r.model_dump() for r in build_returns()
    ]


# --- 30 scenarios ------------------------------------------------------------


def test_scenarios_count_and_ids():
    assert len(SCENARIOS) == 30
    assert [s["scenario_id"] for s in SCENARIOS] == [f"S{i:02d}" for i in range(1, 31)]


def test_scenarios_on_disk_match_generator():
    payload = json.loads((FIXTURES / "scenarios.json").read_text(encoding="utf-8"))
    assert payload["scenario_count"] == 30
    assert payload["scenarios"] == SCENARIOS
    assert payload["seed"] == DEFAULT_SEED


def test_scenario_windows_and_snapshots_are_valid():
    for scenario in SCENARIOS:
        start = date.fromisoformat(scenario["start_date"])
        end = date.fromisoformat(scenario["end_date"])
        snapshot = date.fromisoformat(scenario["snapshot_date"])
        assert PANEL_START <= start < end <= PANEL_END
        assert start <= snapshot < end, scenario["scenario_id"]
        assert scenario["missing_policy"] in ("strict", "exclude_missing")
        assert scenario["schema"] == INPUT_SCHEMA_ID
    policies = Counter(s["missing_policy"] for s in SCENARIOS)
    assert policies == {"strict": 28, "exclude_missing": 2}


def test_scenarios_cover_boundary_dates():
    snap_dates = {s["snapshot_date"] for s in SCENARIOS}
    for boundary in (
        "2020-07-01",  # REMOVE/REENTRY same-day boundary
        "2020-10-01",  # DELIST day
        "2020-11-02",  # gap REENTRY day
        "2021-01-04",  # REMOVE-only exit day
        "2021-06-01",  # late DELIST day
        "2020-06-01",  # late joiner ADD day
    ):
        assert boundary in snap_dates, boundary


# --- Error examples (validator-test only, never legal fixtures) --------------


def test_error_examples_carry_their_defects(tmp_path):
    info = generate_error_examples(tmp_path)
    missing = _read_csv(tmp_path / "missing_returns.csv")
    legal = _read_csv(FIXTURES / "returns.csv")
    assert len(missing) == len(legal) - 1
    dropped = (info["missing_returns.csv"]["dropped_date"], info["missing_returns.csv"]["dropped_symbol"])
    assert dropped not in {(r["date"], r["symbol"]) for r in missing}

    duplicate = _read_csv(tmp_path / "duplicate_rows.csv")
    assert len(duplicate) == len(legal) + 1
    keys = Counter((r["date"], r["symbol"]) for r in duplicate)
    duplicated = (info["duplicate_rows.csv"]["duplicated_date"], info["duplicate_rows.csv"]["duplicated_symbol"])
    assert keys[duplicated] == 2
    assert sum(1 for count in keys.values() if count > 1) == 1


def test_error_examples_are_not_in_legal_fixtures():
    names = {path.name for path in FIXTURES.iterdir()}
    assert "missing_returns.csv" not in names
    assert "duplicate_rows.csv" not in names
    # .gitkeep is the T001 skeleton placeholder; README.md is this
    # task's sample schema doc. Neither is an error example.
    assert set(EXPECTED_FILES) <= names
    assert names <= set(EXPECTED_FILES) | {"README.md", ".gitkeep"}
