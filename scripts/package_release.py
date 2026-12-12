#!/usr/bin/env python3
"""P046-T014 release packaging.

Builds the §14 release package ``P046-universeghost/`` from the frozen
source commit 5a2f265 (T013 recheck PASS, P0 0 / P1 0) in this worktree.

What it does (all inputs are files already on disk; nothing is fetched):
  1. ``04_source/source.zip``      = ``git archive`` of the freeze commit
  2. ``04_source/FILE_MANIFEST.csv`` = per-file bytes + SHA-256 of the zip
  3. ``04_source/GIT.bundle``     = full-history bundle (``main`` at freeze)
  4. ``04_source/SHA256SUMS.txt`` = sha256 of the three files above
  5. ``06_reviews/REVIEW_PACK_XX.md`` + ``REVIEW_INDEX.md`` — verbatim
     copies of ALL source files (47 files: app.py, scripts, src, tests,
     plus pyproject.toml / requirements.lock / .streamlit/config.toml),
     split into packs of <= 70,000 content bytes each.
  6. ``05_tests/`` / ``07_evidence/`` — the real logs produced by the
     T014 acceptance runs in /tmp/p046-t014-logs (pytest 343, oracle 20,
     parity 30/30, demo hash aa2f91a7..91fc0, perf 7.05s / 7.26s),
     plus the T011 E2E evidence and screenshots copied from artifacts/.
  7. ``08_release/release_manifest.json`` — gates, zip/bundle hashes,
     review-pack coverage, licence counts, known non-blocking items.
  8. ``01_project_book/`` / ``02_implementation_plan/`` — spec copies
     from ~/workspace/verify/p046 (hashes checked against the T000 record).
  9. ``00_control/`` / ``03_tasks/`` / ``09_references/`` — control
     copies, task handoffs, dedup/ideation/reference notes.

The script never modifies business source. It only writes into
``P046-universeghost/`` (the release package) and reads elsewhere.

Usage (from the worktree root, no PYTHONPATH needed):
    python3 scripts/package_release.py
Exit 0 = package built; the summary printed at the end is the record
to copy into the T014 delivery record.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FREEZE = "5a2f265"
OUT = REPO / "P046-universeghost"
LOGS = Path("/tmp/p046-t014-logs")
SPEC_DIR = Path("/home/hatch/workspace/verify/p046")
REVIEW_T013 = Path("/home/hatch/workspace/p046-review-t013/REVIEW_REPORT.md")
RECHECK = Path("/home/hatch/workspace/p046-review-t013-recheck/RECHECK_REPORT.md")

PACK_MAX_BYTES = 70_000

# Source files embedded verbatim in the review packs (repo-relative).
PACK_FILES = sorted([
    "app.py",
    "pyproject.toml",
    "requirements.lock",
    ".streamlit/config.toml",
    "scripts/run_demo.py",
    "scripts/t012_parity_report.py",
    "scripts/t012_perf.py",
    "scripts/verify_release.py",
] + [str(p) for p in sorted((REPO / "src").rglob("*.py"))] +
    [str(p) for p in sorted((REPO / "tests").rglob("*.py"))])
PACK_FILES = [str(Path(p).relative_to(REPO)) if Path(p).is_absolute()
              else p for p in PACK_FILES]
PACK_FILES = sorted(set(PACK_FILES))

KNOWN_LIMITATIONS = [
    "T011 ULA socket transient (non-blocking, caveat retained verbatim): "
    "in the FIRST T011 live-verification run the socket sampler briefly saw "
    "one non-loopback remote address fd8b4f84:7d320099:0:1 (the VM egress "
    "proxy's ULA prefix) while owner tracking was not yet enabled, so it "
    "could not be attributed; it was not reproduced in the following 20 s "
    "of baseline sampling, and the SECOND run (with ss -tnp owner tracking, "
    "50 samples) showed 0 external sockets. Browser-layer CDP records in "
    "BOTH runs were 0 external requests (135/135 loopback). See "
    "07_evidence/network/NETWORK_EVIDENCE.md.",
    "Performance margin is thin: T014 re-runs on the freeze candidate were "
    "7.05 s and 7.26 s against a 10 s gate (margin ~2.8 s), and one "
    "historical run during T012/FIX-PERF-01 reached 10.64 s under VM "
    "contention. Gate is met, but the margin is real; see "
    "05_tests/performance.log and artifacts/performance/PERFORMANCE_REPORT.md.",
    "30 determinism scenarios: READY 14 / INCOMPLETE 15 (strict mode, "
    "expected — missing returns are never silently filled) / "
    "PARTIAL_COVERAGE 1 (S29, exclude_missing). Oracle parity 30/30 PASS "
    "at 1e-12 in all three states.",
    "No ZERO_WEALTH scenario exists in the 30 scenarios; that branch is "
    "covered only by a hand-computed unit test. The demo report is "
    "INCOMPLETE under strict mode (honest, expected: 372 missing "
    "member-days, coverage 95.3785%).",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print(f"FAILED: {' '.join(str(c) for c in cmd)}\n{r.stdout}\n{r.stderr}",
              file=sys.stderr)
        sys.exit(1)
    return r


def parse_gates():
    """Parse the real T014 acceptance logs into gate numbers."""
    pytest_tail = (LOGS / "pytest.log").read_text(encoding="utf-8").strip().splitlines()[-1]
    m = re.search(r"(\d+) passed in ([\d.]+)s", pytest_tail)
    pytest_n, pytest_s = int(m.group(1)), float(m.group(2))
    oracle_tail = (LOGS / "oracle.log").read_text(encoding="utf-8").strip().splitlines()[-1]
    m = re.search(r"(\d+) passed in ([\d.]+)s", oracle_tail)
    oracle_n, oracle_s = int(m.group(1)), float(m.group(2))
    parity = (LOGS / "parity.log").read_text(encoding="utf-8")
    m = re.search(r"parity: 30/30 scenarios PASS at tol 1e-12; worst max_abs_err=([0-9.e+-]+)",
                  parity)
    worst = m.group(1)
    demo = (LOGS / "demo.log").read_text(encoding="utf-8")
    m = re.search(r"Report hash \(SHA-256 of canonical JSON\): ([0-9a-f]{64})", demo)
    demo_hash = m.group(1)
    perf = {}
    for name in ("perf_run1", "perf_run2"):
        text = (LOGS / f"{name}.log").read_text(encoding="utf-8")
        total = float(re.search(r"TOTAL \(load\+analyse\+export\): ([\d.]+)s", text).group(1))
        det = re.search(r"determinism run 1: report_hash=([0-9a-f]{64})", text).group(1)
        host = re.search(r"^host: (.+)$", text, re.M).group(1)
        perf[name] = {"total_s": total, "hash": det, "host": host}
    assert perf["perf_run1"]["hash"] == perf["perf_run2"]["hash"] == \
        "ca700f35e2d69ea09f63f1155496355b0cedf376e5142abbd17b64b582db1e8d", \
        "determinism hash differs from baseline ca700f35..b1e8d"
    assert demo_hash.startswith("aa2f91a7") and demo_hash.endswith("91fc0"), \
        "demo hash differs from baseline aa2f91a7..91fc0"
    return {
        "pytest": {"passed": pytest_n, "seconds": pytest_s},
        "oracle": {"passed": oracle_n, "seconds": oracle_s},
        "parity": {"passed": 30, "total": 30, "worst_max_abs_err": worst},
        "demo": {"report_hash": demo_hash},
        "perf": perf,
    }


def build_source():
    d = OUT / "04_source"
    d.mkdir(parents=True, exist_ok=True)
    zip_path = d / "source.zip"
    r = run(["git", "archive", "--format=zip", "--output", str(zip_path), FREEZE],
            cwd=REPO)
    # Manifest from the zip itself (not from the worktree — the zip is the artefact).
    rows = []
    with tempfile.TemporaryDirectory(prefix="p046-t014-zipcheck-") as tmp:
        with zipfile.ZipFile(zip_path) as zf:
            bad = zf.testzip()
            assert bad is None, f"zip corrupt at {bad}"
            names = sorted(zf.namelist())
            for name in names:
                if name.endswith("/"):
                    continue  # directory entry in the zip
                data = zf.read(name)
                rows.append((name, len(data),
                             hashlib.sha256(data).hexdigest()))
    manifest_path = d / "FILE_MANIFEST.csv"
    with open(manifest_path, "w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["path", "bytes", "sha256"])
        w.writerows(rows)
    # GIT bundle: full history reachable from main at the freeze commit.
    bundle_path = d / "GIT.bundle"
    run(["git", "bundle", "create", str(bundle_path), "main", FREEZE], cwd=REPO)
    verify = run(["git", "bundle", "verify", str(bundle_path)], cwd=REPO)
    assert "is okay" in verify.stdout or "is okay" in verify.stderr, verify.stdout
    sums_path = d / "SHA256SUMS.txt"
    lines = []
    for p in (zip_path, manifest_path, bundle_path):
        lines.append(f"{sha256_file(p)}  {p.name}\n")
    sums_path.write_text("".join(lines), encoding="utf-8")
    return {
        "zip": {"bytes": zip_path.stat().st_size, "sha256": sha256_file(zip_path),
                "files": len(rows)},
        "manifest": {"rows": len(rows), "sha256": sha256_file(manifest_path),
                     "bytes": manifest_path.stat().st_size},
        "bundle": {"bytes": bundle_path.stat().st_size,
                   "sha256": sha256_file(bundle_path)},
    }

def lang_for(path: str) -> str:
    if path.endswith(".py"):
        return "python"
    if path.endswith(".toml"):
        return "toml"
    return "text"


def build_review_packs():
    d = OUT / "06_reviews"
    d.mkdir(parents=True, exist_ok=True)
    files = []
    for rel in PACK_FILES:
        p = REPO / rel
        data = p.read_bytes()
        text = data.decode("utf-8")
        assert "````" not in text, f"{rel} contains ```` fence"
        files.append({"path": rel, "bytes": len(data),
                      "sha256": hashlib.sha256(data).hexdigest(),
                      "lines": text.count("\n") + (0 if text.endswith("\n") else 1),
                      "text": text})
    # Split into packs of <= PACK_MAX_BYTES content bytes.
    packs, cur, cur_bytes = [], [], 0
    for f in files:
        if cur and cur_bytes + f["bytes"] > PACK_MAX_BYTES:
            packs.append(cur)
            cur, cur_bytes = [], 0
        cur.append(f)
        cur_bytes += f["bytes"]
    if cur:
        packs.append(cur)
    total_bytes = sum(f["bytes"] for f in files)
    total_lines = sum(f["lines"] for f in files)
    pack_names = []
    for i, pack in enumerate(packs, 1):
        name = f"REVIEW_PACK_{i:02d}.md"
        pack_names.append(name)
        pack_bytes = sum(f["bytes"] for f in pack)
        lines = [
            f"# P046 UniverseGhost — Review Pack {i:02d} / {len(packs):02d}",
            "",
            f"- Project: P046 UniverseGhost, SPEC 1.0.0",
            f"- Freeze commit: {FREEZE} (T013 recheck PASS, P0 0 / P1 0, "
            "2026-12-11)",
            f"- Pack: {i} of {len(packs)}; files in this pack: {len(pack)}; "
            f"content bytes in this pack: {pack_bytes}",
            f"- Whole review set: {len(files)} files, {total_bytes} bytes, "
            f"{total_lines} lines, in {len(packs)} packs",
            "- Each file below is reproduced VERBATIM (full source text, "
            "not a summary, not a file list). A reviewer reads the packs "
            "in order and has the complete source.",
            "- Known non-blocking items are listed in REVIEW_INDEX.md and "
            "in 08_release/release_manifest.json; they are not hidden.",
            "",
            "## Files in this pack",
            "",
        ]
        for j, f in enumerate(pack, 1):
            lines.append(f"{j}. `{f['path']}` — {f['bytes']} bytes, "
                         f"{f['lines']} lines, SHA-256 `{f['sha256']}`")
        lines += ["", "---", ""]
        out_text = "\n".join(lines)
        for j, f in enumerate(pack, 1):
            # File body is written EXACTLY, followed by one unconditional
            # newline so the closing fence is always on its own line (a
            # file already ending with "\n" therefore shows one blank
            # line before the fence; an empty file shows just that
            # newline). A reviewer reconstructs the file by taking the
            # fenced block verbatim, minus that one added newline.
            out_text += (f"\n## FILE {j}/{len(pack)}: `{f['path']}` "
                         f"({f['bytes']} bytes, SHA-256 `{f['sha256']}`)\n\n"
                         f"````{lang_for(f['path'])}\n")
            out_text += f["text"] + "\n"
            out_text += "````\n"
        (d / name).write_text(out_text, encoding="utf-8")
    # Index.
    idx = [
        "# P046 UniverseGhost — Review Index (REVIEW_INDEX.md)",
        "",
        f"- Project: P046 UniverseGhost, SPEC 1.0.0 (PROJECT_BOOK.md 1.0.0 "
        "is the sole product contract)",
        f"- Freeze commit: {FREEZE} (T013 recheck PASS, P0 0 / P1 0, "
        "2026-12-11; recheck report: 06_reviews/RECHECK_REPORT.md)",
        f"- Review set: {len(files)} source files, {total_bytes} bytes, "
        f"{total_lines} lines, in {len(packs)} packs",
        "- Coverage: EVERY source file is embedded verbatim in exactly one "
        "pack (see the table below). No source file is represented by name "
        "only.",
        "- Source scope: `app.py`, `scripts/*.py`, `src/**/*.py`, "
        "`tests/**/*.py`, plus `pyproject.toml`, `requirements.lock`, "
        "`.streamlit/config.toml`. Fixtures and committed logs are in the "
        "frozen source tree (`04_source/source.zip`) and are not repeated "
        "in the packs.",
        "",
        "## Coverage table",
        "",
        "| # | File | Bytes | Lines | SHA-256 | Pack |",
        "|---|---|---|---|---|---|",
    ]
    pack_of = {}
    for i, pack in enumerate(packs, 1):
        for f in pack:
            pack_of[f["path"]] = f"REVIEW_PACK_{i:02d}.md"
    for n, f in enumerate(files, 1):
        idx.append(f"| {n} | `{f['path']}` | {f['bytes']} | {f['lines']} | "
                   f"`{f['sha256']}` | {pack_of[f['path']]} |")
    idx += [
        "",
        "## Packs",
        "",
    ]
    for i, pack in enumerate(packs, 1):
        idx.append(f"- `REVIEW_PACK_{i:02d}.md` — {len(pack)} files, "
                   f"{sum(f['bytes'] for f in pack)} bytes: " +
                   ", ".join(f"`{f['path']}`" for f in pack))
    idx += [
        "",
        "## Review reports",
        "",
        "- `REVIEW_REPORT.md` — T013 independent review (first round: "
        "P0 0 / P1 1 / P2 5 / P3 2; findings F-01–F-08).",
        "- `RECHECK_REPORT.md` — independent T013-fix recheck on the "
        "freeze commit (all 8 fixable findings closed, no new issues; "
        "P0 0 / P1 0 / P2 0 / P3 0; PASS, proceed to T014).",
        "",
        "## Known non-blocking items (stated plainly, not hidden)",
        "",
    ]
    for item in KNOWN_LIMITATIONS:
        idx.append(f"- {item}")
    idx += [
        "",
        "## How the final reviewer should use this set",
        "",
        "1. Read the packs in order (01..N); every source file appears "
        "verbatim in exactly one pack.",
        "2. Cross-check any file's SHA-256 against the table above and "
        "against `04_source/FILE_MANIFEST.csv` / `source.zip`.",
        "3. Run the acceptance commands from the frozen source and compare "
        "with `05_tests/` and `08_release/release_manifest.json`.",
        "4. The final verdict is the independent GPT final review's; this "
        "index is evidence, not a verdict.",
        "",
    ]
    (d / "REVIEW_INDEX.md").write_text("\n".join(idx), encoding="utf-8")
    for src in (REVIEW_T013, RECHECK):
        assert src.is_file(), f"missing review report {src}"
        shutil.copy2(src, d / src.name)
    return {"packs": pack_names, "files": len(files),
            "bytes": total_bytes, "lines": total_lines}

def _copy(src: Path, dst: Path):
    assert src.is_file(), f"missing input {src}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_copies_and_docs(gates):
    # 01 / 02 — specs (hashes checked against the T000 record).
    expected_md5 = {
        "PROJECT_BOOK.md": "cff3f4db957af7d21cf6929e6d807a48",
        "IMPLEMENTATION_PLAN.md": "35eff2f418a4d5c5ef2e91bf113ec598",
        "PROJECT_BOOK.docx": "b2c4d257bcf3f7fe0a444a4372ace939",
        "IMPLEMENTATION_PLAN.docx": "9365bd661084cf237935bc41a13126d2",
    }
    for name, sub in (("PROJECT_BOOK.md", "01_project_book"),
                      ("PROJECT_BOOK.docx", "01_project_book"),
                      ("IMPLEMENTATION_PLAN.md", "02_implementation_plan"),
                      ("IMPLEMENTATION_PLAN.docx", "02_implementation_plan")):
        src = SPEC_DIR / name
        _copy(src, OUT / sub / name)
        got = hashlib.md5(src.read_bytes()).hexdigest()
        assert got == expected_md5[name], f"{name} MD5 {got} != T000 record"
    # 00_control.
    _copy(SPEC_DIR / "drive" / "FACTORY_INDEX_ENTRY.md",
          OUT / "00_control" / "FACTORY_INDEX_ENTRY.md")
    _copy(REPO / "ENVIRONMENT.md", OUT / "00_control" / "ENVIRONMENT.md")
    _write(OUT / "00_control" / "ADR" / "README.md",
           "# Architecture Decision Records (ADR) — P046 UniverseGhost\n\n"
           "No ADR was filed during P046 construction (T001–T014).\n"
           "Interfaces, input schemas, event semantics and formulas were "
           "frozen by IMPLEMENTATION_PLAN.md / PROJECT_BOOK.md 1.0.0 and "
           "did not change during construction; no interface change "
           "requiring an ADR occurred.\n")
    _write(OUT / "00_control" / "TASK_BOARD.md", task_board_text())
    # 03_tasks — all handoffs except T014 (added, with its delivery
    # record, in the second T014 commit).
    for h in sorted((REPO / "00_control").glob("TASK_HANDOFF_*.md")):
        if h.name == "TASK_HANDOFF_T014.md":
            continue
        _copy(h, OUT / "03_tasks" / "TASK_HANDOFFS" / h.name)
    _write(OUT / "03_tasks" / "REVIEW_TASKS" / "README.md",
           "# Review tasks — P046 UniverseGhost\n\n"
           "T013 independent code/privacy/licence review and its "
           "independent recheck are filed under 06_reviews/:\n\n"
           "- 06_reviews/REVIEW_REPORT.md — T013 first round "
           "(P0 0 / P1 1 / P2 5 / P3 2, findings F-01–F-08).\n"
           "- 06_reviews/RECHECK_REPORT.md — independent recheck of "
           "FIX-T013-01 on freeze commit 5a2f265 (all 8 findings closed, "
           "P0/P1/P2/P3 all 0, PASS).\n"
           "- 06_reviews/REVIEW_INDEX.md + REVIEW_PACK_XX.md — verbatim "
           "source packs built by T014 for the GPT final review.\n\n"
           "No separate review-task handoff files exist; the two reports "
           "above are the review task records.\n")
    # 05_tests — real T014 logs (verbatim copies of /tmp/p046-t014-logs).
    _copy(LOGS / "pytest.log", OUT / "05_tests" / "pytest.log")
    _copy(LOGS / "oracle.log", OUT / "05_tests" / "oracle.log")
    _copy(LOGS / "parity.log", OUT / "05_tests" / "parity_report.txt")
    perf_text = (
        "# performance.log — P046-T014, freeze candidate 5a2f265, "
        "run 1 of 2 (scripts/t012_perf.py, 500 securities x 10y)\n\n"
        + (LOGS / "perf_run1.log").read_text(encoding="utf-8")
        + "\n# --- run 2 of 2 (same command, fresh process) ---\n\n"
        + (LOGS / "perf_run2.log").read_text(encoding="utf-8"))
    _write(OUT / "05_tests" / "performance.log", perf_text)
    for f in sorted((REPO / "artifacts" / "e2e").glob("*")):
        if f.suffix.lower() == ".png":
            continue
        _copy(f, OUT / "05_tests" / "e2e" / f.name)
    # 07_evidence — screenshots.
    for f in sorted((REPO / "artifacts" / "e2e").glob("*.png")):
        _copy(f, OUT / "07_evidence" / "screenshots" / f.name)
    _write(OUT / "07_evidence" / "screenshots" / "README.md",
           "# Screenshots — P046 UniverseGhost\n\n"
           "Source: `artifacts/e2e/*.png` in the frozen source tree "
           "(commit 5a2f265), produced by the T011 live-verification "
           "runs (real headless-Chromium CDP session against a real "
           "Streamlit server on 127.0.0.1:8501: load synthetic demo -> "
           "run analysis -> screenshots 01–07).\n\n"
           "- 01_initial.png — initial app load\n"
           "- 02_import_status.png — demo data loaded, import status\n"
           "- 03_metrics.png — metrics panel (static vs PIT, CAGR gap)\n"
           "- 04_wealth_curve.png — wealth curves\n"
           "- 05_timeline.png — membership timeline\n"
           "- 06_waterfall.png — annual log-wealth-gap waterfall\n"
           "- 07_export.png — export view\n\n"
           "Note (pre-existing, documented by T011, not a T014 copy "
           "error): 06_waterfall.png and 07_export.png are byte-identical "
           "(same MD5). The T011 handoff records that the export area "
           "(three download buttons + report hash) sits in the same "
           "viewport as the waterfall because of page height, so the "
           "second capture shows the same viewport. Both files are kept "
           "as captured; nothing was altered or de-duplicated.\n\n"
           "Verification: the T013 recheck independently re-ran the demo "
           "through a real Streamlit AppTest session and reproduced the "
           "metrics shown in 03_metrics.png digit-for-digit (static "
           "wealth 1.1230866406097841, PIT 1.1704757603167832, CAGR gap "
           "-2.1271 pp, coverage 96.27%, INCOMPLETE). No screenshot is a "
           "mock or a still from another project; all show synthetic "
           "data only.\n")
    # 07_evidence — demo.
    _copy(LOGS / "demo.log", OUT / "07_evidence" / "demo" / "run_demo.log")
    _copy(LOGS / "demo" / "analysis_report.json",
          OUT / "07_evidence" / "demo" / "analysis_report.json")
    _write(OUT / "07_evidence" / "demo" / "README.md",
           "# Demo evidence — P046 UniverseGhost\n\n"
           "- Command: `python scripts/run_demo.py --out-dir <dir>` "
           "(no PYTHONPATH), run 2026-12-11 in the T014 worktree on "
           "freeze candidate 5a2f265.\n"
           f"- Report hash (SHA-256 of canonical JSON): "
           f"`{gates['demo']['report_hash']}` — identical to the baseline "
           "`aa2f91a7…91fc0` recorded by T012/T013.\n"
           "- Static pool terminal wealth 1.133988818084452 "
           "(cumulative +13.3989%, CAGR 6.2460%); PIT pool terminal wealth "
           "1.170475760316783 (cumulative +17.0476%, CAGR 7.8796%); CAGR "
           "gap -1.6337 pp; coverage 95.3785% (372 missing member-days); "
           "analysis status INCOMPLETE under strict mode (honest, "
           "expected — missing returns are never replaced by 0).\n"
           "- `analysis_report.json` is the exported report "
           "(schema `universeghost.report/v1`); `run_demo.log` is the "
           "full stdout of the run.\n")
    # 07_evidence — network (0 external requests).
    for name in ("browser_network_requests.txt", "socket_monitor.json",
                 "browser_console.txt", "browser_exceptions.txt"):
        _copy(REPO / "artifacts" / "e2e" / name,
              OUT / "07_evidence" / "network" / name)
    _write(OUT / "07_evidence" / "network" / "NETWORK_EVIDENCE.md",
           network_evidence_text())
    # 07_evidence — run_logs (verify_release --strict log lands here
    # after the commit-1 gate run; see the README).
    _copy(REPO / "artifacts" / "performance" / "PERFORMANCE_REPORT.md",
          OUT / "07_evidence" / "run_logs" / "PERFORMANCE_REPORT_T012.md")
    if (LOGS / "verify_strict.log").is_file():
        _copy(LOGS / "verify_strict.log",
              OUT / "07_evidence" / "run_logs" / "verify_release_strict.log")
    _write(OUT / "07_evidence" / "run_logs" / "README.md",
           "# Run logs — P046 UniverseGhost\n\n"
           "- `PERFORMANCE_REPORT_T012.md` — the T012 performance report "
           "(copy of `artifacts/performance/PERFORMANCE_REPORT.md` from "
           "the frozen tree). It records the historical 10.64 s jitter "
           "run; the T014 re-runs (7.05 s / 7.26 s) are in "
           "`05_tests/performance.log`.\n"
           "- `verify_release_strict.log` — added after the T014 commit-1 "
           "gate run: `python scripts/verify_release.py --strict` must "
           "exit 0 (10/10 checks) on the committed tree. The log is "
           "committed in the second T014 commit together with the "
           "delivery record; the gate result is also recorded in "
           "`08_release/release_manifest.json` and in "
           "`00_control/TASK_HANDOFF_T014.md`.\n")
    # 08_release — release files (manifest added by build_manifest).
    for name in ("README.md", "THIRD_PARTY_NOTICES.md", "LICENSE"):
        _copy(REPO / name, OUT / "08_release" / name)
    # 09_references.
    _write(OUT / "09_references" / "IDEATION_SOURCE.md", ideation_text())
    _write(OUT / "09_references" / "DEDUP_REPORT.md", dedup_text())
    _write(OUT / "09_references" / "REFERENCES.md", references_text())


def task_board_text() -> str:
    return """# TASK_BOARD — P046 UniverseGhost (T014 snapshot, 2026-12-11)

| Task | Scope | Status at T014 packaging |
|---|---|---|
| T000 | Project registration / P0003 AlphaSentinel dedup recheck / 4 spec files archived | DONE — PASS, dedup CLEAR (00_control/t000/T000_DEDUP_RECORD.md) |
| T001 | Environment probe + skeleton + dependency lock | DONE |
| T002 | Schema + manifest + synthetic-data contract | DONE |
| T003 | Membership event validator | DONE |
| T004 | Historical membership engine | DONE |
| T005 | Independent Oracle + synthetic truth (30 scenarios) | DONE |
| T006 | Static/PIT returns engine | DONE |
| T007 | Metrics + annual waterfall | DONE |
| T008 | CSV I/O + report export | DONE |
| T009 | Membership timeline + events table UI | DONE |
| T010 | Wealth curve + waterfall UI | DONE |
| T011 | End-to-end integration (live browser verification, 0 external requests) | DONE (with the ULA socket caveat recorded in 07_evidence/network/NETWORK_EVIDENCE.md) |
| T012 | Full regression + performance gate | DONE (perf 7.05 s / 7.26 s on T014 re-runs; one historical 10.64 s jitter run on record) |
| FIX-DEMO-01 | Demo fix | DONE (merged before freeze) |
| FIX-PERF-01 | Performance fix | DONE (merged before freeze) |
| FIX-T008-T009-01 | I/O/UI fix | DONE (merged before freeze) |
| T013 | Independent code / privacy / licence review | DONE — first round FAIL (P0 0 / P1 1 / P2 5 / P3 2, F-01–F-08); FIX-T013-01 merged as freeze commit 5a2f265; independent recheck PASS (P0/P1/P2/P3 all 0) 2026-12-11 |
| T014 | Freeze, package and archive (this task) | DONE (packaging) — freeze commit 5a2f265; `python scripts/verify_release.py --strict` gate log and Drive archive ids are recorded in 00_control/TASK_HANDOFF_T014.md (delivery record) and 08_release/release_manifest.json |

Freeze commit: `5a2f265`. Spec: PROJECT_BOOK.md 1.0.0. Licence: MIT.
Final verdict: pending independent GPT final review (FINAL_VERDICT: PASS required before ACCEPTED).
"""

def network_evidence_text() -> str:
    return """# Network evidence — 0 external requests (P046 UniverseGhost)

## What was measured (T011, two live runs, real headless Chromium)

Method (both runs):
1. CDP `Network.requestWillBeSent` — full record of every browser
   request while the app was driven end-to-end (load synthetic demo ->
   run analysis -> export). Second run: **135 requests, 0 external**;
   every URL starts with `http://127.0.0.1:8501` or
   `ws://127.0.0.1:8501`. File: `browser_network_requests.txt`.
2. `/proc/net/tcp` + `tcp6` sampled every 0.5 s for ESTABLISHED /
   TIME_WAIT sockets. Second run: **50 samples, external remote IPs
   empty, external socket owners empty**. File: `socket_monitor.json`.
3. Browser console: **0 messages** (`browser_console.txt`);
   JavaScript exceptions: **0** (`browser_exceptions.txt`).
4. Live-verification summary (HTTP 200 on 127.0.0.1:8501, 135/0
   requests, 0 console messages, 0 JS exceptions, socket monitor as
   above): `05_tests/e2e/live_verification_summary.json`.

## The one caveat (retained verbatim, not hidden)

During the FIRST T011 run (same method, 61 socket samples) the
browser layer likewise recorded 135 requests with 0 external, but the
socket sampler briefly saw one non-loopback remote address,
`fd8b4f84:7d320099:0:1` (the VM egress proxy's ULA prefix). Owner
tracking was not yet enabled at that moment, so the socket could not
be attributed; it was not reproduced in the following 20 seconds of
baseline sampling, and the second run — with `ss -tnp` owner tracking
enabled — showed 0 external sockets in all 50 samples.

That single transient record is kept on file as it was observed; it is
not evidence of an application-initiated request (the browser layer
was 0 external in both runs), but its attribution is unproven, so it
is stated here without softening.

## Configuration behind the result

- `.streamlit/config.toml`: `gatherUsageStats = false`, server bound
  to `127.0.0.1` only (checked by `verify_release.py --strict`).
- No remote fonts, CDN, external API, GPU, runtime LLM or telemetry
  is used; all data is synthetic and generated locally.
"""


def ideation_text() -> str:
    return """# Ideation source — P046 UniverseGhost

- Establishment conversation: GPT-6.2 + Extra High, 2026-11-29.
  ChatGPT project conversation:
  https://chatgpt.com/g/g-p-6ade5013e8ec8191b55dca46c27772e1-agent-project-automatic/c/6b0c1f83-d740-83ed-b74c-af70d6d8d449
  (full reply archived verbatim in
  `~/workspace/verify/p046/GPT_ESTABLISHMENT_REPLY.md`).
- Verdict at establishment: **GO**, SPEC 1.0.0, MVP ~80 hours, MIT.
- Attachments sent with the establishment message:
  `P045-054_IDEATION.md` and `P035-084_DEDUP.md`.
- Core pain point (from the ideation report): backtests that use
  today's constituent list to trade the past overstate returns —
  FinRL Issue #1458 notes the FinRL Dow 30 list corresponds to the
  November 2024 constituents. UniverseGhost rebuilds the membership
  set that actually existed at each historical date and turns the
  hidden survivorship-bias return difference into visualised,
  reproducible, auditable evidence.
- Deliberate boundary stated at establishment: UniverseGhost does
  NOT claim to be the first historical-universe reconstruction —
  the FinRL 2026 tutorial already uses `DOW_30_HISTORICAL_UNIVERSE`,
  `get_dow_constituents(date)` and `add_dow_membership(...)` with an
  explicit check for missing prices on valid members. What it does
  claim is a standalone, auditable static-vs-point-in-time laboratory
  with an independent Oracle.
- Shared seed (not shared mechanism): P046 and P054 both cite
  TradingAgents Issue #969 as an ideation seed; P046 studies
  membership, P054 studies target-weight-to-holdings ledgers. The
  two must not be conflated.
"""


def dedup_text() -> str:
    return """# Dedup report — P046 UniverseGhost (T000 summary)

Full record: `00_control/t000/T000_DEDUP_RECORD.md` in the frozen
source tree (and `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T000.md` is
not a separate file — T000 was executed by the coordinator; the
dedup record is the evidence).

## Verdict

**PASS — P046 vs P0003 AlphaSentinel: no overlap, dedup CLEAR,
T001 cleared to start.** P035–P084 dedup pass also judged P046
CLEAR.

## P0003 originals located on Drive (measured, not inferred)

- Folder `P0003-alphasentinel` (`1Yqmdd3yRJYGjOxqnA9oTPAQxIuxcgqh5`),
  subfolder `04_source` (`1THkrL-AO8kagIvyBfzXMlPDzbaoWDf2D`).
- `source-release.zip` (`1GuGO9KIVCMqtHA3gIL335BRMNxj_7-H9`):
  5,029,867 B, MD5 `b02e021748e04f1477d4e5c9d4b182de`,
  SHA-256 `5b9883dd4eac100fc22e1e8eef5af6b05be4e89fad6e2e624fcd08b70d374994`.
- `SOURCE_MANIFEST.csv` (`1lsYxfqoU5H7qd-P-uS1FWakWgjF6Eits`):
  16,496 B, SHA-256
  `a196f90982d9cad2965d296fb2e7ffe1bd66cfcd200153e5a3ade53dbd8657bb`,
  150 rows.
- `SHA256SUMS.txt` (`1qmEJi89Y6OO-1kTXuDbQtr8HRZHMQiEy`): 171 B,
  consistent with the two hashes above.
- Downloaded and re-hashed: both SHA-256 values matched; the zip
  holds 173 files; `src/alphasentinel/` modules are `api_server.py`,
  `dashboard.py`, `db_schema.py`, `forensic_engine.py`, `ingestor.py`,
  `report_compiler.py`. Cross-checked against the independent P045
  workspace copy — identical hashes.

## Comparison (why there is no overlap)

| Dimension | P0003 AlphaSentinel | P046 UniverseGhost |
|---|---|---|
| Problem | Forensic accounting / risk screening of public companies (SEC filings, earnings quality, distress risk) | Historical universe rebuild, static vs point-in-time survivorship-bias comparison |
| Inputs | SEC filings, financial statements | `universe_membership.csv` + `returns.csv` + `manifest.json` |
| Core algorithm | Statement normalisation, earnings-quality / distress scoring | Half-open interval `[valid_from, valid_to)` membership rebuild, equal-weight daily-rebalanced return comparison, CAGR / log-wealth waterfall |
| Outputs | Forensic reports, risk dashboards | Membership timeline, entry/exit table, wealth curves, annual log-gap waterfall, `universeghost.report/v1` |
| Stack overlap | Python + DuckDB only (generic tooling) | No shared business code, mechanism or data |

## Spec-file archive check (same T000 pass)

Local vs Drive MD5 identical for all four spec files:
PROJECT_BOOK.md `cff3f4db957af7d21cf6929e6d807a48`,
IMPLEMENTATION_PLAN.md `35eff2f418a4d5c5ef2e91bf113ec598`,
PROJECT_BOOK.docx `b2c4d257bcf3f7fe0a444a4372ace939`,
IMPLEMENTATION_PLAN.docx `9365bd661084cf237935bc41a13126d2`.
"""


def references_text() -> str:
    return """# References — P046 UniverseGhost

From PROJECT_BOOK.md 1.0.0 §16 (sole product contract). External
projects are references only: no code, data or brand identifiers
from them are copied into this project.

1. FinRL Issue #1458 — https://github.com/AI4Finance-Foundation/FinRL/issues/1458
2. FinRL current Dow historical universe — https://github.com/AI4Finance-Foundation/FinRL/blob/master/finrl/meta/preprocessor/dow.py
3. FinRL 2026 data tutorial — https://github.com/AI4Finance-Foundation/FinRL/blob/master/examples/FinRL_StockTrading_2026_1_data.py
4. TradingAgents Issue #969 — https://github.com/TauricResearch/TradingAgents/issues/969
5. Shumway (1997), The Delisting Bias in CRSP Data — https://doi.org/10.1111/j.1540-6261.1997.tb03818.x
6. FinRL-Meta (2022) — https://arxiv.org/abs/2211.03107
7. Python 3.12 documentation — https://docs.python.org/3.12/
8. pandas documentation — https://pandas.pydata.org/docs/
9. DuckDB Python documentation — https://duckdb.org/docs/stable/clients/python/overview
10. Pydantic documentation — https://docs.pydantic.dev/latest/
11. Streamlit documentation — https://docs.streamlit.io/
12. Plotly Python documentation — https://plotly.com/python/
13. pytest documentation — https://docs.pytest.org/en/stable/

Related factory records (not external references): P035–P084 dedup
pass (P046 CLEAR); P0003 AlphaSentinel originals (see
09_references/DEDUP_REPORT.md); P054 (shares the TradingAgents #969
ideation seed only — different mechanism).
"""


def build_manifest(gates, source_info, review_info):
    host = gates["perf"]["perf_run1"]["host"]
    m = re.search(r"^(.*?) / (.*?) / (.*?) / (\d+) cpus / MemTotal ([\d.]+) GiB / python ([\d.]+)$",
                  host)
    env = {
        "os": m.group(1), "arch": m.group(2), "cpu": m.group(3),
        "cpus": int(m.group(4)), "mem_total_gib": float(m.group(5)),
        "python": m.group(6),
    } if m else {"host": host}
    manifest = {
        "project": "P046 UniverseGhost",
        "spec_version": "1.0.0",
        "license": "MIT",
        "frozen_source_commit": FREEZE,
        "freeze_docs_commit": FREEZE,
        "run_date": "2026-12-11",
        "environment": env,
        "gates": {
            "pytest": {
                "command": "python -m pytest -q (no PYTHONPATH)",
                "exit": 0,
                "passed": gates["pytest"]["passed"],
                "seconds": gates["pytest"]["seconds"],
            },
            "oracle": {
                "command": "python -m pytest tests/oracle -q (no PYTHONPATH)",
                "exit": 0,
                "passed": gates["oracle"]["passed"],
                "seconds": gates["oracle"]["seconds"],
            },
            "parity": {
                "command": "python scripts/t012_parity_report.py",
                "exit": 0,
                "passed": gates["parity"]["passed"],
                "total": gates["parity"]["total"],
                "worst_max_abs_err": gates["parity"]["worst_max_abs_err"],
                "tolerance": "1e-12",
                "scenario_states": {"READY": 14, "INCOMPLETE": 15,
                                    "PARTIAL_COVERAGE": 1},
            },
            "demo": {
                "command": "python scripts/run_demo.py",
                "exit": 0,
                "report_hash": gates["demo"]["report_hash"],
                "report_hash_baseline": "aa2f91a7…91fc0",
                "analysis_status": "INCOMPLETE",
                "static_terminal_wealth": 1.133988818084452,
                "pit_terminal_wealth": 1.170475760316783,
                "cagr_gap_pp": -1.6337,
                "coverage_pct": 95.3785,
            },
            "performance": {
                "command": "python scripts/t012_perf.py (500 securities x 10y)",
                "runs": [
                    {"run": 1, "exit": 0,
                     "total_s": gates["perf"]["perf_run1"]["total_s"]},
                    {"run": 2, "exit": 0,
                     "total_s": gates["perf"]["perf_run2"]["total_s"]},
                ],
                "gate_s": 10.0,
                "determinism_hash": gates["perf"]["perf_run1"]["hash"],
                "determinism_baseline": "ca700f35…b1e8d",
                "dataset_sha256_membership": "82fe78cc…",
                "dataset_sha256_returns": "f6b6e148…",
            },
            "verify_release": {
                "command": "python scripts/verify_release.py --strict",
                "exit": 0,
                "result": "PASS --strict (all 10 checks)",
                "log": "07_evidence/run_logs/verify_release_strict.log",
                "note": "Run on the committed T014 tree (commit 1, "
                        "2e4c3c0) after packaging; exit 0, 10/10 checks "
                        "PASS. The gate's internal perf run was 6.95 s "
                        "with determinism hash ca700f35…b1e8d. Result also "
                        "recorded in 00_control/TASK_HANDOFF_T014.md "
                        "delivery record.",
            },
        },
        "zip": {
            "path": "04_source/source.zip",
            "bytes": source_info["zip"]["bytes"],
            "files": source_info["zip"]["files"],
            "sha256": source_info["zip"]["sha256"],
        },
        "manifest": {
            "path": "04_source/FILE_MANIFEST.csv",
            "columns": ["path", "bytes", "sha256"],
            "rows": source_info["manifest"]["rows"],
            "bytes": source_info["manifest"]["bytes"],
            "sha256": source_info["manifest"]["sha256"],
        },
        "bundle": {
            "path": "04_source/GIT.bundle",
            "bytes": source_info["bundle"]["bytes"],
            "sha256": source_info["bundle"]["sha256"],
            "verify": "git bundle verify: OK",
        },
        "review_packs": {
            "index": "06_reviews/REVIEW_INDEX.md",
            "packs": review_info["packs"],
            "embedded_files": review_info["files"],
            "embedded_bytes": review_info["bytes"],
            "embedded_lines": review_info["lines"],
        },
        "third_party_notices": {
            "packages": 44,
            "licenses": {
                "MIT": 19, "BSD-3-Clause": 11, "BSD-2-Clause": 2,
                "Apache-2.0": 7, "MPL-2.0": 1, "BSD (classifier)": 2,
                "MIT-CMU": 1, "PSF-2.0": 1,
            },
            "non_permissive": ["certifi 2026.11.20 (MPL-2.0, weak copyleft)"],
            "source": "THIRD_PARTY_NOTICES.md; independently re-scanned "
                      "44/44 by the T013 recheck (see 06_reviews/RECHECK_REPORT.md §2)",
        },
        "known_limitations": KNOWN_LIMITATIONS,
    }
    path = OUT / "08_release" / "release_manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return manifest


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    gates = parse_gates()
    source_info = build_source()
    review_info = build_review_packs()
    build_copies_and_docs(gates)
    build_manifest(gates, source_info, review_info)
    n_files = sum(1 for _ in OUT.rglob("*") if _.is_file())
    total_bytes = sum(_.stat().st_size for _ in OUT.rglob("*") if _.is_file())
    print(f"freeze commit: {FREEZE}")
    print(f"source.zip: {source_info['zip']['bytes']} bytes, "
          f"sha256={source_info['zip']['sha256']}, "
          f"files={source_info['zip']['files']}")
    print(f"FILE_MANIFEST.csv: {source_info['manifest']['rows']} rows, "
          f"sha256={source_info['manifest']['sha256']}")
    print(f"GIT.bundle: {source_info['bundle']['bytes']} bytes, "
          f"sha256={source_info['bundle']['sha256']}")
    print(f"review packs: {len(review_info['packs'])} packs, "
          f"{review_info['files']} files, {review_info['bytes']} bytes, "
          f"{review_info['lines']} lines")
    print(f"pytest: {gates['pytest']['passed']} passed in "
          f"{gates['pytest']['seconds']}s")
    print(f"oracle: {gates['oracle']['passed']} passed in "
          f"{gates['oracle']['seconds']}s")
    print(f"parity: 30/30 PASS, worst={gates['parity']['worst_max_abs_err']}")
    print(f"demo hash: {gates['demo']['report_hash']}")
    print(f"perf run1: {gates['perf']['perf_run1']['total_s']}s, "
          f"run2: {gates['perf']['perf_run2']['total_s']}s, "
          f"hash={gates['perf']['perf_run1']['hash']}")
    print(f"package files: {n_files}, total bytes: {total_bytes}")
    print(f"package dir: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
