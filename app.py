"""UniverseGhost — Streamlit application (P046, SPEC 1.0.0).

T011 end-to-end integration. Wires the frozen modules into the
single-page dashboard of PROJECT_BOOK §5 / §9:

- data import (T008 ``io/csv_loader``) — synthetic-demo button plus
  uploads of ``universe_membership.csv`` / ``returns.csv`` /
  ``manifest.json`` (optional);
- input checks (T003 ``core/validation``) — date format, event
  pairing, interval overlap, duplicate rows, missing returns and
  the delisting-return declaration, every error located by
  file / line / field;
- analysis window ``[start_date, end_date)`` + static snapshot day
  ``snapshot_date`` + missing policy (``strict`` default /
  ``exclude_missing``), return basis and the frozen 252-trading-day
  annualisation assumption;
- analysis (T006 ``core/portfolio`` + T007 ``core/metrics`` /
  ``core/waterfall``) and the T009/T010 views (timeline, entry/exit
  table, wealth curves, log-wealth-gap waterfall);
- export (T008 ``io/report_export``) — ``analysis_report.json``,
  ``portfolio_returns.csv``, ``membership_changes.csv``.

Status honesty (§9.3): only ``READY`` is shown as a green pass.
``INCOMPLETE``, ``PARTIAL_COVERAGE``,
``DELISTING_RETURN_NOT_VERIFIED`` and ``ZERO_WEALTH`` are shown
as warnings/errors, never green; ``INVALID_INPUT`` blocks the
analysis entirely. No check is skipped to make a demo "pass".

Privacy (§12): the app binds only to 127.0.0.1 (see
``.streamlit/config.toml``, ``gatherUsageStats = false``), loads
no remote font / CDN / external URL, and logs never contain a
full returns panel or raw user-file content — error messages
carry only file name, line and field.

The pure pipeline helpers below (``load_inputs_from_bytes``,
``run_analysis``, ``export_bytes`` …) are importable and tested
without a Streamlit runtime; only :func:`main` touches
Streamlit widgets, and it runs only when this file is executed
as the Streamlit script (``__name__ == "__main__"``).
"""

from __future__ import annotations

import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

# Path bootstrap: the product package lives in ``src/`` and is not
# installed into the venv, so ``import universe_ghost`` (and
# ``import app`` from the repo root) must work without PYTHONPATH.
# This only prepends the repo's own ``src`` directory; it changes
# no business logic.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import streamlit as st

from universe_ghost.core.membership import build_membership_timeline
from universe_ghost.core.portfolio import analyse_static_vs_pit
from universe_ghost.core.validation import (
    ValidationReport,
    validate_membership,
)
from universe_ghost.core.waterfall import waterfall_from_comparison
from universe_ghost.io.csv_loader import (
    InputLoadError,
    LoadedInputs,
    load_inputs,
)
from universe_ghost.io.report_export import (
    build_report,
    export_membership_changes_csv,
    export_portfolio_returns_csv,
    export_report_json,
    report_hash,
    validate_report_schema,
)
from universe_ghost.ui.components import (
    metrics_status_style,
    render_core_metrics,
    render_log_wealth_waterfall,
    render_membership_view,
    render_wealth_curve,
)

__all__ = [
    "ANNUALISATION_DAYS",
    "MISSING_POLICIES",
    "demo_paths",
    "export_bytes",
    "input_summary",
    "is_pass_status",
    "load_inputs_from_bytes",
    "run_analysis",
    "validate_inputs",
]

#: Frozen annualisation assumption (PROJECT_BOOK §7.4).
ANNUALISATION_DAYS = 252

#: Missing-data policies (PROJECT_BOOK §7.3); ``strict`` is default.
MISSING_POLICIES = ("strict", "exclude_missing")

#: All analysis statuses the UI can display (§9.3). Only READY is
#: a pass; the rest are never shown green.
KNOWN_STATUSES = (
    "READY",
    "INCOMPLETE",
    "PARTIAL_COVERAGE",
    "ZERO_WEALTH",
    "DELISTING_RETURN_NOT_VERIFIED",
    "INVALID_INPUT",
)


def repo_root() -> Path:
    """Absolute path of the repository root (this file's parent)."""
    return Path(__file__).resolve().parent


def demo_paths() -> dict[str, Path]:
    """Paths of the 40-security synthetic demo fixture (§8.2)."""
    base = repo_root() / "fixtures" / "synthetic_40"
    return {
        "membership": base / "universe_membership.csv",
        "returns": base / "returns.csv",
        "manifest": base / "manifest.json",
    }


def load_inputs_from_bytes(
    membership_bytes: bytes,
    returns_bytes: bytes,
    manifest_bytes: bytes | None = None,
) -> LoadedInputs:
    """Load one input set from raw file bytes (as uploaded).

    The bytes are written to a temporary directory (never to the
    repository) and loaded through the frozen T008 loader, so
    uploaded files get exactly the same checks — header, ISO
    dates, duplicate keys, finite returns, size limits — and the
    same file/line/field-located :class:`InputLoadError` as files
    on disk. The manifest is optional; ``None`` means "not
    supplied" and the report then records the delisting-return
    declaration as unverified.
    """
    with tempfile.TemporaryDirectory(prefix="universeghost-upload-") as tmp:
        tmp_path = Path(tmp)
        membership_path = tmp_path / "universe_membership.csv"
        returns_path = tmp_path / "returns.csv"
        membership_path.write_bytes(membership_bytes)
        returns_path.write_bytes(returns_bytes)
        manifest_path: Path | None = None
        if manifest_bytes is not None:
            manifest_path = tmp_path / "manifest.json"
            manifest_path.write_bytes(manifest_bytes)
        return load_inputs(membership_path, returns_path, manifest_path)


def validate_inputs(loaded: LoadedInputs) -> ValidationReport:
    """Run the T003 membership-event validator on loaded events."""
    return validate_membership(loaded.membership.events)


def is_pass_status(status: str) -> bool:
    """True only for ``READY`` — no other status is a pass (§9.3)."""
    if status == "INVALID_INPUT":
        return False
    return metrics_status_style(status)["is_pass"]


def input_summary(loaded: LoadedInputs) -> dict:
    """Plain summary of a loaded input set for the import area."""
    membership = loaded.membership
    returns = loaded.returns
    return_dates = sorted({row.date for row in returns.rows})
    symbols = sorted({event.symbol for event in membership.events})
    return {
        "membership_rows": membership.n_rows,
        "returns_rows": returns.n_rows,
        "n_symbols": len(symbols),
        "symbols": symbols,
        "returns_first_date": return_dates[0] if return_dates else None,
        "returns_last_date": return_dates[-1] if return_dates else None,
        "membership_sha256": membership.sha256,
        "returns_sha256": returns.sha256,
        "manifest_sha256": loaded.manifest_sha256,
        "return_basis": (
            loaded.manifest.return_basis if loaded.manifest else None
        ),
        "currency": loaded.manifest.currency if loaded.manifest else None,
        "delisting_returns_included": (
            loaded.manifest.delisting_returns_included
            if loaded.manifest
            else "unknown"
        ),
    }


def run_analysis(
    loaded: LoadedInputs,
    start_date: date,
    end_date: date,
    snapshot_date: date,
    policy: str = "strict",
) -> dict:
    """Run the full pipeline: validate → compare → waterfall → report.

    Raises :class:`ValueError` for an invalid membership input
    (the validator's errors are listed in the message) or for an
    illegal window (``snapshot_date`` outside
    ``[start_date, end_date)``). Returns a dict with keys
    ``comparison``, ``waterfall``, ``report``, ``timeline`` and
    ``validation``. The report is schema-checked before it is
    returned; a schema problem is a hard error, never a silent
    export.
    """
    validation = validate_inputs(loaded)
    if not validation.valid:
        validation.raise_if_invalid()
    comparison = analyse_static_vs_pit(
        loaded.membership.events,
        loaded.returns.panel,
        start_date,
        end_date,
        snapshot_date,
        policy,
    )
    waterfall = waterfall_from_comparison(comparison)
    timeline = build_membership_timeline(loaded.membership.events)
    report = build_report(
        comparison,
        waterfall,
        loaded.input_hashes,
        start_date=start_date,
        end_date=end_date,
        snapshot_date=snapshot_date,
        manifest=loaded.manifest,
        membership_events=loaded.membership.events,
        missing_policy=policy,
    )
    problems = validate_report_schema(report)
    if problems:
        raise ValueError(
            "generated report failed schema validation: "
            + "; ".join(problems)
        )
    return {
        "comparison": comparison,
        "waterfall": waterfall,
        "report": report,
        "timeline": timeline,
        "validation": validation,
    }


def export_bytes(analysis: dict) -> dict[str, bytes]:
    """Serialise the three export files (§9.2 item 8) to bytes.

    Keys are the frozen file names ``analysis_report.json``,
    ``portfolio_returns.csv`` and ``membership_changes.csv``.
    The JSON is the canonical deterministic text; the CSVs are
    written through the frozen T008 exporters into a temporary
    directory and read back, so the downloaded bytes are exactly
    what the exporters write to disk.
    """
    report = analysis["report"]
    comparison = analysis["comparison"]
    timeline = analysis["timeline"]
    with tempfile.TemporaryDirectory(prefix="universeghost-export-") as tmp:
        tmp_path = Path(tmp)
        export_report_json(report, tmp_path / "analysis_report.json")
        export_portfolio_returns_csv(
            comparison, tmp_path / "portfolio_returns.csv"
        )
        export_membership_changes_csv(
            timeline, tmp_path / "membership_changes.csv"
        )
        return {
            name: (tmp_path / name).read_bytes()
            for name in (
                "analysis_report.json",
                "portfolio_returns.csv",
                "membership_changes.csv",
            )
        }


# ---------------------------------------------------------------------------
# Streamlit UI (only runs as the Streamlit script).
# ---------------------------------------------------------------------------


def _short_hash(digest: str | None) -> str:
    return (digest or "")[:12] or "—"


def _load_demo() -> None:
    """Load the synthetic demo fixture into session state."""
    paths = demo_paths()
    try:
        loaded = load_inputs(
            paths["membership"], paths["returns"], paths["manifest"]
        )
    except InputLoadError as exc:
        st.session_state["p046_loaded"] = None
        st.session_state["p046_load_errors"] = [str(exc)]
        st.session_state["p046_source"] = None
        return
    st.session_state["p046_loaded"] = loaded
    st.session_state["p046_load_errors"] = []
    st.session_state["p046_source"] = "synthetic demo (40 securities)"
    st.session_state["p046_analysis"] = None
    st.session_state["p046_validation"] = validate_inputs(loaded)


def _load_uploads(membership_file, returns_file, manifest_file) -> None:
    """Load uploaded files into session state."""
    errors: list[str] = []
    if membership_file is None or returns_file is None:
        errors.append(
            "Both universe_membership.csv and returns.csv are "
            "required; manifest.json is optional."
        )
        st.session_state["p046_load_errors"] = errors
        return
    try:
        loaded = load_inputs_from_bytes(
            membership_file.read(),
            returns_file.read(),
            manifest_file.read() if manifest_file is not None else None,
        )
    except InputLoadError as exc:
        st.session_state["p046_loaded"] = None
        st.session_state["p046_load_errors"] = [str(exc)]
        st.session_state["p046_source"] = None
        return
    st.session_state["p046_loaded"] = loaded
    st.session_state["p046_load_errors"] = []
    st.session_state["p046_source"] = "uploaded files"
    st.session_state["p046_analysis"] = None
    st.session_state["p046_validation"] = validate_inputs(loaded)


def _render_import_status() -> None:
    """Render the data-import and input-check area (§9.2 item 1)."""
    st.header("Data import and input checks")
    errors = st.session_state.get("p046_load_errors") or []
    for error in errors:
        st.error(error)
    loaded: LoadedInputs | None = st.session_state.get("p046_loaded")
    if loaded is None:
        st.info(
            "No data loaded yet. Load the synthetic demo or upload "
            "your own universe_membership.csv and returns.csv "
            "(manifest.json optional)."
        )
        return
    summary = input_summary(loaded)
    source = st.session_state.get("p046_source") or "loaded data"
    st.write(f"Source: **{source}**")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Membership rows", summary["membership_rows"])
    with col2:
        st.metric("Returns rows", summary["returns_rows"])
    with col3:
        st.metric("Securities", summary["n_symbols"])
    with col4:
        first = summary["returns_first_date"]
        last = summary["returns_last_date"]
        st.metric(
            "Returns range",
            f"{first.isoformat()} to {last.isoformat()}"
            if first and last
            else "—",
        )
    st.caption(
        "SHA-256 (first 12 hex chars): membership "
        f"{_short_hash(summary['membership_sha256'])}, returns "
        f"{_short_hash(summary['returns_sha256'])}, manifest "
        f"{_short_hash(summary['manifest_sha256'])}."
    )
    validation: ValidationReport | None = st.session_state.get(
        "p046_validation"
    )
    if validation is None:
        validation = validate_inputs(loaded)
        st.session_state["p046_validation"] = validation
    if validation.valid:
        st.success(
            "Input checks passed: dates parse, events pair, no "
            f"overlapping intervals, {validation.n_intervals} "
            "membership intervals."
        )
    else:
        st.error(
            "INVALID_INPUT: the membership events fail validation. "
            "Analysis is blocked until the input is fixed."
        )
        rows = [
            {
                "row": error.row,
                "code": error.code,
                "symbol": error.symbol,
                "field": error.field,
                "message": error.message,
            }
            for error in validation.errors
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)
    if summary["delisting_returns_included"] is not True:
        st.warning(
            "DELISTING_RETURN_NOT_VERIFIED: the manifest does not "
            "prove delisting returns are complete "
            f"(declared: {summary['delisting_returns_included']!r}); "
            "results must not be described as complete unbiased "
            "returns."
        )
    else:
        st.success(
            "Delisting returns declared included by the manifest."
        )


def _render_analysis_settings() -> tuple[date, date, date, str] | None:
    """Render the analysis-settings area (§9.2 item 2)."""
    st.header("Analysis settings")
    loaded: LoadedInputs | None = st.session_state.get("p046_loaded")
    if loaded is None:
        st.info("Load data first to choose the analysis window.")
        return None
    summary = input_summary(loaded)
    first = summary["returns_first_date"]
    last = summary["returns_last_date"]
    if first is None or last is None:
        st.error("The returns panel has no dates.")
        return None
    default_end = last + timedelta(days=1)
    start = st.date_input(
        "Start date (inclusive)",
        value=first,
        min_value=first,
        max_value=last,
        key="p046_start_date",
    )
    end = st.date_input(
        "End date (exclusive)",
        value=default_end,
        min_value=first + timedelta(days=1),
        max_value=default_end,
        key="p046_end_date",
    )
    snapshot = st.date_input(
        "Static snapshot date (must lie inside the window)",
        value=last,
        min_value=first,
        max_value=last,
        key="p046_snapshot_date",
    )
    policy = st.radio(
        "Missing-data policy",
        options=list(MISSING_POLICIES),
        index=0,
        format_func=lambda value: (
            "strict (default) — any missing member-day makes the "
            "analysis INCOMPLETE"
            if value == "strict"
            else "exclude_missing — exclude missing member-days "
            "and mark PARTIAL_COVERAGE"
        ),
        key="p046_missing_policy",
        horizontal=True,
    )
    st.caption(
        "Return basis: "
        f"{summary['return_basis'] or 'not declared (manifest missing)'}"
        f" · Currency: {summary['currency'] or 'not declared'} · "
        f"Annualisation assumption: {ANNUALISATION_DAYS} trading "
        "days per year · Weighting: daily_equal_weight_rebalanced."
    )
    return start, end, snapshot, policy


def _render_results() -> None:
    """Render metrics, curves, timeline, waterfall and exports."""
    analysis = st.session_state.get("p046_analysis")
    if analysis is None:
        return
    report = analysis["report"]
    comparison = analysis["comparison"]
    waterfall = analysis["waterfall"]
    status = report["analysis_status"]
    st.header("Results")
    if status == "READY":
        st.success(f"Analysis status: {status}")
    elif status == "ZERO_WEALTH":
        st.error(f"Analysis status: {status}")
    else:
        st.warning(f"Analysis status: {status}")
    for warning in report.get("warnings", []):
        st.warning(warning)
    st.subheader("Core metrics")
    render_core_metrics(
        comparison,
        waterfall=waterfall,
        delisting_returns_included=report["delisting_returns_included"],
    )
    st.subheader("Cumulative wealth")
    render_wealth_curve(comparison)
    st.subheader("Membership timeline and entry/exit table")
    loaded: LoadedInputs | None = st.session_state.get("p046_loaded")
    events = loaded.membership.events if loaded is not None else []
    render_membership_view(
        events,
        analysis["timeline"],
        display_end=report["analysis_window"]["end_date"],
    )
    st.subheader("Log-wealth-gap waterfall")
    render_log_wealth_waterfall(waterfall)
    # No caption here: the not-a-CAGR-decomposition disclaimer is
    # the figure's own annotation, shown once (GPT R1 P3-R1-01).
    st.subheader("Export")
    st.caption(
        f"Report hash (SHA-256 of canonical JSON): "
        f"{report_hash(report)}"
    )
    files = export_bytes(analysis)
    col1, col2, col3 = st.columns(3)
    with col1:
        st.download_button(
            "Download analysis_report.json",
            data=files["analysis_report.json"],
            file_name="analysis_report.json",
            mime="application/json",
            key="p046_dl_report",
        )
    with col2:
        st.download_button(
            "Download portfolio_returns.csv",
            data=files["portfolio_returns.csv"],
            file_name="portfolio_returns.csv",
            mime="text/csv",
            key="p046_dl_returns",
        )
    with col3:
        st.download_button(
            "Download membership_changes.csv",
            data=files["membership_changes.csv"],
            file_name="membership_changes.csv",
            mime="text/csv",
            key="p046_dl_changes",
        )


def main() -> None:
    """Streamlit entry point (§9.1: wide layout, config left)."""
    st.set_page_config(
        page_title="UniverseGhost — historical universe audit",
        layout="wide",
    )
    st.title("UniverseGhost — historical universe audit")
    st.write(
        "Rebuild the historical investable universe from membership "
        "intervals, compare the static snapshot pool with the "
        "point-in-time pool under the same equal-weight daily "
        "rebalanced rule, and audit the survivor-bias difference. "
        "All data stays local; nothing is uploaded anywhere."
    )

    with st.sidebar:
        st.header("Configuration")
        st.subheader("1. Data import")
        if st.button(
            "Load synthetic demo (40 securities)",
            key="p046_load_demo",
        ):
            _load_demo()
        membership_file = st.file_uploader(
            "universe_membership.csv",
            type=["csv"],
            key="p046_upload_membership",
        )
        returns_file = st.file_uploader(
            "returns.csv",
            type=["csv"],
            key="p046_upload_returns",
        )
        manifest_file = st.file_uploader(
            "manifest.json (optional)",
            type=["json"],
            key="p046_upload_manifest",
        )
        if st.button("Load uploaded files", key="p046_load_uploads"):
            _load_uploads(membership_file, returns_file, manifest_file)

        st.subheader("2. Analysis settings")
        settings = _render_analysis_settings()

    _render_import_status()

    loaded: LoadedInputs | None = st.session_state.get("p046_loaded")
    validation: ValidationReport | None = st.session_state.get(
        "p046_validation"
    )
    can_run = (
        loaded is not None
        and settings is not None
        and validation is not None
        and validation.valid
    )
    if loaded is not None and validation is not None and not validation.valid:
        st.error(
            "Run analysis is disabled: INVALID_INPUT — fix the "
            "membership events first."
        )
    if st.button("Run analysis", key="p046_run_analysis", disabled=not can_run):
        start, end, snapshot, policy = settings
        try:
            analysis = run_analysis(
                loaded, start, end, snapshot, policy
            )
        except ValueError as exc:
            st.session_state["p046_analysis"] = None
            st.error(f"Analysis failed: {exc}")
        else:
            st.session_state["p046_analysis"] = analysis
            if analysis["comparison"].n_trading_days == 0:
                st.error(
                    "Analysis produced no trading days in the "
                    "chosen window; widen the window."
                )

    _render_results()


if __name__ == "__main__":
    main()
