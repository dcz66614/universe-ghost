"""Unit tests for the T007 metrics module.

Covers PROJECT_BOOK §7.4 and IMPLEMENTATION_PLAN §4.2 / §7
P046-T007: the §8.1 three-day hand-worked example (PIT -5.50%,
static +15.7625%, cumulative gap 21.2625pp), CAGR
``W ** (252 / N) - 1`` with the frozen 252-day annualisation,
the ``ΔCAGR`` percentage-point gap, zero-wealth metrics, and
empty / single-day boundaries.

All expected numbers below are hand-computed from the spec
text, not copied from the Oracle.
"""

from __future__ import annotations

import math
from datetime import date

import pytest

from universe_ghost.core.metrics import (
    ANNUALISATION_DAYS,
    calculate_metrics,
    compare_metrics,
    compare_metrics_from_comparison,
    metrics_from_comparison,
)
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
#
# PIT daily: -10%, 0%, +5%  -> W = 0.945, R_cum = -5.50%.
# Static daily: +5%, +5%, +5% -> W = 1.157625, R_cum = +15.7625%.
# Cumulative gap: 21.2625 percentage points.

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


def _hand_comparison():
    return analyse_static_vs_pit(
        HAND_INTERVALS, HAND_RETURNS,
        "2020-01-01", "2020-01-04", "2020-01-03",
    )


def test_annualisation_days_is_252():
    assert ANNUALISATION_DAYS == 252


def test_hand_example_metrics():
    """§8.1 / §7.4: PIT W 0.945 / R -5.50%; static W 1.157625 /
    R +15.7625%."""
    result = _hand_comparison()
    pit = calculate_metrics(result.pit)
    static = calculate_metrics(result.static)
    assert pit.n_trading_days == 3
    assert static.n_trading_days == 3
    assert pit.annualisation_days == 252
    assert static.annualisation_days == 252
    assert pit.wealth == pytest.approx(0.945, abs=TOL)
    assert pit.cumulative_return == pytest.approx(-0.055, abs=TOL)
    assert static.wealth == pytest.approx(1.157625, abs=TOL)
    assert static.cumulative_return == pytest.approx(0.157625, abs=TOL)
    # Metrics agree with the series' own §7.4 fields.
    assert pit.wealth == result.pit.wealth
    assert pit.cumulative_return == result.pit.cumulative_return
    assert pit.cagr == result.pit.cagr
    assert static.wealth == result.static.wealth
    assert static.cumulative_return == result.static.cumulative_return
    assert static.cagr == result.static.cagr


def test_hand_example_cagr():
    """§7.4: CAGR = W ** (252 / N) - 1 with N = 3.

    The static CAGR is ~218626, so an absolute 1e-12 tolerance
    is meaningless here (as in T006); relative tolerance is the
    check, exactly as for the portfolio CAGR test.
    """
    result = _hand_comparison()
    pit = calculate_metrics(result.pit)
    static = calculate_metrics(result.static)
    assert pit.cagr == pytest.approx(
        0.945 ** (252 / 3) - 1.0, rel=1e-12)
    assert static.cagr == pytest.approx(
        1.157625 ** (252 / 3) - 1.0, rel=1e-12)


def test_hand_example_cagr_gap_is_percentage_points():
    """§7.4: ΔCAGR = CAGR_static - CAGR_PIT, in percentage
    points. It is a different quantity from the §7.5 log-wealth
    gap (D = 0.2029... for this example, e**D - 1 = 0.225) and
    must not be confused with it."""
    result = _hand_comparison()
    gap = compare_metrics(
        calculate_metrics(result.static),
        calculate_metrics(result.pit),
    )
    assert gap.cagr_gap_pp == pytest.approx(
        (1.157625 ** (252 / 3) - 0.945 ** (252 / 3)) * 100.0,
        rel=1e-12)
    assert gap.cagr_gap_pp == pytest.approx(
        result.cagr_gap_pp, rel=1e-12)
    assert gap.cumulative_return_gap_pp == pytest.approx(
        21.2625, abs=TOL)
    assert gap.cumulative_return_gap_pp == pytest.approx(
        result.cumulative_return_gap_pp, abs=TOL)
    assert gap.wealth_ratio_minus_one == pytest.approx(
        1.157625 / 0.945 - 1.0, abs=TOL)
    assert gap.wealth_ratio_minus_one == pytest.approx(
        result.wealth_ratio_minus_one, abs=TOL)
    assert gap.static_wealth == pytest.approx(1.157625, abs=TOL)
    assert gap.pit_wealth == pytest.approx(0.945, abs=TOL)
    assert gap.static_cagr == pytest.approx(
        1.157625 ** (252 / 3) - 1.0, rel=1e-12)
    assert gap.pit_cagr == pytest.approx(
        0.945 ** (252 / 3) - 1.0, rel=1e-12)


def test_metrics_from_direct_series():
    """calculate_metrics works on a directly built series, not
    only via the orchestrator."""
    days = [_d("2020-01-01"), _d("2020-01-02")]
    series = calculate_portfolio_returns(
        {day: {"A"} for day in days},
        {(days[0], "A"): 0.10, (days[1], "A"): 0.10},
    )
    metrics = calculate_metrics(series)
    assert metrics.wealth == pytest.approx(1.21, abs=TOL)
    assert metrics.cumulative_return == pytest.approx(0.21, abs=TOL)
    assert metrics.cagr == pytest.approx(
        1.21 ** (252 / 2) - 1.0, rel=1e-12)
    assert metrics.n_trading_days == 2


def test_single_day_metrics():
    """N = 1: CAGR = W ** 252 - 1. A +10% day gives
    W = 1.10, R_cum = 0.10."""
    day = _d("2020-01-01")
    series = calculate_portfolio_returns(
        {day: {"A"}}, {(day, "A"): 0.10})
    metrics = calculate_metrics(series)
    assert metrics.n_trading_days == 1
    assert metrics.wealth == pytest.approx(1.10, abs=TOL)
    assert metrics.cumulative_return == pytest.approx(0.10, abs=TOL)
    assert metrics.cagr == pytest.approx(
        1.10 ** 252 - 1.0, rel=1e-12)


def test_empty_series_metrics_are_none():
    series = calculate_portfolio_returns({}, {})
    metrics = calculate_metrics(series)
    assert metrics.n_trading_days == 0
    assert metrics.wealth is None
    assert metrics.cumulative_return is None
    assert metrics.cagr is None
    assert metrics.annualisation_days == 252
    gap = compare_metrics(metrics, metrics)
    assert gap.cagr_gap_pp is None
    assert gap.cumulative_return_gap_pp is None
    assert gap.wealth_ratio_minus_one is None
    assert gap.static_wealth is None
    assert gap.pit_wealth is None


def test_zero_wealth_metrics_stay_defined():
    """A -100% day: wealth 0, cumulative return -1.0, CAGR -1.0
    (§7.4 figures stay defined; only the §7.5 log gap does not)."""
    days = [_d("2020-01-01"), _d("2020-01-02")]
    series = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): -1.0, (days[1], "Z"): 0.05},
    )
    metrics = calculate_metrics(series)
    assert metrics.wealth == 0.0
    assert metrics.cumulative_return == pytest.approx(-1.0, abs=TOL)
    assert metrics.cagr == pytest.approx(-1.0, abs=TOL)
    assert metrics.n_trading_days == 2


def test_compare_metrics_with_zero_wealth_has_no_ratio():
    days = [_d("2020-01-01"), _d("2020-01-02")]
    pit = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): -1.0, (days[1], "Z"): 0.05},
    )
    static = calculate_portfolio_returns(
        {day: {"Z"} for day in days},
        {(days[0], "Z"): 0.10, (days[1], "Z"): 0.10},
    )
    gap = compare_metrics(
        calculate_metrics(static), calculate_metrics(pit))
    assert gap.wealth_ratio_minus_one is None
    # The CAGR gap itself is still defined (-1.0 vs +21% CAGR).
    assert gap.cagr_gap_pp == pytest.approx(
        (1.21 ** (252 / 2) - 0.0) * 100.0, rel=1e-12)
    assert gap.cumulative_return_gap_pp == pytest.approx(
        121.0, abs=TOL)


def test_compare_metrics_rejects_non_metrics():
    day = _d("2020-01-01")
    series = calculate_portfolio_returns(
        {day: {"A"}}, {(day, "A"): 0.01})
    metrics = calculate_metrics(series)
    with pytest.raises(ValueError):
        compare_metrics("not metrics", metrics)
    with pytest.raises(ValueError):
        compare_metrics(metrics, series)


def test_calculate_metrics_rejects_non_series():
    with pytest.raises(ValueError):
        calculate_metrics("not a series")
    with pytest.raises(ValueError):
        calculate_metrics(None)


def test_identical_series_have_zero_gaps():
    """Same series on both sides: every gap is exactly 0."""
    result = _hand_comparison()
    gap = compare_metrics(
        calculate_metrics(result.pit), calculate_metrics(result.pit))
    assert gap.cagr_gap_pp == pytest.approx(0.0, abs=TOL)
    assert gap.cumulative_return_gap_pp == pytest.approx(0.0, abs=TOL)
    assert gap.wealth_ratio_minus_one == pytest.approx(0.0, abs=TOL)


def test_joint_metrics_skip_one_sided_undefined_day():
    """Joint metrics (from a ComparisonResult) skip a day only
    one pool defines; per-pool metrics do not. Day 2: the static
    pool has no eligible member, the PIT pool returns +20%.
    Per-pool PIT wealth compounds all three days (1.10 x 1.20 x
    1.30); joint PIT wealth skips day 2 (1.10 x 1.30). The
    report figures must be the joint ones."""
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
    result = compare_static_vs_pit(static, pit)
    assert result.n_trading_days == 2
    # Per-pool PIT metrics compound day 2.
    assert calculate_metrics(result.pit).wealth == pytest.approx(
        1.10 * 1.20 * 1.30, abs=TOL)
    assert calculate_metrics(result.pit).n_trading_days == 3
    # Joint PIT metrics skip it, with N = 2.
    static_m, pit_m = metrics_from_comparison(result)
    assert pit_m.wealth == pytest.approx(1.10 * 1.30, abs=TOL)
    assert pit_m.n_trading_days == 2
    assert pit_m.cagr == pytest.approx(
        (1.10 * 1.30) ** (252 / 2) - 1.0, rel=1e-12)
    assert static_m.wealth == pytest.approx(1.06 * 1.17, abs=TOL)
    assert static_m.n_trading_days == 2
    gap = compare_metrics_from_comparison(result)
    assert gap.cagr_gap_pp == pytest.approx(
        result.cagr_gap_pp, rel=1e-12)
    assert gap.wealth_ratio_minus_one == pytest.approx(
        result.wealth_ratio_minus_one, abs=TOL)
    assert gap.cumulative_return_gap_pp == pytest.approx(
        result.cumulative_return_gap_pp, abs=TOL)


def test_metrics_from_comparison_rejects_non_comparison():
    day = _d("2020-01-01")
    series = calculate_portfolio_returns(
        {day: {"A"}}, {(day, "A"): 0.01})
    with pytest.raises(ValueError):
        metrics_from_comparison(series)
    with pytest.raises(ValueError):
        compare_metrics_from_comparison(series)


def test_metrics_agree_with_comparison_result():
    """For every hand-built comparison, calculate_metrics on the
    per-pool series agrees with compare_static_vs_pit's summary
    figures (same W, N and 252)."""
    days = [_d("2020-01-01"), _d("2020-01-02"), _d("2020-01-03")]
    pit = calculate_portfolio_returns(
        {day: {"A"} for day in days},
        {(days[0], "A"): 0.02, (days[1], "A"): -0.01,
         (days[2], "A"): 0.03},
    )
    static = calculate_portfolio_returns(
        {day: {"A"} for day in days},
        {(days[0], "A"): 0.01, (days[1], "A"): 0.01,
         (days[2], "A"): 0.01},
    )
    result = compare_static_vs_pit(static, pit)
    assert calculate_metrics(result.static).cagr == pytest.approx(
        result.static_cagr, rel=1e-12)
    assert calculate_metrics(result.pit).cagr == pytest.approx(
        result.pit_cagr, rel=1e-12)
    assert compare_metrics(
        calculate_metrics(result.static),
        calculate_metrics(result.pit),
    ).cagr_gap_pp == pytest.approx(result.cagr_gap_pp, rel=1e-12)
    # N here is 3, so the absolute CAGR values are large; the
    # wealths themselves check at absolute tolerance.
    assert calculate_metrics(result.static).wealth == pytest.approx(
        1.01 ** 3, abs=TOL)
    assert calculate_metrics(result.pit).wealth == pytest.approx(
        1.02 * 0.99 * 1.03, abs=TOL)
    # A hand-computed N=252 case: 252 days of +1% gives
    # CAGR = W - 1 exactly (252/252 = 1).
    many_days = [date(2020, 1, 1).fromordinal(
        date(2020, 1, 1).toordinal() + i) for i in range(252)]
    long_series = calculate_portfolio_returns(
        {day: {"A"} for day in many_days},
        {(day, "A"): 0.01 for day in many_days},
    )
    long_metrics = calculate_metrics(long_series)
    assert long_metrics.n_trading_days == 252
    assert long_metrics.cagr == pytest.approx(
        long_metrics.cumulative_return, abs=1e-9)
