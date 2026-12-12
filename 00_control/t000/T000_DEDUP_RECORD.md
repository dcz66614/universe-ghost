# P046-T000 — P0003 AlphaSentinel 原始资料去重补核记录

- 日期：2026-12-11 02:0x GMT（施工启动时）
- 执行：P046 总协调员（Muse），直接核原件；FACTORY_INDEX.md 第 670 行“仍欠”项本次补核。
- 结论：**PASS — P046 与 P0003 无重叠，去重 CLEAR，可启动 T001。**

## 1. P0003 原件定位（Drive 实测，非索引推断）

Drive 检索 `name contains 'AlphaSentinel'` 命中 4 项：

| 原件 | Drive id | 大小 / 校验 |
|---|---|---|
| 文件夹 `P0003-alphasentinel` | `1Yqmdd3yRJYGjOxqnA9oTPAQxIuxcgqh5` | 含唯一子目录 `04_source` |
| 文件夹 `04_source` | `1THkrL-AO8kagIvyBfzXMlPDzbaoWDf2D` | 含 3 文件（下） |
| `source-release.zip` | `1GuGO9KIVCMqtHA3gIL335BRMNxj_7-H9` | 5,029,867 B；MD5 `b02e021748e04f1477d4e5c9d4b182de`；SHA-256 `5b9883dd4eac100fc22e1e8eef5af6b05be4e89fad6e2e624fcd08b70d374994` |
| `SOURCE_MANIFEST.csv` | `1lsYxfqoU5H7qd-P-uS1FWakWgjF6Eits` | 16,496 B；SHA-256 `a196f90982d9cad2965d296fb2e7ffe1bd66cfcd200153e5a3ade53dbd8657bb`；150 行 |
| `SHA256SUMS.txt` | `1qmEJi89Y6OO-1kTXuDbQtr8HRZHMQiEy` | 171 B；与上两项 SHA-256 一致 |
| 文件夹 `AlphaSentinel`（同级另一文件夹） | `16aXXq4cXEgZLRnug0ENqe7Y3U9tbbTCR` | 含 `alphasentinel_a633c92.zip`（5,029,905 B，MD5 `0c91cf9e78fba00297a70c951b9aedd1`）与 `alphasentinel_f1ced97.zip`（4,940,679 B，MD5 `e999a928c5e5ec82b207206eb05db472`），为早期构建 |

## 2. 原件内容核验（下载回读）

- `source-release.zip` 下载后 SHA-256 与 `SHA256SUMS.txt` 记录逐字节一致；`SOURCE_MANIFEST.csv` 下载后 SHA-256 与 `SHA256SUMS.txt` 记录一致。
- zip 内 173 个文件；`src/alphasentinel/` 模块：`api_server.py`、`dashboard.py`、`db_schema.py`、`forensic_engine.py`、`ingestor.py`、`report_compiler.py`。
- README 首段原文：AlphaSentinel 是“forensic accounting and risk screening of public companies”的 Python 工具：采集 SEC filings、规范化财务报表、评估 earnings quality 与 distress risk、编译报告与仪表板。Python 3.11+，uv，DuckDB。
- 独立交叉核对：P045 工作区本地副本 `~/workspace/p045-establishment/drive_check/p0003_manifest.csv` 与 `p0003_source.zip` 的 SHA-256 与本次 Drive 下载**完全一致**（`a196f909…` / `5b9883dd…`），两次独立下载互相印证；本地解压目录 `p0003_extract/` 内容一致。

## 3. 与 P046 的去重判定

| 维度 | P0003 AlphaSentinel | P046 UniverseGhost |
|---|---|---|
| 问题 | 上市公司财报法务会计取证、盈余质量与困境风险评分 | 历史股票池按区间重建、静态池 vs 历史池幸存者偏差对照 |
| 输入 | SEC filings、财务报表 | `universe_membership.csv` + `returns.csv` + `manifest.json` |
| 核心算法 | 财报规范化、盈余质量/困境评分 | 半开区间 `[valid_from, valid_to)` 成员重建、等权日调仓收益对照、CAGR/对数财富瀑布 |
| 输出 | 取证报告、风险仪表板 | 成员时间轴、进出事件表、财富曲线、年度差异瀑布图、universeghost.report/v1 |
| 技术栈交集 | 仅 Python + DuckDB 通用工具 | 无共享业务代码、机制或数据 |

**判定：无重叠。** 领域、问题、输入契约、算法、输出均不同；P046 不复制 P0003 的任何代码、数据或机制。去重 CLEAR。

## 4. P046 四份规格文件核验（本地 vs Drive 回读）

| 文件 | 本地字节 | 本地 MD5 | Drive MD5 | 一致 |
|---|---|---|---|---|
| PROJECT_BOOK.md | 31,331 | `cff3f4db957af7d21cf6929e6d807a48` | `cff3f4db957af7d21cf6929e6d807a48` | 是 |
| IMPLEMENTATION_PLAN.md | 35,578 | `35eff2f418a4d5c5ef2e91bf113ec598` | `35eff2f418a4d5c5ef2e91bf113ec598` | 是 |
| PROJECT_BOOK.docx | 57,245 | `b2c4d257bcf3f7fe0a444a4372ace939` | `b2c4d257bcf3f7fe0a444a4372ace939` | 是 |
| IMPLEMENTATION_PLAN.docx | 58,729 | `9365bd661084cf237935bc41a13126d2` | `9365bd661084cf237935bc41a13126d2` | 是 |

- SHA-256：PROJECT_BOOK.md `9802eb97…`、IMPLEMENTATION_PLAN.md `e0fc47e9…`，与任务简报一致。
- 版本：两份 .md 均为 SPEC 1.0.0；两份 .docx 内含 `1.0.0`，版本一致；四份均非空。
- Drive 文件夹：`P046-universeghost`（id `1PLmNi72RtZoUFuahNsgVNalyczGWXzdX`），另含 `P046_UniverseGhost_SPEC_1.0.0.zip`（139,366 B）与 `FACTORY_INDEX_ENTRY.md`（1,179 B）。
- FACTORY_INDEX.md P046 登记已存在（约第 297 行起），本次不重复登记。

## 5. 门禁结论

- G0 前置项：四文件已归档并回读一致；P0003 补核完成（本记录）；FACTORY_INDEX 已登记 P046。
- **T000 PASS，T001 可以启动。**
- 本记录原件副本保存于：`~/workspace/p046-establishment/00_control/t000/`（`SOURCE_MANIFEST.csv`、`SHA256SUMS.txt`、`source-release.zip` 为 P0003 04_source 的下载回读副本，仅作补核证据，不进入 P046 发布包）。
