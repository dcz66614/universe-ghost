# P046-T008 任务交接 — CSV I/O 与报告导出

```text
TASK_ID: P046-T008
PROJECT_ID: P046
BASE_COMMIT: c40a201
GOAL: 实现 CSV I/O 与报告导出（PROJECT_BOOK 1.0.0 §6/§9.3、计划 §4.4/§4.5、§7 P046-T008）：
  导入 universe_membership.csv、returns.csv、manifest.json（错误可定位到文件、行、字段；
  编码、列缺失、重复键、非法数值、文件大小均明确报错，不静默修复源文件；保留 CSV 原始字节
  SHA-256）；导出 universeghost.report/v1 报告 JSON（必含 §4.5 全部字段）与
  portfolio_returns.csv、membership_changes.csv；规范化计算结果哈希不含运行时间戳与 UI 状态，
  同输入同配置可重复；导出可再次导入并复现核心结果。
INPUTS:
  - 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md（SPEC 1.0.0）§6 输入契约、§9.3 状态表达、§5 导出要求
  - 实施计划 ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §4.4/§4.5、§7 P046-T008、§12 交接格式
  - 主仓库 base commit c40a201（T001–T007 已合入）
  - 可读参考（只读）：domain/models.py 与 domain/schemas.py（输入模型）、core/portfolio.py 与
    core/metrics.py 的 PortfolioSeries/Metrics/ComparisonResult/WaterfallResult 结构、
    fixtures/synthetic_40/（合法输入样例）
ALLOWED_PATHS:
  - src/universe_ghost/io/csv_loader.py（新建）
  - src/universe_ghost/io/report_export.py（新建）
  - src/universe_ghost/io/__init__.py（修改：仅导出 io 公共 API）
  - tests/unit/test_csv_io.py（新建）
  - tests/unit/test_report_export.py（新建）
FORBIDDEN_PATHS:
  - core/（任何文件）、Oracle（tests/oracle/、tests/fixtures/）、domain/、synthetic/、ui/、
    requirements.lock、pyproject.toml、.streamlit/config.toml、产品契约
  - 以上文件均未改动（git status 仅 5 个文件：4 新建 + io/__init__.py 修改，diff 已核）。
OUTPUT_PATHS:
  - src/universe_ghost/io/csv_loader.py
  - src/universe_ghost/io/report_export.py
  - src/universe_ghost/io/__init__.py
  - tests/unit/test_csv_io.py
  - tests/unit/test_report_export.py
  - 00_control/TASK_HANDOFF_T008.md（本文件）
COMMANDS_RUN:
  - cd ~/workspace/p046-establishment-t008 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit/test_csv_io.py -q
  - cd ~/workspace/p046-establishment-t008 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit/test_report_export.py -q
  - cd ~/workspace/p046-establishment-t008 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
  - 回归：cd ~/workspace/p046-establishment-t008 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q
EXIT_CODES:
  - test_csv_io.py: 0（56 passed）
  - test_report_export.py: 0（27 passed）
  - compileall src: 0
  - 全量 pytest: 0（261 passed；base 178 + 本任务新增 83）
TEST_RESULTS:
  - tests/unit/test_csv_io.py：56/56 通过。
    覆盖：fixture 两文件正常导入（成员 74 行、收益 15,606 行）且 loader 算出的原始字节 SHA-256
    与 fixtures/synthetic_40/manifest.json 记录的哈希逐项一致；必需列缺失（含大小写敏感，如
    "Symbol" 不等于 "symbol"）、重复表头列、空文件、缺失文件、行字段数不符；ISO 日期、事件枚举、
    valid_to 规则（ADD/REENTRY 须严格晚于 valid_from，REMOVE/DELIST 须为空）、total_return 非数值/
    空/nan/inf/<-1.0、-1.0 合法；(date, symbol) 重复键（报错行 3，字段 date）、成员整行重复；
    无效 UTF-8、UTF-8 BOM；50,000 / 2,000,000 行上限与 100 MiB 文件上限（monkeypatch 缩小限额验证，
    并断言冻结限额常量等于规格值）；manifest 字段校验、非法 JSON、非对象、缺失文件；空白行跳过且
    后续报错行号仍为真实文件行号；错误信息经断言不含原始单元格值（以含密钥样式的坏 token 验证）。
  - tests/unit/test_report_export.py：27/27 通过。
    覆盖：报告含 §4.5 全部 17 个必含字段，schema 为 universeghost.report/v1，formula_version 为
    "SPEC 1.0.0 §7"；三日手算样例（§8.1）实测静态池财富 1.157625、累计 +15.7625%，历史池财富 0.945、
    累计 -5.50%，累计收益差 21.2625pp，年度对数财富差加总等于总差 ln(1.157625/0.945)；
    membership_summary（4 事件 / 3 证券 / 3 区间 / ADD 3 / REMOVE 1）与 coverage_summary；
    assumptions 记录 252 年化、等权日调仓、缺失策略、收益口径；input_hashes 与 loader 哈希一致；
    同输入两次构建报告的规范化哈希相同、canonical JSON 字节相同、报告不含时间戳/UI 状态字段、
    改一个收益值后哈希变化；缺失 manifest 时 analysis_status 为 DELISTING_RETURN_NOT_VERIFIED、
    delisting_returns_included 为 "unknown"、warnings 含该状态且不描述为完整无偏收益（manifest 声明
    unknown 或 false 时同理）；strict 缺失为 INCOMPLETE、exclude_missing 为 PARTIAL_COVERAGE、
    双池 -100% 日为 ZERO_WEALTH 且 annual_log_wealth_gap 为空、total 为 None、累计结果仍定义（财富 0）；
    schema 校验能抓缺失字段/错误 schema id/错误 formula_version；导出 JSON 重导入与原报告逐项相等；
    portfolio_returns.csv 重导入后 verify_round_trip() 按 1e-12（CAGR 相对 1e-12）重算财富/CAGR/
    cagr_gap/年度 log-gap 全部一致，篡改报告财富后能抓出；membership_changes.csv 4 行，源行号与成员数
    前后值正确；export_report_bundle() 三件齐全且往返通过、无 timeline 时跳过 changes CSV；
    fixtures/synthetic_40 窗口 [2020-01-01, 2020-04-01) 快照 2020-03-31 端到端往返通过（该窗口 strict
    下为 INCOMPLETE，43 个缺失成员日，delisting 未核实警告仍保留在 warnings 中）。
EVIDENCE_PATHS:
  - tests/unit/test_csv_io.py
  - tests/unit/test_report_export.py
  - src/universe_ghost/io/csv_loader.py
  - src/universe_ghost/io/report_export.py
CHANGED_FILES:
  - src/universe_ghost/io/csv_loader.py（新建，574 行）
  - src/universe_ghost/io/report_export.py（新建，952 行）
  - src/universe_ghost/io/__init__.py（修改，导出 io 公共 API）
  - tests/unit/test_csv_io.py（新建，56 个测试）
  - tests/unit/test_report_export.py（新建，27 个测试）
SHA256:
  - src/universe_ghost/io/csv_loader.py: bb8229c48be324d904fbbb19a07ced94c553974a3582f8dedab1f63267269a97
  - src/universe_ghost/io/report_export.py: b62c498687c6b4921d4d3baf5eff59d9a58dccb6934ddceb3dec43e31eac8746
  - src/universe_ghost/io/__init__.py: cbde67ddf2fa070f3d6e110f7e5148d440439ad59c0f335c7f48c6f746f29756
  - tests/unit/test_csv_io.py: 8e177aa3969df0cb04561b034143eea1cf63832d4d5e65e5e4e41f2871478b89
  - tests/unit/test_report_export.py: 3a9c9e7b4152ca7bf6e9335f57929ea57ae027d89b7823678c161320fbb9be97
KNOWN_LIMITATIONS:
  - Loader 只做字段级校验与文件格式级重复键检查（成员整行重复、(date, symbol) 重复）；区间重叠、
    退出配对、非法重入等跨行规则仍由 T003 core/validation.py 负责，loader 不重复实现。
  - 额外 CSV 列被忽略（契约只冻结必需列，不禁止来源列）；UTF-8 BOM 被明确拒绝而非静默剥离。
  - 空白行被跳过（不计入行数）；行号始终为真实文件行号。
  - 报告的 analysis_status 为单值字段，多重警示并存时按 ZERO_WEALTH > INCOMPLETE >
    PARTIAL_COVERAGE > DELISTING_RETURN_NOT_VERIFIED > READY 取最高者，未获胜的警示仍全部列入
    warnings；delisting_returns_included 字段与 warnings 始终保留未核实信号。
  - verify_round_trip() 从重导入的 CSV 日收益重算核心结果，不重算成员资格（成员集合由
    portfolio_returns.csv 的成员列直接携带）；报告 JSON 本身的 schema 校验由
    validate_report_schema() / load_report_json() 负责。
  - 性能未在本任务门禁内（2,000,000 行收益的逐行 Pydantic 校验速度由 T012 性能门禁实测）。
ROLLBACK_COMMIT: c40a201
STATUS: PASS
```
