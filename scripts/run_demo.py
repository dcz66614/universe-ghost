#!/usr/bin/env python3
"""Run the UniverseGhost synthetic demo (P046) — FIX-DEMO-01.

Replaces the T001 placeholder (which only printed "demo not
implemented yet"). Loads the 40-security synthetic fixture
(``fixtures/synthetic_40/``) through the frozen T008 loader,
runs the full T011 pipeline (``app.run_analysis``: validate ->
compare -> waterfall -> report), prints the summary to stdout
and exports the three report files of PROJECT_BOOK §5 item 8 /
§9.2 item 8 to ``--out-dir`` (default ``artifacts/demo/``).

Frozen demo configuration (written out in the stdout summary
and in the exported report itself):

- Scenario ``S01`` — "full panel, snapshot mid-window"
  (``fixtures/synthetic_40/scenarios.json``): the analysis
  window is the fixture's full window ``[2020-01-01,
  2022-01-01)`` and the static snapshot day is ``2021-01-04``.
  S01 is chosen over the S06 snapshot day (``2020-05-29``)
  named in the task because S01 is the only oracle scenario
  that pairs the full fixture window with a snapshot day, so
  its terminal wealths are checkable against the frozen
  Oracle expectations in ``tests/fixtures/oracle_expected.json``
  to ``1e-12`` (see ``tests/integration/test_run_demo.py``).
- Missing-data policy ``strict`` (the SPEC §7.3 default).
- Annualisation assumption 252 trading days (§7.4) and the
  ``daily_equal_weight_rebalanced`` rule (§7.3).

Status honesty (§9.3): the fixture's static pool contains
members with no return rows before they join, so under the
strict policy this demo's honest status is ``INCOMPLETE``
(mean coverage about 95.38% — see the printed coverage and
the report's ``warnings``). That is the data's property, not
a demo failure: the script exits 0 because the demo ran and
exported, and it never presents ``INCOMPLETE`` as a pass.

No Streamlit server is started (importing ``app`` only reuses
its pure pipeline helpers; ``app.main`` runs solely under
``streamlit run``), no network is used, and no real market
data is touched — the fixture is program-generated synthetic
data. Logs print summary scalars only, never the returns
panel (§12).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

# Resolve the repository layout from this file's location so the
# script runs as ``python scripts/run_demo.py`` with no
# PYTHONPATH set: repo root (for ``app``) and ``src/`` (for the
# ``universe_ghost`` package).
_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

import app as app_module  # noqa: E402  (needs the sys.path fix above)
from universe_ghost.io.csv_loader import (  # noqa: E402
    InputLoadError,
    load_inputs,
)
from universe_ghost.io.report_export import report_hash  # noqa: E402

__all__ = [
    "DEMO_END_DATE",
    "DEMO_POLICY",
    "DEMO_SCENARIO_ID",
    "DEMO_SNAPSHOT_DATE",
    "DEMO_START_DATE",
    "DEFAULT_OUT_DIR",
    "EXPORT_FILE_NAMES",
    "main",
]

#: Frozen demo scenario (see module docstring): S01, full panel.
DEMO_SCENARIO_ID = "S01"
DEMO_START_DATE = date(2020, 1, 1)
DEMO_END_DATE = date(2022, 1, 1)
DEMO_SNAPSHOT_DATE = date(2021, 1, 4)
DEMO_POLICY = "strict"

#: Default export directory, relative to the repository root.
DEFAULT_OUT_DIR = "artifacts/demo"

#: The three exported files (PROJECT_BOOK §5 item 8 / §9.2 item 8).
EXPORT_FILE_NAMES = (
    "analysis_report.json",
    "portfolio_returns.csv",
    "membership_changes.csv",
)


def _pct(value: float) -> str:
    """Format a decimal fraction as a percentage with 4 decimals."""
    return f"{value * 100:.4f}%"


def _pp(value: float) -> str:
    """Format a decimal gap as percentage points with 4 decimals."""
    return f"{value:+.4f} pp"


def main(argv: list[str] | None = None) -> int:
    """Run the synthetic demo and export the report bundle.

    Returns 0 when the demo ran and the three files were
    written; 1 when the fixture failed to load or the analysis
    was rejected (the message goes to stderr and names the
    file / problem, never raw file content).
    """
    parser = argparse.ArgumentParser(
        prog="run_demo.py",
        description=(
            "Run the UniverseGhost synthetic demo (40 securities, "
            "scenario S01: full fixture window, snapshot "
            "2021-01-04, strict policy) and export the report "
            "bundle."
        ),
    )
    parser.add_argument(
        "--out-dir",
        default=DEFAULT_OUT_DIR,
        help=(
            "Export directory for analysis_report.json, "
            "portfolio_returns.csv and membership_changes.csv "
            f"(default: {DEFAULT_OUT_DIR}, relative to the "
            "repository root)."
        ),
    )
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = _REPO_ROOT / out_dir

    paths = app_module.demo_paths()
    try:
        loaded = load_inputs(
            paths["membership"], paths["returns"], paths["manifest"]
        )
        analysis = app_module.run_analysis(
            loaded,
            DEMO_START_DATE,
            DEMO_END_DATE,
            DEMO_SNAPSHOT_DATE,
            DEMO_POLICY,
        )
    except (InputLoadError, ValueError) as exc:
        print(f"run_demo.py: ERROR: {exc}", file=sys.stderr)
        return 1

    report = analysis["report"]
    static = report["static_metrics"]
    pit = report["pit_metrics"]
    gap = report["cagr_gap"]
    coverage = report["coverage_summary"]
    digest = report_hash(report)

    out_dir.mkdir(parents=True, exist_ok=True)
    files = app_module.export_bytes(analysis)
    written: dict[str, Path] = {}
    for name in EXPORT_FILE_NAMES:
        target = out_dir / name
        target.write_bytes(files[name])
        written[name] = target

    print("UniverseGhost demo — synthetic 40-security fixture")
    print(f"Scenario: {DEMO_SCENARIO_ID} (full panel, snapshot mid-window)")
    print(
        "Window: "
        f"[{DEMO_START_DATE.isoformat()}, {DEMO_END_DATE.isoformat()})"
        f"  snapshot date: {DEMO_SNAPSHOT_DATE.isoformat()}"
        f"  missing policy: {DEMO_POLICY}"
    )
    print(
        "Weighting: daily_equal_weight_rebalanced"
        "  annualisation: 252 trading days/year"
        f"  trading days: {report['n_trading_days']}"
    )
    print(f"Static pool terminal wealth: {static['wealth']:.15f}")
    print(f"Static pool cumulative return: {_pct(static['cumulative_return'])}")
    print(f"Static pool CAGR: {_pct(static['cagr'])}")
    print(f"PIT pool terminal wealth: {pit['wealth']:.15f}")
    print(f"PIT pool cumulative return: {_pct(pit['cumulative_return'])}")
    print(f"PIT pool CAGR: {_pct(pit['cagr'])}")
    print(f"CAGR gap (static - PIT): {_pp(gap['cagr_gap_pp'])}")
    print(
        "Cumulative return gap (static - PIT): "
        f"{_pp(gap['cumulative_return_gap_pp'])}"
    )
    print(
        "Terminal wealth ratio - 1 (static / PIT): "
        f"{gap['wealth_ratio_minus_one']:+.6f}"
    )
    print(f"Analysis status: {report['analysis_status']}")
    for warning in report["warnings"]:
        print(f"Warning: {warning}")
    print(
        "Coverage: mean "
        f"{coverage['mean_coverage']:.4%}"
        f"  missing member-days: {coverage['n_missing_member_days']}"
    )
    print("Exported:")
    for name in EXPORT_FILE_NAMES:
        print(f"  {written[name]}")
    print(f"Report hash (SHA-256 of canonical JSON): {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
