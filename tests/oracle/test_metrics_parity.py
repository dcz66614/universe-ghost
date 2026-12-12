"""Production metrics / waterfall parity (P046-T007).

Runs the production T007 modules over the same 30 scenarios as
the T006 portfolio parity test and compares the annual / total
log-wealth gaps, the relative wealth difference and the §7.4
metrics (wealth, cumulative return, CAGR, gaps) against
``tests/fixtures/oracle_expected.json`` at absolute tolerance
``1e-12``.

Expected values come ONLY from that JSON file; this file never
imports Oracle code (checked by
``test_metrics_parity_does_not_use_oracle_code``) and never
reads ``ug_oracle.py``. The raw fixture CSVs are read here with
the standard library only, to build production inputs — the
same loader shape as ``test_portfolio_parity.py``, duplicated
here so this file stays independent of it (importing that
module would import the Oracle).

Metrics are compared on the *joint* days: the §7.4 figures in
the expected file are the comparison's joint wealths / CAGR
(``n_trading_days`` joint days), so the test uses
``metrics_from_comparison`` / ``compare_metrics_from_comparison``
(see ``core/metrics.py`` — per-pool series figures can differ
when a one-sided undefined day exists). The waterfall is
likewise joint-day based. No scenario in the 30 hits
``ZERO_WEALTH`` (the expected file records none); the
``ZERO_WEALTH`` branch itself is covered by the hand-built
tests in ``tests/unit/test_waterfall.py``.
"""

import csv
import json
import math
from datetime import date
from pathlib import Path

import pytest

from universe_ghost.core.metrics import (
    compare_metrics_from_comparison,
    metrics_from_comparison,
)
from universe_ghost.core.portfolio import analyse_static_vs_pit
from universe_ghost.core.waterfall import (
    calculate_log_wealth_waterfall,
    waterfall_from_comparison,
)
from universe_ghost.domain.models import MembershipEvent

TOL = 1e-12
REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = REPO_ROOT / "fixtures" / "synthetic_40"
EXPECTED_PATH = REPO_ROOT / "tests" / "fixtures" / "oracle_expected.json"


def _load_expected():
    with open(EXPECTED_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def _load_scenarios():
    with open(FIXTURES_DIR / "scenarios.json", encoding="utf-8") as handle:
        return json.load(handle)


class _Mismatch(Exception):
    """Internal: the first comparison mismatch for one scenario."""


def _approx_equal(got, expected):
    """Absolute-tolerance float comparison that also accepts
    ``None == None`` (undefined metrics / undefined log gap)."""
    if expected is None:
        return got is None
    return got is not None and got == pytest.approx(expected, abs=TOL)


def _check(condition, message):
    if not condition:
        raise _Mismatch(message)


def _load_production_inputs():
    """Test-only input loading (stdlib ``csv`` / ``json`` only).

    Returns ``(intervals, panel, scenarios)``: the membership
    events as production :class:`MembershipEvent` models, the
    return panel as ``{(date, symbol): float}``, and the scenario
    dicts from ``scenarios.json``. No Oracle code is used here —
    this only parses the raw fixture files into production inputs.
    """
    intervals = []
    with open(FIXTURES_DIR / "universe_membership.csv",
              newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            intervals.append(MembershipEvent.model_validate({
                "symbol": row["symbol"],
                "valid_from": row["valid_from"],
                "valid_to": row["valid_to"] or None,
                "event_type": row["event_type"],
            }))
    panel = {}
    with open(FIXTURES_DIR / "returns.csv",
              newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            panel[(date.fromisoformat(row["date"]), row["symbol"])] = (
                float(row["total_return"])
            )
    scenarios = _load_scenarios()["scenarios"]
    return intervals, panel, scenarios


def test_metrics_parity_does_not_use_oracle_code():
    """This parity test reads expected values only from
    ``oracle_expected.json``: its functions must not reference
    the Oracle module (``ug_oracle`` / ``oracle``) at all — no
    import, no attribute access."""
    import ast

    checked = {
        "test_production_metrics_waterfall_parity",
        "_load_expected",
        "_load_scenarios",
        "_load_production_inputs",
        "_approx_equal",
        "_check",
    }
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name not in checked:
            continue
        found.add(node.name)
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and sub.id == "oracle":
                raise AssertionError(
                    "parity function %s references 'oracle'" % node.name)
            if (isinstance(sub, ast.Attribute)
                    and isinstance(sub.value, ast.Name)
                    and sub.value.id == "oracle"):
                raise AssertionError(
                    "parity function %s uses 'oracle.*'" % node.name)
            if isinstance(sub, ast.Import):
                assert all(
                    alias.name != "ug_oracle" for alias in sub.names
                ), node.name
            if (isinstance(sub, ast.ImportFrom)
                    and (sub.module or "") == "ug_oracle"):
                raise AssertionError(
                    "parity function %s imports ug_oracle" % node.name)
    assert found == checked, (
        "parity functions changed without updating this guard: "
        "found=%s expected=%s" % (sorted(found), sorted(checked)))


def test_production_metrics_waterfall_parity():
    """Production T007 vs expected values, all 30 scenarios
    (SPEC §7.4 / §7.5, §8.3 / §14.1).

    For each scenario: §7.4 joint metrics (wealth, cumulative
    return, CAGR, CAGR gap and cumulative gap in percentage
    points, wealth ratio) and §7.5 waterfall (annual ``D_y``,
    total ``D``, relative wealth difference ``e**D - 1``,
    status) are compared against ``oracle_expected.json`` at
    absolute tolerance 1e-12. The additivity identity
    ``sum_y D_y == D == ln(W_static / W_PIT)`` is checked on
    every defined scenario. The first mismatch of a failing
    scenario is reported with its (scenario, field) witness;
    the test lists every failing scenario before failing.
    """
    payload = _load_expected()
    intervals, panel, scenarios = _load_production_inputs()
    failures = []
    scenarios_checked = 0
    for scenario in scenarios:
        scenario_id = scenario["scenario_id"]
        expected = payload["scenarios"][scenario_id]
        try:
            result = analyse_static_vs_pit(
                intervals, panel,
                scenario["start_date"], scenario["end_date"],
                scenario["snapshot_date"], scenario["missing_policy"])
            static_m, pit_m = metrics_from_comparison(result)
            gap = compare_metrics_from_comparison(result)
            waterfall = calculate_log_wealth_waterfall(
                result.static, result.pit)
            _check(
                waterfall_from_comparison(result) == waterfall,
                "%s: waterfall_from_comparison differs from the "
                "direct two-series call" % scenario_id)
            scenarios_checked += 1

            # --- §7.4 joint metrics ----------------------------------
            _check(_approx_equal(static_m.wealth,
                                 expected["static_wealth"]),
                   "%s: static_wealth production=%r expected=%r"
                   % (scenario_id, static_m.wealth,
                      expected["static_wealth"]))
            _check(_approx_equal(pit_m.wealth,
                                 expected["pit_wealth"]),
                   "%s: pit_wealth production=%r expected=%r"
                   % (scenario_id, pit_m.wealth,
                      expected["pit_wealth"]))
            _check(_approx_equal(
                static_m.cumulative_return,
                expected["static_cumulative_return"]),
                "%s: static_cumulative_return production=%r "
                "expected=%r"
                % (scenario_id, static_m.cumulative_return,
                   expected["static_cumulative_return"]))
            _check(_approx_equal(
                pit_m.cumulative_return,
                expected["pit_cumulative_return"]),
                "%s: pit_cumulative_return production=%r expected=%r"
                % (scenario_id, pit_m.cumulative_return,
                   expected["pit_cumulative_return"]))
            _check(_approx_equal(static_m.cagr,
                                 expected["static_cagr"]),
                   "%s: static_cagr production=%r expected=%r"
                   % (scenario_id, static_m.cagr,
                      expected["static_cagr"]))
            _check(_approx_equal(pit_m.cagr,
                                 expected["pit_cagr"]),
                   "%s: pit_cagr production=%r expected=%r"
                   % (scenario_id, pit_m.cagr,
                      expected["pit_cagr"]))
            _check(static_m.n_trading_days
                   == expected["n_trading_days"],
                   "%s: n_trading_days production=%r expected=%r"
                   % (scenario_id, static_m.n_trading_days,
                      expected["n_trading_days"]))
            _check(pit_m.n_trading_days
                   == expected["n_trading_days"],
                   "%s: pit n_trading_days production=%r expected=%r"
                   % (scenario_id, pit_m.n_trading_days,
                      expected["n_trading_days"]))
            _check(_approx_equal(gap.cagr_gap_pp,
                                 expected["cagr_gap_pp"]),
                   "%s: cagr_gap_pp production=%r expected=%r"
                   % (scenario_id, gap.cagr_gap_pp,
                      expected["cagr_gap_pp"]))
            _check(_approx_equal(
                gap.cumulative_return_gap_pp,
                expected["cumulative_return_gap_pp"]),
                "%s: cumulative_return_gap_pp production=%r "
                "expected=%r"
                % (scenario_id, gap.cumulative_return_gap_pp,
                   expected["cumulative_return_gap_pp"]))
            _check(_approx_equal(
                gap.wealth_ratio_minus_one,
                expected["wealth_ratio_minus_one"]),
                "%s: wealth_ratio_minus_one (metrics) "
                "production=%r expected=%r"
                % (scenario_id, gap.wealth_ratio_minus_one,
                   expected["wealth_ratio_minus_one"]))

            # --- §7.5 waterfall ---------------------------------------
            expected_status = expected["waterfall_status"]
            _check(waterfall.status == expected_status,
                   "%s: waterfall_status production=%r expected=%r"
                   % (scenario_id, waterfall.status, expected_status))
            _check(waterfall.n_trading_days
                   == expected["n_trading_days"],
                   "%s: waterfall n_trading_days production=%r "
                   "expected=%r"
                   % (scenario_id, waterfall.n_trading_days,
                      expected["n_trading_days"]))
            if expected_status == "ZERO_WEALTH":
                _check(waterfall.total_log_wealth_gap is None,
                       "%s: ZERO_WEALTH must not output a finite "
                       "total log gap, got %r"
                       % (scenario_id,
                          waterfall.total_log_wealth_gap))
                _check(waterfall.annual_log_wealth_gap == {},
                       "%s: ZERO_WEALTH must not output finite "
                       "annual log gaps, got %r"
                       % (scenario_id,
                          waterfall.annual_log_wealth_gap))
                _check(waterfall.wealth_ratio_minus_one is None,
                       "%s: ZERO_WEALTH must not output a finite "
                       "wealth ratio, got %r"
                       % (scenario_id,
                          waterfall.wealth_ratio_minus_one))
                _check(waterfall.zero_wealth_date is not None,
                       "%s: ZERO_WEALTH must report a zero-wealth "
                       "date" % scenario_id)
                continue
            _check(waterfall.zero_wealth_date is None,
                   "%s: OK waterfall must not report a zero-wealth "
                   "date, got %r"
                   % (scenario_id, waterfall.zero_wealth_date))
            got_annual = {
                str(year): value
                for year, value
                in waterfall.annual_log_wealth_gap.items()
            }
            _check(
                got_annual
                == pytest.approx(
                    expected["annual_log_wealth_gap"], abs=TOL),
                "%s: annual_log_wealth_gap production=%r "
                "expected=%r"
                % (scenario_id, got_annual,
                   expected["annual_log_wealth_gap"]))
            _check(_approx_equal(
                waterfall.total_log_wealth_gap,
                expected["total_log_wealth_gap"]),
                "%s: total_log_wealth_gap production=%r expected=%r"
                % (scenario_id, waterfall.total_log_wealth_gap,
                   expected["total_log_wealth_gap"]))
            _check(_approx_equal(
                waterfall.wealth_ratio_minus_one,
                expected["wealth_ratio_minus_one"]),
                "%s: wealth_ratio_minus_one (waterfall, e**D - 1) "
                "production=%r expected=%r"
                % (scenario_id, waterfall.wealth_ratio_minus_one,
                   expected["wealth_ratio_minus_one"]))
            # Additivity identity (§7.5): sum_y D_y == D ==
            # ln(W_static / W_PIT).
            annual_sum = math.fsum(
                waterfall.annual_log_wealth_gap.values())
            _check(annual_sum == pytest.approx(
                waterfall.total_log_wealth_gap, abs=TOL),
                "%s: sum_y D_y=%r != total D=%r"
                % (scenario_id, annual_sum,
                   waterfall.total_log_wealth_gap))
            _check(waterfall.total_log_wealth_gap == pytest.approx(
                math.log(
                    expected["static_wealth"]
                    / expected["pit_wealth"]),
                abs=TOL),
                "%s: total D=%r != ln(W_static / W_PIT)=%r"
                % (scenario_id, waterfall.total_log_wealth_gap,
                   math.log(expected["static_wealth"]
                            / expected["pit_wealth"])))
        except _Mismatch as exc:
            failures.append(str(exc))
    assert scenarios_checked == 30, (
        "parity test stopped early: checked %d of 30 scenarios"
        % scenarios_checked)
    assert not failures, (
        "production T007 vs expected mismatch in %d of 30 "
        "scenarios:\n%s" % (len(failures), "\n".join(failures)))
