"""Unit tests for the T008 CSV / manifest loader.

Covers PROJECT_BOOK §6.1–§6.4 and IMPLEMENTATION_PLAN §7
P046-T008: required columns (case-sensitive), ISO dates,
event-type enum, duplicate ``(date, symbol)`` keys, duplicate
membership rows, illegal ``total_return`` values, UTF-8
encoding failures, the 50,000 / 2,000,000 row limits and the
100 MiB file limit, manifest validation, and raw-byte SHA-256
stability. All test data is synthesised in-memory; the only
files read from disk are the frozen ``fixtures/synthetic_40``
inputs. Error messages are checked to carry file name, line
and field — and never the raw cell value.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from universe_ghost.domain.schemas import INPUT_SCHEMA_ID
from universe_ghost.io.csv_loader import (
    MAX_CSV_BYTES,
    InputLoadError,
    load_inputs,
    load_manifest_file,
    load_manifest_optional,
    load_membership_csv,
    load_returns_csv,
    sha256_file,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic_40"

MEMBERSHIP_HEADER = "symbol,valid_from,valid_to,event_type\n"
RETURNS_HEADER = "date,symbol,total_return\n"

GOOD_MEMBERSHIP = (
    MEMBERSHIP_HEADER
    + "AAA,2020-01-01,2020-01-03,ADD\n"
    + "AAA,2020-01-03,,REMOVE\n"
    + "BBB,2020-01-01,,ADD\n"
    + "CCC,2020-01-02,,ADD\n"
)

GOOD_RETURNS = (
    RETURNS_HEADER
    + "2020-01-01,AAA,-0.20\n"
    + "2020-01-01,BBB,0.00\n"
    + "2020-01-01,CCC,0.10\n"
    + "2020-01-02,AAA,-0.10\n"
    + "2020-01-02,BBB,0.00\n"
    + "2020-01-02,CCC,0.10\n"
    + "2020-01-03,BBB,0.00\n"
    + "2020-01-03,CCC,0.10\n"
)

GOOD_MANIFEST = {
    "schema": INPUT_SCHEMA_ID,
    "frequency": "daily",
    "currency": "USD",
    "return_basis": "total_return",
    "delisting_returns_included": "unknown",
    "source_name": "synthetic-demo",
    "source_url": None,
}


def _write(tmp_path: Path, name: str, content: str | bytes) -> Path:
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


# ------------------------------------------------------------------
# Happy paths + fixture cross-checks
# ------------------------------------------------------------------


def test_load_good_membership(tmp_path):
    path = _write(tmp_path, "universe_membership.csv", GOOD_MEMBERSHIP)
    data = load_membership_csv(path)
    assert data.n_rows == 4
    assert [event.symbol for event in data.events] == [
        "AAA",
        "AAA",
        "BBB",
        "CCC",
    ]
    assert data.events[0].event_type.value == "ADD"
    assert data.events[1].valid_to is None
    assert data.events[0].valid_from.isoformat() == "2020-01-01"
    assert data.sha256 == sha256_file(path)
    assert data.file_name == "universe_membership.csv"


def test_load_good_returns(tmp_path):
    path = _write(tmp_path, "returns.csv", GOOD_RETURNS)
    data = load_returns_csv(path)
    assert data.n_rows == 8
    assert data.panel[(date(2020, 1, 1), "AAA")] == pytest.approx(-0.20)
    assert len(data.panel) == 8
    assert data.sha256 == sha256_file(path)


def test_load_fixture_files_and_hashes_match_manifest():
    membership = load_membership_csv(
        FIXTURES / "universe_membership.csv"
    )
    returns = load_returns_csv(FIXTURES / "returns.csv")
    manifest = load_manifest_file(FIXTURES / "manifest.json")
    assert membership.n_rows == 74
    assert returns.n_rows == 15606
    assert manifest.schema == INPUT_SCHEMA_ID
    assert manifest.source_name == "synthetic-demo"
    # The fixture manifest records the raw-byte hashes of the two
    # CSVs; the loader must reproduce them exactly.
    recorded = json.loads(
        (FIXTURES / "manifest.json").read_text(encoding="utf-8")
    ).get("sha256", {})
    assert recorded.get("universe_membership.csv") == membership.sha256
    assert recorded.get("returns.csv") == returns.sha256


def test_load_inputs_end_to_end(tmp_path):
    membership_path = _write(
        tmp_path, "universe_membership.csv", GOOD_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "returns.csv", GOOD_RETURNS)
    manifest_path = _write(
        tmp_path, "manifest.json", json.dumps(GOOD_MANIFEST)
    )
    loaded = load_inputs(membership_path, returns_path, manifest_path)
    assert loaded.membership.n_rows == 4
    assert loaded.returns.n_rows == 8
    assert loaded.manifest is not None
    assert loaded.manifest.return_basis == "total_return"
    assert loaded.input_hashes["universe_membership.csv"] == (
        loaded.membership.sha256
    )
    assert loaded.input_hashes["returns.csv"] == loaded.returns.sha256
    assert loaded.input_hashes["manifest.json"] == (
        loaded.manifest_sha256
    )


def test_load_inputs_without_manifest(tmp_path):
    membership_path = _write(
        tmp_path, "universe_membership.csv", GOOD_MEMBERSHIP
    )
    returns_path = _write(tmp_path, "returns.csv", GOOD_RETURNS)
    loaded = load_inputs(membership_path, returns_path, None)
    assert loaded.manifest is None
    assert loaded.manifest_sha256 is None
    assert loaded.input_hashes["manifest.json"] is None


def test_load_manifest_optional_missing_file(tmp_path):
    manifest, digest = load_manifest_optional(
        tmp_path / "does-not-exist.json"
    )
    assert manifest is None
    assert digest is None


def test_blank_lines_skipped_and_line_numbers_stay_true(tmp_path):
    # A blank line in the middle must not shift the reported line
    # of the later bad row (bad total_return is on file line 5).
    content = (
        RETURNS_HEADER
        + "2020-01-01,AAA,0.01\n"
        + "\n"
        + "2020-01-02,AAA,not-a-number\n"
    )
    path = _write(tmp_path, "returns.csv", content)
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert excinfo.value.line == 4
    assert excinfo.value.file_name == "returns.csv"
    assert excinfo.value.field == "total_return"


# ------------------------------------------------------------------
# Column / header errors
# ------------------------------------------------------------------


def test_membership_missing_column(tmp_path):
    path = _write(
        tmp_path,
        "universe_membership.csv",
        "symbol,valid_from,valid_to\nAAA,2020-01-01,,ADD\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_membership_csv(path)
    assert excinfo.value.line == 1
    assert excinfo.value.field == "event_type"
    assert "case-sensitive" in str(excinfo.value)


def test_returns_missing_column(tmp_path):
    path = _write(
        tmp_path, "returns.csv", "date,symbol\n2020-01-01,AAA\n"
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert excinfo.value.field == "total_return"


def test_column_names_are_case_sensitive(tmp_path):
    # "Symbol" is not "symbol": the required column is missing.
    path = _write(
        tmp_path,
        "universe_membership.csv",
        "Symbol,valid_from,valid_to,event_type\n"
        "AAA,2020-01-01,,ADD\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_membership_csv(path)
    assert excinfo.value.field == "symbol"


def test_duplicate_header_column(tmp_path):
    path = _write(
        tmp_path,
        "returns.csv",
        "date,symbol,symbol,total_return\n2020-01-01,AAA,AAA,0.01\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert excinfo.value.field == "symbol"
    assert excinfo.value.line == 1


def test_empty_file(tmp_path):
    path = _write(tmp_path, "returns.csv", "")
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert "header" in str(excinfo.value).lower()


def test_missing_file(tmp_path):
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(tmp_path / "nope.csv")
    assert excinfo.value.file_name == "nope.csv"
    assert excinfo.value.line is None
    assert "not found" in str(excinfo.value)


def test_short_row(tmp_path):
    path = _write(
        tmp_path, "returns.csv", RETURNS_HEADER + "2020-01-01,AAA\n"
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert excinfo.value.line == 2
    assert excinfo.value.field == "total_return"


def test_long_row(tmp_path):
    path = _write(
        tmp_path,
        "returns.csv",
        RETURNS_HEADER + "2020-01-01,AAA,0.01,EXTRA\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert excinfo.value.line == 2
    assert "more fields" in str(excinfo.value)


# ------------------------------------------------------------------
# Field-level value errors (each locatable to file / line / field)
# ------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_row,field",
    [
        ("AAA,2020-13-01,,ADD\n", "valid_from"),
        ("AAA,20200101,,ADD\n", "valid_from"),
        ("AAA,2020-01-01,2020-01-01,ADD\n", "valid_to"),
        ("AAA,2020-01-01,2019-12-31,ADD\n", "valid_to"),
        ("AAA,2020-01-01,,HOLD\n", "event_type"),
        ("AAA,2020-01-01,2020-06-30,REMOVE\n", "valid_to"),
        (",2020-01-01,,ADD\n", "symbol"),
    ],
)
def test_membership_bad_row(tmp_path, bad_row, field):
    path = _write(
        tmp_path, "universe_membership.csv", MEMBERSHIP_HEADER + bad_row
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_membership_csv(path)
    assert excinfo.value.line == 2
    assert excinfo.value.field == field


@pytest.mark.parametrize(
    "bad_row,field",
    [
        ("2020-01-01,AAA,not-a-number\n", "total_return"),
        ("2020-01-01,AAA,\n", "total_return"),
        ("2020-01-01,AAA,nan\n", "total_return"),
        ("2020-01-01,AAA,inf\n", "total_return"),
        ("2020-01-01,AAA,-1.5\n", "total_return"),
        ("2020-01-01,AAA,-1.000001\n", "total_return"),
        ("2020-13-01,AAA,0.01\n", "date"),
        ("20200101,AAA,0.01\n", "date"),
        ("2020-01-01,,0.01\n", "symbol"),
    ],
)
def test_returns_bad_row(tmp_path, bad_row, field):
    path = _write(tmp_path, "returns.csv", RETURNS_HEADER + bad_row)
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert excinfo.value.line == 2
    assert excinfo.value.field == field


def test_returns_minus_one_is_allowed(tmp_path):
    path = _write(
        tmp_path,
        "returns.csv",
        RETURNS_HEADER + "2020-01-01,AAA,-1.0\n",
    )
    data = load_returns_csv(path)
    assert data.panel[(date(2020, 1, 1), "AAA")] == -1.0


def test_error_message_never_carries_the_cell_value(tmp_path):
    # A secret-looking bad token must not leak into the error text:
    # only file name, line and field are reported (§12).
    token = "zzz-secret-token-12345"
    path = _write(
        tmp_path,
        "returns.csv",
        RETURNS_HEADER + f"2020-01-01,AAA,{token}\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert token not in str(excinfo.value)
    assert excinfo.value.field == "total_return"


# ------------------------------------------------------------------
# Duplicate keys
# ------------------------------------------------------------------


def test_returns_duplicate_key(tmp_path):
    path = _write(
        tmp_path,
        "returns.csv",
        RETURNS_HEADER
        + "2020-01-01,AAA,0.01\n"
        + "2020-01-01,AAA,0.02\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert excinfo.value.line == 3
    assert excinfo.value.field == "date"
    assert "duplicate" in str(excinfo.value).lower()


def test_returns_same_date_different_symbol_is_fine(tmp_path):
    path = _write(
        tmp_path,
        "returns.csv",
        RETURNS_HEADER
        + "2020-01-01,AAA,0.01\n"
        + "2020-01-01,BBB,0.02\n",
    )
    data = load_returns_csv(path)
    assert data.n_rows == 2


def test_membership_duplicate_row(tmp_path):
    path = _write(
        tmp_path,
        "universe_membership.csv",
        MEMBERSHIP_HEADER
        + "AAA,2020-01-01,2020-01-03,ADD\n"
        + "AAA,2020-01-01,2020-01-03,ADD\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_membership_csv(path)
    assert excinfo.value.line == 3
    assert "duplicate" in str(excinfo.value).lower()


# ------------------------------------------------------------------
# Encoding
# ------------------------------------------------------------------


def test_invalid_utf8(tmp_path):
    path = _write(
        tmp_path,
        "returns.csv",
        RETURNS_HEADER.encode("utf-8") + b"2020-01-01,AAA,\xff\xfe\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert "UTF-8" in str(excinfo.value)
    assert excinfo.value.file_name == "returns.csv"


def test_utf8_bom_rejected(tmp_path):
    path = _write(
        tmp_path,
        "universe_membership.csv",
        b"\xef\xbb\xbf" + GOOD_MEMBERSHIP.encode("utf-8"),
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_membership_csv(path)
    assert "byte-order mark" in str(excinfo.value)


def test_membership_invalid_utf8(tmp_path):
    path = _write(
        tmp_path,
        "universe_membership.csv",
        MEMBERSHIP_HEADER.encode("utf-8") + b"AAA,2020-01-01,,\xff\n",
    )
    with pytest.raises(InputLoadError) as excinfo:
        load_membership_csv(path)
    assert "UTF-8" in str(excinfo.value)


# ------------------------------------------------------------------
# Size / row limits
# ------------------------------------------------------------------


def test_file_size_limit(tmp_path, monkeypatch):
    import universe_ghost.io.csv_loader as loader

    monkeypatch.setattr(loader, "MAX_CSV_BYTES", 10)
    path = _write(tmp_path, "returns.csv", GOOD_RETURNS)
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert "over the" in str(excinfo.value)
    assert excinfo.value.line is None


def test_membership_row_limit(tmp_path, monkeypatch):
    import universe_ghost.io.csv_loader as loader

    monkeypatch.setattr(loader, "MAX_MEMBERSHIP_ROWS", 2)
    path = _write(tmp_path, "universe_membership.csv", GOOD_MEMBERSHIP)
    with pytest.raises(InputLoadError) as excinfo:
        load_membership_csv(path)
    assert "50,000" not in str(excinfo.value)  # patched limit is 2
    assert "more than 2 data rows" in str(excinfo.value)


def test_returns_row_limit(tmp_path, monkeypatch):
    import universe_ghost.io.csv_loader as loader

    monkeypatch.setattr(loader, "MAX_RETURNS_ROWS", 3)
    path = _write(tmp_path, "returns.csv", GOOD_RETURNS)
    with pytest.raises(InputLoadError) as excinfo:
        load_returns_csv(path)
    assert "more than 3 data rows" in str(excinfo.value)


def test_frozen_limits_are_the_spec_values():
    import universe_ghost.io.csv_loader as loader

    assert loader.MAX_MEMBERSHIP_ROWS == 50_000
    assert loader.MAX_RETURNS_ROWS == 2_000_000
    assert loader.MAX_CSV_BYTES == 100 * 1024 * 1024
    assert MAX_CSV_BYTES == 100 * 1024 * 1024


# ------------------------------------------------------------------
# Manifest
# ------------------------------------------------------------------


def test_load_good_manifest(tmp_path):
    path = _write(
        tmp_path, "manifest.json", json.dumps(GOOD_MANIFEST)
    )
    manifest = load_manifest_file(path)
    assert manifest.schema == INPUT_SCHEMA_ID
    assert manifest.frequency == "daily"
    assert manifest.currency == "USD"
    assert manifest.return_basis == "total_return"
    assert manifest.delisting_returns_included == "unknown"
    assert manifest.source_name == "synthetic-demo"
    assert manifest.source_url is None


@pytest.mark.parametrize(
    "patch,field",
    [
        ({"schema": "something.else/v9"}, "schema"),
        ({"frequency": "weekly"}, "frequency"),
        ({"return_basis": "log_return"}, "return_basis"),
        ({"delisting_returns_included": "maybe"}, None),
        ({"currency": ""}, "currency"),
        ({"source_name": "   "}, "source_name"),
    ],
)
def test_manifest_bad_field(tmp_path, patch, field):
    bad = dict(GOOD_MANIFEST)
    bad.update(patch)
    path = _write(tmp_path, "manifest.json", json.dumps(bad))
    with pytest.raises(InputLoadError) as excinfo:
        load_manifest_file(path)
    assert excinfo.value.file_name == "manifest.json"
    if field is not None:
        assert excinfo.value.field == field


def test_manifest_missing_required_field(tmp_path):
    bad = dict(GOOD_MANIFEST)
    del bad["return_basis"]
    path = _write(tmp_path, "manifest.json", json.dumps(bad))
    with pytest.raises(InputLoadError) as excinfo:
        load_manifest_file(path)
    assert excinfo.value.field == "return_basis"


def test_manifest_invalid_json(tmp_path):
    path = _write(tmp_path, "manifest.json", "{not json")
    with pytest.raises(InputLoadError) as excinfo:
        load_manifest_file(path)
    assert "invalid JSON" in str(excinfo.value)


def test_manifest_not_an_object(tmp_path):
    path = _write(tmp_path, "manifest.json", "[1, 2, 3]")
    with pytest.raises(InputLoadError) as excinfo:
        load_manifest_file(path)
    assert "JSON object" in str(excinfo.value)


def test_manifest_missing_file(tmp_path):
    with pytest.raises(InputLoadError) as excinfo:
        load_manifest_file(tmp_path / "manifest.json")
    assert "not found" in str(excinfo.value)


def test_manifest_delisting_boolean_forms(tmp_path):
    for value in (True, False):
        manifest = dict(GOOD_MANIFEST)
        manifest["delisting_returns_included"] = value
        path = _write(
            tmp_path, "manifest.json", json.dumps(manifest)
        )
        loaded = load_manifest_file(path)
        assert loaded.delisting_returns_included is value


def test_manifest_price_return_basis(tmp_path):
    manifest = dict(GOOD_MANIFEST)
    manifest["return_basis"] = "price_return"
    path = _write(tmp_path, "manifest.json", json.dumps(manifest))
    assert load_manifest_file(path).return_basis == "price_return"


# ------------------------------------------------------------------
# Batched (pandas) import path — FIX-PERF-01
#
# The public loaders take the batched path for valid files and
# fall back to the per-row loader otherwise. These tests pin
# that equivalence: fast vs slow must agree exactly, and the
# shapes pandas handles differently from the csv module (quoted
# fields, NUL bytes, long rows, values only float() accepts)
# must still load — or fail — exactly as before.
# ------------------------------------------------------------------

from universe_ghost.io.csv_loader import (  # noqa: E402
    _load_membership_csv_fast,
    _load_membership_csv_slow,
    _load_returns_csv_fast,
    _load_returns_csv_slow,
)


def test_fast_path_matches_slow_path_returns(tmp_path):
    import random

    rng = random.Random(20261211)
    lines = [RETURNS_HEADER]
    expected_panel = {}
    for day in range(1, 29):
        for sym in ("AAA", "BBB", "CCC", "DDD"):
            value = rng.uniform(-0.5, 0.5)
            lines.append(
                f"2020-01-{day:02d},{sym},{value:.17g}\n"
            )
            expected_panel[(date(2020, 1, day), sym)] = value
    # Edge values the batched checks must carry exactly.
    lines.append("2020-02-01,AAA,-1.0\n")
    expected_panel[(date(2020, 2, 1), "AAA")] = -1.0
    lines.append("2020-02-01,BBB,0.123456789012345678\n")
    expected_panel[(date(2020, 2, 1), "BBB")] = float(
        "0.123456789012345678"
    )
    lines.append("2020-02-01, CCC ,0.05\n")  # stripped symbol
    expected_panel[(date(2020, 2, 1), "CCC")] = 0.05
    path = _write(tmp_path, "returns.csv", "".join(lines))
    from universe_ghost.io.csv_loader import sha256_file

    # The fast loader takes (path, text, digest, file_name);
    # drive it with the real digest and compare with slow.
    digest = sha256_file(path)
    fast = _load_returns_csv_fast(
        path, path.read_text(encoding="utf-8"), digest, "returns.csv"
    )
    slow = _load_returns_csv_slow(path)
    assert fast.n_rows == slow.n_rows == len(expected_panel)
    assert fast.panel == slow.panel == expected_panel
    assert fast.sha256 == slow.sha256 == digest
    assert fast.rows == slow.rows
    assert fast.rows[0].total_return == slow.rows[0].total_return
    # Public entry point agrees too.
    assert load_returns_csv(path).panel == expected_panel


def test_fast_path_matches_slow_path_membership(tmp_path):
    content = (
        MEMBERSHIP_HEADER
        + " AAA ,2020-01-01,2020-06-30,ADD\n"
        + "AAA,2020-06-30,,REMOVE\n"
        + "AAA,2020-07-15,,REENTRY\n"
        + "BBB,2020-01-01,,ADD\n"
        + "CCC,2020-02-29,2021-02-28,ADD\n"
        + "CCC,2021-02-28,,DELIST\n"
    )
    path = _write(tmp_path, "universe_membership.csv", content)
    from universe_ghost.io.csv_loader import sha256_file

    digest = sha256_file(path)
    fast = _load_membership_csv_fast(
        path, path.read_text(encoding="utf-8"), digest,
        "universe_membership.csv",
    )
    slow = _load_membership_csv_slow(path)
    assert fast.n_rows == slow.n_rows == 6
    assert fast.events == slow.events
    assert fast.events[0].symbol == "AAA"
    assert fast.events[0].valid_to.isoformat() == "2020-06-30"
    assert fast.events[1].valid_to is None
    assert fast.events[2].event_type.value == "REENTRY"
    assert fast.sha256 == slow.sha256 == digest
    assert load_membership_csv(path).events == slow.events


def test_returns_underscore_number_loads_via_fallback(tmp_path):
    # float("1_0") == 10.0, but the batched float parse rejects
    # it — the loader must fall back and still accept the row.
    path = _write(
        tmp_path, "returns.csv",
        RETURNS_HEADER + "2020-01-01,AAA,1_0\n",
    )
    data = load_returns_csv(path)
    assert data.panel[(date(2020, 1, 1), "AAA")] == 10.0


def test_returns_long_decimal_round_trips_exactly(tmp_path):
    path = _write(
        tmp_path, "returns.csv",
        RETURNS_HEADER + "2020-01-01,AAA,0.123456789012345678\n",
    )
    data = load_returns_csv(path)
    assert data.panel[(date(2020, 1, 1), "AAA")] == float(
        "0.123456789012345678"
    )


def test_nul_byte_loads_identically(tmp_path):
    # The csv module accepts a NUL byte inside a field, so the
    # loader must too: the NUL guard sends the file to the
    # per-row loader, which keeps the byte in the symbol.
    path = _write(
        tmp_path, "returns.csv",
        RETURNS_HEADER.encode("utf-8")
        + b"2020-01-01,AA\x00A,0.01\n",
    )
    data = load_returns_csv(path)
    assert data.panel[(date(2020, 1, 1), "AA\x00A")] == 0.01
    assert data.n_rows == 1


def test_quoted_fields_still_load(tmp_path):
    # Any quote sends the file to the per-row loader; the rows
    # must still load with the quoted values unquoted.
    path = _write(
        tmp_path, "returns.csv",
        RETURNS_HEADER + '2020-01-01,"AAA",0.01\n',
    )
    data = load_returns_csv(path)
    assert data.panel[(date(2020, 1, 1), "AAA")] == 0.01
    assert data.n_rows == 1


def test_crlf_line_endings_load(tmp_path):
    path = _write(
        tmp_path, "returns.csv",
        RETURNS_HEADER.replace("\n", "\r\n")
        + "2020-01-01,AAA,0.01\r\n2020-01-02,AAA,0.02\r\n",
    )
    data = load_returns_csv(path)
    assert data.n_rows == 2
    assert data.panel[(date(2020, 1, 2), "AAA")] == 0.02
