# P046-T009 任务交接 — 成员时间轴与进出表 UI

```text
TASK_ID: P046-T009
PROJECT_ID: P046
BASE_COMMIT: c40a201
GOAL: 实现成员时间轴与成分股进出表 UI（PROJECT_BOOK 1.0.0 §9.2 页面区域
  第 5、6 项，§9.3 状态表达；IMPLEMENTATION_PLAN §7 P046-T009）：
  每证券一行、成员区间为横向时间条的 Plotly 时间轴（ADD/REENTRY/
  REMOVE/DELIST 不同标记，边界日正确，点击证券过滤事件表），以及
  成分股进出表（日期、证券、事件类型、前后成员数、来源行号，支持
  按日期、证券、事件类型过滤）。时间轴与 CSV 区间逐项一致。
INPUTS:
  - 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md（SPEC 1.0.0）
    §9.2 页面区域第 5、6 项、§9.3 状态表达、§6.1 事件语义、§7.1 半开区间
  - 实施计划 ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §7 P046-T009、§12
  - 主仓库 base commit c40a201（T001–T007 已合入）
  - 可读参考（只读）：core/membership.py 的 build_membership_timeline
    （MembershipChange：日期、证券、事件类型、前后成员数、来源行号）、
    domain/models.py、fixtures/synthetic_40/（40 证券演示数据）
ALLOWED_PATHS:
  - src/universe_ghost/ui/charts.py（新建，成员视图部分）
  - src/universe_ghost/ui/components.py（新建，成员视图部分）
  - tests/integration/test_membership_view.py（新建）
  - 00_control/TASK_HANDOFF_T009.md（本文件）
FORBIDDEN_PATHS:
  - core/（任何文件）、tests/oracle/、domain/、synthetic/、io/、
    requirements.lock、pyproject.toml、.streamlit/config.toml、产品契约
  - 以上文件均未改动（git status 仅本任务新建文件，diff 为空，已核）。
OUTPUT_PATHS:
  - src/universe_ghost/ui/charts.py
  - src/universe_ghost/ui/components.py
  - tests/integration/test_membership_view.py
  - 00_control/TASK_HANDOFF_T009.md（本文件）
COMMANDS_RUN:
  - cd ~/workspace/p046-establishment-t009 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/integration/test_membership_view.py -q
  - cd ~/workspace/p046-establishment-t009 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
  - 回归：cd ~/workspace/p046-establishment-t009 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q
EXIT_CODES:
  - test_membership_view.py: 0（22 passed）
  - compileall src: 0
  - 全量 pytest: 0（200 passed）
TEST_RESULTS:
  - 集成测试 tests/integration/test_membership_view.py：22/22 通过，
    不启动浏览器，只测图表数据（fig.data）与组件逻辑。
    时间轴与区间逐项一致：50 条横向时间条（40 ADD + 10 REENTRY
    区间）与 fixture CSV 的 50 个 ADD/REENTRY 行逐项比对
    （symbol、valid_from、valid_to）全部相等；开放区间条按传入的
    display_end（测试用 2021-12-31）收尾，默认 display_end 为
    事件中最晚日期（2021-06-01），26 条开放区间全部正确收尾。
    边界日正确：SYN09 相邻区间 [2020-01-01,2020-07-01) 与
    [2020-07-01,开放) 在 2020-07-01 精确衔接（前条止于该日、
    后条起于该日）；SYN39/SYN40 同理（2020-12-01）；SYN29 缺口
    [2020-01-01,2020-04-01) 与 [2020-11-02,开放) 之间无条覆盖；
    SYN17 DELIST 日 2020-10-01 为区间 valid_to 且有 DELIST 标记；
    SYN21 晚加入起于 2020-06-01；SYN01 单条开放区间自 2020-01-01。
    事件标记：4 条标记 trace（ADD 40、REENTRY 10、REMOVE 18、
    DELIST 6），标记点 (symbol, 日期) 与 CSV 74 行逐项一致；
    2020-07-01 同日 8 个变更（4 REMOVE + 4 REENTRY）全部标出。
    进出表：74 行与 build_membership_timeline 结果一致；source_row
    覆盖 1–74 且每行日期/证券/事件类型与 CSV 对应行逐字一致；
    成员数每步 ±1、前后衔接、终值 26；与 universe_at 逐日核对：
    2020-01-01 末 30、2020-07-01 末 36、2021-06-01 末 26。
    事件筛选：按证券（SYN17 2 行、SYN29 3 行、未知证券 0 行）、
    按事件类型（ADD 40、REENTRY 10、REMOVE 18、DELIST 6）、按日期
    （起止均含：2020-10-01 当日 4 行 DELIST、2020-07-01 当日 8 行）、
    组合过滤（SYN09 + REENTRY 1 行）；起止倒置与非法事件类型报
    ValueError。证券钻取：symbol_detail("SYN29") 返回 2 个区间
    （含开放区间 end=None）与 ADD/REMOVE/REENTRY 3 行；"SYN01"
    1 区间 1 行；未知证券返回空列表不报错；调用方传入的 coverage
    映射原样透传，未传入时为 None。
    模块边界：ui/charts.py 与 ui/components.py 源码中无
    universe_ghost.io 的 import，且导入 UI 模块后 sys.modules
    中无 universe_ghost.io；图表 JSON 中无 http:// 或 https://。
  - 全量回归 pytest：200/200 通过（T007 基线 178 + 本任务新增 22）。
EVIDENCE_PATHS:
  - 工作区 worktree：~/workspace/p046-establishment-t009
  - 分支：p046-t009-membership-view；commit：03c3330
    （实现与测试提交；本 handoff 为后续单独提交）
  - 本 handoff：~/workspace/p046-establishment-t009/00_control/TASK_HANDOFF_T009.md
    （副本：~/workspace/p046-establishment/00_control/TASK_HANDOFF_T009.md）
CHANGED_FILES:
  - src/universe_ghost/ui/charts.py（新建，252 行）
  - src/universe_ghost/ui/components.py（新建，354 行）
  - tests/integration/test_membership_view.py（新建，425 行，22 个测试）
SHA256:
  - src/universe_ghost/ui/charts.py: f2e5bc7ac43316ec1bc9431f76ac129f0d3fdffa2780875136cf9f09b8afd36d
  - src/universe_ghost/ui/components.py: 88d7c8b19d5c67ae4b3162217eb7fdb787d8a5942d7569c8b0556519e929e5d7
  - tests/integration/test_membership_view.py: 27e645ce5f3a96bd9f9ef13cb592d54047f54c3e8cae88b58cdc6d0f0445bfcc
KNOWN_LIMITATIONS:
  1. 开放区间条的收尾日依赖调用方传入的 display_end（T011 应传
     分析窗口结束日）；未传时默认取事件中最晚日期。条尾是显示
     边界，不是成员资格断言——成员资格仍以半开区间 [valid_from,
     valid_to) 为准，valid_to 为空即开放。
  2. 时间轴点击钻取（render_membership_view / render_membership_timeline）
     用 Streamlit 的 st.plotly_chart(on_select="rerun") 实现，
     只在 Streamlit 运行时生效；集成测试不启动浏览器、不覆盖
     该交互路径，只覆盖其下层纯函数（filter / symbol_detail /
     图表数据）。T011 集成时需在真实 Streamlit 会话中验证点击。
  3. 收益覆盖信息不在本任务计算：symbol_detail 的 coverage 字段
     只透传调用方（T011）提供的映射，未提供时为 None；UI 不重新
     计算任何指标（指标由 core/metrics.py 与 core/waterfall.py 提供）。
  4. 本任务只实现 §9.2 第 5、6 项（成员时间轴、进出表）；财富曲线
     与瀑布图属 T010，app.py 接线属 T011。本模块不含截图证据
     （计划要求 40 证券时间轴截图由集成/T011 的演示环节提供）。
ROLLBACK_COMMIT: c40a201
STATUS: PASS
```

## 实现说明（供协调员 / T010 / T011 参考）

- `ui/charts.py`：
  `membership_intervals(events) -> list[dict]`：每 ADD/REENTRY 行一个
  `{symbol, start, end, event_type}`（`end` 为 `None` 表示开放），
  按证券、起始日排序；REMOVE/DELIST 行不产生区间。
  `build_membership_timeline_figure(events, display_end=None, title=None)
  -> plotly.graph_objects.Figure`：一条名为 `"membership"` 的横向
  Bar trace（y=证券，base=区间起始日，x=区间毫秒数，条精确覆盖
  `[valid_from, valid_to)`；开放区间止于 `display_end`），外加每种
  事件类型一条 Scatter 标记 trace（名字即事件类型；ADD 绿圆、
  REENTRY 蓝菱、REMOVE 橙叉、DELIST 红十字，形状与颜色双通道
  区分）。y 轴按证券排序、首个证券在顶部。函数只接受已加载的
  `MembershipEvent` 列表（或同形 dict），不读文件、不 import
  `universe_ghost.io`、不解析 CSV。
- `ui/components.py`（纯函数 + 瘦 Streamlit 渲染层）：
  `changes_to_rows(changes)` / `changes_to_dataframe(changes)`：
  `MembershipChange` 列表转表格行/DataFrame，列顺序固定为
  `date, symbol, event_type, members_before, members_after,
  source_row`（§9.2 第 6 项），空输入返回空表但保留列。
  `filter_membership_changes(changes, *, start_date, end_date, symbol,
  event_type)`：日期起止均含、按证券/事件类型过滤；起止倒置报
  `ValueError`。
  `symbol_detail(events, changes, symbol, coverage=None)`：返回该证券
  的区间、时间轴事件行与透传的 coverage（未提供为 `None`），
  未知证券返回空列表。
  渲染层（仅在 Streamlit 运行时调用）：`render_membership_timeline`
  （Plotly 点击选证券，`on_select="rerun"`）、
  `render_membership_changes_table`（日期/证券/事件类型过滤控件 +
  表格）、`render_membership_view`（时间轴在上、点击后下方显示该
  证券事件表；未点击时显示带过滤的完整进出表）。Streamlit 为惰性
  导入，导入本模块不需要 Streamlit 运行时。
- T011 接线提示：`render_membership_view(events, changes,
  display_end=<分析窗口结束日>, coverage=<覆盖映射>)`；事件表
  DataFrame 列名与 §9.2 第 6 项一致，可直接复用于导出。
