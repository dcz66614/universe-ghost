# P046-T010 任务交接 — 财富曲线与收益瀑布 UI

```text
TASK_ID: P046-T010
PROJECT_ID: P046
BASE_COMMIT: b211514
GOAL: 实现财富曲线与收益瀑布 UI（PROJECT_BOOK 1.0.0 §7.4/§7.5、
  §9.2 页面区域第 3、4、7 项、§9.3 状态表达；IMPLEMENTATION_PLAN
  §7 P046-T010）：静态池/历史池累计财富曲线（两条曲线，悬停显示
  日期、成员数、日收益、累计财富，绝对/归一化起点切换）、核心
  指标区（静态池 CAGR、历史池 CAGR、CAGR 差百分点、静态/历史
  终值财富比、数据覆盖率与分析状态）、年度差异瀑布图（每年一个
  D_y 对数财富差贡献，末端显示总 D 与相对财富差，图下注明不是
  CAGR 百分点分解）。图表数字与导出报告一致（数据源只取
  core/metrics.py 与 core/waterfall.py 的输出，UI 不重新计算）。
INPUTS:
  - 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md（SPEC 1.0.0）
    §7.4（累计收益、CAGR、ΔCAGR）、§7.5（D_y、D、e^D-1、
    ZERO_WEALTH）、§9.2 页面区域第 3、4、7 项、§9.3 状态表达
  - 实施计划 ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §7 P046-T010、§12
  - 主仓库 base commit b211514（T001–T009 + FIX-T008-T009-01 已合入）
  - 可读参考（只读）：core/metrics.py（calculate_metrics、ΔCAGR、
    metrics_from_comparison）、core/waterfall.py
    （calculate_log_wealth_waterfall：D_y、D、e^D-1、ZERO_WEALTH）、
    core/portfolio.py（PortfolioSeries/ComparisonResult）、
    ui/charts.py 与 ui/components.py 的 T009 成员视图部分（风格参照）
ALLOWED_PATHS:
  - src/universe_ghost/ui/charts.py（仅追加财富曲线/瀑布图函数）
  - src/universe_ghost/ui/components.py（仅追加指标组件）
  - tests/integration/test_return_charts.py（新建）
  - 00_control/TASK_HANDOFF_T010.md（本文件）
FORBIDDEN_PATHS:
  - ui/ 成员视图函数、core/（任何文件）、tests/oracle/、domain/、
    synthetic/、io/、requirements.lock、pyproject.toml、
    .streamlit/config.toml、产品契约
  - 以上文件均未改动（git diff 仅上述两文件，709 行纯新增、0 行
    删除；T009 时间轴函数与进出表函数逐行未动，已核）。
OUTPUT_PATHS:
  - src/universe_ghost/ui/charts.py（追加 T010 部分）
  - src/universe_ghost/ui/components.py（追加 T010 部分）
  - tests/integration/test_return_charts.py（新建）
  - 00_control/TASK_HANDOFF_T010.md（本文件）
COMMANDS_RUN:
  - cd ~/workspace/p046-establishment-t010 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/integration/test_return_charts.py -q
  - cd ~/workspace/p046-establishment-t010 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
  - 回归：cd ~/workspace/p046-establishment-t010 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q
EXIT_CODES:
  - test_return_charts.py: 0（22 passed）
  - compileall src: 0
  - 全量 pytest: 0（305 passed）
TEST_RESULTS:
  - 集成测试 tests/integration/test_return_charts.py：22/22 通过，
    不启动浏览器，只测图表数据（fig.data / fig.layout）与组件逻辑。
    财富曲线：三日手算样例（PROJECT_BOOK §8.1）两条 trace 名称为
    "static pool wealth"/"pit pool wealth"，3 个联合日逐点等于比较
    的联合财富（静态 1.05/1.1025/1.157625，历史 0.90/0.90/0.945），
    终值等于 core 终值财富；悬停含日期、成员数、日收益、累计财富
    （2020-01-01 静态成员 2、日收益 +5%、财富 1.05；历史成员 2、
    日收益 -10%、财富 0.90；2020-01-02 历史成员 3）；归一化模式
    两条曲线首点均为 1.0 且等于绝对财富除以首日财富，标题含
    normalised；终值与 metrics_from_comparison 的 wealth 一致；
    错误 mode/非 ComparisonResult 输入报 ValueError。
    瀑布图：两年合成比较 D_2020 = +10*ln(1.01)、D_2021 =
    -10*ln(1.01)、总 D = 0，年度条与总条与 core 结果一致；40 证券
    fixture（523 个联合日）图表级加总恒等式成立：年度条之和 =
    总条 = core 总 D = -0.041329475093288943（误差 < 1e-12），
    标注的相对终值财富差与 core 的 e^D-1 = -0.0404870577534856
    一致；每条 D_y 的 label 均为“对数财富差贡献”，trace 名不含
    CAGR，y 轴标题为“对数财富差贡献 D_y”，图下含“不是 CAGR
    百分点分解”声明。
    ZERO_WEALTH：-100% 日（2020-01-02）时瀑布图无任何 bar trace，
    标注含 ZERO_WEALTH 与归零日期，waterfall total/wealth ratio
    均为 None；指标组件仍显示可定义的累计结果（两池财富 0、
    累计收益 -1.0、CAGR -1.0）与归零日期，财富比为 None；财富曲线
    仍绘出（2020-01-01 财富 1.10，2020-01-02 财富 0）。
    指标组件：三日样例的静态/历史 CAGR、CAGR 差百分点、终值财富
    比（1.157625/0.945-1）与 compare_metrics_from_comparison 逐项
    一致，年化假设 252，覆盖率 1.0；CAGR 差百分点不等于总 D*100
    （两者是不同指标）；状态着色：仅 READY 为绿色通过，
    INCOMPLETE/PARTIAL_COVERAGE/DELISTING_RETURN_NOT_VERIFIED/
    ZERO_WEALTH 均 is_pass=False 且非绿色；fixture 比较状态为
    INCOMPLETE（覆盖率 0.9626763457060676），不显示为通过，
    退市声明默认 DELISTING_RETURN_NOT_VERIFIED，声明为 True 时
    才清除；exclude_missing 缺失场景状态为 PARTIAL_COVERAGE、
    覆盖率 3/4，同样不显示为通过。
    模块边界：charts.py 与 components.py 源码中无
    calculate_portfolio_returns / calculate_log_wealth_waterfall，
    charts.py 中无 calculate_metrics；T010 图表段无 math.log/
    math.exp（不重算对数差）；UI 模块不 import
    universe_ghost.io（子进程 fresh interpreter 核实）；四张图
    的 JSON 中无 http:// 或 https://。
  - 全量回归 pytest：305/305 通过（T009 基线 283 + 本任务新增 22）。
EVIDENCE_PATHS:
  - 工作区 worktree：~/workspace/p046-establishment-t010
  - 分支：p046-t010-return-charts；commit：见下方 CHANGED_FILES 后
    的提交记录（实现与测试提交；本 handoff 为后续单独提交）
  - 本 handoff：~/workspace/p046-establishment-t010/00_control/TASK_HANDOFF_T010.md
    （副本：~/workspace/p046-establishment/00_control/TASK_HANDOFF_T010.md）
CHANGED_FILES:
  - src/universe_ghost/ui/charts.py（追加，T010 部分约 240 行）
  - src/universe_ghost/ui/components.py（追加，T010 部分约 300 行）
  - tests/integration/test_return_charts.py（新建，22 个测试）
SHA256:
  - src/universe_ghost/ui/charts.py: 3ff9f9f9c227c9499c0bc8f7053f2f7b0110249dfe802c1f5010cda4ae721740
  - src/universe_ghost/ui/components.py: c57379f75040f7e889193b7f99c8ebe42949152a77094c784fe5295246bc5329
  - tests/integration/test_return_charts.py: 221ceb9b1f5fb02ab15e4745cba65c55eed3c70cc5925c583e59b6bac3d61d3c
KNOWN_LIMITATIONS:
  1. 财富曲线只绘联合定义日（两池当日均有定义收益的日子）：非
     联合日不推进比较财富，与比较财富口径一致；单池独有定义日
     的财富变化不在曲线上，属口径定义而非缺失。
  2. 归一化模式以每池首个联合日财富为基数（两条曲线首点均为
     1.0）；起点是显示归一化，不是收益重算，任意两日之比不变。
  3. 瀑布图总条与年度条并列为普通 Bar trace（未用 Plotly
     Waterfall trace），以便测试直接从 fig.data 读回数值核对加总
     恒等式；视觉上总条以 x="总计 D" 单独一柱表示。
  4. Streamlit 渲染层（render_core_metrics / render_wealth_curve /
     render_log_wealth_waterfall）只在 Streamlit 运行时生效，
     集成测试不启动浏览器、不覆盖该交互路径，只覆盖其下层纯函数
     （build_core_metrics / 图表数据 / 状态着色）；T011 集成时需
     在真实 Streamlit 会话中验证渲染与切换。
  5. build_core_metrics 的退市状态取自调用方传入的 manifest 声明
     delisting_returns_included（True 才清除
     DELISTING_RETURN_NOT_VERIFIED）；UI 本身不读取 manifest，
     声明的真实性由 T008/T011 的导入层负责。
ROLLBACK_COMMIT: b211514
STATUS: PASS
```

## 实现说明（供协调员 / T011 参考）

- `ui/charts.py`（T010 追加，T009 时间轴代码未动）：
  `wealth_curve_data(comparison) -> list[dict]`：每联合日一行
  `{date, static_wealth, pit_wealth, static_daily_return,
  pit_daily_return, static_members, pit_members}`；财富取自比较
  的联合财富，末行即 `comparison.static_wealth /
  pit_wealth`；无联合定义日时报 `ValueError`。
  `build_wealth_curve_figure(comparison, mode="absolute" |
  "normalized", title=None) -> Figure`：两条 Scatter trace，
  名为 `"static pool wealth"` / `"pit pool wealth"`；悬停含日期、
  该池成员数、日收益、累计财富；归一化模式每池除以首个联合日
  财富（首点 1.0）。
  `waterfall_chart_data(waterfall) -> dict`：`{status,
  contributions: [{year, log_wealth_gap, label: "对数财富差贡献"}],
  total_log_wealth_gap, wealth_ratio_minus_one, zero_wealth_date,
  disclaimer}`；ZERO_WEALTH 时 contributions 为空、total 与
  ratio 为 None。
  `build_log_wealth_waterfall_figure(waterfall, title=None) ->
  Figure`：OK 时一条名为 `"年度对数财富差贡献 D_y"` 的 Bar
  trace（每年一柱）加一条名为 `"总对数财富差 D"` 的 Bar trace
  （x="总计 D" 的单柱），图下 annotation 写总 D、相对终值财富差
  与“不是 CAGR 百分点分解”声明；ZERO_WEALTH 时无 bar trace，
  仅 annotation 说明状态与归零日期。
  常量：`WEALTH_CURVE_MODES = ("absolute", "normalized")`、
  `WATERFALL_DISCLAIMER`。
- `ui/components.py`（T010 追加，T009 进出表代码未动）：
  `STATUS_STYLES`：仅 READY 为 `{colour: "green", is_pass: True}`，
  其余四种状态均为非绿色、非通过。
  `metrics_status_style(status) -> dict`：返回
  `{status, colour, is_pass, label}`；未知状态报 `ValueError`。
  `build_core_metrics(comparison, waterfall=None,
  delisting_returns_included="unknown") -> dict`：静态/历史
  CAGR、CAGR 差百分点、终值财富、累计收益、终值财富比、覆盖率、
  交易日数、年化假设 252、分析状态与状态样式、退市状态与样式、
  瀑布状态、总 D、zero_wealth 与归零日期；数值取自
  `metrics_from_comparison` /
  `compare_metrics_from_comparison`（联合日口径，与导出报告一致）。
  渲染层（仅 Streamlit 运行时调用）：`render_core_metrics`
  （6 个 st.metric + 252 假设说明 + 非 READY 警告 +
  DELISTING_RETURN_NOT_VERIFIED 警告 + ZERO_WEALTH 警告）、
  `render_wealth_curve`（absolute/normalized 单选切换）、
  `render_log_wealth_waterfall`（图 + 图下说明）。
  常量：`WATERFALL_NOTE`。
- T011 接线提示：`render_core_metrics(comparison, waterfall,
  delisting_returns_included=<manifest 声明>)`；
  `render_wealth_curve(comparison)`；
  `render_log_wealth_waterfall(waterfall)`；瀑布图与指标区的
  D_y 标签已固定为“对数财富差贡献”，接线时不要改文案。
