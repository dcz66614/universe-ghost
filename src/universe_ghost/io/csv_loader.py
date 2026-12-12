"""CSV / manifest input loader (SPEC 1.0.0).

Implements the T008 import side (IMPLEMENTATION_PLAN §7 P046-T008)
for the frozen input contract of PROJECT_BOOK §6:

- ``universe_membership.csv``: required columns
  ``symbol, valid_from, valid_to, event_type`` (case-sensitive);
  at most 50,000 rows.
- ``returns.csv``: required columns ``date, symbol, total_return``
  (case-sensitive); ``(date, symbol)`` unique; ``total_return``
  finite and ``>= -1.0``; at most 2,000,000 rows.
- ``manifest.json``: validated through
  :mod:`universe_ghost.domain.schemas` (``InputManifest``).
- Any single CSV file at most 100 MiB.

Every failure raises :class:`InputLoadError`, which names the
file (basename only), the 1-based line number and the field —
never the raw cell value and never the source file's content
(PROJECT_BOOK §12: error messages carry only file name, line
and field). Nothing here silently repairs a source file: a bad
encoding, a missing column, a duplicate key or an illegal
number is an error, not a fix-up. Cross-row rules (interval
overlap, exit pairing, re-entry legality) are the T003
validator's job, not this module's — the loader only checks
field-level shape plus the duplicate-key rules that belong to
the file format itself (exact duplicate membership rows,
duplicate ``(date, symbol)`` return keys).

The raw bytes of every loaded file are hashed with SHA-256
before decoding; the hashes are returned with the loaded data
so the report exporter can record them as ``input_hashes``
(PROJECT_BOOK §5 item 8, §6.4, plan §4.5).
"""

from __future__ import annotations

import csv
import gc
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from pydantic import ValidationError

from universe_ghost.domain.models import (
    DailyReturn,
    EventType,
    MembershipEvent,
)
from universe_ghost.domain.schemas import (
    MEMBERSHIP_CSV_COLUMNS,
    RETURNS_CSV_COLUMNS,
    InputManifest,
    manifest_from_dict,
)

__all__ = [
    "MAX_CSV_BYTES",
    "MAX_MEMBERSHIP_ROWS",
    "MAX_RETURNS_ROWS",
    "InputLoadError",
    "LoadedInputs",
    "MembershipData",
    "ReturnsData",
    "load_inputs",
    "load_manifest_file",
    "load_manifest_optional",
    "load_membership_csv",
    "load_returns_csv",
    "sha256_bytes",
    "sha256_file",
]

#: Frozen size limits (PROJECT_BOOK §6.4).
MAX_MEMBERSHIP_ROWS = 50_000
MAX_RETURNS_ROWS = 2_000_000
MAX_CSV_BYTES = 100 * 1024 * 1024  # 100 MiB

_UTF8_BOM = b"\xef\xbb\xbf"

#: Pydantic messages echo the offending value after ``got ...``;
#: strip that tail so error text never carries file content.
_GOT_TAIL_RE = re.compile(r",?\s+got\s+.*$", re.DOTALL)

#: Strict ISO date shape, shared by the batched validators below
#: (the same shape :func:`_parse_iso_date` in
#: :mod:`universe_ghost.domain.models` enforces per row).
_ISO_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"

#: The frozen membership event-type enum, as plain strings.
_EVENT_TYPES = frozenset({"ADD", "REENTRY", "REMOVE", "DELIST"})

#: Field sets a validated model reports as "set" — every CSV
#: column is always present in the input row, so a fast-path
#: model carries all of its fields.
_DAILY_RETURN_FIELDS = frozenset({"date", "symbol", "total_return"})
_MEMBERSHIP_FIELDS = frozenset(
    {"symbol", "valid_from", "valid_to", "event_type"}
)


def _construct_daily_return(
    day: date, symbol: str, number: float
) -> DailyReturn:
    """Build one :class:`DailyReturn` without re-validation.

    The caller has already checked the values with the
    vectorised checks; this fills in exactly what
    :meth:`DailyReturn.model_construct` would set (``__dict__``
    with the three fields, ``__pydantic_fields_set__`` all
    three, ``__pydantic_extra__`` / ``__pydantic_private__``
    ``None``), so the object equals a validated one. Kept as
    a module-level function so the batched build can run it
    through :func:`map` (measured faster than an inline loop
    at 1.3M rows).
    """
    record = DailyReturn.__new__(DailyReturn)
    object.__setattr__(
        record,
        "__dict__",
        {"date": day, "symbol": symbol, "total_return": number},
    )
    object.__setattr__(
        record, "__pydantic_fields_set__", _DAILY_RETURN_FIELDS
    )
    object.__setattr__(record, "__pydantic_extra__", None)
    object.__setattr__(record, "__pydantic_private__", None)
    return record


def _construct_membership_event(
    symbol: str,
    start: date,
    end: date | None,
    event_type: str,
) -> MembershipEvent:
    """Build one :class:`MembershipEvent` without re-validation.

    Same contract as :func:`_construct_daily_return` (values
    pre-checked; fills in exactly what ``model_construct``
    would set, with ``event_type`` coerced to the enum).
    """
    event = MembershipEvent.__new__(MembershipEvent)
    object.__setattr__(
        event,
        "__dict__",
        {
            "symbol": symbol,
            "valid_from": start,
            "valid_to": end,
            "event_type": EventType(event_type),
        },
    )
    object.__setattr__(
        event, "__pydantic_fields_set__", _MEMBERSHIP_FIELDS
    )
    object.__setattr__(event, "__pydantic_extra__", None)
    object.__setattr__(event, "__pydantic_private__", None)
    return event


class _FastPathFallback(Exception):
    """Internal: the batched import cannot prove this file clean.

    Raised anywhere in a ``_load_*_csv_fast`` helper when the
    file needs the exact per-row loader — a parse problem, a
    value the vectorised checks reject, a duplicate key, or a
    structural shape pandas handles differently from the
    ``csv`` module. The caller then runs the slow path, which
    produces exactly the same result (or the same
    :class:`InputLoadError`) as before this optimisation.
    """


def _read_csv_frame(
    path: str | Path,
    text: str,
    file_name: str,
    required: tuple[str, ...],
    dtype: object,
) -> pd.DataFrame:
    """Parse the CSV at ``path`` into a pandas frame for the batched path.

    The header is validated with the same strict reader as the
    slow path (duplicate / missing columns raise
    :class:`InputLoadError` here, identically). Then pandas
    parses the rows from the file path (measured faster than
    from an in-memory buffer at 1.3M rows); any parse failure
    falls back. Two shapes pandas handles differently from the
    ``csv`` module are guarded explicitly and fall back too: a
    NUL byte or any quote character (quoting changes row
    splitting and line numbers), and a lone ``\\r`` (``\\r\\n``
    line endings are fine). Finally, pandas silently drops
    fields past the header width, so a long row would
    otherwise pass: with no quotes in the file every separator
    is a comma, so the comma count must equal
    ``(rows + header) * (columns - 1)``. A short row that
    compensates the count still fails the value checks in the
    caller, so it falls back as well.
    """
    if "\x00" in text or '"' in text:
        raise _FastPathFallback()
    if "\r" in text and re.search(r"\r(?!\n)", text):
        raise _FastPathFallback()
    reader, header = _open_csv_reader(text, file_name)
    _check_required_columns(header, required, file_name)
    try:
        frame = pd.read_csv(
            path,
            dtype=dtype,  # type: ignore[arg-type]
            keep_default_na=False,
        )
    except Exception:
        raise _FastPathFallback() from None
    if text.count(",") != (len(frame) + 1) * (len(header) - 1):
        raise _FastPathFallback()
    return frame


class InputLoadError(ValueError):
    """A locatable input-file error.

    ``file_name`` is the input file's basename, ``line`` the
    1-based file line (``None`` for file-level problems such as
    a missing file or an oversize file) and ``field`` the column
    or JSON field at fault (``None`` when no single field
    applies). ``str(error)`` renders as
    ``"<file>:<line> [<field>]: <message>"`` with the absent
    parts omitted, and never contains raw cell values.
    """

    def __init__(
        self,
        message: str,
        *,
        file_name: str,
        line: int | None = None,
        field: str | None = None,
    ) -> None:
        self.message = message
        self.file_name = file_name
        self.line = line
        self.field = field
        parts = [file_name]
        if line is not None:
            parts.append(f"line {line}")
        if field is not None:
            parts.append(f"field {field!r}")
        super().__init__(": ".join(parts) + f": {message}")


def sha256_bytes(data: bytes) -> str:
    """SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    """SHA-256 hex digest of a file's raw bytes."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class MembershipData:
    """Loaded ``universe_membership.csv`` (file order preserved)."""

    events: tuple[MembershipEvent, ...]
    sha256: str
    n_rows: int
    file_name: str


@dataclass(frozen=True)
class ReturnsData:
    """Loaded ``returns.csv`` (file order preserved).

    ``panel`` maps ``(date, symbol)`` to ``total_return`` — the
    shape the T006 portfolio engine consumes.
    """

    rows: tuple[DailyReturn, ...]
    panel: dict[tuple[date, str], float]
    sha256: str
    n_rows: int
    file_name: str


@dataclass(frozen=True)
class LoadedInputs:
    """One complete input set: both CSVs plus the manifest.

    ``manifest`` is ``None`` when no manifest file was supplied
    (PROJECT_BOOK §5 step 2: the manifest upload is optional).
    ``input_hashes`` maps the frozen file names to their raw-byte
    SHA-256 digests (``manifest.json`` maps to ``None`` when no
    manifest was supplied); it is what the report records.
    """

    membership: MembershipData
    returns: ReturnsData
    manifest: InputManifest | None
    manifest_sha256: str | None
    input_hashes: dict[str, str | None]


def _read_raw_bytes(path: str | Path, file_name: str) -> bytes:
    """Read a file's raw bytes, enforcing the size limit."""
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError as exc:
        raise InputLoadError(
            "file not found", file_name=file_name
        ) from exc
    except IsADirectoryError as exc:
        raise InputLoadError(
            "path is a directory, not a file", file_name=file_name
        ) from exc
    except OSError as exc:
        raise InputLoadError(
            f"cannot read file ({exc.strerror or exc})",
            file_name=file_name,
        ) from exc
    if len(raw) > MAX_CSV_BYTES:
        raise InputLoadError(
            f"file is {len(raw)} bytes, over the {MAX_CSV_BYTES}-byte "
            "limit for a single CSV file",
            file_name=file_name,
        )
    return raw


def _decode_utf8(raw: bytes, file_name: str) -> str:
    """Decode raw bytes as strict UTF-8 (no BOM, no fallback)."""
    if raw.startswith(_UTF8_BOM):
        raise InputLoadError(
            "file starts with a UTF-8 byte-order mark; save it as "
            "plain UTF-8 without a BOM",
            file_name=file_name,
            line=1,
        )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputLoadError(
            "file is not valid UTF-8 "
            f"(byte {exc.start} of {len(raw)}: {exc.reason})",
            file_name=file_name,
            line=1,
        ) from exc


def _clean_pydantic_message(message: str) -> str:
    """Drop the value-echoing tail of a Pydantic error message."""
    cleaned = _GOT_TAIL_RE.sub("", message).strip()
    cleaned = cleaned.removeprefix("Value error, ").strip()
    return cleaned or "invalid value"


def _first_validation_error(
    error: ValidationError, file_name: str, line: int
) -> InputLoadError:
    """Convert a Pydantic ValidationError to one InputLoadError.

    Only the first error is reported (one row, one problem at a
    time — the caller fixes it and re-runs); the field is the
    dotted location, the message carries no cell value. A
    model-level (cross-field) error has an empty location, so
    the field is recovered from the message itself, which names
    the field it complains about (``valid_to must be ...``).
    """
    first = error.errors(include_url=False)[0]
    location = first.get("loc", ())
    field = ".".join(str(part) for part in location) or None
    message = _clean_pydantic_message(first.get("msg", "invalid value"))
    if field is None:
        # A model-level error names its field inside the message
        # ("valid_to must be ..." / "REMOVE rows must have empty
        # valid_to"); take the first column name mentioned.
        earliest: tuple[int, str] | None = None
        for column in (
            "symbol",
            "valid_from",
            "valid_to",
            "event_type",
            "date",
            "total_return",
        ):
            match = re.search(rf"\b{re.escape(column)}\b", message)
            if match is not None and (
                earliest is None or match.start() < earliest[0]
            ):
                earliest = (match.start(), column)
        if earliest is not None:
            field = earliest[1]
    return InputLoadError(
        message,
        file_name=file_name,
        line=line,
        field=field,
    )


def _open_csv_reader(
    text: str, file_name: str
) -> tuple[csv.DictReader, list[str]]:
    """Build a strict DictReader and validate its header.

    The header must contain every required column, spelled
    exactly (case-sensitive). A duplicated column name is an
    error (``csv`` would otherwise silently drop one copy).
    Extra columns are ignored — the contract fixes the required
    columns, it does not forbid provenance columns.
    """
    reader = csv.DictReader(io.StringIO(text), strict=True)
    if reader.fieldnames is None:
        raise InputLoadError(
            "file is empty; expected a header row",
            file_name=file_name,
            line=1,
        )
    header = [name if name is not None else "" for name in reader.fieldnames]
    seen: set[str] = set()
    for name in header:
        if name in seen:
            raise InputLoadError(
                "duplicate column in header",
                file_name=file_name,
                line=1,
                field=name,
            )
        seen.add(name)
    return reader, header


def _check_required_columns(
    header: list[str], required: tuple[str, ...], file_name: str
) -> None:
    """Require every frozen column, case-sensitive (§6.1/§6.2)."""
    for column in required:
        if column not in header:
            raise InputLoadError(
                "missing required column (column names are "
                "case-sensitive)",
                file_name=file_name,
                line=1,
                field=column,
            )


def _iter_csv_rows(
    path: str | Path,
    required: tuple[str, ...],
    max_rows: int,
    what: str,
) -> tuple[list[tuple[int, dict[str, str]]], str, str]:
    """Read + decode + header-check a CSV; return raw row dicts.

    Returns ``(rows, sha256, file_name)`` where ``rows`` is a
    list of ``(line, values)`` pairs — ``line`` is the file's
    1-based line number (header is line 1), so errors name the
    line a user sees in an editor, and ``values`` maps each
    required column to its raw cell string. Blank lines (every
    cell empty) are skipped; a row with the wrong number of
    fields is an error.
    """
    file_name = Path(path).name
    raw = _read_raw_bytes(path, file_name)
    digest = sha256_bytes(raw)
    text = _decode_utf8(raw, file_name)
    reader, header = _open_csv_reader(text, file_name)
    _check_required_columns(header, required, file_name)
    rows: list[tuple[int, dict[str, str]]] = []
    try:
        for row in reader:
            line = reader.line_num
            if row.get(None) is not None:
                # Extra fields beyond the header: csv parks them
                # under the None key.
                raise InputLoadError(
                    "row has more fields than the header",
                    file_name=file_name,
                    line=line,
                )
            cells = [
                value
                for value in row.values()
                if value is not None
            ]
            if all(cell.strip() == "" for cell in cells):
                # A fully blank line: skip it (a trailing blank
                # line is normal); it carries no data.
                continue
            values: dict[str, str] = {}
            for column in required:
                value = row.get(column)
                if value is None:
                    raise InputLoadError(
                        "row has fewer fields than the header",
                        file_name=file_name,
                        line=line,
                        field=column,
                    )
                values[column] = value
            rows.append((line, values))
            if len(rows) > max_rows:
                raise InputLoadError(
                    f"{what} has more than {max_rows} data rows",
                    file_name=file_name,
                    line=line,
                )
    except csv.Error as exc:
        raise InputLoadError(
            f"malformed CSV ({exc})",
            file_name=file_name,
            line=reader.line_num,
        ) from exc
    return rows, digest, file_name


def _load_membership_csv_fast(
    path: str | Path, text: str, digest: str, file_name: str
) -> MembershipData:
    """Batched membership import (see :func:`_read_csv_frame`).

    Vectorised checks mirror the per-row model exactly: symbol
    stripped and non-empty, ``valid_from`` / non-empty
    ``valid_to`` strict ISO calendar dates, ``event_type`` in
    the frozen enum, exit rows with empty ``valid_to``,
    interval rows with ``valid_to`` empty or strictly after
    ``valid_from``, and no exact duplicate row (checked on the
    normalised key, as the slow path does). Any failure raises
    :class:`_FastPathFallback`; the caller then runs the slow
    path, which reports the first bad row with its file line
    and field. Models are built without re-validation — the
    values were already checked above — through
    :func:`_construct_membership_event`, which fills in exactly
    what ``model_construct`` would set, so the objects equal
    validated ones.
    """
    frame = _read_csv_frame(
        path, text, file_name, MEMBERSHIP_CSV_COLUMNS, str
    )
    if len(frame) > MAX_MEMBERSHIP_ROWS:
        raise _FastPathFallback()
    symbols = [cell.strip() for cell in frame["symbol"].tolist()]
    if not all(symbols):
        raise _FastPathFallback()
    valid_from_raw = frame["valid_from"].tolist()
    if not frame["valid_from"].str.match(_ISO_DATE_PATTERN).all():
        raise _FastPathFallback()
    try:
        valid_from_dates = list(map(date.fromisoformat, valid_from_raw))
    except ValueError:
        raise _FastPathFallback() from None
    valid_to_raw = frame["valid_to"].tolist()
    valid_to_stripped = [cell.strip() for cell in valid_to_raw]
    valid_to_empty = [cell == "" for cell in valid_to_stripped]
    valid_to_regex = frame["valid_to"].str.match(_ISO_DATE_PATTERN)
    if not (
        np.array(valid_to_empty, dtype=bool)
        | valid_to_regex.to_numpy()
    ).all():
        raise _FastPathFallback()
    try:
        valid_to_dates: list[date | None] = [
            None if empty else date.fromisoformat(raw)
            for empty, raw in zip(valid_to_empty, valid_to_raw)
        ]
    except ValueError:
        raise _FastPathFallback() from None
    event_types = frame["event_type"].tolist()
    if not frame["event_type"].isin(_EVENT_TYPES).all():
        raise _FastPathFallback()
    is_exit = [et in ("REMOVE", "DELIST") for et in event_types]
    if any(
        exit_row and not empty
        for exit_row, empty in zip(is_exit, valid_to_empty)
    ):
        raise _FastPathFallback()
    if any(
        (not exit_row)
        and (not empty)
        and not (end > start)  # type: ignore[operator]
        for exit_row, empty, end, start in zip(
            is_exit, valid_to_empty, valid_to_dates, valid_from_dates
        )
    ):
        raise _FastPathFallback()
    keys = list(
        zip(
            symbols,
            valid_from_raw,
            [
                "" if empty else raw
                for empty, raw in zip(valid_to_empty, valid_to_raw)
            ],
            event_types,
        )
    )
    if len(set(keys)) != len(keys):
        raise _FastPathFallback()
    events = tuple(
        map(
            _construct_membership_event,
            symbols,
            valid_from_dates,
            valid_to_dates,
            event_types,
        )
    )
    return MembershipData(
        events=events,
        sha256=digest,
        n_rows=len(events),
        file_name=file_name,
    )


def _load_membership_csv_slow(path: str | Path) -> MembershipData:
    """Per-row membership import (the pre-optimisation loader).

    Kept verbatim as the fallback: any file the batched path
    cannot prove clean is loaded here, so its errors (file,
    line, field — never the cell value) are exactly the ones
    callers have always seen.
    """
    rows, digest, file_name = _iter_csv_rows(
        path, MEMBERSHIP_CSV_COLUMNS, MAX_MEMBERSHIP_ROWS, "membership"
    )
    events: list[MembershipEvent] = []
    seen: dict[tuple[str, str, str, str], int] = {}
    for line, row in rows:
        try:
            event = MembershipEvent.model_validate(row)
        except ValidationError as exc:
            raise _first_validation_error(exc, file_name, line) from exc
        key = (
            event.symbol,
            event.valid_from.isoformat(),
            event.valid_to.isoformat() if event.valid_to else "",
            event.event_type.value,
        )
        if key in seen:
            raise InputLoadError(
                "duplicate membership row (same symbol, dates and "
                "event type as an earlier row)",
                file_name=file_name,
                line=line,
                field="symbol",
            )
        seen[key] = line
        events.append(event)
    return MembershipData(
        events=tuple(events),
        sha256=digest,
        n_rows=len(events),
        file_name=file_name,
    )


def load_membership_csv(path: str | Path) -> MembershipData:
    """Load and field-validate ``universe_membership.csv``.

    Each row must satisfy :class:`MembershipEvent` (§6.1:
    ISO dates, the ``ADD``/``REENTRY``/``REMOVE``/``DELIST``
    enum, ``valid_to`` empty on exit rows and strictly after
    ``valid_from`` on interval rows). An exact duplicate row
    (same symbol, dates and event type) is a duplicate-key
    error naming the later row's line.

    Valid files take the batched path
    (:func:`_load_membership_csv_fast`); anything the batched
    path cannot prove clean falls back to the per-row loader,
    so results and errors are identical to before.
    """
    file_name = Path(path).name
    raw = _read_raw_bytes(path, file_name)
    digest = sha256_bytes(raw)
    text = _decode_utf8(raw, file_name)
    try:
        return _load_membership_csv_fast(path, text, digest, file_name)
    except Exception:
        # Any fast-path problem — expected (_FastPathFallback)
        # or unexpected — degrades to the per-row loader, which
        # is the ground truth for results and errors.
        pass
    return _load_membership_csv_slow(path)


def _load_returns_csv_fast(
    path: str | Path, text: str, digest: str, file_name: str
) -> ReturnsData:
    """Batched returns import (see :func:`_read_csv_frame`).

    Vectorised checks mirror the per-row model exactly:
    ``date`` strict ISO calendar dates (regex shape plus
    :meth:`date.fromisoformat`, which rejects impossible
    calendar dates), ``symbol`` stripped and non-empty,
    ``total_return`` finite and ``>= -1.0`` (read as native
    ``float64`` — unparseable cells raise in the reader and
    fall back). Duplicates are caught by the panel itself:
    building ``{(date, symbol): value}`` drops a repeated key,
    so a short panel means a duplicate key and falls back. Any
    failure raises :class:`_FastPathFallback`; the caller then
    runs the slow path, which reports the first bad row with
    its file line and field. Models are built without
    re-validation — the values were already checked above —
    through :func:`_construct_daily_return`, which fills in
    exactly what ``model_construct`` would set, so the objects
    equal validated ones bit for bit (same ``__dict__``,
    fields set, ``__pydantic_extra__`` / ``__pydantic_private__``
    ``None``).
    """
    frame = _read_csv_frame(
        path,
        text,
        file_name,
        RETURNS_CSV_COLUMNS,
        {"date": str, "symbol": str, "total_return": "float64"},
    )
    if len(frame) > MAX_RETURNS_ROWS:
        raise _FastPathFallback()
    dates_raw = frame["date"]
    if not dates_raw.str.match(_ISO_DATE_PATTERN).all():
        raise _FastPathFallback()
    try:
        date_objs = list(map(date.fromisoformat, dates_raw.tolist()))
    except ValueError:
        raise _FastPathFallback() from None
    values = frame["total_return"].to_numpy()
    if not (np.isfinite(values).all() and (values >= -1.0).all()):
        raise _FastPathFallback()
    symbols = [cell.strip() for cell in frame["symbol"].tolist()]
    if not all(symbols):
        raise _FastPathFallback()
    value_list = frame["total_return"].tolist()
    panel = dict(zip(zip(date_objs, symbols), value_list))
    if len(panel) != len(frame):
        raise _FastPathFallback()
    rows = tuple(
        map(_construct_daily_return, date_objs, symbols, value_list)
    )
    return ReturnsData(
        rows=rows,
        panel=panel,
        sha256=digest,
        n_rows=len(rows),
        file_name=file_name,
    )


def _load_returns_csv_slow(path: str | Path) -> ReturnsData:
    """Per-row returns import (the pre-optimisation loader).

    Kept verbatim as the fallback: any file the batched path
    cannot prove clean is loaded here, so its errors (file,
    line, field — never the cell value) are exactly the ones
    callers have always seen.
    """
    rows, digest, file_name = _iter_csv_rows(
        path, RETURNS_CSV_COLUMNS, MAX_RETURNS_ROWS, "returns"
    )
    parsed: list[DailyReturn] = []
    panel: dict[tuple[date, str], float] = {}
    seen_lines: dict[tuple[date, str], int] = {}
    for line, row in rows:
        try:
            record = DailyReturn.model_validate(row)
        except ValidationError as exc:
            raise _first_validation_error(exc, file_name, line) from exc
        key = (record.date, record.symbol)
        if key in seen_lines:
            raise InputLoadError(
                "duplicate (date, symbol) key",
                file_name=file_name,
                line=line,
                field="date",
            )
        seen_lines[key] = line
        panel[key] = record.total_return
        parsed.append(record)
    return ReturnsData(
        rows=tuple(parsed),
        panel=panel,
        sha256=digest,
        n_rows=len(parsed),
        file_name=file_name,
    )


def load_returns_csv(path: str | Path) -> ReturnsData:
    """Load and field-validate ``returns.csv``.

    Each row must satisfy :class:`DailyReturn` (§6.2: ISO date,
    finite ``total_return >= -1.0``). A repeated ``(date,
    symbol)`` key is a duplicate-key error naming the later
    row's line.

    Valid files take the batched path
    (:func:`_load_returns_csv_fast`); anything the batched path
    cannot prove clean falls back to the per-row loader, so
    results and errors are identical to before.
    """
    file_name = Path(path).name
    raw = _read_raw_bytes(path, file_name)
    digest = sha256_bytes(raw)
    text = _decode_utf8(raw, file_name)
    # The batched path materialises ~1.3M model objects for a
    # full-size panel; the cyclic collector would otherwise scan
    # the young generation again and again while they are being
    # built (measured ~1.2s on this workload). Collection is
    # paused only for the batched attempt and always restored
    # (reference counting still frees garbage meanwhile; the
    # per-row fallback runs with collection on, as before).
    gc.disable()
    try:
        return _load_returns_csv_fast(path, text, digest, file_name)
    except Exception:
        # Any fast-path problem — expected (_FastPathFallback)
        # or unexpected — degrades to the per-row loader, which
        # is the ground truth for results and errors.
        pass
    finally:
        gc.enable()
    return _load_returns_csv_slow(path)


def load_manifest_file(path: str | Path) -> InputManifest:
    """Load and validate a ``manifest.json`` file (§6.3).

    The file must exist and must parse as JSON matching
    :class:`InputManifest`; any problem is an
    :class:`InputLoadError` naming the file (and the JSON field
    where one applies). Use :func:`load_manifest_optional`
    when the manifest may legitimately be absent.
    """
    file_name = Path(path).name
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError as exc:
        raise InputLoadError(
            "file not found", file_name=file_name
        ) from exc
    except IsADirectoryError as exc:
        raise InputLoadError(
            "path is a directory, not a file", file_name=file_name
        ) from exc
    except OSError as exc:
        raise InputLoadError(
            f"cannot read file ({exc.strerror or exc})",
            file_name=file_name,
        ) from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputLoadError(
            "file is not valid UTF-8 "
            f"(byte {exc.start} of {len(raw)}: {exc.reason})",
            file_name=file_name,
        ) from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InputLoadError(
            f"invalid JSON ({exc.msg} at line {exc.lineno}, "
            f"column {exc.colno})",
            file_name=file_name,
            field=None,
        ) from exc
    if not isinstance(data, dict):
        raise InputLoadError(
            "manifest must be a JSON object",
            file_name=file_name,
        )
    try:
        return manifest_from_dict(data)
    except ValidationError as exc:
        first = exc.errors(include_url=False)[0]
        location = first.get("loc", ())
        field = ".".join(str(part) for part in location) or None
        raise InputLoadError(
            _clean_pydantic_message(first.get("msg", "invalid value")),
            file_name=file_name,
            field=field,
        ) from exc


def load_manifest_optional(
    path: str | Path | None,
) -> tuple[InputManifest | None, str | None]:
    """Load a manifest when one is supplied, else ``(None, None)``.

    ``path`` may be ``None`` or point at a missing file — both
    mean "no manifest supplied" and are not errors (PROJECT_BOOK
    §5 step 2). A present-but-invalid file still raises
    :class:`InputLoadError`. Returns ``(manifest, sha256)``.
    """
    if path is None or not Path(path).exists():
        return None, None
    manifest = load_manifest_file(path)
    return manifest, sha256_file(path)


def load_inputs(
    membership_path: str | Path,
    returns_path: str | Path,
    manifest_path: str | Path | None = None,
) -> LoadedInputs:
    """Load one complete input set (§6.1–§6.3).

    Loads both CSVs and, when supplied, the manifest, and
    returns them with the raw-byte SHA-256 of each file as
    ``input_hashes`` (``manifest.json`` maps to ``None`` when no
    manifest was supplied — the report then records the
    delisting-return declaration as unverified).
    """
    membership = load_membership_csv(membership_path)
    returns = load_returns_csv(returns_path)
    manifest, manifest_hash = load_manifest_optional(manifest_path)
    input_hashes: dict[str, str | None] = {
        "universe_membership.csv": membership.sha256,
        "returns.csv": returns.sha256,
        "manifest.json": manifest_hash,
    }
    return LoadedInputs(
        membership=membership,
        returns=returns,
        manifest=manifest,
        manifest_sha256=manifest_hash,
        input_hashes=input_hashes,
    )
