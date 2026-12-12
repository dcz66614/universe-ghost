# P046-T007 任务交接 — 指标与年度瀑布数据

```text
TASK_ID: P046-T007
PROJECT_ID: P046
BASE_COMMIT: 7477813
GOAL: 实现指标与年度瀑布数据（PROJECT_BOOK 1.0.0 §7.4/§7.5）：
  累计收益、CAGR（252/N）、ΔCAGR（百分点）、年度对数财富差贡献 D_y、
  总对数财富差 D、相对终值财富差 e^D-1，并与独立 Oracle 的 30 场景
  期望值逐场景比对（1e-12），补齐 T006 留下的年度/总 log-gap 待办。
INPUTS:
  - 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md（SPEC 1.0.0）§7.4/§7.5/§8.1
  - 实施计划 ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §4.2/§4.5、§7 P046-T007
  - 主仓库 base commit 7477813（T001–T006 已合入）
  - 可读参考（只读）：core/portfolio.py 的 PortfolioSeries/ComparisonResult 结构、
    tests/fixtures/oracle_expected.json 的期望值格式（只读 JSON，未改动）
ALLOWED_PATHS:
  - src/universe_ghost/core/metrics.py（新建）
  - src/universe_ghost/core/waterfall.py（新建）
  - tests/unit/test_metrics.py（新建）
  - tests/unit/test_waterfall.py（新建）
  - tests/oracle/test_metrics_parity.py（新建）
FORBIDDEN_PATHS:
  - core/portfolio.py、core/membership.py、core/validation.py、
    tests/oracle/ug_oracle.py、tests/fixtures/oracle_expected.json、
    tests/oracle/test_portfolio_parity.py、domain/、synthetic/、ui/、io/、
    requirements.lock、pyproject.toml、.streamlit/config.toml、产品契约
  - 以上文件均未改动（git status 仅 5 个新建文件，diff 为空，已核）。
OUTPUT_PATHS:
  - src/universe_ghost/core/metrics.py
  - src/universe_ghost/core/waterfall.py
  - tests/unit/test_metrics.py
  - tests/unit/test_waterfall.py
  - tests/oracle/test_metrics_parity.py
  - 00_control/TASK_HANDOFF_T007.md（本文件）
COMMANDS_RUN:
  - cd ~/workspace/p046-establishment-t007 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit/test_metrics.py -q
  - cd ~/workspace/p046-establishment-t007 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit/test_waterfall.py -q
  - cd ~/workspace/p046-establishment-t007 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/oracle -q
  - cd ~/workspace/p046-establishment-t007 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
  - 回归：cd ~/workspace/p046-establishment-t007 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q
EXIT_CODES:
  - test_metrics.py: 0（15 passed）
  - test_waterfall.py: 0（14 passed）
  - tests/oracle: 0（20 passed，含新增 test_metrics_parity.py 2 个测试）
  - compileall src: 0
  - 全量 pytest: 0（178 passed）
TEST_RESULTS:
  - 单元测试 tests/unit/test_metrics.py：15/15 通过。
    三日手算样例（§8.1）实测：历史池财富 0.945、累计 -5.50%、
    CAGR -0.9913648096621377；静态池财富 1.157625、累计 +15.7625%、
    CAGR 218625.78363221884；ΔCAGR 21862677.49970285 个百分点，
    累计收益差 21.2625pp、财富比 -1 为 0.225。财富/累计用绝对误差
    ≤1e-12 核对；CAGR 用相对误差 1e-12 核对（指数 252/3=84 会把
    1-ulp 财富误差放大到绝对值 ~1e-9 量级，同 T006 的处理）。
    覆盖：252 年化假设、单日（N=1，CAGR=W^252-1）、空序列
    （全部指标 None、gap 全 None）、-1.0 归零（财富 0、累计 -1.0、
    CAGR -1.0，财富比 None 但 CAGR gap 仍有定义）、相同序列零 gap、
    252 日 +1%（CAGR==累计收益）、非法输入（非 Series/非 Metrics
    均 ValueError）。
  - 单元测试 tests/unit/test_waterfall.py：14/14 通过。
    三日手算样例实测：D_2020 = D = 0.20294084399669038
    （= ln(1.05)-ln(0.90) + ln(1.05)-ln(1) + 0），
    e^D-1 = 0.225 = W_static/W_PIT-1；加总恒等式
    ΣD_y = D = ln(W_static/W_PIT) 成立；并验证瀑布值不是 CAGR
    百分点 gap（两者数值不同，不得混标）。
    覆盖：双年贡献（2020 +ln1.10、2021 -ln1.10，总 D=0、财富比 0）、
    相同序列零瀑布、ZERO_WEALTH（PIT 与静态池各一例：状态
    ZERO_WEALTH、归零日期正确、annual 为空、total 与财富比均为
    None、累计收益结果仍有定义；两次 -1.0 日报首个日期）、
    单边未定义日的 joint-day 规则（该日无 log 贡献、不计 N）、
    空序列（OK、N=0、total/财富比 None）、单日瀑布、非法输入。
  - Oracle 比对 tests/oracle/test_metrics_parity.py：
    test_production_metrics_waterfall_parity：30/30 场景一致，
    一致率 100%。每场景比对：§7.4 joint 指标（双池财富、累计收益、
    CAGR、cagr_gap_pp、cumulative_return_gap_pp、wealth_ratio_minus_one、
    n_trading_days）与 §7.5 瀑布（annual D_y、total D、e^D-1 财富比、
    waterfall_status、n_trading_days），全部在绝对误差 ≤1e-12 内，
    零差异；每场景另核加总恒等式 ΣD_y=D=ln(W_static/W_PIT)。
    test_metrics_parity_does_not_use_oracle_code（AST 级）：比对函数
    不引用任何 Oracle 代码，期望值只读 oracle_expected.json。
  - 全量回归 pytest：178/178 通过（T006 基线 149 + 本任务新增 29）。
EVIDENCE_PATHS:
  - 工作区 worktree：~/workspace/p046-establishment-t007
  - 分支：p046-t007-metrics；commit：6db63ec
    （实现与测试提交；本 handoff 为后续单独提交）
  - 本 handoff：~/workspace/p046-establishment-t007/00_control/TASK_HANDOFF_T007.md
    （副本：~/workspace/p046-establishment/00_control/TASK_HANDOFF_T007.md）
CHANGED_FILES:
  - src/universe_ghost/core/metrics.py（新建，272 行）
  - src/universe_ghost/core/waterfall.py（新建，236 行）
  - tests/unit/test_metrics.py（新建，353 行，15 个测试）
  - tests/unit/test_waterfall.py（新建，367 行，14 个测试）
  - tests/oracle/test_metrics_parity.py（新建，345 行，2 个测试）
SHA256:
  - src/universe_ghost/core/metrics.py: 33f4e447e40e448ef4d4001f975c7aaabbccf8c42440b3f186e6a6a01d913bc0
  - src/universe_ghost/core/waterfall.py: a0ec54c0276678af0f9dac11c519ea9a6c21784a56cb6ac1e68f720888c9e976
  - tests/unit/test_metrics.py: 130236539175671fbdc8912422dad6938bc2bd0a89af92e5152f5ad3cbee4704
  - tests/unit/test_waterfall.py: 469689c02166a1ce39a0e1f6b1f88aaa66534cda582940f2ae22947a04dcf7fb
  - tests/oracle/test_metrics_parity.py: ba868270000beef4bb723cd42e2b7c75e75db8f33354c1a4fea2a12e677cec5b
KNOWN_LIMITATIONS:
  1. 30 场景中没有 ZERO_WEALTH 场景（期望文件 waterfall_status 全为 OK，
     与 T005 README 一致：面板最小收益约 -5.5%，池均值永不到 -100%）；
     故场景比对未触发 ZERO_WEALTH 分支，该分支只由单元测试的手算
     -1.0 案例覆盖；比对测试内含 ZERO_WEALTH 期望分支（total/annual/
     财富比为 None 且须报归零日期），有朝一日场景出现该状态即生效。
  2. joint vs per-pool 指标口径：calculate_metrics(series) 是单池
     自身定义日上的指标；对照报告必须用 metrics_from_comparison /
     compare_metrics_from_comparison 的 joint 口径（双池共有的定义日，
     与 compare_static_vs_pit 的复利口径一致）。30 场景里两者数值
     相等（实测 0/30 场景存在单边未定义日），分歧只由单元测试的
     手算单边案例覆盖；T008 报告导出须用 joint 口径。
  3. 瀑布的 wealth_ratio_minus_one 按规格定义为 e^D-1，与
     W_static/W_PIT-1 在数学上相等、浮点上相差约 1e-16 量级；
     比对测试同时核对 metrics 的直接比值（W_s/W_p-1）与瀑布的
     e^D-1，两者均在 1e-12 内与期望值一致。
  4. 未提供任何“百分点瀑布”：规格未定义该量，模块与测试均不含它；
     界面（T010）须把 D_y 标注为对数财富差贡献，不得标为 CAGR 百分点。
ROLLBACK_COMMIT: 7477813
STATUS: PASS
```

## 实现说明（供协调员 / T008 / T010 参考）

- `calculate_metrics(series) -> Metrics`：单池 §7.4 指标。`Metrics`
  字段：`wealth`、`cumulative_return`（W-1）、`cagr`（W^(252/N)-1）、
  `n_trading_days`（有效定义日数）、`annualisation_days`（=252）。
  无定义日时三项均为 `None`；财富 0 时累计 -1.0、CAGR -1.0。
  只读 `PortfolioSeries` 的财富与 N，不重新计算日收益。
- `compare_metrics(static, pit) -> MetricsComparison`：两 `Metrics`
  的静态减历史 gap：`cagr_gap_pp`、`cumulative_return_gap_pp`
  （百分点）、`wealth_ratio_minus_one`（W_s/W_p-1，任一财富未定义
  或为零时为 `None`）。
- `metrics_from_comparison(comparison) -> (Metrics, Metrics)` 与
  `compare_metrics_from_comparison(comparison) -> MetricsComparison`：
  对照的 joint 口径指标（joint 财富与 joint N），报告导出（T008）
  必须用这两个，不要用 per-pool 的 `calculate_metrics`。
- `calculate_log_wealth_waterfall(static_series, pit_series) ->
  WaterfallResult`：§7.5 瀑布。也可传单个 `ComparisonResult`
  （`waterfall_from_comparison` 同义）。`WaterfallResult` 字段：
  `status`（`"OK"` / `"ZERO_WEALTH"`）、`annual_log_wealth_gap`
 （`{int 年份: D_y}`，ZERO_WEALTH 时为空）、`total_log_wealth_gap`
  （D，ZERO_WEALTH 或无 joint 日时为 `None`）、
  `wealth_ratio_minus_one`（e^D-1，同上为 `None`）、
  `zero_wealth_date`（首个 joint -100% 日，否则 `None`）、
  `n_trading_days`（joint 定义日数）；另有 `annual_contributions`
  属性（按年排序的 `(year, D_y)` 元组，供图表/表格使用）。
  只按 joint 日求和：单边未定义日无贡献、不计 N；任一池在 joint
  日出现 -1.0 即进入 ZERO_WEALTH，不输出任何有限对数差。
- T006 留下的待办（年度/总 log-gap 逐场景比对）已由
  `tests/oracle/test_metrics_parity.py` 补齐，30/30 一致。
