"""Oracle self-tests (P046-T005).

These tests check the independent Oracle against the frozen spec
(PROJECT_BOOK §7/§8.1) using only hand-built data and the raw
fixtures. They never import any production module
(``src/universe_ghost/core/``): the Oracle is the truth source, and
these tests verify the Oracle itself before any production code is
compared against it.
"""

import csv
import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ug_oracle as oracle  # noqa: E402  (local Oracle under test)

TOL = 1e-12

# --- PROJECT_BOOK §8.1 three-day hand-worked example -----------------------

HAND_MEMBERSHIP = """symbol,valid_from,valid_to,event_type
AAA,2020-01-01,2020-01-03,ADD
AAA,2020-01-03,,REMOVE
BBB,2020-01-01,,ADD
CCC,2020-01-02,,ADD
"""

HAND_RETURNS = """date,symbol,total_return
2020-01-01,AAA,-0.20
2020-01-01,BBB,0.00
2020-01-01,CCC,0.10
2020-01-02,AAA,-0.10
2020-01-02,BBB,0.00
2020-01-02,CCC,0.10
2020-01-03,BBB,0.00
2020-01-03,CCC,0.10
"""

# Expected daily returns from §8.1 (PIT, static).
HAND_DAILY = [
    ("2020-01-01", -0.10, 0.05),
    ("2020-01-02", 0.00, 0.05),
    ("2020-01-03", 0.05, 0.05),
]


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _hand_result(tmp_path, returns_text=HAND_RETURNS, policy="strict"):
    mem = _write(tmp_path, "universe_membership.csv", HAND_MEMBERSHIP)
    ret = _write(tmp_path, "returns.csv", returns_text)
    intervals = oracle.load_membership(mem)
    returns, dates = oracle.load_returns(ret)
    return oracle.analyse(
        intervals, returns, dates,
        oracle.parse_iso_date("2020-01-01"),
        oracle.parse_iso_date("2020-01-04"),
        oracle.parse_iso_date("2020-01-03"),
        policy,
    )


def test_hand_example_daily_returns(tmp_path):
    result = _hand_result(tmp_path)
    assert result["status"] == "READY"
    assert result["n_trading_days"] == 3
    for row, (day, pit, static) in zip(result["daily"], HAND_DAILY):
        assert row["date"] == day
        assert row["pit_daily_return"] == pytest.approx(pit, abs=TOL)
        assert row["static_daily_return"] == pytest.approx(static, abs=TOL)


def test_hand_example_cumulative_wealth(tmp_path):
    """§8.1: PIT 0.90 x 1.00 x 1.05 = 0.945 (-5.50%);
    static 1.05^3 = 1.157625 (+15.7625%)."""
    result = _hand_result(tmp_path)
    assert result["pit_wealth"] == pytest.approx(0.945, abs=TOL)
    assert result["pit_cumulative_return"] == pytest.approx(-0.055, abs=TOL)
    assert result["static_wealth"] == pytest.approx(1.157625, abs=TOL)
    assert result["static_cumulative_return"] == pytest.approx(
        0.157625, abs=TOL)
    assert result["cumulative_return_gap_pp"] == pytest.approx(
        21.2625, abs=TOL)


def test_hand_example_cagr_formula(tmp_path):
    """§7.4: CAGR = W^(252/N) - 1 with N = 3.

    Relative tolerance: with exponent 252/3 = 84 the absolute CAGR is
    ~2e5, so a 1-ulp difference in the accumulated wealth (~1e-16)
    is amplified to ~1e-9 in absolute terms. The 1e-12 gate in the
    spec applies to the scenario comparisons (where 252/N <= 252 and
    wealth is near 1); here the meaningful check is relative error.
    """
    result = _hand_result(tmp_path)
    assert result["pit_cagr"] == pytest.approx(
        0.945 ** (252 / 3) - 1.0, rel=1e-12)
    assert result["static_cagr"] == pytest.approx(
        1.157625 ** (252 / 3) - 1.0, rel=1e-12)


def test_hand_example_waterfall_additivity(tmp_path):
    """§7.5: annual D_y sums to total D = ln(W_static / W_pit)."""
    result = _hand_result(tmp_path)
    assert result["waterfall_status"] == "OK"
    assert result["annual_log_wealth_gap"] == {"2020": pytest.approx(
        math.log(1.157625 / 0.945), abs=TOL)}
    assert result["total_log_wealth_gap"] == pytest.approx(
        math.log(1.157625 / 0.945), abs=TOL)
    assert result["wealth_ratio_minus_one"] == pytest.approx(
        1.157625 / 0.945 - 1.0, abs=TOL)


def test_boundary_valid_from_inclusive_valid_to_exclusive(tmp_path):
    """§7.1: date == valid_from is included; date == valid_to is not."""
    mem = _write(tmp_path, "universe_membership.csv", HAND_MEMBERSHIP)
    intervals = oracle.load_membership(mem)
    d = oracle.parse_iso_date
    # AAA: [2020-01-01, 2020-01-03); CCC joins 2020-01-02.
    assert oracle.universe_at(d("2020-01-01"), intervals) == {"AAA", "BBB"}
    assert oracle.universe_at(d("2020-01-02"), intervals) == {
        "AAA", "BBB", "CCC"}
    assert oracle.universe_at(d("2020-01-03"), intervals) == {"BBB", "CCC"}
    assert oracle.universe_at(d("2019-12-31"), intervals) == set()
    # REMOVE/DELIST rows never define an interval on their own.
    assert "AAA" not in oracle.universe_at(d("2020-01-03"), intervals)


def test_adjacent_intervals_do_not_overlap(tmp_path):
    """§7.1: [a, b) and [b, c) — day b belongs to the later interval."""
    text = (
        "symbol,valid_from,valid_to,event_type\n"
        "AAA,2020-01-01,2020-01-03,ADD\n"
        "AAA,2020-01-03,,REENTRY\n"
        "AAA,2020-01-03,,REMOVE\n"
    )
    mem = _write(tmp_path, "universe_membership.csv", text)
    intervals = oracle.load_membership(mem)
    d = oracle.parse_iso_date
    assert oracle.universe_at(d("2020-01-02"), intervals) == {"AAA"}
    assert oracle.universe_at(d("2020-01-03"), intervals) == {"AAA"}
    assert oracle.universe_at(d("2020-01-04"), intervals) == {"AAA"}


def test_zero_wealth_produces_no_finite_log_gap(tmp_path):
    """§7.5: a -100% day zeroes wealth; no finite log difference."""
    membership = (
        "symbol,valid_from,valid_to,event_type\n"
        "AAA,2020-01-01,,ADD\n"
        "BBB,2020-01-01,,ADD\n"
    )
    returns = (
        "date,symbol,total_return\n"
        "2020-01-01,AAA,-1.0\n"
        "2020-01-01,BBB,0.10\n"
        "2020-01-02,AAA,0.10\n"
        "2020-01-02,BBB,0.10\n"
    )
    mem = _write(tmp_path, "universe_membership.csv", membership)
    ret = _write(tmp_path, "returns.csv", returns)
    intervals = oracle.load_membership(mem)
    returns_map, dates = oracle.load_returns(ret)
    result = oracle.analyse(
        intervals, returns_map, dates,
        oracle.parse_iso_date("2020-01-01"),
        oracle.parse_iso_date("2020-01-03"),
        oracle.parse_iso_date("2020-01-01"),
        "strict",
    )
    # PIT day 1: mean(-1.0, 0.10) = -0.45, not -1.0, so PIT survives;
    # use a single-member static pool instead for the -1.0 case below.
    assert result["waterfall_status"] == "OK"

    single = (
        "symbol,valid_from,valid_to,event_type\n"
        "AAA,2020-01-01,,ADD\n"
    )
    single_returns = (
        "date,symbol,total_return\n"
        "2020-01-01,AAA,-1.0\n"
        "2020-01-02,AAA,0.10\n"
    )
    mem2 = _write(tmp_path, "m2.csv", single)
    ret2 = _write(tmp_path, "r2.csv", single_returns)
    intervals2 = oracle.load_membership(mem2)
    returns2, dates2 = oracle.load_returns(ret2)
    result2 = oracle.analyse(
        intervals2, returns2, dates2,
        oracle.parse_iso_date("2020-01-01"),
        oracle.parse_iso_date("2020-01-03"),
        oracle.parse_iso_date("2020-01-01"),
        "strict",
    )
    assert result2["pit_wealth"] == pytest.approx(0.0, abs=TOL)
    assert result2["pit_cumulative_return"] == pytest.approx(-1.0, abs=TOL)
    assert result2["waterfall_status"] == "ZERO_WEALTH"
    assert result2["annual_log_wealth_gap"] is None
    assert result2["total_log_wealth_gap"] is None
    assert result2["wealth_ratio_minus_one"] is None


def test_strict_missing_is_incomplete_and_never_zero_filled(tmp_path):
    """§7.3: a missing member is INCOMPLETE under strict and is never
    counted as a 0 return. Here CCC has no 2020-01-01 return row, so
    the static pool that day is {BBB} alone -> 0.00, not (0+0.10)/2."""
    returns_no_ccc_day1 = (
        "date,symbol,total_return\n"
        "2020-01-01,AAA,-0.20\n"
        "2020-01-01,BBB,0.00\n"
        "2020-01-02,AAA,-0.10\n"
        "2020-01-02,BBB,0.00\n"
        "2020-01-02,CCC,0.10\n"
        "2020-01-03,BBB,0.00\n"
        "2020-01-03,CCC,0.10\n"
    )
    result = _hand_result(tmp_path, returns_no_ccc_day1, "strict")
    assert result["status"] == "INCOMPLETE"
    assert result["complete"] is False
    assert result["daily"][0]["static_daily_return"] == pytest.approx(
        0.0, abs=TOL)
    assert result["daily"][0]["static_missing"] == ["CCC"]
    assert result["missing_detail"] == [
        {"date": "2020-01-01", "pool": "static", "missing": ["CCC"]}]
    # The PIT pool is unaffected (CCC was not a PIT member on day 1).
    assert result["daily"][0]["pit_daily_return"] == pytest.approx(
        -0.10, abs=TOL)


def test_exclude_missing_reports_partial_coverage(tmp_path):
    returns_no_ccc_day1 = (
        "date,symbol,total_return\n"
        "2020-01-01,AAA,-0.20\n"
        "2020-01-01,BBB,0.00\n"
        "2020-01-02,AAA,-0.10\n"
        "2020-01-02,BBB,0.00\n"
        "2020-01-02,CCC,0.10\n"
        "2020-01-03,BBB,0.00\n"
        "2020-01-03,CCC,0.10\n"
    )
    result = _hand_result(tmp_path, returns_no_ccc_day1, "exclude_missing")
    assert result["status"] == "PARTIAL_COVERAGE"
    assert result["complete"] is False
    # Required member-days: (2+2) + (3+2) + (2+2) = 13; covered 12.
    assert result["mean_coverage"] == pytest.approx(12 / 13, abs=TOL)


def test_snapshot_outside_window_is_rejected(tmp_path):
    mem = _write(tmp_path, "universe_membership.csv", HAND_MEMBERSHIP)
    ret = _write(tmp_path, "returns.csv", HAND_RETURNS)
    intervals = oracle.load_membership(mem)
    returns, dates = oracle.load_returns(ret)
    d = oracle.parse_iso_date
    with pytest.raises(ValueError):
        oracle.analyse(intervals, returns, dates,
                       d("2020-01-01"), d("2020-01-04"), d("2020-01-04"),
                       "strict")


def test_oracle_source_is_independent_of_production():
    """§8.1: the Oracle must not import, call or copy production code.

    Checked on the parsed AST + token stream, not on raw text, so
    that mentions inside the module docstring (which *names* the
    production package only to forbid using it) do not false-positive:
    no import of ``universe_ghost`` / pandas / NumPy / DuckDB /
    Pydantic, and no code token referencing ``universe_ghost``.
    """
    import ast
    import io
    import tokenize

    path = Path(__file__).resolve().parent / "ug_oracle.py"
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported_roots.add(node.module.split(".")[0])
    for forbidden in ("universe_ghost", "pandas", "numpy", "duckdb",
                      "pydantic", "src"):
        assert forbidden not in imported_roots, forbidden
    names = {tok.string for tok in tokenize.generate_tokens(
        io.StringIO(source).readline)
        if tok.type == tokenize.NAME}
    assert "universe_ghost" not in names
    assert "pandas" not in names
    assert "numpy" not in names
    assert "duckdb" not in names
    assert "csv" in names and "math" in names
