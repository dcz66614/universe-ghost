"""Integration tests for scripts/run_demo.py (P046 FIX-DEMO-01).

The demo replaces the T001 placeholder: it loads the 40-security
synthetic fixture, runs the full ``app.run_analysis`` pipeline
for the frozen scenario S01 (full fixture window
``[2020-01-01, 2022-01-01)``, snapshot ``2021-01-04``, strict
policy), prints the summary and exports the three report files.

Terminal wealths and the CAGR gap are checked against the
frozen independent-Oracle expectations in
``tests/fixtures/oracle_expected.json`` (scenario S01) with
absolute error ``<= 1e-12`` (PROJECT_BOOK §14.1). The demo's
honest status for this fixture under the strict policy is
``INCOMPLETE`` (static members lack returns before they join);
the tests assert that status explicitly — it must never be
presented as a pass.

All data is synthetic; nothing here touches the network and no
Streamlit server is started.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from universe_ghost.io.report_export import (
    load_portfolio_returns_csv,
    load_report_json,
    report_hash,
    validate_report_schema,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
RUN_DEMO_PATH = REPO_ROOT / "scripts" / "run_demo.py"
ORACLE_EXPECTED_PATH = REPO_ROOT / "tests" / "fixtures" / "oracle_expected.json"
SCENARIOS_PATH = REPO_ROOT / "fixtures" / "synthetic_40" / "scenarios.json"

EXPORT_FILE_NAMES = (
    "analysis_report.json",
    "portfolio_returns.csv",
    "membership_changes.csv",
)

#: Oracle tolerance (PROJECT_BOOK §14.1).
TOLERANCE = 1e-12


def _load_run_demo():
    """Import ``scripts/run_demo.py`` as a module by path."""
    spec = importlib.util.spec_from_file_location(
        "run_demo", RUN_DEMO_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def run_demo():
    """The ``scripts/run_demo.py`` module, imported by path."""
    return _load_run_demo()


@pytest.fixture(scope="module")
def oracle_s01() -> dict:
    """Frozen Oracle expectations for scenario S01."""
    with open(ORACLE_EXPECTED_PATH, encoding="utf-8") as handle:
        expected = json.load(handle)
    scenario = expected["scenarios"]["S01"]
    assert scenario["scenario_id"] == "S01"
    return scenario


@pytest.fixture(scope="module")
def scenario_s01() -> dict:
    """The S01 scenario definition from the fixture."""
    with open(SCENARIOS_PATH, encoding="utf-8") as handle:
        data = json.load(handle)
    for scenario in data["scenarios"]:
        if scenario["scenario_id"] == "S01":
            return scenario
    raise AssertionError("scenario S01 missing from scenarios.json")


def test_demo_frozen_config_matches_scenario_s01(run_demo, scenario_s01):
    """The script's frozen window/snapshot/policy are S01's."""
    assert run_demo.DEMO_SCENARIO_ID == "S01"
    assert run_demo.DEMO_START_DATE.isoformat() == scenario_s01["start_date"]
    assert run_demo.DEMO_END_DATE.isoformat() == scenario_s01["end_date"]
    assert (
        run_demo.DEMO_SNAPSHOT_DATE.isoformat()
        == scenario_s01["snapshot_date"]
    )
    assert run_demo.DEMO_POLICY == scenario_s01["missing_policy"] == "strict"


def test_demo_subprocess_exits_zero_exports_and_matches_oracle(
    tmp_path, oracle_s01
):
    """`python scripts/run_demo.py` exits 0, exports, matches S01."""
    out_dir = tmp_path / "demo"
    result = subprocess.run(
        [
            sys.executable,
            str(RUN_DEMO_PATH),
            "--out-dir",
            str(out_dir),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, (
        f"run_demo.py failed with exit {result.returncode}:\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert result.stderr == ""

    stdout = result.stdout
    for label in (
        "Scenario: S01",
        "Window: [2020-01-01, 2022-01-01)",
        "snapshot date: 2021-01-04",
        "Static pool terminal wealth:",
        "PIT pool terminal wealth:",
        "CAGR gap (static - PIT):",
        "Analysis status: INCOMPLETE",
        "Report hash (SHA-256 of canonical JSON):",
    ):
        assert label in stdout, f"stdout missing {label!r}:\n{stdout}"

    # The printed terminal wealths match the Oracle values.
    static_printed = float(
        re.search(
            r"Static pool terminal wealth: ([0-9.]+)", stdout
        ).group(1)
    )
    pit_printed = float(
        re.search(r"PIT pool terminal wealth: ([0-9.]+)", stdout).group(1)
    )
    assert static_printed == pytest.approx(
        oracle_s01["static_wealth"], abs=TOLERANCE
    )
    assert pit_printed == pytest.approx(
        oracle_s01["pit_wealth"], abs=TOLERANCE
    )

    # All three export files exist.
    for name in EXPORT_FILE_NAMES:
        assert (out_dir / name).is_file(), f"missing export {name}"

    # The report loads, passes schema validation and matches S01.
    report = load_report_json(out_dir / "analysis_report.json")
    assert validate_report_schema(report) == []
    assert report["schema"] == "universeghost.report/v1"
    assert report["analysis_status"] == oracle_s01["status"] == "INCOMPLETE"
    assert report["snapshot_date"] == "2021-01-04"
    assert report["analysis_window"] == {
        "start_date": "2020-01-01",
        "end_date": "2022-01-01",
    }
    assert report["n_trading_days"] == oracle_s01["n_trading_days"] == 523
    assert report["static_metrics"]["wealth"] == pytest.approx(
        oracle_s01["static_wealth"], abs=TOLERANCE
    )
    assert report["pit_metrics"]["wealth"] == pytest.approx(
        oracle_s01["pit_wealth"], abs=TOLERANCE
    )
    assert report["static_metrics"]["cagr"] == pytest.approx(
        oracle_s01["static_cagr"], abs=TOLERANCE
    )
    assert report["pit_metrics"]["cagr"] == pytest.approx(
        oracle_s01["pit_cagr"], abs=TOLERANCE
    )
    assert report["cagr_gap"]["cagr_gap_pp"] == pytest.approx(
        oracle_s01["cagr_gap_pp"], abs=TOLERANCE
    )
    assert report["coverage_summary"]["mean_coverage"] == pytest.approx(
        oracle_s01["mean_coverage"], abs=TOLERANCE
    )

    # The stdout report hash is the hash of the exported report.
    printed_hash = re.search(
        r"Report hash \(SHA-256 of canonical JSON\): ([0-9a-f]{64})",
        stdout,
    ).group(1)
    assert printed_hash == report_hash(report)

    # The exported portfolio CSV round-trips the terminal wealths.
    rows = load_portfolio_returns_csv(out_dir / "portfolio_returns.csv")
    assert len(rows) == oracle_s01["n_trading_days"] == 523
    assert rows[-1]["static_wealth"] == pytest.approx(
        oracle_s01["static_wealth"], abs=TOLERANCE
    )
    assert rows[-1]["pit_wealth"] == pytest.approx(
        oracle_s01["pit_wealth"], abs=TOLERANCE
    )


def test_demo_main_direct_call_is_deterministic(tmp_path, capsys, run_demo):
    """Calling main() twice gives the same report hash."""
    first = tmp_path / "first"
    second = tmp_path / "second"
    assert run_demo.main(["--out-dir", str(first)]) == 0
    assert run_demo.main(["--out-dir", str(second)]) == 0
    for out_dir in (first, second):
        for name in EXPORT_FILE_NAMES:
            assert (out_dir / name).is_file(), f"missing export {name}"
    first_report = load_report_json(first / "analysis_report.json")
    second_report = load_report_json(second / "analysis_report.json")
    assert report_hash(first_report) == report_hash(second_report)
    captured = capsys.readouterr().out
    assert captured.count(
        "Report hash (SHA-256 of canonical JSON):"
    ) == 2
