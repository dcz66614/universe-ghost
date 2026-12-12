"""Membership timeline chart for P046 UniverseGhost (SPEC 1.0.0).

Implements the PROJECT_BOOK §9.2 item 5 member timeline (one row per
security, membership intervals as horizontal time bars, distinct
markers for ADD / REENTRY / REMOVE / DELIST, correct boundary days).

Input contract (IMPLEMENTATION_PLAN §7 P046-T009): these functions
only accept already-loaded data objects — a list of
:class:`~universe_ghost.domain.models.MembershipEvent` (or plain
dicts in the same shape) and, where needed, the result of
:func:`universe_ghost.core.membership.build_membership_timeline`.
They never read files and never import
:mod:`universe_ghost.io` (T008 owns CSV loading; data loading and
wiring belong to T011 ``app.py``). No metric is recomputed here:
metrics come from ``core/metrics.py`` / ``core/waterfall.py``.

Semantics (PROJECT_BOOK §6.1 / §7.1, frozen): ``ADD`` / ``REENTRY``
rows define a half-open membership interval ``[valid_from,
valid_to)`` — ``valid_from`` is included, ``valid_to`` is excluded.
``REMOVE`` / ``DELIST`` rows are exit-event records, not intervals;
their marker sits on the exit-effective day (``valid_from`` of the
exit row), which is also the ``valid_to`` of the interval it closes.
Adjacent intervals ``[a, b)`` and ``[b, c)`` meet exactly on day
``b``: the first bar ends on ``b`` and the second starts on ``b``.

Open-ended intervals (empty ``valid_to``) are drawn up to
``display_end``. Callers (T011) should pass the analysis window end
so the bars end where the analysed data ends; when omitted,
``display_end`` defaults to the latest date appearing anywhere in
the events, so the figure is still well defined.

T010 wealth / waterfall charts (PROJECT_BOOK §9.2 items 3, 4, 7;
§7.4 / §7.5) live in this module too, appended below the T009
timeline code, which is untouched:

- :func:`wealth_curve_data` / :func:`build_wealth_curve_figure`:
  the static-pool and PIT-pool cumulative-wealth curves, read
  from a T006 :class:`~universe_ghost.core.portfolio.ComparisonResult`
  (joint days only, so the plotted terminal wealths are exactly
  the comparison wealths the export report carries). Hover shows
  date, member counts, daily return and cumulative wealth; a
  ``mode`` switch plots absolute wealth or wealth normalised to
  1.0 on the first joint day.
- :func:`waterfall_chart_data` /
  :func:`build_log_wealth_waterfall_figure`: the annual
  log-wealth-gap waterfall, read from a T007
  :class:`~universe_ghost.core.waterfall.WaterfallResult`. Each
  bar is one year's ``D_y`` — labelled "对数财富差贡献", never
  as CAGR percentage points — the final bar is the total ``D``
  and the figure notes the relative terminal-wealth difference
  ``e**D - 1`` plus the disclaimer that the chart is not a CAGR
  percentage-point decomposition. Under ``ZERO_WEALTH`` no bar
  is drawn: only the status and the zero-wealth date are shown.

No metric is recomputed here: the figures only reformat numbers
already computed by ``core/metrics.py`` / ``core/waterfall.py``
(the comparison's joint wealths and the waterfall result). In
particular this module never calls any core compute function and
never takes a logarithm.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import plotly.graph_objects as go

from universe_ghost.domain.models import EventType, MembershipEvent

__all__ = [
    "EVENT_MARKERS",
    "WATERFALL_DISCLAIMER",
    "WEALTH_CURVE_MODES",
    "build_log_wealth_waterfall_figure",
    "build_membership_timeline_figure",
    "build_wealth_curve_figure",
    "membership_intervals",
    "waterfall_chart_data",
    "wealth_curve_data",
]

#: Marker style per event type: (Plotly marker symbol, colour).
#: Distinct in both shape and colour so the event type stays readable
#: without colour alone. Colours are plain hex values; no remote
#: assets are involved (PROJECT_BOOK §12: no external URLs).
EVENT_MARKERS: dict[EventType, tuple[str, str]] = {
    EventType.ADD: ("circle", "#2ca02c"),  # green filled circle
    EventType.REENTRY: ("diamond", "#1f77b4"),  # blue diamond
    EventType.REMOVE: ("x", "#ff7f0e"),  # orange cross
    EventType.DELIST: ("cross", "#d62728"),  # red plus
}

_MS_PER_DAY = 86_400_000


def _coerce_event(raw: object, position: int) -> MembershipEvent:
    """Accept a :class:`MembershipEvent` or a dict in the same shape."""
    if isinstance(raw, MembershipEvent):
        return raw
    if isinstance(raw, dict):
        return MembershipEvent.model_validate(raw)
    raise ValueError(
        f"event at position {position} must be a MembershipEvent "
        f"or dict, got {type(raw).__name__}"
    )


def _as_datetime(day: date) -> datetime:
    return datetime.combine(day, time.min)


def membership_intervals(events) -> list[dict]:
    """Return the membership intervals implied by ``events``.

    One dict per ``ADD`` / ``REENTRY`` row, sorted by symbol then by
    start date::

        {"symbol": str, "start": date, "end": date | None,
         "event_type": EventType}

    ``end`` is ``None`` for an open-ended interval. ``REMOVE`` /
    ``DELIST`` rows contribute no interval (PROJECT_BOOK §6.1).
    The intervals are exactly the ``[valid_from, valid_to)`` rows
    from the input — no date is shifted, extended or rounded — so a
    caller can compare them item by item with the source CSV.
    """
    if events is None:
        raise ValueError("events must be an iterable of membership events, got None")
    try:
        items = list(events)
    except TypeError as exc:
        raise ValueError(
            f"events must be an iterable of membership events, "
            f"got {type(events).__name__}"
        ) from exc
    intervals = [
        {
            "symbol": event.symbol,
            "start": event.valid_from,
            "end": event.valid_to,
            "event_type": event.event_type,
        }
        for position, raw in enumerate(items, start=1)
        for event in (_coerce_event(raw, position),)
        if event.event_type in (EventType.ADD, EventType.REENTRY)
    ]
    intervals.sort(key=lambda row: (row["symbol"], row["start"]))
    return intervals


def build_membership_timeline_figure(events, display_end=None, title=None):
    """Build the member-timeline Plotly figure (PROJECT_BOOK §9.2.5).

    Parameters
    ----------
    events:
        Iterable of :class:`MembershipEvent` (or dicts in the same
        shape), already loaded by the caller.
    display_end:
        Last day shown for open-ended intervals (a ``date`` or an
        ISO ``YYYY-MM-DD`` string). Defaults to the latest date
        appearing in ``events``. Must not precede any interval start.
    title:
        Figure title; defaults to ``"Membership timeline"``.

    Returns
    -------
    plotly.graph_objects.Figure
        One horizontal bar per membership interval (y = symbol,
        bar spans ``[valid_from, valid_to)`` exactly; open intervals
        end at ``display_end``), plus one scatter trace per event
        type present in ``events`` marking every event day with the
        style from :data:`EVENT_MARKERS`. The bar trace is named
        ``"membership"`` and each marker trace is named after its
        event type, so tests and T011 can read the plotted dates
        back from ``fig.data`` without rendering a browser.
    """
    if events is None:
        raise ValueError("events must be an iterable of membership events, got None")
    try:
        items = list(events)
    except TypeError as exc:
        raise ValueError(
            f"events must be an iterable of membership events, "
            f"got {type(events).__name__}"
        ) from exc
    coerced = [_coerce_event(raw, pos) for pos, raw in enumerate(items, start=1)]
    if not coerced:
        raise ValueError("events must not be empty")

    if display_end is None:
        candidates = [event.valid_from for event in coerced]
        candidates.extend(
            event.valid_to for event in coerced if event.valid_to is not None
        )
        display_end = max(candidates)
    elif isinstance(display_end, str):
        display_end = date.fromisoformat(display_end)
    if not isinstance(display_end, date):
        raise ValueError(
            f"display_end must be a date or ISO YYYY-MM-DD string, "
            f"got {display_end!r}"
        )

    intervals = membership_intervals(coerced)
    for row in intervals:
        if row["start"] > display_end:
            raise ValueError(
                f"display_end {display_end} precedes interval start "
                f"{row['start']} for {row['symbol']}"
            )

    symbols = sorted({row["symbol"] for row in intervals})
    # y-axis order: first symbol at the top.
    y_order = list(reversed(symbols))

    fig = go.Figure()
    if intervals:
        starts = [_as_datetime(row["start"]) for row in intervals]
        ends = [
            _as_datetime(row["end"] if row["end"] is not None else display_end)
            for row in intervals
        ]
        durations_ms = [
            int((end - start).total_seconds() * 1000)
            for start, end in zip(starts, ends)
        ]
        hover = [
            (
                f"{row['symbol']}<br>{row['event_type'].value} "
                f"{row['start'].isoformat()} to "
                f"{row['end'].isoformat() if row['end'] is not None else 'open'}"
                + (
                    f" (shown to {display_end.isoformat()})"
                    if row["end"] is None
                    else ""
                )
                + "<br>interval [start, end): end day excluded"
            )
            for row in intervals
        ]
        fig.add_trace(
            go.Bar(
                name="membership",
                orientation="h",
                y=[row["symbol"] for row in intervals],
                base=starts,
                x=durations_ms,
                marker_color="#7f7f7f",
                hovertext=hover,
                hoverinfo="text",
            )
        )

    # One scatter trace per event type present, so each type has its
    # own legend entry and marker style.
    for event_type in EventType:
        dated = [event for event in coerced if event.event_type == event_type]
        if not dated:
            continue
        symbol_name, colour = EVENT_MARKERS[event_type]
        fig.add_trace(
            go.Scatter(
                name=event_type.value,
                mode="markers",
                x=[_as_datetime(event.valid_from) for event in dated],
                y=[event.symbol for event in dated],
                marker={"symbol": symbol_name, "color": colour, "size": 10},
                hovertext=[
                    f"{event.symbol}<br>{event_type.value} "
                    f"{event.valid_from.isoformat()}"
                    for event in dated
                ],
                hoverinfo="text",
            )
        )

    fig.update_layout(
        title=title or "Membership timeline",
        # Explicit date axis: the bar trace carries date bases with
        # millisecond durations and the event markers carry dates.
        # Without an explicit type Plotly infers a linear axis from
        # the numeric durations and the markers never render
        # (GPT R1 P1-R1-01).
        xaxis={"title": "Date", "type": "date"},
        yaxis_title="Symbol",
        yaxis={"categoryorder": "array", "categoryarray": y_order},
        barmode="overlay",
        legend_title_text="Event",
        hovermode="closest",
    )
    return fig


# ---------------------------------------------------------------------------
# T010 — wealth curves and log-wealth-gap waterfall (PROJECT_BOOK
# §9.2 items 4 and 7; §7.4 / §7.5). Appended by P046-T010; the T009
# timeline code above is untouched. These functions only reformat
# numbers already computed by core (a ComparisonResult's joint
# wealths, a WaterfallResult's annual D_y); they never recompute a
# return, a wealth, a CAGR or a log gap.
# ---------------------------------------------------------------------------

#: Wealth-curve display modes (PROJECT_BOOK §9.2 item 4).
WEALTH_CURVE_MODES = ("absolute", "normalized")

#: Disclaimer shown under the waterfall figure (§7.5): the annual
#: bars are log-wealth-gap contributions, not a CAGR
#: percentage-point decomposition.
WATERFALL_DISCLAIMER = (
    "注：本图显示年度对数财富差贡献 D_y，"
    "不是 CAGR 百分点分解。"
)


def _check_comparison(comparison):
    from universe_ghost.core.portfolio import ComparisonResult

    if not isinstance(comparison, ComparisonResult):
        raise ValueError(
            "comparison must be a ComparisonResult, got "
            f"{type(comparison).__name__}"
        )
    return comparison


def _check_waterfall(waterfall):
    from universe_ghost.core.waterfall import WaterfallResult

    if not isinstance(waterfall, WaterfallResult):
        raise ValueError(
            "waterfall must be a WaterfallResult, got "
            f"{type(waterfall).__name__}"
        )
    return waterfall


def wealth_curve_data(comparison) -> list[dict]:
    """Return the wealth-curve rows of a comparison (§7.4, §9.2.4).

    One dict per jointly defined day (a day on which *both* pools
    have a defined daily return — the same joint-day rule the
    comparison wealths compound over), in date order::

        {"date": date, "static_wealth": float, "pit_wealth": float,
         "static_daily_return": float, "pit_daily_return": float,
         "static_members": int, "pit_members": int}

    ``static_wealth`` / ``pit_wealth`` are the comparison's joint
    cumulative wealths, so the last row's wealths are exactly
    ``comparison.static_wealth`` / ``comparison.pit_wealth`` and
    agree with the export report by construction. A comparison
    with no jointly defined day raises ``ValueError`` — there is
    no curve to draw.
    """
    _check_comparison(comparison)
    rows = []
    for day in comparison.daily:
        if day.static_wealth is None or day.pit_wealth is None:
            continue
        rows.append(
            {
                "date": day.date,
                "static_wealth": day.static_wealth,
                "pit_wealth": day.pit_wealth,
                "static_daily_return": day.static_daily_return,
                "pit_daily_return": day.pit_daily_return,
                "static_members": len(day.static_members),
                "pit_members": len(day.pit_members),
            }
        )
    if not rows:
        raise ValueError(
            "comparison has no jointly defined day; "
            "no wealth curve can be drawn"
        )
    return rows


def build_wealth_curve_figure(comparison, mode="absolute", title=None):
    """Build the cumulative-wealth-curve Plotly figure (§9.2.4).

    Parameters
    ----------
    comparison:
        A T006 :class:`~universe_ghost.core.portfolio.ComparisonResult`.
    mode:
        ``"absolute"`` plots the joint cumulative wealths as
        computed; ``"normalized"`` divides each pool's wealth by
        its own wealth on the first jointly defined day, so both
        curves start at 1.0 on that day (the starting point is
        normalised, the shape — the ratio between any two days —
        is unchanged).
    title:
        Figure title; defaults to ``"Cumulative wealth"`` (with
        ``" (normalised to 1.0 at start)"`` appended in
        normalised mode).

    Returns
    -------
    plotly.graph_objects.Figure
        Two scatter traces, named ``"static pool wealth"`` and
        ``"pit pool wealth"``. Hover text on each point shows the
        date, that pool's member count that day, its daily return
        and its cumulative wealth (the plotted value in
        normalised mode, the absolute wealth otherwise), so tests
        and T011 can read the plotted numbers back from
        ``fig.data`` without rendering a browser.
    """
    _check_comparison(comparison)
    if mode not in WEALTH_CURVE_MODES:
        raise ValueError(
            f"mode must be one of {WEALTH_CURVE_MODES}, got {mode!r}"
        )
    rows = wealth_curve_data(comparison)
    if mode == "normalized":
        static_base = rows[0]["static_wealth"]
        pit_base = rows[0]["pit_wealth"]
        static_values = [row["static_wealth"] / static_base for row in rows]
        pit_values = [row["pit_wealth"] / pit_base for row in rows]
        suffix = " (normalised to 1.0 at start)"
    else:
        static_values = [row["static_wealth"] for row in rows]
        pit_values = [row["pit_wealth"] for row in rows]
        suffix = ""

    dates = [_as_datetime(row["date"]) for row in rows]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            name="static pool wealth",
            mode="lines",
            x=dates,
            y=static_values,
            hovertext=[
                (
                    f"{row['date'].isoformat()}<br>static pool<br>"
                    f"members: {row['static_members']}<br>"
                    f"daily return: {row['static_daily_return']:.6f}<br>"
                    f"cumulative wealth: {value:.6f}"
                )
                for row, value in zip(rows, static_values)
            ],
            hoverinfo="text",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="pit pool wealth",
            mode="lines",
            x=dates,
            y=pit_values,
            hovertext=[
                (
                    f"{row['date'].isoformat()}<br>pit pool<br>"
                    f"members: {row['pit_members']}<br>"
                    f"daily return: {row['pit_daily_return']:.6f}<br>"
                    f"cumulative wealth: {value:.6f}"
                )
                for row, value in zip(rows, pit_values)
            ],
            hoverinfo="text",
        )
    )
    fig.update_layout(
        title=(title or "Cumulative wealth") + suffix,
        xaxis_title="Date",
        yaxis_title=(
            "Cumulative wealth (normalised)"
            if mode == "normalized"
            else "Cumulative wealth"
        ),
        legend_title_text="Pool",
        hovermode="x unified",
    )
    return fig


def waterfall_chart_data(waterfall) -> dict:
    """Return the waterfall chart's data as plain values (§7.5).

    Returns::

        {"status": "OK" | "ZERO_WEALTH",
         "contributions": [{"year": int,
                            "log_wealth_gap": float,   # D_y, 对数财富差贡献
                            "label": "对数财富差贡献"}, ...],
         "total_log_wealth_gap": float | None,       # D
         "wealth_ratio_minus_one": float | None,     # e**D - 1
         "zero_wealth_date": date | None,
         "disclaimer": WATERFALL_DISCLAIMER}

    Under ``ZERO_WEALTH`` the contributions are empty and the
    total / wealth ratio are ``None`` — no finite log difference
    is fabricated; only ``zero_wealth_date`` is reported. The
    ``label`` on every contribution is "对数财富差贡献": a ``D_y``
    is a log-wealth-gap contribution and must never be labelled
    as CAGR percentage points.
    """
    _check_waterfall(waterfall)
    return {
        "status": waterfall.status,
        "contributions": [
            {
                "year": item.year,
                "log_wealth_gap": item.log_wealth_gap,
                "label": "对数财富差贡献",
            }
            for item in waterfall.annual_contributions
        ],
        "total_log_wealth_gap": waterfall.total_log_wealth_gap,
        "wealth_ratio_minus_one": waterfall.wealth_ratio_minus_one,
        "zero_wealth_date": waterfall.zero_wealth_date,
        "disclaimer": WATERFALL_DISCLAIMER,
    }


def build_log_wealth_waterfall_figure(waterfall, title=None):
    """Build the annual log-wealth-gap waterfall figure (§9.2.7).

    Parameters
    ----------
    waterfall:
        A T007 :class:`~universe_ghost.core.waterfall.WaterfallResult`.

    Returns
    -------
    plotly.graph_objects.Figure
        When ``status`` is ``"OK"``: one bar trace named
        "年度对数财富差贡献 D_y" with one bar per year, plus one
        bar trace named "总对数财富差 D" holding the single total
        bar; an annotation under the figure states the relative
        terminal-wealth difference (``e**D - 1``) and the
        disclaimer that the chart is not a CAGR percentage-point
        decomposition. When ``status`` is ``"ZERO_WEALTH"``: no
        bar trace at all — the figure carries only an annotation
        stating the status and the zero-wealth date, because no
        finite log difference exists to plot.
    """
    _check_waterfall(waterfall)
    data = waterfall_chart_data(waterfall)
    fig = go.Figure()
    if data["status"] == "ZERO_WEALTH":
        zero_day = data["zero_wealth_date"]
        zero_text = (
            zero_day.isoformat() if zero_day is not None else "未知日期"
        )
        fig.update_layout(
            title=title or "Log-wealth-gap waterfall",
            annotations=[
                {
                    "text": (
                        "ZERO_WEALTH：组合财富已归零 "
                        f"（归零日期 {zero_text}），"
                        "不存在有限对数财富差；"
                        "仅累计收益结果可定义。"
                        + WATERFALL_DISCLAIMER
                    ),
                    "xref": "paper",
                    "yref": "paper",
                    "x": 0.5,
                    "y": 0.5,
                    "showarrow": False,
                }
            ],
        )
        return fig

    years = [str(item["year"]) for item in data["contributions"]]
    values = [item["log_wealth_gap"] for item in data["contributions"]]
    if years:
        fig.add_trace(
            go.Bar(
                name="年度对数财富差贡献 D_y",
                x=years,
                y=values,
                hovertext=[
                    f"{item['year']}年<br>对数财富差贡献 D_y: "
                    f"{item['log_wealth_gap']:.6f}"
                    for item in data["contributions"]
                ],
                hoverinfo="text",
            )
        )
    total = data["total_log_wealth_gap"]
    ratio = data["wealth_ratio_minus_one"]
    if total is not None:
        fig.add_trace(
            go.Bar(
                name="总对数财富差 D",
                x=["总计 D"],
                y=[total],
                hovertext=[
                    f"总对数财富差 D: {total:.6f}<br>"
                    f"相对终值财富差: {ratio:.6f}"
                    if ratio is not None
                    else f"总对数财富差 D: {total:.6f}"
                ],
                hoverinfo="text",
            )
        )
    annotation = WATERFALL_DISCLAIMER
    if total is not None and ratio is not None:
        annotation = (
            f"总对数财富差 D = {total:.6f}；"
            f"相对终值财富差 W_static/W_PIT - 1 = {ratio:.6f}。"
            + WATERFALL_DISCLAIMER
        )
    fig.update_layout(
        title=title or "Log-wealth-gap waterfall",
        # Years are discrete categories, not a continuous scale:
        # without an explicit type Plotly coerces "2020" to a
        # number and renders fractional ticks (GPT R1 P2-R1-01).
        xaxis={"title": "Year", "type": "category"},
        yaxis_title="对数财富差贡献 D_y",
        legend_title_text="Contribution",
        annotations=[
            {
                "text": annotation,
                "xref": "paper",
                "yref": "paper",
                "x": 0.0,
                "y": -0.18,
                "showarrow": False,
                "xanchor": "left",
            }
        ],
    )
    return fig
