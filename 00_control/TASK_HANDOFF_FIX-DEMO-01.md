TASK_ID: P046-FIX-DEMO-01
PROJECT_ID: P046
BASE_COMMIT: 1b50d15
GOAL: 实现 scripts/run_demo.py（T001 留下的占位只打印 "demo not implemented yet"，T012 已如实记录）：命令行可运行的合成演示，加载 fixtures/synthetic_40/ 的 40 证券演示数据跑完整分析并导出报告包；写集成测试；全量回归通过。不碰其他任务卡。
INPUTS:
- 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md (SPEC 1.0.0) §5 用户流程、§8.1 三日手算样例、§9.2 导出、§9.3 状态诚实、§12 隐私；~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §3（发布结构含 scripts/run_demo.py）、§12（交接格式与 Git 规则）
- 主仓库 ~/workspace/p046-establishment/ base commit 1b50d15（T001–T012 已合入，全量 325 测试通过；真实演示路径是 T011 已验证的 app.py；scripts/run_demo.py 仍是占位）
- 只读接口：app.py 的 demo_paths()/run_analysis()/export_bytes()（T011 已验证的完整流水线：validate → compare → waterfall → report）、io/csv_loader.py 的 load_inputs、io/report_export.py 的 report_hash、fixtures/synthetic_40/（40 证券演示数据）、tests/fixtures/oracle_expected.json（冻结 Oracle 期望，S01）
ALLOWED_PATHS:
- scripts/run_demo.py（占位改实现）
- tests/integration/test_run_demo.py（新增）
- 00_control/TASK_HANDOFF_FIX-DEMO-01.md（本文件；同一份已复制到主仓库 ~/workspace/p046-establishment/00_control/TASK_HANDOFF_FIX-DEMO-01.md 供协调员验收，复制前已确认主仓库无同名未跟踪文件）
- artifacts/demo/（演示导出的报告包，worktree 内未跟踪证据，不提交）
FORBIDDEN_PATHS:
- src/ 下任何生产代码、app.py、tests/oracle/ 及其期望文件、domain/、synthetic/、io/、ui/、requirements.lock、pyproject.toml、.streamlit/config.toml、产品契约（均未改动，见 git status/diff 核查；未为让演示“跑通”跳过校验或放宽规则）
OUTPUT_PATHS:
- ~/workspace/p046-establishment-tfixdemo/scripts/run_demo.py（实现：argparse --out-dir，默认 artifacts/demo/；sys.path 自举 repo root + src/，无需 PYTHONPATH；复用 app.run_analysis；打印摘要；写出三文件并打印报告哈希）
- ~/workspace/p046-establishment-tfixdemo/tests/integration/test_run_demo.py（新增 3 测试）
- ~/workspace/p046-establishment-tfixdemo/artifacts/demo/analysis_report.json（67,785 B）、portfolio_returns.csv（232,916 B，524 行）、membership_changes.csv（2,442 B，75 行）
- ~/workspace/p046-establishment-tfixdemo/00_control/TASK_HANDOFF_FIX-DEMO-01.md（本文件）
COMMANDS_RUN:
- git worktree add ~/workspace/p046-establishment-tfixdemo -b fix/demo-01 1b50d15
- cd ~/workspace/p046-establishment-tfixdemo && ~/workspace/p046-establishment/.venv/bin/python scripts/run_demo.py（默认 --out-dir artifacts/demo/；另跑 --out-dir /tmp/demo2 核对确定性）
- cd ~/workspace/p046-establishment-tfixdemo && PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/integration/test_run_demo.py -q
- cd ~/workspace/p046-establishment-tfixdemo && PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q（全量回归）
- cd ~/workspace/p046-establishment-tfixdemo && PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
EXIT_CODES:
- git worktree add: 0（HEAD 1b50d15，分支 fix/demo-01）
- python scripts/run_demo.py: 0（~2.1s；--out-dir /tmp/demo2 亦 0，报告哈希相同）
- pytest tests/integration/test_run_demo.py -q: 0（3 passed）
- pytest -q（全量）: 0（328 passed in 20.48s，含 base 325 + 新增 3）
- python -m compileall src: 0
TEST_RESULTS:
- 新增 3 测试全部通过：(1) 冻结配置与 S01 场景定义一致（窗口/快照日/strict）；(2) 子进程跑 `python scripts/run_demo.py --out-dir <tmp>` 退出码 0、stderr 为空、stdout 含关键指标、三个导出文件存在、报告 schema 有效、终值财富/CAGR/CAGR 差/覆盖率与 Oracle S01 期望一致（误差 ≤1e-12）、stdout 报告哈希等于导出报告哈希、portfolio CSV 末行复现终值财富；(3) 直接调 main() 两次报告哈希相同（确定性）。
- 全量回归 328 passed（base 325 + 新增 3），无回归。
- 演示实测输出（场景 S01：全窗口 [2020-01-01, 2022-01-01)、快照日 2021-01-04、strict、252 交易日年化、daily_equal_weight_rebalanced、523 个交易日）：静态池终值财富 1.1339888180844524、累计收益 13.3989%、CAGR 6.2460%；历史池终值财富 1.1704757603167832、累计收益 17.0476%、CAGR 7.8796%；CAGR 差 -1.6337 pp（Oracle -1.633663988433809）；累计收益差 -3.6487 pp；终值财富比 -1 为 -0.031173；平均覆盖率 95.3785%、缺失成员日 372 个；分析状态 INCOMPLETE（诚实非通过，见 KNOWN_LIMITATIONS）。
- 报告哈希（SHA-256，规范 JSON）：aa2f91a76af85bb00692cc45c1e9227b0f01bc661147e054e61f8e4a54891fc0；两次运行（默认 out-dir 与 /tmp/demo2）哈希相同；导出文件 analysis_report.json 的文件 SHA-256 与该报告哈希相同（导出即规范 JSON 原文）。
EVIDENCE_PATHS:
- artifacts/demo/analysis_report.json（status INCOMPLETE，snapshot_date 2021-01-04，n_trading_days 523，input_hashes 与 manifest.json 所载一致）
- artifacts/demo/portfolio_returns.csv（524 行：表头 + 523 个交易日）
- artifacts/demo/membership_changes.csv（75 行：表头 + 74 个成员事件）
- 本次验收命令的 stdout 已记入本 handoff 的 TEST_RESULTS 与 EXIT_CODES（/tmp 临时日志不随 worktree 归档，复现命令见 COMMANDS_RUN）
CHANGED_FILES:
- scripts/run_demo.py（修改：T001 占位 → 完整实现，203 插入 / 6 删除）
- tests/integration/test_run_demo.py（新增）
- 00_control/TASK_HANDOFF_FIX-DEMO-01.md（新增，本文件）
- artifacts/demo/（新增，未跟踪证据，不提交）
SHA256:
- scripts/run_demo.py: 46758fb029a3e0e5b06bfd0a24b1d4215a10d055452fba0ea9adb524c2d15e93
- tests/integration/test_run_demo.py: 24b8f18f72d3b4dada9e736483384fe0749e04dada5b51439e8a6bb812fd2faa
- artifacts/demo/analysis_report.json: aa2f91a76af85bb00692cc45c1e9227b0f01bc661147e054e61f8e4a54891fc0
- artifacts/demo/portfolio_returns.csv: 5ad99fc2329a06bdc126d8583beb8bb8436ee635ebdafaddb53c99410ed240e6
- artifacts/demo/membership_changes.csv: af89d98e774b0f77464ef3d578ec0a592ac6e953b730431f2e3d81f35fa9c8d5
KNOWN_LIMITATIONS:
- 演示状态为 INCOMPLETE，不是 READY：strict 下静态池成员（SYN21–24、SYN29–32、SYN37–38）在加入前无收益行，平均覆盖率 95.3785%，缺失成员日 372 个；manifest 声明 delisting_returns_included 为 unknown，故同时有 DELISTING_RETURN_NOT_VERIFIED 警告。这是 fixture 数据设计使然（T011 集成测试亦已如实记录），脚本与报告均如实显示，未刷成通过；退出码 0 表示演示运行与导出成功，不表示分析通过。
- 快照日取 S01 的 2021-01-04（fixture 内合理快照日，“full panel, snapshot mid-window”），未取任务提到的 S06 快照日 2020-05-29：S06 的 Oracle 场景窗口是 [2020-03-02, 2020-09-01)，没有 Oracle 场景把全窗口与 2020-05-29 配对；只有 S01 能让全窗口演示的终值财富对上冻结 Oracle 期望（≤1e-12）。选择已写进脚本 docstring 与 stdout（Scenario: S01）。
- 脚本 import app.py 以复用 T011 已验证的 run_analysis（仅用其纯流水线 helper，不启动 Streamlit、不开服务器）；app.py 本身未改动。脚本用自身 __file__ 自举 sys.path（repo root + src/），故 `python scripts/run_demo.py` 无需 PYTHONPATH；pytest 仍按任务要求用 PYTHONPATH=src。
- artifacts/demo/ 未提交（超出允许修改范围），协调员复现只需在 worktree 里重跑 `python scripts/run_demo.py`，报告哈希应与本文件一致。
ROLLBACK_COMMIT: 1b50d15
STATUS: PASS
