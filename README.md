# UniverseGhost (P046)

Historical index-universe reconstruction and static-vs-point-in-time
survivor-bias comparison. SPEC 1.0.0. Local-first, CPU-only, no paid APIs,
no GPU, no runtime LLM.

## Status

Implemented and frozen-candidate complete (SPEC 1.0.0, T001–T012
plus FIX-DEMO-01, FIX-T008-T009-01 and FIX-PERF-01):

- **Core:** historical index-universe reconstruction
  (`core/membership`, half-open `[valid_from, valid_to)` intervals),
  static-vs-point-in-time survivor-bias comparison
  (`core/portfolio`, equal-weight daily rebalanced, joint-day rule),
  metrics (`core/metrics`, 252-trading-day annualisation) and the
  log-wealth-gap waterfall (`core/waterfall`).
- **UI:** single-page Streamlit dashboard (`app.py`) — synthetic-demo
  load, CSV/manifest upload, input validation located by file/line/
  field, timeline / wealth-curve / waterfall charts, report export.
  Only `READY` is shown green; `INCOMPLETE`, `PARTIAL_COVERAGE`,
  `DELISTING_RETURN_NOT_VERIFIED` and `ZERO_WEALTH` are warnings,
  never a pass.
- **Data:** synthetic fixtures only (40 securities,
  `fixtures/synthetic_40/`, program-generated, fixed seed). No real
  market data, no network at runtime.
- **Tests:** 343 passed (`python -m pytest -q`, no PYTHONPATH
  needed), including a stdlib-only Oracle with 30 scenarios at
  1e-12 parity (`artifacts/test/parity_report.txt`: 30/30 PASS,
  worst max abs error 0.0).
- **Performance:** 500 securities × 10 years full pipeline in
  **7.11 s** (gate ≤ 10 s, PASS; second run 6.89 s) — see
  `artifacts/performance/PERFORMANCE_REPORT.md`.
- **Release gate:** `python scripts/verify_release.py --strict`
  (10 checks: files, loopback-only config, licence notices,
  source manifest, clean git tree, full pytest, Oracle suite,
  30/30 parity, demo + report schema, performance gate).

See `ENVIRONMENT.md` for the measured environment and frozen
dependency versions, and `THIRD_PARTY_NOTICES.md` for the
dependency-licence scan (44 packages: 43 permissive, certifi
under MPL-2.0 weak copyleft).

## Quick start (Linux)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pytest -q
python -m streamlit run app.py --server.address 127.0.0.1
```

The app binds to loopback (`127.0.0.1`) only and never listens on a public
address. Streamlit usage statistics are disabled
(`.streamlit/config.toml`: `browser.gatherUsageStats = false`).

## Layout

- `src/universe_ghost/` — product package (`domain`, `core`, `io`,
  `synthetic`, `ui`)
- `tests/` — `unit`, `oracle`, `integration`, `e2e`
- `fixtures/synthetic_40/` — synthetic fixtures (40 securities, T002/T005)
- `scripts/` — `run_demo.py`, `verify_release.py`
- `artifacts/` — generated test / performance / release artefacts

## License

MIT. See `LICENSE` and `THIRD_PARTY_NOTICES.md`.
