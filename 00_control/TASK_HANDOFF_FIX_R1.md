TASK_ID: P046-FIX-R1
PROJECT_ID: P046
BASE_COMMIT: 98b80ac (R1 verdict record; R1 freeze tagged r1-freeze at 5a2f265)
GOAL: Fix GPT final-review R1 findings (FAIL 0/1/2/1) and re-freeze for R2: P1 membership-timeline date axis + event markers; P2 waterfall category year axis; P2 MPL-2.0 licence wording; P3 duplicate waterfall disclaimer. UI + docs only; core algorithm and Oracle expectations unchanged.
FREEZE_COMMIT: the commit carrying this record (business-source changes in b6438ab + Astra P3 dispositions + gate logs in 56d9c27; source.zip = git archive of the freeze commit named in 08_release/release_manifest.json)

FIXES:
- FIX-R1-01 (P1): src/universe_ghost/ui/charts.py timeline layout now sets xaxis {"title": "Date", "type": "date"} explicitly. Bar trace keeps date bases + millisecond durations; ADD/REENTRY/REMOVE/DELIST marker traces (datetimes) share the same date axis. Regression test test_timeline_xaxis_is_explicit_date_axis asserts layout.xaxis.type == "date", serialized JSON carries the type, every trace sits on the default x axis, marker x values are datetimes, bar bases are datetimes, bar widths equal CSV interval durations in ms, markers visible. Fail-before verified (test fails on pre-fix code).
- FIX-R1-02 (P2): waterfall layout xaxis {"title": "Year", "type": "category"}; regression test test_waterfall_year_axis_is_explicit_category (fail-before verified).
- FIX-R1-03 (P2): THIRD_PARTY_NOTICES.md verdict rewritten — 43/44 permissive, certifi 2026.11.20 MPL-2.0 weak (file-level) copyleft, unmodified-dependency compatibility stated; README.md licence line corrected; release_manifest.json non_permissive now lists certifi. 44-package list unchanged.
- FIX-R1-04 (P3): duplicate disclaimer removed — st.caption(WATERFALL_NOTE) deleted from ui/components.py render_log_wealth_waterfall and from app.py; the figure annotation (WATERFALL_DISCLAIMER) is the single display. ZERO_WEALTH annotation now also carries the disclaimer (Astra P3 disposition).

BROWSER EVIDENCE (real headless Chrome 159 via CDP against Streamlit on 127.0.0.1:8502, demo loaded + analysis run):
- Timeline rendered x ticks: Jan 2020, Apr 2020, Jul 2020, Oct 2020, Jan 2021, Apr 2021, Jul 2021, Oct 2021, Jan 2022; legend membership/ADD/REENTRY/REMOVE/DELIST; all four marker styles visible on the bars.
- Waterfall rendered x ticks: 2020, 2021, total D (no fractional ticks); disclaimer appears once.
- Screenshots: artifacts/e2e/05_timeline.png (SHA-256 462effe3…), 06_waterfall.png (d337a220…), 08_fix_r1_fullpage.png (40a7a8b1…). Before evidence: R1 screenshot 05_timeline.png at r1-freeze (axis 0/10B…60B).

INDEPENDENT REVIEW: Codex gpt-6.3-astra, VERDICT: PASS (P1/P2 none; 2 P3 both fixed in this round). Record: FIX_R1_REVIEW.md.

GATES (Python 3.12.3, .venv, logs in 00_control/R2_REVERIFY_LOGS/):
- pytest: 345 passed (343 R1 + 2 new axis tests), exit 0.
- oracle: 20 passed. parity: 30/30 PASS tol 1e-12, worst err 0.000e+00.
- demo: report hash aa2f91a7…91fc0 (baseline unchanged).
- perf: run1 8.06 s, run2 6.95 s, determinism hash ca700f35…b1e8d. One contended run2 attempt recorded 11.66 s at load ~5 and was re-run; disclosed, same load sensitivity as R1 caveat.
- verify_release --strict: recorded in 07_evidence/run_logs/verify_release_strict.log and release_manifest.json.

RE-FREEZE: source.zip = git archive of the freeze commit; FILE_MANIFEST.csv, SHA256SUMS.txt, GIT.bundle regenerated; review packs rebuilt from the new tree; 06_reviews adds GPT_FINAL_REVIEW_R1.md + FIX_R1_REVIEW.md; 00_control/R1_REVERIFY_LOGS/ uploaded to Drive (GPT R1 could not find them). Drive folder 1PLmNi72RtZoUFuahNsgVNalyczGWXzdX; file ids recorded in R2_BRIEF.md.
STATUS: FIX-R1 complete; R2 brief ready for main chat to send (round 2/5).
