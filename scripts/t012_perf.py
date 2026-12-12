#!/usr/bin/env python3
"""T012 performance gate (P046, PROJECT_BOOK §8.3 / §14.1).

Generates a synthetic 500-security x 10-year daily dataset
(~1.25M security-days) with a FIXED seed, then runs the full
analysis exactly as the app does (``app.run_analysis`` +
``app.export_bytes``): CSV import -> membership validation ->
membership rebuild -> dual-pool (static vs PIT) returns ->
metrics -> log-wealth waterfall -> report -> JSON/CSV export.

No real market data is used anywhere: symbols, membership
intervals and returns are all program-generated.

Usage (from the repo root, with the project venv)::

    PYTHONPATH=src <venv>/bin/python scripts/t012_perf.py

Gate: total end-to-end wall time <= 10 s on the recorded VM.
Prints per-stage timings, peak RSS, CPU info and the
determinism check (3 runs of the same inputs -> report hash).
Exit code 0 means the gate passed; 1 means it did not.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import resource
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from universe_ghost.io.csv_loader import load_inputs  # noqa: E402
from universe_ghost.io.report_export import report_hash  # noqa: E402
from app import export_bytes, run_analysis  # noqa: E402

SEED = 20261211
N_SYMBOLS = 500
START = date(2016, 1, 4)   # first trading day of 2016
END = date(2026, 1, 1)     # exclusive; 10 calendar years
SNAPSHOT = date(2025, 6, 2)
GATE_SECONDS = 10.0


def _business_days(start: date, end: date) -> list[date]:
    days: list[date] = []
    day = start
    while day < end:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def _generate(tmp: Path) -> dict:
    """Write the synthetic dataset; return row counts + hashes."""
    rng = np.random.default_rng(SEED)
    days = _business_days(START, END)
    symbols = [f"SYM{i:03d}" for i in range(1, N_SYMBOLS + 1)]

    # --- membership intervals (all VALID per SPEC §6.1) ---
    # 60% present from day one; 40% join at a random later date.
    # Of the members, ~25% are removed once (some re-enter),
    # ~10% delist (terminal, no re-entry after DELIST).
    member_rows: list[tuple[str, str, str, str]] = []
    member_start: dict[str, date] = {}
    for sym in symbols:
        if rng.random() < 0.60:
            join_idx = 0
        else:
            join_idx = int(rng.integers(1, len(days) // 2))
        join = days[join_idx]
        member_start[sym] = join
        roll = rng.random()
        if roll < 0.10:
            # Delist: ADD [join, exit), DELIST at exit.
            exit_idx = int(rng.integers(
                join_idx + 30, len(days) - 1))
            exit_day = days[exit_idx]
            member_rows.append((sym, join.isoformat(),
                                exit_day.isoformat(), "ADD"))
            member_rows.append((sym, exit_day.isoformat(), "", "DELIST"))
        elif roll < 0.35:
            # Remove once; half of those re-enter later.
            exit_idx = int(rng.integers(
                join_idx + 30, (3 * len(days)) // 4))
            exit_day = days[exit_idx]
            member_rows.append((sym, join.isoformat(),
                                exit_day.isoformat(), "ADD"))
            member_rows.append((sym, exit_day.isoformat(), "", "REMOVE"))
            if rng.random() < 0.5:
                rejoin = days[int(rng.integers(exit_idx + 1,
                                               len(days) - 1))]
                member_rows.append((sym, rejoin.isoformat(), "",
                                    "REENTRY"))
        else:
            member_rows.append((sym, join.isoformat(), "", "ADD"))

    member_path = tmp / "universe_membership.csv"
    with open(member_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["symbol", "valid_from", "valid_to", "event_type"])
        writer.writerows(member_rows)

    # --- returns panel: one row per (trading day, symbol) ---
    # Full panel (no missing values) so strict mode reaches READY
    # and the whole compute path is exercised.
    returns_path = tmp / "returns.csv"
    n_rows = 0
    with open(returns_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date", "symbol", "total_return"])
        for day in days:
            rets = rng.normal(0.0004, 0.012, size=N_SYMBOLS)
            rets = np.clip(rets, -0.5, 0.5)
            for sym, value in zip(symbols, rets):
                writer.writerow([day.isoformat(), sym, f"{value:.8f}"])
                n_rows += 1

    manifest = {
        "schema": "universeghost.input/v1",
        "frequency": "daily",
        "currency": "USD",
        "return_basis": "total_return",
        "delisting_returns_included": True,
        "source_name": "synthetic-perf-500x10y",
        "source_url": None,
    }
    manifest_path = tmp / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2),
                             encoding="utf-8")

    def _sha(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    return {
        "n_trading_days": len(days),
        "n_symbols": N_SYMBOLS,
        "n_member_rows": len(member_rows),
        "n_return_rows": n_rows,
        "member_sha256": _sha(member_path),
        "returns_sha256": _sha(returns_path),
        "member_path": member_path,
        "returns_path": returns_path,
        "manifest_path": manifest_path,
    }


def _cpu_model() -> str:
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def _mem_total_gib() -> float:
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 1024 / 1024
    except OSError:
        return float("nan")
    return float("nan")


def main() -> int:
    t0 = time.perf_counter()
    print(f"perf gate: {N_SYMBOLS} securities x 10y daily, seed={SEED}")
    print(f"host: {platform.platform()} / {platform.machine()} / "
          f"{_cpu_model()} / {os.cpu_count()} cpus / "
          f"MemTotal {_mem_total_gib():.1f} GiB / "
          f"python {platform.python_version()}")
    print(f"window: [{START}, {END}) snapshot={SNAPSHOT} policy=strict")

    with tempfile.TemporaryDirectory(prefix="p046-t012-perf-") as tmpdir:
        tmp = Path(tmpdir)
        t_gen0 = time.perf_counter()
        info = _generate(tmp)
        t_gen = time.perf_counter() - t_gen0
        print(f"dataset: {info['n_trading_days']} trading days, "
              f"{info['n_return_rows']} return rows, "
              f"{info['n_member_rows']} membership rows")
        print(f"dataset sha256: membership={info['member_sha256'][:16]}... "
              f"returns={info['returns_sha256'][:16]}...")
        print(f"generate (write CSVs): {t_gen:.2f}s")

        # Stage 1: import (CSV parse + schema validation). Profiling
        # is opt-in (T012_PROFILE=1) because cProfile inflates wall
        # time; the gate number below is measured WITHOUT the
        # profiler unless profiling was explicitly requested.
        import cProfile
        import io as _io
        import pstats

        PROFILE = os.environ.get("T012_PROFILE") == "1"

        def _profile_top(fn, *args, **kwargs):
            if not PROFILE:
                return fn(*args, **kwargs), ""
            profiler = cProfile.Profile()
            profiler.enable()
            result = fn(*args, **kwargs)
            profiler.disable()
            stream = _io.StringIO()
            stats = pstats.Stats(profiler, stream=stream)
            stats.sort_stats("cumulative")
            stats.print_stats(12)
            return result, stream.getvalue()

        t1 = time.perf_counter()
        loaded, load_profile = _profile_top(
            load_inputs, info["member_path"], info["returns_path"],
            info["manifest_path"])
        t_load = time.perf_counter() - t1
        print(f"stage load_inputs: {t_load:.2f}s "
              f"(events={len(loaded.membership.events)}, "
              f"panel rows={len(loaded.returns.panel)})")
        if load_profile:
            print("--- load_inputs profile (top 12 by cumulative time) ---")
            print(load_profile.rstrip())
            print("--- end load profile ---")

        # Stage 2: full analysis (validate -> compare -> waterfall
        # -> timeline -> report, incl. schema check), profiled.
        t2 = time.perf_counter()
        analysis, analysis_profile = _profile_top(
            run_analysis, loaded, START, END, SNAPSHOT, "strict")
        t_analysis = time.perf_counter() - t2
        report = analysis["report"]
        comp = analysis["comparison"]
        print(f"stage run_analysis: {t_analysis:.2f}s "
              f"(status={report['analysis_status']}, "
              f"days={comp.n_trading_days}, "
              f"cagr_gap_pp={report['cagr_gap']['cagr_gap_pp']:.4f}, "
              f"static_cagr={report['static_metrics']['cagr']:.6f}, "
              f"pit_cagr={report['pit_metrics']['cagr']:.6f})")
        if analysis_profile:
            print("--- run_analysis profile (top 12 by cumulative time) ---")
            print(analysis_profile.rstrip())
            print("--- end analysis profile ---")

        # Stage 3: export (canonical JSON + 2 CSVs, serialised).
        t3 = time.perf_counter()
        exports = export_bytes(analysis)
        t_export = time.perf_counter() - t3
        print(f"stage export_bytes: {t_export:.2f}s "
              f"(report={len(exports['analysis_report.json'])} B, "
              f"returns_csv={len(exports['portfolio_returns.csv'])} B, "
              f"changes_csv={len(exports['membership_changes.csv'])} B)")

        total = t_load + t_analysis + t_export
        wall = time.perf_counter() - t0
        peak_rss_mib = resource.getrusage(
            resource.RUSAGE_SELF).ru_maxrss / 1024
        print(f"TOTAL (load+analyse+export): {total:.2f}s "
              f"(wall incl. dataset generation: {wall:.2f}s)")
        print(f"peak RSS (self): {peak_rss_mib:.0f} MiB")
        print(f"gate: {'PASS' if total <= GATE_SECONDS else 'FAIL'} "
              f"({total:.2f}s <= {GATE_SECONDS:.0f}s)")

        # Determinism: same loaded inputs, 3 fresh runs -> report hash.
        hashes = []
        for i in range(3):
            again = run_analysis(loaded, START, END, SNAPSHOT, "strict")
            h = report_hash(again["report"])
            hashes.append(h)
            print(f"determinism run {i + 1}: report_hash={h}")
        deterministic = len(set(hashes)) == 1
        print(f"determinism: {'PASS' if deterministic else 'FAIL'} "
              f"(3 runs, {'identical' if deterministic else 'DIFFERING'} "
              f"hashes)")
        return 0 if (total <= GATE_SECONDS and deterministic) else 1


if __name__ == "__main__":
    sys.exit(main())
