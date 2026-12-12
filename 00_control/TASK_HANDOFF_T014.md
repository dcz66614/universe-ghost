# TASK_HANDOFF_T014 — P046 冻结、打包与归档

| 项目 | 内容 |
|---|---|
| TASK_ID | P046-T014 |
| PROJECT_ID | P046 UniverseGhost，SPEC 1.0.0 |
| 输入 commit | 主仓库 `~/workspace/p046-establishment/` HEAD `5a2f265`（FIX-T013-01 已合入；T013 复核 PASS，P0 0 / P1 0，报告见 `~/workspace/p046-review-t013-recheck/RECHECK_REPORT.md`） |
| 计划依据 | `~/workspace/verify/p046/IMPLEMENTATION_PLAN.md` §7 T014（line 539）与 §14 发布清单（line 681）；PROJECT_BOOK.md 1.0.0 为唯一产品契约 |
| Drive 文件夹 | `P046-universeghost`，id `1PLmNi72RtZoUFuahNsgVNalyczGWXzdX`（平铺根目录，四份规格已归档） |
| 工作方式 | 全新独立会话；从 base commit `5a2f265` 建独立 git worktree `~/workspace/p046-establishment-t014`，分支 `p046-t014`；做完先在 worktree 内验收，提交后由协调员核验再合入 main。不要直接改主仓库。 |

## 任务

按计划 §7 T014 + §14 形成可发布的源码、依赖、测试、证据和审查包：

1. **核对发布文档**：`README.md`、`THIRD_PARTY_NOTICES.md`（44 项许可证已由 T013 复核逐项核过，不得改动其结论）、MIT `LICENSE` 与仓库文件一致；运行说明准确（无 PYTHONPATH 即可跑，T013 已验证）。
2. **冻结打包**：在发布包目录 `P046-universeghost/`（按 §14 结构：01_project_book、02_implementation_plan、00_control、03_tasks、04_source、05_tests、06_reviews、07_evidence、08_release、09_references）内生成：
   - `04_source/source.zip` + `SHA256SUMS.txt` + `FILE_MANIFEST.csv`（逐文件清单，含 SHA-256 与字节数）+ `GIT.bundle`（完整冻结 commit 的 bundle）。
   - `08_release/release_manifest.json`（与 P043/P044 同类文件格式一致：文件数、总字节、zip SHA、commit）。
   - `06_reviews/REVIEW_INDEX.md` + 分批 `REVIEW_PACK_XX.md`：审查包必须覆盖全部源码文件原文（GPT 终审要逐文件读，不能只看文件名；包按大小分批，每包可独立粘贴/读取）。
   - `05_tests/`：真实日志——全量 `pytest.log`（343 passed）、`oracle.log`（20 passed）、`performance.log`（见第 3 条）、`e2e/`（E2E 日志与截图）。
   - `07_evidence/`：`screenshots/`（UI 截图，复用 artifacts/e2e/ 已验证的截图并注明来源与复核）、`demo/`（run_demo 输出与报告哈希）、`network/`（外部请求 0 的证据：浏览器层 CDP 记录 + 说明）、`run_logs/`（verify_release --strict 日志等）。
   - `09_references/`：立项来源、去重报告（T000 记录要点）、参考文献。
   - `00_control/`：FACTORY_INDEX_ENTRY.md（P046 登记已存在，只放条目副本，不要重复登记）、ENVIRONMENT.md、TASK_BOARD.md。
3. **性能复跑（F-06 处置）**：在冻结候选上把性能测试（500 证券 × 10 年，`scripts/t012_perf.py`）亲自跑两次，两次都 ≤10s 才算通过，并记录确定性哈希与基线 `ca700f35…b1e8d` 一致；若某次 >10s，如实记录并停下报协调员，不要硬凑通过。
4. **验收命令（worktree 内亲自跑，退出码必须为 0）**：
   ```bash
   python -m pytest -q
   python scripts/verify_release.py --strict
   ```
   另核对：`python scripts/run_demo.py` 报告哈希与已记录的 `aa2f91a7…91fc0` 一致；Oracle parity 30/30（`scripts/t012_parity_report.py`）。
5. **Drive 归档**：把 §14 结构完整上传到 Drive 文件夹 `1PLmNi72RtZoUFuahNsgVNalyczGWXzdX`（子目录按 §14 命名；Drive CLI 建目录不可靠，建完必须核对）。上传后逐文件回读核对：Drive 上大小 + MD5 与本地逐项一致（`drive files update --upload` 可能静默 no-op，只看返回不算数，必须 list 核对）。记录每个归档文件的 Drive id、大小、MD5。
6. **提交**：worktree 内 git commit（消息 `P046-T014: freeze, package and archive (review pack + evidence)`），保持工作树干净。

## 禁止

- **禁止修改冻结 commit 的业务源码**（src/、app.py、tests/ 断言、fixtures、Oracle、requirements.lock、.streamlit/config.toml）。只允许改发布文档、打包脚本和发布目录。源码若发现问题，停下报协调员，另开修复任务，绝不顺手改。
- 不要自己发 GPT、不要建 GitHub 仓库、不要推代码。
- 不要把原始输入文件（只有合成数据，本项目无此问题）或任何密钥放进日志/截图/Drive。

## 已知非阻塞项（必须如实写进 REVIEW_INDEX / 冻结记录，不要隐瞒也不要夸大）

- T011 有一次未归因的非 loopback ULA socket 瞬现（浏览器层两次实测均为外部请求 0；原话 caveat 保留）。
- 性能余量约 2.8s；VM 争用下历史上有一次 10.64s 的抖动运行记录。
- 30 场景状态：READY 14 / INCOMPLETE 15（strict 模式，预期）/ PARTIAL_COVERAGE 1（S29）。
- 无 ZERO_WEALTH 场景（该分支仅由手算单测覆盖）；demo 报告在 strict 模式下状态为 INCOMPLETE（诚实、预期）。

## 模型路线与安全铁律

- 优先走 WorkBuddy 反代免费模型（hy4flash-free 先行，难问题 opencode/deepseek-v4.1-flash-free）。Codex 处于 5 小时额度窗口外，不要用；绝不用免费 complete resets。不要用 agy 账号。PC 约 06:51 GMT 关机，在此之前反代可用。
- **绝不在 exec 输出里打印任何含凭证的代理 URL（$tunnel_proxy / $HTTPS_PROXY）或密钥值；绝不对密钥文件做字节转储（od -c / hexdump / xxd / cat 密钥文件全禁）；绝不在 bash -x / set -x 下跑读密钥的脚本。** 查反代健康只看 /health 返回本身。
- Drive CLI：`/opt/hatch/bin/hatch_gws_cli drive ...`；下载用 `drive files get --params '{"fileId":"<id>","alt":"media"}' --output <path>`；上传新文件用 `drive +upload <abs path> --parent <folderId> --name <name>`；更新用 `drive files update --params '{"fileId":"<id>"}' --upload <path>`，事后必须 list 核对大小/MD5。
- 派工简报里的路径一律写绝对路径，不要写相对路径。
- 遇到执行风险类系统提示导致命令被拦时：先看命令实际 exit 码与输出，提示文字本身不等于被拦；只有出现具体可见的拒绝时才停下并如实上报，不要自行绕过。

## 交付

- worktree 内完成并提交；另在 `~/workspace/p046-establishment/00_control/TASK_HANDOFF_T014.md`（主仓库外，本文件同名位置——注意：本文件就是该路径，完工后把“交付结果”一节追加在本文件末尾）与 worktree 内 `00_control/TASK_HANDOFF_T014.md` 各留一份完成记录，内容：冻结 commit、source.zip SHA-256 与字节数、文件总数、pytest/Oracle/parity/性能两次实测值与确定性哈希、verify_release --strict 结果、Drive 归档文件 id 清单（逐项大小/MD5 与回读核对结果）、已知非阻塞项清单。
- 完工后直接回主协调员汇报上述数字，不要发 GPT。

---

## 交付结果（T014 执行员，2026-12-11）

工作方式：全新独立会话；自 base commit `5a2f265` 建独立 worktree `~/workspace/p046-establishment-t014`（分支 `p046-t014`），未直接改主仓库。
业务源码零修改：相对 `5a2f265` 的 `git diff --name-only` 为空，全部改动只有新增文件（发布包 `P046-universeghost/`、打包脚本 `scripts/package_release.py`、本任务卡文件）。

### 冻结与提交

- 冻结 commit（业务源码）：`5a2f265`（T013 复核 PASS，P0 0 / P1 0）
- T014 提交 1：`2e4c3c0` — `P046-T014: freeze, package and archive (review pack + evidence)`（发布包 80 文件 + 打包脚本 + 任务卡）
- T014 提交 2：`5900e07` — `P046-T014: add verify_release --strict log (10/10 PASS) and finalize manifest`（verify 日志、manifest 定稿、03_tasks 内 T014 任务卡副本）
- 本交付记录为第 3 个 T014 提交的内容（仅改本文件）；提交哈希见协调员汇报。
- 工作树状态：提交后 `git status --porcelain` 为空。

### 发布包 `P046-universeghost/`（§14 结构，10 个子目录，18 个 Drive 文件夹）

- 文件总数：**82 个文件**，合计 4324506 字节（本地实测；含 10 个审查包、7 张截图、全部日志与证据）
- `04_source/source.zip`：**1,268,277 字节**，SHA-256 `286ccf5bee068fa7b54032eb51e2a0366ade4a50d003c7b09f8d771526997a8f`，含 107 个文件（= `git archive 5a2f265` 的全部 tracked 文件，逐文件比对一致）
- `04_source/FILE_MANIFEST.csv`：107 行，SHA-256 `30ed8b7ef3dad4b0b36e4f9cce9d1ea1c2c8b0fa0d54b48cdd8f50b97d215cf7`
- `04_source/GIT.bundle`：1,181,272 字节，SHA-256 `b970c1a9bc705be31512e3695ef1f5b362738a12d39b2c81db4f9867a7504e7f`，`git bundle verify` OK，含 `refs/heads/main` = 5a2f265
- `04_source/SHA256SUMS.txt`：3 条记录，与上述三文件逐项一致
- `08_release/release_manifest.json`：与 P043/P044 同类文件格式一致（frozen_source_commit / freeze_docs_commit = 5a2f265；gates、zip、manifest、bundle、review_packs、third_party_notices、known_limitations）
- 审查包：`06_reviews/REVIEW_PACK_01.md` … `REVIEW_PACK_10.md`，共 **48 个源码文件原文**（app.py、scripts 4 个、src 18 个、tests 22 个，另含 pyproject.toml、requirements.lock、.streamlit/config.toml），579,473 字节、15,771 行；独立校验脚本逐包解出 48 个文件，与仓库文件逐字节一致、SHA-256 与 REVIEW_INDEX.md 一致（空 `__init__.py` 的边界情况已修好并重验通过）
- 第三方许可证：44 项（MIT 19、BSD-3-Clause 11、BSD-2-Clause 2、Apache-2.0 7、MPL-2.0 1、BSD classifier 2、MIT-CMU 1、PSF-2.0 1），无不兼容许可；T013 复核已独立重扫 44/44，结论未改动

### 验收实测（worktree 内亲自跑，无 PYTHONPATH，Python 3.12.3）

- `python -m pytest -q`：**343 passed in 21.19s**，退出码 0
- `python -m pytest tests/oracle -q`：**20 passed in 4.31s**，退出码 0
- `python scripts/t012_parity_report.py`：**30/30 scenarios PASS** （tol 1e-12，worst max_abs_err 0.000e+00）；场景状态 READY 14 / INCOMPLETE 15 / PARTIAL_COVERAGE 1（S29）；输出与已提交 artifacts/test/parity_report.txt 逐字节相同
- `python scripts/run_demo.py`：退出码 0，报告哈希 `aa2f91a76af85bb00692cc45c1e9227b0f01bc661147e054e61f8e4a54891fc0` （= 基线 `aa2f91a7…91fc0`）；静态财富 1.133988818084452、PIT 财富 1.170475760316783、CAGR 差 −1.6337 pp、覆盖率 95.3785%、状态 INCOMPLETE
- 性能 `scripts/t012_perf.py`（500 证券 × 10 年，两次亲自跑）：**第 1 次 7.05s PASS / 第 2 次 7.26s PASS**（门禁 ≤10s）；确定性哈希两次均为 `ca700f35e2d69ea09f63f1155496355b0cedf376e5142abbd17b64b582db1e8d`（= 基线 `ca700f35…b1e8d`）；数据集 SHA membership `82fe78cc…` / returns `f6b6e148…` 与基线一致
- `python scripts/verify_release.py --strict`：**退出码 0，PASS --strict（10/10 检查）**，在提交 1 的树上跑（内嵌 perf 6.95s，确定性哈希一致），日志见 `P046-universeghost/07_evidence/run_logs/verify_release_strict.log`；最终树（提交 2）上又重跑一次确认：退出码 0，10/10 PASS（内嵌 perf 7.43s）

### Drive 归档（文件夹 `P046-universeghost`，id `1PLmNi72RtZoUFuahNsgVNalyczGWXzdX`）

上传方式：`/opt/hatch/bin/hatch_gws_cli drive +upload`（逐文件）；文件夹用 `drive files create` 建（建完 list 核对）。核对方式：上传后逐文件 list 回读，Drive 侧 size + md5Checksum 与本地逐项一致才算 VERIFIED；另把 `04_source/source.zip` 从 Drive 下载回读，SHA-256 与本地逐字一致（`286ccf5b…997a8f`，1,268,277 字节）。**82/82 文件 VERIFIED，失败 0。**
原有 6 个 T000 文件（4 份规格 + SPEC zip + FACTORY_INDEX_ENTRY.md）未动。

#### 文件夹 id（18 个）

- `00_control` → `1ZOROhRRuiorBrsa4YqrJS2W3yTFVSW8B`
- `00_control/ADR` → `1OJpB2MbGLTG5zVXu2VbCbiqFEhAds_8F`
- `01_project_book` → `1T2VfDp2qYG2F_nl3wSM7cJlel-fTYpIU`
- `02_implementation_plan` → `1376-b8ar9aG8uig2FqQA4UTE-kXSNgEV`
- `03_tasks` → `1bFWLDldFnid06sMs2KVAm_mOO58Qa0Tv`
- `03_tasks/REVIEW_TASKS` → `1EgUaPyU97C-nRFy7B9FfO193-vT7NHCn`
- `03_tasks/TASK_HANDOFFS` → `14sEiyQwSen8Ui3AI8RaIIzHgug0OiS6C`
- `04_source` → `15psTdfFE8tk3jI2WQJ0zOnQ32Yx1NqhL`
- `05_tests` → `13CFPFrXFWQCgJ99r1CPPsww7V5s954zP`
- `05_tests/e2e` → `1-g0p8VVT0nObAzUR7-Yj6iWPlWRPhvsP`
- `06_reviews` → `1ZIN1D89ZgttGFcHbukzvPrXpA2lI8Xlt`
- `07_evidence` → `17OIxqexKnkTU-txSqq4HSIIsmmZxQLGw`
- `07_evidence/demo` → `17Wo-Q9hMsv7tqYNNMbiBLIiTDPzUq7cr`
- `07_evidence/network` → `1OGxIpxQl4IKxCX8WSyjGtUpAutZyFAdZ`
- `07_evidence/run_logs` → `1h0rZQJrz_ejxl89wmZnewA4kvkNIcy24`
- `07_evidence/screenshots` → `1ldexanKoTKv8t3tJfFKGKiZPhRqXxCVm`
- `08_release` → `1PX0dqbRHN8-oiQ-g4D1qkDs3KifzLmlZ`
- `09_references` → `1gpTVqdPkpW7wySzCe7Ween9n4UM1-mRC`

#### 文件 id 清单（逐项：Drive 路径、大小、MD5、Drive id、回读结果）

- `00_control/ADR/README.md` — 324 B — MD5 `41dfb6a6b60d8f9af33dd5e283062e18` — id `1eeBTEMqlYIRwAquYIcB5wWqTH5yYvF75` — 回读 VERIFIED
- `00_control/ENVIRONMENT.md` — 3908 B — MD5 `7ba430c709bf9ae69210e4f6bf325f08` — id `1fSye3x4tYqRGpJn0FnpW0mO8M4U0lLOU` — 回读 VERIFIED
- `00_control/FACTORY_INDEX_ENTRY.md` — 1179 B — MD5 `b83783619608856da73e1b2dbb2b1d05` — id `1Wa3s70QWCU1xHNjQapQ43feGuCZVjUv-` — 回读 VERIFIED
- `00_control/TASK_BOARD.md` — 1969 B — MD5 `bb4f3dc7ae24fa213d512f090296ec63` — id `1rKOuWKlc81mUr6SM7MNZiZqnFMXNGI2C` — 回读 VERIFIED
- `01_project_book/PROJECT_BOOK.docx` — 57245 B — MD5 `b2c4d257bcf3f7fe0a444a4372ace939` — id `1QxVoiuE89o1FtcYNHnn_X2LQugXrKnqE` — 回读 VERIFIED
- `01_project_book/PROJECT_BOOK.md` — 31331 B — MD5 `cff3f4db957af7d21cf6929e6d807a48` — id `17sl1aHP2odAP27iLQgeQ6eXJGEY5zTyN` — 回读 VERIFIED
- `02_implementation_plan/IMPLEMENTATION_PLAN.docx` — 58729 B — MD5 `9365bd661084cf237935bc41a13126d2` — id `1F6Eh_sT-gRLS0txnU3FuufsqgXI6g5I6` — 回读 VERIFIED
- `02_implementation_plan/IMPLEMENTATION_PLAN.md` — 35578 B — MD5 `35eff2f418a4d5c5ef2e91bf113ec598` — id `1sCMB0RTmxec9LxkmsT8nPGZOr6yj9mwE` — 回读 VERIFIED
- `03_tasks/REVIEW_TASKS/README.md` — 601 B — MD5 `11778478776b2256b0604a2b11a75917` — id `15rkKSyog8Nu0iQaiMmQnQB7yDuoL_1PH` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_FIX-DEMO-01.md` — 7919 B — MD5 `a6dc1d984d0b306e5a40979d30b1bea2` — id `1PbpeHx7OgboHzoz_7Wbgb2B0EzX2KF5s` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_FIX-PERF-01.md` — 12702 B — MD5 `b80220533fc9f18c007482fd0d335501` — id `1LlnupgO6HKi88QLhOk_Ib3ool9e5ksT4` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_FIX-T008-T009-01.md` — 6055 B — MD5 `b80fe51ac696bcca46ce09a1c02dae60` — id `1BE91QT-D05j8VjGd6gIFaPTpCZ4cnr4S` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_FIX-T013-01.md` — 12021 B — MD5 `b3afa7940931089abfe0039fbab24efe` — id `1QQkr0ajY1yqwjzB8Fe_TJg67RtnnmwmJ` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T001.md` — 8953 B — MD5 `16e5ef5c219343fab04225e86a389b9d` — id `1s9GcKN_3oxIF-kXcdU5mmVM4V3UPw1LE` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T002.md` — 9759 B — MD5 `6f76ccff4cbf93c50b08d5fed0792ca1` — id `1QbSfu1iYCdk1_kiM3ERFRI-hTXbsAMYF` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T003.md` — 4399 B — MD5 `a3ccf21270364d7c4bde0a67a01fd743` — id `1EwvryxIm5vJNpTjzJGmQktevg73Ff5gn` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T004.md` — 4858 B — MD5 `422bbca53b7ef9ef406101e167475378` — id `1odwgtiJAo7iSuObd0mu--FKbVSmSkmL-` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T005.md` — 7725 B — MD5 `e1975bec9cb88a178e7f1e608452d772` — id `1GsfP-eygx1g7_hPw5tAvwQPZp-NYoyq8` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T006.md` — 8351 B — MD5 `5fef3302971ecbd3e5338f96a1cab85c` — id `1OdEC_0TQKG-4C1h-Rb8VmoOFfsZ6FVMf` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T007.md` — 10009 B — MD5 `0bfc7a4d1c509958a2163d1b1e8edaed` — id `1HJn5GFHF-HZAzsAzl8nveY7mLEb-_bip` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T008.md` — 8181 B — MD5 `be177aba32423cc4007dd763d040ad69` — id `1e34_vEodTymgeo80nBmAlXX1MW4FvJxL` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T009.md` — 9516 B — MD5 `7bf6cdedb06b03b3254cb4227736ed82` — id `1JTtHm7eO1EbY-Pk2OyvDznact8lMO3jJ` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T010.md` — 11448 B — MD5 `132a2054d32bf57510affcdcb5f9920f` — id `17DcoGfkPyFxizFT-OuK0I_fv4HI7oSWO` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T011.md` — 10682 B — MD5 `6fcfd4451ff83fe0bd43f7bf06ab2400` — id `1lLGQ-Y1EkOtFq0f_AP4Ng4Y5vllyBFP0` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T012.md` — 10331 B — MD5 `a1ad2c50e13c10f155d3aad16568b172` — id `1pl5kjFQ9oHmcAyKXa7hAzla7EAJ2Kdhg` — 回读 VERIFIED
- `03_tasks/TASK_HANDOFFS/TASK_HANDOFF_T014.md` — 6960 B — MD5 `c71f9a32f802877a85901db424adb799` — id `16h1CvNpDYhTZ7-O66N_5k4-BqzX67ib2` — 回读 VERIFIED
- `04_source/FILE_MANIFEST.csv` — 11038 B — MD5 `3a521980088d57c8cc002be32efcafb7` — id `1siyfZ9UwtTR65PPQKdzadS-y4uYE99vT` — 回读 VERIFIED
- `04_source/GIT.bundle` — 1181272 B — MD5 `c73c2480f4eb89ecdf81c9d7d6e3af25` — id `1bi2xuSZ_dvLprJmzMZyEWIK9zlrCVirN` — 回读 VERIFIED
- `04_source/SHA256SUMS.txt` — 238 B — MD5 `3338396dec2a0cff41873ad2ba9d0ba8` — id `1dMDLyItticdSOgwqvsHb6Cf8bp38-AKf` — 回读 VERIFIED
- `04_source/source.zip` — 1268277 B — MD5 `948385cba0c422ba60d9c2e68a490bb9` — id `1IAGtxoflmxs4oHU6Nc-vJpAlKbQk1DED` — 回读 VERIFIED
- `05_tests/e2e/browser_console.txt` — 22 B — MD5 `b97c137ab0aaab022a871e07a10ab4ca` — id `13q12BcM-ZhQkO-pAusm8uRRffXGedfK6` — 回读 VERIFIED
- `05_tests/e2e/browser_exceptions.txt` — 19 B — MD5 `167496c52b050a89b7cf33f22a9908c5` — id `1v2gxQ8MQBmxjC6ZK-GzO9dF-hH520_8e` — 回读 VERIFIED
- `05_tests/e2e/browser_network_requests.txt` — 7661 B — MD5 `49d370fb22dc5b1c90cac8625d1a629a` — id `1dQEKl8hVep0VjHqWtTx9HOxJCIfPrRns` — 回读 VERIFIED
- `05_tests/e2e/chromium.log` — 2552 B — MD5 `1596e71d06a874ffc7bdc23c4fbc63a1` — id `1Z9IXJuRsooY1SM2sFr1jlV6tz3sx63si` — 回读 VERIFIED
- `05_tests/e2e/live_verification.log` — 724 B — MD5 `5ac177f7a1fdb77e9d0315aa25856faa` — id `1zyfOWv516MFLnseWCMYJl4qBSXHyy0G9` — 回读 VERIFIED
- `05_tests/e2e/live_verification_summary.json` — 383 B — MD5 `206575d168e67268b952620c7ed889a2` — id `1pEhTz7gnUCM8cb61_vwtSXUdbe1VRjvC` — 回读 VERIFIED
- `05_tests/e2e/page_text_after_run.txt` — 4081 B — MD5 `fa11782ec636f41ae57de8ac78b778f3` — id `1IgMjxgSqsiUNakjh1vM0SZLzv_7VZta7` — 回读 VERIFIED
- `05_tests/e2e/socket_monitor.json` — 128 B — MD5 `7a9a7e571aa02f248d7fc57574a4f8b9` — id `12UBWE1bcsTN9Q7yzfoLfMxSIwM1QeRQ2` — 回读 VERIFIED
- `05_tests/e2e/streamlit_run.log` — 1142 B — MD5 `67d720c5b50050ad86bf42a763563dcb` — id `1BFqyJRUST6jfS0yoh1uKRchiQFeO5bVx` — 回读 VERIFIED
- `05_tests/oracle.log` — 99 B — MD5 `a68cd9dc64fd1c90499fcfaac672aa71` — id `1DshU55vDiwQ1XWHL2g9_AhISyP1nvro_` — 回读 VERIFIED
- `05_tests/parity_report.txt` — 2184 B — MD5 `cc6315d8fa8422f71aa21e8599a697d4` — id `1FwPl87q6ep0x6ZhIUCxJAxYU0QF191c1` — 回读 VERIFIED
- `05_tests/performance.log` — 2465 B — MD5 `f19f5f193ac72ea68225991b6a6b9c51` — id `1wc67ZO5xBtoPykF97z0DTjgX-nW_L_ky` — 回读 VERIFIED
- `05_tests/pytest.log` — 421 B — MD5 `2ca67dde4a07bc4438590e09fa863e05` — id `1UJ2MiNUjSO6Q9Z6YsP_lKn-Qm1H-Yogu` — 回读 VERIFIED
- `06_reviews/RECHECK_REPORT.md` — 20774 B — MD5 `b9ba0d6f73abfc7807912243a763f014` — id `1jPJGtcO5jM2-qGRwt3598q4KkebWR5Ac` — 回读 VERIFIED
- `06_reviews/REVIEW_INDEX.md` — 12094 B — MD5 `b464ee40ef8f8989efad65f8fec195f1` — id `1DWC7lM0_k2W7UGDv-h8wBL9gPvVkDQhU` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_01.md` — 65126 B — MD5 `2b87fb4a217cbe87282e54efef5d00f6` — id `1b4fV9OTlPzblj8zOsTglV1vED3pjy8In` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_02.md` — 69600 B — MD5 `f5c3ac894af0413986b1871130d6783b` — id `1DY-RtN8cwUoB3aJnXOukoL2T84oKJipj` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_03.md` — 55510 B — MD5 `e254df9a92472eb0dd7bfeeadd83bbc1` — id `1xQ5HWxi2t6yEFQmZhmk0fCuDMJIXmjY0` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_04.md` — 58550 B — MD5 `b4ccb020b246e6ef2b28a341c491a1ef` — id `1oE0wMCAKkYEy3MsL61RXpzL0YlN6kjTL` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_05.md` — 71592 B — MD5 `9c8e6e75a041dbf4f9341773342cd756` — id `1ZIzL76D1LeJMzOGqKquNwONNzSRN9A3y` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_06.md` — 67534 B — MD5 `133423372fe2fa404c33e8e0b377e565` — id `1PPOeidagduCAUSXlAtb_5fAHyPdCo4t3` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_07.md` — 55851 B — MD5 `223084f07d5b2e2e3b4960190c74672b` — id `1r7EFq9L3QYAN9JZJOH5iuVcU6-A-zR97` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_08.md` — 52817 B — MD5 `5669f0b963a6dc65b2d15256f2fa36ff` — id `1I7zygUoyI3TpVOtsYeQuXf7Cy6PryiZ3` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_09.md` — 60708 B — MD5 `7dca9e9fad0495d9ce9c08c918ec8b44` — id `1fuS-ZXcT9FmRqPMer5Lf3H1I_skjwy5h` — 回读 VERIFIED
- `06_reviews/REVIEW_PACK_10.md` — 42318 B — MD5 `a9fe9c379d230597dfee8d29c893a41d` — id `1oTkX9RyBJJAHG6CwYRApJjki9ceKAIPv` — 回读 VERIFIED
- `06_reviews/REVIEW_REPORT.md` — 29383 B — MD5 `73e3f8b576dccd7ac995462d8263b70e` — id `1Qm_sEETFCbw_TE3hDjMBFlZvrHM42TfV` — 回读 VERIFIED
- `07_evidence/demo/README.md` — 832 B — MD5 `43f807432d49e42ae1e47985672bcadf` — id `1cjTv-8gmsyXnnwaxtvcVB_c62Q-FqdZ9` — 回读 VERIFIED
- `07_evidence/demo/analysis_report.json` — 67785 B — MD5 `a689a9af9f2505534dcc2bbd891442cf` — id `1KXEy-I5b1g7iNNSXOPzCt8ELDw5Ved5D` — 回读 VERIFIED
- `07_evidence/demo/run_demo.log` — 1500 B — MD5 `1d5323e0476bbab6e9d1725ae219cf73` — id `1E9BReYW_AKIZj3gM0RAESgqNNWdlQ5lm` — 回读 VERIFIED
- `07_evidence/network/NETWORK_EVIDENCE.md` — 2108 B — MD5 `7fccff2f2d36e987bbfd81a8c24ef7fc` — id `1cgRKH9-VlAX2qtdamSAebENHHRTc4vo0` — 回读 VERIFIED
- `07_evidence/network/browser_console.txt` — 22 B — MD5 `b97c137ab0aaab022a871e07a10ab4ca` — id `1ukRzPtPvIUwh6QIYOUNrgy7YeappOwR3` — 回读 VERIFIED
- `07_evidence/network/browser_exceptions.txt` — 19 B — MD5 `167496c52b050a89b7cf33f22a9908c5` — id `1GORo4aV1vhtmZWKo66GbQPNdSCUWobhN` — 回读 VERIFIED
- `07_evidence/network/browser_network_requests.txt` — 7661 B — MD5 `49d370fb22dc5b1c90cac8625d1a629a` — id `13Bjre44xgtaIyWgVjy5sUQcU0GZFNyW0` — 回读 VERIFIED
- `07_evidence/network/socket_monitor.json` — 128 B — MD5 `7a9a7e571aa02f248d7fc57574a4f8b9` — id `139LhVd3MZNEeg3Q08q4d3Zi9T3FP4-lu` — 回读 VERIFIED
- `07_evidence/run_logs/PERFORMANCE_REPORT_T012.md` — 6436 B — MD5 `e174398d8df945ed765b292820e51f2f` — id `1kmZYRnD3Jzav5jddLSGNMh9IkUanPa-2` — 回读 VERIFIED
- `07_evidence/run_logs/README.md` — 655 B — MD5 `c88678dd98663d72b321b01eb46c7edb` — id `1cg9kRGgqa-gYKKF8Ishzd688fu0zp9vC` — 回读 VERIFIED
- `07_evidence/run_logs/verify_release_strict.log` — 6340 B — MD5 `2237b0467b379dd2be2eb5a75231b5d0` — id `1jQNmlSyFXG_vUYFuw6jlN5NR__hIkGLZ` — 回读 VERIFIED
- `07_evidence/screenshots/01_initial.png` — 72853 B — MD5 `46425d768aa3493aad6de109645825c6` — id `1ufWZ2EyRgigXZPx49AO9_AGnxYcIkkvp` — 回读 VERIFIED
- `07_evidence/screenshots/02_import_status.png` — 99486 B — MD5 `c8d77f5bb3653321025905185dec92e7` — id `1UAdj82ygkbF8kIpqPviNXVpdDy63N3PX` — 回读 VERIFIED
- `07_evidence/screenshots/03_metrics.png` — 137105 B — MD5 `a0f6ed304fd0a2af6978706ab7c1060f` — id `1azsSzy1hiag_t2a_gQW2OjuAkkqGGYa0` — 回读 VERIFIED
- `07_evidence/screenshots/04_wealth_curve.png` — 121010 B — MD5 `e52c782e8199d19933e2d55b750cd2ac` — id `1el_DqlDomZxg8_nq9MP4TpWlVbdfy1wT` — 回读 VERIFIED
- `07_evidence/screenshots/05_timeline.png` — 90102 B — MD5 `12b03e65ad31c51b57608d086a968620` — id `1tIk-aTN8CZcUC1IThMxPbZN2AYCADS7D` — 回读 VERIFIED
- `07_evidence/screenshots/06_waterfall.png` — 102121 B — MD5 `3adebd5d3528aedc1ed8eb2d5c495cbf` — id `1oRcZhtfpctE8-QsW_Y6-K1zSbBnHdLok` — 回读 VERIFIED
- `07_evidence/screenshots/07_export.png` — 102121 B — MD5 `3adebd5d3528aedc1ed8eb2d5c495cbf` — id `1MmQizRHzqlHit3uPrU7MZkE9Ezw_2uaQ` — 回读 VERIFIED
- `07_evidence/screenshots/README.md` — 1400 B — MD5 `69e475b48b4e642724a236bb1db7bc10` — id `1_eO4d_0Kw9H-rGu3caILCh_UwMlMfPIV` — 回读 VERIFIED
- `08_release/LICENSE` — 1067 B — MD5 `3e9ca327891c895fde753d8980b8a427` — id `1mazQaPSO3tKJnn7j3lj4xH3EJnQIdSiX` — 回读 VERIFIED
- `08_release/README.md` — 2815 B — MD5 `ba21e1fb71cf32d3026f90e689a84e32` — id `1tGQLeqG1vlat_44m-uikV1jA79En39Na` — 回读 VERIFIED
- `08_release/THIRD_PARTY_NOTICES.md` — 4500 B — MD5 `b010d543d010e757cfb8eb20eab37312` — id `1NWydF90KxxLRM-6Q6wZlPEZhMxEHEuFL` — 回读 VERIFIED
- `08_release/release_manifest.json` — 5376 B — MD5 `0042abed4209287f0308e28c4cae5e92` — id `1E-Lb3GCPlegkjWKA9uEUGFvbeqQ4uvbb` — 回读 VERIFIED
- `09_references/DEDUP_REPORT.md` — 2640 B — MD5 `c2f15451ff76344781f43a3fecd0860f` — id `1FhqqlsS9PAu7XJNUsGFyjuiJ3LaVTxT7` — 回读 VERIFIED
- `09_references/IDEATION_SOURCE.md` — 1610 B — MD5 `2501664c52f53b2e148f67d82ed031b5` — id `19j4YDqnOo-AsnbyhYBwqLwlyDYa8bUH8` — 回读 VERIFIED
- `09_references/REFERENCES.md` — 1518 B — MD5 `338b7a426c3e8928734c807002b68a50` — id `1ADQqGFY3Ej9mLNx36tkgoShYWmHYZmFo` — 回读 VERIFIED

### 已知非阻塞项（已如实写进 REVIEW_INDEX.md、release_manifest.json 与 NETWORK_EVIDENCE.md，未隐瞒未夸大）

- T011 ULA socket 瞬现 caveat：第一次 live 运行 socket 采样短暂看到一个非回环远程地址 `fd8b4f84:7d320099:0:1`（VM 出口代理 ULA 前缀），当时未启用属主追踪、无法归属；随后 20 秒基线采样为 0，第二次运行（ss -tnp 属主追踪，50 次采样）外部套接字为 0；浏览器层 CDP 两次运行均为 135 请求、0 外部。
- 性能余量约 2.8s（7.05s / 7.26s 对 10s 门禁）；历史上有一次 10.64s 的抖动运行记录（T012/FIX-PERF-01，VM 争用）；verify --strict 内嵌跑分别为 6.95s、7.43s。
- 30 场景：READY 14 / INCOMPLETE 15（strict 模式，预期）/ PARTIAL_COVERAGE 1（S29，exclude_missing）。
- 无 ZERO_WEALTH 场景（该分支仅由手算单测覆盖）；demo 报告在 strict 模式下状态为 INCOMPLETE（诚实、预期：372 个缺失 member-day，覆盖率 95.3785%）。
- 截图附带观察（T011 已记录，非 T014 问题）：`06_waterfall.png` 与 `07_export.png` 字节相同（同 MD5），因导出区与瀑布图在同一视口内（页面高度所限）；两文件按原样保留，未去重。

### 执行过程备注

- 打包脚本：`scripts/package_release.py`（新增，T014 所有产出均由此脚本生成，可重跑；重跑结果确定——source.zip / GIT.bundle / manifest 字节不变）。另有校验脚本 `/tmp/p046-t014-logs/verify_package.py`（12 项检查全 PASS）与上传脚本 `/tmp/p046-t014-logs/drive_upload.py`（82/82 VERIFIED）。原始接受日志在 `/tmp/p046-t014-logs/`（pytest/oracle/parity/demo/perf 两次/verify_strict 两次）。
- 执行中两次出现执行风险类系统提示（一次在 `git status` 输出后、一次在读 `release_manifest.json` 后），两次命令本身均 exit 0、输出正常，无任何操作被实际拒绝；按任务卡与工厂惯例（提示文字本身不等于被拦），未停工、未绕过、如实记录在此。
- 未发 GPT、未建 GitHub 仓库、未推代码；Codex 未用（5 小时额度窗口外）；未用 agy；未打印任何含凭证的代理 URL 或密钥值。

交付状态：**T014 完成**。发布包已冻结、打包、验收、归档，可交 GPT 独立终审。
