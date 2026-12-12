"""Membership-view components for P046 UniverseGhost (SPEC 1.0.0).

Implements the PROJECT_BOOK §9.2 item 6 entry/exit table and the
§9.2 item 5 drill-down (click a security to filter the event table):
pure data functions plus thin Streamlit renderers.

Input contract (IMPLEMENTATION_PLAN §7 P046-T009): every function
here only accepts already-loaded data objects — a list of
:class:`~universe_ghost.domain.models.MembershipEvent`, the list of
:class:`~universe_ghost.core.membership.MembershipChange` returned
by ``build_membership_timeline``, and domain models. Nothing in this
module reads files, parses CSV, or imports
:mod:`universe_ghost.io` (T008 owns CSV loading; wiring belongs to
T011 ``app.py``). No metric is recomputed here.

Table columns (PROJECT_BOOK §9.2.6): date, symbol, event type,
members before, members after, source row. ``source_row`` is the
1-based position of the event in the input sequence — the same
numbering the T003 validator reports — so a row in this table can
be traced back to its source CSV line.

Drill-down / coverage note: the timeline click filters the event
table to the clicked security. Return-coverage information for that
security is *not* computed here; T011 may pass a caller-supplied
``coverage`` mapping (symbol -> caller-provided coverage summary)
into :func:`symbol_detail`, and it is carried through unchanged.
When no coverage mapping is supplied the field is ``None``.

T010 core-metrics components (PROJECT_BOOK §9.2 item 3; §7.4 /
§7.5; §9.3) are appended below the T009 code, which is untouched:
:func:`build_core_metrics` / :func:`metrics_status_style` /
:func:`render_core_metrics` plus the wealth-curve and waterfall
renderers. They only reformat numbers already computed by
``core/metrics.py`` / ``core/waterfall.py`` from a T006
:class:`~universe_ghost.core.portfolio.ComparisonResult` (via
``metrics_from_comparison`` /
``compare_metrics_from_comparison`` — the joint-day figures a
comparison report must use) and a T007
:class:`~universe_ghost.core.waterfall.WaterfallResult`. No return,
wealth, CAGR or log gap is recomputed here.

Status colouring (§9.3): only ``READY`` is a pass (green).
``INCOMPLETE``, ``PARTIAL_COVERAGE``,
``DELISTING_RETURN_NOT_VERIFIED`` and ``ZERO_WEALTH`` are never
shown as a green pass. Under ``ZERO_WEALTH`` only the definable
cumulative results (wealth 0, cumulative return -1.0, CAGR -1.0
for the zeroed pool) and the zero-wealth date are shown; the
waterfall total stays ``None``.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from universe_ghost.domain.models import EventType

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # only for annotations; runtime code duck-types
    from universe_ghost.core.membership import MembershipChange

__all__ = [
    "STATUS_STYLES",
    "TABLE_COLUMNS",
    "WATERFALL_NOTE",
    "build_core_metrics",
    "changes_to_dataframe",
    "changes_to_rows",
    "filter_membership_changes",
    "metrics_status_style",
    "render_core_metrics",
    "render_log_wealth_waterfall",
    "render_membership_changes_table",
    "render_membership_timeline",
    "render_membership_view",
    "render_wealth_curve",
    "symbol_detail",
]

#: Table column names, in display order (PROJECT_BOOK §9.2 item 6).
TABLE_COLUMNS = [
    "date",
    "symbol",
    "event_type",
    "members_before",
    "members_after",
    "source_row",
]


def _coerce_date(value, name: str) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError(f"{name} must be a date or ISO YYYY-MM-DD string, got {value!r}")


def _coerce_event_type(value) -> EventType | None:
    if value is None:
        return None
    if isinstance(value, EventType):
        return value
    if isinstance(value, str):
        return EventType(value)
    raise ValueError(f"event_type must be an EventType or its name, got {value!r}")


def changes_to_rows(changes) -> list[dict]:
    """Convert ``MembershipChange`` rows to plain table rows.

    Each row is a dict with keys :data:`TABLE_COLUMNS`; ``date`` is
    an ISO ``YYYY-MM-DD`` string and ``event_type`` the frozen enum
    value (``ADD`` / ``REENTRY`` / ``REMOVE`` / ``DELIST``). Input
    order is preserved — callers pass the timeline order from
    ``build_membership_timeline`` (chronological, exits before
    entries within a day).
    """
    if changes is None:
        raise ValueError("changes must be an iterable of MembershipChange, got None")
    try:
        items = list(changes)
    except TypeError as exc:
        raise ValueError(
            "changes must be an iterable of MembershipChange, "
            f"got {type(changes).__name__}"
        ) from exc
    rows = []
    for change in items:
        event_type = change.event_type
        rows.append(
            {
                "date": change.date.isoformat()
                if isinstance(change.date, date)
                else str(change.date),
                "symbol": change.symbol,
                "event_type": event_type.value
                if isinstance(event_type, EventType)
                else str(event_type),
                "members_before": int(change.members_before),
                "members_after": int(change.members_after),
                "source_row": int(change.source_row),
            }
        )
    return rows


def changes_to_dataframe(changes) -> pd.DataFrame:
    """Convert ``MembershipChange`` rows to a DataFrame.

    Columns are :data:`TABLE_COLUMNS` in that order; an empty input
    yields an empty DataFrame with exactly those columns, so the
    Streamlit table keeps its shape when a filter matches nothing.
    """
    rows = changes_to_rows(changes)
    frame = pd.DataFrame(rows, columns=TABLE_COLUMNS)
    return frame


def filter_membership_changes(
    changes,
    *,
    start_date=None,
    end_date=None,
    symbol=None,
    event_type=None,
):
    """Filter the entry/exit table (PROJECT_BOOK §9.2 item 6).

    - ``start_date`` / ``end_date``: inclusive ISO-date bounds on
      the event date. Both ends are inclusive: an event *on*
      ``end_date`` is kept (the boundary day belongs to the event).
    - ``symbol``: keep only this security (``None`` keeps all).
    - ``event_type``: an :class:`EventType` or its name (``None``
      keeps all).

    Returns a new list in the input order. ``start_date`` later
    than ``end_date`` raises :class:`ValueError` instead of
    silently returning an empty table.
    """
    start = _coerce_date(start_date, "start_date")
    end = _coerce_date(end_date, "end_date")
    if start is not None and end is not None and start > end:
        raise ValueError(
            f"start_date {start} must not be after end_date {end}"
        )
    wanted_type = _coerce_event_type(event_type)
    if changes is None:
        raise ValueError("changes must be an iterable of MembershipChange, got None")
    try:
        items = list(changes)
    except TypeError as exc:
        raise ValueError(
            "changes must be an iterable of MembershipChange, "
            f"got {type(changes).__name__}"
        ) from exc
    kept = []
    for change in items:
        day = change.date if isinstance(change.date, date) else date.fromisoformat(
            str(change.date)
        )
        if start is not None and day < start:
            continue
        if end is not None and day > end:
            continue
        if symbol is not None and change.symbol != symbol:
            continue
        if wanted_type is not None and change.event_type != wanted_type:
            continue
        kept.append(change)
    return kept


def symbol_detail(events, changes, symbol, coverage=None):
    """Drill-down detail for one security (PROJECT_BOOK §9.2 item 5).

    ``events`` is the loaded ``MembershipEvent`` list, ``changes``
    the ``build_membership_timeline`` result, ``symbol`` the
    security to inspect, ``coverage`` an optional caller-supplied
    mapping ``symbol -> coverage summary`` (any object; carried
    through unchanged, never computed here).

    Returns::

        {"symbol": str,
         "intervals": [{"symbol", "start", "end", "event_type"}],
         "events": [MembershipChange, ...],
         "coverage": <coverage.get(symbol) or None>}

    ``intervals`` are the security's ``[valid_from, valid_to)``
    intervals (``end`` ``None`` when open-ended), in start order;
    ``events`` are its timeline rows in chronological order. An
    unknown symbol yields empty lists and ``coverage`` ``None`` —
    it is not an error, so a click on a stale selection cannot
    crash the view.
    """
    from universe_ghost.ui.charts import membership_intervals

    if events is None or changes is None:
        raise ValueError("events and changes must not be None")
    intervals = [
        row for row in membership_intervals(events) if row["symbol"] == symbol
    ]
    symbol_changes = [
        change for change in list(changes) if change.symbol == symbol
    ]
    coverage_value = None
    if coverage is not None:
        try:
            coverage_value = coverage.get(symbol)
        except AttributeError:
            coverage_value = None
    return {
        "symbol": symbol,
        "intervals": intervals,
        "events": symbol_changes,
        "coverage": coverage_value,
    }


# ---------------------------------------------------------------------------
# Streamlit renderers (thin; all logic above is pure and unit-tested).
# These are only called by T011's app.py inside a Streamlit run, never
# by the tests. Streamlit is imported lazily so importing this module
# (e.g. in tests) never needs a Streamlit runtime.
# ---------------------------------------------------------------------------


def render_membership_timeline(events, display_end=None, selected_symbol=None):
    """Render the timeline figure and return the clicked symbol.

    Draws :func:`universe_ghost.ui.charts.build_membership_timeline_figure`
    with point selection enabled; a click on a bar or marker selects
    that security (``selected_symbol`` is the fallback when nothing
    is clicked yet). Returns the selected symbol, or ``None``.
    """
    import streamlit as st

    from universe_ghost.ui.charts import build_membership_timeline_figure

    figure = build_membership_timeline_figure(
        events, display_end=display_end, title="Membership timeline"
    )
    result = st.plotly_chart(
        figure,
        key="p046_membership_timeline",
        on_select="rerun",
        selection_mode="points",
        use_container_width=True,
    )
    clicked = None
    try:
        points = (result or {}).get("selection", {}).get("points", [])
        if points:
            # Bar traces carry the symbol as y; marker traces too.
            clicked = points[0].get("y")
    except (AttributeError, TypeError, KeyError, IndexError):
        clicked = None
    if isinstance(clicked, str) and clicked:
        return clicked
    return selected_symbol


def render_membership_changes_table(changes):
    """Render the entry/exit table with date/symbol/type filters.

    Filter widgets sit above the table; the table shows the filtered
    rows with the frozen §9.2 item 6 columns. Returns the filtered
    list of ``MembershipChange`` rows.
    """
    import streamlit as st

    rows = changes_to_rows(changes)
    symbols = sorted({row["symbol"] for row in rows})
    event_types = [member.value for member in EventType]

    col_date, col_symbol, col_type = st.columns(3)
    with col_date:
        start = st.date_input("From date", value=None, key="p046_changes_from")
        end = st.date_input("To date", value=None, key="p046_changes_to")
    with col_symbol:
        symbol = st.selectbox(
            "Symbol", options=["All"] + symbols, key="p046_changes_symbol"
        )
    with col_type:
        event_type = st.selectbox(
            "Event type", options=["All"] + event_types, key="p046_changes_type"
        )

    filtered = filter_membership_changes(
        changes,
        start_date=start,
        end_date=end,
        symbol=None if symbol == "All" else symbol,
        event_type=None if event_type == "All" else event_type,
    )
    st.dataframe(
        changes_to_dataframe(filtered),
        use_container_width=True,
        hide_index=True,
    )
    return filtered


def render_membership_view(events, changes, display_end=None, coverage=None):
    """Render the full membership view (§9.2 items 5–6).

    Timeline on top; clicking a security filters the entry/exit
    table below to that security and shows its intervals. Returns
    ``{"selected_symbol": str | None, "filtered_changes": [...],
    "detail": <symbol_detail(...) or None>}``.
    """
    import streamlit as st

    selected = render_membership_timeline(
        events, display_end=display_end
    )
    if selected is not None:
        detail = symbol_detail(events, changes, selected, coverage=coverage)
        st.subheader(f"Security: {selected}")
        st.dataframe(
            changes_to_dataframe(detail["events"]),
            use_container_width=True,
            hide_index=True,
        )
        if detail["coverage"] is not None:
            st.write(detail["coverage"])
        return {
            "selected_symbol": selected,
            "filtered_changes": detail["events"],
            "detail": detail,
        }
    filtered = render_membership_changes_table(changes)
    return {
        "selected_symbol": None,
        "filtered_changes": filtered,
        "detail": None,
    }


# ---------------------------------------------------------------------------
# T010 — core-metrics components (PROJECT_BOOK §9.2 item 3; §7.4 /
# §7.5; §9.3). Appended by P046-T010; the T009 code above is
# untouched. Pure data functions plus thin Streamlit renderers.
# Values come from core/metrics.py and core/waterfall.py only.
# ---------------------------------------------------------------------------

#: Status -> (display colour, is-a-pass). Only READY is a pass
#: (green). INCOMPLETE / PARTIAL_COVERAGE /
#: DELISTING_RETURN_NOT_VERIFIED / ZERO_WEALTH are never shown as
#: a green pass (PROJECT_BOOK §9.3).
STATUS_STYLES: dict[str, dict] = {
    "READY": {"colour": "green", "is_pass": True, "label": "READY"},
    "INCOMPLETE": {
        "colour": "amber",
        "is_pass": False,
        "label": "INCOMPLETE",
    },
    "PARTIAL_COVERAGE": {
        "colour": "amber",
        "is_pass": False,
        "label": "PARTIAL_COVERAGE",
    },
    "DELISTING_RETURN_NOT_VERIFIED": {
        "colour": "amber",
        "is_pass": False,
        "label": "DELISTING_RETURN_NOT_VERIFIED",
    },
    "ZERO_WEALTH": {
        "colour": "red",
        "is_pass": False,
        "label": "ZERO_WEALTH",
    },
}

#: Waterfall note shown with the metrics (§7.5): D_y is a
#: log-wealth-gap contribution, not a CAGR percentage-point
#: decomposition.
WATERFALL_NOTE = (
    "年度瀑布图显示对数财富差贡献 D_y，不是 CAGR 百分点分解。"
)


def metrics_status_style(status: str) -> dict:
    """Return the display style for an analysis status (§9.3).

    Returns ``{"status", "colour", "is_pass", "label"}``. Only
    ``"READY"`` has ``is_pass`` ``True`` and colour ``"green"``;
    every other known status (``INCOMPLETE``,
    ``PARTIAL_COVERAGE``, ``DELISTING_RETURN_NOT_VERIFIED``,
    ``ZERO_WEALTH``) is not a pass and is never green. An unknown
    status raises ``ValueError`` instead of silently passing.
    """
    if status not in STATUS_STYLES:
        raise ValueError(f"unknown analysis status: {status!r}")
    style = STATUS_STYLES[status]
    return {
        "status": status,
        "colour": style["colour"],
        "is_pass": style["is_pass"],
        "label": style["label"],
    }


def build_core_metrics(
    comparison, waterfall=None, delisting_returns_included="unknown"
):
    """Build the core-metrics display data (§9.2 item 3, §7.4/§7.5).

    Parameters
    ----------
    comparison:
        A T006 :class:`~universe_ghost.core.portfolio.ComparisonResult`.
        All figures are the joint-day figures from
        ``core/metrics.py`` (``metrics_from_comparison`` /
        ``compare_metrics_from_comparison``), so they agree with
        the export report.
    waterfall:
        An optional T007
        :class:`~universe_ghost.core.waterfall.WaterfallResult`;
        when given, its status / total / zero-wealth date are
        carried through unchanged. When omitted and the
        comparison reports ``zero_wealth``, the waterfall fields
        are ``None`` except ``zero_wealth`` itself.
    delisting_returns_included:
        The manifest declaration (``True`` / ``False`` /
        ``"unknown"``). Anything other than ``True`` yields status
        ``"DELISTING_RETURN_NOT_VERIFIED"`` (§6.3): the result
        must not be described as complete unbiased return.

    Returns
    -------
    dict with keys: ``static_cagr``, ``pit_cagr``,
    ``cagr_gap_pp`` (static minus PIT, percentage points),
    ``static_wealth``, ``pit_wealth``, ``static_cumulative_return``,
    ``pit_cumulative_return``, ``wealth_ratio_minus_one``
    (``W_static / W_PIT - 1``), ``mean_coverage``,
    ``n_trading_days``, ``annualisation_days`` (252, the frozen
    assumption, which the interface must display),
    ``analysis_status`` (the comparison status), ``status_style``
    (see :func:`metrics_status_style`), ``delisting_status`` and
    ``delisting_style``, ``waterfall_status``,
    ``total_log_wealth_gap`` (``D``), ``zero_wealth`` and
    ``zero_wealth_date``.

    Under ``ZERO_WEALTH`` only the definable cumulative results
    and the zero-wealth date are shown: the wealth / cumulative
    return / CAGR figures above remain (a zeroed pool has wealth
    0, cumulative return -1.0, CAGR -1.0), while
    ``total_log_wealth_gap`` and ``wealth_ratio_minus_one`` from
    the waterfall are ``None`` — no finite log difference exists.
    """
    from universe_ghost.core.metrics import (
        ANNUALISATION_DAYS,
        compare_metrics_from_comparison,
        metrics_from_comparison,
    )
    from universe_ghost.core.portfolio import ComparisonResult

    if not isinstance(comparison, ComparisonResult):
        raise ValueError(
            "comparison must be a ComparisonResult, got "
            f"{type(comparison).__name__}"
        )
    if waterfall is not None:
        from universe_ghost.core.waterfall import WaterfallResult

        if not isinstance(waterfall, WaterfallResult):
            raise ValueError(
                "waterfall must be a WaterfallResult, got "
                f"{type(waterfall).__name__}"
            )
    static_metrics, pit_metrics = metrics_from_comparison(comparison)
    gaps = compare_metrics_from_comparison(comparison)

    if delisting_returns_included is True:
        delisting_status = "READY"
    else:
        delisting_status = "DELISTING_RETURN_NOT_VERIFIED"

    if waterfall is not None:
        waterfall_status = waterfall.status
        total_gap = waterfall.total_log_wealth_gap
        zero_date = waterfall.zero_wealth_date
    else:
        waterfall_status = (
            "ZERO_WEALTH" if comparison.zero_wealth else "OK"
        )
        total_gap = None
        zero_date = None

    return {
        "static_cagr": gaps.static_cagr,
        "pit_cagr": gaps.pit_cagr,
        "cagr_gap_pp": gaps.cagr_gap_pp,
        "static_wealth": gaps.static_wealth,
        "pit_wealth": gaps.pit_wealth,
        "static_cumulative_return": gaps.static_cumulative_return,
        "pit_cumulative_return": gaps.pit_cumulative_return,
        "wealth_ratio_minus_one": gaps.wealth_ratio_minus_one,
        "mean_coverage": comparison.mean_coverage,
        "n_trading_days": comparison.n_trading_days,
        "annualisation_days": ANNUALISATION_DAYS,
        "analysis_status": comparison.status,
        "status_style": metrics_status_style(comparison.status),
        "delisting_status": delisting_status,
        "delisting_style": metrics_status_style(delisting_status),
        "waterfall_status": waterfall_status,
        "total_log_wealth_gap": total_gap,
        "zero_wealth": comparison.zero_wealth,
        "zero_wealth_date": zero_date,
    }


# ---------------------------------------------------------------------------
# Streamlit renderers (thin; all logic above is pure and unit-tested).
# These are only called by T011's app.py inside a Streamlit run, never
# by the tests. Streamlit is imported lazily so importing this module
# (e.g. in tests) never needs a Streamlit runtime.
# ---------------------------------------------------------------------------


def render_core_metrics(
    comparison, waterfall=None, delisting_returns_included="unknown"
):
    """Render the core-metrics area (§9.2 item 3).

    Six metrics in columns — static CAGR, PIT CAGR, CAGR gap
    (percentage points), static/PIT terminal-wealth ratio
    (``W_static / W_PIT - 1``), data coverage and analysis status
    — plus the 252-trading-day annualisation assumption. A
    non-READY status is shown as a warning, never as a green
    pass; under ``ZERO_WEALTH`` only the definable cumulative
    results and the zero-wealth date are shown. Returns the
    :func:`build_core_metrics` dict.
    """
    import streamlit as st

    data = build_core_metrics(
        comparison,
        waterfall=waterfall,
        delisting_returns_included=delisting_returns_included,
    )

    def _pct(value):
        return "—" if value is None else f"{value * 100:.4f}%"

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Static pool CAGR", _pct(data["static_cagr"]))
    with col2:
        st.metric("PIT pool CAGR", _pct(data["pit_cagr"]))
    with col3:
        gap = data["cagr_gap_pp"]
        st.metric("CAGR gap (pp)", "—" if gap is None else f"{gap:.4f} pp")
    col4, col5, col6 = st.columns(3)
    with col4:
        ratio = data["wealth_ratio_minus_one"]
        st.metric(
            "Terminal wealth ratio (static / PIT − 1)",
            "—" if ratio is None else f"{ratio * 100:.4f}%",
        )
    with col5:
        coverage = data["mean_coverage"]
        st.metric(
            "Data coverage",
            "—" if coverage is None else f"{coverage * 100:.2f}%",
        )
    with col6:
        st.metric("Analysis status", data["analysis_status"])

    st.caption(
        "Annualisation assumption: "
        f"{data['annualisation_days']} trading days per year."
    )
    if data["zero_wealth"]:
        zero_day = data["zero_wealth_date"]
        st.warning(
            "ZERO_WEALTH: a pool's wealth went to zero"
            + (
                f" on {zero_day.isoformat()}"
                if zero_day is not None
                else ""
            )
            + "; only the cumulative-return results above are "
            "defined — no finite log-wealth difference exists."
        )
    elif not data["status_style"]["is_pass"]:
        st.warning(
            f"Analysis status is {data['analysis_status']}: the "
            "figures above are the eligible-member arithmetic "
            "only and must not be read as a completeness-passed "
            "conclusion."
        )
    if data["delisting_status"] != "READY":
        st.warning(
            "DELISTING_RETURN_NOT_VERIFIED: the manifest does not "
            "prove delisting returns are complete; do not describe "
            "these results as complete unbiased returns."
        )
    return data


def render_wealth_curve(comparison):
    """Render the wealth curves with an absolute/normalised switch.

    A radio toggle selects ``"absolute"`` or ``"normalized"``
    wealth; the figure comes from
    :func:`universe_ghost.ui.charts.build_wealth_curve_figure`.
    Returns the selected mode.
    """
    import streamlit as st

    from universe_ghost.ui.charts import build_wealth_curve_figure

    mode = st.radio(
        "Wealth scale",
        options=["absolute", "normalized"],
        format_func=lambda value: (
            "Absolute wealth"
            if value == "absolute"
            else "Normalised to 1.0 at start"
        ),
        key="p046_wealth_scale",
        horizontal=True,
    )
    figure = build_wealth_curve_figure(comparison, mode=mode)
    st.plotly_chart(figure, use_container_width=True)
    return mode


def render_log_wealth_waterfall(waterfall):
    """Render the annual log-wealth-gap waterfall (§9.2 item 7).

    The figure comes from
    :func:`universe_ghost.ui.charts.build_log_wealth_waterfall_figure`;
    the disclaimer that it is not a CAGR percentage-point
    decomposition is shown below it. Returns the
    :func:`universe_ghost.ui.charts.waterfall_chart_data` dict.
    """
    import streamlit as st

    from universe_ghost.ui.charts import (
        build_log_wealth_waterfall_figure,
        waterfall_chart_data,
    )

    figure = build_log_wealth_waterfall_figure(waterfall)
    st.plotly_chart(figure, use_container_width=True)
    # The not-a-CAGR-decomposition disclaimer is rendered once, as
    # the figure's own annotation (WATERFALL_DISCLAIMER); a second
    # caption here duplicated it on screen (GPT R1 P3-R1-01).
    return waterfall_chart_data(waterfall)
