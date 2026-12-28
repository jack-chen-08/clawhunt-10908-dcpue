#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""10908 · 生成 02_inputs/参考图/*.png —— 参考成品的三个关键态（代码真跑截图，非真实机房数据）。

用法：
    python3 02_inputs/tools/make_ref_shots.py
依赖：playwright + chromium（与 04_rubric/check_reference.py 相同环境）。
产出：
    02_inputs/参考图/p01_PUE近7天_默认.png
    02_inputs/参考图/p02_PUE近30天_异常日选中.png
    02_inputs/参考图/p03_冷冻水与自然冷却_30天.png
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "02_inputs" / "参考图"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport=dict(width=1200, height=900))
        pg.goto((ROOT / "03_reference" / "index.html").as_uri())
        pg.wait_for_function("window.Dashboard && window.Dashboard.state && window.Dashboard.state.ready")
        pg.wait_for_timeout(150)
        pg.screenshot(path=str(OUT / "p01_PUE近7天_默认.png"))
        pg.click('[data-testid="range-30"]')
        pg.wait_for_timeout(120)
        pg.screenshot(path=str(OUT / "p03_冷冻水与自然冷却_30天.png"))
        pg.click('#chart [data-testid="day"][data-date="2026-12-23"]')
        pg.hover('#chart [data-testid="day"][data-date="2026-12-23"]')
        pg.wait_for_timeout(150)
        pg.screenshot(path=str(OUT / "p02_PUE近30天_异常日选中.png"))
        b.close()
    for p in sorted(OUT.glob("*.png")):
        print("REF_SHOT %s %d bytes" % (p.name, p.stat().st_size))


if __name__ == "__main__":
    main()
