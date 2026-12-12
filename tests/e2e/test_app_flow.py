"""E2E tests for the P046-T011 Streamlit app (SPEC 1.0.0).

Drives the real ``app.py`` with Streamlit's AppTest harness
(``streamlit.testing.v1``) — no real browser is started here;
the live-browser run with screenshots is the separate manual
verification step recorded in the T011 handoff. The flow
exercised is the §5 user flow end to end:

- initial page: no data, run disabled, no crash;
- synthetic demo button → input checks pass → run analysis →
  core metrics, three Plotly charts, entry/exit table and three
  download buttons all present;
- the demo's honest status: strict mode is INCOMPLETE and is
  shown as a warning, never as a green pass; switching to
  ``exclude_missing`` yields PARTIAL_COVERAGE;
- uploading an invalid membership file surfaces a located
  error and disables analysis (INVALID_INPUT);
- uploading the three-day hand example yields READY with the
  §8.1 figures.

All data is synthetic; nothing here touches the network.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[2] / "app.py"
FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic_40"

THREE_DAY_MEMBERSHIP = """\
symbol,valid_from,valid_to,event_type
AAA,2020-01-01,2020-01-03,ADD
AAA,2020-01-03,,REMOVE
BBB,2020-01-01,,ADD
CCC,2020-01-02,,ADD
"""

THREE_DAY_RETURNS = """\
date,symbol,total_return
2020-01-01,AAA,-0.20
2020-01-01,BBB,0.00
2020-01-01,CCC,0.10
2020-01-02,AAA,-0.10
2020-01-02,BBB,0.00
2020-01-02,CCC,0.10
2020-01-03,BBB,0.00
2020-01-03,CCC,0.10
"""

THREE_DAY_MANIFEST = json.dumps(
    {
        "schema": "universeghost.input/v1",
        "frequency": "daily",
        "currency": "USD",
        "return_basis": "total_return",
        "delisting_returns_included": True,
        "source_name": "synthetic-test",
        "source_url": None,
    }
)

INVALID_MEMBERSHIP = """\
symbol,valid_from,valid_to,event_type
AAA,2020-01-01,2020-01-10,ADD
AAA,2020-01-05,,ADD
BBB,2020-01-01,,ADD
"""


def _fresh_app() -> AppTest:
    app = AppTest.from_file(str(APP_PATH))
    app.run()
    assert not list(app.exception), f"initial run raised: {app.exception}"
    return app


def _metric(app: AppTest, label: str) -> str:
    matches = [m for m in app.metric if m.label == label]
    assert matches, f"metric {label!r} not rendered"
    return matches[0].value


def _load_demo(app: AppTest) -> AppTest:
    app.button(key="p046_load_demo").click().run()
    assert not list(app.exception)
    return app


def _run_analysis(app: AppTest) -> AppTest:
    app.button(key="p046_run_analysis").click().run()
    assert not list(app.exception)
    return app


def test_initial_page_has_no_data_and_run_is_disabled():
    app = _fresh_app()
    assert any(
        "No data loaded yet" in info.value for info in app.info
    )
    assert app.button(key="p046_run_analysis").disabled is True
    assert not list(app.download_button)


def test_demo_flow_end_to_end():
    """Demo → run: metrics, charts, table, exports; INCOMPLETE honest."""
    app = _load_demo(_fresh_app())
    assert any(
        "Input checks passed" in item.value for item in app.success
    )
    assert _metric(app, "Membership rows") == "74"
    assert _metric(app, "Returns rows") == "15606"
    assert _metric(app, "Securities") == "40"
    assert app.button(key="p046_run_analysis").disabled is False

    _run_analysis(app)
    assert _metric(app, "Static pool CAGR") == "5.7526%"
    assert _metric(app, "PIT pool CAGR") == "7.8796%"
    assert _metric(app, "CAGR gap (pp)") == "-2.1271 pp"
    assert _metric(app, "Analysis status") == "INCOMPLETE"
    # The non-READY status must appear as a warning, never as a
    # green success.
    assert any(
        "INCOMPLETE" in item.value for item in app.warning
    )
    assert not any(
        "INCOMPLETE" in item.value for item in app.success
    )
    assert any(
        "DELISTING_RETURN_NOT_VERIFIED" in item.value
        for item in app.warning
    )
    # Three Plotly charts: wealth curve, timeline, waterfall.
    assert len(app.get("plotly_chart")) == 3
    # Entry/exit table rendered.
    assert len(app.dataframe) >= 1
    # All three exports offered.
    assert sorted(b.label for b in app.download_button) == [
        "Download analysis_report.json",
        "Download membership_changes.csv",
        "Download portfolio_returns.csv",
    ]
    # Section headings of the §9.2 result areas.
    headings = [s.value for s in app.subheader]
    for expected in (
        "Core metrics",
        "Cumulative wealth",
        "Membership timeline and entry/exit table",
        "Log-wealth-gap waterfall",
        "Export",
    ):
        assert expected in headings


def test_exclude_missing_switch_yields_partial_coverage():
    """Same demo, exclude_missing policy: PARTIAL_COVERAGE."""
    app = _load_demo(_fresh_app())
    app.radio(key="p046_missing_policy").set_value(
        "exclude_missing"
    ).run()
    assert not list(app.exception)
    _run_analysis(app)
    assert _metric(app, "Analysis status") == "PARTIAL_COVERAGE"
    assert any(
        "PARTIAL_COVERAGE" in item.value for item in app.warning
    )
    assert not any(
        "PARTIAL_COVERAGE" in item.value for item in app.success
    )


def test_invalid_upload_blocks_analysis_with_located_error():
    """Overlapping membership upload → INVALID_INPUT, run disabled."""
    app = _fresh_app()
    app.file_uploader(key="p046_upload_membership").set_value(
        ("universe_membership.csv", INVALID_MEMBERSHIP.encode(), "text/csv")
    )
    app.file_uploader(key="p046_upload_returns").set_value(
        ("returns.csv", THREE_DAY_RETURNS.encode(), "text/csv")
    )
    app.run()
    assert not list(app.exception)
    app.button(key="p046_load_uploads").click().run()
    assert not list(app.exception)
    assert any(
        "INVALID_INPUT" in item.value for item in app.error
    )
    assert app.button(key="p046_run_analysis").disabled is True
    assert not list(app.download_button)


def test_upload_three_day_example_is_ready_with_spec_figures():
    """Uploaded §8.1 example → READY, static 15.7625% / PIT -5.50%."""
    app = _fresh_app()
    app.file_uploader(key="p046_upload_membership").set_value(
        ("universe_membership.csv", THREE_DAY_MEMBERSHIP.encode(), "text/csv")
    )
    app.file_uploader(key="p046_upload_returns").set_value(
        ("returns.csv", THREE_DAY_RETURNS.encode(), "text/csv")
    )
    app.file_uploader(key="p046_upload_manifest").set_value(
        ("manifest.json", THREE_DAY_MANIFEST.encode(), "application/json")
    )
    app.run()
    assert not list(app.exception)
    app.button(key="p046_load_uploads").click().run()
    assert not list(app.exception)
    assert any(
        "Input checks passed" in item.value for item in app.success
    )
    _run_analysis(app)
    assert _metric(app, "Analysis status") == "READY"
    # CAGR over a 3-day window is defined (252/3 annualisation);
    # check it against the §8.1 hand wealths.
    static_cagr = (1.157625 ** (252 / 3) - 1) * 100
    pit_cagr = (0.945 ** (252 / 3) - 1) * 100
    assert _metric(app, "Static pool CAGR") == f"{static_cagr:.4f}%"
    assert _metric(app, "PIT pool CAGR") == f"{pit_cagr:.4f}%"
    # Terminal-wealth ratio: static/PIT - 1 = 1.157625/0.945 - 1.
    assert _metric(app, "Terminal wealth ratio (static / PIT − 1)") == (
        "22.5000%"
    )
