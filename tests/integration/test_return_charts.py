"""Integration tests for the P046-T010 return charts (SPEC 1.0.0).

Tests the cumulative-wealth curves and the annual log-wealth-gap
waterfall (``ui/charts.py``) and the core-metrics components
(``ui/components.py``) against:

- the three-day hand-computed example of PROJECT_BOOK §8.1
  (static wealth 1.157625, PIT wealth 0.945), and
- a two-year synthetic comparison built with the T006 engine
  (10 days in 2020 where the static pool gains 1%/day and the PIT
  pool is flat, 10 days in 2021 where the roles reverse, so
  D_2020 = +10*ln(1.01), D_2021 = -10*ln(1.01), D = 0), and
- a ZERO_WEALTH case (a -100% day), and
- the 40-security synthetic fixture
  ``fixtures/synthetic_40/`` (523 joint days, 2020–2021).

No browser is started: only chart data (``fig.data`` /
``fig.layout``) and component logic are exercised. Every chart
number is checked against the ``core/metrics.py`` /
``core/waterfall.py`` outputs for the same comparison — the UI
never recomputes a metric, and the tests prove the plotted values
are the core values. The waterfall additivity identity
ΣD_y = D is verified at chart level, and D_y is verified to be
labelled "对数财富差贡献", never as CAGR percentage points.
"""

from __future__ import annotations

import csv
import math
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from universe_ghost.core.metrics import (
    compare_metrics_from_comparison,
    metrics_from_comparison,
)
from universe_ghost.core.portfolio import (
    analyse_static_vs_pit,
    calculate_portfolio_returns,
    compare_static_vs_pit,
)
from universe_ghost.core.waterfall import calculate_log_wealth_waterfall
from universe_ghost.domain.models import MembershipEvent
from universe_ghost.ui import charts, components
from universe_ghost.ui.charts import (
    WATERFALL_DISCLAIMER,
    build_log_wealth_waterfall_figure,
    build_wealth_curve_figure,
    waterfall_chart_data,
    wealth_curve_data,
)
from universe_ghost.ui.components import (
    STATUS_STYLES,
    build_core_metrics,
    metrics_status_style,
)

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic_40"

# ---------------------------------------------------------------------------
# Builders: synthetic comparisons from the frozen core engine only.
# ---------------------------------------------------------------------------


def _event(symbol, valid_from, valid_to, event_type):
    return MembershipEvent.model_validate(
        {
            "symbol": symbol,
            "valid_from": valid_from,
            "valid_to": valid_to,
            "event_type": event_type,
        }
    )


def three_day_comparison():
    """PROJECT_BOOK §8.1 hand example: window [2020-01-01, 2020-01-04),
    snapshot 2020-01-03. Static wealth 1.157625, PIT wealth 0.945."""
    events = [
        _event("AAA", "2020-01-01", "2020-01-03", "ADD"),
        _event("AAA", "2020-01-03", None, "REMOVE"),
        _event("BBB", "2020-01-01", None, "ADD"),
        _event("CCC", "2020-01-02", None, "ADD"),
    ]
    panel = {
        (date(2020, 1, 1), "AAA"): -0.20,
        (date(2020, 1, 1), "BBB"): 0.00,
        (date(2020, 1, 1), "CCC"): 0.10,
        (date(2020, 1, 2), "AAA"): -0.10,
        (date(2020, 1, 2), "BBB"): 0.00,
        (date(2020, 1, 2), "CCC"): 0.10,
        (date(2020, 1, 3), "BBB"): 0.00,
        (date(2020, 1, 3), "CCC"): 0.10,
    }
    return analyse_static_vs_pit(
        events, panel, "2020-01-01", "2020-01-04", "2020-01-03"
    )


def two_year_comparison():
    """10 days in 2020 (static +1%/day, PIT flat) + 10 days in 2021
    (static flat, PIT +1%/day). D_2020 = +10 ln 1.01,
    D_2021 = -10 ln 1.01, total D = 0, wealth ratio 0."""
    days_2020 = [date(2020, 1, 1 + i) for i in range(10)]
    days_2021 = [date(2021, 1, 1 + i) for i in range(10)]
    days = days_2020 + days_2021
    static_universe = {day: ("A", "B") for day in days}
    pit_universe = {day: ("A",) for day in days}
    panel = {}
    for day in days_2020:
        panel[(day, "A")] = 0.0
        panel[(day, "B")] = 0.02  # static mean +1%, PIT (A only) 0%
    for day in days_2021:
        panel[(day, "A")] = 0.01
        panel[(day, "B")] = -0.01  # static mean 0%, PIT (A only) +1%
    static = calculate_portfolio_returns(static_universe, panel)
    pit = calculate_portfolio_returns(pit_universe, panel)
    return compare_static_vs_pit(static, pit)


def zero_wealth_comparison():
    """One pool takes a -100% day: wealth 0, waterfall ZERO_WEALTH."""
    days = [date(2020, 1, 1), date(2020, 1, 2)]
    static_universe = {day: ("A",) for day in days}
    pit_universe = {day: ("A",) for day in days}
    panel = {
        (date(2020, 1, 1), "A"): 0.10,
        (date(2020, 1, 2), "A"): -1.0,
    }
    static = calculate_portfolio_returns(static_universe, panel)
    pit = calculate_portfolio_returns(pit_universe, panel)
    return compare_static_vs_pit(static, pit)


def fixture_comparison():
    """40-security fixture: window 2020–2021, snapshot 2021-06-01."""
    with (FIXTURE_DIR / "universe_membership.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        events = [
            MembershipEvent.model_validate(row)
            for row in csv.DictReader(handle)
        ]
    with (FIXTURE_DIR / "returns.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        panel = {
            (date.fromisoformat(row["date"]), row["symbol"]): float(
                row["total_return"]
            )
            for row in csv.DictReader(handle)
        }
    return analyse_static_vs_pit(
        events, panel, "2020-01-01", "2022-01-01", "2021-06-01"
    )


# ---------------------------------------------------------------------------
# Helpers to read plotted data back out of the figures (no rendering).
# ---------------------------------------------------------------------------


def curve_points(figure, trace_name):
    """Return [(date, value)] for one named scatter trace."""
    (trace,) = [t for t in figure.data if t.name == trace_name]
    return [
        (point.date() if hasattr(point, "date") else date.fromisoformat(str(point)[:10]), value)
        for point, value in zip(trace.x, trace.y)
    ]


def waterfall_bars(figure, trace_name):
    """Return [(x_label, value)] for one named bar trace."""
    (trace,) = [t for t in figure.data if t.name == trace_name]
    return list(zip(trace.x, trace.y))


def figure_text(figure):
    """All human-visible text in a figure (titles, trace names,
    hover text, annotations, axis titles) as one string."""
    parts = [str(figure.layout.title.text or "")]
    parts.append(str(figure.layout.xaxis.title.text or ""))
    parts.append(str(figure.layout.yaxis.title.text or ""))
    for annotation in figure.layout.annotations or []:
        parts.append(str(annotation.text or ""))
    for trace in figure.data:
        parts.append(str(trace.name or ""))
        for text in trace.hovertext or []:
            parts.append(str(text))
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Wealth curves: two traces, core-consistent numbers, hover content.
# ---------------------------------------------------------------------------


def test_wealth_curve_has_two_traces_matching_joint_wealths():
    comparison = three_day_comparison()
    assert comparison.static_wealth == pytest.approx(1.157625)
    assert comparison.pit_wealth == pytest.approx(0.945)
    figure = build_wealth_curve_figure(comparison)
    assert [trace.name for trace in figure.data] == [
        "static pool wealth",
        "pit pool wealth",
    ]
    static_points = curve_points(figure, "static pool wealth")
    pit_points = curve_points(figure, "pit pool wealth")
    # Joint days only: all three days are joint days here.
    assert [day for day, _ in static_points] == [
        date(2020, 1, 1),
        date(2020, 1, 2),
        date(2020, 1, 3),
    ]
    assert [day for day, _ in pit_points] == [
        date(2020, 1, 1),
        date(2020, 1, 2),
        date(2020, 1, 3),
    ]
    # Plotted wealths are exactly the comparison's joint wealths.
    assert [value for _, value in static_points] == pytest.approx(
        [1.05, 1.05**2, 1.05**3]
    )
    assert [value for _, value in pit_points] == pytest.approx(
        [0.90, 0.90, 0.945]
    )
    # Terminal plotted values equal the core terminal wealths.
    assert static_points[-1][1] == pytest.approx(comparison.static_wealth)
    assert pit_points[-1][1] == pytest.approx(comparison.pit_wealth)


def test_wealth_curve_data_matches_comparison_joint_table():
    comparison = two_year_comparison()
    rows = wealth_curve_data(comparison)
    assert len(rows) == comparison.n_trading_days == 20
    assert rows[0]["date"] == date(2020, 1, 1)
    assert rows[-1]["date"] == date(2021, 1, 10)
    for row, joint in zip(rows, comparison.daily):
        assert row["date"] == joint.date
        assert row["static_wealth"] == pytest.approx(joint.static_wealth)
        assert row["pit_wealth"] == pytest.approx(joint.pit_wealth)
        assert row["static_daily_return"] == pytest.approx(
            joint.static_daily_return
        )
        assert row["pit_daily_return"] == pytest.approx(
            joint.pit_daily_return
        )
        assert row["static_members"] == len(joint.static_members)
        assert row["pit_members"] == len(joint.pit_members)


def test_wealth_curve_hover_shows_date_members_return_and_wealth():
    comparison = three_day_comparison()
    figure = build_wealth_curve_figure(comparison)
    (static_trace,) = [
        t for t in figure.data if t.name == "static pool wealth"
    ]
    (pit_trace,) = [t for t in figure.data if t.name == "pit pool wealth"]
    # 2020-01-01: static pool {BBB, CCC}, daily return +5%, wealth 1.05.
    first_static = static_trace.hovertext[0]
    assert "2020-01-01" in first_static
    assert "members: 2" in first_static
    assert "0.050000" in first_static
    assert "1.050000" in first_static
    # 2020-01-01: PIT pool {AAA, BBB}, daily return -10%, wealth 0.90.
    first_pit = pit_trace.hovertext[0]
    assert "2020-01-01" in first_pit
    assert "members: 2" in first_pit
    assert "-0.100000" in first_pit
    assert "0.900000" in first_pit
    # 2020-01-02: PIT pool has 3 members (AAA, BBB, CCC).
    assert "members: 3" in pit_trace.hovertext[1]


def test_wealth_curve_normalized_mode_starts_at_one_and_keeps_ratios():
    comparison = three_day_comparison()
    figure = build_wealth_curve_figure(comparison, mode="normalized")
    static_points = curve_points(figure, "static pool wealth")
    pit_points = curve_points(figure, "pit pool wealth")
    assert static_points[0][1] == pytest.approx(1.0)
    assert pit_points[0][1] == pytest.approx(1.0)
    # Normalised values are the absolute wealths divided by the
    # first joint day's wealth, per pool.
    absolute = build_wealth_curve_figure(comparison, mode="absolute")
    abs_static = dict(curve_points(absolute, "static pool wealth"))
    abs_pit = dict(curve_points(absolute, "pit pool wealth"))
    for (day, value), (_, abs_value) in zip(
        static_points, [(d, v) for d, v in abs_static.items()]
    ):
        assert value == pytest.approx(abs_value / abs_static[date(2020, 1, 1)])
    for (day, value), (_, abs_value) in zip(
        pit_points, [(d, v) for d, v in abs_pit.items()]
    ):
        assert value == pytest.approx(abs_value / abs_pit[date(2020, 1, 1)])
    assert "normalised" in str(figure.layout.title.text).lower()


def test_wealth_curve_terminal_values_agree_with_core_metrics():
    comparison = two_year_comparison()
    static_metrics, pit_metrics = metrics_from_comparison(comparison)
    figure = build_wealth_curve_figure(comparison)
    static_points = dict(curve_points(figure, "static pool wealth"))
    pit_points = dict(curve_points(figure, "pit pool wealth"))
    assert static_points[max(static_points)] == pytest.approx(
        static_metrics.wealth
    )
    assert pit_points[max(pit_points)] == pytest.approx(pit_metrics.wealth)


def test_wealth_curve_rejects_bad_mode_and_bad_input():
    comparison = three_day_comparison()
    with pytest.raises(ValueError):
        build_wealth_curve_figure(comparison, mode="log")
    with pytest.raises(ValueError):
        build_wealth_curve_figure("not a comparison")
    with pytest.raises(ValueError):
        wealth_curve_data(None)


# ---------------------------------------------------------------------------
# Waterfall: annual D_y, additivity identity, total, labels.
# ---------------------------------------------------------------------------


def test_waterfall_bars_match_core_annual_contributions():
    comparison = two_year_comparison()
    waterfall = calculate_log_wealth_waterfall(comparison)
    assert waterfall.status == "OK"
    expected_d = 10 * math.log(1.01)
    assert waterfall.annual_log_wealth_gap[2020] == pytest.approx(expected_d)
    assert waterfall.annual_log_wealth_gap[2021] == pytest.approx(-expected_d)
    assert waterfall.total_log_wealth_gap == pytest.approx(0.0, abs=1e-12)
    figure = build_log_wealth_waterfall_figure(waterfall)
    bars = dict(waterfall_bars(figure, "年度对数财富差贡献 D_y"))
    assert bars == pytest.approx({"2020": expected_d, "2021": -expected_d})
    total_bars = waterfall_bars(figure, "总对数财富差 D")
    assert total_bars == [("总计 D", pytest.approx(0.0, abs=1e-12))]


def test_waterfall_additivity_identity_at_chart_level():
    comparison = fixture_comparison()
    waterfall = calculate_log_wealth_waterfall(comparison)
    assert waterfall.status == "OK"
    figure = build_log_wealth_waterfall_figure(waterfall)
    bars = dict(waterfall_bars(figure, "年度对数财富差贡献 D_y"))
    assert sorted(bars) == ["2020", "2021"]
    # Chart-level identity: the plotted annual bars sum to the
    # plotted total bar (and to the core total D).
    total_bars = dict(waterfall_bars(figure, "总对数财富差 D"))
    assert sum(bars.values()) == pytest.approx(
        total_bars["总计 D"], abs=1e-12
    )
    assert sum(bars.values()) == pytest.approx(
        waterfall.total_log_wealth_gap, abs=1e-12
    )
    # The relative terminal-wealth difference e**D - 1 is stated
    # in the figure annotation and equals the core value.
    text = figure_text(figure)
    assert f"{waterfall.wealth_ratio_minus_one:.6f}" in text
    assert f"{waterfall.total_log_wealth_gap:.6f}" in text


def test_waterfall_labels_are_log_wealth_gap_not_cagr_points():
    comparison = two_year_comparison()
    waterfall = calculate_log_wealth_waterfall(comparison)
    data = waterfall_chart_data(waterfall)
    assert data["status"] == "OK"
    assert all(
        item["label"] == "对数财富差贡献"
        for item in data["contributions"]
    )
    assert data["disclaimer"] == WATERFALL_DISCLAIMER
    figure = build_log_wealth_waterfall_figure(waterfall)
    text = figure_text(figure)
    # The disclaimer states the chart is NOT a CAGR pp decomposition.
    assert "不是 CAGR 百分点分解" in text
    # No trace name presents a D_y as CAGR percentage points.
    for trace in figure.data:
        assert "CAGR" not in str(trace.name)
    assert figure.layout.yaxis.title.text == "对数财富差贡献 D_y"


def test_waterfall_year_axis_is_explicit_category():
    """Regression for GPT R1 P2-R1-01: years are discrete
    categories. With no explicit axis type Plotly coerces the
    "2020"/"2021" labels to numbers and renders fractional ticks
    (2019.5, 2020.5, …). The rendered axis must be categorical."""
    comparison = two_year_comparison()
    waterfall = calculate_log_wealth_waterfall(comparison)
    figure = build_log_wealth_waterfall_figure(waterfall)
    assert figure.layout.xaxis.type == "category"
    assert '"type":"category"' in figure.to_json().replace(" ", "")


def test_waterfall_data_matches_core_result():
    comparison = fixture_comparison()
    waterfall = calculate_log_wealth_waterfall(comparison)
    data = waterfall_chart_data(waterfall)
    assert data["total_log_wealth_gap"] == pytest.approx(
        waterfall.total_log_wealth_gap
    )
    assert data["wealth_ratio_minus_one"] == pytest.approx(
        waterfall.wealth_ratio_minus_one
    )
    assert data["zero_wealth_date"] is None
    assert [item["year"] for item in data["contributions"]] == [2020, 2021]
    assert [item["log_wealth_gap"] for item in data["contributions"]] == pytest.approx(
        [
            waterfall.annual_log_wealth_gap[2020],
            waterfall.annual_log_wealth_gap[2021],
        ]
    )


def test_waterfall_rejects_bad_input():
    with pytest.raises(ValueError):
        build_log_wealth_waterfall_figure("not a waterfall")
    with pytest.raises(ValueError):
        waterfall_chart_data(None)


# ---------------------------------------------------------------------------
# ZERO_WEALTH: no finite log difference, only definable results.
# ---------------------------------------------------------------------------


def test_zero_wealth_waterfall_figure_has_no_bars():
    comparison = zero_wealth_comparison()
    assert comparison.zero_wealth is True
    waterfall = calculate_log_wealth_waterfall(comparison)
    assert waterfall.status == "ZERO_WEALTH"
    assert waterfall.total_log_wealth_gap is None
    assert waterfall.wealth_ratio_minus_one is None
    assert waterfall.zero_wealth_date == date(2020, 1, 2)
    assert waterfall.annual_log_wealth_gap == {}
    data = waterfall_chart_data(waterfall)
    assert data["status"] == "ZERO_WEALTH"
    assert data["contributions"] == []
    assert data["total_log_wealth_gap"] is None
    assert data["zero_wealth_date"] == date(2020, 1, 2)
    figure = build_log_wealth_waterfall_figure(waterfall)
    assert list(figure.data) == []
    text = figure_text(figure)
    assert "ZERO_WEALTH" in text
    assert "2020-01-02" in text
    assert "不存在有限对数财富差" in text


def test_zero_wealth_metrics_show_only_definable_results():
    comparison = zero_wealth_comparison()
    waterfall = calculate_log_wealth_waterfall(comparison)
    data = build_core_metrics(comparison, waterfall=waterfall)
    assert data["zero_wealth"] is True
    assert data["zero_wealth_date"] == date(2020, 1, 2)
    assert data["waterfall_status"] == "ZERO_WEALTH"
    assert data["total_log_wealth_gap"] is None
    # The cumulative results ARE defined: wealth 0, cumulative
    # return -1.0, CAGR -1.0 for the zeroed pool.
    assert data["static_wealth"] == pytest.approx(0.0)
    assert data["pit_wealth"] == pytest.approx(0.0)
    assert data["static_cumulative_return"] == pytest.approx(-1.0)
    assert data["pit_cumulative_return"] == pytest.approx(-1.0)
    assert data["static_cagr"] == pytest.approx(-1.0)
    assert data["pit_cagr"] == pytest.approx(-1.0)
    # The wealth ratio is undefined (division by zero wealth).
    assert data["wealth_ratio_minus_one"] is None


def test_zero_wealth_wealth_curve_still_plots():
    comparison = zero_wealth_comparison()
    figure = build_wealth_curve_figure(comparison)
    static_points = dict(curve_points(figure, "static pool wealth"))
    assert static_points[date(2020, 1, 1)] == pytest.approx(1.10)
    assert static_points[date(2020, 1, 2)] == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Core-metrics components: values agree with core, status colouring.
# ---------------------------------------------------------------------------


def test_core_metrics_agree_with_core_comparison():
    comparison = three_day_comparison()
    waterfall = calculate_log_wealth_waterfall(comparison)
    data = build_core_metrics(comparison, waterfall=waterfall)
    gaps = compare_metrics_from_comparison(comparison)
    assert data["static_cagr"] == pytest.approx(gaps.static_cagr)
    assert data["pit_cagr"] == pytest.approx(gaps.pit_cagr)
    assert data["cagr_gap_pp"] == pytest.approx(gaps.cagr_gap_pp)
    assert data["static_wealth"] == pytest.approx(1.157625)
    assert data["pit_wealth"] == pytest.approx(0.945)
    assert data["wealth_ratio_minus_one"] == pytest.approx(
        1.157625 / 0.945 - 1.0
    )
    assert data["mean_coverage"] == pytest.approx(1.0)
    assert data["n_trading_days"] == 3
    assert data["annualisation_days"] == 252
    assert data["analysis_status"] == "READY"
    assert data["waterfall_status"] == "OK"
    assert data["total_log_wealth_gap"] == pytest.approx(
        waterfall.total_log_wealth_gap
    )
    # CAGR gap is a percentage-point gap, not the log gap.
    assert data["cagr_gap_pp"] != pytest.approx(
        data["total_log_wealth_gap"] * 100.0
    )


def test_core_metrics_status_styles_never_show_non_ready_as_pass():
    assert metrics_status_style("READY") == {
        "status": "READY",
        "colour": "green",
        "is_pass": True,
        "label": "READY",
    }
    for status in (
        "INCOMPLETE",
        "PARTIAL_COVERAGE",
        "DELISTING_RETURN_NOT_VERIFIED",
        "ZERO_WEALTH",
    ):
        style = metrics_status_style(status)
        assert style["is_pass"] is False
        assert style["colour"] != "green"
    with pytest.raises(ValueError):
        metrics_status_style("BOGUS")
    # Every status the core can produce has a defined style.
    assert set(STATUS_STYLES) >= {
        "READY",
        "INCOMPLETE",
        "PARTIAL_COVERAGE",
        "DELISTING_RETURN_NOT_VERIFIED",
        "ZERO_WEALTH",
    }


def test_fixture_incomplete_status_is_not_a_pass():
    comparison = fixture_comparison()
    assert comparison.status == "INCOMPLETE"
    assert comparison.mean_coverage == pytest.approx(0.9626763457060676)
    data = build_core_metrics(comparison)
    assert data["analysis_status"] == "INCOMPLETE"
    assert data["status_style"]["is_pass"] is False
    assert data["status_style"]["colour"] != "green"
    # Delisting returns are not verified by default.
    assert data["delisting_status"] == "DELISTING_RETURN_NOT_VERIFIED"
    assert data["delisting_style"]["is_pass"] is False
    assert data["delisting_style"]["colour"] != "green"
    # A manifest that declares delisting returns included clears it.
    cleared = build_core_metrics(
        comparison, delisting_returns_included=True
    )
    assert cleared["delisting_status"] == "READY"
    assert cleared["delisting_style"]["is_pass"] is True


def test_partial_coverage_status_is_not_a_pass():
    days = [date(2020, 1, 1), date(2020, 1, 2)]
    universe = {day: ("A", "B") for day in days}
    panel = {
        (date(2020, 1, 1), "A"): 0.01,
        (date(2020, 1, 1), "B"): 0.03,
        (date(2020, 1, 2), "A"): 0.01,
        # B missing on 2020-01-02, exclude_missing policy.
    }
    static = calculate_portfolio_returns(
        universe, panel, policy="exclude_missing"
    )
    pit = calculate_portfolio_returns(
        universe, panel, policy="exclude_missing"
    )
    comparison = compare_static_vs_pit(static, pit)
    assert comparison.status == "PARTIAL_COVERAGE"
    assert comparison.mean_coverage == pytest.approx(3 / 4)
    data = build_core_metrics(comparison)
    assert data["status_style"]["is_pass"] is False
    assert data["mean_coverage"] == pytest.approx(3 / 4)


def test_core_metrics_rejects_bad_input():
    with pytest.raises(ValueError):
        build_core_metrics("not a comparison")
    with pytest.raises(ValueError):
        build_core_metrics(three_day_comparison(), waterfall="nope")


# ---------------------------------------------------------------------------
# Module boundaries: UI never recomputes returns or log gaps, and
# figures contain no external URLs (PROJECT_BOOK §12).
# ---------------------------------------------------------------------------


def test_ui_modules_do_not_recompute_returns_or_log_gaps():
    for module in (charts, components):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "calculate_portfolio_returns" not in source
        assert "calculate_log_wealth_waterfall" not in source
    charts_source = Path(charts.__file__).read_text(encoding="utf-8")
    assert "calculate_metrics" not in charts_source
    # The T010 chart code takes core results as inputs; it never
    # takes a logarithm or compounds a return itself.
    t010_section = charts_source.split("# T010 — wealth curves")[1]
    assert "math.log" not in t010_section
    assert "math.exp" not in t010_section


def test_t010_figures_have_no_external_urls():
    comparison = fixture_comparison()
    waterfall = calculate_log_wealth_waterfall(comparison)
    for figure in (
        build_wealth_curve_figure(comparison),
        build_wealth_curve_figure(comparison, mode="normalized"),
        build_log_wealth_waterfall_figure(waterfall),
        build_log_wealth_waterfall_figure(
            calculate_log_wealth_waterfall(zero_wealth_comparison())
        ),
    ):
        payload = figure.to_json()
        assert "http://" not in payload
        assert "https://" not in payload


def test_ui_modules_do_not_import_io():
    import_pattern = re.compile(
        r"^\s*(from\s+universe_ghost\.io\b|import\s+universe_ghost\.io\b)",
        re.MULTILINE,
    )
    for module in (charts, components):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert not import_pattern.search(source), module.__file__
        assert "csv_loader" not in source
    repo_root = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo_root / "src")
    probe = (
        "import sys; "
        "import universe_ghost.ui.charts, universe_ghost.ui.components; "
        "assert 'universe_ghost.io' not in sys.modules, "
        "'importing UI pulled in universe_ghost.io'"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
