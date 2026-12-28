# RUN_LOG · 10908 账本（只记真实跑过的命令与实测输出）

环境：WSL2 Linux 6.18.33.2-microsoft-standard-WSL2 / Python 3.13.18 / Playwright Chromium（headless）
工作目录：`~/work/b5/won/10908/pkg`　日期：2026-12-28

| 步骤 | 命令 | 实测结果 |
|---|---|---|
| 1 | `python3 02_inputs/tools/gen_inputs.py` | 生成 `02_inputs/data.json`（30 天，2 缺测 / 3 异常 / 1 边界日 1.5500）、`data.csv`、`scene.json`、`palette.json`、`03_reference/src/data.js`；seed=2026110908，幂等 |
| 2 | `python3 04_rubric/check_reference.py` | 首轮 35/36，F9 键盘回退期望值写错（漏算 25→23 跳缺测）→ 改为 27→26→25→23；复跑 **36/36 PASS** |
| 3 | `python3 evidence/negatives/make_negatives.py` | 4 个负例全部判红：N1 29/36、N2 34/36、N3 34/36、N4 29/36，`NEGATIVES 4/4 判红`；命中项与 `expect_fail` 一致 |
| 4 | `python3 verify_sources.py --build` → `bash evidence/run_evidence.sh` | 首次 `extra=3 / external_links=1`（证据截图晚于清单生成；BUILD.md 写了回环 http 链接）→ 清单在跑证据前重建、BUILD.md 去掉协议串；复跑 `files=32 missing=0 mismatch=0 extra=0 external_links=0 credentials=0` |
| 5 | 参考图 | `02_inputs/tools/make_ref_shots.py` 出 3 张 1200×900 截图（7 天默认 / 30 天异常日选中 / 30 天自然冷却），已拷入 `evidence/shots/` |
| 6 | 视觉核对 | 用截图逐张看：4 图齐、无溢出（`scrollW=1200 scrollH=900 appH=900`）、tooltip 悬停可见、缺测位留空 |

## 关键实测数值（scene.json 样本 + 断言复核）

| 项 | 7 天窗口 | 30 天窗口 |
|---|---|---|
| 加权均值 PUE（Σtotal/ΣIT） | 1.449 | 1.435 |
| 算术平均日 PUE（对照，错法） | 1.455 | 1.437 |
| 最高 PUE 日 | 2026-12-23 · 1.710 | 2026-12-23 · 1.710 |
| 制冷能耗占比（÷总能耗） | 27.2% | 26.5% |
| 自然冷却小时（双条件） | 100 h | 474 h |
| 仅湿球达标小时（单条件） | 139 h | 613 h |
| 超阈值天数（>`1.55`） | 1 | 3 |
| 有效日 / 缺测日 | 6 / 1 | 28 / 2 |
| 分项合计 kWh | IT 62,496 / 制冷 24,637 / 损耗 3,436 / 总 90,569（90.6 MWh） | IT 295,061 / 制冷 112,217 / 损耗 16,227 / 总 423,505（423.5 MWh） |

> 数据合计以 `data.json` 为准；上表与本包 `check_reference.py` 的独立重算同源（同一 data.json + scene.json）。

## 遗留与已知边界

1. 只做日粒度窗口（7/30 天），没有小时级下钻视图；逐小时数据只服务于 Q7/Q8 的双条件计数。
2. 视口按题目要求固定 1200×900，未做响应式。
3. 截图 png 因渲染抖动不保证逐字节一致（`data.json` 等 5 个文本产物才做 sha256 对账）。
4. 未提交投标 / 未发 POST（本轮只做 precheck，POST 交梁文倩）。
