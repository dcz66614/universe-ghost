# TASK_HANDOFF — P046-T012 全量回归与性能门禁

```text
TASK_ID: P046-T012
PROJECT_ID: P046
BASE_COMMIT: 4da92a65cf5a1e59551e100450bfd0333401a116 (4da92a6, T001–T011 已合入)
GOAL: 全量回归与性能门禁：完整测试、30 场景 Oracle parity 逐场景核对、
  500 证券×10 年性能门禁（≤10s）、确定性哈希复跑。只测不修。
INPUTS:
  - 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md (SPEC 1.0.0) §8.3
  - 实施计划 ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §7 T012 卡、§8.2 测试矩阵
  - 主仓库 ~/workspace/p046-establishment/ (git, main, base 4da92a6)
  - tests/fixtures/oracle_expected.json (30 场景期望，seed 20261129)
  - fixtures/synthetic_40/ (40 证券合成样本)
ALLOWED_PATHS:
  - scripts/t012_parity_report.py (新增), scripts/t012_perf.py (新增)
  - artifacts/test/, artifacts/performance/ (日志与报告)
FORBIDDEN_PATHS:
  - core/、domain/、synthetic/、io/、ui/、app.py、tests/oracle/ 及其期望文件、
    requirements.lock、pyproject.toml、.streamlit/config.toml（均未修改）
OUTPUT_PATHS:
  - artifacts/test/pytest.log
  - artifacts/test/oracle.log
  - artifacts/test/parity_report.txt
  - artifacts/test/determinism_fixture.log
  - artifacts/test/run_demo.log
  - artifacts/performance/performance.log
  - artifacts/performance/performance_profiled.log
  - artifacts/performance/PERFORMANCE_REPORT.md
  - scripts/t012_parity_report.py
  - scripts/t012_perf.py
  - 00_control/TASK_HANDOFF_T012.md (本文件；副本已同步到主仓库同路径)
COMMANDS_RUN (worktree ~/workspace/p046-establishment-t012, branch p046-t012,
  均用主仓库 .venv: PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python):
  - python -m pytest -q
  - python -m pytest tests/oracle -q
  - python scripts/run_demo.py
  - python scripts/t012_parity_report.py
  - python scripts/t012_perf.py
  - python scripts/t012_perf.py (T012_PROFILE=1, 仅作瓶颈定位；门禁数以无 profile 运行为准)
  - python /tmp/t012_fixture_hash.py (40 证券 fixture 确定性复跑，临时脚本未入仓)
EXIT_CODES:
  - pytest -q: 0
  - pytest tests/oracle -q: 0
  - run_demo.py: 0 (见 KNOWN_LIMITATIONS：仍是 T001 占位，无实际演示)
  - t012_parity_report.py: 0
  - t012_perf.py (无 profile): 1 (性能门禁 FAIL，脚本按设计返回 1)
  - t012_perf.py (T012_PROFILE=1): 1 (同上，profile 仅作瓶颈证据)
  - fixture hash check: 0
TEST_RESULTS:
  - 全量 pytest: 325 passed in 17.29s (exit 0)
  - Oracle 套件: 20 passed in 5.47s (exit 0)
  - 30 场景 Oracle parity: 30/30 PASS，最大绝对误差全部为 0.000e+00
    (tol 1e-12；逐日成员集合、日收益、财富、CAGR、gap、状态、覆盖率、
    missing 明细全部与 oracle_expected.json 逐字一致）
  - 性能门禁: FAIL — 500×10y 全分析 24.77s > 10s（详见下）
  - 确定性: PASS（500×10y 与 40 证券 fixture 各跑 3 次，哈希全同）
EVIDENCE_PATHS:
  - artifacts/test/pytest.log
  - artifacts/test/oracle.log
  - artifacts/test/parity_report.txt
  - artifacts/test/determinism_fixture.log
  - artifacts/test/run_demo.log
  - artifacts/performance/performance.log
  - artifacts/performance/performance_profiled.log
  - artifacts/performance/PERFORMANCE_REPORT.md
CHANGED_FILES:
  - scripts/t012_parity_report.py (新增)
  - scripts/t012_perf.py (新增)
  - artifacts/test/pytest.log (新增)
  - artifacts/test/oracle.log (新增)
  - artifacts/test/parity_report.txt (新增)
  - artifacts/test/determinism_fixture.log (新增)
  - artifacts/test/run_demo.log (新增)
  - artifacts/performance/performance.log (新增)
  - artifacts/performance/performance_profiled.log (新增)
  - artifacts/performance/PERFORMANCE_REPORT.md (新增)
  - 00_control/TASK_HANDOFF_T012.md (新增)
SHA256:
  - artifacts/test/pytest.log: 8fc32dd1dada7dd4461537e1869bcfaa2d371562c1d0f1e7046f02ee7323c2bb
  - artifacts/test/oracle.log: fd679949b95ac7d383869f0283381935fa74e71abaa25985bb6005e0f3cd51c0
  - artifacts/test/parity_report.txt: e944cf2798d60d269edc2e4672e3456ccfdd79448d891a13614d9aa90ed31bdc
  - artifacts/test/determinism_fixture.log: 191ef0492712c1f54b7ce8f7b68d1c6c047431e739a5112778c7ac37b02cde9b
  - artifacts/test/run_demo.log: 8777b406f954350b9ecfd7715edda5e7e1a6c2820f12ffa23d85a6ae8975ef8f
  - artifacts/performance/performance.log: c2528f918b5bd3a6f241ca7c4e98afff21e7a36580900542592e57fbd13c7611
  - artifacts/performance/performance_profiled.log: ba5bdb245027e4333fa09302ed168c78786914edf45ee9efafffc6b654927665
  - artifacts/performance/PERFORMANCE_REPORT.md: 6b74887c5596a741f29d7a440713b60b9f1ce899fd5f8a6b887adeaf0b62d20e
  - scripts/t012_perf.py: 426f2eae5ba4af93cce3fc606711bad7281dbc51902ae30429ff826e4a042895
  - scripts/t012_parity_report.py: fc1cbd863baa990163d9d5604c1f6f4a4d9e86da1a189140be41d10a21abe79d
KNOWN_LIMITATIONS:
  - 性能门禁 FAIL（见下），属性能问题、非正确性问题；未修改 core，未放宽 Oracle。
  - scripts/run_demo.py 仍是 T001 占位（只打印 "demo not implemented yet"，
    exit 0）：验收命令通过但无实际演示内容。真实演示路径是 app.py
    （T011 已用 AppTest E2E 验证）。实现 run_demo.py 属功能变更，不在本
    任务允许范围内，需另开任务卡；不是 T012 的通过/失败项。
  - 性能数据集由脚本在临时目录生成（seed 20261211，可复现），未入仓；
    生成耗时 2.55s 不计入门禁总时间。
  - cProfile 会放大耗时（profile 运行总计 51.75s vs 无 profile 24.77s），
    故 profile 日志只用于瓶颈排序，门禁数以无 profile 运行为准。
ROLLBACK_COMMIT: 4da92a65cf5a1e59551e100450bfd0333401a116
STATUS: FAIL (性能门禁未达标；回归、parity、确定性全部通过)
```

## 30 场景 Oracle parity 列表（逐场景，tol 1e-12，max_abs_err 全部 0.0）

| 场景 | 缺失策略 | 状态 | complete | 天数 | verdict |
|---|---|---|---|---|---:|---|
| S01 | strict | INCOMPLETE | False | 523 | PASS |
| S02 | strict | INCOMPLETE | False | 130 | PASS |
| S03 | strict | INCOMPLETE | False | 133 | PASS |
| S04 | strict | INCOMPLETE | False | 130 | PASS |
| S05 | strict | INCOMPLETE | False | 131 | PASS |
| S06 | strict | READY | True | 131 | PASS |
| S07 | strict | READY | True | 44 | PASS |
| S08 | strict | READY | True | 74 | PASS |
| S09 | strict | INCOMPLETE | False | 53 | PASS |
| S10 | strict | INCOMPLETE | False | 174 | PASS |
| S11 | strict | INCOMPLETE | False | 153 | PASS |
| S12 | strict | INCOMPLETE | False | 198 | PASS |
| S13 | strict | READY | True | 1 | PASS |
| S14 | strict | READY | True | 1 | PASS |
| S15 | strict | READY | True | 1 | PASS |
| S16 | strict | INCOMPLETE | False | 131 | PASS |
| S17 | strict | READY | True | 89 | PASS |
| S18 | strict | READY | True | 107 | PASS |
| S19 | strict | READY | True | 67 | PASS |
| S20 | strict | INCOMPLETE | False | 130 | PASS |
| S21 | strict | INCOMPLETE | False | 89 | PASS |
| S22 | strict | INCOMPLETE | False | 262 | PASS |
| S23 | strict | READY | True | 261 | PASS |
| S24 | strict | READY | True | 44 | PASS |
| S25 | strict | INCOMPLETE | False | 134 | PASS |
| S26 | strict | INCOMPLETE | False | 239 | PASS |
| S27 | strict | READY | True | 31 | PASS |
| S28 | strict | READY | True | 66 | PASS |
| S29 | exclude_missing | PARTIAL_COVERAGE | False | 523 | PASS |
| S30 | exclude_missing | READY | True | 44 | PASS |

合计：**30/30 PASS**。READY 14 个、INCOMPLETE 15 个、PARTIAL_COVERAGE 1 个。
INCOMPLETE 是严格模式下存在缺失收益的预期状态（与 Oracle 期望的
`complete: false` 一致），不是失败。完整逐行输出见
`artifacts/test/parity_report.txt`。

## 性能实测（500 证券 × 10 年，VM 实测）

- 硬件：Linux 7.0.0-56-generic x86_64，AMD EPYC 9D25，4 vCPU，
  MemTotal 7.8 GiB，Python 3.12.3，主仓库 `.venv`。
- 数据集：固定种子 20261211 程序合成（无真实行情）；2608 个交易日
  （2016-01-04→2026-01-01 周一至周五），1,304,000 行收益，
  737 行成员事件（ADD/REMOVE/REENTRY/DELIST 均合法）；
  membership SHA-256 前 16 位 `82fe78cc7ab44e9b…`，
  returns `f6b6e148c642189a…`。
- 窗口 `[2016-01-04, 2026-01-01)`，快照日 `2025-06-02`，strict 模式。
- 分段耗时（无 profile）：导入 `load_inputs` **18.12s**；
  全分析 `run_analysis` **6.38s**；导出 `export_bytes` **0.27s**；
  **合计 24.77s，门槛 ≤10s → FAIL（2.5 倍）**。峰值 RSS 1639 MiB。
- 分析结果本身正确：状态 READY，2608 天，静态 CAGR 0.109748，
  历史 CAGR 0.107460，CAGR gap +0.2288pp。
- 瓶颈（`performance_profiled.log`，仅排序用）：① 导入占 73%，
  1,304,738 行逐行过 Pydantic `model_validate`（profile 内累计
  16.6s）+ Python 层 `_parse_iso_date`（累计 9.3s）；
  ② 分析中 `universe_at` 被调 3021 次、每次重建区间索引
  `_index_intervals`（profile 内累计 6.9s），`_normalise_returns`
  对 1.3M 面板值逐个再校验（累计 6.7s）；③ 导出可忽略（0.27s）。
- 修复方向（需新任务卡，本任务只测不修）：批量/向量化 CSV 导入、
  每次分析只建一次成员区间索引、避免 `_normalise_returns` 重复
  逐值校验；修复后须用同一脚本重跑本门禁验证 ≤10s。

## 确定性哈希（3 次运行）

- 500×10y 数据集，`run_analysis` + `report_hash` 3 次：
  `ca700f35e2d69ea09f63f1155496355b0cedf376e5142abbd17b64b582db1e8d`
  （3 次全同；与 profile 运行跨进程亦相同）— **PASS**。
- 40 证券 fixture（场景 S06），3 次：
  `c1f7c622f0e740631fe6e265cb60bb59d8f942b902ea481df8d733bf6cac77d6`
  （3 次全同）— **PASS**。注：该 fixture 报告状态为
  `DELISTING_RETURN_NOT_VERIFIED`（manifest 未声明退市收益完整），
  而比较本身为 READY；这是按 SPEC §9.3 的诚实状态，非失败。

## 结论

回归与正确性门禁全部通过（325 测试、20 Oracle 测试、30/30 parity
误差 0.0、确定性 PASS），唯一失败项是性能门禁 24.77s > 10s，
且已定位到导入逐行 Pydantic 校验与每次调用重建区间索引两个瓶颈。
正确性失败为零，故无需业务修复卡；需另开性能修复任务卡，修复后
重跑 `scripts/t012_perf.py` 复验。
