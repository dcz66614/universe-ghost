"""Input / output for P046 UniverseGhost (SPEC 1.0.0).

:mod:`universe_ghost.io.csv_loader` imports the frozen CSV and
manifest inputs; :mod:`universe_ghost.io.report_export` builds
and exports the ``universeghost.report/v1`` report and the two
CSV sidecars.
"""

from universe_ghost.io.csv_loader import (
    InputLoadError,
    LoadedInputs,
    MembershipData,
    ReturnsData,
    load_inputs,
    load_manifest_file,
    load_manifest_optional,
    load_membership_csv,
    load_returns_csv,
    sha256_bytes,
    sha256_file,
)
from universe_ghost.io.report_export import (
    FORMULA_VERSION,
    REPORT_SCHEMA_ID,
    REQUIRED_REPORT_FIELDS,
    build_report,
    canonical_report_json,
    export_membership_changes_csv,
    export_portfolio_returns_csv,
    export_report_bundle,
    export_report_json,
    load_portfolio_returns_csv,
    load_report_json,
    report_hash,
    validate_report_schema,
    verify_round_trip,
)

__all__ = [
    "FORMULA_VERSION",
    "REPORT_SCHEMA_ID",
    "REQUIRED_REPORT_FIELDS",
    "InputLoadError",
    "LoadedInputs",
    "MembershipData",
    "ReturnsData",
    "build_report",
    "canonical_report_json",
    "export_membership_changes_csv",
    "export_portfolio_returns_csv",
    "export_report_bundle",
    "export_report_json",
    "load_inputs",
    "load_manifest_file",
    "load_manifest_optional",
    "load_membership_csv",
    "load_portfolio_returns_csv",
    "load_report_json",
    "load_returns_csv",
    "report_hash",
    "sha256_bytes",
    "sha256_file",
    "validate_report_schema",
    "verify_round_trip",
]
