# 02_inputs · 素材复现说明（REPRO）

本目录所有文件都由一个脚本生成，固定 seed，可逐字节复现：

```bash
cd pkg
python3 02_inputs/tools/gen_inputs.py          # 数据 + scene.json + palette.json + src/data.js
python3 02_inputs/tools/make_ref_shots.py      # 3 张参考图（需 playwright + chromium）
```

| 文件 | 生成者 | 说明 |
|---|---|---|
| `data.json` | `tools/gen_inputs.py` | 30 天日粒度：IT/制冷/配电损耗 kWh、总能耗、PUE、IT 负载 kW、上架率、冷通道送风温度、冷冻水温差、湿球温度、逐 24 小时湿球与冷机启停位、缺测标记 |
| `data.csv` | 同上 | 同上扁平表（不含 24 小时数组），便于表格软件查看 |
| `scene.json` | 同上 | 口径真源：阈值、字段定义、detailFields、9 条样本对照、**5 条口径陷阱** |
| `palette.json` | 同上 | 色板（明亮浅色主题），参考成品启动时写入 CSS 变量 |
| `参考图/*.png` | `tools/make_ref_shots.py` | 参考成品三个关键态的真跑截图（非真实机房数据） |
| `../03_reference/src/data.js` | `gen_inputs.py` | 把 data/scene/palette 打成 `window.DC_*`，供离线加载 |

## seed 与关键常量

- `SEED = 2026110908`（Python `random.Random(seed)`，全程只用这一个伪随机源）
- 站点：澄洋云 DC-7（虚构）；30 天 = `2026-11-28` … `2026-12-27`；设计 IT 容量 600 kW；机柜 240 个
- 阈值：`pueAnomaly = 1.55`（严格大于）、`pueTarget = 1.40`、`wetBulbNaturalMax = 14.0`
- 缺测日 2 天：`2026-12-08`、`2026-12-24`（采集卡换卡，`missing: true`，所有数值为 `null`）
- 异常日 3 天：`2026-12-05`（1.620）、`2026-12-14`（1.580）、`2026-12-23`（1.710）——冷机常开 / 冷冻水流量不足
- 边界日 1 天：`2026-12-11` PUE = 1.5500（精确等于阈值，**不算异常**，用于检验严格大于）
- 每根冷机/湿球数组长度 24（`wb_hourly`、`chiller_on_hourly`），缺测日为 `null`

## 幂等性

连续跑两次 `gen_inputs.py`，`data.json / data.csv / scene.json / palette.json / data.js` 的
sha256 不变（文件内不含时间戳、不依赖系统时间与 locale）。`make_ref_shots.py` 产出的 png
含渲染抖动，字节不保证完全一致，比对时只比 `data.json` 等 5 个文本产物。

## 口径陷阱（详见 `scene.json` → `traps`，与 `04_rubric/rubric.md` 定量条目一一对应）

| id | 错法 | 正确口径 |
|---|---|---|
| T1 | 对日 PUE 做算术平均 | 均值 PUE = Σ总能耗 / ΣIT能耗（能耗加权） |
| T2 | 自然冷却小时 = 湿球 < 14°C 的小时数 | 湿球 < 14°C **且** 冷机实际停机，双条件 |
| T3 | 缺测日按 0 计入均值/合计 | 缺测日整体排除（不出点、不断线插值、不进分子分母） |
| T4 | kWh 直接当 MWh 报 | 汇总 MWh = kWh ÷ 1000；制冷占比分母是总能耗 |
| T5 | 异常日 `PUE >= 1.55` | 严格 `PUE > 1.55`（边界日 1.55 不算） |
