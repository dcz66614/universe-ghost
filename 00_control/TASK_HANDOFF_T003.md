TASK_ID: P046-T003
PROJECT_ID: P046
BASE_COMMIT: 10fd12a
GOAL: 成员事件验证器：按 PROJECT_BOOK §6.1/§7.1 冻结语义验证事件顺序、区间重叠、退出配对、重入与退市终止规则；合法输入得到确定性 ValidationReport，非法输入拒绝并给出可定位到行/证券/字段的错误清单。
INPUTS:
  - ~/workspace/verify/p046/PROJECT_BOOK.md (SPEC 1.0.0) §6.1 事件语义冻结、§7.1 边界规则
  - ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §4.3、§7 P046-T003 任务卡
  - Base commit 10fd12a 的 domain/models.py（MembershipEvent，T002 字段级校验）与 fixtures/synthetic_40/universe_membership.csv（40 证券）
ALLOWED_PATHS:
  - src/universe_ghost/core/validation.py
  - tests/unit/test_membership_validation.py
FORBIDDEN_PATHS:
  - src/universe_ghost/core/membership.py（未新建）、收益算法、tests/oracle/、domain/、synthetic/、ui/、io/、requirements.lock、pyproject.toml、.streamlit/config.toml、产品契约
OUTPUT_PATHS:
  - src/universe_ghost/core/validation.py
  - tests/unit/test_membership_validation.py
COMMANDS_RUN:
  - git worktree add ~/workspace/p046-establishment-t003 -b p046-t003-validation 10fd12a
  - PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit/test_membership_validation.py -q
  - PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit -q
  - PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
EXIT_CODES:
  - pytest tests/unit/test_membership_validation.py -q: 0 (29 passed)
  - pytest tests/unit -q: 0 (78 passed, 含 T001/T002 既有 49 个)
  - python -m compileall src: 0
TEST_RESULTS:
  - tests/unit/test_membership_validation.py: 29 passed, 0 failed
  - tests/unit 全量: 78 passed, 0 failed（无回归）
  - 覆盖的合法样例：单 ADD 开放区间；ADD+REMOVE 配对；ADD+DELIST 配对；项目书 §8.1 三日样例（AAA/BBB/CCC）；同日 REMOVE+REENTRY 相邻区间（两种文件顺序均合法，fixture 的 REENTRY 在前顺序亦合法）；隔日 REENTRY；valid_to 当日排除（2020-07-01 只属于第二区间）；空输入；synthetic_40 全量 fixture（40 证券）验证通过；同输入重复运行报告相等、输入倒序后 intervals 不变（确定性）
  - 覆盖的非法样例（均拒绝，intervals 为空，错误带行号/证券/字段）：FIRST_INTERVAL_NOT_ADD（首区间 REENTRY，row 1）；ADD_NOT_FIRST（退出后用 ADD 而非 REENTRY，row 3）；OVERLAPPING_INTERVALS（区间重叠、开放区间内重入）；UNPAIRED_INTERVAL_END（区间已闭合但无退出行）；UNPAIRED_EXIT（无区间 REMOVE、REMOVE 日期与区间结束日不匹配、DELIST 后多余 REMOVE）；DUPLICATE_EVENT（完全重复行，row 2）；REENTRY_AFTER_DELIST（退市当日与退市后重入、ADD 亦同）；INVALID_ROW（dict 输入坏日期 row 2、REMOVE 行 valid_to 非空 row 2）；多证券多错按行号排序定位
EVIDENCE_PATHS:
  - ~/workspace/p046-establishment-t003/00_control/TASK_HANDOFF_T003.md（本文件）
  - ~/workspace/p046-establishment/00_control/TASK_HANDOFF_T003.md（同份只读复制，供协调员验收）
CHANGED_FILES:
  - src/universe_ghost/core/validation.py (new)
  - tests/unit/test_membership_validation.py (new)
SHA256:
  - src/universe_ghost/core/validation.py: 80dcf74c6e56062c1795d9b4be02ed194d5499ad9f840c21eaea5c52a18aec1a
  - tests/unit/test_membership_validation.py: 473d5d4932aa9ae9031ddc642d61af688602c9e38bfb9c60b71fe194f3b91b5a
KNOWN_LIMITATIONS:
  - 行号定义为输入序列中的 1-based 位置（CSV 加载器按文件顺序传入时即数据行位置；报文件行号需调用方加表头偏移）。validate_membership 接受 MembershipEvent 或 dict；dict 经 T002 模型校验，字段级错误转为带行号的 INVALID_ROW，不抛异常。
  - valid_to 当日排除在 T003 层以区间不重叠 + 测试内 half-open 判定验证；真正的 universe_at(date) 成员判定属 T004。
  - 同日 REMOVE+REENTRY 配对按日期配对，不依赖文件顺序（fixture 按 (symbol, valid_from, event_type) 排序，REENTRY 在 REMOVE 之前，仍合法通过）。
  - 两个区间同日结束且各配一个退出行在半开语义下不可能出现（必重叠），配对按日期贪心匹配已足够；未为此写专项测试。
ROLLBACK_COMMIT: 10fd12a
STATUS: PASS
