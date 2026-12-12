"""End-to-end pipeline integration tests for P046-T011 (SPEC 1.0.0).

Tests the whole ``app.py`` pipeline — import → validate →
analyse → waterfall → report → export — through the pure
helpers (no Streamlit runtime, no browser):

- the 40-security synthetic demo fixture, strict (default) and
  ``exclude_missing``;
- the three-day hand-computed example of PROJECT_BOOK §8.1
  (static wealth 1.157625, PIT wealth 0.945);
- located load errors (bad date, duplicate key, missing column);
- invalid membership events (overlap, DELIST then re-entry)
  blocking analysis;
- a ``ZERO_WEALTH`` (-100% day) case with no finite log gap;
- export round trip: report JSON schema, portfolio CSV
  re-import reproducing the terminal wealths, membership-changes
  CSV contents;
- determinism: the same input + configuration yields the same
  canonical report hash;
- status honesty (§9.3): only ``READY`` counts as a pass.

All data is synthetic; nothing here touches the network.
"""

from __future__ import annotations

import csv
import io
import json
import math
from datetime import date
from pathlib import Path

import pytest

from universe_ghost.io.csv_loader import InputLoadError
from universe_ghost.io.report_export import (
    canonical_report_json,
    report_hash,
    validate_report_schema,
)

import app as app_module
from app import (
    export_bytes,
    input_summary,
    is_pass_status,
    load_inputs_from_bytes,
    run_analysis,
    validate_inputs,
)

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic_40"

# The three-day hand-computed example (PROJECT_BOOK §8.1).
THREE_DAY_MEMBERSHIP = """\
symbol,valid_from,valid_to,event_type
AAA,2020-01-01,2020-01-03,ADD
AAA,2020-01-03,,REMOVE
BBB,2020-01-01,,ADD
CCC,2020-01-02,,ADD
"""

THREE_DAY_RETURNS = """\
date,symbol,total_return
2020-01-01,AAA,-0.20
2020-01-01,BBB,0.00
2020-01-01,CCC,0.10
2020-01-02,AAA,-0.10
2020-01-02,BBB,0.00
2020-01-02,CCC,0.10
2020-01-03,BBB,0.00
2020-01-03,CCC,0.10
"""

MANIFEST_DELISTING_INCLUDED = json.dumps(
    {
        "schema": "universeghost.input/v1",
        "frequency": "daily",
        "currency": "USD",
        "return_basis": "total_return",
        "delisting_returns_included": True,
        "source_name": "synthetic-test",
        "source_url": None,
    }
).encode()


def _demo_loaded():
    return app_module.load_inputs_from_bytes(
        (FIXTURE_DIR / "universe_membership.csv").read_bytes(),
        (FIXTURE_DIR / "returns.csv").read_bytes(),
        (FIXTURE_DIR / "manifest.json").read_bytes(),
    )


def test_demo_pipeline_strict_is_honestly_incomplete():
    """Demo fixture, strict (default): INCOMPLETE, never green."""
    loaded = _demo_loaded()
    summary = input_summary(loaded)
    assert summary["membership_rows"] == 74
    assert summary["returns_rows"] == 15606
    assert summary["n_symbols"] == 40
    assert summary["returns_first_date"] == date(2020, 1, 1)
    assert summary["returns_last_date"] == date(2021, 12, 31)
    assert validate_inputs(loaded).valid

    analysis = run_analysis(
        loaded,
        date(2020, 1, 1),
        date(2022, 1, 1),
        date(2021, 12, 31),
        "strict",
    )
    report = analysis["report"]
    # The fixture deliberately contains missing member-days, so
    # strict mode must say INCOMPLETE — and the UI must never
    # present that as a pass.
    assert report["analysis_status"] == "INCOMPLETE"
    assert not is_pass_status(report["analysis_status"])
    assert analysis["comparison"].n_trading_days == 523
    assert analysis["comparison"].mean_coverage is not None
    assert analysis["comparison"].mean_coverage < 1.0
    # Delisting returns are declared "unknown" in the fixture
    # manifest, so that caveat must also be recorded.
    assert report["delisting_returns_included"] == "unknown"
    assert any(
        "DELISTING_RETURN_NOT_VERIFIED" in warning
        for warning in report["warnings"]
    )
    assert validate_report_schema(report) == []
    # Waterfall additivity: ΣD_y == D.
    waterfall = analysis["waterfall"]
    assert waterfall.status == "OK"
    assert math.isclose(
        sum(waterfall.annual_log_wealth_gap.values()),
        waterfall.total_log_wealth_gap,
        rel_tol=0.0,
        abs_tol=1e-12,
    )
    assert len(analysis["timeline"]) == 74


def test_demo_pipeline_exclude_missing_is_partial_coverage():
    """Demo fixture, exclude_missing: PARTIAL_COVERAGE, never green."""
    loaded = _demo_loaded()
    analysis = run_analysis(
        loaded,
        date(2020, 1, 1),
        date(2022, 1, 1),
        date(2021, 12, 31),
        "exclude_missing",
    )
    report = analysis["report"]
    assert report["analysis_status"] == "PARTIAL_COVERAGE"
    assert not is_pass_status(report["analysis_status"])
    assert analysis["comparison"].status == "PARTIAL_COVERAGE"
    assert analysis["comparison"].mean_coverage is not None
    assert 0.0 < analysis["comparison"].mean_coverage < 1.0


def test_three_day_hand_example_matches_spec():
    """PROJECT_BOOK §8.1: static 1.157625, PIT 0.945, gap 21.2625pp."""
    loaded = load_inputs_from_bytes(
        THREE_DAY_MEMBERSHIP.encode(),
        THREE_DAY_RETURNS.encode(),
        MANIFEST_DELISTING_INCLUDED,
    )
    analysis = run_analysis(
        loaded,
        date(2020, 1, 1),
        date(2020, 1, 4),
        date(2020, 1, 3),
        "strict",
    )
    comparison = analysis["comparison"]
    assert comparison.static_wealth == pytest.approx(1.157625, abs=1e-12)
    assert comparison.pit_wealth == pytest.approx(0.945, abs=1e-12)
    assert comparison.cumulative_return_gap_pp == pytest.approx(
        21.2625, abs=1e-12
    )
    report = analysis["report"]
    assert report["analysis_status"] == "READY"
    assert is_pass_status("READY")
    assert report["delisting_returns_included"] is True
    # The three days all sit in 2020; D_2020 is the whole gap.
    waterfall = analysis["waterfall"]
    assert waterfall.status == "OK"
    assert waterfall.annual_log_wealth_gap == {
        2020: pytest.approx(
            math.log(1.157625 / 0.945), abs=1e-12
        )
    }
    assert report["annual_log_wealth_gap"] == {
        "2020": pytest.approx(math.log(1.157625 / 0.945), abs=1e-12)
    }


def test_load_errors_are_located_by_file_line_field():
    """Bad date / duplicate key / missing column name file+line+field."""
    good_returns = THREE_DAY_RETURNS.encode()
    bad_date = THREE_DAY_RETURNS.replace(
        "2020-01-02,AAA,-0.10", "02/01/2020,AAA,-0.10"
    ).encode()
    with pytest.raises(InputLoadError) as excinfo:
        load_inputs_from_bytes(THREE_DAY_MEMBERSHIP.encode(), bad_date)
    error = excinfo.value
    assert error.file_name == "returns.csv"
    assert error.line == 5
    assert error.field == "date"

    duplicate = (THREE_DAY_RETURNS + "2020-01-01,AAA,-0.20\n").encode()
    with pytest.raises(InputLoadError) as excinfo:
        load_inputs_from_bytes(THREE_DAY_MEMBERSHIP.encode(), duplicate)
    assert excinfo.value.file_name == "returns.csv"
    assert excinfo.value.line == 10
    assert excinfo.value.field == "date"

    missing_column = THREE_DAY_RETURNS.replace(
        "date,symbol,total_return", "date,symbol"
    ).encode()
    with pytest.raises(InputLoadError) as excinfo:
        load_inputs_from_bytes(THREE_DAY_MEMBERSHIP.encode(), missing_column)
    assert excinfo.value.file_name == "returns.csv"
    assert excinfo.value.line == 1
    assert excinfo.value.field == "total_return"

    duplicate_membership = (
        THREE_DAY_MEMBERSHIP + "AAA,2020-01-01,2020-01-03,ADD\n"
    ).encode()
    with pytest.raises(InputLoadError) as excinfo:
        load_inputs_from_bytes(duplicate_membership, good_returns)
    assert excinfo.value.file_name == "universe_membership.csv"
    assert excinfo.value.field == "symbol"


def test_invalid_membership_blocks_analysis():
    """Overlapping intervals and DELIST-then-re-entry are INVALID_INPUT."""
    overlapping = """\
symbol,valid_from,valid_to,event_type
AAA,2020-01-01,2020-01-10,ADD
AAA,2020-01-05,,ADD
BBB,2020-01-01,,ADD
""".encode()
    loaded = load_inputs_from_bytes(overlapping, THREE_DAY_RETURNS.encode())
    report = validate_inputs(loaded)
    assert not report.valid
    assert report.codes()
    with pytest.raises(ValueError):
        run_analysis(
            loaded, date(2020, 1, 1), date(2020, 1, 4), date(2020, 1, 3)
        )

    delist_reentry = """\
symbol,valid_from,valid_to,event_type
AAA,2020-01-01,2020-01-02,ADD
AAA,2020-01-02,,DELIST
AAA,2020-01-03,,REENTRY
BBB,2020-01-01,,ADD
""".encode()
    loaded = load_inputs_from_bytes(delist_reentry, THREE_DAY_RETURNS.encode())
    assert not validate_inputs(loaded).valid
    with pytest.raises(ValueError):
        run_analysis(
            loaded, date(2020, 1, 1), date(2020, 1, 4), date(2020, 1, 3)
        )


def test_snapshot_outside_window_is_rejected():
    """snapshot_date must lie inside [start_date, end_date)."""
    loaded = load_inputs_from_bytes(
        THREE_DAY_MEMBERSHIP.encode(),
        THREE_DAY_RETURNS.encode(),
        MANIFEST_DELISTING_INCLUDED,
    )
    with pytest.raises(ValueError):
        run_analysis(
            loaded, date(2020, 1, 1), date(2020, 1, 4), date(2020, 1, 4)
        )


def test_zero_wealth_has_no_finite_log_gap():
    """A -100% day: ZERO_WEALTH, no finite D, cumulative still defined."""
    membership = """\
symbol,valid_from,valid_to,event_type
AAA,2020-01-01,,ADD
BBB,2020-01-01,,ADD
""".encode()
    returns = """\
date,symbol,total_return
2020-01-01,AAA,0.00
2020-01-01,BBB,0.00
2020-01-02,AAA,-1.00
2020-01-02,BBB,-1.00
2020-01-03,AAA,0.00
2020-01-03,BBB,0.00
""".encode()
    loaded = load_inputs_from_bytes(
        membership, returns, MANIFEST_DELISTING_INCLUDED
    )
    analysis = run_analysis(
        loaded, date(2020, 1, 1), date(2020, 1, 4), date(2020, 1, 3)
    )
    assert analysis["waterfall"].status == "ZERO_WEALTH"
    assert analysis["waterfall"].total_log_wealth_gap is None
    assert analysis["waterfall"].zero_wealth_date == date(2020, 1, 2)
    assert analysis["report"]["analysis_status"] == "ZERO_WEALTH"
    assert not is_pass_status("ZERO_WEALTH")
    assert analysis["report"]["total_log_wealth_gap"] is None
    # Cumulative results stay defined (wealth went to zero).
    assert analysis["comparison"].static_wealth == pytest.approx(0.0)
    assert analysis["comparison"].pit_wealth == pytest.approx(0.0)


def test_export_round_trip_reproduces_terminal_wealths():
    """Exports re-import to the same figures; changes CSV is complete."""
    loaded = load_inputs_from_bytes(
        THREE_DAY_MEMBERSHIP.encode(),
        THREE_DAY_RETURNS.encode(),
        MANIFEST_DELISTING_INCLUDED,
    )
    analysis = run_analysis(
        loaded, date(2020, 1, 1), date(2020, 1, 4), date(2020, 1, 3)
    )
    files = export_bytes(analysis)
    assert set(files) == {
        "analysis_report.json",
        "portfolio_returns.csv",
        "membership_changes.csv",
    }
    report = json.loads(files["analysis_report.json"])
    assert report["schema"] == "universeghost.report/v1"
    assert report["analysis_status"] == "READY"
    assert validate_report_schema(report) == []
    # Canonical JSON is byte-identical to the exporter's text.
    assert files["analysis_report.json"].decode() == canonical_report_json(
        analysis["report"]
    )
    # Re-import the portfolio CSV through the frozen loader.
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "portfolio_returns.csv"
        path.write_bytes(files["portfolio_returns.csv"])
        from universe_ghost.io.report_export import (
            load_portfolio_returns_csv as _load,
        )

        imported = _load(path)
    assert len(imported) == 3
    assert imported[-1]["static_wealth"] == pytest.approx(1.157625, abs=1e-12)
    assert imported[-1]["pit_wealth"] == pytest.approx(0.945, abs=1e-12)
    changes = list(csv.DictReader(io.StringIO(
        files["membership_changes.csv"].decode()
    )))
    assert [row["symbol"] for row in changes] == [
        "AAA", "BBB", "CCC", "AAA",
    ]
    assert [row["event_type"] for row in changes] == [
        "ADD", "ADD", "ADD", "REMOVE",
    ]
    assert changes[0]["source_row"] == "1"


def test_same_input_same_report_hash():
    """Determinism: two runs of the demo give the same report hash."""
    loaded = _demo_loaded()
    first = run_analysis(
        loaded, date(2020, 1, 1), date(2022, 1, 1), date(2021, 12, 31)
    )
    second = run_analysis(
        loaded, date(2020, 1, 1), date(2022, 1, 1), date(2021, 12, 31)
    )
    assert report_hash(first["report"]) == report_hash(second["report"])
    assert canonical_report_json(first["report"]) == canonical_report_json(
        second["report"]
    )


@pytest.mark.parametrize(
    "status,expected",
    [
        ("READY", True),
        ("INCOMPLETE", False),
        ("PARTIAL_COVERAGE", False),
        ("ZERO_WEALTH", False),
        ("DELISTING_RETURN_NOT_VERIFIED", False),
        ("INVALID_INPUT", False),
    ],
)
def test_only_ready_is_a_pass(status, expected):
    assert is_pass_status(status) is expected
