# Synthetic 40 — sample fixtures (P046 UniverseGhost, SPEC 1.0.0)

All data in this directory is **program-generated synthetic data**
(`src/universe_ghost/synthetic/generator.py`, fixed seed `20261129`).
No real market data is used anywhere.

## Files

| File | Contents |
|---|---|
| `universe_membership.csv` | 74 membership-event rows, 40 symbols (`SYN01`–`SYN40`) |
| `returns.csv` | 15,606 daily-return rows (business days, 2020-01-01 – 2021-12-31) |
| `manifest.json` | Input manifest (`universeghost.input/v1`) + generator provenance + SHA-256 of the two CSVs |
| `scenarios.json` | 30 deterministic scenario manifests (`S01`–`S30`) |

## Input contract (PROJECT_BOOK §6, frozen)

### `universe_membership.csv`

Columns (case-sensitive): `symbol,valid_from,valid_to,event_type`.

- `ADD` / `REENTRY` rows define a membership interval
  `[valid_from, valid_to)`; `valid_to` empty means open-ended.
- `REMOVE` / `DELIST` rows are exit-event records: `valid_from` is the
  exit-effective day, `valid_to` must be empty, and must equal the
  previous interval's `valid_to`.
- First interval must be `ADD`; re-entry after an exit must be
  `REENTRY`; `DELIST` is terminal (no re-entry afterwards).

### `returns.csv`

Columns: `date,symbol,total_return`.

- `(date, symbol)` is unique; `total_return` is a finite decimal
  `>= -1.0` (`-1.0` = wealth went to zero).
- A missing return is an absent row, never `0`. The legal fixtures
  here are complete: every member-day has exactly one return row.

### `manifest.json`

```json
{
  "schema": "universeghost.input/v1",
  "frequency": "daily",
  "currency": "USD",
  "return_basis": "total_return",
  "delisting_returns_included": "unknown",
  "source_name": "synthetic-demo",
  "source_url": null
}
```

`return_basis` is `total_return` or `price_return`;
`delisting_returns_included` is `true`, `false` or `"unknown"`.

## Coverage (40 symbols)

- Long-term survivors: `SYN01`–`SYN08`, `SYN33`–`SYN36`.
- `REMOVE` then same-day `REENTRY` (adjacent intervals): `SYN09`–`SYN12`
  (boundary 2020-07-01), `SYN39`–`SYN40` (boundary 2020-12-01).
- `REMOVE` only: `SYN13`–`SYN16`, `SYN25`–`SYN28`.
- `DELIST` with a negative pre-delist path: `SYN17`–`SYN20`
  (2020-10-01), `SYN37`–`SYN38` (2021-06-01).
- Late joiners: `SYN21`–`SYN24` (ADD 2020-06-01).
- `REMOVE` then `REENTRY` after a gap: `SYN29`–`SYN32`.
- Opposite return paths: `SYN33`/`SYN34` early-bad then late-good,
  `SYN35`/`SYN36` early-good then late-bad (regime cut 2021-01-01).
- Same-day multiple changes: 2020-06-01 (4 ADDs), 2020-07-01
  (4 REMOVEs + 4 REENTRYs), 2020-09-01 (4 REMOVEs), 2020-10-01
  (4 DELISTs), 2020-04-01 (4 REMOVEs), 2020-12-01 (2 REMOVEs +
  2 REENTRYs).

Missing-return and duplicate-row defects are **not** in these legal
fixtures. They are produced on demand by
`generate_error_examples()` for validator tests only.

## Scenarios (`scenarios.json`)

30 scenarios (`S01`–`S30`): each is a full input manifest plus
`start_date`, `end_date`, `snapshot_date` and `missing_policy`
(`strict` except `S29`/`S30`, which use `exclude_missing`).
Windows and snapshots are chosen to hit every boundary in the
membership plan (event days, the day before/after a boundary,
same-day-change dates, delisting dates, single-day windows, full
panel).

## Regeneration (deterministic)

```bash
PYTHONPATH=src python -m universe_ghost.synthetic.generator \
    --output fixtures/synthetic_40
```

Same seed → byte-identical output. Verify with
`tests/unit/test_synthetic_contract.py`.
