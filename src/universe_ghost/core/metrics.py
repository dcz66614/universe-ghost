"""Cumulative-return / CAGR metrics (SPEC 1.0.0).

Implements :func:`calculate_metrics` and :func:`compare_metrics`
(IMPLEMENTATION_PLAN §4.2 / §7 P046-T007) on the frozen formulae
of PROJECT_BOOK §7.4, from a T006 :class:`PortfolioSeries` only —
this module never recomputes daily returns and never imports
Oracle code:

- wealth ``W_p = prod(1 + r_p,t)`` over the series' defined days;
- cumulative return ``R_cum,p = W_p - 1``;
- CAGR ``W_p ** (252 / N) - 1`` where ``N`` is the number of
  effective trading days (defined days) and 252 is the frozen
  annualisation assumption (``ANNUALISATION_DAYS`` from
  :mod:`universe_ghost.core.portfolio`; the interface must display
  this assumption);
- ``ΔCAGR = CAGR_static - CAGR_PIT``, reported in percentage
  points (``cagr_gap_pp``) — a different quantity from the
  annual log-wealth-gap contributions of §7.5, which live in
  :mod:`universe_ghost.core.waterfall` and must never be labelled
  as CAGR percentage points.

All three summary figures are ``None`` when the series has no
defined day (``N == 0`` / wealth undefined). A zero wealth
(``-100%`` day) still has defined metrics: cumulative return
``-1.0`` and CAGR ``-1.0`` (``0 ** (252 / N) - 1``).

Joint vs per-pool figures: :func:`calculate_metrics` reports a
single series on its own days. In a static-vs-PIT comparison
the report figures must use the *joint* days (the days both
pools have a defined return — the same rule
:func:`compare_static_vs_pit` compounds over), because a
one-sided undefined day advances neither pool's comparison
wealth. :func:`metrics_from_comparison` /
:func:`compare_metrics_from_comparison` build the joint
figures from a :class:`ComparisonResult`; use those for any
comparison report, never the per-pool series figures.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from universe_ghost.core.portfolio import (
    ANNUALISATION_DAYS,
    ComparisonResult,
    PortfolioSeries,
)

__all__ = [
    "ANNUALISATION_DAYS",
    "Metrics",
    "MetricsComparison",
    "calculate_metrics",
    "compare_metrics",
    "compare_metrics_from_comparison",
    "metrics_from_comparison",
]


@dataclass(frozen=True)
class Metrics:
    """Cumulative-return / CAGR metrics of one pool (§7.4).

    ``wealth`` is ``W`` (``None`` when no day is defined),
    ``cumulative_return`` is ``W - 1``, ``cagr`` is
    ``W ** (252 / N) - 1`` with ``N == n_trading_days`` and the
    frozen 252 trading-day annualisation assumption
    (``annualisation_days``). ``n_trading_days`` is the number of
    effective (defined) trading days, not the window length.
    """

    wealth: float | None
    cumulative_return: float | None
    cagr: float | None
    n_trading_days: int
    annualisation_days: int = ANNUALISATION_DAYS


@dataclass(frozen=True)
class MetricsComparison:
    """Static-minus-PIT metric gaps (§7.4).

    ``cagr_gap_pp`` and ``cumulative_return_gap_pp`` are static
    minus PIT in percentage points (``None`` when either side is
    undefined); ``wealth_ratio_minus_one`` is
    ``W_static / W_PIT - 1`` (``None`` when either wealth is
    undefined or zero). The CAGR gap in percentage points is not
    a log-wealth gap and must not be confused with the waterfall
    contributions of §7.5.
    """

    static_wealth: float | None
    pit_wealth: float | None
    static_cumulative_return: float | None
    pit_cumulative_return: float | None
    static_cagr: float | None
    pit_cagr: float | None
    cagr_gap_pp: float | None
    cumulative_return_gap_pp: float | None
    wealth_ratio_minus_one: float | None


def calculate_metrics(series: PortfolioSeries) -> Metrics:
    """Compute §7.4 metrics from one pool's series.

    ``series`` must be a :class:`PortfolioSeries` (the T006
    output); anything else raises ``ValueError``. The metrics are
    recomputed from the series' wealth and effective day count
    (``W`` and ``N``) using the frozen formulae, so they agree
    with the series' own ``wealth`` / ``cumulative_return`` /
    ``cagr`` fields by construction. No daily return is
    recomputed here.
    """
    if not isinstance(series, PortfolioSeries):
        raise ValueError(
            "series must be a PortfolioSeries, got "
            f"{type(series).__name__}"
        )
    wealth = series.wealth
    n_days = series.n_trading_days
    if wealth is None or n_days == 0:
        return Metrics(
            wealth=None,
            cumulative_return=None,
            cagr=None,
            n_trading_days=0,
        )
    if not math.isfinite(wealth) or wealth < 0.0:
        raise ValueError(
            f"series wealth must be a finite number >= 0, got {wealth!r}"
        )
    cumulative = wealth - 1.0
    cagr = wealth ** (ANNUALISATION_DAYS / n_days) - 1.0
    return Metrics(
        wealth=wealth,
        cumulative_return=cumulative,
        cagr=cagr,
        n_trading_days=n_days,
    )


def compare_metrics(
    static_metrics: Metrics, pit_metrics: Metrics
) -> MetricsComparison:
    """Static-minus-PIT gaps between two :class:`Metrics` (§7.4).

    Both arguments must be :class:`Metrics`, otherwise
    ``ValueError``. ``ΔCAGR`` is returned in percentage points
    (``cagr_gap_pp``); the cumulative-return gap likewise.
    ``wealth_ratio_minus_one`` is ``W_static / W_PIT - 1`` and is
    ``None`` when either wealth is undefined or zero (a zero
    wealth makes the ratio undefined, exactly as in
    :func:`compare_static_vs_pit`).
    """
    if not isinstance(static_metrics, Metrics):
        raise ValueError(
            "static_metrics must be a Metrics, got "
            f"{type(static_metrics).__name__}"
        )
    if not isinstance(pit_metrics, Metrics):
        raise ValueError(
            "pit_metrics must be a Metrics, got "
            f"{type(pit_metrics).__name__}"
        )
    if (
        static_metrics.cagr is None
        or pit_metrics.cagr is None
    ):
        cagr_gap_pp: float | None = None
    else:
        cagr_gap_pp = (static_metrics.cagr - pit_metrics.cagr) * 100.0
    if (
        static_metrics.cumulative_return is None
        or pit_metrics.cumulative_return is None
    ):
        cumulative_gap_pp: float | None = None
    else:
        cumulative_gap_pp = (
            static_metrics.cumulative_return
            - pit_metrics.cumulative_return
        ) * 100.0
    if (
        static_metrics.wealth is None
        or pit_metrics.wealth is None
        or static_metrics.wealth == 0.0
        or pit_metrics.wealth == 0.0
    ):
        wealth_ratio: float | None = None
    else:
        wealth_ratio = (
            static_metrics.wealth / pit_metrics.wealth - 1.0
        )
    return MetricsComparison(
        static_wealth=static_metrics.wealth,
        pit_wealth=pit_metrics.wealth,
        static_cumulative_return=static_metrics.cumulative_return,
        pit_cumulative_return=pit_metrics.cumulative_return,
        static_cagr=static_metrics.cagr,
        pit_cagr=pit_metrics.cagr,
        cagr_gap_pp=cagr_gap_pp,
        cumulative_return_gap_pp=cumulative_gap_pp,
        wealth_ratio_minus_one=wealth_ratio,
    )


def _metrics_from_joint_wealth(
    wealth: float | None, n_days: int
) -> Metrics:
    """One pool's §7.4 metrics from a joint wealth and joint ``N``."""
    if wealth is None or n_days == 0:
        return Metrics(
            wealth=None,
            cumulative_return=None,
            cagr=None,
            n_trading_days=0,
        )
    if not math.isfinite(wealth) or wealth < 0.0:
        raise ValueError(
            f"wealth must be a finite number >= 0, got {wealth!r}"
        )
    return Metrics(
        wealth=wealth,
        cumulative_return=wealth - 1.0,
        cagr=wealth ** (ANNUALISATION_DAYS / n_days) - 1.0,
        n_trading_days=n_days,
    )


def metrics_from_comparison(
    comparison: ComparisonResult,
) -> tuple[Metrics, Metrics]:
    """Per-pool §7.4 metrics of a comparison, on joint days.

    Returns ``(static_metrics, pit_metrics)`` built from the
    comparison's joint wealths (``static_wealth`` /
    ``pit_wealth``) and joint effective day count
    (``n_trading_days``), so the figures agree with the
    comparison's own summary, with the waterfall (which is also
    joint-day based) and with the Oracle's expected values.
    This is the form a comparison report must use; the
    per-pool :func:`calculate_metrics` figures can differ when
    a one-sided undefined day exists (a day one pool defines
    and the other does not — the joint wealth skips it, the
    per-pool wealth does not).
    """
    if not isinstance(comparison, ComparisonResult):
        raise ValueError(
            "comparison must be a ComparisonResult, got "
            f"{type(comparison).__name__}"
        )
    return (
        _metrics_from_joint_wealth(
            comparison.static_wealth, comparison.n_trading_days
        ),
        _metrics_from_joint_wealth(
            comparison.pit_wealth, comparison.n_trading_days
        ),
    )


def compare_metrics_from_comparison(
    comparison: ComparisonResult,
) -> MetricsComparison:
    """Static-minus-PIT §7.4 gaps of a comparison, on joint days.

    Equivalent to :func:`compare_metrics` applied to
    :func:`metrics_from_comparison`; the ``ΔCAGR`` is in
    percentage points.
    """
    static_metrics, pit_metrics = metrics_from_comparison(comparison)
    return compare_metrics(static_metrics, pit_metrics)
