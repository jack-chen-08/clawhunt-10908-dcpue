# 04_rubric/negatives · 负例（校验器有效性）

负例**不存副本**（避免仓库膨胀），由脚本现算：把 `pkg/` 整包复制到临时目录 → 只改坏 `03_reference/src/app.js`
一处 → 重跑 `04_rubric/check_reference.py --dir <临时副本>` → 记 `SUMMARY` 与失败项。

```bash
cd pkg && python3 evidence/negatives/make_negatives.py   # -> evidence/negatives/negative_results.json
```

| 负例 | 改坏点（口径级） | 期望 | 最近实测 |
|---|---|---|---|
| N1 | `avgPue` 换成日 PUE 算术平均（丢能耗加权） | FAIL 且命中 Q1/Q2/Q3 | 29/36 FAIL |
| N2 | 自然冷却小时换成「仅湿球达标」（丢冷机停机双条件） | FAIL 且命中 Q7 | 34/36 FAIL |
| N3 | 异常日判定 `> 1.55` 改成 `>= 1.55`（边界日误判） | FAIL 且命中 Q9 | 34/36 FAIL |
| N4 | 缺测日按 0 补进序列（不排除缺测） | FAIL 且命中 Q11 | 29/36 FAIL |

> 判红结果与命中项存在 `evidence/negatives/negative_results.json`；脚本要求 4/4 判红才退 0。
