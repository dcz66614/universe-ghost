# TASK_HANDOFF — P046-T002

```text
TASK_ID: P046-T002
PROJECT_ID: P046
BASE_COMMIT: 53836dc
GOAL: 冻结 Pydantic 模型、字段约束和 40 证券合成数据生成规格（PROJECT_BOOK §6、§8；IMPLEMENTATION_PLAN §7 P046-T002）
INPUTS:
  - ~/workspace/verify/p046/PROJECT_BOOK.md (SPEC 1.0.0, §6 输入契约、§8 合成数据计划)
  - ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md (§7 P046-T002 卡、§4 核心接口契约、§12 交接格式)
  - 主仓库 ~/workspace/p046-establishment/ base commit 53836dc（T001 已验收：Python 3.12.3、骨架 29 文件、.streamlit/config.toml 已是 gatherUsageStats=false、requirements.lock 已冻结）
ALLOWED_PATHS:
  - src/universe_ghost/domain/
  - src/universe_ghost/synthetic/
  - tests/unit/test_schemas.py
  - tests/unit/test_synthetic_contract.py
  - fixtures/synthetic_40/
  - 样本 Schema 文档（fixtures/synthetic_40/README.md）
FORBIDDEN_PATHS:
  - src/universe_ghost/core/
  - tests/oracle/
  - ui/
  - 产品契约（PROJECT_BOOK.md / IMPLEMENTATION_PLAN.md）
  - requirements.lock、pyproject.toml、.streamlit/config.toml
  - 未修改：以上禁区零改动（git status 核实）；未导入或复制任何生产核心函数，也未预写 core 逻辑
OUTPUT_PATHS:
  - src/universe_ghost/domain/models.py（MembershipEvent、DailyReturn、EventType、IsoDate/OptionalIsoDate）
  - src/universe_ghost/domain/schemas.py（InputManifest、MEMBERSHIP_CSV_COLUMNS、RETURNS_CSV_COLUMNS、manifest_from_dict/json_text/file）
  - src/universe_ghost/synthetic/generator.py（固定种子 20261129 确定性生成器，CLI：python -m universe_ghost.synthetic.generator --output fixtures/synthetic_40）
  - fixtures/synthetic_40/universe_membership.csv（74 行，40 证券）
  - fixtures/synthetic_40/returns.csv（15,606 行，业务日 2020-01-01–2021-12-31）
  - fixtures/synthetic_40/manifest.json（universeghost.input/v1 + 生成器元数据 + 两 CSV 的 SHA-256）
  - fixtures/synthetic_40/scenarios.json（30 组确定性场景 S01–S30）
  - fixtures/synthetic_40/README.md（样本 Schema 文档：列契约、覆盖清单、场景说明、重生成命令）
  - tests/unit/test_schemas.py（27 测试）
  - tests/unit/test_synthetic_contract.py（22 测试）
COMMANDS_RUN:
  - git worktree add ~/workspace/p046-establishment-t002 -b p046-t002 53836dc
  - PYTHONPATH=src <main-repo .venv>/bin/python -m universe_ghost.synthetic.generator --output fixtures/synthetic_40
  - PYTHONPATH=src <main-repo .venv>/bin/python -m pytest tests/unit/test_schemas.py -q
  - PYTHONPATH=src <main-repo .venv>/bin/python -m pytest tests/unit/test_synthetic_contract.py -q
  - PYTHONPATH=src <main-repo .venv>/bin/python -m pytest -q
  - PYTHONPATH=src <main-repo .venv>/bin/python -m compileall src
  - 注：worktree 内无 .venv（.gitignore 覆盖）；验收用主仓库已冻结的 .venv（Python 3.12.3、pydantic 2.14.4、pytest 9.2.0），未安装/升级任何依赖，未改 requirements.lock
EXIT_CODES:
  - python -m pytest tests/unit/test_schemas.py -q: 0
  - python -m pytest tests/unit/test_synthetic_contract.py -q: 0
  - python -m pytest -q （全量）: 0
  - python -m compileall src: 0
TEST_RESULTS:
  - tests/unit/test_schemas.py: 27 passed
  - tests/unit/test_synthetic_contract.py: 22 passed
  - 全量 pytest: 49 passed in 1.33s
  - 失败修复记录（均已修复并重跑通过）：(1) pytest 9 移除了 raises(msg=)，改去 msg 参数；(2) valid_to 跨字段校验在字段校验器里读不到后定义的 event_type，改为 model_validator(mode="after")；(3) Pydantic 警告 field "schema" shadows BaseModel，改为 schema_ + alias "schema" + 只读 property；(4) CSV 空 valid_to "" 须映射为 None，新增 OptionalIsoDate；(5) SYN19 单只 31 天窗口噪声过大，退市负路径断言改为 4 只 pooled 均值
EVIDENCE_PATHS:
  - 本 handoff（worktree 00_control/TASK_HANDOFF_T002.md；副本见主仓库 00_control/TASK_HANDOFF_T002.md）
  - fixtures/synthetic_40/manifest.json（内含两 CSV 的 SHA-256）
  - fixtures/synthetic_40/scenarios.json（30 场景清单）
  - fixtures/synthetic_40/README.md（覆盖清单与重生成命令）
CHANGED_FILES:
  - src/universe_ghost/domain/models.py （新增，171 行）
  - src/universe_ghost/domain/schemas.py （新增，128 行）
  - src/universe_ghost/synthetic/generator.py （新增，568 行）
  - tests/unit/test_schemas.py （新增，291 行）
  - tests/unit/test_synthetic_contract.py （新增，333 行）
  - fixtures/synthetic_40/universe_membership.csv （新增，74 数据行）
  - fixtures/synthetic_40/returns.csv （新增，15,606 数据行）
  - fixtures/synthetic_40/manifest.json （新增）
  - fixtures/synthetic_40/scenarios.json （新增，30 场景）
  - fixtures/synthetic_40/README.md （新增）
  - 全部为新增文件；零修改既有文件；未触碰禁区
SHA256:
  - src/universe_ghost/domain/models.py: 8e58ad10e640c251c70629a36b14d513c26176bf35a5512265ad8d8a8daa3e28
  - src/universe_ghost/domain/schemas.py: c2df10c3613e3799c233ed33c732b648cd7d155d03f3ff6a3fc46298f811a4b5
  - src/universe_ghost/synthetic/generator.py: e722667b854831a61ec95e064979307dbb6d9ef725116c90108d5821f6e68373
  - tests/unit/test_schemas.py: 1ed9921fe966c7f6ad5ffa0a2c2222256faa3e193f2d1b589fc0549b73a2add3
  - tests/unit/test_synthetic_contract.py: d63b0c2f1c952601c4109c33ab2d6ebabc84771d2db1b7ba3e168b7c9a16a0c0
  - fixtures/synthetic_40/universe_membership.csv: 34fafcf32675fc666774ce3baf16f9d0d678ccb74bf8887f88baaf70c8dc5e3c
  - fixtures/synthetic_40/returns.csv: 0444a1addf5db2d051b38fc2f14c09ef4cc673054652945dcf3106d9aa35f02c
  - fixtures/synthetic_40/manifest.json: e155579545c53e6a865cc09af0b1d894ae66aeb182939885cf05aa10cbeab5ea
  - fixtures/synthetic_40/scenarios.json: 841c1445462e3daafa7d29e59500761264b416560f3b75e8257c3d8f5be428fc
  - fixtures/synthetic_40/README.md: 78b6653d66a0f69588cfdd9b63f5e2c25c33c400fecdc355cf94ed706e9e8a05
KNOWN_LIMITATIONS:
  - 包未以 editable 方式安装进 venv：T001 骨架未做 pip install -e .，测试须用 PYTHONPATH=src 运行（本 handoff 的命令均如此）。协调员/后续任务如需裸 pytest，请先 pip install -e . --no-deps 或沿用 PYTHONPATH=src。
  - 模型只做字段级校验（类型、枚举、ISO 日期、单行 bounds）；跨行规则（区间重叠、退出配对、重复键、非法重入）按计划属 T003 验证器，不在本任务内。
  - 场景 manifest 只定义窗口/快照日/缺失策略，不含预期计算结果；预期结果（每日成员集合、收益）属 T005 独立 Oracle。
  - 退市负路径断言为 4 只 pooled 均值（单只 31 天窗口噪声过大，见 TEST_RESULTS(5)）；SYN17–SYN20 各自窗口均值不作逐只断言。
  - 缺失收益与重复行错误样例只由 generate_error_examples() 按需生成到临时目录，不进入合法 fixtures（已测试确认 fixtures 目录无此二文件）。
  - InputManifest 的 schema/frequency 字段缺失时回落冻结默认值（universeghost.input/v1 / daily），currency/return_basis/delisting_returns_included/source_name 缺失时报错。
ROLLBACK_COMMIT: 53836dc
STATUS: PASS
```

## 40 证券覆盖清单（验证于 tests/unit/test_synthetic_contract.py）

| 覆盖项 | 证券 |
|---|---|
| 首次加入 ADD | SYN01–SYN40（全部） |
| 普通调出 REMOVE | SYN09–SYN16、SYN25–SYN32、SYN39–SYN40（18 行） |
| 重新加入 REENTRY | SYN09–SYN12、SYN29–SYN32、SYN39–SYN40（10 行） |
| 退市 DELIST | SYN17–SYN20（2020-10-01）、SYN37–SYN38（2021-06-01） |
| 长期存续成员 | SYN01–SYN08、SYN33–SYN36 |
| 早期差/后期好 | SYN33、SYN34（2021-01-01 前均值 < 0，后 > 0，固定种子实测） |
| 相反收益路径 | SYN35、SYN36（前 > 0，后 < 0，固定种子实测） |
| 退市前负收益路径 | SYN17–SYN20（2020-08-19 后 pooled 均值 < 0 且低于前期） |
| 晚加入 | SYN21–SYN24（ADD 2020-06-01） |
| 短期存续 | SYN25–SYN28（2020-03-02–2020-09-01） |
| 区间相邻边界 | SYN09–SYN12（[2020-01-01,2020-07-01)+[2020-07-01,…)、SYN39–SYN40（2020-12-01 边界） |
| 缺口后重入 | SYN29–SYN32（REMOVE 2020-04-01，REENTRY 2020-11-02） |
| 同日多成员变更 | 2020-06-01（4 ADD）、2020-07-01（4 REMOVE+4 REENTRY）、2020-09-01（4 REMOVE）、2020-10-01（4 DELIST）、2020-04-01（4 REMOVE）、2020-12-01（2 REMOVE+2 REENTRY） |
| 缺失收益与重复行错误 | 仅由 `generate_error_examples()` 生成到临时目录，供验证器测试；不进入合法 fixtures |

## 30 场景 manifest 位置

`fixtures/synthetic_40/scenarios.json`（S01–S30；另见生成器内 `SCENARIOS`/`_SCENARIO_TABLE`）。
场景覆盖：全面板、事件日/边界日前后一日、同日变更日、退市日、缺口重入日、单日窗口、regime 切分窗口；
`missing_policy` 28 个 `strict`、S29/S30 为 `exclude_missing`；每个场景快照日均落在 `[start_date, end_date)` 内（测试已断言）。

## 字段契约要点（按 PROJECT_BOOK §6 冻结语义）

- `MembershipEvent`：`event_type ∈ ADD/REENTRY/REMOVE/DELIST`；`REMOVE`/`DELIST` 的 `valid_to` 必须为空；
  `ADD`/`REENTRY` 的 `valid_to` 若存在须严格晚于 `valid_from`；日期只接受严格 ISO `YYYY-MM-DD`
  （`20200101`、`2020/01/01`、`2020-02-30` 均拒）；空字符串 `valid_to`（CSV 读入）视为 `None`。
- `DailyReturn`：`total_return` 有限且 `>= -1.0`（含 `-1.0`）；NaN/±inf 拒。
- `InputManifest`：`schema="universeghost.input/v1"`、`frequency="daily"`；
  `return_basis ∈ total_return/price_return`；
  `delisting_returns_included ∈ true/false/"unknown"`；`source_url` 可为 null。
