TASK_ID: P046-T005
PROJECT_ID: P046
BASE_COMMIT: 10fd12a
GOAL: Independent Oracle and deterministic expected results for the 30 synthetic scenarios (SPEC 1.0.0, PROJECT_BOOK §7/§8.1, IMPLEMENTATION_PLAN §7 P046-T005 / §8.1). Oracle built in a fresh session, independent of the production implementer; it never imports, calls, copies or reads any production code under src/universe_ghost/core/.
INPUTS:
- ~/workspace/verify/p046/PROJECT_BOOK.md (SPEC 1.0.0) §7.1/§7.3/§7.4/§7.5, §8.1 three-day hand-worked example
- ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §7 (P046-T005), §8.1 (Oracle independence), §12 (handoff format)
- Base commit 10fd12a (T001+T002 merged): fixtures/synthetic_40/{universe_membership.csv (74 rows, 40 symbols), returns.csv (15,606 rows, 523 trading days 2020-01-01–2021-12-31), scenarios.json (30 scenarios S01–S30, seed 20261129, generator 1.0.0), manifest.json}
ALLOWED_PATHS:
- tests/oracle/ (ug_oracle.py, test_oracle.py, test_portfolio_parity.py, ORACLE_README.md)
- tests/fixtures/oracle_expected.json
- 00_control/TASK_HANDOFF_T005.md (this file; a read-only copy also placed in the main repo for coordinator acceptance)
FORBIDDEN_PATHS:
- src/universe_ghost/ (any production implementation; not modified, not read except domain/synthetic inputs as raw fixtures — the Oracle reads only the raw CSV/JSON fixtures, never core/)
- requirements.lock, pyproject.toml, .streamlit/config.toml, product contract files
OUTPUT_PATHS:
- tests/oracle/ug_oracle.py (448 lines; stdlib only: csv/json/math/hashlib/datetime; plain for-loops; computes daily U(t), static pool, equal-weight daily returns, wealth, cumulative return, CAGR with 252-day annualisation, annual/total log-wealth-gap)
- tests/oracle/test_oracle.py (303 lines; Oracle self-tests)
- tests/oracle/test_portfolio_parity.py (267 lines; parity framework: Oracle double-computation cross-check + TODO(T006) production-parity hook; imports no production module)
- tests/oracle/ORACLE_README.md (fixed seed, inputs, output format, isolation statement, scenario status summary)
- tests/fixtures/oracle_expected.json (4.9 MB; single file keyed by scenario id S01–S30; per-scenario daily member sets, daily returns, wealth, CAGR, annual log-gap, status, coverage, missing detail; input SHA-256 recorded inside)
COMMANDS_RUN:
- git worktree add ~/workspace/p046-establishment-t005 -b p046-t005 10fd12a
- PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python tests/oracle/ug_oracle.py --fixtures fixtures/synthetic_40 --out tests/fixtures/oracle_expected.json
- PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/oracle -q
- PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q (full suite, regression check)
- PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall tests/oracle
- ~/workspace/p046-establishment/.venv/bin/python -m py_compile tests/oracle/ug_oracle.py
EXIT_CODES:
- worktree add: 0
- oracle generation: 0
- pytest tests/oracle: 0 (16 passed)
- pytest (full suite): 0 (65 passed)
- compileall tests/oracle: 0
- py_compile ug_oracle.py: 0
TEST_RESULTS:
- tests/oracle: 16 passed, 0 failed (12 Oracle self-tests + 4 parity-framework tests).
- Three-day hand-worked example (§8.1) verified exactly: PIT wealth 0.945 (cumulative -5.50%), static wealth 1.157625 (cumulative +15.7625%), cumulative gap 21.2625 pp, all within 1e-12 (CAGR checked with relative 1e-12: exponent 252/3 = 84 amplifies a 1-ulp wealth difference to ~1e-9 absolute, so absolute 1e-12 is not meaningful there; see test comment).
- Boundary tests: valid_from inclusive, valid_to exclusive, adjacent intervals [a,b)/[b,c) non-overlapping; REMOVE/DELIST rows never define intervals.
- ZERO_WEALTH: single-member pool with a -1.0 day gives wealth 0.0, cumulative -1.0, waterfall_status ZERO_WEALTH, annual/total log-gap null (no finite log difference fabricated).
- Missing data: strict + missing static member -> INCOMPLETE, missing listed in missing_detail, daily return is the mean over eligible members only (missing never counted as 0); exclude_missing -> PARTIAL_COVERAGE with mean_coverage reported.
- Double-computation cross-check: a second, independently structured implementation (symbol-outer accumulation with math.fsum) in test_portfolio_parity.py agrees with oracle_expected.json on all 30 scenarios to 1e-12 (daily returns, wealth, CAGR, annual/total log-gap, member sets, status).
- Waterfall identity sum(D_y) == total D == ln(W_static/W_pit) holds for every scenario with a defined waterfall.
- Independence checks: AST/token-level test asserts ug_oracle.py imports no universe_ghost/pandas/numpy/duckdb/pydantic and contains no universe_ghost code token; AST-level test asserts neither Oracle test file imports any universe_ghost module.
- Determinism: regenerating oracle_expected.json reproduces the identical SHA-256 (9fc198557ef75f0e2166d2cc2398b363be09b43c9f7ee816cb8fb080e844f2c3) across runs.
EVIDENCE_PATHS:
- tests/oracle/ug_oracle.py, tests/oracle/test_oracle.py, tests/oracle/test_portfolio_parity.py, tests/oracle/ORACLE_README.md
- tests/fixtures/oracle_expected.json
- Worktree branch p046-t005 (commit recorded below; this handoff is committed in the worktree)
CHANGED_FILES:
- tests/oracle/ug_oracle.py (new)
- tests/oracle/test_oracle.py (new)
- tests/oracle/test_portfolio_parity.py (new)
- tests/oracle/ORACLE_README.md (new)
- tests/fixtures/oracle_expected.json (new)
SHA256:
- tests/oracle/ug_oracle.py: 5c333388a31aa49884e5a39278f25c9eb341e86de64384d4ae0ad549db1e142d
- tests/oracle/test_oracle.py: 7da2ec815c87488cd9c4e66e75b2ebce56925e630f231de4670be1b20805330e
- tests/oracle/test_portfolio_parity.py: 8c46f719563ff41c24e2201790371654b3fce577b9fa03a05fe271fbb3fb3acc
- tests/oracle/ORACLE_README.md: b6d8290d0cf11a129fdbd3277212d7b50745edec683b5b32959fca577035852b
- tests/fixtures/oracle_expected.json: 9fc198557ef75f0e2166d2cc2398b363be09b43c9f7ee816cb8fb080e844f2c3
KNOWN_LIMITATIONS:
- Scenario statuses are honest, not all READY: READY 14 (S06, S07, S08, S13, S14, S15, S17, S18, S19, S23, S24, S27, S28, S30), INCOMPLETE 15 under strict (S01–S05, S09–S12, S16, S20–S22, S25, S26), PARTIAL_COVERAGE 1 (S29). The INCOMPLETE cases are the expected static-pool effect: a snapshot member has no return row before its ADD day or after its exit, so under strict the analysis cannot claim completeness (spec §13.3 anticipates this). Their metrics are the eligible-member arithmetic only, flagged complete:false, and must not be presented as completeness-passed conclusions. S30 is exclude_missing but has no missing member-day in its window, so it is READY — status reflects actual coverage, not the policy name.
- No scenario in S01–S30 hits ZERO_WEALTH (minimum panel return ~-5.5%); that branch is covered only by the hand-built test in test_oracle.py.
- S01 spot values: static members 28, n=523, static cumulative +13.3988818084%, PIT cumulative +17.0475760317%, CAGR gap -1.633664 pp, total log-gap -0.031668954245 (2020: -0.031196891590, 2021: -0.000472062655).
- The Oracle file was first written as tests/oracle/oracle.py and renamed to ug_oracle.py: pytest imports the tests as the tests.oracle package, so a top-level module named oracle.py is shadowed by the package's __init__.py. Renaming was the fix; no test logic changed.
- Production parity test is a TODO(T006) hook: no production portfolio module exists at base commit 10fd12a, so test_portfolio_parity.py currently cross-checks the Oracle against itself (second implementation) rather than against production code. T006 must add the production comparison in that file against oracle_expected.json.
ROLLBACK_COMMIT: 10fd12a
STATUS: PASS
