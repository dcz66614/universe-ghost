TASK_ID: P046-T011
PROJECT_ID: P046
BASE_COMMIT: d0c1583
GOAL: 端到端集成（IMPLEMENTATION_PLAN §7 P046-T011）：把导入、校验、分析、可视化、导出串成完整用户流程（PROJECT_BOOK §5 / §9），合成演示无需外网即可完成，错误状态真实显示。
INPUTS:
- 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md (SPEC 1.0.0) §5、§9、§12；~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §7 T011、§9
- 主仓库 ~/workspace/p046-establishment/ base commit d0c1583（T001–T010 + FIX 已合入）
- 只读接口：io/csv_loader.py、io/report_export.py、core/*、ui/charts.py、ui/components.py、fixtures/synthetic_40/（40 证券演示数据）
ALLOWED_PATHS:
- app.py
- tests/integration/（补充）
- tests/e2e/
- artifacts/e2e/（演示截图与日志）
FORBIDDEN_PATHS:
- core/、tests/oracle/、domain/、synthetic/、io/、ui/、requirements.lock、pyproject.toml、.streamlit/config.toml、产品契约（均未改动，见 git status/diff 核查）
OUTPUT_PATHS:
- ~/workspace/p046-establishment-t011/app.py（Streamlit 单页仪表板，宽屏优先，左侧配置区、右侧结果区）
- ~/workspace/p046-establishment-t011/tests/integration/test_end_to_end_pipeline.py（新增 15 测试）
- ~/workspace/p046-establishment-t011/tests/e2e/test_app_flow.py（新增 5 测试，Streamlit AppTest）
- ~/workspace/p046-establishment-t011/artifacts/e2e/（7 张截图 + streamlit_run.log、chromium.log、browser_console.txt、browser_exceptions.txt、browser_network_requests.txt、page_text_after_run.txt、live_verification.log、live_verification_summary.json、socket_monitor.json）
- ~/workspace/p046-establishment-t011/00_control/TASK_HANDOFF_T011.md（本文件；同一份已复制到主仓库 ~/workspace/p046-establishment/00_control/TASK_HANDOFF_T011.md 供协调员验收）
COMMANDS_RUN:
- git worktree add ~/workspace/p046-establishment-t011 -b p046-t011 d0c1583
- cd ~/workspace/p046-establishment-t011 && PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/integration -q
- cd ~/workspace/p046-establishment-t011 && PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/e2e -q
- cd ~/workspace/p046-establishment-t011 && PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q （全量回归）
- cd ~/workspace/p046-establishment-t011 && PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
- 真实启动验证：PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true；curl http://127.0.0.1:8501；Chromium headless shell 经 CDP（websockets）点击合成演示 → 运行分析 → 截图（驱动脚本 /tmp/verify_t011_live.py，两次运行）
EXIT_CODES:
- pytest tests/integration -q: 0（59 passed）
- pytest tests/e2e -q: 0（5 passed）
- pytest -q（全量）: 0（325 passed，含 base 305 + 新增 20）
- compileall src: 0
- streamlit run + curl: HTTP 200（见 live_verification_summary.json）
- live verification driver: 0（第二次运行；第一次运行亦完成全部浏览器步骤，见 KNOWN_LIMITATIONS 的 socket 说明）
TEST_RESULTS:
- tests/integration（新增 15）：40 证券演示 strict 默认 INCOMPLETE（诚实非通过，mean coverage 96.27%，523 个交易日）；exclude_missing → PARTIAL_COVERAGE；§8.1 三日手算样例静态财富 1.157625 / 历史池 0.945 / 累计收益差 21.2625pp、READY；加载错误可定位到文件/行/字段（坏日期 returns.csv:5 date、重复键 :10 date、缺列 :1 total_return、重复成员行 symbol）；重叠区间与 DELIST 后重入 → INVALID_INPUT 并阻断分析；快照日在窗口外被拒绝；-100% 日 → ZERO_WEALTH、无有限对数差、累计收益仍可定义（财富 0）；导出往返：报告 schema 有效、portfolio CSV 重导入复现终值财富、membership_changes.csv 4 行；同输入同配置报告哈希一致；仅 READY 为通过（6 项参数化）。
- tests/e2e（新增 5，AppTest，无真实浏览器）：初始页无数据、Run disabled；演示 → 运行全流程：指标（静态 CAGR 5.7526%、PIT 7.8796%、gap -2.1271pp、终值财富比 -4.0487%、覆盖率 96.27%、状态 INCOMPLETE）、3 张 Plotly 图、进出表、3 个下载按钮；INCOMPLETE 与 DELISTING_RETURN_NOT_VERIFIED 只出现在 warning、从不出现在 success；exclude_missing 切换 → PARTIAL_COVERAGE；重叠成员上传 → INVALID_INPUT、Run disabled；上传 §8.1 三日样例 → READY、终值财富比 22.5000%。
- 演示数据本身说明：fixtures/synthetic_40 在 strict 下为 INCOMPLETE（存在缺失成员日）且 manifest 声明退市收益 unknown——这是数据设计使然，app 如实显示 INCOMPLETE + DELISTING_RETURN_NOT_VERIFIED（琥珀警告），未把它刷成绿色通过。
EVIDENCE_PATHS:
- artifacts/e2e/01_initial.png（初始页：无数据、Run disabled）
- artifacts/e2e/02_import_status.png（导入状态：74 行成员 / 15606 行收益 / 40 证券 / 2020-01-01 至 2021-12-31、SHA-256 前 12 位、检查通过、DELISTING_RETURN_NOT_VERIFIED 警告）
- artifacts/e2e/03_metrics.png（核心指标区：静态 5.7526% / PIT 7.8796% / gap -2.1271pp / 终值财富比 -4.0487% / 覆盖率 96.27% / 状态 INCOMPLETE + 琥珀警告；252 交易日年化假设）
- artifacts/e2e/04_wealth_curve.png（累计财富曲线：静态池与历史池两条曲线）
- artifacts/e2e/05_timeline.png（成员时间轴 + 进出表：日期/证券/事件类型/前后成员数/来源行号 + 过滤器）
- artifacts/e2e/06_waterfall.png（收益差异瀑布图：D_y 对数财富差贡献、总 D = -0.041329、相对终值财富差 -0.040487、非 CAGR 百分点分解声明；导出区同屏可见）
- artifacts/e2e/07_export.png（导出区：三个下载按钮 + 报告哈希；注：页面高度所限，该视口与 06 相同，见 KNOWN_LIMITATIONS）
- artifacts/e2e/streamlit_run.log（Uvicorn started on 127.0.0.1:8501）
- artifacts/e2e/browser_console.txt（0 条控制台消息）、browser_exceptions.txt（0 个 JS 异常）
- artifacts/e2e/browser_network_requests.txt（135 条请求，全部 127.0.0.1）、live_verification_summary.json、socket_monitor.json、page_text_after_run.txt
CHANGED_FILES:
- app.py（M，T001 骨架替换为完整应用；纯 pipeline helpers 可不经 Streamlit 运行时导入测试：load_inputs_from_bytes / validate_inputs / run_analysis / export_bytes / input_summary / is_pass_status / demo_paths）
- tests/integration/test_end_to_end_pipeline.py（新增）
- tests/e2e/test_app_flow.py（新增）
- artifacts/e2e/*（新增证据文件）
- 未改动：core/、domain/、synthetic/、io/、ui/、tests/oracle/、requirements.lock、pyproject.toml、.streamlit/config.toml（git diff 对这些路径为 0 行；config.toml 仍为 gatherUsageStats=false、只绑 127.0.0.1）
SHA256:
- app.py: bfd123404899eb7a441a4594dba895ead2704acd700696506dc723e97b45fda5
- tests/integration/test_end_to_end_pipeline.py: 2b9eb6e3fd5de5037d33a35ad19d3d0a1440c0c5d63ee56d9e03d11d175c6b83
- tests/e2e/test_app_flow.py: 5618e002ea1525eaaeef84591466bd22d6babc129a1f746e8c6c1190c52a05d5
- artifacts/e2e/01_initial.png: 24f1166efd302cd460d32342929eb674fd86d5e4e89d2e6e11ee9b1189aacae3
- artifacts/e2e/02_import_status.png: 8f42e4d76a4ca215a8fef8dc1c915bc0810af102150905b8aad0f41757ac7e2f
- artifacts/e2e/03_metrics.png: 5c7d7f9981c6c0a54bc8b1e27b67622cb5c13583bb9e528047c796f457e85308
- artifacts/e2e/04_wealth_curve.png: 0e99f4c9bcf7ec4868e8186c46ee94c91f6b4ce40c96a3fb369641649caa5e37
- artifacts/e2e/05_timeline.png: 142b881e6aaae8aa7963dedeca72fa32431a6eaae3628accecc6fe6dfa5e8170
- artifacts/e2e/06_waterfall.png: af9d4d2cbb49094bf6c1b15b7f84b4e356a452145fb65f8ada8093f8d198c3e0
- artifacts/e2e/07_export.png: af9d4d2cbb49094bf6c1b15b7f84b4e356a452145fb65f8ada8093f8d198c3e0（与 06 同视口，见 KNOWN_LIMITATIONS）
- artifacts/e2e/browser_network_requests.txt: 3ed80ef4bdfa3d40c22b171a869f9c06f0db5eceab890f464c86f54d1f2d55e0
- artifacts/e2e/live_verification_summary.json: 0b8abe2c1ea73689174ad7252fb6f428a7bf52bad5e08152eed01193c6c0de27
- artifacts/e2e/streamlit_run.log: ea96ef5d26803212d25ed71541d5082326061b593cda2028e7c531ad6af88d40
KNOWN_LIMITATIONS:
- 网络 0 外部请求证据（方法：① CDP Network.requestWillBeSent 全量记录：第二次运行 135 条请求，0 条外部，全部以 http://127.0.0.1:8501 或 ws://127.0.0.1:8501 开头；② /proc/net/tcp + tcp6 每 0.5s 采样 ESTABLISHED/TIME_WAIT 套接字：第二次运行 50 次采样，外部远程 IP 为空、外部套接字属主记录为空；③ 浏览器控制台 0 条消息、JS 异常 0 个。另：第一次运行（同方法，61 次采样）浏览器层同样 135 请求、0 外部，但 socket 采样曾短暂看到一个非回环远程地址 fd8b4f84:7d320099:0:1（VM 出口代理的 ULA 前缀），当时未启用属主追踪、无法归属；随后 20 秒无应用基线采样为 0、第二次运行启用 ss -tnp 属主追踪后 0 外部套接字，未复现。该单次瞬时记录如实保留在此，未作删除；它不是应用发起的请求证据（浏览器层两次均为 0 外部），但归属未证实，故写明不讳。）
- 截图 07 与 06 视口相同：页面总高度不足以再向下滚动，Export 区已在 06 同屏可见；07 不是独立新视口。
- 继承自 T009/T010 图表函数的两处坐标轴刻度显示问题（ui/ 禁改，本任务未动）：时间轴 x 轴把毫秒时长显示为 "0 / 10B / 20B…"，瀑布图 x 轴年份显示为 "2,019.5 / 2020 / 2,020.5 / 2021 / 2,021.5"；图表数值与图例正确，属 P2 外观问题，建议 T013 审查时记录，不阻断 T011。
- "Returns range" 指标在 1600px 宽视口下显示截断为 "2020-01-01 to 2…"（Streamlit metric 列宽所致），完整范围见下方 SHA-256 行与测试断言。
- app.py 顶部保留 T001 的 use_container_width 用法（T009/T010 组件函数内部同样使用）：Streamlit 1.68 只打 deprecation 警告（"will be removed after 2025-12-31"），功能正常；是否迁移到 width='stretch' 属 T013/后续任务决定，本任务未擅自改动 ui/。
- E2E 测试用 Streamlit AppTest（streamlit.testing.v1），未启动真实浏览器；真实浏览器全流程（点击演示 → 运行 → 截图）由上文 live verification 的 CDP 驱动 Chromium headless shell 完成（非 Playwright Python 包——该包未安装；Chromium 来自 ~/.cache/ms-playwright 的 headless shell 二进制）。
ROLLBACK_COMMIT: d0c1583
STATUS: PASS
