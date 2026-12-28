#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""10908 · 澄洋云 DC-7 机房 PUE 与制冷能耗看板 —— 参考成品验收器（36 条断言）

用法：
    python3 04_rubric/check_reference.py                 # 验收本包 03_reference/
    python3 04_rubric/check_reference.py --dir <副本>    # 验收改坏的副本（负例用）
    python3 04_rubric/check_reference.py --json <out>    # 落盘明细

断言分布：视觉/结构 8 + 交互/契约 10 + 定量/口径 18 = 36，全过 exit 0。
期望值一律由 02_inputs/data.json + scene.json 在 Python 侧独立重算，不从页面自述抄数。
"""
import argparse
import io
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

W, H = 1200, 900
LINE = dict(L=58, R=16, T=14, B=30, PW=1038, PH=192)
STACK = dict(T=8, PH=142, BOT=150)
SCAT = dict(L=36, R=8, PW=296)


# ---------------------------------------------------------------- python 侧独立重算
def vday(d):
    return (not d.get("missing")) and d.get("pue") is not None


def pymodel(data, scene, n):
    th = scene["thresholds"]
    cap = scene["site"]["itCapacityKw"]
    ds = data["days"][-n:]
    vs = [d for d in ds if vday(d)]
    it = sum(d["it_kwh"] for d in vs)
    cool = sum(d["cooling_kwh"] for d in vs)
    loss = sum(d["loss_kwh"] for d in vs)
    tot = sum(d["total_kwh"] for d in vs)
    peak = vs[0]
    for d in vs[1:]:
        if d["pue"] > peak["pue"]:
            peak = d
    last = vs[-1]
    return dict(
        ds=ds, vs=vs, it=it, cool=cool, loss=loss, tot=tot,
        weighted=tot / it, naive=sum(d["pue"] for d in vs) / len(vs),
        peak=peak, over=[d["date"] for d in vs if d["pue"] > th["pueAnomaly"]],
        nat=sum(d["natural_hours"] for d in vs), wbh=sum(d["wb_below_hours"] for d in vs),
        missing=[d["date"] for d in ds if not vday(d)], last=last,
        share=cool / tot * 100.0, loadRate=last["it_load_kw"] / cap * 100.0,
    )


def near(a, b, tol):
    return a is not None and abs(float(a) - float(b)) <= tol


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--shot", default=None)
    args = ap.parse_args()
    root = Path(args.dir).resolve() if args.dir else Path(__file__).resolve().parent.parent
    page_path = root / "03_reference" / "index.html"
    data = json.loads((root / "02_inputs" / "data.json").read_text(encoding="utf-8"))
    scene = json.loads((root / "02_inputs" / "scene.json").read_text(encoding="utf-8"))
    th = scene["thresholds"]
    by_date = {d["date"]: d for d in data["days"]}
    m7, m30 = pymodel(data, scene, 7), pymodel(data, scene, 30)
    recs = []

    def add(cid, name, ok, detail=""):
        recs.append(dict(id=cid, name=name, ok=bool(ok), detail=str(detail)[:300]))
        print(("PASS %s %s %s" % (cid, name, detail)).rstrip())

    def safe(cid, name, fn):
        try:
            ok, detail = fn()
        except Exception as exc:  # 断言内部异常也算不通过，不中断整轮
            ok, detail = False, "EXC %s: %s" % (type(exc).__name__, exc)
        add(cid, name, ok, detail)

    console_errs, page_errs, reqs, failed = [], [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport=dict(width=W, height=H))
        page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errs.append(str(e)))
        page.on("request", lambda r: reqs.append(r.url))
        page.on("requestfailed", lambda r: failed.append(r.url))
        page.goto(page_path.as_uri())
        page.wait_for_function("window.Dashboard && window.Dashboard.state && window.Dashboard.state.ready", timeout=15000)
        page.wait_for_timeout(120)

        def state():
            return json.loads(page.evaluate("JSON.stringify(window.Dashboard.getState())"))

        def sw(n):
            page.click('[data-testid="range-%d"]' % n)
            page.wait_for_timeout(80)

        def sel(ds):
            page.click('#chart [data-testid="day"][data-date="%s"]' % ds)
            page.wait_for_timeout(60)

        def cnt(sel_str):
            return page.locator(sel_str).count()

        def attrs(sel_str, name):
            return page.eval_on_selector_all(sel_str, "(els, n) => els.map(e => e.getAttribute(n))", name)

        # ---------------- 视觉 / 结构 8 条 ----------------
        def v1():
            need = ["sum-pue", "sum-peak", "sum-cool", "sum-nat", "sum-over", "chart", "stack-chart",
                    "gauge", "scatter-chart", "tooltip", "range-7", "range-30", "day-rows", "anomaly-list"]
            miss = [i for i in need if cnt('[data-testid="%s"]' % i) != 1]
            types = attrs('[data-testid="chart"], [data-testid="stack-chart"], [data-testid="gauge"], [data-testid="scatter-chart"]', "data-chart-type")
            pressed = [page.get_attribute('[data-testid="range-7"]', "aria-pressed"),
                       page.get_attribute('[data-testid="range-30"]', "aria-pressed")]
            return (not miss and types == ["line", "stacked", "donut", "scatter"] and pressed == ["true", "false"],
                    "missing=%s types=%s pressed=%s" % (miss, types, pressed))

        def v2():
            vals = [page.get_attribute('[data-testid="%s"]' % t, "data-value") or ""
                    for t in ["sum-pue", "sum-peak", "sum-cool", "sum-nat", "sum-over"]]
            body = page.inner_text(".summary")
            ok = all(v.strip() != "" and v != "–" for v in vals) and "PUE" in body and "1.55" in body
            return ok, "values=%s" % vals

        def v3():
            sw_, sh, ah = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.scrollHeight, document.getElementById('app').scrollHeight]")
            return sw_ <= W and sh <= H and ah <= H, "scrollW=%s scrollH=%s appH=%s" % (sw_, sh, ah)

        shot = None

        def v4():
            nonlocal shot
            shot = page.screenshot()
            if args.shot:
                Path(args.shot).write_bytes(shot)
            from PIL import Image
            img = Image.open(io.BytesIO(shot)).convert("RGB")
            n = len(set(img.getdata()))
            return n >= 24, "unique_colors=%d" % n

        def v5():
            from PIL import Image
            from PIL.ImageStat import Stat
            img = Image.open(io.BytesIO(shot or page.screenshot())).convert("RGB")
            mean = sum(Stat(img).mean) / 3.0
            return mean > 200, "mean_luminance=%.1f" % mean

        def v6():
            ext = [u for u in reqs if not (u.startswith("file://") or u.startswith("data:") or u.startswith("blob:"))]
            return (not console_errs and not page_errs and not failed and not ext,
                    "console=%d pageerr=%d failed=%d external=%d" % (len(console_errs), len(page_errs), len(failed), len(ext)))

        def v7():
            aria = page.get_attribute("#chart", "aria-label") or ""
            role = page.get_attribute("#chart", "role")
            grid = cnt("#g-grid line")
            tl = page.get_attribute('[data-testid="thresh-line"]', "data-upper")
            tb = page.get_attribute('[data-testid="thresh-band"]', "data-upper")
            leg = cnt("#legend span")
            ok = role == "img" and all(k in aria for k in ["PUE", "7", "折线"]) and grid >= 5 and tl == "1.55" and tb == "1.55" and leg >= 3
            return ok, "role=%s aria=%s grid=%d upper=%s/%s legend=%d" % (role, aria[:40], grid, tl, tb, leg)

        def v8():
            sw(7)
            days = page.evaluate("[...document.querySelectorAll('#chart [data-testid=\"day\"]')].map(e => [e.getAttribute('data-date'), e.getAttribute('data-missing')])")
            miss = [d for d, m in days if m == "1"]
            pts = attrs('#chart [data-testid="pt"]', "data-date")
            polys = cnt('#chart [data-testid="line-path"]')
            bars = cnt('[data-testid="bar-day"]')
            bmiss = cnt('[data-testid="bar-day"][data-missing="1"]')
            segs_in_miss = page.evaluate("document.querySelectorAll('[data-testid=\"bar-day\"][data-missing=\"1\"] [data-testid=\"stack-seg\"]').length")
            ok = (len(days) == 7 and miss == m7["missing"] and len(pts) == len(m7["vs"]) and m7["missing"][0] not in pts
                  and polys >= 2 and bars == 7 and bmiss == 1 and segs_in_miss == 0)
            return ok, "day=%d miss=%s pts=%d polys=%d bars=%d bmiss=%d segInMiss=%d" % (len(days), miss, len(pts), polys, bars, bmiss, segs_in_miss)

        # ---------------- 交互 / 契约 10 条 ----------------
        def f1():
            s = state()
            need = ["ready", "range", "chartType", "avgPue", "naiveAvgPue", "maxPueDate", "maxPue", "coolingShare",
                    "naturalHours", "wetbulbHours", "overDays", "validDays", "totalDays", "missingDays", "anomalies",
                    "activeDay", "totals", "mwh", "occupancy", "loadRate", "itCapacityKw", "unit"]
            miss = [k for k in need if k not in s]
            sub = all(k in s.get("totals", {}) for k in ["it", "cooling", "loss", "total"])
            return (not miss and sub and s["ready"] is True and s["unit"] == "kWh",
                    "missing=%s totals_sub=%s" % (miss, sub))

        def f2():
            sw(7)
            s = state()
            ok = (s["range"] == 7 and s["activeDay"] == m7["vs"][-1]["date"] and s["validDays"] == 6
                  and s["missingDays"] == 1 and s["overDays"] == 1 and near(s["avgPue"], m7["weighted"], 0.0015))
            return ok, "range=%s active=%s valid=%s miss=%s over=%s avg=%.3f" % (
                s["range"], s["activeDay"], s["validDays"], s["missingDays"], s["overDays"], s["avgPue"])

        def f3():
            sw(7)
            got = dict(day=cnt('#chart [data-testid="day"]'), pt=cnt('#chart [data-testid="pt"]'),
                       bar=cnt('[data-testid="bar-day"]'), seg=cnt('[data-testid="stack-seg"]'),
                       scat=cnt('[data-testid="scatter-pt"]'), anom=cnt('[data-testid="anom-item"]'))
            exp = dict(day=7, pt=6, bar=7, seg=18, scat=6, anom=1)
            return got == exp, "got=%s exp=%s" % (got, exp)

        def f4():
            sw(30)
            s = state()
            got = dict(day=cnt('#chart [data-testid="day"]'), pt=cnt('#chart [data-testid="pt"]'),
                       bar=cnt('[data-testid="bar-day"]'), seg=cnt('[data-testid="stack-seg"]'),
                       scat=cnt('[data-testid="scatter-pt"]'), anom=cnt('[data-testid="anom-item"]'))
            exp = dict(day=30, pt=28, bar=30, seg=84, scat=28, anom=3)
            pressed = [page.get_attribute('[data-testid="range-7"]', "aria-pressed"), page.get_attribute('[data-testid="range-30"]', "aria-pressed")]
            title = page.inner_text("#chart-title")
            ok = got == exp and s["range"] == 30 and pressed == ["false", "true"] and "30" in title and page.get_attribute("#chart", "data-range") == "30"
            return ok, "got=%s pressed=%s title=%s" % (got, pressed, title)

        def f5():
            sw(30)
            sw(7)
            s = state()
            ok = (s["range"] == 7 and cnt('#chart [data-testid="day"]') == 7 and cnt('#chart [data-testid="pt"]') == 6
                  and near(s["avgPue"], m7["weighted"], 0.0015))
            return ok, "range=%s day=%d pt=%d avg=%.3f" % (s["range"], cnt('#chart [data-testid="day"]'), cnt('#chart [data-testid="pt"]'), s["avgPue"])

        def f6():
            sw(30)
            page.hover('#chart [data-testid="day"][data-date="2026-12-23"]')
            page.wait_for_timeout(80)
            hidden = page.get_attribute('[data-testid="tooltip"]', "hidden")
            date = page.get_attribute('[data-testid="tooltip"]', "data-date")
            val = page.get_attribute('[data-testid="tooltip"]', "data-value")
            txt = page.inner_text('[data-testid="tooltip"]')
            page.mouse.move(4, 4)
            page.wait_for_timeout(80)
            hidden2 = page.get_attribute('[data-testid="tooltip"]', "hidden")
            ok = (hidden is None and date == "2026-12-23" and near(val, by_date["2026-12-23"]["pue"], 0.001)
                  and "异常" in txt and "PUE" in txt and hidden2 is not None)
            return ok, "hidden=%s date=%s val=%s txt=%s afterMoveHidden=%s" % (hidden, date, val, txt.replace("\n", " "), hidden2)

        def f7():
            sw(30)
            sel("2026-12-23")
            s = state()
            selected = attrs('#chart [data-testid="day"][data-selected="1"]', "data-date")
            rows = cnt("#day-rows li")
            badge = page.inner_text('[data-testid="day-badge"]')
            live = page.inner_text("#aria-live")
            pv = page.get_attribute('#day-rows li[data-field="pue"]', "data-value")
            ok = (s["activeDay"] == "2026-12-23" and selected == ["2026-12-23"] and rows == 7
                  and "异常" in badge and "2026-12-23" in live and near(pv, by_date["2026-12-23"]["pue"], 0.001))
            return ok, "active=%s sel=%s rows=%s badge=%s live=%s pue=%s" % (s["activeDay"], selected, rows, badge, live[:40], pv)

        def f8():
            sw(30)
            page.click('[data-testid="anom-item"][data-date="2026-12-05"]')
            page.wait_for_timeout(60)
            s = state()
            badge = page.inner_text('[data-testid="day-badge"]')
            ok = s["activeDay"] == "2026-12-05" and "异常" in badge and page.inner_text("#day-date").endswith("2026-12-05")
            return ok, "active=%s badge=%s date=%s" % (s["activeDay"], badge, page.inner_text("#day-date"))

        def f9():
            sw(30)
            sel("2026-12-27")
            seq = []
            for _ in range(3):
                page.keyboard.press("ArrowLeft")
                page.wait_for_timeout(50)
                seq.append(state()["activeDay"])
            ok = seq == ["2026-12-26", "2026-12-25", "2026-12-23"]
            return ok, "seq=%s" % seq

        def f10():
            sw(30)
            sel("2026-12-24")
            s = state()
            badge = page.inner_text('[data-testid="day-badge"]')
            vals = page.eval_on_selector_all("#day-rows li", "els => els.map(e => e.getAttribute('data-value'))")
            live = page.inner_text("#aria-live")
            ok = (s["activeDay"] == "2026-12-24" and "缺测" in badge and len(vals) == 7 and all((v or "") == "" for v in vals)
                  and "缺测" in live)
            return ok, "active=%s badge=%s vals=%s live=%s" % (s["activeDay"], badge, vals, live[:30])

        # ---------------- 定量 / 口径 18 条 ----------------
        def q1():
            sw(7)
            s = state()
            ok = near(s["avgPue"], m7["weighted"], 0.0015) and s["validDays"] == 6 and s["missingDays"] == 1
            return ok, "avg=%.4f exp=%.4f valid=%s miss=%s" % (s["avgPue"], m7["weighted"], s["validDays"], s["missingDays"])

        def q2():
            sw(30)
            s = state()
            return near(s["avgPue"], m30["weighted"], 0.0015), "avg=%.4f exp=%.4f" % (s["avgPue"], m30["weighted"])

        def q3():
            sw(7)
            s = state()
            tile = page.get_attribute('[data-testid="sum-pue"]', "data-value")
            d = abs(s["naiveAvgPue"] - s["avgPue"])
            ok = (near(s["naiveAvgPue"], m7["naive"], 0.0015) and d > 0.004 and near(tile, s["avgPue"], 0.001))
            return ok, "avg=%.4f naive=%.4f diff=%.4f tile=%s" % (s["avgPue"], s["naiveAvgPue"], d, tile)

        def q4():
            sw(30)
            s = state()
            tile = page.get_attribute('[data-testid="sum-peak"]', "data-value")
            ok = (s["maxPueDate"] == m30["peak"]["date"] and near(s["maxPue"], m30["peak"]["pue"], 0.001) and tile == m30["peak"]["date"])
            return ok, "date=%s pue=%s exp=%s/%s tile=%s" % (s["maxPueDate"], s["maxPue"], m30["peak"]["date"], m30["peak"]["pue"], tile)

        def q5():
            sw(7)
            s = state()
            tile = page.get_attribute('[data-testid="sum-cool"]', "data-value")
            return near(s["coolingShare"], m7["share"], 0.15) and near(tile, m7["share"], 0.15), "share=%.2f exp=%.2f tile=%s" % (s["coolingShare"], m7["share"], tile)

        def q6():
            sw(30)
            s = state()
            alt = m30["cool"] / m30["it"] * 100.0
            ok = near(s["coolingShare"], m30["share"], 0.15) and abs(alt - m30["share"]) > 3.0
            return ok, "share=%.2f exp=%.2f alt(cool/it)=%.2f" % (s["coolingShare"], m30["share"], alt)

        def q7():
            sw(30)
            s = state()
            ok = s["naturalHours"] == m30["nat"] and s["wetbulbHours"] == m30["wbh"] and (m30["wbh"] - m30["nat"]) >= 50
            return ok, "nat=%s exp=%s wbh=%s exp=%s gap=%s" % (s["naturalHours"], m30["nat"], s["wetbulbHours"], m30["wbh"], m30["wbh"] - m30["nat"])

        def q8():
            d = by_date["2026-12-23"]
            sw(30)
            sel("2026-12-23")
            pv = page.get_attribute('#day-rows li[data-field="natural_hours"]', "data-value")
            ok = d["wb_below_hours"] > 0 and d["natural_hours"] == 0 and pv == "0"
            return ok, "wb_below=%s natural=%s row=%s" % (d["wb_below_hours"], d["natural_hours"], pv)

        def q9():
            b = by_date["2026-12-11"]
            sw(30)
            s30 = state()
            sw(7)
            s7 = state()
            ok = (s30["overDays"] == 3 == len(m30["over"]) and s7["overDays"] == 1
                  and abs(b["pue"] - 1.55) < 1e-9 and "2026-12-11" not in s30["anomalies"])
            return ok, "over30=%s over7=%s boundary_pue=%s in_anom=%s" % (s30["overDays"], s7["overDays"], b["pue"], "2026-12-11" in s30["anomalies"])

        def q10():
            sw(30)
            s = state()
            bad = [d["date"] for d in data["days"] if vday(d) and abs(d["it_kwh"] + d["cooling_kwh"] + d["loss_kwh"] - d["total_kwh"]) > 1e-6]
            t = s["totals"]
            ok = (t["it"] == m30["it"] and t["cooling"] == m30["cool"] and t["loss"] == m30["loss"] and t["total"] == m30["tot"]
                  and not bad and near(s["mwh"]["total"], m30["tot"] / 1000.0, 0.002) and "MWh" in page.inner_text(".stack-card"))
            return ok, "totals=%s mwh=%s baddays=%s" % (t, s["mwh"].get("total"), bad)

        def q11():
            sw(30)
            s = state()
            sub = page.inner_text('[data-testid="sum-pue"]')
            naive_zero = sum(d["pue"] for d in m30["vs"]) / 30.0
            ok = (s["validDays"] == 28 and s["missingDays"] == 2 and "28" in sub and "2" in sub
                  and abs(naive_zero - m30["weighted"]) > 0.02)
            return ok, "valid=%s miss=%s sub=%s naiveZero=%.3f weighted=%.3f" % (s["validDays"], s["missingDays"], sub.replace("\n", " ")[:60], naive_zero, m30["weighted"])

        def q12():
            sw(30)
            bars = page.eval_on_selector_all('[data-testid="bar-day"]', """els => els.map(b => ({
                date: b.getAttribute('data-date'), kwh: +b.getAttribute('data-kwh'),
                segs: [...b.querySelectorAll('[data-testid="stack-seg"]')].map(s => ({
                    part: s.getAttribute('data-part'), kwh: +s.getAttribute('data-kwh'),
                    h: +s.getAttribute('data-h'), y: +s.getAttribute('y')}))}))""")
            ratios, badbar, badsum, parts_ok = [], [], [], True
            for b in bars:
                if not b["segs"]:
                    continue
                hs = sum(s["h"] for s in b["segs"])
                top = min(s["y"] for s in b["segs"])
                for s in b["segs"]:
                    ratios.append(s["h"] / s["kwh"])
                if abs((STACK["BOT"] - top) - hs) > 0.6:
                    badbar.append(b["date"])
                if abs(sum(s["kwh"] for s in b["segs"]) - b["kwh"]) > 1e-6:
                    badsum.append(b["date"])
                if [s["part"] for s in b["segs"]] != ["it", "cooling", "loss"]:
                    parts_ok = False
            spread = (max(ratios) - min(ratios)) / (sum(ratios) / len(ratios))
            ok = len(bars) == 30 and len(ratios) == 84 and spread < 0.02 and not badbar and not badsum and parts_ok
            return ok, "bars=%d segs=%d spread=%.4f badbar=%s badsum=%s parts=%s" % (len(bars), len(ratios), spread, badbar, badsum, parts_ok)

        def q13():
            sw(30)
            pts = page.eval_on_selector_all('#chart [data-testid="pt"]', "els => els.map(e => [e.getAttribute('data-date'), +e.getAttribute('cy')])")
            pmap = {d["date"]: d["pue"] for d in m30["vs"]}
            errs, ys = [], []
            for date, cy in pts:
                exp = LINE["T"] + (th["pueAxisMax"] - pmap[date]) / (th["pueAxisMax"] - th["pueAxisMin"]) * LINE["PH"]
                errs.append(abs(cy - exp))
                ys.append((date, cy))
            hi = max(m30["vs"], key=lambda d: d["pue"])["date"]
            lo = min(m30["vs"], key=lambda d: d["pue"])["date"]
            dmap = dict(ys)
            ok = (len(pts) == 28 and max(errs) < 1.5 and dmap[hi] == min(dmap.values()) and dmap[lo] == max(dmap.values())
                  and not any(d["date"] in dmap for d in m30["ds"] if not vday(d)))
            return ok, "pts=%d maxerr=%.2f top=%s bottom=%s" % (len(pts), max(errs), hi, lo)

        def q14():
            sw(30)
            flagged = page.evaluate("[...document.querySelectorAll('#chart [data-testid=\"day\"][data-anomaly=\"1\"]')].map(e => e.getAttribute('data-date'))")
            marks = attrs('#chart [data-testid="anom-mark"]', "data-date")
            ok = sorted(flagged) == sorted(m30["over"]) == sorted(marks)
            return ok, "flagged=%s marks=%s exp=%s" % (sorted(flagged), sorted(marks), sorted(m30["over"]))

        def q15():
            sw(30)
            pts = page.eval_on_selector_all('[data-testid="scatter-pt"]', "els => els.map(e => [e.getAttribute('data-date'), +e.getAttribute('data-wb'), +e.getAttribute('data-pue'), +e.getAttribute('data-nat'), +e.getAttribute('cx')])")
            bad, naterr, xerr = [], [], []
            nat_py = []
            for date, wb, pue, nat, cx in pts:
                d = by_date[date]
                if abs(wb - d["wetbulb_c"]) > 0.051 or abs(pue - d["pue"]) > 0.0006 or nat != d["natural_hours"]:
                    bad.append(date)
                if d["natural_hours"] > 0:
                    nat_py.append(date)
                exp = SCAT["L"] + (wb - th["scatterWbMin"]) / (th["scatterWbMax"] - th["scatterWbMin"]) * SCAT["PW"]
                xerr.append(abs(cx - exp))
            exp_nat = [d["date"] for d in m30["vs"] if d["natural_hours"] > 0]
            ok = len(pts) == 28 and not bad and max(xerr) < 1.5 and sorted(nat_py) == sorted(exp_nat) and len(exp_nat) > 0
            return ok, "pts=%d bad=%s maxXErr=%.2f natPts=%d" % (len(pts), bad[:3], max(xerr), len(nat_py))

        def q16():
            sw(30)
            s = state()
            donut = page.get_attribute('[data-testid="donut"]', "data-value")
            lg = page.get_attribute('[data-testid="load-gauge"]', "data-value")
            tiles = {t: page.get_attribute('[data-testid="%s"]' % t, "data-value") for t in ["sum-pue", "sum-peak", "sum-cool", "sum-nat", "sum-over"]}
            ok = (near(donut, m30["last"]["rack_occupancy_pct"], 0.06) and near(lg, m30["loadRate"], 0.06)
                  and near(s["occupancy"], m30["last"]["rack_occupancy_pct"], 0.06) and near(s["loadRate"], m30["loadRate"], 0.06)
                  and near(tiles["sum-pue"], s["avgPue"], 0.001) and tiles["sum-nat"] == str(s["naturalHours"])
                  and tiles["sum-over"] == str(s["overDays"]) and tiles["sum-peak"] == s["maxPueDate"])
            return ok, "donut=%s exp=%s lg=%s exp=%.1f tiles=%s" % (donut, m30["last"]["rack_occupancy_pct"], lg, m30["loadRate"], tiles)

        def q17():
            sw(7)
            page.hover('#chart [data-testid="day"][data-date="2026-12-26"]')
            page.wait_for_timeout(80)
            txt = page.inner_text('[data-testid="tooltip"]').replace("\n", " ")
            val = page.get_attribute('[data-testid="tooltip"]', "data-value")
            ok = ("PUE" in txt and "正常" in txt and near(val, by_date["2026-12-26"]["pue"], 0.001))
            return ok, "txt=%s val=%s" % (txt, val)

        def q18():
            body = page.inner_text("#app")
            src = (root / "03_reference" / "src" / "app.js").read_text(encoding="utf-8")
            s = state()
            ok = ("能耗加权" in body and "1.55" in body and "阈值" in body and "naiveAvgPue" in json.dumps(s)
                  and abs(s["naiveAvgPue"] - s["avgPue"]) > 0.0005 and "weighted" in src and "naive" in src)
            return ok, "加权文案=%s naive暴露=True" % ("能耗加权" in body)

        safe("V1", "结构齐备：5 摘要/4 图/2 按钮/aria-pressed 互斥", v1)
        safe("V2", "摘要 5 块 data-value 非空且含 PUE/1.55 文案", v2)
        safe("V3", "1200×900 无滚动溢出", v3)
        safe("V4", "唯一色数 ≥ 24", v4)
        safe("V5", "平均亮度 > 200（明亮浅色、非暗调）", v5)
        safe("V6", "console 0 / pageerror 0 / 失败 0 / 外链 0", v6)
        safe("V7", "主图 role/aria/grid/阈值带/图例", v7)
        safe("V8", "缺测日可视化：断线、无点、留空柱", v8)
        safe("F1", "getState 契约字段齐备", f1)
        safe("F2", "默认态：7 天 / 末有效日选中 / 有效 6 缺测 1", f2)
        safe("F3", "7 天图元计数（day/pt/bar/seg/scatter/anom）", f3)
        safe("F4", "切 30 天：计数、aria-pressed、标题与 data-range", f4)
        safe("F5", "切回 7 天状态复位", f5)
        safe("F6", "悬停 12-23：浮层显示异常与 PUE，移出隐藏", f6)
        safe("F7", "点击选日 12-23：唯一选中、7 行明细、badge/aria-live", f7)
        safe("F8", "点异常日胶囊 12-05 跳转选中", f8)
        safe("F9", "键盘 ← 逐日回退并跳过缺测日", f9)
        safe("F10", "点缺测日 12-24：badge 缺测、7 行全空", f10)
        safe("Q1", "7 天加权均值 PUE = Σtotal/Σit", q1)
        safe("Q2", "30 天加权均值 PUE = Σtotal/Σit", q2)
        safe("Q3", "陷阱 T1：加权≠算术平均（差>0.004）且主值取加权", q3)
        safe("Q4", "30 天最高 PUE 日与数值", q4)
        safe("Q5", "7 天制冷占比 = cooling/total", q5)
        safe("Q6", "30 天制冷占比且分母为总能耗（非 IT）", q6)
        safe("Q7", "自然冷却小时=双条件计数，且严格小于仅湿球达标", q7)
        safe("Q8", "陷阱 T2 有牙：异常日湿球达标>0 但自然冷却=0", q8)
        safe("Q9", "超阈值天数 30/7 且边界日 1.55 严格不计", q9)
        safe("Q10", "分项合计/单位换算 MWh=1000kWh/逐日加和", q10)
        safe("Q11", "陷阱 T3：2 个缺测日排除、不按 0 摊薄", q11)
        safe("Q12", "堆叠柱 84 段等比映射 + 段和=柱总高/总 kWh", q12)
        safe("Q13", "折线 28 点 y 位置线性、缺测无点、峰谷方向", q13)
        safe("Q14", "异常日高亮集合 = 严格 >1.55 的 3 天", q14)
        safe("Q15", "散点 28 点数值与 x 位置对拍", q15)
        safe("Q16", "上架率环图/负载率仪表/摘要与状态一致", q16)
        safe("Q17", "第二日 12-26 浮层数值与文案", q17)
        safe("Q18", "口径声明（加权/1.55）+ 对照值 naiveAvgPue 暴露", q18)

        browser.close()

    passed = sum(1 for r in recs if r["ok"])
    total = len(recs)
    verdict = "PASS" if passed == total else "FAIL"
    print("SUMMARY %d/%d passed verdict=%s" % (passed, total, verdict))
    if args.json:
        Path(args.json).write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
