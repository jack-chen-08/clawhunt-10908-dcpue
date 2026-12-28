# 03_reference · 参考成品（可运行完整代码 + 构建说明）

参考成品是**零构建**的静态页面：`index.html` + `src/styles.css` + `src/app.js` + `src/data.js`。
没有第三方库、没有 CDN、没有网络请求、没有打包步骤。

## 怎么跑

三种方式任选其一：

```bash
# 1) 直接双击 / 用浏览器打开（file:// 即可，data.js 是 window 全局，不走 fetch）
xdg-open 03_reference/index.html

# 2) 起一个静态服务（干净环境复现用）
cd 03_reference && python3 -m http.server 8098
#   浏览器开 127.0.0.1:8098/index.html（本地回环，无外网）

# 3) 验收脚本（Chromium 真跑，独立重算期望值）
cd .. && python3 04_rubric/check_reference.py
```

> 注意：不要用 `file://` 之外的方式去 fetch `data.json`（浏览器安全策略会拦），
> 数据已经由 `gen_inputs.py` 打成 `src/data.js`（`window.DC_DATA / DC_SCENE / DC_PALETTE`）。

## 文件职责

| 文件 | 职责 |
|---|---|
| `index.html` | 1200×900 五段结构：顶栏 / 5 摘要块 / PUE 折线卡（含选中日条 + 异常胶囊）/ 底部三卡 / 页脚；只放 DOM 与语义属性，渲染全在 JS |
| `src/styles.css` | 明亮浅色主题；`--c-*` 色变量由 `app.js` 从 palette 注入；固定画布无滚动 |
| `src/app.js` | 模型层（`computeModel`）+ 四张 SVG 图 + 摘要 + 交互 + `window.Dashboard` 状态接口 |
| `src/data.js` | 生成物：30 天数据 + scene + palette（勿手改，改数据请改 `gen_inputs.py` 后重跑） |

## 数据流

```
gen_inputs.py --(seed=2026110908)--> 02_inputs/data.json / scene.json / palette.json / data.csv
                                     └--> 03_reference/src/data.js  (window.DC_DATA/DC_SCENE/DC_PALETTE)
app.js: DC_DATA -> computeModel(range) -> {weighted, naive, peak, over, nat, wbh, totals, last}
        -> renderTiles / renderLine / renderStack / renderGauge / renderScatter / renderDay / renderAnomalies
```

## 对外状态接口（rubric 定量条目靠它 + DOM 双查）

```js
window.Dashboard.ready            // true 表示首屏渲染完成
window.Dashboard.state            // { range, activeDay, hoverDay, ready }
window.Dashboard.setRange(7|30)   // 切换时间窗口（等价于点按钮）
window.Dashboard.selectDay('2026-12-23')
window.Dashboard.getState()       // 返回：range, chartType, avgPue(加权), naiveAvgPue(算术平均对照),
                                  //   maxPueDate, maxPue, coolingShare, naturalHours, wetbulbHours,
                                  //   overDays, validDays, totalDays, missingDays, anomalies[],
                                  //   activeDay, activeMissing, totals{it,cooling,loss,total}(kWh),
                                  //   mwh{...}, occupancy, installedRacks, totalRacks,
                                  //   itLoadKw, itCapacityKw, loadRate, unit:'kWh'
```

## 交互与键盘

- 时间范围：`[data-testid="range-7"]` / `[data-testid="range-30"]`（`aria-pressed` 互斥）
- 悬停折线热区 → 浮层（`data-date` / `data-value` / `data-missing`），鼠标移出主图卡即隐藏
- 点击热区 / 异常日胶囊 / 散点 → 选中该日，更新选中日条与 `aria-live`
- 键盘 `←` / `→`：窗口内逐日移动，自动跳过缺测日

## 构建/校验命令一览

```bash
python3 02_inputs/tools/gen_inputs.py            # 重生成数据（幂等，sha256 稳定）
python3 02_inputs/tools/make_ref_shots.py        # 重出 3 张参考图
python3 04_rubric/check_reference.py             # 36 条断言 -> SUMMARY 36/36 passed verdict=PASS
python3 evidence/negatives/make_negatives.py     # 4 个负例 -> 4/4 判红
bash evidence/run_evidence.sh                    # 一键出全部 evidence（含 date -Is 时间戳）
```

## 已知边界

- 只支持「日粒度」窗口（7 / 30 天），不提供小时级下钻；逐小时数据只用于自然冷却双条件计数（Q7/Q8）。
- 视口固定 1200×900（题目要求），不做响应式重排；故意不引入任何 CSS 框架以保持零构建。
- 站点、品牌「澄洋云 DC-7」、数据全部虚构合成，见 `05_license/来源说明.md`。
