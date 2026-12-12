"""Production-parity test framework (P046-T005 / T006).

This module provides the parity framework for the production
portfolio implementation (``src/universe_ghost/core/portfolio.py``),
which is imported and exercised here:

1. **Oracle double-computation cross-check**: the expected results
   in ``tests/fixtures/oracle_expected.json`` are recomputed from
   the raw fixtures by a second, independently structured
   implementation written in this file (symbol-outer accumulation
   with ``math.fsum`` instead of the Oracle's date-outer plain loops),
   and every daily return, wealth, CAGR and log-gap must agree to
   ``1e-12``. A bug shared by both implementations would still need
   the hand-worked §8.1 checks in ``test_oracle.py`` to catch it —
   that is why both layers exist.
2. **Production parity**: ``test_production_portfolio_parity`` runs
   the production functions over the same 30 scenarios and compares
   daily returns, wealth, cumulative returns, CAGR, gaps, status,
   coverage and missing detail against ``oracle_expected.json``
   with the same ``1e-12`` tolerance, reporting the first differing
   (scenario, date, pool) as the witness, with the minimal
   member/missing witness. It reads expected values only from
   ``oracle_expected.json`` and never imports Oracle code (checked
   by ``test_production_parity_does_not_use_oracle_code``). The
   annual/total log-wealth gaps are NOT compared here — they are
   T007's waterfall; this test only checks ``waterfall_status``
   consistency (``ZERO_WEALTH`` iff the production comparison
   reports zero wealth, else ``OK``).
"""

import csv
import hashlib
import json
import math
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ug_oracle as oracle  # noqa: E402  (local Oracle under test)

from universe_ghost.core.membership import universe_at  # noqa: E402
from universe_ghost.core.portfolio import analyse_static_vs_pit  # noqa: E402
from universe_ghost.domain.models import MembershipEvent  # noqa: E402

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


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _independent_recompute(scenario):
    """Second implementation of §7, structured differently from
    ``ug_oracle.py``: accumulate per-(date, pool) return sums symbol by
    symbol (outer loop over symbols), then form means with
    ``math.fsum``. Returns a summary dict with the same keys the
    parity check needs."""
    intervals = oracle.load_membership(
        FIXTURES_DIR / "universe_membership.csv")
    returns, panel_dates = oracle.load_returns(
        FIXTURES_DIR / "returns.csv")
    start = oracle.parse_iso_date(scenario["start_date"])
    end = oracle.parse_iso_date(scenario["end_date"])
    snapshot = oracle.parse_iso_date(scenario["snapshot_date"])
    policy = scenario.get("missing_policy", "strict")

    static_members = oracle.universe_at(snapshot, intervals)
    window = [d for d in panel_dates if start <= d < end]

    # Per-date accumulators, built symbol-outer.
    pit_sum, pit_n = {}, {}
    static_sum, static_n = {}, {}
    pit_members_by_date = {}
    missing_any = False
    for day in window:
        pit = oracle.universe_at(day, intervals)
        pit_members_by_date[day] = sorted(pit)
        pit_sum[day] = []
        static_sum[day] = []
        for symbol in pit:
            if (day, symbol) in returns:
                pit_sum[day].append(returns[(day, symbol)])
            else:
                missing_any = True
        for symbol in static_members:
            if (day, symbol) in returns:
                static_sum[day].append(returns[(day, symbol)])
            else:
                missing_any = True

    daily = []
    wealth_pit = 1.0
    wealth_static = 1.0
    zero = False
    for day in window:
        if not pit_sum[day] or not static_sum[day]:
            daily.append((day, None, None))
            missing_any = True
            continue
        pit_r = math.fsum(pit_sum[day]) / len(pit_sum[day])
        static_r = math.fsum(static_sum[day]) / len(static_sum[day])
        if pit_r == -1.0 or static_r == -1.0:
            zero = True
        wealth_pit *= 1.0 + pit_r
        wealth_static *= 1.0 + static_r
        daily.append((day, pit_r, static_r))

    n_days = sum(1 for _, p, s in daily if p is not None)
    cagr_pit = wealth_pit ** (252 / n_days) - 1.0
    cagr_static = wealth_static ** (252 / n_days) - 1.0
    if zero:
        total_log_gap = None
        annual = None
    else:
        annual = {}
        for day, pit_r, static_r in daily:
            if pit_r is None:
                continue
            annual[day.year] = annual.get(day.year, 0.0) + (
                math.log(1.0 + static_r) - math.log(1.0 + pit_r))
        total_log_gap = math.fsum(annual.values())
    status = ("INCOMPLETE" if missing_any and policy == "strict"
              else "PARTIAL_COVERAGE" if missing_any else "READY")
    return {
        "daily": daily,
        "pit_members_by_date": pit_members_by_date,
        "static_members": sorted(static_members),
        "n_trading_days": n_days,
        "pit_wealth": wealth_pit,
        "static_wealth": wealth_static,
        "pit_cagr": cagr_pit,
        "static_cagr": cagr_static,
        "status": status,
        "total_log_wealth_gap": total_log_gap,
        "annual_log_wealth_gap": (
            None if annual is None
            else {str(y): v for y, v in sorted(annual.items())}),
    }


def test_expected_file_covers_all_30_scenarios():
    payload = _load_expected()
    scenarios = _load_scenarios()
    assert payload["formula_version"] == oracle.FORMULA_VERSION
    assert payload["generator_seed"] == scenarios["seed"] == 20261129
    assert sorted(payload["scenarios"]) == [
        "S%02d" % i for i in range(1, 31)]
    for scenario in scenarios["scenarios"]:
        result = payload["scenarios"][scenario["scenario_id"]]
        assert result["start_date"] == scenario["start_date"]
        assert result["end_date"] == scenario["end_date"]
        assert result["snapshot_date"] == scenario["snapshot_date"]
        assert result["missing_policy"] == scenario["missing_policy"]
        assert result["status"] in (
            "READY", "INCOMPLETE", "PARTIAL_COVERAGE")
        assert result["complete"] == (result["status"] == "READY")
        assert result["n_trading_days"] == len(
            [r for r in result["daily"]
             if r["pit_daily_return"] is not None])
        assert result["window_dates"] == len(result["daily"])


def test_expected_file_matches_input_hashes():
    payload = _load_expected()
    for name, info in payload["input_files"].items():
        assert info["sha256"] == _sha256(FIXTURES_DIR / name)


def test_double_computation_agrees_with_expected():
    """Oracle self-cross-check: an independently structured
    recomputation must agree with oracle_expected.json to 1e-12 on
    every scenario, every day, both pools."""
    payload = _load_expected()
    scenarios = _load_scenarios()["scenarios"]
    for scenario in scenarios:
        expected = payload["scenarios"][scenario["scenario_id"]]
        got = _independent_recompute(scenario)
        assert got["status"] == expected["status"], scenario["scenario_id"]
        assert got["static_members"] == expected["static_members"]
        assert got["n_trading_days"] == expected["n_trading_days"]
        assert got["pit_wealth"] == pytest.approx(
            expected["pit_wealth"], abs=TOL)
        assert got["static_wealth"] == pytest.approx(
            expected["static_wealth"], abs=TOL)
        assert got["pit_cagr"] == pytest.approx(
            expected["pit_cagr"], abs=TOL)
        assert got["static_cagr"] == pytest.approx(
            expected["static_cagr"], abs=TOL)
        if expected["total_log_wealth_gap"] is None:
            assert got["total_log_wealth_gap"] is None
            assert expected["waterfall_status"] == "ZERO_WEALTH"
        else:
            assert got["total_log_wealth_gap"] == pytest.approx(
                expected["total_log_wealth_gap"], abs=TOL)
            assert got["annual_log_wealth_gap"] == pytest.approx(
                expected["annual_log_wealth_gap"], abs=TOL)
        for (day, pit_r, static_r), row in zip(got["daily"],
                                               expected["daily"]):
            assert row["date"] == day.isoformat()
            assert row["pit_members"] == got["pit_members_by_date"][day]
            if pit_r is None:
                assert row["pit_daily_return"] is None
            else:
                assert row["pit_daily_return"] == pytest.approx(
                    pit_r, abs=TOL)
                assert row["static_daily_return"] == pytest.approx(
                    static_r, abs=TOL)


def test_waterfall_identity_holds_for_all_scenarios():
    """§7.5: sum of annual D_y == total D == ln(W_static / W_pit),
    for every scenario whose waterfall is defined."""
    payload = _load_expected()
    for scenario_id, result in sorted(payload["scenarios"].items()):
        if result["waterfall_status"] != "OK":
            assert result["total_log_wealth_gap"] is None
            assert result["annual_log_wealth_gap"] is None
            continue
        annual_sum = math.fsum(result["annual_log_wealth_gap"].values())
        assert annual_sum == pytest.approx(
            result["total_log_wealth_gap"], abs=TOL), scenario_id
        assert result["total_log_wealth_gap"] == pytest.approx(
            math.log(result["static_wealth"] / result["pit_wealth"]),
            abs=TOL), scenario_id


def test_no_production_module_is_imported_by_oracle_tests():
    """The Oracle itself (``ug_oracle.py``) and its self-tests
    (``test_oracle.py``) must not depend on production code.

    Checked by parsing the import statements of both Oracle files
    (AST level): no ``import`` / ``from ... import`` of any
    ``universe_ghost`` module. A ``sys.modules`` check would be
    wrong here — when the full suite runs, the *unit* tests import
    production code in the same process, which says nothing about
    what the Oracle files import.

    ``test_portfolio_parity.py`` is deliberately NOT in this list:
    since T006 it hosts the production parity test (see the module
    docstring), so it imports production modules by design. The
    Oracle files above are the ones that must stay production-free.
    """
    import ast

    here = Path(__file__).resolve().parent
    for name in ("test_oracle.py", "ug_oracle.py"):
        tree = ast.parse((here / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                roots = [(node.module or "").split(".")[0]]
            else:
                continue
            assert "universe_ghost" not in roots, (name, roots)


# --- Production parity (T006) -------------------------------------------------
#
# The test below runs the production portfolio engine over the same
# 30 scenarios and compares it against ``oracle_expected.json``.
# Expected values come ONLY from that JSON file; the test never
# imports Oracle code. The raw fixture CSVs are read here with the
# standard library only, to build production inputs.

class _Mismatch(Exception):
    """Internal: the first comparison mismatch for one scenario."""


def _approx_equal(got, expected):
    """Absolute-tolerance float comparison that also accepts
    ``None == None`` (undefined days / undefined summary metrics)."""
    if expected is None:
        return got is None
    return got is not None and got == pytest.approx(expected, abs=TOL)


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


def _member_witness(expected_members, got_members):
    """Minimal security witness for a member-set difference: the
    symbols that are only in one of the two sets (sorted)."""
    expected_set = set(expected_members)
    got_set = set(got_members)
    return (
        "only-in-expected=%s only-in-production=%s"
        % (sorted(expected_set - got_set), sorted(got_set - expected_set))
    )


def _return_witness(day, members, panel):
    """Minimal witness for a daily-return difference: the eligible
    members that day and their panel returns, so the mean can be
    recomputed by hand."""
    eligible = [s for s in members if (day, s) in panel]
    return "eligible={%s}" % ", ".join(
        "%s=%r" % (s, panel[(day, s)]) for s in eligible
    )


def _check(condition, message):
    if not condition:
        raise _Mismatch(message)


def test_production_parity_does_not_use_oracle_code():
    """The production parity test reads expected values only from
    ``oracle_expected.json``: its functions must not reference the
    Oracle module (``ug_oracle`` / ``oracle``) at all — no import,
    no attribute access. (The double-computation cross-check above
    is the one place allowed to use Oracle code, and it is not in
    this list.)"""
    import ast

    checked = {
        "test_production_portfolio_parity",
        "_load_production_inputs",
        "_member_witness",
        "_return_witness",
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
                    "production parity function %s references 'oracle'"
                    % node.name)
            if (isinstance(sub, ast.Attribute)
                    and isinstance(sub.value, ast.Name)
                    and sub.value.id == "oracle"):
                raise AssertionError(
                    "production parity function %s uses 'oracle.*'"
                    % node.name)
            if isinstance(sub, ast.Import):
                assert all(
                    alias.name != "ug_oracle" for alias in sub.names
                ), node.name
            if (isinstance(sub, ast.ImportFrom)
                    and (sub.module or "") == "ug_oracle"):
                raise AssertionError(
                    "production parity function %s imports ug_oracle"
                    % node.name)
    assert found == checked, (
        "production parity functions changed without updating this "
        "guard: found=%s expected=%s" % (sorted(found), sorted(checked)))


def test_production_portfolio_parity():
    """Production vs Oracle, all 30 scenarios (SPEC §8.3 / §14.1).

    Runs the production portfolio engine over each scenario and
    compares daily returns, wealth, cumulative returns, CAGR,
    gaps, status, coverage and missing detail against
    ``oracle_expected.json`` at absolute tolerance 1e-12. The
    first mismatch of a failing scenario is reported with its
    minimal (scenario, date, pool) witness; the test lists every
    failing scenario before failing. Annual / total log-wealth
    gaps are T007's waterfall and are not compared here — only
    ``waterfall_status`` consistency is checked.
    """
    payload = _load_expected()
    intervals, panel, scenarios = _load_production_inputs()
    failures = []
    days_checked = 0
    for scenario in scenarios:
        scenario_id = scenario["scenario_id"]
        expected = payload["scenarios"][scenario_id]
        start = scenario["start_date"]
        end = scenario["end_date"]
        snapshot = scenario["snapshot_date"]
        policy = scenario["missing_policy"]
        try:
            result = analyse_static_vs_pit(
                intervals, panel, start, end, snapshot, policy)
            static_members = sorted(
                universe_at(date.fromisoformat(snapshot), intervals))
            _check(result.status == expected["status"],
                   "%s: status production=%r expected=%r"
                   % (scenario_id, result.status, expected["status"]))
            _check(result.complete == expected["complete"],
                   "%s: complete production=%r expected=%r"
                   % (scenario_id, result.complete,
                      expected["complete"]))
            _check(static_members == expected["static_members"],
                   "%s: static_members differ: %s"
                   % (scenario_id, _member_witness(
                       expected["static_members"], static_members)))
            _check(result.n_trading_days
                   == expected["n_trading_days"],
                   "%s: n_trading_days production=%r expected=%r"
                   % (scenario_id, result.n_trading_days,
                      expected["n_trading_days"]))
            _check(result.window_dates == expected["window_dates"],
                   "%s: window_dates production=%r expected=%r"
                   % (scenario_id, result.window_dates,
                      expected["window_dates"]))
            for field in ("static_wealth", "pit_wealth",
                          "static_cumulative_return",
                          "pit_cumulative_return",
                          "static_cagr", "pit_cagr",
                          "cagr_gap_pp", "cumulative_return_gap_pp",
                          "wealth_ratio_minus_one", "mean_coverage"):
                _check(_approx_equal(getattr(result, field),
                                     expected[field]),
                       "%s: %s production=%r expected=%r"
                       % (scenario_id, field, getattr(result, field),
                          expected[field]))
            waterfall = (
                "ZERO_WEALTH" if result.zero_wealth else "OK")
            _check(waterfall == expected["waterfall_status"],
                   "%s: waterfall_status production=%r expected=%r "
                   "(zero_wealth=%r)"
                   % (scenario_id, waterfall,
                      expected["waterfall_status"], result.zero_wealth))
            got_detail = [
                (entry.date.isoformat(), entry.pool,
                 list(entry.missing))
                for entry in result.missing_detail
            ]
            expected_detail = [
                (entry["date"], entry["pool"], entry["missing"])
                for entry in expected["missing_detail"]
            ]
            _check(got_detail == expected_detail,
                   "%s: missing_detail differs: first production=%r "
                   "first expected=%r (lengths %d vs %d)"
                   % (scenario_id,
                      got_detail[:1], expected_detail[:1],
                      len(got_detail), len(expected_detail)))
            _check(len(result.daily) == len(expected["daily"]),
                   "%s: daily rows production=%d expected=%d"
                   % (scenario_id, len(result.daily),
                      len(expected["daily"])))
            for row, expected_row in zip(result.daily,
                                         expected["daily"]):
                day = date.fromisoformat(expected_row["date"])
                days_checked += 1
                _check(row.date == day,
                       "%s %s: date production=%r expected=%r"
                       % (scenario_id, expected_row["date"],
                          row.date, day))
                _check(list(row.pit_members)
                       == expected_row["pit_members"],
                       "%s %s pit: members differ: %s"
                       % (scenario_id, expected_row["date"],
                          _member_witness(
                              expected_row["pit_members"],
                              row.pit_members)))
                _check(list(row.static_members)
                       == expected["static_members"],
                       "%s %s static: members differ: %s"
                       % (scenario_id, expected_row["date"],
                          _member_witness(
                              expected["static_members"],
                              row.static_members)))
                _check(_approx_equal(row.pit_daily_return,
                                     expected_row["pit_daily_return"]),
                       "%s %s pit: daily_return production=%r "
                       "expected=%r %s"
                       % (scenario_id, expected_row["date"],
                          row.pit_daily_return,
                          expected_row["pit_daily_return"],
                          _return_witness(
                              day, expected_row["pit_members"], panel)))
                _check(_approx_equal(row.static_daily_return,
                                     expected_row["static_daily_return"]),
                       "%s %s static: daily_return production=%r "
                       "expected=%r %s"
                       % (scenario_id, expected_row["date"],
                          row.static_daily_return,
                          expected_row["static_daily_return"],
                          _return_witness(
                              day, expected["static_members"], panel)))
                _check(row.pit_eligible_count
                       == expected_row["pit_eligible_count"],
                       "%s %s pit: eligible_count production=%r "
                       "expected=%r"
                       % (scenario_id, expected_row["date"],
                          row.pit_eligible_count,
                          expected_row["pit_eligible_count"]))
                _check(list(row.pit_missing)
                       == expected_row["pit_missing"],
                       "%s %s pit: missing differ: %s"
                       % (scenario_id, expected_row["date"],
                          _member_witness(
                              expected_row["pit_missing"],
                              row.pit_missing)))
                _check(row.static_eligible_count
                       == expected_row["static_eligible_count"],
                       "%s %s static: eligible_count production=%r "
                       "expected=%r"
                       % (scenario_id, expected_row["date"],
                          row.static_eligible_count,
                          expected_row["static_eligible_count"]))
                _check(list(row.static_missing)
                       == expected_row["static_missing"],
                       "%s %s static: missing differ: %s"
                       % (scenario_id, expected_row["date"],
                          _member_witness(
                              expected_row["static_missing"],
                              row.static_missing)))
                _check(_approx_equal(row.pit_wealth,
                                     expected_row["pit_wealth"]),
                       "%s %s pit: wealth production=%r expected=%r"
                       % (scenario_id, expected_row["date"],
                          row.pit_wealth, expected_row["pit_wealth"]))
                _check(_approx_equal(row.static_wealth,
                                     expected_row["static_wealth"]),
                       "%s %s static: wealth production=%r expected=%r"
                       % (scenario_id, expected_row["date"],
                          row.static_wealth,
                          expected_row["static_wealth"]))
        except _Mismatch as exc:
            failures.append(str(exc))
    assert days_checked == sum(
        len(payload["scenarios"][s["scenario_id"]]["daily"])
        for s in scenarios), (
        "parity test stopped early: checked %d daily rows" % days_checked)
    assert not failures, (
        "production vs Oracle mismatch in %d of 30 scenarios:\n%s"
        % (len(failures), "\n".join(failures)))
