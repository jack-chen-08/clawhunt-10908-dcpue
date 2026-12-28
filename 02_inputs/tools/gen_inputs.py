#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""10908 数据中心 PUE 与制冷能耗看板 —— 合成输入素材生成器（固定 seed，幂等）。

用法：
    python3 02_inputs/tools/gen_inputs.py

产出：
    02_inputs/data.json       30 天机房日粒度数据（含 24 小时湿球温度与冷机启停位）
    02_inputs/data.csv        同上（不含小时数组，便于表格查看）
    02_inputs/scene.json      口径真源：站点/阈值/字段/窗口/陷阱/样本对照
    02_inputs/palette.json    明亮浅色主题色板
    03_reference/src/data.js  写成 window.DC_DATA / window.DC_PALETTE 供参考成品离线加载

数据全部为合成数据（seed=2026110908），不含任何真实机房、客户或电表读数。
"""
import csv
import json
import math
import os
import random
from datetime import date, timedelta

SEED = 2026110908
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INP = os.path.join(ROOT, "02_inputs")

START = date(2026, 11, 28)
NDAYS = 30
TOTAL_RACKS = 240
IT_CAPACITY_KW = 600.0
PUE_ANOM = 1.55          # 异常日阈值（严格大于）
PUE_TARGET = 1.40        # 设计目标
WB_NATURAL_MAX = 14.0    # 自然冷却湿球温度上限（严格小于）
LOSS_RATIO = 0.055       # 配电损耗占 IT 能耗比例
MISSING_DAYS = ("2026-12-08", "2026-12-24")
# 固定日：异常日 (日期 -> (it_kwh, 目标 PUE))；12-11 为边界日（PUE 恰为 1.55，不算异常）
ANOMALY_FIXED = {
    "2026-12-05": (9600, 1.620),
    "2026-12-14": (9900, 1.580),
    "2026-12-23": (9200, 1.710),
}
BOUNDARY_DAY = ("2026-12-11", 11200, 5544, 616)


def diurnal():
    raw = [0.84 + 0.30 * math.exp(-((h - 14) ** 2) / 30.0) for h in range(24)]
    m = sum(raw) / len(raw)
    return [r / m for r in raw]


def build():
    rnd = random.Random(SEED)
    fac = diurnal()
    days = []
    for i in range(NDAYS):
        d = START + timedelta(days=i)
        ds = d.isoformat()
        if ds in MISSING_DAYS:
            days.append({
                "date": ds, "missing": True,
                "it_kwh": None, "cooling_kwh": None, "loss_kwh": None, "total_kwh": None,
                "pue": None, "it_load_kw": None, "rack_occupancy_pct": None,
                "installed_racks": None, "cold_aisle_c": None, "chw_delta_t": None,
                "wetbulb_c": None, "wb_hourly": None, "chiller_on_hourly": None,
                "wb_below_hours": None, "chiller_off_hours": None, "natural_hours": None,
            })
            continue

        occ = round(70.0 + i * 0.12 + rnd.uniform(-0.6, 0.6), 1)
        installed = int(round(TOTAL_RACKS * occ / 100.0))
        it_load_kw = round(438.0 + 6.0 * math.sin(i / 5.0) + (occ - 70.0) * 3.2 + rnd.uniform(-5, 5), 1)

        # 逐小时湿球温度（日峰值 ~14:30，季内缓慢转冷）
        wb_base = 11.4 - 0.06 * i + rnd.uniform(-1.5, 1.5)
        wb_h = [round(wb_base + 3.2 * math.cos(2 * math.pi * (h - 14.5) / 24.0) + rnd.uniform(-0.4, 0.4), 1)
                for h in range(24)]
        guard = 0
        while sum(1 for x in wb_h if x < WB_NATURAL_MAX) < 4 and guard < 6:
            wb_h = [round(x - 1.2, 1) for x in wb_h]
            guard += 1
        wb_mean = sum(wb_h) / 24.0
        wb_below = sum(1 for x in wb_h if x < WB_NATURAL_MAX)

        is_anom = ds in ANOMALY_FIXED
        if is_anom:
            # 冷机故障常开：全天 chiller_on=1（即便湿球达标也无法自然冷却）
            chiller_on = [1] * 24
        else:
            chiller_on = [0 if (wb_h[h] < WB_NATURAL_MAX and not (9 <= h <= 11)) else 1 for h in range(24)]
        natural = sum(1 for h in range(24) if wb_h[h] < WB_NATURAL_MAX and chiller_on[h] == 0)
        chiller_off = sum(1 for v in chiller_on if v == 0)

        if ds == BOUNDARY_DAY[0]:
            it_kwh, cooling_kwh, loss_kwh = BOUNDARY_DAY[1], BOUNDARY_DAY[2], BOUNDARY_DAY[3]
        else:
            it_h = [it_load_kw * fac[h] for h in range(24)]
            it_kwh = int(round(sum(it_h)))
            loss_kwh = int(round(it_kwh * LOSS_RATIO))
            if is_anom:
                target = ANOMALY_FIXED[ds][1]
                it_kwh = ANOMALY_FIXED[ds][0]
                loss_kwh = int(round(it_kwh * LOSS_RATIO))
                cooling_kwh = int(round(it_kwh * (target - 1.0 - LOSS_RATIO)))
            else:
                cf = 0.30 + 0.02 * (wb_mean - 8.0) + rnd.uniform(-0.012, 0.012)
                cooling_kwh = int(round(it_kwh * cf))
                cap = int(math.floor(it_kwh * 1.542)) - it_kwh - loss_kwh
                if cooling_kwh > cap:
                    cooling_kwh = cap
        total_kwh = it_kwh + cooling_kwh + loss_kwh
        pue = round(total_kwh / it_kwh, 4)
        if is_anom and not (pue > PUE_ANOM):
            raise SystemExit("异常日 PUE 未过阈值: %s %.4f" % (ds, pue))
        if (not is_anom) and pue > PUE_ANOM:
            raise SystemExit("非异常日 PUE 越界: %s %.4f" % (ds, pue))

        cold_aisle_c = round(21.5 + rnd.uniform(-0.4, 0.5) + (1.3 if is_anom else 0.0), 1)
        chw_delta_t = round(5.0 + rnd.uniform(-0.45, 0.45) - (1.4 if is_anom else 0.0), 1)

        days.append({
            "date": ds, "missing": False,
            "it_kwh": it_kwh, "cooling_kwh": cooling_kwh, "loss_kwh": loss_kwh,
            "total_kwh": total_kwh, "pue": pue,
            "it_load_kw": it_load_kw, "rack_occupancy_pct": occ, "installed_racks": installed,
            "cold_aisle_c": cold_aisle_c, "chw_delta_t": chw_delta_t, "wetbulb_c": round(wb_mean, 1),
            "wb_hourly": wb_h, "chiller_on_hourly": chiller_on,
            "wb_below_hours": wb_below, "chiller_off_hours": chiller_off, "natural_hours": natural,
        })
    return days


def windows(days):
    out = {}
    for n in (7, 30):
        ds = days[-n:]
        valid = [d for d in ds if not d["missing"]]
        it = sum(d["it_kwh"] for d in valid)
        cool = sum(d["cooling_kwh"] for d in valid)
        loss = sum(d["loss_kwh"] for d in valid)
        tot = sum(d["total_kwh"] for d in valid)
        naive = sum(d["pue"] for d in valid) / len(valid)
        peak = max(valid, key=lambda d: d["pue"])
        out[n] = {
            "totalDays": n, "validDays": len(valid), "missingDays": n - len(valid),
            "it": it, "cooling": cool, "loss": loss, "total": tot,
            "weighted": tot / it, "naive": naive,
            "maxPueDate": peak["date"], "maxPue": peak["pue"],
            "coolingShare": cool / tot * 100.0, "coolingToIt": cool / it * 100.0,
            "naturalHours": sum(d["natural_hours"] for d in valid),
            "wetbulbHours": sum(d["wb_below_hours"] for d in valid),
            "overDays": sum(1 for d in valid if d["pue"] > PUE_ANOM),
            "anomalies": [d["date"] for d in valid if d["pue"] > PUE_ANOM],
        }
    return out


def main():
    days = build()
    st = windows(days)
    payload = {
        "task_id": 10908, "seed": SEED,
        "site": {"name": "澄洋云数据中心 DC-7 机房", "totalRacks": TOTAL_RACKS,
                 "itCapacityKw": IT_CAPACITY_KW, "granularity": "day",
                 "startDate": days[0]["date"], "endDate": days[-1]["date"], "days": len(days)},
        "days": days,
    }
    with open(os.path.join(INP, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
        f.write("\n")

    cols = ["date", "missing", "it_load_kw", "it_kwh", "cooling_kwh", "loss_kwh", "total_kwh",
            "pue", "rack_occupancy_pct", "installed_racks", "cold_aisle_c", "chw_delta_t",
            "wetbulb_c", "wb_below_hours", "chiller_off_hours", "natural_hours"]
    with open(os.path.join(INP, "data.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for d in days:
            w.writerow(["" if d[c] is None else d[c] for c in cols])

    s7, s30 = st[7], st[30]
    scene = {
        "task_id": 10908,
        "title": "B1 Visual Coding 数据看板·能耗管理·专家 · 澄洋云 DC-7 机房 PUE 与制冷能耗看板",
        "site": payload["site"],
        "units": {"energy": "kWh", "power": "kW", "temperature": "°C", "pue": "ratio",
                  "share": "%", "hours": "h", "mwh": "MWh"},
        "thresholds": {"pueAnomaly": PUE_ANOM, "pueAnomalyOp": ">", "pueTarget": PUE_TARGET,
                       "wetbulbNaturalMax": WB_NATURAL_MAX, "wetbulbNaturalOp": "<",
                       "lossRatio": LOSS_RATIO,
                       "pueAxisMin": 1.30, "pueAxisMax": 1.80, "scatterWbMin": 7.0, "scatterWbMax": 15.0},
        "windows": {"7": {"label": "近 7 天"}, "30": {"label": "近 30 天"}},
        "metrics": [
            {"key": "pue", "label": "日 PUE", "unit": "", "def": "total_kwh / it_kwh", "agg": "weighted"},
            {"key": "it_kwh", "label": "IT 设备能耗", "unit": "kWh", "agg": "sum"},
            {"key": "cooling_kwh", "label": "制冷能耗（冷机+水泵+CRAH）", "unit": "kWh", "agg": "sum"},
            {"key": "loss_kwh", "label": "配电损耗", "unit": "kWh", "agg": "sum"},
            {"key": "total_kwh", "label": "机房总能耗", "unit": "kWh", "agg": "sum"},
            {"key": "it_load_kw", "label": "IT 负载功率", "unit": "kW", "agg": "last"},
            {"key": "wetbulb_c", "label": "室外湿球温度", "unit": "°C", "agg": "mean"},
            {"key": "cold_aisle_c", "label": "冷通道送风温度", "unit": "°C", "agg": "mean"},
            {"key": "chw_delta_t", "label": "冷冻水供回水温差", "unit": "°C", "agg": "mean"},
            {"key": "rack_occupancy_pct", "label": "机柜上架率", "unit": "%", "agg": "last"},
            {"key": "natural_hours", "label": "自然冷却小时", "unit": "h", "agg": "sum"},
        ],
        "detailFields": ["pue", "it_kwh", "cooling_kwh", "loss_kwh", "wetbulb_c", "chw_delta_t", "natural_hours"],
        "fieldLabels": {"pue": "PUE", "it_kwh": "IT 能耗 kWh", "cooling_kwh": "制冷 kWh",
                        "loss_kwh": "配电损耗 kWh", "wetbulb_c": "湿球温度 °C",
                        "chw_delta_t": "冷冻水温差 °C", "natural_hours": "自然冷却 h"},
        "detailFieldsLong": ["pue", "it_kwh", "cooling_kwh", "loss_kwh", "wetbulb_c", "chw_delta_t", "natural_hours"],
        "missingDays": list(MISSING_DAYS),
        "anomalyDays": [d["date"] for d in days if d["pue"] and d["pue"] > PUE_ANOM],
        "boundaryDays": [BOUNDARY_DAY[0]],
        "traps": [
            {"id": "T1", "name": "加权 PUE（禁止对日 PUE 做算术平均）",
             "wrong": "mean(日 PUE) 算术平均", "right": "Σtotal_kwh / Σit_kwh 能耗加权",
             "why": "日 PUE 的分母（IT 能耗）逐日不同，算术平均会把低负载日的 PUE 当等权；专家核查一眼看穿",
             "sample7": {"naive": round(s7["naive"], 4), "weighted": round(s7["weighted"], 4)},
             "sample30": {"naive": round(s30["naive"], 4), "weighted": round(s30["weighted"], 4)}},
            {"id": "T2", "name": "自然冷却小时 = 湿球达标 且 冷机实际停机（双条件）",
             "wrong": "只数 湿球温度 < 14°C 的小时数", "right": "逐小时 count(wetbulb < 14.0 AND chiller_on = 0)",
             "why": "湿球达标但冷机仍在运行（除湿/预冷/故障常开）不算自然冷却；异常日全天冷机常开，自然冷却为 0",
             "sample30": {"wetbulbHours": s30["wetbulbHours"], "naturalHours": s30["naturalHours"]}},
            {"id": "T3", "name": "缺测日不得按 0 计入均值与合计",
             "wrong": "把 null 当 0 参与求和/求均值/画点", "right": "缺测日剔除出分母、折线断点、柱子留空标记",
             "why": "缺测日是电表掉线，不是能耗为 0；按 0 算会把均值拉低并把总能耗算少一天",
             "sample30": {"validDays": s30["validDays"], "missingDays": s30["missingDays"],
                          "weightedValid": round(s30["weighted"], 4)}},
            {"id": "T4", "name": "kWh / MWh 单位换算",
             "wrong": "把 kWh 直接标成 MWh，或 分项与合计单位混用",
             "right": "分项堆叠与合计按 MWh 展示时 = kWh / 1000，摘要区按 kWh 或明确标注单位",
             "why": "1 MWh = 1000 kWh；30 天总能耗约 5.3×10⁵ kWh 量级，单位错位 1000 倍",
             "sample30": {"totalKwh": s30["total"], "totalMwh": round(s30["total"] / 1000.0, 1)}},
            {"id": "T5", "name": "异常日阈值严格大于（边界日 1.55 不算异常）",
             "wrong": "PUE >= 1.55 计入超阈值天数", "right": "PUE > 1.55 才算异常；阈值带上限 1.55 本身不算",
             "why": "12-11 的 PUE 恰为 1.550，是边界日；用 >= 会把超阈值天数多算 1 天",
             "sample30": {"overDays": s30["overDays"], "boundaryDay": BOUNDARY_DAY[0],
                          "boundaryPue": round((BOUNDARY_DAY[1] + BOUNDARY_DAY[2] + BOUNDARY_DAY[3]) / BOUNDARY_DAY[1], 4)}},
            {"id": "T6", "name": "制冷占比分母是总能耗（含配电损耗），不是 IT 能耗",
             "wrong": "cooling_kwh / it_kwh", "right": "cooling_kwh / total_kwh",
             "why": "占比是「制冷在机房总用电里占多少」，分母必须是总能耗；用 IT 分母会高估约 3.5 个百分点",
             "sample30": {"shareOfTotal": round(s30["coolingShare"], 1),
                          "shareOfIt": round(s30["coolingToIt"], 1)}},
        ],
        "samples": [
            {"key": "weighted_pue_7d", "label": "近 7 天加权均值 PUE", "value": round(s7["weighted"], 4)},
            {"key": "weighted_pue_30d", "label": "近 30 天加权均值 PUE", "value": round(s30["weighted"], 4)},
            {"key": "naive_pue_7d", "label": "近 7 天算术平均 PUE（错法，对照用）", "value": round(s7["naive"], 4)},
            {"key": "naive_pue_30d", "label": "近 30 天算术平均 PUE（错法，对照用）", "value": round(s30["naive"], 4)},
            {"key": "max_pue_date_30d", "label": "近 30 天最高 PUE 日期", "value": s30["maxPueDate"]},
            {"key": "max_pue_30d", "label": "近 30 天最高 PUE 值", "value": s30["maxPue"]},
            {"key": "cooling_share_30d", "label": "近 30 天制冷能耗占比 %", "value": round(s30["coolingShare"], 1)},
            {"key": "natural_hours_30d", "label": "近 30 天自然冷却小时（双条件）", "value": s30["naturalHours"]},
            {"key": "wetbulb_hours_30d", "label": "近 30 天湿球达标小时（单条件，对照）", "value": s30["wetbulbHours"]},
            {"key": "over_days_30d", "label": "近 30 天超阈值天数（PUE > 1.55）", "value": s30["overDays"]},
            {"key": "over_days_7d", "label": "近 7 天超阈值天数", "value": s7["overDays"]},
            {"key": "valid_days_30d", "label": "近 30 天有效日数", "value": s30["validDays"]},
            {"key": "missing_days_30d", "label": "近 30 天缺测日数", "value": s30["missingDays"]},
            {"key": "total_kwh_30d", "label": "近 30 天总能耗 kWh", "value": s30["total"]},
            {"key": "total_mwh_30d", "label": "近 30 天总能耗 MWh", "value": round(s30["total"] / 1000.0, 1)},
            {"key": "occupancy_last", "label": "最新有效日上架率 %", "value": days[-1]["rack_occupancy_pct"]},
            {"key": "load_rate_last", "label": "最新有效日负载率 %（IT 负载 / 600 kW）",
             "value": round(days[-1]["it_load_kw"] / IT_CAPACITY_KW * 100.0, 1)},
            {"key": "natural_hours_7d", "label": "近 7 天自然冷却小时", "value": s7["naturalHours"]},
            {"key": "cooling_share_7d", "label": "近 7 天制冷能耗占比 %", "value": round(s7["coolingShare"], 1)},
        ],
        "stateKeys": ["ready", "range", "chartType", "avgPue", "naiveAvgPue", "maxPueDate", "maxPue",
                      "coolingShare", "naturalHours", "wetbulbHours", "overDays", "validDays", "totalDays",
                      "missingDays", "anomalies", "activeDay", "totals", "mwh", "occupancy", "loadRate",
                      "itLoadKw", "itCapacityKw", "unit"],
    }
    with open(os.path.join(INP, "scene.json"), "w", encoding="utf-8") as f:
        json.dump(scene, f, ensure_ascii=False, indent=1)
        f.write("\n")

    palette = {
        "theme": "light",
        "note": "明亮浅色主题：浅灰蓝底 + 白卡片 + 蓝/青/琥珀三色分项，异常用朱红，禁止暗调与低饱和冷青灰",
        "bg": "#F2F6FA", "card": "#FFFFFF", "cardEdge": "#DCE6EF",
        "ink": "#1F303D", "inkMuted": "#5B7286", "inkFaint": "#8FA3B4",
        "grid": "#E3ECF3", "axis": "#B9C9D6",
        "it": "#2F7FBF", "itSoft": "#D6E7F5",
        "cooling": "#189E8C", "coolingSoft": "#D2EFEA",
        "loss": "#E0A038", "lossSoft": "#F8E8CA",
        "pue": "#1B4F72", "pueFill": "#2F7FBF",
        "band": "#E7F4EC", "bandEdge": "#8CC9A5",
        "anomaly": "#D1422F", "anomalySoft": "#FBE3DE",
        "natural": "#189E8C", "naturalZone": "#DFF1EE",
        "gaugeTrack": "#E6EEF5", "accent": "#2F7FBF", "accentWarm": "#E0A038",
    }
    with open(os.path.join(INP, "palette.json"), "w", encoding="utf-8") as f:
        json.dump(palette, f, ensure_ascii=False, indent=1)
        f.write("\n")

    js_path = os.path.join(ROOT, "03_reference", "src", "data.js")
    os.makedirs(os.path.dirname(js_path), exist_ok=True)
    with open(js_path, "w", encoding="utf-8") as f:
        f.write("/* 由 02_inputs/tools/gen_inputs.py 生成（seed=%d），请勿手改；重跑生成器即可复现 */\n" % SEED)
        f.write("window.DC_DATA = ")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\nwindow.DC_PALETTE = ")
        json.dump(palette, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\nwindow.DC_SCENE = {\"thresholds\": ")
        json.dump(scene["thresholds"], f, ensure_ascii=False, separators=(",", ":"))
        f.write(", \"site\": ")
        json.dump(scene["site"], f, ensure_ascii=False, separators=(",", ":"))
        f.write(", \"windows\": ")
        json.dump(scene["windows"], f, ensure_ascii=False, separators=(",", ":"))
        f.write(", \"detailFields\": ")
        json.dump(scene["detailFields"], f, ensure_ascii=False, separators=(",", ":"))
        f.write(", \"fieldLabels\": ")
        json.dump(scene["fieldLabels"], f, ensure_ascii=False, separators=(",", ":"))
        f.write(", \"metrics\": ")
        json.dump(scene["metrics"], f, ensure_ascii=False, separators=(",", ":"))
        f.write("};\n")

    print("days=%d valid=%d missing=%d anomalies=%d anomaly_days=%d" % (
        len(days), sum(1 for d in days if not d["missing"]), len(MISSING_DAYS),
        sum(1 for d in days if d["pue"] and d["pue"] > PUE_ANOM), 3))
    print("7d weighted=%.4f naive=%.4f over=%d natural=%d" % (
        s7["weighted"], s7["naive"], s7["overDays"], s7["naturalHours"]))
    print("30d weighted=%.4f naive=%.4f over=%d natural=%d wetbulb=%d total_kwh=%d" % (
        s30["weighted"], s30["naive"], s30["overDays"], s30["naturalHours"], s30["wetbulbHours"], s30["total"]))
    print("boundary_pue=%s max_pue=%s@%s cooling_share=%.1f%%" % (
        days[13]["pue"], s30["maxPue"], s30["maxPueDate"], s30["coolingShare"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
