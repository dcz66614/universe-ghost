"""Deterministic synthetic-data generator for P046 UniverseGhost.

Generates 40 synthetic securities plus 30 deterministic scenarios
(PROJECT_BOOK §8.2, IMPLEMENTATION_PLAN §7 P046-T002).

Design rules (frozen by this task, not by the spec — the spec only
requires the coverage list):

- Fixed seed (``DEFAULT_SEED = 20261129``); the same seed always
  produces byte-identical outputs. No timestamps, no dict-order
  dependence, no unseeded randomness anywhere.
- Trading days are Monday–Friday in ``[2020-01-01, 2022-01-01)``.
  The spec does not infer a trading calendar; the *panel's own* dates
  are the analysis date sequence, so the generator simply emits
  business days.
- The legal fixtures are *complete*: every member-day has exactly one
  return row, all returns finite and >= -1.0. Missing-return and
  duplicate-row defects are produced separately by
  :func:`generate_error_examples` for validator tests only and never
  enter the legal fixtures.
- Return paths are regime-based, not market data: each symbol has a
  per-regime daily drift ``mu`` and noise ``sigma``. The regimes exist
  to cover the spec's required paths (early-bad / late-good and the
  opposite), not to model any real market.

Coverage map (40 symbols, ``SYN01``–``SYN40``):

- ``SYN01``–``SYN08``: long-term survivors, ADD 2020-01-01, open.
- ``SYN09``–``SYN12``: REMOVE then REENTRY on the *same* boundary day
  (adjacent intervals ``[2020-01-01, 2020-07-01)`` + ``[2020-07-01, …)``).
- ``SYN13``–``SYN16``: REMOVE only, exit 2021-01-04, never re-enter.
- ``SYN17``–``SYN20``: DELIST 2020-10-01 with a negative pre-delist path.
- ``SYN21``–``SYN24``: late joiners, ADD 2020-06-01, open.
- ``SYN25``–``SYN28``: short-lived, ADD 2020-03-02, REMOVE 2020-09-01.
- ``SYN29``–``SYN32``: REMOVE 2020-04-01, REENTRY after a gap on
  2020-11-02 (non-adjacent re-entry).
- ``SYN33``–``SYN36``: long-term members with opposite return regimes:
  SYN33/SYN34 early-bad then late-good, SYN35/SYN36 early-good then
  late-bad.
- ``SYN37``–``SYN38``: DELIST late, 2021-06-01.
- ``SYN39``–``SYN40``: REMOVE then REENTRY on the same boundary day
  (adjacent intervals, 2020-12-01).

Same-day multiple changes: 2020-06-01 (4 ADDs), 2020-07-01 (4 REMOVEs
+ 4 REENTRYs), 2020-09-01 (4 REMOVEs), 2020-10-01 (4 DELISTs),
2020-04-01 (4 REMOVEs), 2020-12-01 (2 REMOVEs + 2 REENTRYs).

Usage::

    python -m universe_ghost.synthetic.generator --output fixtures/synthetic_40
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

from universe_ghost.domain.models import (
    DailyReturn,
    EventType,
    MembershipEvent,
)
from universe_ghost.domain.schemas import (
    INPUT_SCHEMA_ID,
    InputManifest,
)

__all__ = [
    "DEFAULT_SEED",
    "GENERATOR_VERSION",
    "PANEL_START",
    "PANEL_END",
    "SYMBOLS",
    "COVERAGE",
    "SCENARIOS",
    "business_days",
    "build_membership_events",
    "build_returns",
    "coverage_summary",
    "generate_all",
    "generate_error_examples",
    "main",
]

DEFAULT_SEED = 20261129
GENERATOR_VERSION = "1.0.0"

#: Returns panel covers business days in [PANEL_START, PANEL_END).
PANEL_START = date(2020, 1, 1)
PANEL_END = date(2022, 1, 1)

SYMBOLS: tuple[str, ...] = tuple(f"SYN{i:02d}" for i in range(1, 41))

#: Coverage checklist: category -> symbols (PROJECT_BOOK §8.2).
COVERAGE: dict[str, tuple[str, ...]] = {
    "first_add": tuple(f"SYN{i:02d}" for i in range(1, 41)),
    "ordinary_remove": (
        "SYN09", "SYN10", "SYN11", "SYN12",
        "SYN13", "SYN14", "SYN15", "SYN16",
        "SYN25", "SYN26", "SYN27", "SYN28",
        "SYN29", "SYN30", "SYN31", "SYN32",
        "SYN39", "SYN40",
    ),
    "reentry": (
        "SYN09", "SYN10", "SYN11", "SYN12",
        "SYN29", "SYN30", "SYN31", "SYN32",
        "SYN39", "SYN40",
    ),
    "delist": (
        "SYN17", "SYN18", "SYN19", "SYN20", "SYN37", "SYN38",
    ),
    "long_term_survivor": (
        "SYN01", "SYN02", "SYN03", "SYN04",
        "SYN05", "SYN06", "SYN07", "SYN08",
        "SYN33", "SYN34", "SYN35", "SYN36",
    ),
    "early_bad_late_good": ("SYN33", "SYN34"),
    "early_good_late_bad": ("SYN35", "SYN36"),
    "delist_negative_path": ("SYN17", "SYN18", "SYN19", "SYN20"),
    "late_joiner": ("SYN21", "SYN22", "SYN23", "SYN24"),
    "short_lived": ("SYN25", "SYN26", "SYN27", "SYN28"),
    "adjacent_boundary": ("SYN09", "SYN10", "SYN11", "SYN12", "SYN39", "SYN40"),
    "gap_reentry": ("SYN29", "SYN30", "SYN31", "SYN32"),
}

# --- Membership plan -----------------------------------------------------
# Each entry: (symbol, valid_from, valid_to, event_type). Written out in
# full so the fixture is reviewable without running code. Rows are
# emitted sorted by (symbol, valid_from) for determinism.


def _plan() -> list[tuple[str, str, str | None, EventType]]:
    rows: list[tuple[str, str, str | None, EventType]] = []
    # Long-term survivors.
    for i in range(1, 9):
        rows.append((f"SYN{i:02d}", "2020-01-01", None, EventType.ADD))
    # REMOVE + same-day REENTRY (adjacent intervals).
    for i in range(9, 13):
        s = f"SYN{i:02d}"
        rows.append((s, "2020-01-01", "2020-07-01", EventType.ADD))
        rows.append((s, "2020-07-01", None, EventType.REMOVE))
        rows.append((s, "2020-07-01", None, EventType.REENTRY))
    # REMOVE only.
    for i in range(13, 17):
        s = f"SYN{i:02d}"
        rows.append((s, "2020-01-01", "2021-01-04", EventType.ADD))
        rows.append((s, "2021-01-04", None, EventType.REMOVE))
    # DELIST with negative pre-delist path.
    for i in range(17, 21):
        s = f"SYN{i:02d}"
        rows.append((s, "2020-01-01", "2020-10-01", EventType.ADD))
        rows.append((s, "2020-10-01", None, EventType.DELIST))
    # Late joiners.
    for i in range(21, 25):
        rows.append((f"SYN{i:02d}", "2020-06-01", None, EventType.ADD))
    # Short-lived.
    for i in range(25, 29):
        s = f"SYN{i:02d}"
        rows.append((s, "2020-03-02", "2020-09-01", EventType.ADD))
        rows.append((s, "2020-09-01", None, EventType.REMOVE))
    # REMOVE, then REENTRY after a gap.
    for i in range(29, 33):
        s = f"SYN{i:02d}"
        rows.append((s, "2020-01-01", "2020-04-01", EventType.ADD))
        rows.append((s, "2020-04-01", None, EventType.REMOVE))
        rows.append((s, "2020-11-02", None, EventType.REENTRY))
    # Long-term members with opposite return regimes.
    for i in range(33, 37):
        rows.append((f"SYN{i:02d}", "2020-01-01", None, EventType.ADD))
    # Late delist.
    for i in range(37, 39):
        s = f"SYN{i:02d}"
        rows.append((s, "2020-01-01", "2021-06-01", EventType.ADD))
        rows.append((s, "2021-06-01", None, EventType.DELIST))
    # REMOVE + same-day REENTRY (adjacent intervals, second boundary).
    for i in range(39, 41):
        s = f"SYN{i:02d}"
        rows.append((s, "2020-02-03", "2020-12-01", EventType.ADD))
        rows.append((s, "2020-12-01", None, EventType.REMOVE))
        rows.append((s, "2020-12-01", None, EventType.REENTRY))
    rows.sort(key=lambda r: (r[0], r[1], r[3].value))
    return rows


# --- Return regimes ------------------------------------------------------
# (symbol, regime_start, regime_end, mu, sigma). regime_end None = open.
# The 2021-01-01 split implements early-bad/late-good and its opposite.
_REGIME_CUT = date(2021, 1, 1)


def _regimes(symbol: str) -> list[tuple[date, date | None, float, float]]:
    if symbol in ("SYN33", "SYN34"):
        return [
            (date(2020, 1, 1), _REGIME_CUT, -0.0012, 0.015),
            (_REGIME_CUT, None, 0.0012, 0.015),
        ]
    if symbol in ("SYN35", "SYN36"):
        return [
            (date(2020, 1, 1), _REGIME_CUT, 0.0012, 0.015),
            (_REGIME_CUT, None, -0.0012, 0.015),
        ]
    if symbol in ("SYN17", "SYN18", "SYN19", "SYN20"):
        # Negative drift in the last 30 business days before delisting.
        return [
            (date(2020, 1, 1), date(2020, 8, 19), 0.0004, 0.015),
            (date(2020, 8, 19), None, -0.0040, 0.020),
        ]
    return [(date(2020, 1, 1), None, 0.0004, 0.015)]


def _drift(symbol: str, day: date) -> tuple[float, float]:
    for start, end, mu, sigma in _regimes(symbol):
        if start <= day and (end is None or day < end):
            return mu, sigma
    return 0.0004, 0.015


# --- Builders ------------------------------------------------------------


def business_days(start: date, end: date) -> list[date]:
    """Business days (Mon–Fri) in the half-open range [start, end)."""
    days: list[date] = []
    day = start
    while day < end:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def build_membership_events() -> list[MembershipEvent]:
    """All membership events, sorted by (symbol, valid_from, event_type)."""
    return [
        MembershipEvent(
            symbol=symbol,
            valid_from=valid_from,
            valid_to=valid_to,
            event_type=event_type,
        )
        for symbol, valid_from, valid_to, event_type in _plan()
    ]


def _intervals(events: list[MembershipEvent]) -> dict[str, list[tuple[date, date | None]]]:
    intervals: dict[str, list[tuple[date, date | None]]] = {}
    for event in events:
        if event.is_interval_row():
            intervals.setdefault(event.symbol, []).append(
                (event.valid_from, event.valid_to)
            )
    for symbol in intervals:
        intervals[symbol].sort()
    return intervals


def _is_member(intervals: dict[str, list[tuple[date, date | None]]], symbol: str, day: date) -> bool:
    for start, end in intervals.get(symbol, []):
        if start <= day and (end is None or day < end):
            return True
    return False


def build_returns(
    events: list[MembershipEvent] | None = None,
    seed: int = DEFAULT_SEED,
) -> list[DailyReturn]:
    """Deterministic daily returns, one row per member-day.

    Iteration order is fixed (dates ascending, symbols ascending) and
    the RNG is seeded, so the output is byte-stable for a given seed.
    """
    events = events if events is not None else build_membership_events()
    intervals = _intervals(events)
    rng = random.Random(seed)
    rows: list[DailyReturn] = []
    for day in business_days(PANEL_START, PANEL_END):
        for symbol in SYMBOLS:
            if not _is_member(intervals, symbol, day):
                continue
            mu, sigma = _drift(symbol, day)
            value = rng.gauss(mu, sigma)
            # Hard guard: the contract requires total_return >= -1.0 and
            # finite; with sigma <= 0.02 this clamp effectively never
            # binds, but it makes the guarantee structural, not lucky.
            value = max(-0.99, min(2.0, value))
            if not math.isfinite(value):
                raise ValueError(f"non-finite return generated for {symbol} {day}")
            rows.append(DailyReturn(date=day, symbol=symbol, total_return=value))
    return rows


# --- 30 deterministic scenarios ------------------------------------------
# Each scenario is a full input manifest plus an analysis window and a
# snapshot date. Windows/snapshots are hand-picked to hit every boundary
# in the membership plan: event days, the day before/after a boundary,
# same-day-change dates, delisting dates, single-day windows and the
# full panel. missing_policy is "strict" except for the two scenarios
# that exercise the explicit exclude_missing path (S29, S30).

_SCENARIO_TABLE: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("S01", "full panel, snapshot mid-window", "2020-01-01", "2022-01-01", "2021-01-04", "strict"),
    ("S02", "window starts on first ADD day", "2020-01-01", "2020-07-01", "2020-03-02", "strict"),
    ("S03", "window starts on REENTRY boundary day", "2020-07-01", "2021-01-04", "2020-09-01", "strict"),
    ("S04", "window ends on REMOVE boundary day", "2020-01-01", "2020-07-01", "2020-06-01", "strict"),
    ("S05", "snapshot on ADD day of late joiners", "2020-06-01", "2020-12-01", "2020-06-01", "strict"),
    ("S06", "snapshot day before late joiners arrive", "2020-03-02", "2020-09-01", "2020-05-29", "strict"),
    ("S07", "window covering delisting day", "2020-09-01", "2020-11-02", "2020-10-01", "strict"),
    ("S08", "snapshot on DELIST day (delisted excluded)", "2020-08-19", "2020-12-01", "2020-10-01", "strict"),
    ("S09", "snapshot day before delisting", "2020-08-19", "2020-11-02", "2020-09-30", "strict"),
    ("S10", "window covering gap re-entry day", "2020-04-01", "2020-12-01", "2020-11-02", "strict"),
    ("S11", "snapshot in the re-entry gap (exited excluded)", "2020-04-01", "2020-11-02", "2020-07-01", "strict"),
    ("S12", "snapshot on gap REENTRY day", "2020-04-01", "2021-01-04", "2020-11-02", "strict"),
    ("S13", "single-day window on a same-day-change date", "2020-07-01", "2020-07-02", "2020-07-01", "strict"),
    ("S14", "single-day window on a DELIST date", "2020-10-01", "2020-10-02", "2020-10-01", "strict"),
    ("S15", "single-day window on first panel day", "2020-01-01", "2020-01-02", "2020-01-01", "strict"),
    ("S16", "window covering short-lived members only", "2020-03-02", "2020-09-01", "2020-06-01", "strict"),
    ("S17", "window after short-lived members exit", "2020-09-01", "2021-01-04", "2020-10-01", "strict"),
    ("S18", "window covering late delist day", "2021-01-04", "2021-06-02", "2021-06-01", "strict"),
    ("S19", "snapshot on late DELIST day", "2021-03-01", "2021-06-02", "2021-06-01", "strict"),
    ("S20", "window covering adjacent re-entry boundary", "2020-12-01", "2021-06-01", "2020-12-01", "strict"),
    ("S21", "snapshot day before adjacent re-entry", "2020-09-01", "2021-01-04", "2020-11-30", "strict"),
    ("S22", "early-bad regime window only", "2020-01-01", "2021-01-01", "2020-07-01", "strict"),
    ("S23", "late-good regime window only", "2021-01-01", "2022-01-01", "2021-06-01", "strict"),
    ("S24", "window straddling the regime cut", "2020-12-01", "2021-02-01", "2021-01-04", "strict"),
    ("S25", "window covering REMOVE-only exit day", "2020-07-01", "2021-01-05", "2021-01-04", "strict"),
    ("S26", "snapshot on REMOVE-only exit day", "2020-07-01", "2021-06-01", "2021-01-04", "strict"),
    ("S27", "window covering pre-delist negative path", "2020-08-19", "2020-10-01", "2020-09-01", "strict"),
    ("S28", "final quarter, survivors only", "2021-10-01", "2022-01-01", "2021-11-01", "strict"),
    ("S29", "full panel, explicit exclude_missing policy", "2020-01-01", "2022-01-01", "2021-01-04", "exclude_missing"),
    ("S30", "delisting window, explicit exclude_missing policy", "2020-09-01", "2020-11-02", "2020-10-01", "exclude_missing"),
)


def build_scenarios() -> list[dict]:
    """The 30 deterministic scenario manifests (S01–S30)."""
    scenarios: list[dict] = []
    for scenario_id, description, start, end, snapshot, policy in _SCENARIO_TABLE:
        scenarios.append(
            {
                "scenario_id": scenario_id,
                "description": description,
                "schema": INPUT_SCHEMA_ID,
                "frequency": "daily",
                "currency": "USD",
                "return_basis": "total_return",
                "delisting_returns_included": "unknown",
                "source_name": "synthetic-demo",
                "source_url": None,
                "start_date": start,
                "end_date": end,
                "snapshot_date": snapshot,
                "missing_policy": policy,
            }
        )
    return scenarios


SCENARIOS: list[dict] = build_scenarios()


def coverage_summary() -> dict[str, list[str]]:
    """Coverage checklist: category -> sorted symbol list."""
    return {key: sorted(value) for key, value in COVERAGE.items()}


# --- Output --------------------------------------------------------------


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_csv(path: Path, header: tuple[str, ...], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(list(header))
        writer.writerows(rows)


def _dump_json(path: Path, payload: dict | list) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def generate_all(output_dir: str | Path, seed: int = DEFAULT_SEED) -> dict:
    """Generate all legal fixtures into ``output_dir``.

    Writes ``universe_membership.csv``, ``returns.csv``,
    ``manifest.json`` and ``scenarios.json``. Returns a summary dict
    with row counts and SHA-256 hashes of the written files.
    """
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    events = build_membership_events()
    returns = build_returns(events, seed=seed)

    membership_path = output / "universe_membership.csv"
    _write_csv(
        membership_path,
        ("symbol", "valid_from", "valid_to", "event_type"),
        [
            [
                event.symbol,
                event.valid_from.isoformat(),
                event.valid_to.isoformat() if event.valid_to else "",
                event.event_type.value,
            ]
            for event in events
        ],
    )

    returns_path = output / "returns.csv"
    _write_csv(
        returns_path,
        ("date", "symbol", "total_return"),
        [
            [row.date.isoformat(), row.symbol, f"{row.total_return:.6f}"]
            for row in returns
        ],
    )

    manifest = {
        "schema": INPUT_SCHEMA_ID,
        "frequency": "daily",
        "currency": "USD",
        "return_basis": "total_return",
        "delisting_returns_included": "unknown",
        "source_name": "synthetic-demo",
        "source_url": None,
        "generator": {
            "generator_version": GENERATOR_VERSION,
            "seed": seed,
            "symbols": len(SYMBOLS),
            "panel_start": PANEL_START.isoformat(),
            "panel_end": PANEL_END.isoformat(),
        },
        "sha256": {
            "universe_membership.csv": _sha256_file(membership_path),
            "returns.csv": _sha256_file(returns_path),
        },
    }
    # The manifest itself validates against the frozen contract.
    InputManifest.model_validate(manifest)
    _dump_json(output / "manifest.json", manifest)

    scenarios_payload = {
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "scenario_count": len(SCENARIOS),
        "scenarios": SCENARIOS,
    }
    _dump_json(output / "scenarios.json", scenarios_payload)

    return {
        "output_dir": str(output),
        "seed": seed,
        "symbols": len(SYMBOLS),
        "membership_rows": len(events),
        "return_rows": len(returns),
        "scenario_count": len(SCENARIOS),
        "sha256": {
            name: _sha256_file(output / name)
            for name in (
                "universe_membership.csv",
                "returns.csv",
                "manifest.json",
                "scenarios.json",
            )
        },
    }


def generate_error_examples(output_dir: str | Path, seed: int = DEFAULT_SEED) -> dict:
    """Generate *invalid-by-design* samples for validator tests only.

    Writes into ``output_dir`` (a throwaway directory, never the legal
    fixtures):

    - ``missing_returns.csv``: the legal returns panel with one
      member-day row removed (a missing return, which must never be
      read as 0).
    - ``duplicate_rows.csv``: the legal returns panel with one
      ``(date, symbol)`` row duplicated (violates the unique-key rule).

    Returns a dict describing the injected defects.
    """
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    events = build_membership_events()
    returns = build_returns(events, seed=seed)

    def _rows(rows: list[DailyReturn]) -> list[list[str]]:
        return [
            [row.date.isoformat(), row.symbol, f"{row.total_return:.6f}"]
            for row in rows
        ]

    # Drop the first row of a long-term survivor (SYN01, first panel day).
    dropped = returns[0]
    missing_rows = [row for row in returns if row is not dropped]
    _write_csv(output / "missing_returns.csv", ("date", "symbol", "total_return"), _rows(missing_rows))

    # Duplicate one row (SYN02 on the first panel day).
    duplicated = returns[1]
    duplicate_rows = _rows(returns) + [
        [duplicated.date.isoformat(), duplicated.symbol, f"{duplicated.total_return:.6f}"]
    ]
    _write_csv(output / "duplicate_rows.csv", ("date", "symbol", "total_return"), duplicate_rows)

    (output / "README.txt").write_text(
        "Invalid-by-design samples for validator tests (T003) only.\n"
        "missing_returns.csv: one member-day return row removed.\n"
        "duplicate_rows.csv: one (date, symbol) row duplicated.\n"
        "These files are NOT legal fixtures and must never be used as\n"
        "inputs to an analysis.\n",
        encoding="utf-8",
    )
    return {
        "missing_returns.csv": {
            "dropped_date": dropped.date.isoformat(),
            "dropped_symbol": dropped.symbol,
            "rows": len(missing_rows),
        },
        "duplicate_rows.csv": {
            "duplicated_date": duplicated.date.isoformat(),
            "duplicated_symbol": duplicated.symbol,
            "rows": len(duplicate_rows),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default="fixtures/synthetic_40",
        help="Directory to write fixtures into (default: fixtures/synthetic_40).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Deterministic seed (default: {DEFAULT_SEED}).",
    )
    parser.add_argument(
        "--error-examples",
        default=None,
        help="Also write invalid-by-design error examples into this directory.",
    )
    args = parser.parse_args(argv)
    summary = generate_all(args.output, seed=args.seed)
    print(json.dumps(summary, indent=2, sort_keys=True))
    if args.error_examples:
        print(json.dumps(generate_error_examples(args.error_examples, seed=args.seed), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
