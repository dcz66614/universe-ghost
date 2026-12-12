"""Unit tests for the T006 static/PIT return engine.

Covers PROJECT_BOOK §7.2 / §7.3 / §7.4 and IMPLEMENTATION_PLAN
§4.2 / §7 P046-T006: the §8.1 three-day hand-worked example
(PIT -5.50%, static +15.7625%, gap 21.2625pp), the ``strict`` /
``exclude_missing`` missing-data policies, coverage reporting,
missing-never-zero, the ``-1.0`` zero-wealth case, snapshot-date
validation, empty-member days, the joint-day rule of
``compare_static_vs_pit``, and invalid-input rejection.

All expected numbers below are hand-computed from the spec text,
not copied from the Oracle.
"""

from __future__ import annotations

import math
from datetime import date

import pytest

from universe_ghost.core.portfolio import (
    analyse_static_vs_pit,
    calculate_portfolio_returns,
    compare_static_vs_pit,
)

TOL = 1e-12


def _d(text):
    year, month, day = (int(part) for part in text.split("-"))
    return date(year, month, day)


# --- PROJECT_BOOK §8.1 three-day hand-worked example -----------------------

HAND_INTERVALS = [
    {"symbol": "AAA", "valid_from": "2020-01-01",
     "valid_to": "2020-01-03", "event_type": "ADD"},
    {"symbol": "AAA", "valid_from": "2020-01-03",
     "valid_to": None, "event_type": "REMOVE"},
    {"symbol": "BBB", "valid_from": "2020-01-01",
     "valid_to": None, "event_type": "ADD"},
    {"symbol": "CCC", "valid_from": "2020-01-02",
     "valid_to": None, "event_type": "ADD"},
]

HAND_RETURNS = {
    (_d("2020-01-01"), "AAA"): -0.20,
    (_d("2020-01-01"), "BBB"): 0.00,
    (_d("2020-01-01"), "CCC"): 0.10,
    (_d("2020-01-02"), "AAA"): -0.10,
    (_d("2020-01-02"), "BBB"): 0.00,
    (_d("2020-01-02"), "CCC"): 0.10,
    (_d("2020-01-03"), "BBB"): 0.00,
    (_d("2020-01-03"), "CCC"): 0.10,
}

HAND_PIT_DAILY = [-0.10, 0.00, 0.05]
HAND_STATIC_DAILY = [0.05, 0.05, 0.05]


def _hand_comparison(policy="strict"):
    return analyse_static_vs_pit(
        HAND_INTERVALS, HAND_RETURNS,
        "2020-01-01", "2020-01-04", "2020-01-03", policy,
    )


def test_hand_example_daily_returns():
    result = _hand_comparison()
    assert result.status == "READY"
    assert result.complete is True
    assert result.n_trading_days == 3
    assert result.window_dates == 3
    for row, pit, static in zip(
            result.daily, HAND_PIT_DAILY, HAND_STATIC_DAILY):
        assert row.pit_daily_return == pytest.approx(pit, abs=TOL)
        assert row.static_daily_return == pytest.approx(static, abs=TOL)
    assert [row.pit_members for row in result.daily] == [
        ("AAA", "BBB"), ("AAA", "BBB", "CCC"), ("BBB", "CCC"),
    ]
    # Static pool is the same list every day: U(2020-01-03).
    assert all(
        row.static_members == ("BBB", "CCC") for row in result.daily
    )


def test_hand_example_cumulative_returns():
    """§8.1: PIT 0.90 x 1.00 x 1.05 = 0.945 (-5.50%);
    static 1.05^3 = 1.157625 (+15.7625%); gap 21.2625pp."""
    result = _hand_comparison()
    assert result.pit_wealth == pytest.approx(0.945, abs=TOL)
    assert result.pit_cumulative_return == pytest.approx(-0.055, abs=TOL)
    assert result.static_wealth == pytest.approx(1.157625, abs=TOL)
    assert result.static_cumulative_return == pytest.approx(
        0.157625, abs=TOL)
    assert result.cumulative_return_gap_pp == pytest.approx(
        21.2625, abs=TOL)
    # Per-pool series agree with the comparison on this window.
    assert result.pit.wealth == pytest.approx(0.945, abs=TOL)
    assert result.static.wealth == pytest.approx(1.157625, abs=TOL)
    assert result.pit.cumulative_return == pytest.approx(
        -0.055, abs=TOL)
    assert result.static.cumulative_return == pytest.approx(
        0.157625, abs=TOL)


def test_hand_example_cagr():
    """§7.4: CAGR = W^(252/N) - 1 with N = 3.

    Relative tolerance: with exponent 252/3 = 84 the absolute CAGR
    is ~2e5, so a 1-ulp difference in the accumulated wealth is
    amplified to ~1e-9 in absolute terms. The 1e-12 gate applies to
    the scenario comparisons (where 252/N is small); here the
    meaningful check is relative error.
    """
    result = _hand_comparison()
    assert result.pit_cagr == pytest.approx(
        0.945 ** (252 / 3) - 1.0, rel=1e-12)
    assert result.static_cagr == pytest.approx(
        1.157625 ** (252 / 3) - 1.0, rel=1e-12)
    assert result.cagr_gap_pp == pytest.approx(
        (1.157625 ** (252 / 3) - 0.945 ** (252 / 3)) * 100.0,
        rel=1e-12)


def test_hand_example_coverage_is_complete():
    result = _hand_comparison()
    assert result.mean_coverage == pytest.approx(1.0, abs=TOL)
    assert result.missing_detail == ()
    assert result.pit.mean_coverage == pytest.approx(1.0, abs=TOL)
    assert result.static.mean_coverage == pytest.approx(1.0, abs=TOL)
    assert all(row.coverage == 1.0 for row in result.pit.daily)
    assert all(row.coverage == 1.0 for row in result.static.daily)


def test_hand_example_via_direct_series():
    """The two named functions, called directly with hand-built
    per-day universes, give the same answer as the orchestrator."""
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    pit_universe = {
        days[0]: {"AAA", "BBB"},
        days[1]: {"AAA", "BBB", "CCC"},
        days[2]: {"BBB", "CCC"},
    }
    static_universe = {day: {"BBB", "CCC"} for day in days}
    pit = calculate_portfolio_returns(pit_universe, HAND_RETURNS)
    static = calculate_portfolio_returns(static_universe, HAND_RETURNS)
    result = compare_static_vs_pit(static, pit)
    assert result.pit_wealth == pytest.approx(0.945, abs=TOL)
    assert result.static_wealth == pytest.approx(1.157625, abs=TOL)
    assert result.cumulative_return_gap_pp == pytest.approx(
        21.2625, abs=TOL)


# --- Missing-data policies (§7.3) ------------------------------------------
#
# Members A and B, three days. B has no return row on day 1.
#   day 1: A +10%  (B missing) -> eligible mean +10%, NOT +5%
#   day 2: A +2%, B +4%        -> +3%
#   day 3: A -1%, B +3%        -> +1%
# Wealth: 1.10 x 1.03 x 1.01 = 1.14433.

MISSING_DAYS = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
MISSING_UNIVERSE = {day: {"A", "B"} for day in MISSING_DAYS}
MISSING_RETURNS = {
    (_d("2020-01-01"), "A"): 0.10,
    (_d("2020-01-02"), "A"): 0.02,
    (_d("2020-01-02"), "B"): 0.04,
    (_d("2020-01-03"), "A"): -0.01,
    (_d("2020-01-03"), "B"): 0.03,
}


def test_strict_missing_is_incomplete():
    series = calculate_portfolio_returns(
        MISSING_UNIVERSE, MISSING_RETURNS, "strict")
    assert series.status == "INCOMPLETE"
    assert series.complete is False
    assert series.n_trading_days == 3
    # Eligible-member arithmetic is still reported (for parity
    # checking) but must not be presented as complete.
    assert [row.daily_return for row in series.daily] == [
        pytest.approx(0.10, abs=TOL),
        pytest.approx(0.03, abs=TOL),
        pytest.approx(0.01, abs=TOL),
    ]
    assert series.wealth == pytest.approx(1.14433, abs=TOL)
    assert series.missing_detail[0].date == _d("2020-01-01")
    assert series.missing_detail[0].missing == ("B",)
    assert len(series.missing_detail) == 1


def test_exclude_missing_reports_partial_coverage():
    series = calculate_portfolio_returns(
        MISSING_UNIVERSE, MISSING_RETURNS, "exclude_missing")
    assert series.status == "PARTIAL_COVERAGE"
    assert series.complete is False
    assert [row.daily_return for row in series.daily] == [
        pytest.approx(0.10, abs=TOL),
        pytest.approx(0.03, abs=TOL),
        pytest.approx(0.01, abs=TOL),
    ]
    assert series.wealth == pytest.approx(1.14433, abs=TOL)
    assert [row.coverage for row in series.daily] == [
        pytest.approx(0.5, abs=TOL),
        pytest.approx(1.0, abs=TOL),
        pytest.approx(1.0, abs=TOL),
    ]
    # Required member-days 6, covered 5.
    assert series.mean_coverage == pytest.approx(5.0 / 6.0, abs=TOL)


def test_missing_is_never_zero():
    """Zero-filling B on day 1 would give +5%; the eligible-member
    mean is +10%. The two must differ — a silent zero must change
    the answer, and the production answer must be the +10% one."""
    series = calculate_portfolio_returns(
        MISSING_UNIVERSE, MISSING_RETURNS, "exclude_missing")
    assert series.daily[0].daily_return == pytest.approx(0.10, abs=TOL)
    assert series.daily[0].daily_return != pytest.approx(0.05, abs=TOL)
    # The same holds under strict: the arithmetic is identical,
    # only the status differs.
    strict = calculate_portfolio_returns(
        MISSING_UNIVERSE, MISSING_RETURNS, "strict")
    assert strict.daily[0].daily_return == pytest.approx(0.10, abs=TOL)


def test_strict_comparison_is_incomplete():
    """A missing member-day in either pool makes the comparison
    INCOMPLETE under strict, even though both series still carry
    the eligible-member arithmetic."""
    pit = calculate_portfolio_returns(
        MISSING_UNIVERSE, MISSING_RETURNS, "strict")
    static = calculate_portfolio_returns(
        MISSING_UNIVERSE, MISSING_RETURNS, "strict")
    result = compare_static_vs_pit(static, pit)
    assert result.status == "INCOMPLETE"
    assert result.complete is False
    assert result.mean_coverage == pytest.approx(5.0 / 6.0, abs=TOL)
    assert [entry.pool for entry in result.missing_detail] == [
        "pit", "static"]
    assert all(
        entry.date == _d("2020-01-01") and entry.missing == ("B",)
        for entry in result.missing_detail
    )


def test_exclude_missing_comparison_is_partial_coverage():
    pit = calculate_portfolio_returns(
        MISSING_UNIVERSE, MISSING_RETURNS, "exclude_missing")
    static = calculate_portfolio_returns(
        MISSING_UNIVERSE, MISSING_RETURNS, "exclude_missing")
    result = compare_static_vs_pit(static, pit)
    assert result.status == "PARTIAL_COVERAGE"
    assert result.complete is False
    assert result.wealth_ratio_minus_one == pytest.approx(0.0, abs=TOL)


# --- Zero wealth (§6.2 / §7.5) ----------------------------------------------

def test_minus_one_return_zeroes_wealth():
    """A single-member pool with a -100% day: wealth 0, cumulative
    return -1.0, and later days cannot revive it."""
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    universe = {day: {"Z"} for day in days}
    returns = {
        (days[0], "Z"): -1.0,
        (days[1], "Z"): 0.05,
        (days[2], "Z"): 0.02,
    }
    series = calculate_portfolio_returns(universe, returns)
    assert series.daily[0].daily_return == -1.0
    assert series.daily[0].wealth == 0.0
    assert series.daily[1].wealth == 0.0
    assert series.daily[2].wealth == 0.0
    assert series.wealth == 0.0
    assert series.cumulative_return == pytest.approx(-1.0, abs=TOL)
    assert series.cagr == pytest.approx(-1.0, abs=TOL)
    assert series.zero_wealth is True
    assert series.status == "READY"


def test_zero_wealth_comparison_has_no_wealth_ratio():
    days = [_d("2020-01-01"), _d("2020-01-02")]
    pit = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): -1.0, (days[1], "Z"): 0.05},
    )
    static = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): 0.10, (days[1], "Z"): 0.10},
    )
    result = compare_static_vs_pit(static, pit)
    assert result.zero_wealth is True
    assert result.pit_wealth == 0.0
    assert result.wealth_ratio_minus_one is None
    # Cumulative returns are still defined.
    assert result.pit_cumulative_return == pytest.approx(-1.0, abs=TOL)
    assert result.static_cumulative_return == pytest.approx(0.21, abs=TOL)


# --- Snapshot validation (§7.2) ----------------------------------------------

def test_snapshot_before_window_is_rejected():
    with pytest.raises(ValueError, match="snapshot_date"):
        analyse_static_vs_pit(
            HAND_INTERVALS, HAND_RETURNS,
            "2020-01-01", "2020-01-04", "2019-12-31",
        )


def test_snapshot_on_end_date_is_rejected():
    """The window is half-open: snapshot == end_date is outside."""
    with pytest.raises(ValueError, match="snapshot_date"):
        analyse_static_vs_pit(
            HAND_INTERVALS, HAND_RETURNS,
            "2020-01-01", "2020-01-04", "2020-01-04",
        )


def test_snapshot_after_window_is_rejected():
    with pytest.raises(ValueError, match="snapshot_date"):
        analyse_static_vs_pit(
            HAND_INTERVALS, HAND_RETURNS,
            "2020-01-01", "2020-01-04", "2020-01-10",
        )


def test_end_before_start_is_rejected():
    with pytest.raises(ValueError):
        analyse_static_vs_pit(
            HAND_INTERVALS, HAND_RETURNS,
            "2020-01-04", "2020-01-01", "2020-01-02",
        )


# --- Empty-member days --------------------------------------------------------

def test_empty_member_day():
    """Day 2 has no PIT members at all. The PIT day is undefined
    (return and wealth None, coverage None), wealth resumes from
    day 1 on day 3, and the analysis is INCOMPLETE under strict —
    even though no member was 'missing' a return that day."""
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    pit_universe = {days[0]: {"A"}, days[1]: set(), days[2]: {"A"}}
    static_universe = {day: {"A"} for day in days}
    returns = {(days[0], "A"): 0.10, (days[2], "A"): 0.20}
    pit = calculate_portfolio_returns(pit_universe, returns, "strict")
    assert pit.daily[1].daily_return is None
    assert pit.daily[1].wealth is None
    assert pit.daily[1].coverage is None
    assert pit.daily[1].members == ()
    assert pit.daily[2].wealth == pytest.approx(1.32, abs=TOL)
    assert pit.n_trading_days == 2
    assert pit.status == "INCOMPLETE"
    assert pit.complete is False
    # No member was required on the empty day, so there is no
    # missing-detail entry for it — but the mean coverage is still
    # 1.0 (2 of 2 required member-days covered).
    assert pit.missing_detail == ()
    assert pit.mean_coverage == pytest.approx(1.0, abs=TOL)

    static = calculate_portfolio_returns(
        static_universe, returns, "strict")
    assert static.daily[1].daily_return is None
    assert static.daily[1].missing == ("A",)
    assert static.mean_coverage == pytest.approx(2.0 / 3.0, abs=TOL)

    result = compare_static_vs_pit(static, pit)
    assert result.daily[1].pit_daily_return is None
    assert result.daily[1].static_daily_return is None
    assert result.daily[1].pit_wealth is None
    assert result.daily[1].static_wealth is None
    assert result.n_trading_days == 2
    assert result.pit_wealth == pytest.approx(1.32, abs=TOL)
    assert result.static_wealth == pytest.approx(1.32, abs=TOL)
    assert result.status == "INCOMPLETE"
    # Combined coverage: required 2 (pit) + 3 (static), covered 4.
    assert result.mean_coverage == pytest.approx(4.0 / 5.0, abs=TOL)
    assert len(result.missing_detail) == 1
    assert result.missing_detail[0].pool == "static"


def test_joint_day_rule_one_sided_undefined_day():
    """Day 2: the static pool has no eligible member, but the PIT
    pool does. The joint day is undefined for BOTH pools — the
    PIT comparison wealth must not advance on day 2, even though
    the PIT series on its own does."""
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    pit_universe = {day: {"A"} for day in days}
    static_universe = {
        days[0]: {"A", "B"}, days[1]: {"B"}, days[2]: {"A", "B"},
    }
    returns = {
        (days[0], "A"): 0.10, (days[0], "B"): 0.02,
        (days[1], "A"): 0.20,
        (days[2], "A"): 0.30, (days[2], "B"): 0.04,
    }
    pit = calculate_portfolio_returns(pit_universe, returns)
    static = calculate_portfolio_returns(static_universe, returns)
    # The PIT series on its own compounds all three days.
    assert pit.wealth == pytest.approx(1.10 * 1.20 * 1.30, abs=TOL)
    assert pit.n_trading_days == 3
    # The static series skips day 2.
    assert static.daily[1].daily_return is None
    assert static.wealth == pytest.approx(1.06 * 1.17, abs=TOL)
    assert static.n_trading_days == 2

    result = compare_static_vs_pit(static, pit)
    assert result.daily[1].pit_daily_return is None
    assert result.daily[1].static_daily_return is None
    assert result.n_trading_days == 2
    # Joint PIT wealth skips day 2: 1.10 x 1.30, not 1.10 x 1.20 x 1.30.
    assert result.pit_wealth == pytest.approx(1.10 * 1.30, abs=TOL)
    assert result.static_wealth == pytest.approx(1.06 * 1.17, abs=TOL)
    assert result.status == "INCOMPLETE"


# --- Input shapes and validation ----------------------------------------------

def test_nested_returns_shape_is_accepted():
    nested = {
        _d("2020-01-01"): {"AAA": -0.20, "BBB": 0.00, "CCC": 0.10},
        _d("2020-01-02"): {"AAA": -0.10, "BBB": 0.00, "CCC": 0.10},
        _d("2020-01-03"): {"BBB": 0.00, "CCC": 0.10},
    }
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    pit_universe = {
        days[0]: {"AAA", "BBB"},
        days[1]: {"AAA", "BBB", "CCC"},
        days[2]: {"BBB", "CCC"},
    }
    series = calculate_portfolio_returns(pit_universe, nested)
    assert series.wealth == pytest.approx(0.945, abs=TOL)


def test_iso_string_dates_are_accepted():
    universe = {
        "2020-01-01": ["A"],
        "2020-01-02": ["A"],
    }
    returns = {
        ("2020-01-01", "A"): 0.10,
        ("2020-01-02", "A"): 0.10,
    }
    series = calculate_portfolio_returns(universe, returns)
    assert series.wealth == pytest.approx(1.21, abs=TOL)
    assert series.dates == (_d("2020-01-01"), _d("2020-01-02"))


def test_empty_window_series():
    series = calculate_portfolio_returns({}, {})
    assert series.dates == ()
    assert series.daily == ()
    assert series.n_trading_days == 0
    assert series.window_dates == 0
    assert series.wealth is None
    assert series.cumulative_return is None
    assert series.cagr is None
    assert series.status == "READY"
    assert series.complete is True
    assert series.mean_coverage == 1.0
    result = compare_static_vs_pit(series, series)
    assert result.n_trading_days == 0
    assert result.static_wealth is None
    assert result.cagr_gap_pp is None
    assert result.cumulative_return_gap_pp is None
    assert result.wealth_ratio_minus_one is None
    assert result.status == "READY"


def test_unknown_policy_is_rejected():
    with pytest.raises(ValueError, match="missing policy"):
        calculate_portfolio_returns(
            {_d("2020-01-01"): {"A"}},
            {(_d("2020-01-01"), "A"): 0.01},
            "fill_zero",
        )
    with pytest.raises(ValueError, match="missing policy"):
        analyse_static_vs_pit(
            HAND_INTERVALS, HAND_RETURNS,
            "2020-01-01", "2020-01-04", "2020-01-03", "bogus",
        )


def test_return_below_minus_one_is_rejected():
    with pytest.raises(ValueError, match=">= -1.0"):
        calculate_portfolio_returns(
            {_d("2020-01-01"): {"A"}},
            {(_d("2020-01-01"), "A"): -1.5},
        )


def test_non_finite_return_is_rejected():
    for bad in (math.inf, -math.inf, math.nan):
        with pytest.raises(ValueError, match="finite"):
            calculate_portfolio_returns(
                {_d("2020-01-01"): {"A"}},
                {(_d("2020-01-01"), "A"): bad},
            )


def test_malformed_inputs_are_rejected():
    with pytest.raises(ValueError):
        calculate_portfolio_returns(
            {_d("2020-01-01"): "A"},  # a bare string is not a list
            {(_d("2020-01-01"), "A"): 0.01},
        )
    with pytest.raises(ValueError):
        calculate_portfolio_returns(
            {_d("2020-01-01"): {"A"}},
            {"2020-01-01": 0.01},  # neither flat nor nested shape
        )
    with pytest.raises(ValueError):
        calculate_portfolio_returns(
            ["2020-01-01"],  # not a mapping
            {(_d("2020-01-01"), "A"): 0.01},
        )
    with pytest.raises(ValueError):
        calculate_portfolio_returns(
            {_d("2020-01-01"): {"A"}},
            {(_d("2020-01-01"), "A"): "0.01"},  # not a number
        )
    with pytest.raises(ValueError, match="same missing-data policy"):
        static = calculate_portfolio_returns(
            {_d("2020-01-01"): {"A"}},
            {(_d("2020-01-01"), "A"): 0.01},
            "strict",
        )
        pit = calculate_portfolio_returns(
            {_d("2020-01-01"): {"A"}},
            {(_d("2020-01-01"), "A"): 0.01},
            "exclude_missing",
        )
        compare_static_vs_pit(static, pit)


def test_compare_rejects_non_series():
    with pytest.raises(ValueError):
        compare_static_vs_pit("not a series", None)


# ------------------------------------------------------------------
# _normalise_returns fast path — FIX-PERF-01
# ------------------------------------------------------------------

from datetime import datetime, timedelta  # noqa: E402

from universe_ghost.core.portfolio import _normalise_returns  # noqa: E402


def test_normalise_returns_fast_path_widens_ints():
    panel = _normalise_returns(
        {(date(2020, 1, 1), "AAA"): 1, (date(2020, 1, 1), "BBB"): 0.5}
    )
    assert panel == {
        (date(2020, 1, 1), "AAA"): 1.0,
        (date(2020, 1, 1), "BBB"): 0.5,
    }
    assert all(type(v) is float for v in panel.values())


def test_normalise_returns_fast_path_matches_slow_shape():
    import random

    rng = random.Random(7)
    panel_in = {
        (date(2020, 1, 1) + timedelta(days=i), f"S{j:03d}"): rng.uniform(-0.5, 0.5)
        for i in range(50)
        for j in range(200)
    }
    panel = _normalise_returns(panel_in)
    assert panel == panel_in
    assert len(panel) == 50 * 200


def test_normalise_returns_whitespace_symbol_still_stripped():
    panel = _normalise_returns({(date(2020, 1, 1), " AAA "): 0.01})
    assert panel == {(date(2020, 1, 1), "AAA"): 0.01}


def test_normalise_returns_bool_value_rejected():
    with pytest.raises(ValueError):
        _normalise_returns({(date(2020, 1, 1), "AAA"): True})


def test_normalise_returns_datetime_key_kept_as_is():
    stamp = datetime(2020, 1, 1, 12, 0, 0)
    panel = _normalise_returns({(stamp, "AAA"): 0.01})
    assert panel == {(stamp, "AAA"): 0.01}
