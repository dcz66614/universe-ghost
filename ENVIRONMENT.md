# ENVIRONMENT.md — P046 UniverseGhost (T001, measured 2026-12-11 ~02:1x GMT)

All values below were measured live on this VM during T001. No historical
environment record was reused. Platforms not run here are marked
`NOT_TESTED`.

## Host

| Item | Measured value |
|---|---|
| OS | Ubuntu 24.04.5 LTS (`PRETTY_NAME="Ubuntu 24.04.5 LTS"`, `VERSION_ID="24.04"`) |
| Kernel | Linux 7.0.0-56-generic x86_64 (`Linux htch-runtime 7.0.0-56-generic #1 SMP PREEMPT_DYNAMIC Mon Dec 7 13:13:59 UTC 2026 x86_64`) |
| CPU architecture | x86_64 |
| CPU cores | 4 (`multiprocessing.cpu_count()` / `nproc`) |
| Memory total | 7.8 GiB (MemTotal 8,189,844 kB) |
| Memory available at probe | ~1.1 GiB (MemAvailable 1,123,688 kB; ~6.9 GiB used at probe time) |
| Swap | 1.0 GiB (483 MiB used at probe time) |
| Workspace absolute path | `/home/hatch/workspace/p046-establishment` |
| Disk (`/home/hatch`) | 150G total, 102G used, 49G available (68%) |
| Git | 2.43.0 |
| Browser (VM) | Muse Browser 158.0.8127.123 (`/opt/meta-chromium/chrome --version`); Playwright Chromium builds also present under `~/.cache/ms-playwright/` (chromium-1228/1248/1254/1255). No system Chrome/Firefox binary in `/usr/bin`. |
| Node.js | v24.22.1 (not a project dependency; recorded for completeness) |
| macOS | NOT_TESTED |
| Windows | NOT_TESTED |

## Python

| Item | Measured value |
|---|---|
| Interpreter | Python 3.12.3 (`/usr/bin/python3.12`) — satisfies the plan's Python 3.12.x requirement; **no deviation** |
| System `python` command | NOT present on PATH (`python: command not found`); `python3` / `python3.12` are the system entry points. Inside the project venv (`.venv`), `python` resolves to the venv's Python 3.12.3, so all acceptance commands below are run with the venv activated (or via `.venv/bin/python`). |
| pip (system) | pip 24.0 (`python3.12 -m pip --version`) |
| pip (venv) | pip 26.3.1 (upgraded inside the venv only during T001 setup) |
| Virtual environment | `.venv` at `/home/hatch/workspace/p046-establishment/.venv` (created with `python3.12 -m venv .venv`; excluded from git via `.gitignore`) |

## Frozen dependencies (`requirements.lock`)

Installed 2026-12-11 from the default PyPI index into a clean venv with
`python -m pip install pandas duckdb numpy "pydantic>=2" streamlit plotly pytest`.
All seven direct dependencies resolved and installed successfully.

| Package | Frozen version |
|---|---|
| Python | 3.12.3 |
| pandas | 3.1.2 |
| DuckDB | 2.0.1 |
| NumPy | 2.5.5 |
| Pydantic | 2.14.4 (2.x as required) |
| Streamlit | 1.68.0 |
| Plotly | 7.2.0 |
| pytest | 9.2.0 |

- Total installed packages in the venv: 45 (see `00_control/dependency_tree.txt`).
- `requirements.lock` SHA-256: `71ce86b3b5eced71b14175649d841d9758ed90b58d7841319dece0448d742844`
- Dependency tree: `00_control/dependency_tree.txt` (installed-only tree,
  generated with `importlib.metadata`, depth 2 from each direct dependency).
- No paid service, no system upgrade, and no non-PyPI source was used.
  Only `pip install` from the normal index was needed; no real data was
  downloaded.

## Runtime constraints (from the plan, verified in this skeleton)

- Streamlit binds to `127.0.0.1` only (`.streamlit/config.toml` sets
  `server.address = "127.0.0.1"` and `server.headless = true`).
- `browser.gatherUsageStats = false` in `.streamlit/config.toml`.
- No remote fonts, CDN, external API, GPU, runtime LLM, or telemetry is
  used by the skeleton.

## Deviations

- None from the plan's Python 3.12.x requirement (3.12.3 installed).
- System-wide `python` binary absent; venv `python` is used instead.
  This is an environment quirk, not a plan deviation.
- Memory was tight at probe time (~1.1 GiB available of 7.8 GiB); the
  venv install and test runs still completed. Later tasks should keep
  peak memory in mind (the 500-securities × 10-years performance gate
  in T012 is measured on this same VM class).
