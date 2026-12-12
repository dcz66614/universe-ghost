"""Independent Oracle for P046 UniverseGhost (SPEC 1.0.0, PROJECT_BOOK §7).

Deliberately the simplest possible implementation: plain ``for`` loops
over raw CSV rows, Python standard library only (``csv``, ``json``,
``math``, ``hashlib``, ``datetime``). It reads the raw fixture files
directly and computes, per scenario:

* the daily point-in-time member set ``U(t)`` (§7.1, half-open
  ``[valid_from, valid_to)`` — ``valid_from`` inclusive, ``valid_to``
  exclusive; only ``ADD``/``REENTRY`` rows define intervals),
* the fixed static pool ``U(snapshot_date)`` (§7.2),
* the equal-weight daily-rebalanced return of each pool (§7.3),
* cumulative wealth, cumulative return and CAGR (§7.4, 252 trading
  days per year),
* the annual log-wealth-gap waterfall (§7.5).

INDEPENDENCE: this module never imports, calls, copies or reads any
code under ``src/universe_ghost/core/`` (or any other production
module). Its only inputs are the frozen spec formulae and the raw
``fixtures/synthetic_40/`` CSV/JSON files. It does not use pandas,
NumPy, DuckDB or any production helper — not even the production
interval index or ``universe_at``.

Missing-data semantics (§7.3, §13.3 of the spec):

* A pool member with no return row on a date is *missing*, never 0.
  The daily return is the mean over the eligible members
  ``E(p, t)`` — members that both belong to the pool and have a
  return row that day.
* ``strict`` (default): if any pool member is missing a return on any
  window date, the analysis status is ``INCOMPLETE`` and the summary
  metrics are flagged ``complete: false`` — they are the
  eligible-member arithmetic, provided for parity checking only, and
  must NOT be presented as a completeness-passed conclusion.
* ``exclude_missing``: the same eligible-member arithmetic, but the
  status is ``PARTIAL_COVERAGE`` and per-day coverage is reported.
* If no member of a pool has a return on a date, that day's return is
  ``null`` and the scenario is ``INCOMPLETE`` (the wealth product
  cannot be formed).

ZERO_WEALTH (§7.5): if either pool's daily return is exactly ``-1.0``
its wealth becomes 0; the log-wealth gap is then undefined, so
``waterfall_status`` is ``ZERO_WEALTH`` and every log-gap value
(annual and total) is ``null``. Cumulative wealth / cumulative return
are still reported.

Usage (from the repository root)::

    python tests/oracle/ug_oracle.py \
        --fixtures fixtures/synthetic_40 \
        --out tests/fixtures/oracle_expected.json

All output numbers are plain Python floats (full ``repr`` precision,
no rounding) so a production implementation can be compared with an
absolute tolerance of ``1e-12``.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from datetime import date
from pathlib import Path

FORMULA_VERSION = "SPEC 1.0.0 §7"
ANNUALISATION_DAYS = 252
MEMBERSHIP_EVENT_TYPES = ("ADD", "REENTRY", "REMOVE", "DELIST")
INTERVAL_EVENT_TYPES = ("ADD", "REENTRY")


# ---------------------------------------------------------------------------
# Raw input loading (csv module only; no production loader, no pandas).
# ---------------------------------------------------------------------------

def parse_iso_date(text):
    """Parse an ISO ``YYYY-MM-DD`` date; empty string means open-ended."""
    text = (text or "").strip()
    if not text:
        return None
    year, month, day = text.split("-")
    return date(int(year), int(month), int(day))


def load_membership(path):
    """Return the raw membership rows as a list of plain dicts.

    Each row: ``symbol`` (str), ``valid_from`` (date),
    ``valid_to`` (date or None), ``event_type`` (str).
    """
    rows = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                {
                    "symbol": row["symbol"].strip(),
                    "valid_from": parse_iso_date(row["valid_from"]),
                    "valid_to": parse_iso_date(row["valid_to"]),
                    "event_type": row["event_type"].strip(),
                }
            )
    return rows


def load_returns(path):
    """Return ``(returns, dates)`` where ``returns`` maps
    ``(date, symbol) -> float`` and ``dates`` is the sorted list of
    distinct trading dates present in the panel (SPEC §6.4: the panel's
    own dates are the analysis date sequence; no calendar is inferred).
    """
    returns = {}
    dates = set()
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            day = parse_iso_date(row["date"])
            symbol = row["symbol"].strip()
            value = float(row["total_return"])
            returns[(day, symbol)] = value
            dates.add(day)
    return returns, sorted(dates)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Core formulae (PROJECT_BOOK §7), written as plain loops.
# ---------------------------------------------------------------------------

def universe_at(day, intervals):
    """§7.1: ``U(d)`` — members whose ADD/REENTRY interval covers ``d``.

    Half-open ``[valid_from, valid_to)``: ``valid_from`` inclusive,
    ``valid_to`` exclusive; an empty ``valid_to`` is open-ended.
    REMOVE/DELIST rows are exit records only and never define an
    interval.
    """
    members = set()
    for row in intervals:
        if row["event_type"] not in INTERVAL_EVENT_TYPES:
            continue
        if row["valid_from"] <= day and (
            row["valid_to"] is None or day < row["valid_to"]
        ):
            members.add(row["symbol"])
    return members


def mean(values):
    total = 0.0
    for value in values:
        total += value
    return total / len(values)


def analyse(intervals, returns, panel_dates, start, end, snapshot,
            missing_policy="strict"):
    """Run one scenario and return the full expected-result dict.

    ``start``/``end`` define the half-open window ``[start, end)``;
    ``snapshot`` must lie inside the window (§7.2). ``missing_policy``
    is ``"strict"`` or ``"exclude_missing"`` (§7.3).
    """
    if missing_policy not in ("strict", "exclude_missing"):
        raise ValueError("missing_policy must be 'strict' or "
                         "'exclude_missing', got %r" % (missing_policy,))
    if not (start <= snapshot < end):
        raise ValueError("snapshot_date %s must lie in [%s, %s)"
                         % (snapshot, start, end))

    static_members = sorted(universe_at(snapshot, intervals))
    static_set = set(static_members)

    window_dates = [d for d in panel_dates if start <= d < end]

    daily = []
    missing_any = False
    missing_detail = []  # {date, pool, missing: [symbols]}
    zero_wealth = False
    wealth_static = 1.0
    wealth_pit = 1.0
    n_days = 0

    for day in window_dates:
        pit_members = sorted(universe_at(day, intervals))
        pit_set = set(pit_members)

        # Eligible members E(p, t): pool members WITH a return row.
        # Missing members are recorded, never replaced by 0.
        pit_present = [s for s in pit_members if (day, s) in returns]
        pit_missing = [s for s in pit_members if (day, s) not in returns]
        static_present = [s for s in static_members if (day, s) in returns]
        static_missing = [s for s in static_members
                          if (day, s) not in returns]

        for pool, missing in (("pit", pit_missing),
                              ("static", static_missing)):
            if missing:
                missing_any = True
                missing_detail.append(
                    {"date": day.isoformat(), "pool": pool,
                     "missing": sorted(missing)})

        if not pit_present or not static_present:
            # A pool with no eligible member on this day has no
            # defined daily return; the scenario cannot complete.
            missing_any = True
            daily.append({
                "date": day.isoformat(),
                "pit_members": pit_members,
                "pit_daily_return": None,
                "pit_eligible_count": len(pit_present),
                "pit_missing": pit_missing,
                "static_daily_return": None,
                "static_eligible_count": len(static_present),
                "static_missing": static_missing,
                "pit_wealth": None,
                "static_wealth": None,
            })
            continue

        pit_return = mean([returns[(day, s)] for s in pit_present])
        static_return = mean([returns[(day, s)] for s in static_present])

        if pit_return == -1.0 or static_return == -1.0:
            zero_wealth = True
        wealth_pit *= 1.0 + pit_return
        wealth_static *= 1.0 + static_return
        n_days += 1

        daily.append({
            "date": day.isoformat(),
            "pit_members": pit_members,
            "pit_daily_return": pit_return,
            "pit_eligible_count": len(pit_present),
            "pit_missing": pit_missing,
            "static_daily_return": static_return,
            "static_eligible_count": len(static_present),
            "static_missing": static_missing,
            "pit_wealth": wealth_pit,
            "static_wealth": wealth_static,
        })

    # §7.4 — cumulative wealth / cumulative return / CAGR.
    if n_days == 0:
        wealth_pit = None
        wealth_static = None
        cum_pit = None
        cum_static = None
        cagr_pit = None
        cagr_static = None
    else:
        cum_pit = wealth_pit - 1.0
        cum_static = wealth_static - 1.0
        cagr_pit = wealth_pit ** (ANNUALISATION_DAYS / n_days) - 1.0
        cagr_static = wealth_static ** (ANNUALISATION_DAYS / n_days) - 1.0

    if missing_any:
        status = ("INCOMPLETE" if missing_policy == "strict"
                  else "PARTIAL_COVERAGE")
    else:
        status = "READY"

    # §7.5 — annual log-wealth-gap waterfall. Strictly additive in
    # years; total D = ln(W_static / W_pit). Undefined (null) when
    # either wealth is zero.
    if zero_wealth or wealth_pit is None or wealth_static is None \
            or wealth_pit == 0.0 or wealth_static == 0.0:
        waterfall_status = "ZERO_WEALTH"
        annual_log_gap = None
        total_log_gap = None
        wealth_ratio_minus_one = None
    else:
        waterfall_status = "OK"
        by_year = {}
        for row in daily:
            if row["pit_daily_return"] is None:
                continue
            year = row["date"][:4]
            gap = (math.log(1.0 + row["static_daily_return"])
                   - math.log(1.0 + row["pit_daily_return"]))
            by_year[year] = by_year.get(year, 0.0) + gap
        annual_log_gap = {year: by_year[year] for year in sorted(by_year)}
        total_log_gap = 0.0
        for year in sorted(annual_log_gap):
            total_log_gap += annual_log_gap[year]
        wealth_ratio_minus_one = wealth_static / wealth_pit - 1.0

    # Coverage (only meaningful when something was missing).
    if missing_any:
        covered = 0
        required = 0
        for row in daily:
            required += (len(row["pit_members"]) + len(static_members))
            covered += (row["pit_eligible_count"]
                        + row["static_eligible_count"])
        mean_coverage = covered / required if required else None
    else:
        mean_coverage = 1.0

    return {
        "formula_version": FORMULA_VERSION,
        "annualisation_days": ANNUALISATION_DAYS,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "snapshot_date": snapshot.isoformat(),
        "missing_policy": missing_policy,
        "status": status,
        # Under strict + INCOMPLETE the metrics below are the
        # eligible-member arithmetic only; they are NOT a
        # completeness-passed conclusion.
        "complete": (status == "READY"),
        "static_members": static_members,
        "n_trading_days": n_days,
        "window_dates": len(window_dates),
        "daily": daily,
        "static_wealth": wealth_static,
        "pit_wealth": wealth_pit,
        "static_cumulative_return": cum_static,
        "pit_cumulative_return": cum_pit,
        "static_cagr": cagr_static,
        "pit_cagr": cagr_pit,
        "cagr_gap_pp": (
            None if cagr_static is None or cagr_pit is None
            else (cagr_static - cagr_pit) * 100.0),
        "cumulative_return_gap_pp": (
            None if cum_static is None or cum_pit is None
            else (cum_static - cum_pit) * 100.0),
        "waterfall_status": waterfall_status,
        "annual_log_wealth_gap": annual_log_gap,
        "total_log_wealth_gap": total_log_gap,
        "wealth_ratio_minus_one": wealth_ratio_minus_one,
        "mean_coverage": mean_coverage,
        "missing_detail": missing_detail,
    }


def analyse_scenario(scenario, fixtures_dir):
    """Analyse one scenario dict from ``scenarios.json``.

    The scenario carries ``start_date``, ``end_date``,
    ``snapshot_date`` and ``missing_policy``; the membership and
    returns panels are the shared ``fixtures/synthetic_40`` files.
    """
    fixtures_dir = Path(fixtures_dir)
    intervals = load_membership(
        fixtures_dir / "universe_membership.csv")
    returns, panel_dates = load_returns(
        fixtures_dir / "returns.csv")
    result = analyse(
        intervals, returns, panel_dates,
        parse_iso_date(scenario["start_date"]),
        parse_iso_date(scenario["end_date"]),
        parse_iso_date(scenario["snapshot_date"]),
        scenario.get("missing_policy", "strict"),
    )
    result["scenario_id"] = scenario["scenario_id"]
    result["description"] = scenario.get("description", "")
    return result


def load_scenarios(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    return data


def generate_expected(fixtures_dir, out_path):
    """Compute the expected results for all 30 scenarios in
    ``scenarios.json`` and write them as one JSON file keyed by
    scenario id. Returns the dict that was written."""
    fixtures_dir = Path(fixtures_dir)
    doc = load_scenarios(fixtures_dir / "scenarios.json")
    seed = doc.get("seed")
    scenarios = doc["scenarios"]

    membership_path = fixtures_dir / "universe_membership.csv"
    returns_path = fixtures_dir / "returns.csv"
    intervals = load_membership(membership_path)
    returns, panel_dates = load_returns(returns_path)

    expected = {}
    for scenario in scenarios:
        result = analyse(
            intervals, returns, panel_dates,
            parse_iso_date(scenario["start_date"]),
            parse_iso_date(scenario["end_date"]),
            parse_iso_date(scenario["snapshot_date"]),
            scenario.get("missing_policy", "strict"),
        )
        result["scenario_id"] = scenario["scenario_id"]
        result["description"] = scenario.get("description", "")
        expected[scenario["scenario_id"]] = result

    payload = {
        "formula_version": FORMULA_VERSION,
        "generator_seed": seed,
        "generator_version": doc.get("generator_version"),
        "input_files": {
            "universe_membership.csv": {
                "sha256": sha256_file(membership_path),
                "rows": len(intervals),
            },
            "returns.csv": {
                "sha256": sha256_file(returns_path),
                "rows": len(returns),
            },
        },
        "scenarios": expected,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return payload


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(
        description="P046 independent Oracle: compute expected results "
                    "for the 30 deterministic scenarios.")
    parser.add_argument("--fixtures", default="fixtures/synthetic_40")
    parser.add_argument("--out",
                        default="tests/fixtures/oracle_expected.json")
    args = parser.parse_args(argv)
    payload = generate_expected(args.fixtures, args.out)
    for scenario_id in sorted(payload["scenarios"]):
        result = payload["scenarios"][scenario_id]
        print("%s status=%s n=%d static_cum=%.12f pit_cum=%.12f" % (
            scenario_id, result["status"], result["n_trading_days"],
            result["static_cumulative_return"] or float("nan"),
            result["pit_cumulative_return"] or float("nan")))
    print("wrote %s (%d scenarios)" % (args.out, len(payload["scenarios"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
