# TASK_HANDOFF — P046 FIX-T013-01 审查修复（T013 发现 F-01～F-05、F-07、F-08）

```text
TASK_ID: P046-FIX-T013-01
PROJECT_ID: P046
BASE_COMMIT: ab9c284 (T001–T012 + FIX-DEMO-01 + FIX-T008-T009-01 + FIX-PERF-01 已合入)
GOAL: 修复 T013 独立审查的全部可修发现：F-01（P1）许可证扫描结果写入
  THIRD_PARTY_NOTICES.md；F-02 README/pyproject 过期状态；F-03 无 PYTHONPATH
  时命令失效；F-04 verify_release.py --strict 实现真实严格门禁；F-05
  artifacts 过期日志刷新；F-07/F-08 过期 docstring 与误导性注释。F-06
  （性能余量）不改代码，仅在性能报告中保留抖动记录并复跑两次复验。
INPUTS:
  - 主仓库 ~/workspace/p046-establishment/ (git, main, base ab9c284)
  - T013 审查报告 ~/workspace/p046-review-t013/REVIEW_REPORT.md（全文已读）
  - 主仓库 .venv（~/workspace/p046-establishment/.venv，Python 3.12.3）
ALLOWED_PATHS:
  - THIRD_PARTY_NOTICES.md（F-01：44 项许可证扫描结果）
  - README.md、pyproject.toml（F-02 描述；F-03 pytest pythonpath）
  - app.py（F-03：仅 sys.path 自举）
  - scripts/verify_release.py（F-04：--strict 真实严格门禁）
  - artifacts/test/pytest.log、artifacts/test/oracle.log、
    artifacts/test/run_demo.log、artifacts/test/parity_report.txt（F-05 刷新；
    parity_report.txt 重跑后与已提交内容逐字节相同，故无 diff）
  - artifacts/performance/performance.log、
    artifacts/performance/PERFORMANCE_REPORT.md（F-05 刷新）
  - tests/oracle/test_portfolio_parity.py（F-07：仅模块 docstring）
  - src/universe_ghost/core/portfolio.py（F-08：仅一处注释文字）
  - 00_control/TASK_HANDOFF_FIX-T013-01.md（本文件）
FORBIDDEN_PATHS:
  - 任何业务逻辑、算法、公式、校验规则、Oracle 代码与期望文件、
    domain/、synthetic/、io/、ui/、requirements.lock、
    .streamlit/config.toml、产品契约（均未修改；未删改任何测试断言）
OUTPUT_PATHS:
  - 00_control/TASK_HANDOFF_FIX-T013-01.md (本文件；副本已同步到主仓库同路径)
COMMANDS_RUN (worktree ~/workspace/p046-establishment-tfix13, branch p046-fix-t013,
  均用主仓库 .venv，不设 PYTHONPATH):
  - python -c "import app"
  - python -m pytest -q
  - python -m pytest tests/oracle -q
  - python scripts/t012_parity_report.py
  - python scripts/run_demo.py
  - python scripts/t012_perf.py (两次，见 TEST_RESULTS)
  - python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8502
    + curl http://127.0.0.1:8502/ (F-03 验收)
  - python scripts/verify_release.py --strict (提交后在干净树上跑，
    见 TEST_RESULTS 末条)
  - python scripts/verify_release.py (非 strict，基础门禁对照)
EXIT_CODES:
  - import app: 0
  - pytest -q: 0
  - pytest tests/oracle -q: 0
  - t012_parity_report.py: 0
  - run_demo.py: 0
  - t012_perf.py: 0, 0（两次）
  - streamlit + curl: HTTP 200
  - verify_release.py --strict: 0（提交后干净树上跑）
  - verify_release.py (非 strict): 0
TEST_RESULTS:
  - F-01 许可证核对（亲自核实，非抄 T013 报告）：已安装发行元数据
    （importlib.metadata，License-Expression / License 字段 / classifiers）
    逐项核对 requirements.lock 44 项：44/44 已安装且版本与 lock 逐项
    相等，0 缺失，0 版本不符。分布：MIT 19、BSD-3-Clause 11、
    BSD-2-Clause 2、Apache-2.0 7、MPL-2.0 1、BSD（classifier）2、
    MIT-CMU 1、PSF-2.0 1。无 GPL/LGPL/AGPL/SSPL 或其他不兼容许可证，
    44 项全部 cleared for release。numpy 复合表达式与 packaging
    的 OR 表达式均按原文逐字记录。结果已全部写入
    THIRD_PARTY_NOTICES.md（含每包名称、冻结版本、许可证、元数据来源）。
  - F-02：README Status 段已改写为真实交付状态（功能、343 测试、
    性能 7.11s、运行方式、--strict 门禁）；pyproject 描述去掉
    skeleton 字样；版本号等其他字段未动。
  - F-03 无 PYTHONPATH 验证（全新 shell，不设 PYTHONPATH）：
    `python -c "import app"` 成功；`python -m pytest -q` 343 passed；
    `python -m streamlit run app.py` 启动后 curl HTTP 200。
    实现：pyproject [tool.pytest.ini_options] 加 pythonpath=["src"]；
    app.py 顶部加 src 路径自举（只插 sys.path，不改业务逻辑）。
  - F-04：verify_release.py --strict 现为 10 项真实检查（必需文件；
    gatherUsageStats=false 且只绑 127.0.0.1；notices 无占位且覆盖
    lock 全量；T000 去重证据包完整（SOURCE_MANIFEST.csv 的 SHA-256
    与 SHA256SUMS.txt 记录一致；该清单是 P0003 AlphaSentinel 的源
    清单，仅作 T000 去重证据，不是 P046 文件清单，故不核对其所列
    路径是否存在）；git 树干净；全量
    pytest 退出 0（不再接受 exit 5）；Oracle 套件单独通过；30/30
    parity；run_demo 退出 0 且报告含 17 个必需字段、schema 为
    universeghost.report/v1；perf 门禁 TOTAL ≤10s 且确定性通过）。
    任一检查失败即退出 1 并列出失败项。非 strict 模式保留原有
    基础检查（pytest exit 0 或 5）。
  - F-05 刷新后数字（本轮实测）：pytest 343 passed in 16.58s；
    Oracle 20 passed in 3.81s；parity 30/30 PASS，worst max_abs_err
    0.000e+00；run_demo 退出 0，报告哈希
    aa2f91a76af85bb00692cc45c1e9227b0f01bc661147e054e61f8e4a54891fc0
    （与 T013 记录逐字相同）；perf 两次 6.89s / 7.11s，均 PASS，
    确定性哈希 ca700f35e2d69ea09f63f1155496355b0cedf376e5142abbd17b64b582db1e8d
    （与 T012 基线逐字相同），数据集 SHA 与基线一致
    （membership 82fe78cc…，returns f6b6e148…）。
    PERFORMANCE_REPORT.md 已更新为 PASS 实测值，并保留 F-06 抖动记录。
  - F-07：test_portfolio_parity.py 模块 docstring 已更新为当前状态
    （生产 parity 已实现并 import 生产模块；不再称“不存在”）。
  - F-08：portfolio.py _calculate_series 的注释已修正——写明当
    members 非空但全部无 eligible 收益时，missing-detail 条目已在
    上方 `if missing:` 分支记录，只有空成员日才不产生条目。
    只改注释文字，行为未动。
  - verify_release.py --strict（提交后干净树上跑）：PASS，10/10 检查
    通过，退出 0。非 strict 基础门禁：PASS，退出 0。
  - 修正记录：第一次 --strict 运行（commit 1c77619 后）以 9/10 失败，
    唯一失败项是本任务初版的 source-manifest 检查——它误把
    00_control/t000/SOURCE_MANIFEST.csv 当作 P046 文件清单核对所列
    路径是否存在；实际该清单是 P0003 AlphaSentinel 的源清单，仅作
    T000 去重证据（见 T000_DEDUP_RECORD.md），其所列路径本就不应
    存在于本仓库。已把该检查改为证据包完整性核对（CSV 格式合法、
    SHA-256 与 SHA256SUMS.txt 记录 a196f909… 一致），其余 9 项未动；
    修正后重新提交并重跑 --strict，10/10 通过。初版错误检查的失败
    是门禁实现本身的误判，不是产品问题。
EVIDENCE_PATHS:
  - /tmp/p046-fix-t013-license-scan.py（许可证扫描脚本，元数据直读）
  - /tmp/p046-fix-t013-licenses.jsonl（44 项原始元数据输出）
  - /tmp/p046-fix-t013-perf-run1.log（第一次 perf 运行，6.89s）
  - /tmp/p046-fix-t013-streamlit.log（streamlit 启动日志，HTTP 200 已验证）
  - artifacts/test/pytest.log、artifacts/test/oracle.log、
    artifacts/test/parity_report.txt、artifacts/test/run_demo.log
  - artifacts/performance/performance.log、
    artifacts/performance/PERFORMANCE_REPORT.md
  - 本文件（全部验收数字与退出码）
CHANGED_FILES:
  - THIRD_PARTY_NOTICES.md
  - README.md
  - pyproject.toml
  - app.py
  - scripts/verify_release.py
  - artifacts/test/pytest.log
  - artifacts/test/oracle.log
  - artifacts/test/run_demo.log
  - artifacts/performance/performance.log
  - artifacts/performance/PERFORMANCE_REPORT.md
  - tests/oracle/test_portfolio_parity.py
  - src/universe_ghost/core/portfolio.py
  - 00_control/TASK_HANDOFF_FIX-T013-01.md (新增)
SHA256:
  - THIRD_PARTY_NOTICES.md: 9cf815e0b583313cb81a6d6de7c67341d26bdcc34217afa689f0e00c314ea5ac
  - README.md: f57c0ecce24aa3e7a0377497a80373da891c1e7563df7a21941749f31b45e40f
  - pyproject.toml: b597bbdec138fa19d9a8c3fd6481335ec86e62cdd10948499f4495b2da81660a
  - app.py: 81115a3e25767376537886fcd27cfe3c50c92ca808978ebeaccd165125a9c043
  - scripts/verify_release.py: 2852886a92009dbaf04dbaada3340055d1b5022dd09192bd55cb7e283bfcfad6
  - artifacts/test/pytest.log: 1f392de6a1eda61e600b03aee2795931eb367078f807552be693d4e802c31c38
  - artifacts/test/oracle.log: 2ee667a262098ae990978cf3043a4abce25989c2446dcb6e89b45641fc051cb2
  - artifacts/test/run_demo.log: 7534e604ead042b96aae13728036d9aa7653e85ba0a8f8112247e997620047d7
  - artifacts/performance/performance.log: 08734606e05fefceabe5b55e686e53b188634b49adda0bfdff21c8d86545463f
  - artifacts/performance/PERFORMANCE_REPORT.md: e142d62097fcce32db71b9493874558fc226511e7c68c9de6aaa19e500acccac
  - tests/oracle/test_portfolio_parity.py: 8b5eba6e8a79cd94a2845dd185abeb955cf89883f110bf948ac026481859519f
  - src/universe_ghost/core/portfolio.py: eb2ae0154d49d58ebdc2e8c877cbc42c534c28e4be8ca5a8f5c647ca21833a25
KNOWN_LIMITATIONS:
  - 许可证扫描的依据是已安装发行元数据声明，未逐包审读 LICENSE
    全文；文件内已如实注明此边界（与 T013 §4 的核查口径一致）。
  - 性能门禁余量约 2.9s（7.11s vs 10s）。F-06 抖动记录已写入性能
    报告：修复前曾有一次 10.64s 越线；修复后 6 次运行
    6.82–7.25s 全部通过。单次越线且确定性哈希不变时按既有判定
    记环境抖动并重跑，不放宽门槛。
  - artifacts/test/parity_report.txt 重跑后与已提交内容逐字节相同，
    故本次无 diff；内容本身已是最新（30/30 PASS，误差 0.0）。
  - run_demo.py 默认写 artifacts/demo/（3 个导出文件）；该目录未入
    仓（FIX-DEMO-01 同样未提交），本次运行后已删除，git 树保持干净；
    demo 日志与报告哈希已记入 artifacts/test/run_demo.log。
  - T013 报告 §3.e 的 ULA 瞬时记录 caveat 未动（与本修复无关，留待
    T014 归档时保留原文）。
ROLLBACK_COMMIT: ab9c284
STATUS: PASS
```

## F-01 许可证核对明细（亲自核实）

方法：`/tmp/p046-fix-t013-license-scan.py` 用 `importlib.metadata`
读取主仓库 `.venv` 中 44 个已安装发行版的 `License-Expression` /
`License` 字段 / `License ::` classifiers，并逐项比对
`requirements.lock` 的冻结版本。结果：44/44 已安装、版本全等、
0 缺失；分布与 T013 §4 逐项一致（MIT 19、BSD-3-Clause 11、
BSD-2-Clause 2、Apache-2.0 7、MPL-2.0 1、BSD classifier 2、
MIT-CMU 1、PSF-2.0 1）；无不兼容许可证。原始输出见
`/tmp/p046-fix-t013-licenses.jsonl`。

## F-04 --strict 门禁设计

10 项检查全部在 `scripts/verify_release.py` 内实现并逐项打印
PASS/FAIL；任一失败即退出 1 并列出失败项名。git-clean 检查要求
提交后的干净树，因此本任务的验收跑在提交之后；notices 检查除
占位词外还逐项核对 lock 的 44 个包名是否出现在文件中；demo 检查
用临时目录跑 `run_demo.py`，不污染 `artifacts/demo/`；perf 检查
直接以 `t012_perf.py` 的退出码为准（TOTAL ≤10s 且确定性通过才为 0）。

## 结论

T013 的 8 项可修发现（F-01～F-05、F-07、F-08）已全部修复并实测
验证：许可证 44 项亲自核对无不兼容；无 PYTHONPATH 时 pytest /
import app / Streamlit HTTP 200 全部通过；--strict 门禁 10/10 通过；
artifacts 全部刷新为本轮实测值（343 测试、perf 7.11s、parity 30/30、
demo 哈希与 T013 记录逐字相同）；未改任何业务逻辑、测试断言、
Oracle 代码与期望文件。
