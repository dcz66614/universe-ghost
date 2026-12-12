"""Annual log-wealth-gap waterfall (SPEC 1.0.0).

Implements :func:`calculate_log_wealth_waterfall`
(IMPLEMENTATION_PLAN §4.2 / §7 P046-T007) on the frozen formulae
of PROJECT_BOOK §7.5, from two T006 :class:`PortfolioSeries`
(or one T006 :class:`ComparisonResult`) only — this module never
recomputes daily returns and never imports Oracle code:

- daily log-wealth growth ``g_p,t = ln(1 + r_p,t)``;
- annual contribution ``D_y = sum_t in y (g_static,t - g_PIT,t)``;
- total gap ``D = sum_y D_y = ln(W_static / W_PIT)``;
- relative terminal-wealth difference
  ``W_static / W_PIT - 1 = e**D - 1``.

The waterfall shows the ``D_y`` log-wealth-gap contributions,
which are strictly additive across years. They are a different
quantity from the ``ΔCAGR`` percentage-point gap of §7.4 (see
:mod:`universe_ghost.core.waterfall`'s sibling
:mod:`universe_ghost.core.metrics`): the two must never be
labelled as each other, and this module deliberately provides
no "percentage-point waterfall" — no such quantity is defined
by the spec.

Only jointly defined days count: a day is a comparison day when
*both* pools have a defined daily return (the same joint-day
rule as :func:`compare_static_vs_pit`), so the annual sums, the
total and the wealth ratio are all computed over exactly the
days the comparison wealth compounds over.

``ZERO_WEALTH``: if either pool has a ``-100%`` daily return on
a joint day, its wealth is zero and no finite log difference
exists. The result then carries status ``"ZERO_WEALTH"``, the
first zero-wealth date (``zero_wealth_date``), an empty annual
mapping and ``None`` for the total gap and the wealth ratio —
no finite log value is fabricated. The cumulative-return
results themselves remain defined (see :mod:`universe_ghost.core.metrics`:
wealth 0, cumulative return ``-1.0``) and are not reproduced
here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from universe_ghost.core.portfolio import (
    ComparisonResult,
    PortfolioSeries,
)

__all__ = [
    "AnnualLogWealthGap",
    "WaterfallResult",
    "calculate_log_wealth_waterfall",
    "waterfall_from_comparison",
]

#: Waterfall status when every joint log difference is defined.
WATERFALL_OK = "OK"

#: Waterfall status when a pool's wealth went to zero on a joint
#: day (§7.5): no finite log-wealth difference exists.
WATERFALL_ZERO_WEALTH = "ZERO_WEALTH"


@dataclass(frozen=True)
class AnnualLogWealthGap:
    """One year's log-wealth-gap contribution ``D_y`` (§7.5).

    ``year`` is the calendar year of the contributing days;
    ``log_wealth_gap`` is ``D_y`` — the sum over that year's
    joint days of ``ln(1 + r_static,t) - ln(1 + r_PIT,t)``.
    The unit is log-wealth difference, not CAGR percentage
    points.
    """

    year: int
    log_wealth_gap: float


@dataclass(frozen=True)
class WaterfallResult:
    """Annual log-wealth-gap waterfall (§7.5).

    ``status`` is ``"OK"`` or ``"ZERO_WEALTH"``.
    ``annual_log_wealth_gap`` maps calendar year (int) to its
    contribution ``D_y``; it is empty under ``ZERO_WEALTH``
    (no finite log difference is output) and empty when there
    is no joint defined day. ``total_log_wealth_gap`` is
    ``D = sum_y D_y`` (``None`` under ``ZERO_WEALTH`` or with
    no joint day); ``wealth_ratio_minus_one`` is ``e**D - 1``
    (``None`` under ``ZERO_WEALTH`` or with no joint day).
    ``zero_wealth_date`` is the first joint day on which either
    pool had a ``-100%`` daily return (``None`` otherwise).
    ``n_trading_days`` is the number of joint defined days.
    ``annual_contributions`` is the same annual mapping as a
    year-sorted tuple, for chart / table consumers.
    """

    status: str
    annual_log_wealth_gap: dict[int, float]
    total_log_wealth_gap: float | None
    wealth_ratio_minus_one: float | None
    zero_wealth_date: date | None
    n_trading_days: int

    @property
    def annual_contributions(self) -> tuple[AnnualLogWealthGap, ...]:
        """Annual contributions as a year-sorted tuple."""
        return tuple(
            AnnualLogWealthGap(year=year, log_wealth_gap=value)
            for year, value in sorted(self.annual_log_wealth_gap.items())
        )


def _check_series(series: object, name: str) -> PortfolioSeries:
    if not isinstance(series, PortfolioSeries):
        raise ValueError(
            f"{name} must be a PortfolioSeries, got "
            f"{type(series).__name__}"
        )
    return series


def calculate_log_wealth_waterfall(
    static_series, pit_series=None
) -> WaterfallResult:
    """Compute the §7.5 annual log-wealth-gap waterfall.

    ``static_series`` / ``pit_series`` are the two T006
    :class:`PortfolioSeries` (static first, PIT second). A single
    :class:`ComparisonResult` may be passed as ``static_series``
    instead, with ``pit_series`` left as ``None`` — see
    :func:`waterfall_from_comparison`. Anything else raises
    ``ValueError``. Daily returns are read from the series'
    ``daily`` rows only; no return is recomputed.
    """
    if isinstance(static_series, ComparisonResult):
        if pit_series is not None:
            raise ValueError(
                "when the first argument is a ComparisonResult, "
                "pit_series must be None"
            )
        return waterfall_from_comparison(static_series)
    static = _check_series(static_series, "static_series")
    pit = _check_series(pit_series, "pit_series")

    static_by_date = {
        row.date: row for row in static.daily
    }
    pit_by_date = {row.date: row for row in pit.daily}

    annual: dict[int, float] = {}
    zero_wealth_date: date | None = None
    n_days = 0

    for day in sorted(set(static_by_date) | set(pit_by_date)):
        static_row = static_by_date.get(day)
        pit_row = pit_by_date.get(day)
        static_return = (
            static_row.daily_return if static_row is not None else None
        )
        pit_return = (
            pit_row.daily_return if pit_row is not None else None
        )
        if static_return is None or pit_return is None:
            # Not a joint defined day: neither pool's comparison
            # wealth advances, and the day contributes no log gap
            # (same joint-day rule as compare_static_vs_pit).
            continue
        for value in (static_return, pit_return):
            if not math.isfinite(value) or value < -1.0:
                raise ValueError(
                    f"daily return on {day} must be finite and "
                    f">= -1.0, got {value!r}"
                )
        n_days += 1
        if static_return == -1.0 or pit_return == -1.0:
            # First zero-wealth joint day; keep scanning only to
            # count the joint days, the log sums stay undefined.
            if zero_wealth_date is None:
                zero_wealth_date = day
            continue
        gap = math.log(1.0 + static_return) - math.log(1.0 + pit_return)
        annual[day.year] = annual.get(day.year, 0.0) + gap

    if zero_wealth_date is not None:
        return WaterfallResult(
            status=WATERFALL_ZERO_WEALTH,
            annual_log_wealth_gap={},
            total_log_wealth_gap=None,
            wealth_ratio_minus_one=None,
            zero_wealth_date=zero_wealth_date,
            n_trading_days=n_days,
        )
    if n_days == 0:
        return WaterfallResult(
            status=WATERFALL_OK,
            annual_log_wealth_gap={},
            total_log_wealth_gap=None,
            wealth_ratio_minus_one=None,
            zero_wealth_date=None,
            n_trading_days=0,
        )
    total = 0.0
    for year in sorted(annual):
        total += annual[year]
    return WaterfallResult(
        status=WATERFALL_OK,
        annual_log_wealth_gap=dict(annual),
        total_log_wealth_gap=total,
        wealth_ratio_minus_one=math.exp(total) - 1.0,
        zero_wealth_date=None,
        n_trading_days=n_days,
    )


def waterfall_from_comparison(
    comparison: ComparisonResult,
) -> WaterfallResult:
    """Compute the §7.5 waterfall from a :class:`ComparisonResult`.

    Convenience wrapper over :func:`calculate_log_wealth_waterfall`
    using the comparison's ``static`` / ``pit`` series. The
    result is identical to calling the main function on those
    two series directly.
    """
    if not isinstance(comparison, ComparisonResult):
        raise ValueError(
            "comparison must be a ComparisonResult, got "
            f"{type(comparison).__name__}"
        )
    return calculate_log_wealth_waterfall(
        comparison.static, comparison.pit
    )
