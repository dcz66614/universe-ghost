"""Unit tests for the T002 domain models and input schemas.

Covers PROJECT_BOOK §6 field constraints, enums and ISO date parsing
for MembershipEvent, DailyReturn and InputManifest. Cross-row rules
(interval overlap, exit pairing, duplicate keys) are the T003
validator's job and are NOT tested here.
"""

import json

import pytest
from pydantic import ValidationError

from universe_ghost.domain.models import (
    DailyReturn,
    EventType,
    MembershipEvent,
)
from universe_ghost.domain.schemas import (
    INPUT_SCHEMA_ID,
    MEMBERSHIP_CSV_COLUMNS,
    RETURNS_CSV_COLUMNS,
    InputManifest,
    manifest_from_dict,
    manifest_from_file,
    manifest_from_json_text,
)


def _event(**overrides):
    base = {
        "symbol": "AAA",
        "valid_from": "2020-01-01",
        "valid_to": "2020-06-30",
        "event_type": "ADD",
    }
    base.update(overrides)
    return MembershipEvent.model_validate(base)


def _return(**overrides):
    base = {"date": "2020-01-01", "symbol": "AAA", "total_return": 0.01}
    base.update(overrides)
    return DailyReturn.model_validate(base)


def _manifest(**overrides):
    base = {
        "schema": "universeghost.input/v1",
        "frequency": "daily",
        "currency": "USD",
        "return_basis": "total_return",
        "delisting_returns_included": "unknown",
        "source_name": "synthetic-demo",
        "source_url": None,
    }
    base.update(overrides)
    return InputManifest.model_validate(base)


# --- MembershipEvent: valid shapes ---------------------------------------


def test_add_open_interval_is_valid():
    event = _event(valid_to=None)
    assert event.symbol == "AAA"
    assert event.valid_from.isoformat() == "2020-01-01"
    assert event.valid_to is None
    assert event.event_type is EventType.ADD
    assert event.is_interval_row() is True
    assert event.is_exit_row() is False


def test_empty_string_valid_to_means_open_interval():
    # CSV rows carry "" for an open-ended valid_to; it must parse as None.
    assert _event(valid_to="").valid_to is None
    assert _event(event_type="REMOVE", valid_to="").valid_to is None
    assert _event(event_type="REENTRY").is_interval_row() is True


def test_remove_and_delist_require_empty_valid_to():
    for event_type in ("REMOVE", "DELIST"):
        event = _event(event_type=event_type, valid_to=None)
        assert event.is_exit_row() is True
        assert event.is_interval_row() is False


def test_spec_example_rows_parse():
    rows = [
        {"symbol": "AAA", "valid_from": "2018-01-01", "valid_to": "2020-06-30", "event_type": "ADD"},
        {"symbol": "AAA", "valid_from": "2020-06-30", "valid_to": None, "event_type": "REMOVE"},
        {"symbol": "BBB", "valid_from": "2018-01-01", "valid_to": "2024-03-31", "event_type": "ADD"},
        {"symbol": "BBB", "valid_from": "2024-03-31", "valid_to": None, "event_type": "DELIST"},
        {"symbol": "CCC", "valid_from": "2020-07-01", "valid_to": None, "event_type": "ADD"},
    ]
    assert [MembershipEvent.model_validate(row).event_type for row in rows] == [
        EventType.ADD, EventType.REMOVE, EventType.ADD, EventType.DELIST, EventType.ADD,
    ]


# --- MembershipEvent: invalid shapes -------------------------------------


def test_unknown_event_type_rejected():
    with pytest.raises(ValidationError):
        _event(event_type="SPLIT")


def test_remove_with_valid_to_rejected():
    with pytest.raises(ValidationError):
        _event(event_type="REMOVE", valid_to="2020-06-30")


def test_delist_with_valid_to_rejected():
    with pytest.raises(ValidationError):
        _event(event_type="DELIST", valid_to="2020-06-30")


def test_valid_to_on_or_before_valid_from_rejected():
    with pytest.raises(ValidationError):
        _event(valid_from="2020-06-30", valid_to="2020-06-30")
    with pytest.raises(ValidationError):
        _event(valid_from="2020-06-30", valid_to="2020-01-01")


def test_empty_and_whitespace_symbol_rejected():
    with pytest.raises(ValidationError):
        _event(symbol="")
    with pytest.raises(ValidationError):
        _event(symbol="   ")


def test_symbol_is_stripped():
    assert _event(symbol="  AAA ").symbol == "AAA"


def test_non_iso_dates_rejected():
    for bad in ("2020/01/01", "20200101", "01-01-2020", "2020-1-1", "2020-13-01", "2020-02-30", "not-a-date"):
        with pytest.raises(ValidationError):
            _event(valid_from=bad)
        with pytest.raises(ValidationError):
            _event(valid_to=bad)


def test_extra_field_rejected():
    with pytest.raises(ValidationError):
        _event(note="unexpected")


def test_event_type_enum_values():
    assert {e.value for e in EventType} == {"ADD", "REENTRY", "REMOVE", "DELIST"}


# --- DailyReturn ----------------------------------------------------------


def test_return_boundaries():
    assert _return(total_return=-1.0).total_return == -1.0
    assert _return(total_return=0.0).total_return == 0.0
    assert _return(total_return=2.5).total_return == 2.5


def test_return_below_minus_one_rejected():
    with pytest.raises(ValidationError):
        _return(total_return=-1.000001)


def test_non_finite_return_rejected():
    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValidationError):
            _return(total_return=bad)


def test_return_non_iso_date_and_empty_symbol_rejected():
    with pytest.raises(ValidationError):
        _return(date="2020/01/01")
    with pytest.raises(ValidationError):
        _return(symbol="")


def test_return_extra_field_rejected():
    with pytest.raises(ValidationError):
        _return(volume=100)


# --- InputManifest --------------------------------------------------------


def test_spec_example_manifest_verbatim():
    text = json.dumps(
        {
            "schema": "universeghost.input/v1",
            "frequency": "daily",
            "currency": "USD",
            "return_basis": "total_return",
            "delisting_returns_included": "unknown",
            "source_name": "synthetic-demo",
            "source_url": None,
        }
    )
    manifest = manifest_from_json_text(text)
    assert manifest.schema == INPUT_SCHEMA_ID
    assert manifest.frequency == "daily"
    assert manifest.currency == "USD"
    assert manifest.return_basis == "total_return"
    assert manifest.delisting_returns_included == "unknown"
    assert manifest.source_name == "synthetic-demo"
    assert manifest.source_url is None


def test_manifest_delisting_flag_accepts_bool_and_unknown():
    assert _manifest(delisting_returns_included=True).delisting_returns_included is True
    assert _manifest(delisting_returns_included=False).delisting_returns_included is False
    assert _manifest(delisting_returns_included="unknown").delisting_returns_included == "unknown"


def test_manifest_price_return_basis_accepted():
    assert _manifest(return_basis="price_return").return_basis == "price_return"


def test_manifest_rejects_wrong_schema_frequency_basis():
    with pytest.raises(ValidationError):
        _manifest(schema="universeghost.input/v2")
    with pytest.raises(ValidationError):
        _manifest(frequency="weekly")
    with pytest.raises(ValidationError):
        _manifest(return_basis="dividend_return")
    with pytest.raises(ValidationError):
        _manifest(delisting_returns_included="maybe")


def test_manifest_rejects_missing_required_field():
    data = {
        "schema": "universeghost.input/v1",
        "frequency": "daily",
        "currency": "USD",
        "return_basis": "total_return",
        "delisting_returns_included": "unknown",
        "source_name": "synthetic-demo",
        "source_url": None,
    }
    # Required fields: omitting one must fail.
    for key in ("currency", "return_basis", "delisting_returns_included", "source_name"):
        reduced = {k: v for k, v in data.items() if k != key}
        with pytest.raises(ValidationError):
            manifest_from_dict(reduced)
    # Frozen-default fields: omitting one falls back to the frozen value.
    assert manifest_from_dict({k: v for k, v in data.items() if k != "schema"}).schema == INPUT_SCHEMA_ID
    assert manifest_from_dict({k: v for k, v in data.items() if k != "frequency"}).frequency == "daily"
    assert manifest_from_dict({k: v for k, v in data.items() if k != "source_url"}).source_url is None


def test_manifest_rejects_empty_currency_and_source_name():
    with pytest.raises(ValidationError):
        _manifest(currency="")
    with pytest.raises(ValidationError):
        _manifest(source_name="  ")


def test_manifest_dump_round_trips_frozen_json_key():
    manifest = _manifest()
    dumped = manifest.model_dump(by_alias=True)
    assert dumped["schema"] == "universeghost.input/v1"
    assert manifest_from_dict(dumped).model_dump(by_alias=True) == dumped


def test_manifest_from_file(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "schema": "universeghost.input/v1",
                "frequency": "daily",
                "currency": "USD",
                "return_basis": "total_return",
                "delisting_returns_included": False,
                "source_name": "synthetic-demo",
                "source_url": "https://example.invalid/data",
            }
        ),
        encoding="utf-8",
    )
    assert manifest_from_file(path).source_url == "https://example.invalid/data"


# --- CSV column contracts ---------------------------------------------------


def test_csv_column_contracts_are_frozen():
    assert MEMBERSHIP_CSV_COLUMNS == ("symbol", "valid_from", "valid_to", "event_type")
    assert RETURNS_CSV_COLUMNS == ("date", "symbol", "total_return")
