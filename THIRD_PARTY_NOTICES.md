# Third-Party Notices (P046 UniverseGhost)

Dependency-license scan completed 2026-12-11 (UTC) by FIX-T013-01.

## Method

Every package pinned in `requirements.lock` (44 items) was checked
against the **installed distribution metadata** in the project venv
(`.venv`): the `License-Expression` field where present, otherwise
the `License` field and/or the `License ::` classifiers. The scan
read metadata only (no network, no LICENSE-file reading); each
installed version was verified to equal the frozen version in
`requirements.lock` (44/44 match, 0 missing).

## Verdict

43 of the 44 dependencies carry permissive licences. The one
exception is **certifi 2026.11.20 under MPL-2.0**, a weak
(file-level) copyleft licence — it is not a permissive licence
and is not described as one here. MPL-2.0 obligations attach to
certifi's own files; certifi is used unmodified as a dependency,
which is compatible with distributing this MIT-licensed project.
**No GPL, LGPL, AGPL, SSPL or other strong-copyleft /
incompatible licence was found.** All 44 dependencies are
cleared for release.

Licence distribution (44 total):

| Licence | Count |
|---|---:|
| MIT | 19 |
| BSD-3-Clause | 11 |
| BSD-2-Clause | 2 |
| Apache-2.0 | 7 |
| MPL-2.0 | 1 |
| BSD (classifier only) | 2 |
| MIT-CMU | 1 |
| PSF-2.0 | 1 |

## Full list

| Package | Frozen version | Licence | Source in installed metadata |
|---|---|---|---|
| altair | 6.4.0 | BSD-3-Clause | License-Expression |
| annotated-types | 0.8.0 | MIT | License-Expression |
| anyio | 4.16.0 | MIT | License-Expression |
| attrs | 26.1.0 | MIT | License-Expression |
| certifi | 2026.11.20 | MPL-2.0 | License field + classifier (Mozilla Public License 2.0) |
| charset-normalizer | 3.5.3 | MIT | License field |
| click | 8.5.1 | BSD-3-Clause | License-Expression |
| duckdb | 2.0.1 | MIT | Classifier (OSI Approved :: MIT License) |
| h11 | 0.16.0 | MIT | License field + classifier |
| idna | 3.22 | BSD-3-Clause | License-Expression |
| iniconfig | 2.3.1 | MIT | License-Expression |
| itsdangerous | 2.2.0 | BSD | Classifier (OSI Approved :: BSD License) |
| Jinja2 | 3.1.6 | BSD | Classifier (OSI Approved :: BSD License) |
| jsonschema | 4.26.0 | MIT | License-Expression |
| jsonschema-specifications | 2025.9.1 | MIT | License-Expression |
| MarkupSafe | 3.0.4 | BSD-3-Clause | License-Expression |
| narwhals | 2.31.0 | MIT | License-Expression |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | License-Expression (composite, verbatim) |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | License-Expression (either licence applies) |
| pandas | 3.1.2 | BSD-3-Clause | License-Expression |
| pillow | 13.0.0 | MIT-CMU | License-Expression |
| plotly | 7.2.0 | MIT | License-Expression |
| pluggy | 1.7.0 | MIT | License field + classifier |
| protobuf | 7.37.0 | BSD-3-Clause | License field |
| pyarrow | 26.0.1 | Apache-2.0 | License-Expression |
| pydantic | 2.14.4 | MIT | License-Expression |
| pydantic_core | 2.50.5 | MIT | License-Expression |
| pydeck | 0.9.4 | Apache-2.0 | License field ("Apache License 2.0") |
| Pygments | 2.21.0 | BSD-2-Clause | License-Expression |
| pytest | 9.2.0 | MIT | License-Expression |
| python-dateutil | 4.0.0 | BSD-3-Clause | License-Expression |
| python-multipart | 0.0.34 | Apache-2.0 | License-Expression |
| referencing | 0.37.0 | MIT | License-Expression |
| requests | 2.34.2 | Apache-2.0 | License field + classifier |
| rpds-py | 2026.9.1 | MIT | License-Expression |
| starlette | 1.10.0 | BSD-3-Clause | License-Expression |
| streamlit | 1.68.0 | Apache-2.0 | License-Expression |
| typing_extensions | 4.16.0 | PSF-2.0 | License-Expression |
| typing-inspection | 0.4.5 | MIT | License-Expression |
| tzdata | 2026.6 | Apache-2.0 | License field |
| urllib3 | 2.8.0 | MIT | License-Expression |
| uvicorn | 0.56.0 | BSD-3-Clause | License-Expression |
| watchdog | 7.1.1 | Apache-2.0 | License field |
| websockets | 17.4 | BSD-3-Clause | License-Expression |

## Notes

- This scan records the licence **as declared in the installed
  distribution metadata**. It is not a line-by-line audit of each
  package's full LICENSE text; the metadata declaration is the
  source of record for this release gate (plan §9.7).
- `numpy` declares a composite expression
  (`BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`); it is
  counted once under BSD-3-Clause in the distribution table above
  and listed verbatim here.
- `packaging` declares `Apache-2.0 OR BSD-2-Clause`; it is counted
  once under BSD-2-Clause in the distribution table above and
  listed verbatim here.
- `duckdb`, `itsdangerous` and `Jinja2` declare no
  `License-Expression` / `License` field in the installed metadata;
  their licences are taken from the `License ::` classifiers.
- The project itself is MIT-licensed (see `LICENSE`).
