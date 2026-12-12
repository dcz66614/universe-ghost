"""Input schemas for P046 UniverseGhost (SPEC 1.0.0, PROJECT_BOOK §6.3).

Holds the ``manifest.json`` model plus the frozen CSV column contracts.
Row models live in :mod:`universe_ghost.domain.models`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from typing_extensions import Annotated

from universe_ghost.domain.models import DailyReturn, MembershipEvent

__all__ = [
    "INPUT_SCHEMA_ID",
    "MEMBERSHIP_CSV_COLUMNS",
    "RETURNS_CSV_COLUMNS",
    "InputManifest",
    "MembershipEvent",
    "DailyReturn",
    "manifest_from_dict",
    "manifest_from_json_text",
    "manifest_from_file",
]

#: Frozen manifest schema identifier (PROJECT_BOOK §6.3).
INPUT_SCHEMA_ID = "universeghost.input/v1"

#: Required columns of ``universe_membership.csv`` (case-sensitive, §6.1).
MEMBERSHIP_CSV_COLUMNS: tuple[str, ...] = (
    "symbol",
    "valid_from",
    "valid_to",
    "event_type",
)

#: Required columns of ``returns.csv`` (case-sensitive, §6.2).
RETURNS_CSV_COLUMNS: tuple[str, ...] = (
    "date",
    "symbol",
    "total_return",
)


def _non_empty_str(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError(f"expected a string, got {value!r}")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("string must not be empty")
    return cleaned


NonEmptyStr = Annotated[str, BeforeValidator(_non_empty_str)]


def _non_empty_optional_str(value: object) -> str | None:
    if value is None:
        return None
    return _non_empty_str(value)


OptionalNonEmptyStr = Annotated[str | None, BeforeValidator(_non_empty_optional_str)]


class InputManifest(BaseModel):
    """The ``manifest.json`` contract (PROJECT_BOOK §6.3, minimum fields).

    Example (verbatim from the spec)::

        {
          "schema": "universeghost.input/v1",
          "frequency": "daily",
          "currency": "USD",
          "return_basis": "total_return",
          "delisting_returns_included": "unknown",
          "source_name": "synthetic-demo",
          "source_url": null
        }

    ``delisting_returns_included`` accepts JSON ``true`` / ``false`` or
    the string ``"unknown"``. Extra fields are ignored: the spec defines
    these as *minimum* fields, so generators may attach provenance
    metadata (e.g. seed, hashes) without breaking the contract.
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # The JSON key is "schema", but a field literally named ``schema``
    # shadows ``BaseModel.schema`` and triggers a Pydantic warning, so
    # the attribute is ``schema_`` with alias ``"schema"``. The
    # ``schema`` property below keeps attribute access ergonomic, and
    # ``model_dump(by_alias=True)`` reproduces the frozen JSON key.
    schema_: Literal["universeghost.input/v1"] = Field(
        default=INPUT_SCHEMA_ID, alias="schema"
    )
    frequency: Literal["daily"] = "daily"
    currency: NonEmptyStr
    return_basis: Literal["total_return", "price_return"]
    delisting_returns_included: bool | Literal["unknown"]
    source_name: NonEmptyStr
    source_url: OptionalNonEmptyStr = None

    @property
    def schema(self) -> str:
        """The frozen manifest schema identifier (JSON key ``"schema"``)."""
        return self.schema_


def manifest_from_dict(data: dict) -> InputManifest:
    """Validate a plain dict as an :class:`InputManifest`."""
    if not isinstance(data, dict):
        raise ValueError(f"manifest must be a JSON object, got {type(data).__name__}")
    return InputManifest.model_validate(data)


def manifest_from_json_text(text: str) -> InputManifest:
    """Parse and validate manifest JSON text."""
    return manifest_from_dict(json.loads(text))


def manifest_from_file(path: str | Path) -> InputManifest:
    """Read and validate a ``manifest.json`` file."""
    return manifest_from_json_text(Path(path).read_text(encoding="utf-8"))
