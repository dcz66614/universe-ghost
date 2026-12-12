"""Static-pool vs point-in-time-pool return engine (SPEC 1.0.0).

Implements :func:`calculate_portfolio_returns`,
:func:`compare_static_vs_pit` and :func:`analyse_static_vs_pit`
(IMPLEMENTATION_PLAN §4.2, §7 P046-T006) on the frozen semantics of
PROJECT_BOOK §7.2 / §7.3 / §7.4:

- Analysis window ``[start_date, end_date)``; the static pool
  ``U_static = U(snapshot_date)`` is one fixed member list for the
  whole window, ``snapshot_date`` must lie inside the window; the
  history (point-in-time) pool uses ``U_pit(t) = U(t)`` per day.
- Both pools use the same return panel, the same return basis, the
  same date sequence and the same equal-weight daily-rebalanced
  rule ``daily_equal_weight_rebalanced``: ``r_p,t`` is the mean
  return over the day's *eligible* members ``E(p, t)`` — pool
  members that have a return row that day.
- Missing returns are never replaced by 0, never forward-filled,
  never guessed. ``strict`` (default): any member-day missing a
  return makes the analysis ``INCOMPLETE`` — the eligible-member
  arithmetic is still reported for parity checking, but
  ``complete`` is ``False`` and no completeness-passed conclusion
  may be drawn from it. ``exclude_missing`` (explicit): the same
  eligible-member arithmetic, with per-day coverage, mean coverage
  and a missing detail list, and the result is marked
  ``PARTIAL_COVERAGE``.
- A day on which a pool has no eligible member has no defined daily
  return (``None``); its wealth is left unchanged and the day does
  not count towards ``n_trading_days``. A comparison day is defined
  only when *both* pools have a defined return that day (§7.2:
  both pools share one date sequence), so a one-sided undefined
  day advances neither pool's comparison wealth.
- ``total_return`` is a single-day simple return in ``[-1.0, +inf)``;
  ``-1.0`` means wealth went to zero. Wealth is the product of
  ``(1 + r_t)`` over defined days; cumulative return is wealth
  minus one; CAGR is ``W ** (252 / N) - 1`` with the frozen 252
  trading-day annualisation (§7.4).

This module is written from the spec formulae only. It does not
import Oracle code and contains no copy of the Oracle's loops; the
30-scenario parity test in ``tests/oracle/test_portfolio_parity.py``
is the independent check. The annual log-wealth-gap waterfall
(§7.5) is T007's ``core/waterfall.py`` and is deliberately not
computed here — this module stops at the wealth / cumulative /
CAGR comparison.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from universe_ghost.core.membership import (
    build_interval_index,
    universe_at_indexed,
)

__all__ = [
    "ANNUALISATION_DAYS",
    "MISSING_POLICIES",
    "ComparisonResult",
    "DailyPortfolioReturn",
    "JointDailyReturn",
    "MissingDetail",
    "PortfolioSeries",
    "analyse_static_vs_pit",
    "calculate_portfolio_returns",
    "compare_static_vs_pit",
]

#: Frozen annualisation assumption (PROJECT_BOOK §7.4): 252 trading
#: days per year. The interface must display this assumption.
ANNUALISATION_DAYS = 252

#: The two frozen missing-data policies (PROJECT_BOOK §7.3).
MISSING_POLICIES = ("strict", "exclude_missing")

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _coerce_date(value: object) -> date:
    """Accept a strict ISO ``YYYY-MM-DD`` string or a real ``date``."""
    if isinstance(value, date):
        return value
    if isinstance(value, str) and _ISO_DATE_RE.match(value):
        try:
            year, month, day = (int(part) for part in value.split("-"))
            return date(year, month, day)
        except ValueError:
            pass
    raise ValueError(f"date must be ISO YYYY-MM-DD or datetime.date, got {value!r}")


def _coerce_symbol(value: object) -> str:
    """Accept a non-empty symbol string (whitespace-trimmed)."""
    if not isinstance(value, str):
        raise ValueError(f"symbol must be a string, got {value!r}")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("symbol must not be empty")
    return cleaned


def _check_return_value(value: object, where: str) -> float:
    """Validate one ``total_return`` value: finite, ``>= -1.0``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"total_return {where} must be a number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"total_return {where} must be finite, got {value!r}")
    if number < -1.0:
        raise ValueError(f"total_return {where} must be >= -1.0, got {value!r}")
    return number


def _normalise_universe(universe_by_date) -> dict[date, tuple[str, ...]]:
    """Normalise ``universe_by_date`` to ``{date: sorted members}``.

    Accepts a mapping from a ``date`` (or strict ISO string) to an
    iterable of symbol strings. A bare string as the member list is
    rejected (it would iterate characters). Duplicate symbols on one
    day collapse to one member.
    """
    if not isinstance(universe_by_date, Mapping):
        raise ValueError(
            "universe_by_date must be a mapping of date -> members, "
            f"got {type(universe_by_date).__name__}"
        )
    normalised: dict[date, tuple[str, ...]] = {}
    for raw_day, raw_members in universe_by_date.items():
        day = _coerce_date(raw_day)
        if isinstance(raw_members, (str, bytes)) or not hasattr(raw_members, "__iter__"):
            raise ValueError(
                f"members for {day} must be an iterable of symbols, "
                f"got {raw_members!r}"
            )
        members = sorted({_coerce_symbol(s) for s in raw_members})
        normalised[day] = tuple(members)
    return normalised


def _normalise_returns(returns) -> dict[tuple[date, str], float]:
    """Normalise the return panel to ``{(date, symbol): float}``.

    Two shapes are accepted, both keyed by ISO dates (or real
    ``date`` objects):

    - ``{(date, symbol): total_return}`` — the flat panel shape;
    - ``{date: {symbol: total_return}}`` — the nested per-day shape.

    Every value must be a finite number ``>= -1.0`` (§6.2). A
    missing ``(date, symbol)`` pair is simply absent — it is never
    treated as a zero return.

    Fast path: when the panel is already in the normalised flat
    shape — every key a ``(datetime.date, str)`` pair with a
    stripped, non-empty symbol and every value a plain ``int`` /
    ``float`` (never ``bool``) that is finite and ``>= -1.0`` —
    the single validation pass below confirms that and the panel
    is copied with ``int`` values widened to ``float``. Anything
    else (nested shape, ``datetime`` keys, symbols needing a
    strip, non-numeric values, out-of-range values) falls
    through to the per-item normalisation, which performs the
    same checks and raises the same errors as before. The fast
    path therefore accepts exactly the inputs the slow path
    would accept unchanged, and rejects nothing the slow path
    would accept.
    """
    if not isinstance(returns, Mapping):
        raise ValueError(
            "returns must be a mapping, got "
            f"{type(returns).__name__}"
        )
    already_normalised = all(
        type(key) is tuple
        and len(key) == 2
        and type(key[0]) is date
        and type(key[1]) is str
        and key[1] != ""
        and key[1] == key[1].strip()
        and (type(value) is float or type(value) is int)
        and math.isfinite(value)
        and value >= -1.0
        for key, value in returns.items()
    )
    if already_normalised:
        return {
            key: float(value) for key, value in returns.items()
        }
    panel: dict[tuple[date, str], float] = {}
    for key, value in returns.items():
        if isinstance(key, tuple) and len(key) == 2:
            day = _coerce_date(key[0])
            symbol = _coerce_symbol(key[1])
            panel[(day, symbol)] = _check_return_value(
                value, f"for {(day, symbol)}"
            )
        elif isinstance(value, Mapping):
            day = _coerce_date(key)
            for symbol, number in value.items():
                clean = _coerce_symbol(symbol)
                panel[(day, clean)] = _check_return_value(
                    number, f"for {(day, clean)}"
                )
        else:
            raise ValueError(
                "returns must map (date, symbol) -> total_return or "
                f"date -> {{symbol: total_return}}, got key {key!r} "
                f"with value {value!r}"
            )
    return panel


def _mean(values: list[float]) -> float:
    """Plain sequential mean (one pass, members in sorted order)."""
    total = 0.0
    for value in values:
        total += value
    return total / len(values)


@dataclass(frozen=True)
class MissingDetail:
    """One missing member-day: ``date`` and the sorted missing symbols.

    ``pool`` is ``"pit"`` / ``"static"`` in a
    :class:`ComparisonResult` (the pool the entry belongs to) and
    empty in a single :class:`PortfolioSeries` (the series itself
    identifies the pool).
    """

    date: date
    missing: tuple[str, ...]
    pool: str = ""


@dataclass(frozen=True)
class DailyPortfolioReturn:
    """One day of one pool (PROJECT_BOOK §7.3).

    ``members`` is the pool's sorted member list that day;
    ``eligible`` the members with a return row (``E(p, t)``);
    ``missing`` the members without one. ``daily_return`` is the
    equal-weight mean over ``eligible`` — ``None`` when no member
    is eligible, in which case ``wealth`` is also ``None`` (the
    pool's wealth is unchanged that day). ``coverage`` is
    ``len(eligible) / len(members)`` — ``None`` when the pool has
    no members that day (nothing was required).
    """

    date: date
    members: tuple[str, ...]
    eligible: tuple[str, ...]
    missing: tuple[str, ...]
    daily_return: float | None
    wealth: float | None
    coverage: float | None


@dataclass(frozen=True)
class PortfolioSeries:
    """The full daily-rebalanced return series of one pool (§7.3/§7.4).

    ``wealth`` is ``prod(1 + r_t)`` over the defined days,
    ``cumulative_return`` is ``wealth - 1``, ``cagr`` is
    ``wealth ** (252 / n_trading_days) - 1``; all three are ``None``
    when no day is defined. ``status`` is ``READY``,
    ``INCOMPLETE`` (``strict`` + any missing member-day, or any day
    with no eligible member) or ``PARTIAL_COVERAGE``
    (``exclude_missing`` + any missing member-day, or any day with
    no eligible member); ``complete`` is true only for ``READY``. Under
    ``strict`` + ``INCOMPLETE`` the numbers below are the
    eligible-member arithmetic only — they must not be presented as
    a completeness-passed conclusion. ``mean_coverage`` is
    eligible member-days over required member-days (``1.0`` when
    nothing is missing, ``None`` when no member-day was required).
    ``zero_wealth`` is true when a defined daily return was exactly
    ``-1.0`` (wealth went to zero).
    """

    missing_policy: str
    dates: tuple[date, ...]
    daily: tuple[DailyPortfolioReturn, ...]
    n_trading_days: int
    window_dates: int
    wealth: float | None
    cumulative_return: float | None
    cagr: float | None
    status: str
    complete: bool
    mean_coverage: float | None
    missing_detail: tuple[MissingDetail, ...]
    zero_wealth: bool


@dataclass(frozen=True)
class JointDailyReturn:
    """One comparison day shared by both pools (§7.2).

    A day is defined only when both pools have a defined daily
    return; otherwise both returns and both wealths are ``None``
    and neither pool's comparison wealth advances. ``pit_members``
    / ``static_members`` are the sorted member lists that day.
    """

    date: date
    pit_members: tuple[str, ...]
    pit_daily_return: float | None
    pit_eligible_count: int
    pit_missing: tuple[str, ...]
    static_members: tuple[str, ...]
    static_daily_return: float | None
    static_eligible_count: int
    static_missing: tuple[str, ...]
    pit_wealth: float | None
    static_wealth: float | None


@dataclass(frozen=True)
class ComparisonResult:
    """Static pool vs point-in-time pool over one window (§7.2–§7.4).

    ``static`` / ``pit`` are the per-pool series (computed
    independently — see :func:`calculate_portfolio_returns`);
    ``daily`` is the joint day table on the shared date sequence,
    and the summary wealth / cumulative / CAGR figures are computed
    over the jointly defined days only, so they agree with the
    independent Oracle. ``cagr_gap_pp`` and
    ``cumulative_return_gap_pp`` are static minus PIT in percentage
    points; ``wealth_ratio_minus_one`` is ``W_static / W_pit - 1``
    (``None`` when either wealth is undefined or zero — the
    log-wealth gap itself, annual and total, is T007's waterfall
    and is not computed here). ``status`` combines both series:
    ``INCOMPLETE`` if either is, else ``PARTIAL_COVERAGE`` if
    either is, else ``READY``.
    """

    static: PortfolioSeries
    pit: PortfolioSeries
    daily: tuple[JointDailyReturn, ...]
    n_trading_days: int
    window_dates: int
    static_wealth: float | None
    pit_wealth: float | None
    static_cumulative_return: float | None
    pit_cumulative_return: float | None
    static_cagr: float | None
    pit_cagr: float | None
    cagr_gap_pp: float | None
    cumulative_return_gap_pp: float | None
    wealth_ratio_minus_one: float | None
    status: str
    complete: bool
    mean_coverage: float | None
    missing_detail: tuple[MissingDetail, ...]
    zero_wealth: bool


def _calculate_series(
    universe: dict[date, tuple[str, ...]],
    panel: dict[tuple[date, str], float],
    policy: str,
) -> PortfolioSeries:
    """Core per-pool loop over pre-normalised inputs (see §7.3/§7.4)."""
    daily: list[DailyPortfolioReturn] = []
    missing_detail: list[MissingDetail] = []
    missing_any = False
    zero_wealth = False
    wealth = 1.0
    n_days = 0
    required = 0
    covered = 0

    for day in sorted(universe):
        members = universe[day]
        eligible = tuple(s for s in members if (day, s) in panel)
        missing = tuple(s for s in members if (day, s) not in panel)
        required += len(members)
        covered += len(eligible)
        if missing:
            missing_any = True
            missing_detail.append(
                MissingDetail(date=day, missing=missing)
            )
        coverage = (
            len(eligible) / len(members) if members else None
        )
        if not eligible:
            # No eligible member: no defined return, wealth
            # unchanged, day does not count. Missing is never 0.
            # The day still makes the analysis incomplete (the
            # pool cannot be evaluated that day), mirroring the
            # Oracle's empty-eligible branch. Note: when members
            # are present but none is eligible, the missing-detail
            # entry for this day was already recorded above (the
            # ``if missing:`` branch runs before this one); only
            # an empty-member day adds no entry, because nothing
            # was missing.
            missing_any = True
            daily.append(
                DailyPortfolioReturn(
                    date=day,
                    members=members,
                    eligible=eligible,
                    missing=missing,
                    daily_return=None,
                    wealth=None,
                    coverage=coverage,
                )
            )
            continue
        day_return = _mean([panel[(day, s)] for s in eligible])
        if day_return == -1.0:
            zero_wealth = True
        wealth *= 1.0 + day_return
        n_days += 1
        daily.append(
            DailyPortfolioReturn(
                date=day,
                members=members,
                eligible=eligible,
                missing=missing,
                daily_return=day_return,
                wealth=wealth,
                coverage=coverage,
            )
        )

    if n_days == 0:
        final_wealth: float | None = None
        cumulative: float | None = None
        cagr: float | None = None
    else:
        final_wealth = wealth
        cumulative = wealth - 1.0
        cagr = wealth ** (ANNUALISATION_DAYS / n_days) - 1.0

    if missing_any:
        status = (
            "INCOMPLETE" if policy == "strict" else "PARTIAL_COVERAGE"
        )
    else:
        status = "READY"

    if not missing_any:
        mean_coverage: float | None = 1.0
    elif required == 0:
        mean_coverage = None
    else:
        mean_coverage = covered / required

    return PortfolioSeries(
        missing_policy=policy,
        dates=tuple(sorted(universe)),
        daily=tuple(daily),
        n_trading_days=n_days,
        window_dates=len(universe),
        wealth=final_wealth,
        cumulative_return=cumulative,
        cagr=cagr,
        status=status,
        complete=(status == "READY"),
        mean_coverage=mean_coverage,
        missing_detail=tuple(missing_detail),
        zero_wealth=zero_wealth,
    )


def calculate_portfolio_returns(universe_by_date, returns, policy="strict") -> PortfolioSeries:
    """Compute one pool's equal-weight daily-rebalanced series (§7.3).

    ``universe_by_date`` maps each analysis date to that day's
    member list (for the static pool the caller passes the same
    list every day; for the PIT pool the per-day list). ``returns``
    is the return panel — ``{(date, symbol): total_return}`` or
    ``{date: {symbol: total_return}}``. ``policy`` is ``"strict"``
    (default) or ``"exclude_missing"``; anything else raises
    ``ValueError``. Missing returns are never replaced by 0: a
    member without a return row is excluded from that day's mean
    and recorded in ``missing_detail``. The window is the sorted
    key set of ``universe_by_date``.
    """
    if policy not in MISSING_POLICIES:
        raise ValueError(
            f"missing policy must be one of {MISSING_POLICIES}, "
            f"got {policy!r}"
        )
    universe = _normalise_universe(universe_by_date)
    panel = _normalise_returns(returns)
    return _calculate_series(universe, panel, policy)


def compare_static_vs_pit(static_series, pit_series) -> ComparisonResult:
    """Compare a static-pool series with a PIT-pool series (§7.2/§7.4).

    Both series must be :class:`PortfolioSeries` computed under the
    same missing-data policy, otherwise ``ValueError``. The joint
    day table keeps only days on which *both* pools have a defined
    daily return — the two pools share one date sequence — and the
    summary wealth / cumulative / CAGR figures compound over those
    jointly defined days only. A one-sided undefined day advances
    neither pool's comparison wealth.
    """
    if not isinstance(static_series, PortfolioSeries):
        raise ValueError(
            "static_series must be a PortfolioSeries, got "
            f"{type(static_series).__name__}"
        )
    if not isinstance(pit_series, PortfolioSeries):
        raise ValueError(
            "pit_series must be a PortfolioSeries, got "
            f"{type(pit_series).__name__}"
        )
    if static_series.missing_policy != pit_series.missing_policy:
        raise ValueError(
            "both pools must use the same missing-data policy, got "
            f"static={static_series.missing_policy!r} and "
            f"pit={pit_series.missing_policy!r}"
        )

    static_by_date = {row.date: row for row in static_series.daily}
    pit_by_date = {row.date: row for row in pit_series.daily}

    joint: list[JointDailyReturn] = []
    missing_detail: list[MissingDetail] = []
    zero_wealth = False
    wealth_static = 1.0
    wealth_pit = 1.0
    n_days = 0
    required = 0
    covered = 0
    missing_any = False

    for day in sorted(set(static_by_date) | set(pit_by_date)):
        static_row = static_by_date.get(day)
        pit_row = pit_by_date.get(day)
        pit_members = pit_row.members if pit_row is not None else ()
        static_members = (
            static_row.members if static_row is not None else ()
        )
        pit_missing = pit_row.missing if pit_row is not None else ()
        static_missing = (
            static_row.missing if static_row is not None else ()
        )
        pit_eligible = (
            len(pit_row.eligible) if pit_row is not None else 0
        )
        static_eligible = (
            len(static_row.eligible) if static_row is not None else 0
        )
        required += len(pit_members) + len(static_members)
        covered += pit_eligible + static_eligible
        if pit_missing:
            missing_any = True
            missing_detail.append(
                MissingDetail(date=day, missing=pit_missing, pool="pit")
            )
        if static_missing:
            missing_any = True
            missing_detail.append(
                MissingDetail(
                    date=day, missing=static_missing, pool="static"
                )
            )
        pit_return = (
            pit_row.daily_return if pit_row is not None else None
        )
        static_return = (
            static_row.daily_return if static_row is not None else None
        )
        if pit_return is None or static_return is None:
            # A day on which either pool has no eligible member is
            # not a defined comparison day (and makes the analysis
            # incomplete, as in the Oracle's empty-eligible branch).
            missing_any = True
            joint.append(
                JointDailyReturn(
                    date=day,
                    pit_members=pit_members,
                    pit_daily_return=None,
                    pit_eligible_count=pit_eligible,
                    pit_missing=pit_missing,
                    static_members=static_members,
                    static_daily_return=None,
                    static_eligible_count=static_eligible,
                    static_missing=static_missing,
                    pit_wealth=None,
                    static_wealth=None,
                )
            )
            continue
        if pit_return == -1.0 or static_return == -1.0:
            zero_wealth = True
        wealth_pit *= 1.0 + pit_return
        wealth_static *= 1.0 + static_return
        n_days += 1
        joint.append(
            JointDailyReturn(
                date=day,
                pit_members=pit_members,
                pit_daily_return=pit_return,
                pit_eligible_count=pit_eligible,
                pit_missing=pit_missing,
                static_members=static_members,
                static_daily_return=static_return,
                static_eligible_count=static_eligible,
                static_missing=static_missing,
                pit_wealth=wealth_pit,
                static_wealth=wealth_static,
            )
        )

    if n_days == 0:
        final_static: float | None = None
        final_pit: float | None = None
        cum_static: float | None = None
        cum_pit: float | None = None
        cagr_static: float | None = None
        cagr_pit: float | None = None
    else:
        final_static = wealth_static
        final_pit = wealth_pit
        cum_static = wealth_static - 1.0
        cum_pit = wealth_pit - 1.0
        cagr_static = (
            wealth_static ** (ANNUALISATION_DAYS / n_days) - 1.0
        )
        cagr_pit = wealth_pit ** (ANNUALISATION_DAYS / n_days) - 1.0

    if static_series.status == "INCOMPLETE" or pit_series.status == "INCOMPLETE":
        status = "INCOMPLETE"
    elif (
        static_series.status == "PARTIAL_COVERAGE"
        or pit_series.status == "PARTIAL_COVERAGE"
    ):
        status = "PARTIAL_COVERAGE"
    else:
        status = "READY"

    if not missing_any:
        mean_coverage: float | None = 1.0
    elif required == 0:
        mean_coverage = None
    else:
        mean_coverage = covered / required

    if (
        zero_wealth
        or final_static is None
        or final_pit is None
        or final_static == 0.0
        or final_pit == 0.0
    ):
        wealth_ratio: float | None = None
    else:
        wealth_ratio = final_static / final_pit - 1.0

    return ComparisonResult(
        static=static_series,
        pit=pit_series,
        daily=tuple(joint),
        n_trading_days=n_days,
        window_dates=len(joint),
        static_wealth=final_static,
        pit_wealth=final_pit,
        static_cumulative_return=cum_static,
        pit_cumulative_return=cum_pit,
        static_cagr=cagr_static,
        pit_cagr=cagr_pit,
        cagr_gap_pp=(
            None
            if cagr_static is None or cagr_pit is None
            else (cagr_static - cagr_pit) * 100.0
        ),
        cumulative_return_gap_pp=(
            None
            if cum_static is None or cum_pit is None
            else (cum_static - cum_pit) * 100.0
        ),
        wealth_ratio_minus_one=wealth_ratio,
        status=status,
        complete=(status == "READY"),
        mean_coverage=mean_coverage,
        missing_detail=tuple(missing_detail),
        zero_wealth=zero_wealth,
    )


def analyse_static_vs_pit(
    intervals,
    returns,
    start_date,
    end_date,
    snapshot_date,
    policy="strict",
) -> ComparisonResult:
    """Run one static-vs-PIT comparison over a window (§7.2).

    ``intervals`` is the membership-event list (``ADD`` / ``REENTRY``
    rows define ``[valid_from, valid_to)``; see
    :func:`universe_ghost.core.membership.universe_at_indexed`).
    ``returns`` is the return panel (same shapes as
    :func:`calculate_portfolio_returns`). The analysis date sequence
    is the return panel's own dates inside ``[start_date,
    end_date)`` (PROJECT_BOOK §6.4 — no calendar is inferred).
    ``snapshot_date`` must lie inside the window, otherwise
    ``ValueError``. Returns the :class:`ComparisonResult` for the
    static pool ``U(snapshot_date)`` against the daily PIT pool.
    """
    if policy not in MISSING_POLICIES:
        raise ValueError(
            f"missing policy must be one of {MISSING_POLICIES}, "
            f"got {policy!r}"
        )
    start = _coerce_date(start_date)
    end = _coerce_date(end_date)
    snapshot = _coerce_date(snapshot_date)
    if end < start:
        raise ValueError(
            f"end_date {end} must not be before start_date {start}"
        )
    if not (start <= snapshot < end):
        raise ValueError(
            f"snapshot_date {snapshot} must lie in the analysis "
            f"window [{start}, {end})"
        )
    panel = _normalise_returns(returns)
    panel_dates = sorted(
        {day for (day, _symbol) in panel if start <= day < end}
    )
    # One interval index for the whole analysis: the snapshot and
    # every day query the same index instead of rebuilding (and
    # revalidating) it per call. Results are identical to calling
    # universe_at per day.
    index = build_interval_index(intervals)
    static_members = universe_at_indexed(snapshot, index)
    # Sorted tuples, not sets: the daily mean sums members in this
    # order, and set iteration order is hash-randomised per process,
    # which would make results non-deterministic run to run.
    pit_universe = {
        day: tuple(sorted(universe_at_indexed(day, index)))
        for day in panel_dates
    }
    static_universe = {
        day: tuple(sorted(static_members)) for day in panel_dates
    }
    static_series = _calculate_series(static_universe, panel, policy)
    pit_series = _calculate_series(pit_universe, panel, policy)
    return compare_static_vs_pit(static_series, pit_series)
