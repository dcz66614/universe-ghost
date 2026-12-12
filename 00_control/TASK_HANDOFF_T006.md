# P046-T006 任务交接 — 静态池与历史池收益引擎

```text
TASK_ID: P046-T006
PROJECT_ID: P046
BASE_COMMIT: 2cf8a61
GOAL: 实现静态池与历史池收益引擎（PROJECT_BOOK 1.0.0 §7.2/§7.3/§7.4）：
  等权日调仓收益、strict/exclude_missing 缺失处理、覆盖率、累计/CAGR、
  静态 vs 历史对照，并与独立 Oracle 的 30 场景期望值逐日逐池比对（1e-12）。
INPUTS:
  - 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md（SPEC 1.0.0）§7.2/§7.3/§7.4/§8.1
  - 实施计划 ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §4.2/§4.4/§4.5、§7 P046-T006
  - 主仓库 base commit 2cf8a61（T001–T005 已合入）
  - 可读参考（只读）：core/membership.py、domain/models.py、tests/oracle/ug_oracle.py
    （仅作语义对照，未复制其代码）
ALLOWED_PATHS:
  - src/universe_ghost/core/portfolio.py（新建）
  - tests/unit/test_portfolio_returns.py（新建）
  - tests/oracle/test_portfolio_parity.py（仅补生产比对部分）
FORBIDDEN_PATHS:
  - core/membership.py、core/validation.py、tests/oracle/ug_oracle.py、
    tests/fixtures/oracle_expected.json、domain/、synthetic/、ui/、io/、
    requirements.lock、pyproject.toml、.streamlit/config.toml、产品契约
  - 以上文件均未改动（git status / diff 已核）。
OUTPUT_PATHS:
  - src/universe_ghost/core/portfolio.py
  - tests/unit/test_portfolio_returns.py
  - tests/oracle/test_portfolio_parity.py
  - 00_control/TASK_HANDOFF_T006.md（本文件）
COMMANDS_RUN:
  - cd ~/workspace/p046-establishment-t006 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit/test_portfolio_returns.py -q
  - cd ~/workspace/p046-establishment-t006 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/oracle/test_portfolio_parity.py -q
  - cd ~/workspace/p046-establishment-t006 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
  - 回归：PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/ -q
    （PYTHONHASHSEED=1 与 PYTHONHASHSEED=42 各跑一次，核确定性）
EXIT_CODES:
  - test_portfolio_returns.py: 0（26 passed）
  - test_portfolio_parity.py: 0（7 passed）
  - compileall src: 0
  - 全量 tests/: 0（147 passed，两种 hash seed 下一致）
TEST_RESULTS:
  - 单元测试 tests/unit/test_portfolio_returns.py：26/26 通过。
    三日手算样例（§8.1）实测：历史池累计 -5.50%（财富 0.945）、
    静态池累计 +15.7625%（财富 1.157625）、差 21.2625pp，误差 ≤1e-12；
    CAGR 用相对误差 1e-12 核对（指数 252/3=84 会把 1-ulp 财富误差放大到
    ~1e-9 绝对值，见 tests/oracle/test_oracle.py 同款注释）。
    覆盖：strict → INCOMPLETE、exclude_missing → PARTIAL_COVERAGE、
    每日/平均覆盖率、缺失明细、缺失不当零（+10% 而非填零后的 +5%）、
    -1.0 归零（财富 0、累计 -1.0、后续日不复活）、snapshot_date 在窗口外
    报错（窗前、等于 end、窗后三种）、空成员日（当日收益/财富 None，
    财富从前一日续算，strict 下 INCOMPLETE）、单边未定义日的 joint-day
    规则、空窗口、非法 policy/收益值/输入形状。
  - 生产比对 tests/oracle/test_portfolio_parity.py：
    test_production_portfolio_parity：30/30 场景一致，一致率 100%，
    共比对 4094 个每日行（逐日逐池：日收益、财富、成员集合、
    eligible/missing 计数与明细），以及每场景的 status、complete、
    static_members、n_trading_days、window_dates、双池财富/累计收益/
    CAGR、cagr_gap_pp、cumulative_return_gap_pp、wealth_ratio_minus_one、
    mean_coverage、missing_detail、waterfall_status 一致性，
    全部在绝对误差 ≤1e-12 内，零差异。
  - 全量回归 tests/：147/147 通过。
EVIDENCE_PATHS:
  - 工作区 worktree：~/workspace/p046-establishment-t006
  - 分支：p046-t006；commit：55b7e54
  - 本 handoff：~/workspace/p046-establishment-t006/00_control/TASK_HANDOFF_T006.md
    （副本：~/workspace/p046-establishment/00_control/TASK_HANDOFF_T006.md）
CHANGED_FILES:
  - src/universe_ghost/core/portfolio.py（新建，709 行）
  - tests/unit/test_portfolio_returns.py（新建，26 个测试）
  - tests/oracle/test_portfolio_parity.py（修改：+331/-16 行；只动了模块
    docstring、新增生产 import、AST 导入守卫的文件清单，及文末新增的
    生产比对部分；Oracle 自检逻辑——double-computation cross-check、
    waterfall identity、input-hash 检查——一行未改）
SHA256:
  - src/universe_ghost/core/portfolio.py: fb56b779bf910b99b1780f0cfd45a022b759dc9527f5b4eafdff17e2b1b2d6cf
  - tests/unit/test_portfolio_returns.py: f777bcd1c9d28d2fb5bd5f78ac7decf45b47f2917c1de936ed7a07f2588ad3ea
  - tests/oracle/test_portfolio_parity.py: 7ee662ab30fba5440ea38d0c911ef1d699e7138df2bc4e4ef6d078f580ab4efc
KNOWN_LIMITATIONS:
  1. 年度/总对数财富差（annual/total log-wealth gap）未在本任务比对：
     它们是 T007 waterfall.py 的输出，该模块尚不存在；比对测试只核对了
     waterfall_status 一致性（ZERO_WEALTH 当且仅当生产 comparison 报
     zero_wealth）。T007 应在其单元测试里补 annual/total log-gap 与
     Oracle 的逐场景比对。
  2. test_no_production_module_is_imported_by_oracle_tests 的检查清单
     从三文件缩为两文件（test_oracle.py、ug_oracle.py），因为
     test_portfolio_parity.py 按 T005 留下的 TODO 本就应 import 生产模块
     做比对；Oracle 本身（ug_oracle.py）与 Oracle 自检（test_oracle.py）
     仍被该测试守卫为零生产 import。另新增
     test_production_parity_does_not_use_oracle_code（AST 级），守卫生产
     比对函数不引用任何 Oracle 代码（expected 值只读 oracle_expected.json）。
  3. compare_static_vs_pit 的 joint-day 规则：只有双池当日都有定义收益
     的日子才进入对照财富复利；单边未定义日双池财富均不推进。30 场景里
     不存在这类日子（4094 窗口日实测 0 空成员日、0 单边未定义日），故该
     规则未在场景比对中被触发，只由单元测试覆盖。
  4. calculate_portfolio_returns 接受两种 returns 形状：
     {(date, symbol): float} 与 {date: {symbol: float}}；日期接受 date
     或严格 ISO 字符串。成员按排序后顺序求和，保证跨进程确定性
     （PYTHONHASHSEED=1/42 全量测试均通过）。
  5. 空窗口（universe 为空）返回 READY、全部指标 None、mean_coverage 1.0，
     与 Oracle 的 n_days==0 分支一致；analyse_static_vs_pit 要求
     snapshot 在 [start, end) 内，故空窗口无法经由该入口进入。
ROLLBACK_COMMIT: 2cf8a61
STATUS: PASS
```

## 实现说明（供协调员 / T007 参考）

- `calculate_portfolio_returns(universe_by_date, returns, policy)`：
  单池等权日调仓序列。窗口 = `universe_by_date` 的排序键集；无 eligible
  成员的日收益/财富为 `None`、财富不变、不计入 `n_trading_days`，且该日
  使状态为非 READY（与 Oracle 的空 eligible 分支一致）；缺失永不填零。
- `compare_static_vs_pit(static_series, pit_series)`：双池必须同 policy，
  否则 `ValueError`。joint 日表只保留双池均有定义收益的日子；对照财富/
  累计/CAGR（252/N，N 为 joint 定义日数）只在这些日子上复利；附
  `cagr_gap_pp`、`cumulative_return_gap_pp`、`wealth_ratio_minus_one`
  （零财富或未定义时为 `None`）。
- `analyse_static_vs_pit(intervals, returns, start, end, snapshot, policy)`：
  场景级入口：snapshot 必须在 `[start, end)` 内（否则 `ValueError`）；
  日期序列取收益面板自身在窗口内的日期（§6.4，不推断日历）；静态池
  `U(snapshot)` 全窗口同一名单，历史池逐日 `U(t)`（经生产 `universe_at`）。
- `PortfolioSeries` / `ComparisonResult` 均含 `status`（READY /
  INCOMPLETE / PARTIAL_COVERAGE）、`complete`、`mean_coverage`、
  `missing_detail`（comparison 的明细带 `pool` 标记，pit 在先，与 Oracle
  顺序一致）、`zero_wealth`。§7.5 的年度对数差分解不在本模块，属 T007。
```
