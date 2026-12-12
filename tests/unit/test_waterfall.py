"""Unit tests for the T007 log-wealth-gap waterfall module.

Covers PROJECT_BOOK §7.5 and IMPLEMENTATION_PLAN §4.2 / §7
P046-T007: the §8.1 three-day hand-worked example, the annual
additivity identity (``sum_y D_y == D == ln(W_static / W_PIT)``),
the relative terminal-wealth difference (``e**D - 1``),
``ZERO_WEALTH`` (no finite log value is output), the joint-day
rule, multi-year contributions, and empty / single-day
boundaries.

All expected numbers below are hand-computed from the spec
text, not copied from the Oracle. No "percentage-point
waterfall" is tested anywhere — the spec defines no such
quantity.
"""

from __future__ import annotations

import math
from datetime import date

import pytest

from universe_ghost.core.metrics import calculate_metrics
from universe_ghost.core.portfolio import (
    analyse_static_vs_pit,
    calculate_portfolio_returns,
    compare_static_vs_pit,
)
from universe_ghost.core.waterfall import (
    WATERFALL_OK,
    WATERFALL_ZERO_WEALTH,
    calculate_log_wealth_waterfall,
    waterfall_from_comparison,
)

TOL = 1e-12


def _d(text):
    year, month, day = (int(part) for part in text.split("-"))
    return date(year, month, day)


# --- PROJECT_BOOK §8.1 three-day hand-worked example -----------------------
#
# PIT daily: -10%, 0%, +5%; static daily: +5%, +5%, +5%.
# g_static,t = ln(1.05) each day; g_PIT,t = ln(0.90), ln(1), ln(1.05).
# D_2020 = (ln1.05 - ln0.90) + (ln1.05 - ln1) + (ln1.05 - ln1.05)
#        = ln(1.157625 / 0.945) = 0.20294084399669038 (hand value).
# W_static / W_PIT - 1 = 1.157625 / 0.945 - 1 = 0.225.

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

HAND_D_TOTAL = (
    (math.log(1.05) - math.log(0.90))
    + (math.log(1.05) - math.log(1.0))
    + (math.log(1.05) - math.log(1.05))
)


def _hand_comparison():
    return analyse_static_vs_pit(
        HAND_INTERVALS, HAND_RETURNS,
        "2020-01-01", "2020-01-04", "2020-01-03",
    )


def test_hand_example_waterfall():
    result = _hand_comparison()
    waterfall = calculate_log_wealth_waterfall(
        result.static, result.pit)
    assert waterfall.status == WATERFALL_OK
    assert waterfall.status == "OK"
    assert waterfall.n_trading_days == 3
    assert waterfall.zero_wealth_date is None
    assert waterfall.annual_log_wealth_gap == {
        2020: pytest.approx(HAND_D_TOTAL, abs=TOL),
    }
    assert waterfall.total_log_wealth_gap == pytest.approx(
        HAND_D_TOTAL, abs=TOL)
    assert waterfall.wealth_ratio_minus_one == pytest.approx(
        0.225, abs=TOL)
    assert waterfall.annual_contributions[0].year == 2020
    assert waterfall.annual_contributions[0].log_wealth_gap == (
        pytest.approx(HAND_D_TOTAL, abs=TOL))


def test_hand_example_additivity_identity():
    """§7.5: sum_y D_y == D == ln(W_static / W_PIT), and
    e**D - 1 == W_static / W_PIT - 1."""
    result = _hand_comparison()
    waterfall = calculate_log_wealth_waterfall(
        result.static, result.pit)
    annual_sum = math.fsum(waterfall.annual_log_wealth_gap.values())
    assert annual_sum == pytest.approx(
        waterfall.total_log_wealth_gap, abs=TOL)
    assert waterfall.total_log_wealth_gap == pytest.approx(
        math.log(result.static_wealth / result.pit_wealth), abs=TOL)
    assert waterfall.wealth_ratio_minus_one == pytest.approx(
        math.exp(waterfall.total_log_wealth_gap) - 1.0, abs=TOL)
    assert waterfall.wealth_ratio_minus_one == pytest.approx(
        result.static_wealth / result.pit_wealth - 1.0, abs=TOL)
    # Cross-check against the §7.4 metrics module (same W).
    assert calculate_metrics(result.static).wealth == pytest.approx(
        result.static_wealth, abs=TOL)


def test_waterfall_from_comparison_matches_direct_call():
    result = _hand_comparison()
    direct = calculate_log_wealth_waterfall(result.static, result.pit)
    via_comparison = waterfall_from_comparison(result)
    assert via_comparison == direct
    assert calculate_log_wealth_waterfall(result) == direct


def test_waterfall_is_not_a_cagr_percentage_point_gap():
    """The log gap D (0.2029...) and the CAGR gap in percentage
    points (~21862677pp for this 3-day example) are different
    quantities; the waterfall must carry the log gap, never the
    CAGR gap."""
    result = _hand_comparison()
    waterfall = calculate_log_wealth_waterfall(
        result.static, result.pit)
    assert waterfall.total_log_wealth_gap == pytest.approx(
        HAND_D_TOTAL, abs=TOL)
    assert waterfall.total_log_wealth_gap != pytest.approx(
        result.cagr_gap_pp, abs=TOL)
    assert waterfall.total_log_wealth_gap != pytest.approx(
        result.cumulative_return_gap_pp, abs=TOL)


def test_multi_year_annual_contributions_add_up():
    """Two calendar years, hand-computed per-year D_y.

    2020: static +10%, PIT 0%  -> D_2020 = ln(1.10) - ln(1) = ln1.10.
    2021: static 0%, PIT +10%  -> D_2021 = ln(1) - ln(1.10) = -ln1.10.
    Total D = 0, wealth ratio 0 — the years cancel exactly.
    """
    days_2020 = [_d("2020-12-31")]
    days_2021 = [_d("2021-01-01")]
    days = days_2020 + days_2021
    pit = calculate_portfolio_returns(
        {day: {"A"} for day in days},
        {(days_2020[0], "A"): 0.00, (days_2021[0], "A"): 0.10},
    )
    static = calculate_portfolio_returns(
        {day: {"A"} for day in days},
        {(days_2020[0], "A"): 0.10, (days_2021[0], "A"): 0.00},
    )
    waterfall = calculate_log_wealth_waterfall(static, pit)
    assert waterfall.status == "OK"
    assert waterfall.n_trading_days == 2
    assert waterfall.annual_log_wealth_gap == {
        2020: pytest.approx(math.log(1.10), abs=TOL),
        2021: pytest.approx(-math.log(1.10), abs=TOL),
    }
    assert waterfall.total_log_wealth_gap == pytest.approx(0.0, abs=TOL)
    assert waterfall.wealth_ratio_minus_one == pytest.approx(
        0.0, abs=TOL)
    assert [c.year for c in waterfall.annual_contributions] == [
        2020, 2021]
    annual_sum = math.fsum(waterfall.annual_log_wealth_gap.values())
    assert annual_sum == pytest.approx(
        waterfall.total_log_wealth_gap, abs=TOL)
    assert waterfall.total_log_wealth_gap == pytest.approx(
        math.log(static.wealth / pit.wealth), abs=TOL)


def test_identical_series_have_zero_waterfall():
    result = _hand_comparison()
    waterfall = calculate_log_wealth_waterfall(
        result.pit, result.pit)
    assert waterfall.status == "OK"
    assert waterfall.total_log_wealth_gap == pytest.approx(0.0, abs=TOL)
    assert waterfall.wealth_ratio_minus_one == pytest.approx(
        0.0, abs=TOL)
    assert all(
        value == pytest.approx(0.0, abs=TOL)
        for value in waterfall.annual_log_wealth_gap.values()
    )


# --- ZERO_WEALTH (§6.2 / §7.5) ----------------------------------------------

def test_zero_wealth_pit_pool():
    """PIT pool has a -100% day: status ZERO_WEALTH, the zero
    date is reported, and NO finite log value is output — annual
    is empty, total and wealth ratio are None."""
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    pit = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): 0.05, (days[1], "Z"): -1.0,
         (days[2], "Z"): 0.02},
    )
    static = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): 0.10, (days[1], "Z"): 0.10,
         (days[2], "Z"): 0.10},
    )
    waterfall = calculate_log_wealth_waterfall(static, pit)
    assert waterfall.status == WATERFALL_ZERO_WEALTH
    assert waterfall.status == "ZERO_WEALTH"
    assert waterfall.zero_wealth_date == _d("2020-01-02")
    assert waterfall.annual_log_wealth_gap == {}
    assert waterfall.total_log_wealth_gap is None
    assert waterfall.wealth_ratio_minus_one is None
    assert waterfall.annual_contributions == ()
    assert waterfall.n_trading_days == 3
    # The cumulative results themselves stay defined (metrics).
    assert calculate_metrics(pit).wealth == 0.0
    assert calculate_metrics(pit).cumulative_return == pytest.approx(
        -1.0, abs=TOL)
    assert calculate_metrics(static).wealth == pytest.approx(
        1.331, abs=TOL)


def test_zero_wealth_static_pool():
    days = [_d("2020-06-01"), _d("2020-06-02")]
    pit = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): 0.05, (days[1], "Z"): 0.05},
    )
    static = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): -1.0, (days[1], "Z"): 0.05},
    )
    waterfall = calculate_log_wealth_waterfall(static, pit)
    assert waterfall.status == "ZERO_WEALTH"
    assert waterfall.zero_wealth_date == _d("2020-06-01")
    assert waterfall.total_log_wealth_gap is None
    assert waterfall.wealth_ratio_minus_one is None
    assert waterfall.annual_log_wealth_gap == {}


def test_zero_wealth_first_date_wins():
    """Two -100% days: the reported date is the first one."""
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    pit = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): -1.0, (days[1], "Z"): -1.0,
         (days[2], "Z"): 0.02},
    )
    static = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): 0.10, (days[1], "Z"): 0.10,
         (days[2], "Z"): 0.10},
    )
    waterfall = calculate_log_wealth_waterfall(static, pit)
    assert waterfall.status == "ZERO_WEALTH"
    assert waterfall.zero_wealth_date == _d("2020-01-01")


def test_zero_wealth_via_comparison():
    result = compare_static_vs_pit(
        calculate_portfolio_returns(
            {_d("2020-01-01"): {"Z"}},
            {(_d("2020-01-01"), "Z"): 0.10},
        ),
        calculate_portfolio_returns(
            {_d("2020-01-01"): {"Z"}},
            {(_d("2020-01-01"), "Z"): -1.0},
        ),
    )
    assert result.zero_wealth is True
    waterfall = waterfall_from_comparison(result)
    assert waterfall.status == "ZERO_WEALTH"
    assert waterfall.zero_wealth_date == _d("2020-01-01")
    assert waterfall.total_log_wealth_gap is None


# --- Joint-day rule and boundaries ------------------------------------------

def test_one_sided_undefined_day_contributes_nothing():
    """Day 2: the static pool has no eligible member, the PIT
    pool does. The joint day is undefined for both, so it
    contributes no log gap and does not count as a trading day
    — mirroring compare_static_vs_pit's joint-day rule."""
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    pit = calculate_portfolio_returns(
        {day: {"A"} for day in days},
        {(days[0], "A"): 0.10, (days[1], "A"): 0.20,
         (days[2], "A"): 0.30},
    )
    static = calculate_portfolio_returns(
        {days[0]: {"A", "B"}, days[1]: {"B"}, days[2]: {"A", "B"}},
        {(days[0], "A"): 0.10, (days[0], "B"): 0.02,
         (days[2], "A"): 0.30, (days[2], "B"): 0.04},
    )
    waterfall = calculate_log_wealth_waterfall(static, pit)
    assert waterfall.status == "OK"
    assert waterfall.n_trading_days == 2
    expected_total = (
        (math.log(1.06) - math.log(1.10))
        + (math.log(1.17) - math.log(1.30))
    )
    assert waterfall.total_log_wealth_gap == pytest.approx(
        expected_total, abs=TOL)
    assert waterfall.annual_log_wealth_gap == {
        2020: pytest.approx(expected_total, abs=TOL),
    }


def test_empty_series_waterfall():
    empty = calculate_portfolio_returns({}, {})
    waterfall = calculate_log_wealth_waterfall(empty, empty)
    assert waterfall.status == "OK"
    assert waterfall.n_trading_days == 0
    assert waterfall.annual_log_wealth_gap == {}
    assert waterfall.total_log_wealth_gap is None
    assert waterfall.wealth_ratio_minus_one is None
    assert waterfall.zero_wealth_date is None


def test_single_day_waterfall():
    """One joint day: D = D_2020 = ln(1.20) - ln(1.10), and
    e**D - 1 = 1.20 / 1.10 - 1."""
    day = _d("2020-05-04")
    pit = calculate_portfolio_returns(
        {day: {"A"}}, {(day, "A"): 0.10})
    static = calculate_portfolio_returns(
        {day: {"A"}}, {(day, "A"): 0.20})
    waterfall = calculate_log_wealth_waterfall(static, pit)
    assert waterfall.status == "OK"
    assert waterfall.n_trading_days == 1
    assert waterfall.annual_log_wealth_gap == {
        2020: pytest.approx(math.log(1.20) - math.log(1.10), abs=TOL),
    }
    assert waterfall.total_log_wealth_gap == pytest.approx(
        math.log(1.20 / 1.10), abs=TOL)
    assert waterfall.wealth_ratio_minus_one == pytest.approx(
        1.20 / 1.10 - 1.0, abs=TOL)


def test_waterfall_rejects_non_series():
    day = _d("2020-01-01")
    series = calculate_portfolio_returns(
        {day: {"A"}}, {(day, "A"): 0.01})
    with pytest.raises(ValueError):
        calculate_log_wealth_waterfall("not a series", series)
    with pytest.raises(ValueError):
        calculate_log_wealth_waterfall(series, None)
    with pytest.raises(ValueError):
        waterfall_from_comparison(series)
    with pytest.raises(ValueError):
        calculate_log_wealth_waterfall(
            compare_static_vs_pit(series, series), series)
