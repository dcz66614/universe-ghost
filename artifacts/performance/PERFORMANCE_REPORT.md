# P046-T012 Performance Report — 500 securities × 10 years

**Verdict: GATE PASS (refreshed 2026-12-11 by FIX-T013-01).**
Correctness unaffected: 30/30 Oracle parity exact, determinism PASS
on both datasets.

> History: the T012 run recorded here originally measured GATE FAIL
> 24.77 s. FIX-PERF-01 (batched CSV import, cached interval index,
> vectorised panel normalisation) brought the gate to ~7 s; T013
> independently re-ran it at 7.08 s PASS. This refresh re-runs the
> unchanged gate on the frozen candidate and records the new
> measured values below.

## Gate (PROJECT_BOOK §8.3 / §14.1)

500 securities × 10 years daily, ~1.25M security-days, full analysis
(import → validate → membership rebuild → dual-pool returns → metrics
→ waterfall → export) in ≤ 10 s on the recorded VM.

## Measured result (unprofiled, clean run — `performance.log`)

| Stage | Wall time |
|---|---:|
| Dataset generation (harness only, excluded from gate) | 2.60 s |
| `load_inputs` (CSV import + schema validation) | 4.13 s |
| `run_analysis` (validate → compare → waterfall → report) | 2.75 s |
| `export_bytes` (JSON + 2 CSVs) | 0.22 s |
| **TOTAL (load + analyse + export)** | **7.11 s** |
| Wall incl. dataset generation | 9.72 s |
| Peak RSS (self) | 960 MiB |

**Gate: PASS — 7.11 s ≤ 10 s.**

Second consecutive run (same gate, same day, per T013 F-06):
**6.89 s, PASS** (wall incl. generation 9.57 s). Both runs
deterministic (report hash `ca700f35…b1e8d`, identical to the
T012 baseline).

## Jitter record (T013 F-06, retained)

The gate margin is ~2.9 s, not wide. Before FIX-PERF-01, 1 of 5
runs measured 10.64 s (load 7.21 s + analysis 3.21 s both high,
attributed to VM contention); after the fix, 4 runs measured
6.82–7.25 s, T013 measured 7.08 s, and this refresh measured
6.89 s and 7.11 s. A single run over 10 s with an unchanged
determinism hash is recorded as environment jitter and re-run;
the threshold is never relaxed and no code is changed to chase
the number.

## Dataset (synthetic, fixed seed — reproducible)

- Generator: `scripts/t012_perf.py`, seed `20261211` (NumPy `default_rng`).
- 500 symbols `SYM001`–`SYM500`; 2608 weekday trading days
  2016-01-04 → 2026-01-01; window `[2016-01-04, 2026-01-01)`,
  snapshot `2025-06-02`, policy `strict`.
- 1,304,000 return rows (full panel, no missing values);
  737 membership rows (ADD / REMOVE / REENTRY / DELIST, all valid
  per SPEC §6.1; ~10% delist, ~25% removed once, half of those re-enter).
- SHA-256 (first 16 hex): membership `82fe78cc7ab44e9b…`,
  returns `f6b6e148c642189a…` — identical to the T012 baseline.
- Analysis result on this dataset: status `READY`, 2608 days,
  static CAGR 0.109748, PIT CAGR 0.107460, CAGR gap +0.2288 pp.
  The dataset itself is regenerated on every run (temp dir) and is
  NOT committed; the generator script + seed + hashes above reproduce it.

## Hardware / run conditions

- Host: Linux 7.0.0-56-generic x86_64, AMD EPYC 9D25 126-Core
  Processor, 4 vCPUs visible to this VM, MemTotal 7.8 GiB,
  Python 3.12.3, venv `~/workspace/p046-establishment/.venv`.
- Command: `<venv>/bin/python scripts/t012_perf.py` (no PYTHONPATH
  needed since FIX-T013-01; run from the FIX-T013-01 worktree).
  Single process, no parallelism.
- Raw log: `artifacts/performance/performance.log` (exit code 0 =
  gate PASS).

## Bottleneck analysis (pre-fix profiled run — `performance_profiled.log`)

cProfile inflates wall time (profiled total 51.75 s vs 24.77 s
unprofiled), so the profile is used ONLY to rank hotspots, never
as the gate number. This section describes the **pre-fix** profile
that motivated FIX-PERF-01 and is retained for the record:

1. **Import dominated: `load_inputs` 18.12 s unprofiled (73% of total).**
   Profiled breakdown of `load_returns_csv` (34.6 s cumulative):
   per-row Pydantic `model_validate` 16.6 s cumulative over
   1,304,738 calls; `_parse_iso_date` 9.3 s cumulative over
   1,304,916 calls; `csv.__next__` 7.3 s. Every one of the 1.3M
   return rows goes through full Pydantic model validation plus a
   Python-level ISO-date parse. This was the single largest cost.
   FIX-PERF-01 replaced it with a batched import path (fast path
   with fallback to the row-wise path on any anomaly); measured
   `load_inputs` is now 4.13 s.
2. **Analysis: `run_analysis` 6.38 s unprofiled.** Profiled:
   `analyse_static_vs_pit` 15.7 s cumulative, of which
   `universe_at` 7.6 s over 3021 calls and `_index_intervals`
   6.9 s over the same 3021 calls — the interval index was rebuilt
   on EVERY `universe_at` call instead of once per analysis.
   `_normalise_returns` 6.7 s cumulative (3.5 s self time)
   re-validated all 1.3M panel values in Python. FIX-PERF-01
   caches the interval index per analysis and vectorises the
   normalisation; measured `run_analysis` is now 2.75 s.
3. **Export is negligible: 0.22 s** (13.9 MB returns CSV serialised).

## Correctness vs performance (separation)

- The gate now passes on performance. On the same run: 30/30 Oracle
  scenarios match with max abs error exactly 0.0
  (`artifacts/test/parity_report.txt`); the 500×10y analysis
  completes with status READY and sane figures; determinism holds
  (3 identical report hashes, see below).
- No Oracle tolerance was relaxed and no `core/` code was touched
  by this refresh (FIX-T013-01 changes only docs, the release
  gate, log artefacts, one docstring and one comment).

## Determinism (same run)

- 500×10y dataset, 3 runs: report hash
  `ca700f35e2d69ea09f63f1155496355b0cedf376e5142abbd17b64b582db1e8d`
  (identical all 3 runs; also identical to the T012 baseline —
  cross-process stable). **PASS.**
- 40-security fixture (scenario S06), 3 runs: report hash
  `c1f7c622f0e740631fe6e265cb60bb59d8f942b902ea481df8d733bf6cac77d6`
  (identical all 3 runs; `artifacts/test/determinism_fixture.log`).
  **PASS.** Note: the fixture report status is
  `DELISTING_RETURN_NOT_VERIFIED` (manifest declares delisting
  returns unknown) while the comparison itself is READY — that is
  the honest report status per SPEC §9.3, not a failure.

## Files

- `artifacts/performance/performance.log` — clean gate run (7.11 s, PASS).
- `artifacts/performance/performance_profiled.log` — pre-fix profiled
  run (T012; hotspot evidence only).
- `scripts/t012_perf.py` — generator + gate (seed 20261211).
- `scripts/t012_parity_report.py` — per-scenario parity table.
