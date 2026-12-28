#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""10908 · 负例生成器 —— 把参考成品改坏 4 处（各自只错一个口径），验证 check_reference.py 能判红。

用法：
    python3 evidence/negatives/make_negatives.py

做法：整包复制到临时目录 → 对 03_reference/src/app.js 做单点字符串替换（替换必须命中，
否则脚本报错退出）→ 用 04_rubric/check_reference.py --dir <改坏副本> 实跑 → 收集判红项。
结果写入 evidence/negatives/negative_results.json（4 个负例必须全部 verdict=FAIL，脚本才 exit 0）。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # pkg/
CHECK = ROOT / "04_rubric" / "check_reference.py"
OUT = Path(__file__).resolve().parent / "negative_results.json"

MUTS = [
    dict(
        id="N1", name="均值改算术平均（丢掉能耗加权）",
        old="avgPue: rnd(m.weighted, 3),",
        new="avgPue: rnd(m.naive, 3),",
        expect_fail=["Q1", "Q2", "Q3"],
    ),
    dict(
        id="N2", name="自然冷却只数湿球达标（丢掉冷机停机双条件）",
        old="naturalHours: m.nat,",
        new="naturalHours: m.wbh,",
        expect_fail=["Q7", "Q16"],
    ),
    dict(
        id="N3", name="异常日阈值写成 >= 1.55（边界日误判为异常）",
        old="var over = vs.filter(function (d) { return d.pue > TH.pueAnomaly; });  // 严格大于",
        new="var over = vs.filter(function (d) { return d.pue >= TH.pueAnomaly; });  // 故意改坏",
        expect_fail=["Q9", "F4"],
    ),
    dict(
        id="N4", name="缺测日按 0 计入均值与图线（不排除缺测）",
        old="var vs = ds.filter(isValid);",
        new=("var vs = ds.map(function (d) { return isValid(d) ? d : Object.assign({}, d, "
             "{ missing: false, pue: 0, it_kwh: 0, cooling_kwh: 0, loss_kwh: 0, total_kwh: 0, "
             "natural_hours: 0, wb_below_hours: 0 }); });"),
        expect_fail=["Q11", "F3", "Q1"],
    ),
]


def main():
    results, all_red = [], True
    with tempfile.TemporaryDirectory(prefix="neg10908_") as tmp:
        for m in MUTS:
            dst = Path(tmp) / m["id"] / "pkg"
            shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "evidence", "__pycache__"))
            js = dst / "03_reference" / "src" / "app.js"
            src = js.read_text(encoding="utf-8")
            if m["old"] not in src:
                print("NEG_BROKEN %s 替换锚点未命中：%s" % (m["id"], m["old"][:50]))
                sys.exit(2)
            js.write_text(src.replace(m["old"], m["new"], 1), encoding="utf-8")
            jf = Path(tmp) / (m["id"] + ".json")
            proc = subprocess.run([sys.executable, str(CHECK), "--dir", str(dst), "--json", str(jf)],
                                  capture_output=True, text=True)
            last = [ln for ln in proc.stdout.splitlines() if ln.startswith("SUMMARY")]
            summary = last[-1] if last else "SUMMARY 0/0 passed verdict=MISSING"
            recs = json.loads(jf.read_text(encoding="utf-8")) if jf.exists() else []
            failed = [r["id"] for r in recs if not r["ok"]]
            dead = [cid for cid in m["expect_fail"] if cid not in failed]
            red = proc.returncode != 0 and summary.endswith("verdict=FAIL")
            all_red = all_red and red
            results.append(dict(id=m["id"], name=m["name"], mutation=m["old"][:60] + " → " + m["new"][:60],
                                verdict="FAIL" if red else "PASS(未判红!)", summary=summary,
                                failed_checks=failed, expect_fail=m["expect_fail"], expect_fail_hits=not dead,
                                expect_missed=dead, exit_code=proc.returncode))
            print("%s %s | %s | 判红=%s 预期命中=%s 失败项=%s" % (
                m["id"], m["name"], summary, red, not dead, ",".join(failed[:8])))
    OUT.write_text(json.dumps(dict(total=len(results), all_negative=all_red, cases=results),
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("NEGATIVES %d/%d 判红" % (sum(1 for r in results if r["verdict"] == "FAIL"), len(results)))
    sys.exit(0 if all_red else 1)


if __name__ == "__main__":
    main()
