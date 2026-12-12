# P046 Independent Oracle — README (T005)

Independent truth source for UniverseGhost (SPEC 1.0.0). Written in a
fresh session by a different agent from the production implementer,
from the frozen spec formulae only.

## Files

| File | Contents |
|---|---|
| `ug_oracle.py` | The Oracle itself: stdlib-only (`csv`, `json`, `math`, `hashlib`, `datetime`), plain `for` loops over the raw CSV rows. No pandas / NumPy / DuckDB / Pydantic, no production imports. |
| `test_oracle.py` | Oracle self-tests: the §8.1 three-day hand-worked example, half-open interval boundaries, `ZERO_WEALTH`, strict-missing (`INCOMPLETE`, never zero-filled) and `exclude_missing` (`PARTIAL_COVERAGE`), waterfall additivity, and a source-level independence check. |
| `test_portfolio_parity.py` | Parity framework: (1) Oracle double-computation cross-check — the expected file is recomputed by a second, independently structured implementation in the test file and must agree to `1e-12`; (2) a `TODO(T006)` hook where the production portfolio comparison will be added once `core/portfolio.py` exists. It imports no production module. |
| `ORACLE_README.md` | This file. |

## Inputs (fixed)

- `fixtures/synthetic_40/universe_membership.csv` — 74 rows, 40 symbols.
- `fixtures/synthetic_40/returns.csv` — 15,606 rows, 523 trading days (2020-01-01 – 2021-12-31).
- `fixtures/synthetic_40/scenarios.json` — 30 deterministic scenarios S01–S30, fixed seed **20261129**, generator version 1.0.0.
- Input SHA-256 hashes are recorded inside the expected-results file and re-checked by `test_expected_file_matches_input_hashes`.

## Outputs

`tests/fixtures/oracle_expected.json` — one JSON object, keys sorted:

```json
{
  "formula_version": "SPEC 1.0.0 §7",
  "generator_seed": 20261129,
  "generator_version": "1.0.0",
  "input_files": {
    "universe_membership.csv": {"sha256": "...", "rows": 74},
    "returns.csv": {"sha256": "...", "rows": 15606}
  },
  "scenarios": {
    "S01": { ... per-scenario result ... },
    "...": {}
  }
}
```

Per-scenario result fields:

| Field | Meaning |
|---|---|
| `scenario_id`, `description` | From `scenarios.json`. |
| `formula_version`, `annualisation_days` | `SPEC 1.0.0 §7`, 252. |
| `start_date`, `end_date`, `snapshot_date`, `missing_policy` | Scenario window `[start, end)`, snapshot day (inside the window), `strict` / `exclude_missing`. |
| `status` | `READY` / `INCOMPLETE` (strict + any missing member-day) / `PARTIAL_COVERAGE` (exclude_missing + any missing member-day). |
| `complete` | `true` iff `status == READY`. Under strict + `INCOMPLETE` the metrics below are the eligible-member arithmetic only and must NOT be presented as a completeness-passed conclusion. |
| `static_members` | Sorted `U(snapshot_date)`. |
| `n_trading_days`, `window_dates` | Days with both pools defined / dates in the window. |
| `daily[]` | One record per window date: `date`, `pit_members` (sorted), `pit_daily_return`, `pit_eligible_count`, `pit_missing`, `static_daily_return`, `static_eligible_count`, `static_missing`, `pit_wealth`, `static_wealth`. A `null` daily return means that pool had no eligible member that day. |
| `static_wealth`, `pit_wealth` | `W = prod(1 + r_t)` (§7.4). |
| `static_cumulative_return`, `pit_cumulative_return` | `W - 1` (§7.4). |
| `static_cagr`, `pit_cagr` | `W^(252/N) - 1` (§7.4). |
| `cagr_gap_pp`, `cumulative_return_gap_pp` | Static minus PIT, in percentage points. |
| `waterfall_status` | `OK` or `ZERO_WEALTH` (§7.5). |
| `annual_log_wealth_gap` | `{year: D_y}` with `D_y = sum_t (ln(1+r_static,t) - ln(1+r_pit,t))`; `null` under `ZERO_WEALTH`. |
| `total_log_wealth_gap` | `sum_y D_y = ln(W_static / W_pit)`; `null` under `ZERO_WEALTH`. |
| `wealth_ratio_minus_one` | `W_static / W_pit - 1`; `null` under `ZERO_WEALTH`. |
| `mean_coverage` | Eligible member-days / required member-days over both pools (1.0 when nothing is missing). |
| `missing_detail` | `[{date, pool, missing: [symbols]}]` for every missing member-day. |

All floats are full-precision (no rounding); production comparisons
use absolute tolerance `1e-12` (§8.3 / §14.1).

## Regenerating the expected results

```bash
PYTHONPATH=src .venv/bin/python tests/oracle/ug_oracle.py \
    --fixtures fixtures/synthetic_40 \
    --out tests/fixtures/oracle_expected.json
```

(The `PYTHONPATH` is irrelevant to the Oracle — it imports nothing
from `src/` — and is shown only because the repo's standard test
invocation sets it. Re-running must reproduce the file byte-for-byte
except for nothing: output is deterministic, keys sorted.)

## Scenario status summary (this generation)

- `READY`: S06, S07, S08, S13, S14, S15, S17, S18, S19, S23, S24, S27, S28, S30 (14).
- `INCOMPLETE` (strict, static-pool members missing returns on early
  window dates — a snapshot member has no return row before its ADD
  day or after its exit; spec §13.3 anticipates exactly this for the
  static pool): S01–S05, S09–S12, S16, S20–S22, S25, S26 (15).
- `PARTIAL_COVERAGE` (exclude_missing with actual missing days): S29 (1).
- S30 is `exclude_missing` but has no missing member-day in its
  window, so it is `READY` — the status reflects actual coverage,
  not the policy name alone.
- No scenario hits `ZERO_WEALTH` (minimum panel return is about
  -5.5%, and pool means never reach -100%); that branch is covered
  by the hand-built test in `test_oracle.py`.

## Isolation from production code

- `ug_oracle.py` contains no reference to `universe_ghost`, `src`,
  pandas, NumPy, DuckDB or Pydantic (checked by
  `test_oracle_source_is_independent_of_production`).
- It reads only the raw fixture CSV/JSON files and the spec formulae
  in PROJECT_BOOK §7. It does not read any file under
  `src/universe_ghost/core/`, does not reuse the production interval
  index, SQL query or `universe_at`, and was written without looking
  at production implementation files (none existed for `core/` at
  base commit 10fd12a beyond the skeleton).
- The parity tests likewise import no production module
  (`test_no_production_module_is_imported_by_oracle_tests`).

## Acceptance

```bash
python -m pytest tests/oracle -q
python -m compileall tests/oracle
```
