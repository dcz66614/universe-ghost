#!/usr/bin/env python3
"""Release gate (P046, FIX-T013-01).

Full strict gate. ``--strict`` runs every check below; without it,
only the base checks run (required files, usage-stats config, and
the pytest suite — exit 5 "no tests collected" is still tolerated
there, as in the T001 skeleton).

Strict checks (each prints its own PASS/FAIL line; any failure
exits 1 and names the failing check):

1.  Required files exist.
2.  ``.streamlit/config.toml`` has ``gatherUsageStats = false`` and
    binds the server to ``127.0.0.1`` only.
3.  ``THIRD_PARTY_NOTICES.md`` contains no placeholder markers
    (``to be verified`` / ``PLACEHOLDER``) and names every package
    pinned in ``requirements.lock``.
4.  The T000 dedup-evidence bundle is intact:
    ``00_control/t000/SOURCE_MANIFEST.csv`` (the P0003
    AlphaSentinel source manifest, kept ONLY as T000 dedup
    evidence — it is NOT a manifest of P046 files) is
    well-formed and its SHA-256 matches the value recorded in
    ``00_control/t000/SHA256SUMS.txt``.
5.  ``git status --porcelain`` is empty (clean tree — the gate
    only certifies a committed state).
6.  Full ``pytest -q`` passes with exit code 0 (exit 5 is a
    failure under --strict: a release must have tests).
7.  The Oracle suite (``tests/oracle``) passes on its own.
8.  ``scripts/t012_parity_report.py`` reports 30/30 scenarios
    PASS at tolerance 1e-12.
9.  ``scripts/run_demo.py`` exits 0 and its exported
    ``analysis_report.json`` contains all 17 required
    ``universeghost.report/v1`` fields.
10. ``scripts/t012_perf.py`` passes its gate (TOTAL <= 10 s and
    deterministic).

Usage:
    python scripts/verify_release.py [--strict]
"""

import argparse
import csv
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# Resolve the repository layout from this file's location so the
# script runs as ``python scripts/verify_release.py`` with no
# PYTHONPATH set: repo root (for ``app``) and ``src/`` (for the
# ``universe_ghost`` package).
_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from universe_ghost.io.report_export import (  # noqa: E402
    REQUIRED_REPORT_FIELDS,
)

ROOT = _REPO_ROOT

REQUIRED_FILES = [
    "app.py",
    "pyproject.toml",
    "requirements.lock",
    "LICENSE",
    "README.md",
    "THIRD_PARTY_NOTICES.md",
    "ENVIRONMENT.md",
    ".streamlit/config.toml",
    "scripts/run_demo.py",
    "scripts/t012_perf.py",
    "scripts/t012_parity_report.py",
    "tests/fixtures/oracle_expected.json",
    "fixtures/synthetic_40/manifest.json",
]

SOURCE_MANIFEST = ROOT / "00_control" / "t000" / "SOURCE_MANIFEST.csv"
SOURCE_MANIFEST_SUMS = ROOT / "00_control" / "t000" / "SHA256SUMS.txt"


def _run(argv, **kwargs):
    return subprocess.run(argv, cwd=ROOT, capture_output=True,
                          text=True, **kwargs)


def _check(name, ok, detail=""):
    print(f"verify_release.py: [{'PASS' if ok else 'FAIL'}] {name}"
          + (f" — {detail}" if detail else ""))
    return ok


def _check_required_files():
    missing = [f for f in REQUIRED_FILES if not (ROOT / f).is_file()]
    return _check("required files exist", not missing,
                  f"missing: {missing}" if missing else
                  f"{len(REQUIRED_FILES)} files present")


def _check_config():
    cfg = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    stats_off = "gatherUsageStats = false" in cfg
    address = re.search(r'address\s*=\s*"([^"]+)"', cfg)
    loopback = address is not None and address.group(1) == "127.0.0.1"
    ok = stats_off and loopback
    return _check("streamlit config (usage stats off, loopback only)",
                  ok,
                  f"gatherUsageStats=false: {stats_off}, "
                  f"address: {address.group(1) if address else 'unset'}")


def _lock_packages():
    names = []
    with open(ROOT / "requirements.lock", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line and not line.startswith("#"):
                names.append(line.split("==")[0])
    return names


def _check_notices():
    text = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    lowered = text.lower()
    problems = []
    for marker in ("to be verified", "placeholder"):
        if marker in lowered:
            problems.append(f"contains placeholder marker {marker!r}")
    missing = [p for p in _lock_packages() if p.lower() not in lowered]
    if missing:
        problems.append(f"packages missing from notices: {missing}")
    return _check(
        "third-party notices complete (no placeholder, all lock "
        "packages listed)",
        not problems,
        "; ".join(problems) if problems else
        f"{len(_lock_packages())} lock packages listed")


def _check_source_manifest():
    """Integrity of the T000 dedup-evidence bundle.

    ``SOURCE_MANIFEST.csv`` is the P0003 AlphaSentinel source
    manifest, kept ONLY as T000 dedup evidence (see
    ``00_control/t000/T000_DEDUP_RECORD.md``); it is NOT a
    manifest of P046 files, so its listed paths are NOT expected
    to exist in this repo. The checkable property is that the
    bundle itself is intact: the CSV is well-formed
    (path/bytes/sha256, every sha256 valid hex) and its SHA-256
    matches the value recorded in ``SHA256SUMS.txt``.
    """
    import hashlib

    if not SOURCE_MANIFEST.is_file():
        return _check("t000 dedup-evidence bundle intact", False,
                      f"{SOURCE_MANIFEST} not found")
    if not SOURCE_MANIFEST_SUMS.is_file():
        return _check("t000 dedup-evidence bundle intact", False,
                      f"{SOURCE_MANIFEST_SUMS} not found")
    sums = {}
    for line in SOURCE_MANIFEST_SUMS.read_text(
            encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 2:
            sums[parts[1]] = parts[0]
    expected = sums.get("SOURCE_MANIFEST.csv")
    if not expected:
        return _check("t000 dedup-evidence bundle intact", False,
                      "SHA256SUMS.txt has no SOURCE_MANIFEST.csv entry")
    actual = hashlib.sha256(
        SOURCE_MANIFEST.read_bytes()).hexdigest()
    if actual != expected:
        return _check("t000 dedup-evidence bundle intact", False,
                      "manifest SHA-256 mismatch vs SHA256SUMS.txt")
    with open(SOURCE_MANIFEST, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    bad = [r for r in rows
           if not re.fullmatch(r"[0-9a-f]{64}", r.get("sha256", ""))]
    ok = bool(rows) and not bad
    return _check("t000 dedup-evidence bundle intact", ok,
                  f"P0003 manifest, {len(rows)} rows, SHA-256 matches "
                  f"SHA256SUMS.txt" if ok else
                  f"{len(bad)} rows with invalid sha256")


def _check_git_clean():
    result = _run(["git", "status", "--porcelain"])
    if result.returncode != 0:
        return _check("git tree clean", False,
                      f"git status failed: {result.stderr.strip()}")
    dirty = result.stdout.strip()
    return _check("git tree clean", not dirty,
                  "dirty files:\n" + dirty if dirty else "nothing to commit")


def _check_pytest():
    result = _run([sys.executable, "-m", "pytest", "-q"])
    print(result.stdout, end="")
    print(result.stderr, end="", file=sys.stderr)
    tail = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
    return _check("full pytest passes (exit 0)", result.returncode == 0,
                  f"exit {result.returncode}: {tail}")


def _check_oracle():
    result = _run([sys.executable, "-m", "pytest", "tests/oracle", "-q"])
    print(result.stdout, end="")
    print(result.stderr, end="", file=sys.stderr)
    tail = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
    return _check("oracle suite passes", result.returncode == 0,
                  f"exit {result.returncode}: {tail}")


def _check_parity():
    result = _run([sys.executable, "scripts/t012_parity_report.py"])
    print(result.stdout, end="")
    print(result.stderr, end="", file=sys.stderr)
    ok = (result.returncode == 0
          and "30/30 scenarios PASS" in result.stdout)
    return _check("oracle parity 30/30 at 1e-12", ok,
                  f"exit {result.returncode}")


def _check_demo():
    with tempfile.TemporaryDirectory(prefix="p046-verify-demo-") as tmp:
        result = _run([sys.executable, "scripts/run_demo.py",
                       "--out-dir", tmp])
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        if result.returncode != 0:
            return _check("demo runs and report schema complete", False,
                          f"run_demo.py exit {result.returncode}")
        report_path = Path(tmp) / "analysis_report.json"
        if not report_path.is_file():
            return _check("demo runs and report schema complete", False,
                          "analysis_report.json not exported")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        missing = [f for f in REQUIRED_REPORT_FIELDS if f not in report]
        schema_ok = report.get("schema") == "universeghost.report/v1"
        ok = not missing and schema_ok
        detail = ""
        if missing:
            detail += f"missing fields: {missing}; "
        if not schema_ok:
            detail += f"schema={report.get('schema')!r}; "
        detail += (f"{len(REQUIRED_REPORT_FIELDS)} required fields present"
                   if ok else detail.rstrip("; "))
        return _check("demo runs and report schema complete", ok, detail)


def _check_perf():
    result = _run([sys.executable, "scripts/t012_perf.py"])
    print(result.stdout, end="")
    print(result.stderr, end="", file=sys.stderr)
    total = re.search(r"TOTAL \(load\+analyse\+export\): ([\d.]+)s",
                      result.stdout)
    ok = result.returncode == 0
    return _check("performance gate (TOTAL <= 10 s, deterministic)",
                  ok,
                  f"TOTAL {total.group(1)}s" if total else
                  f"exit {result.returncode}")


def main() -> int:
    parser = argparse.ArgumentParser(description="UniverseGhost release gate")
    parser.add_argument("--strict", action="store_true",
                        help="enable strict checks")
    args = parser.parse_args()

    failures = []

    if not _check_required_files():
        failures.append("required-files")
    if not _check_config():
        failures.append("streamlit-config")

    if not args.strict:
        # Base gate (T001 behaviour, kept): pytest must pass;
        # exit 5 (no tests collected) is tolerated only here.
        result = _run([sys.executable, "-m", "pytest", "-q"])
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        if result.returncode not in (0, 5):
            print("verify_release.py: FAIL — pytest failed")
            return 1
        if result.returncode == 5:
            print("verify_release.py: note — pytest exit 5 "
                  "(no tests collected yet, skeleton only).")
        if failures:
            print(f"verify_release.py: FAIL — {failures}")
            return 1
        print("verify_release.py: PASS (base gate)")
        return 0

    checks = [
        ("notices", _check_notices),
        ("source-manifest", _check_source_manifest),
        ("git-clean", _check_git_clean),
        ("pytest", _check_pytest),
        ("oracle", _check_oracle),
        ("parity", _check_parity),
        ("demo", _check_demo),
        ("perf", _check_perf),
    ]
    for name, fn in checks:
        if not fn():
            failures.append(name)

    if failures:
        print(f"verify_release.py: FAIL --strict — failed checks: {failures}")
        return 1
    print("verify_release.py: PASS --strict (all 10 checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
