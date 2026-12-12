#!/usr/bin/env python3
"""T012 per-scenario Oracle parity report (P046).

Runs the production pipeline over each of the 30 deterministic
scenarios in ``tests/fixtures/scenarios.json`` and compares every
checked quantity against ``tests/fixtures/oracle_expected.json``
at absolute tolerance 1e-12 (PROJECT_BOOK §8.3 / §14.1).

Expected values come ONLY from ``oracle_expected.json``; this
script never imports Oracle code (``ug_oracle``). Input parsing
uses the standard library only, mirroring
``tests/oracle/test_portfolio_parity.py``.

Usage (from the repo root, with the project venv)::

    PYTHONPATH=src <venv>/bin/python scripts/t012_parity_report.py

Exit code 0 means all 30 scenarios match within 1e-12.
Prints one line per scenario plus a summary.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_ROOT / "fixtures" / "synthetic_40"
EXPECTED_PATH = REPO_ROOT / "tests" / "fixtures" / "oracle_expected.json"
TOL = 1e-12

sys.path.insert(0, str(REPO_ROOT / "src"))

from universe_ghost.core.membership import universe_at  # noqa: E402
from universe_ghost.core.portfolio import analyse_static_vs_pit  # noqa: E402
from universe_ghost.domain.models import MembershipEvent  # noqa: E402


def _load_expected() -> dict:
    with open(EXPECTED_PATH, encoding="utf-8") as h:
        return json.load(h)


def _load_scenarios() -> list[dict]:
    with open(FIXTURES_DIR / "scenarios.json", encoding="utf-8") as h:
        return json.load(h)["scenarios"]


def _load_inputs():
    intervals = []
    with open(FIXTURES_DIR / "universe_membership.csv",
              newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            intervals.append(MembershipEvent.model_validate({
                "symbol": row["symbol"],
                "valid_from": row["valid_from"],
                "valid_to": row["valid_to"] or None,
                "event_type": row["event_type"],
            }))
    panel = {}
    with open(FIXTURES_DIR / "returns.csv",
              newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            panel[(date.fromisoformat(row["date"]), row["symbol"])] = (
                float(row["total_return"])
            )
    return intervals, panel


def _num_err(got, expected) -> float:
    """Absolute error for one numeric field; inf on a None mismatch."""
    if expected is None:
        return 0.0 if got is None else math.inf
    if got is None:
        return math.inf
    return abs(float(got) - float(expected))


def main() -> int:
    payload = _load_expected()
    scenarios = _load_scenarios()
    intervals, panel = _load_inputs()
    scalar_fields = (
        "static_wealth", "pit_wealth",
        "static_cumulative_return", "pit_cumulative_return",
        "static_cagr", "pit_cagr", "cagr_gap_pp",
        "cumulative_return_gap_pp", "wealth_ratio_minus_one",
        "mean_coverage",
    )
    print("scenario policy status          complete days max_abs_err verdict")
    n_pass = 0
    worst = 0.0
    worst_scenario = None
    for scenario in scenarios:
        sid = scenario["scenario_id"]
        expected = payload["scenarios"][sid]
        result = analyse_static_vs_pit(
            intervals, panel,
            scenario["start_date"], scenario["end_date"],
            scenario["snapshot_date"], scenario["missing_policy"],
        )
        max_err = 0.0
        problems: list[str] = []
        if result.status != expected["status"]:
            problems.append(
                f"status {result.status!r} != {expected['status']!r}")
        if result.complete != expected["complete"]:
            problems.append("complete flag differs")
        if sorted(universe_at(
                date.fromisoformat(scenario["snapshot_date"]),
                intervals)) != expected["static_members"]:
            problems.append("static_members differ")
        if result.n_trading_days != expected["n_trading_days"]:
            problems.append("n_trading_days differs")
        for field in scalar_fields:
            err = _num_err(getattr(result, field), expected[field])
            max_err = max(max_err, err)
            if err > TOL:
                problems.append(f"{field} err={err:.3e}")
        if len(result.daily) != len(expected["daily"]):
            problems.append("daily row count differs")
        for row, exp_row in zip(result.daily, expected["daily"]):
            if list(row.pit_members) != exp_row["pit_members"]:
                problems.append(f"{exp_row['date']} pit_members differ")
                break
            if list(row.static_members) != expected["static_members"]:
                problems.append(f"{exp_row['date']} static_members differ")
                break
            for field in ("pit_daily_return", "static_daily_return",
                          "pit_wealth", "static_wealth"):
                err = _num_err(getattr(row, field), exp_row[field])
                max_err = max(max_err, err)
                if err > TOL:
                    problems.append(
                        f"{exp_row['date']} {field} err={err:.3e}")
                    break
            if row.pit_eligible_count != exp_row["pit_eligible_count"]:
                problems.append(f"{exp_row['date']} pit_eligible differs")
                break
            if row.static_eligible_count != exp_row["static_eligible_count"]:
                problems.append(
                    f"{exp_row['date']} static_eligible differs")
                break
            if list(row.pit_missing) != exp_row["pit_missing"]:
                problems.append(f"{exp_row['date']} pit_missing differs")
                break
            if list(row.static_missing) != exp_row["static_missing"]:
                problems.append(
                    f"{exp_row['date']} static_missing differs")
                break
        verdict = "PASS" if not problems and max_err <= TOL else "FAIL"
        if verdict == "PASS":
            n_pass += 1
        if max_err > worst:
            worst, worst_scenario = max_err, sid
        print(f"{sid} {scenario['missing_policy']:<15} "
              f"{result.status:<18} {str(result.complete):<8} "
              f"{result.n_trading_days:>4} {max_err:.3e} {verdict}"
              + (f"  -- {'; '.join(problems)}" if problems else ""))
    print(f"parity: {n_pass}/30 scenarios PASS at tol 1e-12; "
          f"worst max_abs_err={worst:.3e} ({worst_scenario})")
    return 0 if n_pass == 30 else 1


if __name__ == "__main__":
    sys.exit(main())
