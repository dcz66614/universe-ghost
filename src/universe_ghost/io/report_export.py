"""Report export (SPEC 1.0.0).

Implements the T008 export side (IMPLEMENTATION_PLAN §4.5 / §7
P046-T008): build the ``universeghost.report/v1`` JSON report
from a T006 :class:`ComparisonResult` and a T007
:class:`WaterfallResult`, export the portfolio daily-return CSV
and the membership-change CSV, and re-import an export to
reproduce the core results.

Report contents (plan §4.5, required fields):

- ``input_hashes`` — raw-byte SHA-256 of the input files;
- ``analysis_window`` / ``snapshot_date`` — the frozen window
  ``[start_date, end_date)`` and the snapshot day inside it;
- ``membership_summary`` / ``coverage_summary``;
- ``return_basis`` / ``delisting_returns_included``;
- ``static_metrics`` / ``pit_metrics`` / ``cagr_gap`` (joint-day
  figures — see :func:`metrics_from_comparison`, never the
  per-pool series figures);
- ``waterfall_status`` / ``annual_log_wealth_gap`` (§7.5);
- ``assumptions`` / ``warnings`` / ``analysis_status``;
- ``formula_version`` — ``"SPEC 1.0.0 §7"`` (same value the
  independent Oracle records).

Determinism: the report carries no run timestamp and no UI
state, so :func:`report_hash` — the SHA-256 of the canonical
JSON (sorted keys, fixed separators) — is stable for the same
inputs and configuration (PROJECT_BOOK §8.3 / FR-14). Floats
are serialised with ``repr`` precision, so a CSV round-trip
reproduces the core figures to ``<= 1e-12``.

Honest status (PROJECT_BOOK §6.3 / §9.3): when no manifest
was supplied, or the manifest declares
``delisting_returns_included == "unknown"``, the report's
``analysis_status`` is ``DELISTING_RETURN_NOT_VERIFIED`` (once
no more severe status applies) and the warnings say so in
plain language — the result is never described as a complete,
unbiased return. The overall status follows the precedence
``ZERO_WEALTH > INCOMPLETE > PARTIAL_COVERAGE >
DELISTING_RETURN_NOT_VERIFIED > READY``; every caveat that
does not win the single status slot is still listed in
``warnings``, so no signal is lost.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from datetime import date
from pathlib import Path

from universe_ghost.core.membership import MembershipChange
from universe_ghost.core.metrics import (
    Metrics,
    MetricsComparison,
    compare_metrics_from_comparison,
    metrics_from_comparison,
)
from universe_ghost.core.portfolio import ComparisonResult
from universe_ghost.core.waterfall import WaterfallResult
from universe_ghost.domain.models import EventType
from universe_ghost.domain.schemas import InputManifest
from universe_ghost.io.csv_loader import sha256_file

__all__ = [
    "FORMULA_VERSION",
    "REPORT_SCHEMA_ID",
    "REQUIRED_REPORT_FIELDS",
    "build_report",
    "canonical_report_json",
    "export_membership_changes_csv",
    "export_portfolio_returns_csv",
    "export_report_bundle",
    "export_report_json",
    "load_portfolio_returns_csv",
    "load_report_json",
    "report_hash",
    "validate_report_schema",
    "verify_round_trip",
]#: The report schema identifier (IMPLEMENTATION_PLAN §4.5).
REPORT_SCHEMA_ID = "universeghost.report/v1"

#: Formula version recorded in every report — the same value
#: the independent Oracle writes (``tests/oracle/ug_oracle.py``).
FORMULA_VERSION = "SPEC 1.0.0 §7"

#: Required top-level fields of a ``universeghost.report/v1``
#: report (IMPLEMENTATION_PLAN §4.5).
REQUIRED_REPORT_FIELDS: tuple[str, ...] = (
    "schema",
    "input_hashes",
    "analysis_window",
    "snapshot_date",
    "membership_summary",
    "coverage_summary",
    "return_basis",
    "delisting_returns_included",
    "static_metrics",
    "pit_metrics",
    "cagr_gap",
    "waterfall_status",
    "annual_log_wealth_gap",
    "assumptions",
    "warnings",
    "analysis_status",
    "formula_version",
)

#: Annualisation assumption (PROJECT_BOOK §7.4, frozen).
ANNUALISATION_DAYS = 252

#: Analysis statuses (PROJECT_BOOK §9.3).
STATUS_READY = "READY"
STATUS_INCOMPLETE = "INCOMPLETE"
STATUS_PARTIAL_COVERAGE = "PARTIAL_COVERAGE"
STATUS_ZERO_WEALTH = "ZERO_WEALTH"
STATUS_DELISTING_NOT_VERIFIED = "DELISTING_RETURN_NOT_VERIFIED"


def _iso(value: date | str) -> str:
    """Normalise a date or ISO string to an ISO string."""
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _metrics_dict(metrics: Metrics) -> dict:
    """Serialise one pool's §7.4 metrics (joint-day figures)."""
    return {
        "wealth": metrics.wealth,
        "cumulative_return": metrics.cumulative_return,
        "cagr": metrics.cagr,
        "n_trading_days": metrics.n_trading_days,
        "annualisation_days": metrics.annualisation_days,
    }


def _cagr_gap_dict(gaps: MetricsComparison) -> dict:
    """Serialise the static-minus-PIT gaps (§7.4)."""
    return {
        "cagr_gap_pp": gaps.cagr_gap_pp,
        "cumulative_return_gap_pp": gaps.cumulative_return_gap_pp,
        "wealth_ratio_minus_one": gaps.wealth_ratio_minus_one,
    }


def _membership_summary(events) -> dict:
    """Summarise the membership events behind the analysis.

    ``events`` is the loaded ``MembershipEvent`` list (file
    order); when ``None`` the event counts are unknown and are
    reported as ``None`` — the symbol count is then derived
    from the comparison instead (see :func:`build_report`).
    """
    if events is None:
        return {
            "n_events": None,
            "n_symbols": None,
            "n_intervals": None,
            "n_add": None,
            "n_reentry": None,
            "n_remove": None,
            "n_delist": None,
            "first_valid_from": None,
            "last_valid_from": None,
        }
    events = list(events)
    counts = {event_type: 0 for event_type in EventType}
    for event in events:
        counts[event.event_type] += 1
    symbols = {event.symbol for event in events}
    dates = [event.valid_from for event in events]
    return {
        "n_events": len(events),
        "n_symbols": len(symbols),
        "n_intervals": counts[EventType.ADD] + counts[EventType.REENTRY],
        "n_add": counts[EventType.ADD],
        "n_reentry": counts[EventType.REENTRY],
        "n_remove": counts[EventType.REMOVE],
        "n_delist": counts[EventType.DELIST],
        "first_valid_from": _iso(min(dates)) if dates else None,
        "last_valid_from": _iso(max(dates)) if dates else None,
    }


def _coverage_summary(comparison: ComparisonResult) -> dict:
    """Summarise return coverage over the joint days (§7.3)."""
    return {
        "mean_coverage": comparison.mean_coverage,
        "n_missing_member_days": len(comparison.missing_detail),
        "missing_detail": [
            {
                "date": _iso(entry.date),
                "pool": entry.pool,
                "missing": list(entry.missing),
            }
            for entry in comparison.missing_detail
        ],
    }


def _resolve_analysis_status(
    comparison: ComparisonResult,
    waterfall: WaterfallResult,
    delisting_verified: bool,
) -> tuple[str, list[str]]:
    """Pick the single overall status and the caveat warnings.

    Precedence: ``ZERO_WEALTH`` (a pool's wealth went to zero —
    no finite log gap exists) > ``INCOMPLETE`` (strict mode +
    missing member-days) > ``PARTIAL_COVERAGE`` (explicit
    ``exclude_missing`` + missing member-days) >
    ``DELISTING_RETURN_NOT_VERIFIED`` (no manifest, or the
    manifest does not confirm delisting returns) > ``READY``.
    Every caveat is also written to ``warnings``, including the
    ones that lose the status slot.
    """
    warnings: list[str] = []
    if waterfall.status == STATUS_ZERO_WEALTH:
        warnings.append(
            "ZERO_WEALTH: a portfolio daily return of -100% occurred "
            f"on {waterfall.zero_wealth_date}; wealth went to zero "
            "and no finite log-wealth difference exists. Only the "
            "cumulative-return results are defined."
        )
        return STATUS_ZERO_WEALTH, warnings
    if comparison.status == STATUS_INCOMPLETE:
        warnings.append(
            "INCOMPLETE: under the strict missing-data policy, "
            "member-days without a return make this analysis "
            "incomplete. The figures below are the eligible-member "
            "arithmetic only and must not be presented as a "
            "completeness-passed conclusion; missing returns were "
            "never replaced by 0."
        )
    elif comparison.status == STATUS_PARTIAL_COVERAGE:
        warnings.append(
            "PARTIAL_COVERAGE: member-days without a return were "
            "excluded under the explicit exclude_missing policy. "
            "Coverage is reported in coverage_summary; missing "
            "returns were never replaced by 0."
        )
    if not delisting_verified:
        warnings.append(
            "DELISTING_RETURN_NOT_VERIFIED: the completeness of "
            "delisting returns is not verified (no manifest was "
            "supplied, or it declares delisting_returns_included "
            "as unknown). The results must not be described as "
            "complete unbiased returns."
        )
    if comparison.status == STATUS_INCOMPLETE:
        return STATUS_INCOMPLETE, warnings
    if comparison.status == STATUS_PARTIAL_COVERAGE:
        return STATUS_PARTIAL_COVERAGE, warnings
    if not delisting_verified:
        return STATUS_DELISTING_NOT_VERIFIED, warnings
    return STATUS_READY, warnings


def build_report(
    comparison: ComparisonResult,
    waterfall: WaterfallResult,
    input_hashes: dict,
    *,
    start_date,
    end_date,
    snapshot_date,
    manifest: InputManifest | None = None,
    membership_events=None,
    missing_policy: str | None = None,
    extra_warnings: list[str] | None = None,
    extra_assumptions: dict | None = None,
) -> dict:
    """Build a ``universeghost.report/v1`` report dict.

    ``comparison`` is the T006 :class:`ComparisonResult` and
    ``waterfall`` the T007 :class:`WaterfallResult` for the same
    analysis; ``input_hashes`` maps file names to raw-byte
    SHA-256 digests (``manifest.json`` may map to ``None``).
    ``start_date`` / ``end_date`` are the analysis window
    ``[start_date, end_date)`` and ``snapshot_date`` the static
    snapshot day inside it. ``manifest`` is the validated
    :class:`InputManifest` or ``None`` when no manifest was
    supplied. ``membership_events`` is the loaded event list
    (used for ``membership_summary``; ``None`` leaves the event
    counts unknown). ``missing_policy`` defaults to the
    comparison's own policy. All metrics are the joint-day
    figures from :func:`metrics_from_comparison`.
    """
    if not isinstance(comparison, ComparisonResult):
        raise ValueError(
            "comparison must be a ComparisonResult, got "
            f"{type(comparison).__name__}"
        )
    if not isinstance(waterfall, WaterfallResult):
        raise ValueError(
            "waterfall must be a WaterfallResult, got "
            f"{type(waterfall).__name__}"
        )
    if not isinstance(input_hashes, dict) or not input_hashes:
        raise ValueError("input_hashes must be a non-empty mapping")

    static_metrics, pit_metrics = metrics_from_comparison(comparison)
    gaps = compare_metrics_from_comparison(comparison)
    policy = missing_policy or comparison.static.missing_policy

    if manifest is None:
        return_basis: str | None = None
        delisting_included: bool | str = "unknown"
    else:
        return_basis = manifest.return_basis
        delisting_included = manifest.delisting_returns_included
    delisting_verified = delisting_included is True

    status, warnings = _resolve_analysis_status(
        comparison, waterfall, delisting_verified
    )
    if extra_warnings:
        warnings.extend(extra_warnings)

    summary = _membership_summary(membership_events)
    if summary["n_symbols"] is None:
        symbols: set[str] = set()
        for row in comparison.daily:
            symbols.update(row.pit_members)
            symbols.update(row.static_members)
        summary["n_symbols"] = len(symbols)

    assumptions: dict = {
        "annualisation_days": ANNUALISATION_DAYS,
        "weighting": "daily_equal_weight_rebalanced",
        "missing_policy": policy,
        "return_basis": return_basis,
        "currency": manifest.currency if manifest is not None else None,
        "formula": (
            "wealth = prod(1 + r_t); cumulative = wealth - 1; "
            "CAGR = wealth ** (252 / N) - 1; annual log-wealth gap "
            "D_y = sum_t in y (ln(1 + r_static,t) - ln(1 + r_pit,t))"
        ),
        "transaction_costs": "none modelled",
        "note": (
            "Diagnosis under the stated assumptions, not a "
            "correction of true strategy returns."
        ),
    }
    if extra_assumptions:
        assumptions.update(extra_assumptions)

    return {
        "schema": REPORT_SCHEMA_ID,
        "input_hashes": dict(input_hashes),
        "analysis_window": {
            "start_date": _iso(start_date),
            "end_date": _iso(end_date),
        },
        "snapshot_date": _iso(snapshot_date),
        "membership_summary": summary,
        "coverage_summary": _coverage_summary(comparison),
        "return_basis": return_basis,
        "delisting_returns_included": delisting_included,
        "static_metrics": _metrics_dict(static_metrics),
        "pit_metrics": _metrics_dict(pit_metrics),
        "cagr_gap": _cagr_gap_dict(gaps),
        "waterfall_status": waterfall.status,
        "annual_log_wealth_gap": {
            str(year): value
            for year, value in sorted(
                waterfall.annual_log_wealth_gap.items()
            )
        },
        "total_log_wealth_gap": waterfall.total_log_wealth_gap,
        "wealth_ratio_minus_one": waterfall.wealth_ratio_minus_one,
        "zero_wealth_date": (
            _iso(waterfall.zero_wealth_date)
            if waterfall.zero_wealth_date is not None
            else None
        ),
        "n_trading_days": comparison.n_trading_days,
        "window_dates": comparison.window_dates,
        "assumptions": assumptions,
        "warnings": warnings,
        "analysis_status": status,
        "formula_version": FORMULA_VERSION,
    }


def validate_report_schema(report: dict) -> list[str]:
    """Check a report dict against the ``v1`` contract.

    Returns the list of problems (empty when valid): missing
    required fields, a wrong ``schema`` id, a wrong
    ``formula_version``, and type problems in the fields the
    importer relies on. This is a structural check only — it
    does not recompute any figure (see :func:`verify_round_trip`
    for that).
    """
    problems: list[str] = []
    if not isinstance(report, dict):
        return ["report must be a JSON object"]
    for field in REQUIRED_REPORT_FIELDS:
        if field not in report:
            problems.append(f"missing required field: {field}")
    if report.get("schema") != REPORT_SCHEMA_ID:
        problems.append(
            f"schema must be {REPORT_SCHEMA_ID!r}, got "
            f"{report.get('schema')!r}"
        )
    if report.get("formula_version") != FORMULA_VERSION:
        problems.append(
            f"formula_version must be {FORMULA_VERSION!r}, got "
            f"{report.get('formula_version')!r}"
        )
    hashes = report.get("input_hashes")
    if hashes is not None and not isinstance(hashes, dict):
        problems.append("input_hashes must be an object")
    window = report.get("analysis_window")
    if window is not None:
        if not isinstance(window, dict):
            problems.append("analysis_window must be an object")
        else:
            for key in ("start_date", "end_date"):
                if key not in window:
                    problems.append(
                        f"analysis_window missing {key!r}"
                    )
    for key in ("static_metrics", "pit_metrics"):
        metrics = report.get(key)
        if metrics is not None and not isinstance(metrics, dict):
            problems.append(f"{key} must be an object")
    if report.get("cagr_gap") is not None and not isinstance(
        report.get("cagr_gap"), dict
    ):
        problems.append("cagr_gap must be an object")
    annual = report.get("annual_log_wealth_gap")
    if annual is not None and not isinstance(annual, dict):
        problems.append("annual_log_wealth_gap must be an object")
    if report.get("warnings") is not None and not isinstance(
        report.get("warnings"), list
    ):
        problems.append("warnings must be a list")
    return problems


def canonical_report_json(report: dict) -> str:
    """The canonical JSON text of a report (deterministic bytes).

    Sorted keys, ``", "``/``": "`` separators at indent 2,
    UTF-8, trailing newline. Two reports built from the same
    inputs and configuration serialise to identical text.
    """
    return json.dumps(
        report, indent=2, sort_keys=True, ensure_ascii=False
    ) + "\n"


def report_hash(report: dict) -> str:
    """SHA-256 of the canonical report JSON (§8.3 / FR-14).

    The report contains no run timestamp and no UI state, so
    the hash is stable for the same inputs and configuration.
    """
    return hashlib.sha256(
        canonical_report_json(report).encode("utf-8")
    ).hexdigest()


def export_report_json(report: dict, path: str | Path) -> Path:
    """Write a report as canonical JSON; returns the path."""
    problems = validate_report_schema(report)
    if problems:
        raise ValueError(
            "refusing to export an invalid report: "
            + "; ".join(problems)
        )
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(canonical_report_json(report), encoding="utf-8")
    return target


def load_report_json(path: str | Path) -> dict:
    """Read and schema-check an exported report JSON file."""
    target = Path(path)
    try:
        text = target.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ValueError(f"report file not found: {target}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"report file is not valid UTF-8: {target}"
        ) from exc
    try:
        report = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"report file is not valid JSON: {target} ({exc})"
        ) from exc
    problems = validate_report_schema(report)
    if problems:
        raise ValueError(
            "report fails schema validation: " + "; ".join(problems)
        )
    return report


def _format_float(value: float | None) -> str:
    """CSV cell for a float: full ``repr`` precision, else empty."""
    if value is None:
        return ""
    return repr(float(value))


def export_portfolio_returns_csv(
    comparison: ComparisonResult, path: str | Path
) -> Path:
    """Write the joint daily-return table (§9.2 item 8).

    Columns: ``date, pit_daily_return, static_daily_return,
    pit_wealth, static_wealth, pit_members, static_members,
    pit_eligible_count, static_eligible_count``. Member lists
    are ``;``-joined (a member list is one cell). Undefined
    returns / wealths (a one-sided undefined day) are empty
    cells — never 0. Floats are written at full ``repr``
    precision so a re-import reproduces the figures.
    """
    if not isinstance(comparison, ComparisonResult):
        raise ValueError(
            "comparison must be a ComparisonResult, got "
            f"{type(comparison).__name__}"
        )
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "date",
                "pit_daily_return",
                "static_daily_return",
                "pit_wealth",
                "static_wealth",
                "pit_members",
                "static_members",
                "pit_eligible_count",
                "static_eligible_count",
            ]
        )
        for row in comparison.daily:
            writer.writerow(
                [
                    row.date.isoformat(),
                    _format_float(row.pit_daily_return),
                    _format_float(row.static_daily_return),
                    _format_float(row.pit_wealth),
                    _format_float(row.static_wealth),
                    ";".join(row.pit_members),
                    ";".join(row.static_members),
                    row.pit_eligible_count,
                    row.static_eligible_count,
                ]
            )
    return target


def load_portfolio_returns_csv(
    path: str | Path,
) -> list[dict]:
    """Re-import an exported portfolio-returns CSV.

    Returns one dict per row with ``date`` (``datetime.date``),
    the four float-or-``None`` figures, the two member tuples
    and the two eligible counts. A malformed row raises
    ``ValueError`` naming the file and the line.
    """
    target = Path(path)
    expected = [
        "date",
        "pit_daily_return",
        "static_daily_return",
        "pit_wealth",
        "static_wealth",
        "pit_members",
        "static_members",
        "pit_eligible_count",
        "static_eligible_count",
    ]
    rows: list[dict] = []
    try:
        handle = target.open("r", encoding="utf-8", newline="")
    except FileNotFoundError as exc:
        raise ValueError(
            f"portfolio returns file not found: {target}"
        ) from exc
    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != expected:
            raise ValueError(
                f"{target.name}: unexpected header "
                f"{reader.fieldnames!r}, expected {expected!r}"
            )
        for row in reader:
            line = reader.line_num
            try:
                parsed_date = date.fromisoformat(row["date"])
            except ValueError as exc:
                raise ValueError(
                    f"{target.name} line {line}: bad date "
                    f"{row['date']!r}"
                ) from exc

            def _float(cell: str) -> float | None:
                if cell == "":
                    return None
                try:
                    value = float(cell)
                except ValueError as exc:
                    raise ValueError(
                        f"{target.name} line {line}: bad number "
                        f"{cell!r}"
                    ) from exc
                if not math.isfinite(value):
                    raise ValueError(
                        f"{target.name} line {line}: non-finite "
                        "number"
                    )
                return value

            def _members(cell: str) -> tuple[str, ...]:
                if cell == "":
                    return ()
                return tuple(cell.split(";"))

            rows.append(
                {
                    "date": parsed_date,
                    "pit_daily_return": _float(
                        row["pit_daily_return"]
                    ),
                    "static_daily_return": _float(
                        row["static_daily_return"]
                    ),
                    "pit_wealth": _float(row["pit_wealth"]),
                    "static_wealth": _float(row["static_wealth"]),
                    "pit_members": _members(row["pit_members"]),
                    "static_members": _members(
                        row["static_members"]
                    ),
                    "pit_eligible_count": int(
                        row["pit_eligible_count"]
                    ),
                    "static_eligible_count": int(
                        row["static_eligible_count"]
                    ),
                }
            )
    return rows


def export_membership_changes_csv(
    timeline, path: str | Path
) -> Path:
    """Write the membership-change (entry/exit) table (§9.2 item 6).

    ``timeline`` is the T004 :func:`build_membership_timeline`
    output (a list of :class:`MembershipChange`). Columns:
    ``date, symbol, event_type, members_before, members_after,
    source_row`` — the source row is the 1-based position of
    the event in the input file, so the table stays auditable
    against the CSV.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    changes = list(timeline)
    for change in changes:
        if not isinstance(change, MembershipChange):
            raise ValueError(
                "timeline entries must be MembershipChange, got "
                f"{type(change).__name__}"
            )
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "date",
                "symbol",
                "event_type",
                "members_before",
                "members_after",
                "source_row",
            ]
        )
        for change in changes:
            writer.writerow(
                [
                    change.date.isoformat(),
                    change.symbol,
                    change.event_type.value,
                    change.members_before,
                    change.members_after,
                    change.source_row,
                ]
            )
    return target


def verify_round_trip(report: dict, portfolio_rows: list[dict]) -> list[str]:
    """Recompute the core figures from re-imported CSV rows.

    Compounds wealth and CAGR for both pools from the joint
    daily returns in ``portfolio_rows`` (the
    :func:`load_portfolio_returns_csv` output) and compares
    them with the report's ``static_metrics`` / ``pit_metrics``
    / ``cagr_gap`` / ``annual_log_wealth_gap`` / ``total_log_
    wealth_gap`` at an absolute tolerance of ``1e-12`` (CAGR
    at a relative tolerance of ``1e-12``, matching the T006/T007
    parity convention — the ``252 / N`` exponent amplifies
    1-ulp wealth differences). Returns the list of mismatches
    (empty when the export reproduces the core results). Days
    on which either pool's return is undefined are skipped, as
    in the joint-day rule (§7.2). A zero wealth (``-100%`` day)
    makes the log-wealth gap undefined: the check then requires
    the report's waterfall fields to be empty / ``None``.
    """
    problems: list[str] = []
    tol = 1e-12

    def _close(name: str, got, want) -> None:
        if got is None and want is None:
            return
        if got is None or want is None:
            problems.append(f"{name}: report {want!r} vs recomputed {got!r}")
            return
        if abs(got - want) > tol:
            problems.append(
                f"{name}: report {want!r} vs recomputed {got!r}"
            )

    def _close_rel(name: str, got, want) -> None:
        if got is None and want is None:
            return
        if got is None or want is None:
            problems.append(f"{name}: report {want!r} vs recomputed {got!r}")
            return
        scale = max(1.0, abs(want))
        if abs(got - want) > tol * scale:
            problems.append(
                f"{name}: report {want!r} vs recomputed {got!r}"
            )

    wealth_static = 1.0
    wealth_pit = 1.0
    n_days = 0
    zero_wealth = False
    annual: dict[int, float] = {}
    for row in portfolio_rows:
        pit_return = row["pit_daily_return"]
        static_return = row["static_daily_return"]
        if pit_return is None or static_return is None:
            continue
        n_days += 1
        if pit_return == -1.0 or static_return == -1.0:
            zero_wealth = True
            wealth_pit *= 1.0 + pit_return
            wealth_static *= 1.0 + static_return
            continue
        wealth_pit *= 1.0 + pit_return
        wealth_static *= 1.0 + static_return
        gap = math.log(1.0 + static_return) - math.log(1.0 + pit_return)
        annual[row["date"].year] = annual.get(row["date"].year, 0.0) + gap

    if n_days == 0:
        want_static = want_pit = None
    else:
        want_static = {
            "wealth": wealth_static,
            "cumulative_return": wealth_static - 1.0,
            "cagr": wealth_static ** (ANNUALISATION_DAYS / n_days) - 1.0,
            "n_trading_days": n_days,
        }
        want_pit = {
            "wealth": wealth_pit,
            "cumulative_return": wealth_pit - 1.0,
            "cagr": wealth_pit ** (ANNUALISATION_DAYS / n_days) - 1.0,
            "n_trading_days": n_days,
        }
    for pool, want in (
        ("static_metrics", want_static),
        ("pit_metrics", want_pit),
    ):
        got = report.get(pool) or {}
        if want is None:
            for key in ("wealth", "cumulative_return", "cagr"):
                _close(f"{pool}.{key}", got.get(key), None)
            if got.get("n_trading_days") != 0:
                problems.append(
                    f"{pool}.n_trading_days: report "
                    f"{got.get('n_trading_days')!r} vs recomputed 0"
                )
            continue
        _close(f"{pool}.wealth", got.get("wealth"), want["wealth"])
        _close(
            f"{pool}.cumulative_return",
            got.get("cumulative_return"),
            want["cumulative_return"],
        )
        _close_rel(f"{pool}.cagr", got.get("cagr"), want["cagr"])
        if got.get("n_trading_days") != n_days:
            problems.append(
                f"{pool}.n_trading_days: report "
                f"{got.get('n_trading_days')!r} vs recomputed {n_days}"
            )

    if want_static is None or want_pit is None:
        want_gap = want_cum_gap = want_ratio = None
    else:
        want_gap = (want_static["cagr"] - want_pit["cagr"]) * 100.0
        want_cum_gap = (
            want_static["cumulative_return"]
            - want_pit["cumulative_return"]
        ) * 100.0
        want_ratio = (
            None
            if wealth_static == 0.0 or wealth_pit == 0.0
            else wealth_static / wealth_pit - 1.0
        )
    gap = report.get("cagr_gap") or {}
    _close_rel("cagr_gap.cagr_gap_pp", gap.get("cagr_gap_pp"), want_gap)
    _close(
        "cagr_gap.cumulative_return_gap_pp",
        gap.get("cumulative_return_gap_pp"),
        want_cum_gap,
    )
    _close(
        "cagr_gap.wealth_ratio_minus_one",
        gap.get("wealth_ratio_minus_one"),
        want_ratio,
    )

    if zero_wealth:
        if report.get("annual_log_wealth_gap") not in ({}, None):
            problems.append(
                "annual_log_wealth_gap must be empty under ZERO_WEALTH"
            )
        _close(
            "total_log_wealth_gap",
            report.get("total_log_wealth_gap"),
            None,
        )
        _close(
            "wealth_ratio_minus_one",
            report.get("wealth_ratio_minus_one"),
            None,
        )
    else:
        got_annual = report.get("annual_log_wealth_gap") or {}
        got_years = {int(year) for year in got_annual}
        if got_years != set(annual):
            problems.append(
                "annual_log_wealth_gap years: report "
                f"{sorted(got_years)} vs recomputed "
                f"{sorted(annual)}"
            )
        else:
            for year, value in annual.items():
                _close(
                    f"annual_log_wealth_gap[{year}]",
                    got_annual.get(str(year)),
                    value,
                )
        total = 0.0
        for year in sorted(annual):
            total += annual[year]
        _close(
            "total_log_wealth_gap",
            report.get("total_log_wealth_gap"),
            total if n_days else None,
        )
        _close(
            "wealth_ratio_minus_one",
            report.get("wealth_ratio_minus_one"),
            (math.exp(total) - 1.0) if n_days else None,
        )
    return problems


def export_report_bundle(
    comparison: ComparisonResult,
    waterfall: WaterfallResult,
    input_hashes: dict,
    out_dir: str | Path,
    *,
    start_date,
    end_date,
    snapshot_date,
    manifest: InputManifest | None = None,
    membership_events=None,
    timeline=None,
    missing_policy: str | None = None,
) -> dict:
    """Export the full bundle: report JSON + two CSVs.

    Writes ``analysis_report.json``,
    ``portfolio_returns.csv`` and ``membership_changes.csv``
    into ``out_dir`` (created if needed) and returns a dict of
    the written paths and their SHA-256 digests. ``timeline``
    is the T004 membership timeline; when ``None`` the
    membership-changes CSV is skipped (the key maps to
    ``None``). The returned report dict is included under
    ``"report"``.
    """
    report = build_report(
        comparison,
        waterfall,
        input_hashes,
        start_date=start_date,
        end_date=end_date,
        snapshot_date=snapshot_date,
        manifest=manifest,
        membership_events=membership_events,
        missing_policy=missing_policy,
    )
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    report_path = export_report_json(report, out / "analysis_report.json")
    returns_path = export_portfolio_returns_csv(
        comparison, out / "portfolio_returns.csv"
    )
    changes_path = None
    if timeline is not None:
        changes_path = export_membership_changes_csv(
            timeline, out / "membership_changes.csv"
        )
    return {
        "report": report,
        "analysis_report.json": str(report_path),
        "portfolio_returns.csv": str(returns_path),
        "membership_changes.csv": (
            str(changes_path) if changes_path is not None else None
        ),
        "sha256": {
            "analysis_report.json": sha256_file(report_path),
            "portfolio_returns.csv": sha256_file(returns_path),
            "membership_changes.csv": (
                sha256_file(changes_path)
                if changes_path is not None
                else None
            ),
        },
    }
