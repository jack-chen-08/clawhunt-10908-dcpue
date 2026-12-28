# 10908 · [客户代发] B1 Visual Coding 数据看板 · 能耗管理 · 专家（#02105）

**一句话选题**：给数据中心机房运维做一块「PUE 与制冷能耗」看板——30 天合成机房数据、
四张图（PUE 折线+阈值带 / IT·制冷·配电损耗堆叠柱 / 上架率环图+负载率仪 / 湿球温度×PUE 散点）、
7 天↔30 天切换、异常日高亮、数值摘要区，并把 5 个专家级口径陷阱（加权 PUE、自然冷却双条件、
缺测排除、kWh/MWh、严格大于阈值）做成可判定的验收项。

- 题型：B1 Visual Coding · 数据看板 · 能耗管理 · 专家
- 场景隔离：与 10922（园区/楼宇分项电耗 + 光伏 + 峰谷电价）**零重叠**——本包是**数据中心机房**，
  指标是 PUE / 制冷分项 / 湿球温度自然冷却，无光伏、无电价、无园区计量。
- 数据声明：全部为 `gen_inputs.py`（seed=2026110908）合成的演示数据，站点「澄洋云 DC-7」为虚构。

## 首屏四件套

| 你要找 | 在哪 |
|---|---|
| 客户口径原文 | `01_requirement/原始需求.md` |
| 输入素材（数据/口径/色板/参考图） | `02_inputs/`（`data.json` `scene.json` `palette.json` `参考图/*.png` `tools/gen_inputs.py`） |
| 参考成品（可运行） | `03_reference/index.html` + `src/`（零依赖零 CDN）+ `BUILD.md` |
| 验收 rubric 与判定器 | `04_rubric/rubric.md`、`04_rubric/check_reference.py`（36 条断言） |
| 许可与来源 | `05_license/LICENSE`（MIT）、`05_license/来源说明.md` |
| 证据（时间戳 + 实测） | `evidence/verify_reference.txt`、`evidence/verify_reference_neg.txt`、`evidence/verify_sources.txt`、`evidence/shots/` |

## acceptance_criteria 逐条对应

| 客户 AC | 本包对应 | 证据 |
|---|---|---|
| 1. 四部分齐全（原始需求 / 输入素材 / 参考成品 / rubric）放一个目录 | `01_requirement/` `02_inputs/` `03_reference/` `04_rubric/` + `05_license/` `evidence/` `README.md` `RUN_LOG.md` | `source-manifest.json`（32 件，sha256 对账） |
| 2. 参考成品干净环境可跑，与需求逐条对应 | 零构建静态页（`file://` 直接开 / `python3 -m http.server`），36 条断言全过 | `evidence/verify_reference.txt`：`SUMMARY 36/36 passed verdict=PASS` |
| 3. rubric 视觉/功能/定量三向可判「是/否」 | `rubric.md` A 视觉 8 / B 功能 10 / C 定量 18 条 + D 否决项；`check_reference.py` 逐条 PASS/FAIL | 36 条断言 + 4 个负例判红（`evidence/negatives/negative_results.json`） |
| 4. 素材来源与授权（覆盖训练、允许改写） | `05_license/LICENSE` MIT + `来源说明.md`（全自建/合成数据/零第三方/零凭证） | `evidence/verify_sources.txt`：`missing=0 mismatch=0 extra=0 external_links=0 credentials=0` |
| 5. 指定场景与题型、不与别单重复 | 数据中心机房 PUE/制冷；与 10922 园区光伏峰谷电价场景零重叠 | `scene.json`（站点/字段/陷阱全为机房域） |

## 一键验收（干净环境）

```bash
python3 -m pip install playwright && python3 -m playwright install chromium   # 仅校验器需要
cd pkg
python3 02_inputs/tools/gen_inputs.py            # 数据幂等重生成（固定 seed，sha256 稳定）
bash evidence/run_evidence.sh                    # 参考成品 36 条 + 4 负例 + 来源对账，全部带 date -Is
```

最近一次实测（2026-12-28，WSL2 + Python 3.13 + Chromium）：

```
SUMMARY 36/36 passed verdict=PASS
NEGATIVES 4/4 判红（N1 算术平均 29/36 FAIL / N2 单条件 34/36 FAIL / N3 阈值>=  34/36 FAIL / N4 缺测按0 29/36 FAIL）
verify_sources: files=32 missing=0 mismatch=0 extra=0 external_links=0 credentials=0
```

## 目录树

```
pkg/
├── README.md  RUN_LOG.md  verify_sources.py  source-manifest.json
├── 01_requirement/原始需求.md
├── 02_inputs/
│   ├── data.json  data.csv  scene.json  palette.json  REPRO.md  设计稿_看板规格.md
│   ├── 参考图/p01_PUE近7天_默认.png  p02_PUE近30天_异常日选中.png  p03_冷冻水与自然冷却_30天.png
│   └── tools/gen_inputs.py  make_ref_shots.py
├── 03_reference/
│   ├── index.html  BUILD.md
│   └── src/styles.css  app.js  data.js
├── 04_rubric/
│   ├── rubric.md  check_reference.py
│   └── negatives/README.md
├── 05_license/LICENSE  来源说明.md
└── evidence/
    ├── run_evidence.sh  verify_reference.txt  verify_reference.json  verify_reference_neg.txt  verify_sources.txt
    ├── shots/shot_01…shot_04.png
    └── negatives/make_negatives.py  negative_results.json
```

## 五个量化口径陷阱（专家档的真正难点）

| 陷阱 | 朴素错法 | 正确口径 | 被哪条断言抓 |
|---|---|---|---|
| T1 均值 PUE | 对日 PUE 算术平均（7 天 = 1.455） | Σ总能耗/ΣIT能耗（7 天 = 1.449） | Q3（差 >0.004） |
| T2 自然冷却小时 | 只数湿球 <14°C（30 天 613 h） | 湿球 <14°C **且** 冷机停机（30 天 474 h） | Q7 / Q8 |
| T3 缺测日 | 按 0 计入均值/合计 | 整体排除（28 有效 / 2 缺测），断线不插值 | Q11 / V8 |
| T4 单位与分母 | kWh 当 MWh；制冷占比除 IT | MWh=kWh/1000；制冷占比分母=总能耗（26.5% vs 除 IT 38.0%） | Q6 / Q10 |
| T5 异常阈值 | `>= 1.55` 把 12-11 算异常 | 严格 `> 1.55`（12-11 恰为 1.5500，不算） | Q9 / Q14 |

## 交付与复现边界

- 校验器依赖 Playwright + Chromium（真跑取值）；参考成品本身**不依赖任何库**。
- 参考图为本包页面截图，非真实机房影像；数据为合成，无凭证、无隐私、无第三方版权素材。
- 授权：MIT，覆盖 AI 训练与评测，允许改写与再分发（见 `05_license/来源说明.md`）。
