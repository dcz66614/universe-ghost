# TASK HANDOFF — P046-T001

```text
TASK_ID: P046-T001
PROJECT_ID: P046
BASE_COMMIT: (none — initial commit; repository created by this task, empty tree before)
GOAL: 环境探测与工程骨架：记录真实 VM 环境，创建 Python 项目骨架和依赖锁（计划 §7 P046-T001）。
INPUTS:
  - ~/workspace/verify/p046/PROJECT_BOOK.md (SPEC 1.0.0, SHA-256 9802eb97… — verified this run)
  - ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md (SHA-256 e0fc47e9… — verified this run)
  - ~/workspace/p046-establishment/00_control/t000/T000_DEDUP_RECORD.md (T000 PASS, read-only)
  - Empty work directory ~/workspace/p046-establishment/ (only 00_control/t000 existed)
ALLOWED_PATHS:
  - 工程配置、环境记录、空目录初始化文件、骨架占位文件
  - app.py (T001 skeleton stub only; full UI owned by T011)
  - pyproject.toml, requirements.lock, ENVIRONMENT.md, LICENSE, README.md,
    THIRD_PARTY_NOTICES.md (placeholder), .streamlit/config.toml, .gitignore
  - src/universe_ghost/{domain,core,io,synthetic,ui}/__init__.py (empty)
  - tests/{unit,oracle,integration,e2e}/__init__.py (empty)
  - fixtures/synthetic_40/.gitkeep, artifacts/.gitkeep
  - scripts/run_demo.py, scripts/verify_release.py (skeleton stubs)
  - 00_control/dependency_tree.txt, 00_control/streamlit_boot.log
FORBIDDEN_PATHS:
  - src/universe_ghost/core/ 业务实现 (untouched — only empty __init__.py)
  - tests/oracle/ 测试逻辑 (untouched — only empty __init__.py)
  - 产品契约 PROJECT_BOOK.md / IMPLEMENTATION_PLAN.md (read-only, not modified)
  - No business code and no test logic written anywhere in this task.
OUTPUT_PATHS:
  - ~/workspace/p046-establishment/ (git repo root, branch main)
  - ~/workspace/p046-establishment/00_control/TASK_HANDOFF_T001.md (this file)
  - ~/workspace/p046-establishment/00_control/dependency_tree.txt
  - ~/workspace/p046-establishment/00_control/streamlit_boot.log
COMMANDS_RUN:
  - python3.12 --version; python3.12 -m pip --version
  - python3.12 -c "import platform, multiprocessing; ..." (OS/arch/cores)
  - git --version; uname -a; nproc; free -h; df -h /home/hatch; cat /etc/os-release
  - /opt/meta-chromium/chrome --version (browser probe)
  - python3.12 -m venv .venv; .venv/bin/python -m pip install --upgrade pip
  - .venv/bin/python -m pip install pandas duckdb numpy "pydantic>=2" streamlit plotly pytest
  - .venv/bin/python -m pip freeze > requirements.lock
  - .venv/bin/python -m compileall src
  - .venv/bin/python -m pytest -q
  - .venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
    (background, then curl http://127.0.0.1:8501/ and ss -ltn; killed after verification)
  - .venv/bin/python scripts/verify_release.py --strict
  - .venv/bin/python scripts/run_demo.py
  - Clean-env check: python3.12 -m venv .venv-check; .venv-check/bin/python -m pip install -r requirements.lock;
    compileall src; pytest -q; import check of all 7 direct deps (then .venv-check removed)
  - git init -b main; git add -A; git commit (initial commit)
EXIT_CODES:
  - python --version (venv): 0 — Python 3.12.3
  - pip --version (venv): 0 — pip 26.3.1
  - compileall src (.venv): 0
  - pytest -q (.venv): 5 — "no tests ran" (pytest's documented no-tests-collected code; T001 writes no test logic, so 0 tests exist; framework starts correctly)
  - streamlit run (loopback bind): started, HTTP 200 on http://127.0.0.1:8501, ss showed LISTEN 127.0.0.1:8501 (pid 12359); stopped cleanly, port free afterwards
  - verify_release.py --strict: 0 — PASS (T001 skeleton gate; tolerates pytest exit 5 with an explicit note)
  - run_demo.py: 0 — skeleton stub message
  - Clean-env (.venv-check) pip install -r requirements.lock: 0
  - Clean-env compileall: 0; clean-env pytest: 5 (same no-tests reason); clean-env imports: OK
TEST_RESULTS:
  - No tests exist yet (by design — T001 writes no test logic). pytest starts and reports "no tests ran in 0.01s".
  - All 7 direct dependencies import successfully in both venvs with the frozen versions.
EVIDENCE_PATHS:
  - ~/workspace/p046-establishment/ENVIRONMENT.md (measured environment + frozen versions)
  - ~/workspace/p046-establishment/00_control/dependency_tree.txt (installed-only tree, 45 packages)
  - ~/workspace/p046-establishment/00_control/streamlit_boot.log (Uvicorn started on 127.0.0.1:8501)
  - ~/workspace/p046-establishment/requirements.lock (SHA-256 71ce86b3b5eced71b14175649d841d9758ed90b58d7841319dece0448d742844)
CHANGED_FILES:
  - 28 files staged in the initial commit (see SHA256 list below); .venv/ excluded by .gitignore;
    00_control/t000/source-release.zip (5 MB P0003 evidence) excluded by .gitignore and NOT committed.
SHA256:
  - requirements.lock: 71ce86b3b5eced71b14175649d841d9758ed90b58d7841319dece0448d742844
  - ENVIRONMENT.md: 00f8b56f08aa4638d754e0e7ee0756f247d6b5a7dbcb4723ed6569e815ec7a39
  - pyproject.toml: 08cc9d61cb864998125b3e44e67aec970f85ac682fad8e2bda4f4d6571bb69da
  - app.py: 597509e317029528de163d9831f129a7000b6e63e0371080e81eab7efcab3acd
  - LICENSE: 550f57caa301cadf05ccebb3ccce38186624f10228d92e0715cf7a454f69f867
  - README.md: 650c1f75c96063fe6233c1274ad8c440841ec02e3e01a8b68de70bcaddd4ede4
  - THIRD_PARTY_NOTICES.md: 1eb1eb6234fb8ed62f8d949b9201068b0ba047efe5d57884da1100f34489ddb8
  - .streamlit/config.toml: db47d48003e792316848e6d181bbb5176b540e2c256c020119ef1e15ea943457
  - scripts/verify_release.py: 2b0489d045a9b60ddfb190e6b487e42a498a66207a640078b1870691635d73ad
  - scripts/run_demo.py: e759cf8d9481cbe94f88d2ebebaca21885bda434af87fed1dffe7e9f23170c99
  - 00_control/dependency_tree.txt: 3ab8fe7c7dfe34c455844675d8c96e6e8adbe0784480ec9c483a2eca61faaab3
  - 00_control/streamlit_boot.log: 0bef7675f960b85128211e9996832ef92718e99aa20cc9b62049aefa0cd49040
  - 00_control/t000/T000_DEDUP_RECORD.md: 0e5e099ac4d6bbbbcabb6a1fff44b8c311b46926cea9269344acb0fde7f4afd9
  - 00_control/t000/SOURCE_MANIFEST.csv: a196f90982d9cad2965d296fb2e7ffe1bd66cfcd200153e5a3ade53dbd8657bb
  - 00_control/t000/SHA256SUMS.txt: 2975f21cb731e85168564220b893614bd2c18d355142477f77c200b958d8ffa7
  - All __init__.py and .gitkeep files: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 (empty)
  - .gitignore: 895b3ba97f5854775e100bce31eec9531a21d1fc5bb51918688ace0237ebb4bb
KNOWN_LIMITATIONS:
  - pytest exit code is 5, not 0, because zero tests exist (T001 writes no test logic by task rule).
    This is expected and documented; verify_release.py accepts 5 in skeleton mode with an explicit note.
    T002+ tasks will add real tests and the exit code must become 0.
  - System-wide `python` binary is absent on this VM (`python: command not found`); only
    `python3`/`python3.12` exist system-wide. All acceptance commands were run via the venv's
    `python` (.venv/bin/python, Python 3.12.3). Recorded in ENVIRONMENT.md; not a plan deviation.
  - macOS and Windows: NOT_TESTED (this VM is Linux only).
  - Memory was tight at probe time (~1.1 GiB available of 7.8 GiB); install and runs still completed.
  - THIRD_PARTY_NOTICES.md is a placeholder; license strings there are NOT verified — T013 must confirm each.
  - verify_release.py is a minimal skeleton gate; full strict checks land in T014.
  - Git identity for the initial commit was set locally (repo config only): Sam Du <jalenbrunson6666@gmail.com>
    (no global git identity existed on this VM).
ROLLBACK_COMMIT: (none — initial commit; rollback = discard this commit / delete the repository)
STATUS: PASS
```

## 环境实测值（摘要）

- OS：Ubuntu 24.04.5 LTS，内核 Linux 7.0.0-56-generic，x86_64，4 核
- 内存：7.8 GiB 总量，探测时可用约 1.1 GiB；Swap 1.0 GiB
- Python：3.12.3（`/usr/bin/python3.12`），pip 24.0（系统）/ 26.3.1（venv）
- Git：2.43.0
- 工作区：`/home/hatch/workspace/p046-establishment`
- 磁盘：`/home/hatch` 150G，49G 可用
- 浏览器：Muse Browser 158.0.8127.123（`/opt/meta-chromium/chrome`）；另有 Playwright Chromium 构建；macOS/Windows：NOT_TESTED
- Python 3.12.x 要求：满足，无偏差

## 冻结的依赖版本

| 包 | 版本 |
|---|---|
| Python | 3.12.3 |
| pandas | 3.1.2 |
| DuckDB | 2.0.1 |
| NumPy | 2.5.5 |
| Pydantic | 2.14.4 |
| Streamlit | 1.68.0 |
| Plotly | 7.2.0 |
| pytest | 9.2.0 |

`requirements.lock` SHA-256：`71ce86b3b5eced71b14175649d841d9758ed90b58d7841319dece0448d742844`；
venv 内共 45 个包；干净环境（`.venv-check`，已删除）从锁文件重装成功，
compileall 与导入检查均通过。

## 验收命令退出码

| 命令 | 退出码 |
|---|---|
| `python --version`（venv） | 0 |
| `python -m pip --version`（venv） | 0 |
| `python -m compileall src` | 0 |
| `python -m pytest -q` | 5（无测试可收集，骨架预期；框架正常启动） |
| `python -m streamlit run app.py --server.address 127.0.0.1` | 启动成功，`127.0.0.1:8501` HTTP 200，已停 |
| `python scripts/verify_release.py --strict` | 0（PASS，骨架门禁） |
