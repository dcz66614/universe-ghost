"""Unit tests for the T008 report exporter.

Covers PROJECT_BOOK §5 item 8 / §9.3 and IMPLEMENTATION_PLAN
§4.5 / §7 P046-T008: the ``universeghost.report/v1`` schema
(all required fields), the three-day hand-computed example
(§8.1: static wealth 1.157625, PIT wealth 0.945), canonical
hash stability (no timestamps, same input -> same hash),
JSON/CSV export and re-import, the round-trip reproduction of
the core figures, and the honest-status rules — a missing
manifest (or an ``unknown`` delisting declaration) must show
``DELISTING_RETURN_NOT_VERIFIED`` and must never be described
as a complete unbiased return. All test data is synthesised;
the only files read from disk are the frozen
``fixtures/synthetic_40`` inputs.
"""

from __future__ import annotations

import csv
import json
import math
from datetime import date
from pathlib import Path

import pytest

from universe_ghost.core.membership import build_membership_timeline
from universe_ghost.core.portfolio import analyse_static_vs_pit
from universe_ghost.core.waterfall import calculate_log_wealth_waterfall
from universe_ghost.domain.schemas import INPUT_SCHEMA_ID
from universe_ghost.io.csv_loader import load_inputs
from universe_ghost.io.report_export import (
    FORMULA_VERSION,
    REPORT_SCHEMA_ID,
    REQUIRED_REPORT_FIELDS,
    build_report,
    canonical_report_json,
    export_membership_changes_csv,
    export_portfolio_returns_csv,
    export_report_bundle,
    export_report_json,
    load_portfolio_returns_csv,
    load_report_json,
    report_hash,
    validate_report_schema,
    verify_round_trip,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic_40"

MEMBERSHIP_HEADER = "symbol,valid_from,valid_to,event_type\n"
RETURNS_HEADER = "date,symbol,total_return\n"

# PROJECT_BOOK §8.1 three-day hand example.
THREE_DAY_MEMBERSHIP = (
    MEMBERSHIP_HEADER
    + "AAA,2020-01-01,2020-01-03,ADD\n"
    + "AAA,2020-01-03,,REMOVE\n"
    + "BBB,2020-01-01,,ADD\n"
    + "CCC,2020-01-02,,ADD\n"
)
THREE_DAY_RETURNS = (
    RETURNS_HEADER
    + "2020-01-01,AAA,-0.20\n"
    + "2020-01-01,BBB,0.00\n"
    + "2020-01-01,CCC,0.10\n"
    + "2020-01-02,AAA,-0.10\n"
    + "2020-01-02,BBB,0.00\n"
    + "2020-01-02,CCC,0.10\n"
    + "2020-01-03,BBB,0.00\n"
    + "2020-01-03,CCC,0.10\n"
)
THREE_DAY_MANIFEST = {
    "schema": INPUT_SCHEMA_ID,
    "frequency": "daily",
    "currency": "USD",
    "return_basis": "total_return",
    "delisting_returns_included": True,
    "source_name": "synthetic-demo",
    "source_url": None,
}

START = date(2020, 1, 1)
END = date(2020, 1, 4)
SNAPSHOT = date(2020, 1, 3)


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def _three_day_inputs(tmp_path, manifest=True, policy="strict"):
    membership_path = _write(
        tmp_path, "universe_membership.csv", THREE_DAY_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "returns.csv", THREE_DAY_RETURNS)
    manifest_path = None
    if manifest:
        manifest_path = _write(
            tmp_path, "manifest.json", json.dumps(THREE_DAY_MANIFEST)
        )
    loaded = load_inputs(membership_path, returns_path, manifest_path)
    comparison = analyse_static_vs_pit(
        list(loaded.membership.events),
        loaded.returns.panel,
        START,
        END,
        SNAPSHOT,
        policy=policy,
    )
    waterfall = calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
    return loaded, comparison, waterfall


def _three_day_report(tmp_path, **kwargs):
    loaded, comparison, waterfall = _three_day_inputs(tmp_path, **kwargs)
    return build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )


# ------------------------------------------------------------------
# Schema + hand-computed values
# ------------------------------------------------------------------


def test_report_has_all_required_fields(tmp_path):
    report = _three_day_report(tmp_path)
    for field in REQUIRED_REPORT_FIELDS:
        assert field in report, f"missing required field: {field}"
    assert report["schema"] == REPORT_SCHEMA_ID
    assert report["formula_version"] == FORMULA_VERSION
    assert validate_report_schema(report) == []


def test_three_day_hand_values(tmp_path):
    report = _three_day_report(tmp_path)
    # §8.1: static wealth 1.05**3 = 1.157625; PIT 0.90*1.00*1.05.
    assert report["static_metrics"]["wealth"] == pytest.approx(
        1.157625, abs=1e-12
    )
    assert report["pit_metrics"]["wealth"] == pytest.approx(
        0.945, abs=1e-12
    )
    assert report["static_metrics"]["cumulative_return"] == pytest.approx(
        0.157625, abs=1e-12
    )
    assert report["pit_metrics"]["cumulative_return"] == pytest.approx(
        -0.055, abs=1e-12
    )
    assert report["cagr_gap"]["cumulative_return_gap_pp"] == pytest.approx(
        21.2625, abs=1e-12
    )
    assert report["n_trading_days"] == 3
    assert report["window_dates"] == 3
    assert report["analysis_window"] == {
        "start_date": "2020-01-01",
        "end_date": "2020-01-04",
    }
    assert report["snapshot_date"] == "2020-01-03"
    assert report["analysis_status"] == "READY"
    assert report["waterfall_status"] == "OK"
    assert report["return_basis"] == "total_return"
    assert report["delisting_returns_included"] is True


def test_three_day_waterfall_adds_up(tmp_path):
    report = _three_day_report(tmp_path)
    annual = report["annual_log_wealth_gap"]
    assert set(annual) == {"2020"}
    total = sum(annual.values())
    assert report["total_log_wealth_gap"] == pytest.approx(total, abs=1e-12)
    # D = ln(W_static / W_pit).
    assert report["total_log_wealth_gap"] == pytest.approx(
        math.log(1.157625 / 0.945), abs=1e-12
    )
    assert report["wealth_ratio_minus_one"] == pytest.approx(
        1.157625 / 0.945 - 1.0, abs=1e-12
    )
    assert report["cagr_gap"]["wealth_ratio_minus_one"] == pytest.approx(
        1.157625 / 0.945 - 1.0, abs=1e-12
    )


def test_membership_and_coverage_summaries(tmp_path):
    report = _three_day_report(tmp_path)
    summary = report["membership_summary"]
    assert summary["n_events"] == 4
    assert summary["n_symbols"] == 3
    assert summary["n_intervals"] == 3
    assert summary["n_add"] == 3
    assert summary["n_reentry"] == 0
    assert summary["n_remove"] == 1
    assert summary["n_delist"] == 0
    assert summary["first_valid_from"] == "2020-01-01"
    assert summary["last_valid_from"] == "2020-01-03"
    coverage = report["coverage_summary"]
    assert coverage["mean_coverage"] == 1.0
    assert coverage["n_missing_member_days"] == 0
    assert coverage["missing_detail"] == []


def test_assumptions_record_the_frozen_rules(tmp_path):
    report = _three_day_report(tmp_path)
    assumptions = report["assumptions"]
    assert assumptions["annualisation_days"] == 252
    assert assumptions["weighting"] == "daily_equal_weight_rebalanced"
    assert assumptions["missing_policy"] == "strict"
    assert assumptions["return_basis"] == "total_return"
    assert assumptions["currency"] == "USD"


def test_input_hashes_are_the_loader_hashes(tmp_path):
    loaded, comparison, waterfall = _three_day_inputs(tmp_path)
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert report["input_hashes"] == loaded.input_hashes
    assert report["input_hashes"]["universe_membership.csv"] == (
        loaded.membership.sha256
    )
    assert report["input_hashes"]["returns.csv"] == loaded.returns.sha256
    assert report["input_hashes"]["manifest.json"] == (
        loaded.manifest_sha256
    )


# ------------------------------------------------------------------
# Determinism: canonical hash, no timestamps
# ------------------------------------------------------------------


def test_report_hash_is_stable_for_same_inputs(tmp_path):
    report_a = _three_day_report(tmp_path)
    report_b = _three_day_report(tmp_path)
    assert report_hash(report_a) == report_hash(report_b)
    assert canonical_report_json(report_a) == canonical_report_json(
        report_b
    )


def test_report_contains_no_timestamp_or_ui_state(tmp_path):
    report = _three_day_report(tmp_path)
    text = canonical_report_json(report)
    lowered = text.lower()
    for token in ("timestamp", "created_at", "generated_at", "run_time"):
        assert token not in lowered
    assert "ui" not in report


def test_report_hash_changes_when_an_input_changes(tmp_path):
    report_a = _three_day_report(tmp_path)
    changed_returns = THREE_DAY_RETURNS.replace(
        "2020-01-03,CCC,0.10", "2020-01-03,CCC,0.11"
    )
    membership_path = _write(
        tmp_path, "m2.csv", THREE_DAY_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "r2.csv", changed_returns)
    loaded = load_inputs(membership_path, returns_path, None)
    comparison = analyse_static_vs_pit(
        list(loaded.membership.events),
        loaded.returns.panel,
        START,
        END,
        SNAPSHOT,
    )
    waterfall = calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
    report_b = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=None,
        membership_events=list(loaded.membership.events),
    )
    assert report_hash(report_a) != report_hash(report_b)


# ------------------------------------------------------------------
# Honest status: delisting, incomplete, partial, zero wealth
# ------------------------------------------------------------------


def test_missing_manifest_shows_delisting_not_verified(tmp_path):
    report = _three_day_report(tmp_path, manifest=False)
    assert report["delisting_returns_included"] == "unknown"
    assert report["return_basis"] is None
    assert report["analysis_status"] == "DELISTING_RETURN_NOT_VERIFIED"
    assert any(
        "DELISTING_RETURN_NOT_VERIFIED" in warning
        for warning in report["warnings"]
    )
    # The result must never be described as a complete unbiased return.
    assert not any(
        "unbiased" in warning and "not" not in warning.lower()
        for warning in report["warnings"]
    )
    assert report["analysis_status"] != "READY"


def test_manifest_unknown_delisting_shows_not_verified(tmp_path):
    manifest = dict(THREE_DAY_MANIFEST)
    manifest["delisting_returns_included"] = "unknown"
    manifest_path = _write(
        tmp_path, "manifest.json", json.dumps(manifest)
    )
    membership_path = _write(
        tmp_path, "universe_membership.csv", THREE_DAY_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "returns.csv", THREE_DAY_RETURNS)
    loaded = load_inputs(membership_path, returns_path, manifest_path)
    comparison = analyse_static_vs_pit(
        list(loaded.membership.events),
        loaded.returns.panel,
        START,
        END,
        SNAPSHOT,
    )
    waterfall = calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert report["analysis_status"] == "DELISTING_RETURN_NOT_VERIFIED"
    assert report["delisting_returns_included"] == "unknown"


def test_manifest_false_delisting_is_not_verified_either(tmp_path):
    manifest = dict(THREE_DAY_MANIFEST)
    manifest["delisting_returns_included"] = False
    manifest_path = _write(
        tmp_path, "manifest.json", json.dumps(manifest)
    )
    membership_path = _write(
        tmp_path, "universe_membership.csv", THREE_DAY_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "returns.csv", THREE_DAY_RETURNS)
    loaded = load_inputs(membership_path, returns_path, manifest_path)
    comparison = analyse_static_vs_pit(
        list(loaded.membership.events),
        loaded.returns.panel,
        START,
        END,
        SNAPSHOT,
    )
    waterfall = calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert report["analysis_status"] == "DELISTING_RETURN_NOT_VERIFIED"
    assert report["delisting_returns_included"] is False


def test_strict_missing_return_is_incomplete(tmp_path):
    # CCC has no return on 2020-01-01 although it is a static
    # member that day (snapshot 2020-01-03 includes CCC).
    returns = THREE_DAY_RETURNS.replace(
        "2020-01-01,CCC,0.10\n", ""
    )
    membership_path = _write(
        tmp_path, "universe_membership.csv", THREE_DAY_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "returns.csv", returns)
    manifest_path = _write(
        tmp_path, "manifest.json", json.dumps(THREE_DAY_MANIFEST)
    )
    loaded = load_inputs(membership_path, returns_path, manifest_path)
    comparison = analyse_static_vs_pit(
        list(loaded.membership.events),
        loaded.returns.panel,
        START,
        END,
        SNAPSHOT,
        policy="strict",
    )
    waterfall = calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert report["analysis_status"] == "INCOMPLETE"
    assert report["coverage_summary"]["mean_coverage"] < 1.0
    assert report["coverage_summary"]["n_missing_member_days"] == 1
    assert any(
        "INCOMPLETE" in warning for warning in report["warnings"]
    )
    # ... and the delisting caveat is still recorded, even though
    # INCOMPLETE wins the single status slot.
    assert report["delisting_returns_included"] is True


def test_exclude_missing_is_partial_coverage(tmp_path):
    returns = THREE_DAY_RETURNS.replace(
        "2020-01-01,CCC,0.10\n", ""
    )
    membership_path = _write(
        tmp_path, "universe_membership.csv", THREE_DAY_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "returns.csv", returns)
    manifest_path = _write(
        tmp_path, "manifest.json", json.dumps(THREE_DAY_MANIFEST)
    )
    loaded = load_inputs(membership_path, returns_path, manifest_path)
    comparison = analyse_static_vs_pit(
        list(loaded.membership.events),
        loaded.returns.panel,
        START,
        END,
        SNAPSHOT,
        policy="exclude_missing",
    )
    waterfall = calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert report["analysis_status"] == "PARTIAL_COVERAGE"
    assert report["assumptions"]["missing_policy"] == "exclude_missing"


def test_zero_wealth_status_and_no_finite_log_gap(tmp_path):
    # Both members of both pools return -100% on 2020-01-03, so
    # both pools' daily return that day is exactly -1.0.
    returns = THREE_DAY_RETURNS.replace(
        "2020-01-03,BBB,0.00", "2020-01-03,BBB,-1.00"
    ).replace("2020-01-03,CCC,0.10", "2020-01-03,CCC,-1.00")
    membership_path = _write(
        tmp_path, "universe_membership.csv", THREE_DAY_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "returns.csv", returns)
    manifest_path = _write(
        tmp_path, "manifest.json", json.dumps(THREE_DAY_MANIFEST)
    )
    loaded = load_inputs(membership_path, returns_path, manifest_path)
    comparison = analyse_static_vs_pit(
        list(loaded.membership.events),
        loaded.returns.panel,
        START,
        END,
        SNAPSHOT,
    )
    waterfall = calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
    assert waterfall.status == "ZERO_WEALTH"
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert report["analysis_status"] == "ZERO_WEALTH"
    assert report["waterfall_status"] == "ZERO_WEALTH"
    assert report["annual_log_wealth_gap"] == {}
    assert report["total_log_wealth_gap"] is None
    assert report["zero_wealth_date"] == "2020-01-03"
    # Cumulative results stay defined (wealth 0, cumulative -1).
    assert report["static_metrics"]["wealth"] == pytest.approx(
        0.0, abs=1e-12
    )


# ------------------------------------------------------------------
# Schema validation
# ------------------------------------------------------------------


def test_validate_report_schema_catches_problems(tmp_path):
    report = _three_day_report(tmp_path)
    assert validate_report_schema(report) == []
    bad = dict(report)
    del bad["cagr_gap"]
    problems = validate_report_schema(bad)
    assert any("cagr_gap" in problem for problem in problems)
    bad_schema = dict(report)
    bad_schema["schema"] = "something.else/v1"
    problems = validate_report_schema(bad_schema)
    assert any("schema" in problem for problem in problems)
    bad_version = dict(report)
    bad_version["formula_version"] = "SPEC 9.9.9"
    problems = validate_report_schema(bad_version)
    assert any("formula_version" in problem for problem in problems)
    assert validate_report_schema("not a dict") != []


def test_build_report_rejects_bad_inputs(tmp_path):
    loaded, comparison, waterfall = _three_day_inputs(tmp_path)
    with pytest.raises(ValueError):
        build_report(
            "not a comparison",
            waterfall,
            loaded.input_hashes,
            start_date=START,
            end_date=END,
            snapshot_date=SNAPSHOT,
        )
    with pytest.raises(ValueError):
        build_report(
            comparison,
            waterfall,
            {},
            start_date=START,
            end_date=END,
            snapshot_date=SNAPSHOT,
        )


def test_export_report_json_refuses_invalid_report(tmp_path):
    report = _three_day_report(tmp_path)
    del report["warnings"]
    with pytest.raises(ValueError, match="invalid report"):
        export_report_json(report, tmp_path / "bad.json")


# ------------------------------------------------------------------
# Export / re-import / round-trip
# ------------------------------------------------------------------


def test_export_and_reimport_report_json(tmp_path):
    report = _three_day_report(tmp_path)
    path = export_report_json(report, tmp_path / "analysis_report.json")
    assert path.exists()
    reloaded = load_report_json(path)
    assert reloaded == report
    assert report_hash(reloaded) == report_hash(report)


def test_export_json_bytes_are_deterministic(tmp_path):
    report = _three_day_report(tmp_path)
    path_a = export_report_json(report, tmp_path / "a.json")
    path_b = export_report_json(report, tmp_path / "b.json")
    assert path_a.read_bytes() == path_b.read_bytes()


def test_export_portfolio_returns_csv_round_trip(tmp_path):
    loaded, comparison, waterfall = _three_day_inputs(tmp_path)
    path = export_portfolio_returns_csv(
        comparison, tmp_path / "portfolio_returns.csv"
    )
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3
    assert rows[0]["date"] == "2020-01-01"
    assert float(rows[0]["pit_daily_return"]) == pytest.approx(
        -0.10, abs=1e-12
    )
    assert float(rows[0]["static_daily_return"]) == pytest.approx(
        0.05, abs=1e-12
    )
    assert rows[0]["pit_members"] == "AAA;BBB"
    assert rows[0]["static_members"] == "BBB;CCC"
    assert float(rows[2]["static_wealth"]) == pytest.approx(
        1.157625, abs=1e-12
    )
    reimported = load_portfolio_returns_csv(path)
    assert len(reimported) == 3
    assert reimported[0]["date"] == date(2020, 1, 1)
    assert reimported[0]["pit_members"] == ("AAA", "BBB")
    assert reimported[2]["static_wealth"] == pytest.approx(
        1.157625, abs=1e-12
    )


def test_verify_round_trip_three_day(tmp_path):
    loaded, comparison, waterfall = _three_day_inputs(tmp_path)
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    path = export_portfolio_returns_csv(
        comparison, tmp_path / "portfolio_returns.csv"
    )
    rows = load_portfolio_returns_csv(path)
    assert verify_round_trip(report, rows) == []


def test_verify_round_trip_catches_tampering(tmp_path):
    loaded, comparison, waterfall = _three_day_inputs(tmp_path)
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    path = export_portfolio_returns_csv(
        comparison, tmp_path / "portfolio_returns.csv"
    )
    rows = load_portfolio_returns_csv(path)
    tampered = json.loads(canonical_report_json(report))
    tampered["static_metrics"]["wealth"] = 2.0
    problems = verify_round_trip(tampered, rows)
    assert problems
    assert any("static_metrics.wealth" in p for p in problems)


def test_export_membership_changes_csv(tmp_path):
    loaded, _, _ = _three_day_inputs(tmp_path)
    timeline = build_membership_timeline(
        list(loaded.membership.events)
    )
    path = export_membership_changes_csv(
        timeline, tmp_path / "membership_changes.csv"
    )
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 4
    assert rows[0]["date"] == "2020-01-01"
    assert rows[0]["symbol"] == "AAA"
    assert rows[0]["event_type"] == "ADD"
    assert rows[0]["members_before"] == "0"
    assert rows[0]["members_after"] == "1"
    assert rows[0]["source_row"] == "1"
    remove_row = next(
        row for row in rows if row["event_type"] == "REMOVE"
    )
    assert remove_row["date"] == "2020-01-03"
    assert remove_row["members_before"] == "3"
    assert remove_row["members_after"] == "2"


def test_export_report_bundle(tmp_path):
    loaded, comparison, waterfall = _three_day_inputs(tmp_path)
    timeline = build_membership_timeline(
        list(loaded.membership.events)
    )
    bundle = export_report_bundle(
        comparison,
        waterfall,
        loaded.input_hashes,
        tmp_path / "bundle",
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
        timeline=timeline,
    )
    assert Path(bundle["analysis_report.json"]).exists()
    assert Path(bundle["portfolio_returns.csv"]).exists()
    assert Path(bundle["membership_changes.csv"]).exists()
    assert bundle["sha256"]["analysis_report.json"]
    reloaded = load_report_json(bundle["analysis_report.json"])
    assert reloaded == bundle["report"]
    rows = load_portfolio_returns_csv(bundle["portfolio_returns.csv"])
    assert verify_round_trip(bundle["report"], rows) == []


def test_export_bundle_without_timeline_skips_changes_csv(tmp_path):
    loaded, comparison, waterfall = _three_day_inputs(tmp_path)
    bundle = export_report_bundle(
        comparison,
        waterfall,
        loaded.input_hashes,
        tmp_path / "bundle",
        start_date=START,
        end_date=END,
        snapshot_date=SNAPSHOT,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert bundle["membership_changes.csv"] is None
    assert bundle["sha256"]["membership_changes.csv"] is None


# ------------------------------------------------------------------
# Fixture end-to-end (synthetic_40, one scenario window)
# ------------------------------------------------------------------


def test_fixture_window_round_trip(tmp_path):
    loaded = load_inputs(
        FIXTURES / "universe_membership.csv",
        FIXTURES / "returns.csv",
        FIXTURES / "manifest.json",
    )
    start = date(2020, 1, 1)
    end = date(2020, 4, 1)
    snapshot = date(2020, 3, 31)
    comparison = analyse_static_vs_pit(
        list(loaded.membership.events),
        loaded.returns.panel,
        start,
        end,
        snapshot,
    )
    waterfall = calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=start,
        end_date=end,
        snapshot_date=snapshot,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert validate_report_schema(report) == []
    # The fixture window has missing member-days, so strict mode
    # reports INCOMPLETE — while the manifest still declares
    # delisting returns unknown, which must stay visible as a
    # warning even though INCOMPLETE wins the status slot.
    assert report["analysis_status"] == "INCOMPLETE"
    assert report["delisting_returns_included"] == "unknown"
    assert any(
        "DELISTING_RETURN_NOT_VERIFIED" in warning
        for warning in report["warnings"]
    )
    bundle = export_report_bundle(
        comparison,
        waterfall,
        loaded.input_hashes,
        tmp_path / "bundle",
        start_date=start,
        end_date=end,
        snapshot_date=snapshot,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
        timeline=build_membership_timeline(
            list(loaded.membership.events)
        ),
    )
    rows = load_portfolio_returns_csv(bundle["portfolio_returns.csv"])
    assert verify_round_trip(bundle["report"], rows) == []
    # Same inputs + same configuration -> same canonical hash.
    report2 = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=start,
        end_date=end,
        snapshot_date=snapshot,
        manifest=loaded.manifest,
        membership_events=list(loaded.membership.events),
    )
    assert report_hash(report) == report_hash(report2)
