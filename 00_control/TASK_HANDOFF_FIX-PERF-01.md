# TASK_HANDOFF — P046 FIX-PERF-01 性能修复（T012 门禁 24.77s → ≤10s）

```text
TASK_ID: P046-FIX-PERF-01
PROJECT_ID: P046
BASE_COMMIT: 1b50d15ece917367dbcea18abed0b35f9d73f8af (1b50d15, T001–T012 已合入)
GOAL: 性能修复：① csv_loader 导入批量化（pandas 向量化解析日期/数值、
  批量校验，替代逐行 Pydantic model_validate）；② universe_at 区间索引
  每次分析只建一次并复用；③ _normalise_returns 向量化（批量校验，
  替代逐值 Python 循环）。不改变任何语义、公式、校验规则、错误行为；
  用 T012 同一脚本复验，目标合计 ≤10s；全量回归与 Oracle parity 保持通过。
INPUTS:
  - 主仓库 ~/workspace/p046-establishment/ (git, main, base 1b50d15)
  - T012 性能证据 artifacts/performance/PERFORMANCE_REPORT.md
    （门禁 FAIL 24.77s：load_inputs 18.12s、run_analysis 6.38s、
    导出 0.27s；峰值 RSS 1639 MiB）
  - 复验脚本 scripts/t012_perf.py、scripts/t012_parity_report.py（未改）
ALLOWED_PATHS:
  - src/universe_ghost/io/csv_loader.py（批量导入 + 回退慢速路径）
  - src/universe_ghost/core/membership.py（仅索引缓存：IntervalIndex /
    build_interval_index / universe_at_indexed；universe_at 语义不变）
  - src/universe_ghost/core/portfolio.py（仅 _normalise_returns 向量化
    + analyse_static_vs_pit 改用缓存索引）
  - tests/unit/test_csv_io.py、tests/unit/test_universe_at.py、
    tests/unit/test_portfolio_returns.py（仅新增批量路径测试，
    未改任何既有断言期望值）
  - 00_control/TASK_HANDOFF_FIX-PERF-01.md（本文件）
FORBIDDEN_PATHS:
  - tests/oracle/ 及其期望文件、domain/、synthetic/、ui/、app.py、
    scripts/t012_perf.py 与 scripts/t012_parity_report.py、
    requirements.lock、pyproject.toml、.streamlit/config.toml、
    产品契约（均未修改；pandas 已是 pyproject 声明依赖，
    requirements.lock 含 pandas==3.1.2，无新增依赖）
OUTPUT_PATHS:
  - 00_control/TASK_HANDOFF_FIX-PERF-01.md (本文件；副本已同步到主仓库同路径)
COMMANDS_RUN (worktree ~/workspace/p046-establishment-tfixperf, branch fix/perf-01,
  均用主仓库 .venv: PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python):
  - python -m pytest -q
  - python -m pytest tests/oracle -q
  - python scripts/t012_perf.py (共 9 次，见 TEST_RESULTS；最后 4 次为最终代码状态)
  - python scripts/t012_parity_report.py
  - python scripts/t012_perf.py (T012_PROFILE=1，一次，仅作瓶颈定位；门禁数以无 profile 运行为准)
EXIT_CODES:
  - pytest -q: 0
  - pytest tests/oracle -q: 0
  - t012_parity_report.py: 0
  - t012_perf.py (最终代码，4 次）: 0, 0, 0, 0（合计 6.82s / 6.99s / 7.22s / 7.25s）
  - t012_perf.py (gc 优化前，5 次）: 0, 0, 0, 0, 1（合计 9.54s / 9.14s / 8.91s /
    9.08s / 10.64s——第 5 次 10.64s FAIL，见 KNOWN_LIMITATIONS）
  - t012_perf.py (T012_PROFILE=1): 1（profile 膨胀，仅作瓶颈证据，非门禁数）
TEST_RESULTS:
  - 全量 pytest: 340 passed in 12.05s (exit 0；基线 325 + 新增 15 个批量路径测试）
  - Oracle 套件: 20 passed in 3.67s (exit 0)
  - 30 场景 Oracle parity: 30/30 PASS，最大绝对误差全部为 0.000e+00
    (tol 1e-12；与 T012 基线逐场景一致）
  - 性能门禁：最终代码 4 次连续 PASS——合计 6.82s / 6.99s / 7.22s / 7.25s
    （分段见下；峰值 RSS 971–991 MiB，基线 1639 MiB）
  - 确定性：PASS（500×10y 报告哈希 3 次全同，且与 T012 基线哈希
    ca700f35e2d69ea09f63f1155496355b0cedf376e5142abbd17b64b582db1e8d
    逐字相同——计算结果与修复前逐比特一致；40 证券 fixture 未重跑，
    因 t012_perf.py 只含 500×10y 确定性检查）
EVIDENCE_PATHS:
  - /tmp/fix_perf01_gate_final.log（最后一次门禁完整输出，未入仓）
  - 本文件（全部验收数字与退出码）
CHANGED_FILES:
  - src/universe_ghost/io/csv_loader.py
  - src/universe_ghost/core/membership.py
  - src/universe_ghost/core/portfolio.py
  - tests/unit/test_csv_io.py
  - tests/unit/test_portfolio_returns.py
  - tests/unit/test_universe_at.py
  - 00_control/TASK_HANDOFF_FIX-PERF-01.md (新增)
SHA256:
  - src/universe_ghost/core/membership.py: dc3d83ed4d061aca1d59479061073483e1b9e11476f7838f98e2942d9745973c
  - src/universe_ghost/core/portfolio.py: 9fdea28369013196df97a6ded35088a39f4dde278df9a7c384ada02c4bbc831c
  - src/universe_ghost/io/csv_loader.py: 53b760f92ca66e5fb269ef35222bec247d32e77fe03d1e60883d6ab53684bfb8
  - tests/unit/test_csv_io.py: 87aa028bc7e1ac79a8fcdc43312ec639ab55fd5fb1a1dcefab7fbfddfa8aa1ab
  - tests/unit/test_portfolio_returns.py: 198efc6ee0f5ec3d2090226e380fa680483e415ed3303083a9224f7500bdc88a
  - tests/unit/test_universe_at.py: 9aa555f83fb56fa16854bb2da9edf1a68c97110140833e5a30fb435799b7b5d3
KNOWN_LIMITATIONS:
  - 门禁余量：最终代码 4 次为 6.82–7.25s，余量约 2.8s；但本 VM 为共享 CPU，
    单次运行有抖动——gc 优化前 5 次中有 1 次达 10.64s（load 7.21s +
    analysis 3.21s，同时偏高，属 VM 争用，非代码回归；该次确定性仍 PASS，
    哈希与基线相同）。若协调员复验时恰逢 VM 繁忙，仍有小概率贴近门槛；
    建议复验跑 2 次取数。
  - 批量导入是“快速路径 + 逐行回退”设计：任何快速路径无法证明干净的
    文件（引号、NUL、孤 \r、长行、短行、非法值、重复键、超出行限、
    pandas 解析失败等）都走 verbatim 保留的原逐行加载器，结果与报错
    （文件/行/字段，不含原始值）与修复前完全一致。回退路径只影响异常
    文件的耗时，不影响正确性。
  - 快速路径的两个已知保守点（均有测试覆盖）：① 含引号的文件一律走
    慢速路径（pandas 与 csv 模块对引号内换行/未闭合引号的行号处理不同）；
    ② total_return 形如 "1_0" 的值 pandas 原生 float 解析拒绝，
    走慢速路径后仍按 float("1_0")==10.0 接受。
  - gc.disable() 只包在 load_returns_csv 的批量尝试外层，finally 中恢复；
    慢速回退路径与其它调用不受影响。引用计数仍正常工作，无泄漏；
    峰值 RSS 约 971–991 MiB（低于基线 1639 MiB）。
  - 未动 _calculate_series（任务限定 portfolio.py 仅改 _normalise_returns
    与索引调用点）；分析阶段 2.64–3.07s 中它占约一半，是剩余最大单项，
    若以后门禁收紧再另开任务卡。
  - 未用 to_json + validate_json 批量建模：实测 validate_json 8.4s 且
    double_precision 上限 15 会截断 float64 末位（已验证不等），故否决；
    模型改用与 model_construct 逐字段等价的 __new__ + object.__setattr__
    填充（已验证 __dict__、fields_set、extra、private 与 model_validate
    产物相等，model_dump 亦相等）。
ROLLBACK_COMMIT: 1b50d15ece917367dbcea18abed0b35f9d73f8af
STATUS: PASS (性能门禁达标；回归、parity、确定性全部通过）
```

## 改动说明（语义不变的三处优化 + 一处辅助优化）

1. **csv_loader 批量导入**（`_load_returns_csv_fast` /
   `_load_membership_csv_fast`）：pandas `read_csv`（文件路径，
   `total_return` 原生 float64，其余列 str，`keep_default_na=False`）
   + 向量化校验：日期正则 `^\d{4}-\d{2}-\d{2}$` +
   `date.fromisoformat`（拒非法日历日期与非零填充）、数值
   `isfinite` 且 `>= -1.0`、symbol Python `strip` 后非空、事件类型
   枚举、exit/interval 跨字段规则、重复键（returns 用 panel 长度
   比对、membership 用规范化键集合比对）。模型用
   `_construct_daily_return` / `_construct_membership_event`
   （`__new__` + `object.__setattr__`，与 `model_construct` 逐字段
   等价）经 `map` 批量构造。结构护栏：NUL、引号、孤 `\r` 直接回退；
   pandas 会静默丢弃超宽行字段，故用逗号总数
   `(rows + header) * (columns - 1)` 校验行宽（短行由值校验兜底回退）；
   行数上限、空文件、BOM、非 UTF-8、缺列、重列等均由原有慢速路径
   或前置检查处理，行为与修复前一致。
2. **membership 索引缓存**：新增 `IntervalIndex` /
   `build_interval_index` / `universe_at_indexed`；`universe_at`
   保持原签名与语义（内部改走一次建索引）；`analyse_static_vs_pit`
   每次分析建一次索引，快照 + 2608 天共 2609 次查询全部复用；
   `build_membership_timeline` 的逐日一致性检查亦复用同一索引。
3. **`_normalise_returns` 向量化**：已是规范化平铺面板
   （键为 `(date, str)`、symbol 已 strip 且非空、值为 int/float
   非 bool、有限且 `>= -1.0`）时，单次 `all(...)` 校验后复制并把
   int 拓宽为 float；其余形状（嵌套、datetime 键、待 strip 的
   symbol、bool/非法值）一律走原逐项规范化，报错不变。
4. **辅助优化**：`load_returns_csv` 的批量尝试外层暂停循环 GC
   （`gc.disable()` + `finally` 恢复）。实测批量建 1.3M 模型时
   GC 反复扫描新生代占 ~1.2s；暂停后 load 由 ~6s 降至 ~3.9s，
   峰值 RSS 不升反降（971–991 MiB vs 基线 1639 MiB）。

## 性能实测（500 证券 × 10 年，VM 实测，最终代码）

- 硬件：Linux 7.0.0-56-generic x86_64，AMD EPYC 9D25，4 vCPU，
  MemTotal 7.8 GiB，Python 3.12.3，主仓库 `.venv`。
- 数据集：与 T012 同一脚本、同一固定种子 20261211 程序合成
  （无真实行情）；2608 个交易日（2016-01-04→2026-01-01），
  1,304,000 行收益，737 行成员事件；
  membership SHA-256 前 16 位 `82fe78cc7ab44e9b…`，
  returns `f6b6e148c642189a…`（与 T012 基线一致）。
- 窗口 `[2016-01-04, 2026-01-01)`，快照日 `2025-06-02`，strict 模式。
- 分段耗时（无 profile，最终代码 4 次）：

  | 运行 | load_inputs | run_analysis | export_bytes | 合计 | 峰值 RSS | 门禁 |
  |---|---:|---:|---:|---:|---:|:---:|
  | 1 | 3.93s | 3.07s | 0.22s | 7.22s | 971 MiB | PASS |
  | 2 | 3.85s | 2.70s | 0.27s | 6.82s | 989 MiB | PASS |
  | 3 | 3.90s | 2.89s | 0.20s | 6.99s | 991 MiB | PASS |
  | 4 | 4.39s | 2.64s | 0.22s | 7.25s | 987 MiB | PASS |

  基线：load 18.12s → ~3.9–4.4s；analysis 6.38s → ~2.6–3.1s；
  导出 ~0.22s 不变；**合计 24.77s → 6.82–7.25s，门槛 ≤10s → PASS**。
- 分析结果与基线逐字相同：状态 READY，2608 天，静态 CAGR 0.109748，
  历史 CAGR 0.107460，CAGR gap +0.2288pp。
- gc 优化前同一代码（除 GC 外相同）5 次：9.54s / 9.14s / 8.91s /
  9.08s / 10.64s——第 5 次 10.64s FAIL（load 7.21s、analysis 3.21s，
  VM 争用所致抖动，确定性仍 PASS）。GC 优化后 4 次全部 ≤7.25s。

## 30 场景 Oracle parity 列表（逐场景，tol 1e-12，max_abs_err 全部 0.0）

与 T012 基线逐场景一致（READY 14、INCOMPLETE 15、
PARTIAL_COVERAGE 1），逐行输出见复验命令
`python scripts/t012_parity_report.py`（本任务未改该脚本，
未留存报告文件，数字以命令输出为准）。

## 确定性哈希（3 次运行）

- 500×10y 数据集，`run_analysis` + `report_hash` 3 次：
  `ca700f35e2d69ea09f63f1155496355b0cedf376e5142abbd17b64b582db1e8d`
  （3 次全同，且与 T012 基线哈希逐字相同）— **PASS**。

## 新增测试（15 个，均通过）

- `tests/unit/test_csv_io.py`（7 个）：快速/慢速路径逐字等价
  （returns 随机 112 行 + 边界值、membership 6 行含 strip/REENTRY/
  DELIST/闰日）；`1_0` 经回退仍接受为 10.0；18 位小数字面值
  精确往返；NUL 字节与原行为一致（csv 模块接受，保留在 symbol 内）；
  引号字段仍可加载；CRLF 行尾仍可加载。
- `tests/unit/test_universe_at.py`（3 个）：`universe_at_indexed`
  在 9 个边界日与 `universe_at` 结果一致；非法输入建索引报错；
  非索引入参报错。
- `tests/unit/test_portfolio_returns.py`（5 个）：`_normalise_returns`
  快速路径 int 拓宽为 float、10,000 项面板逐值一致、空白 symbol
  仍 strip、bool 值仍拒绝、datetime 键保持原样（走慢速路径接受）。

## 结论

T012 的性能门禁已达标：同一数据集、同一窗口、同一 strict 模式，
合计由 24.77s 降至 6.82–7.25s（4 次连续 PASS，余量约 2.8s），
峰值 RSS 由 1639 MiB 降至约 980 MiB；全量 340 测试、Oracle 20 测试、
30/30 parity（误差 0.0）、确定性哈希（与基线逐字相同）全部通过，
未放宽任何校验、未改任何计算结果、未碰禁改路径。
