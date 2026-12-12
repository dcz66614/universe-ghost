# P046 FIX-R1 — independent Astra review record

- Date: 2026-12-12 (FIX-R1 round)
- Reviewer: Codex gpt-6.3-astra (codex-0.177.3), independent of the implementer; defensive responsible-disclosure framing, read-only local analysis.
- Object: FIX-R1 diff 98b80ac..b6438ab (11 files: charts.py, components.py, app.py, 2 test files, README.md, THIRD_PARTY_NOTICES.md, scripts/package_release.py, 3 screenshots) against GPT R1 findings P1-R1-01 / P2-R1-01 / P2-R1-02 / P3-R1-01.
- Browser evidence supplied to the reviewer: real headless-Chrome CDP session against the Streamlit app — timeline ticks "Jan 2020 … Jan 2022", legend membership/ADD/REENTRY/REMOVE/DELIST, all four marker styles visible; waterfall ticks "2020, 2021, 总计 D"; disclaimer shown once. Reviewer independently ran both affected integration test modules: 46 passed.

## Verdict

VERDICT: PASS (P1 none, P2 none, 2 P3)

- Timeline date axis: PASS — datetime bases + ms durations + datetime markers on explicit date axis; naive-midnight datetimes consistent; no timezone/epoch defect.
- Waterfall year axis: PASS — explicit categorical coordinates.
- Duplicate disclaimer: PASS — both caption calls removed; figure annotation is the sole display path for the normal waterfall.
- Licence wording: PASS — README, THIRD_PARTY_NOTICES and package_release.py consistently classify certifi as MPL-2.0 weak copyleft; counts sum to 44.
- Regression coverage: PASS with limitation.

## P3 findings and disposition

1. New axis tests guard configuration but could pass despite a rendering regression (wrong duration units, invisible markers, secondary-axis assignment); JSON substring assertions lack structural specificity. **Disposition: fixed in this round** — tests now assert every trace sits on the default x axis, bar widths equal CSV interval durations in ms, and marker traces are visible; browser screenshot evidence is committed (artifacts/e2e/05_timeline.png, 06_waterfall.png, 08_fix_r1_fullpage.png).
2. ZERO_WEALTH early-return figure shows its explanatory annotation without the CAGR disclaimer now that both captions are gone. **Disposition: fixed in this round** — WATERFALL_DISCLAIMER appended to the ZERO_WEALTH annotation so the §7.5 disclaimer is present in every waterfall state.

Post-P3-fix re-run: tests/integration/test_membership_view.py + test_return_charts.py + tests/unit/test_waterfall.py — 60 passed.
