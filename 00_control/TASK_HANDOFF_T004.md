TASK_ID: P046-T004
PROJECT_ID: P046
BASE_COMMIT: 45725bb
GOAL: 实现历史成员资格引擎：universe_at(date, intervals) 半开区间成员集合重建与 build_membership_timeline(events) 成员变化时间轴数据（PROJECT_BOOK 1.0.0 §7.1/§6.1，IMPLEMENTATION_PLAN §4.2/§4.3、§7 P046-T004）。
INPUTS:
- 冻结规格 ~/workspace/verify/p046/PROJECT_BOOK.md（SPEC 1.0.0）§7.1、§6.1、§8.1
- 实施计划 ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §4.2/§4.3、§7 P046-T004、§12
- Base commit 45725bb（T001+T002+T003+T005 已合入）：domain/models.py（MembershipEvent）、core/validation.py（T003 验证器接口风格）、tests/oracle/（独立 Oracle，语义对照，未复制代码）、tests/fixtures/oracle_expected.json（30 场景期望值）
- 合成夹具 fixtures/synthetic_40/universe_membership.csv（74 行，40 证券）
ALLOWED_PATHS:
- src/universe_ghost/core/membership.py（新建）
- tests/unit/test_universe_at.py（新建）
- 00_control/TASK_HANDOFF_T004.md（本文件）
FORBIDDEN_PATHS:
- core/validation.py、tests/oracle/ 及其期望文件、portfolio.py（未建）、ui/、io/、domain/、synthetic/、requirements.lock、pyproject.toml、.streamlit/config.toml、产品契约
OUTPUT_PATHS:
- ~/workspace/p046-establishment-t004/src/universe_ghost/core/membership.py（285 行）
- ~/workspace/p046-establishment-t004/tests/unit/test_universe_at.py（367 行）
- ~/workspace/p046-establishment-t004/00_control/TASK_HANDOFF_T004.md（本文件）
- 副本：~/workspace/p046-establishment/00_control/TASK_HANDOFF_T004.md（只读复制，供协调员验收）
COMMANDS_RUN:
- git worktree add ~/workspace/p046-establishment-t004 -b p046-t004-membership 45725bb
- PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit/test_universe_at.py -q
- PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/oracle -q
- PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/unit -q
- PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
EXIT_CODES:
- pytest tests/unit/test_universe_at.py: 0
- pytest tests/oracle: 0
- pytest tests/unit: 0
- compileall src: 0
TEST_RESULTS:
- tests/unit/test_universe_at.py：25 passed（边界：起始日包含、结束日排除、相邻区间、重入、同日变更、valid_to 当日排除、开放区间、空输入、dict 输入、退出行不作区间；三日手算样例 §8.1；非法输入报错：重叠区间、重复区间、非法日期、非法行、开放区间后接第二区间；时间轴：三日样例前后成员数与来源行号、按日期排序、同日 REMOVE+REENTRY（含 REENTRY 在文件中先于 REMOVE 的顺序）、未配对退出报错、空输入、逐日与 universe_at 一致）
- Oracle 30 场景逐日成员集合比对：30 场景 × 每日 pit_members（共 4,094 日）+ 30 个 snapshot_date 静态成员集合 = 4,124 组集合比较，全部一致，一致率 100%（4,124/4,124，0 差异）。比对只读 tests/fixtures/oracle_expected.json，不 import Oracle 代码。
- tests/oracle 回归：16 passed（Oracle 未被破坏，未修改）
- tests/unit 全量：103 passed
- compileall src：退出码 0
EVIDENCE_PATHS:
- ~/workspace/p046-establishment-t004/src/universe_ghost/core/membership.py
- ~/workspace/p046-establishment-t004/tests/unit/test_universe_at.py
- ~/workspace/p046-establishment-t004/00_control/TASK_HANDOFF_T004.md
CHANGED_FILES:
- src/universe_ghost/core/membership.py（新建）
- tests/unit/test_universe_at.py（新建）
- 00_control/TASK_HANDOFF_T004.md（新建）
SHA256:
- src/universe_ghost/core/membership.py: e468bbe004edf61fc446900f2bd459d6124cbf4fb3a32413603950d53685fc91
- tests/unit/test_universe_at.py: 18af51d7d2912a2995583b33b2195221a9fec770b3042eb1672c09d0888a8c15
KNOWN_LIMITATIONS:
- universe_at 对非法输入（重叠区间、重复区间、valid_to<=valid_from、非法日期/行）明确报 ValueError；完整序列规则（首区间须 ADD、退出配对、退市后禁重入）仍由 T003 validation.py 负责，本模块不重复判定。
- build_membership_timeline 要求输入事件与区间计算一致：同日事件按“退出先于进入、再按文件行号”应用；若某日结束时运行集合与 universe_at 该日结果不一致（如闭区间缺配对退出行），报 ValueError。未验证的非法输入在此同样报错而非静默出表。
- universe_at 每次调用重建每证券排序区间索引（74 行夹具下 4,124 次比对 < 1 秒）；500 证券 × 10 年性能门禁属 T012，不在本卡范围。
- 日期接受 ISO 字符串或 datetime.date；不使用系统时区或当前日期。
ROLLBACK_COMMIT: 45725bb（worktree 分支 p046-t004-membership 未合入 main；回滚即删除该 worktree 分支）
STATUS: PASS
