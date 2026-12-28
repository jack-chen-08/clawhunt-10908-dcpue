#!/usr/bin/env bash
# 10908 · 一键出证据：参考成品 36 条断言 + 4 个负例 + 来源清单对账。
# 所有 evidence 文本首行带 `run_at: <date -Is>` 时间戳。
set -u
cd "$(dirname "$0")/.."
STAMP="$(date -Is)"
mkdir -p evidence/shots

# 1) 参考图拷贝进 evidence/shots（来自 02_inputs/参考图，代码真跑截图）
cp -f 02_inputs/参考图/p01_PUE近7天_默认.png evidence/shots/shot_01_7d_default.png
cp -f 02_inputs/参考图/p02_PUE近30天_异常日选中.png evidence/shots/shot_02_30d_anomaly_selected.png
cp -f 02_inputs/参考图/p03_冷冻水与自然冷却_30天.png evidence/shots/shot_03_30d_natural.png

# 2) 参考成品验收（36 条断言）
TMP="$(mktemp)"
python3 04_rubric/check_reference.py --json evidence/verify_reference.json \
        --shot evidence/shots/shot_04_check_7d.png > "$TMP" 2> evidence/check_reference.stderr
RC=$?
{
  echo "run_at: $STAMP"
  echo "cmd: python3 04_rubric/check_reference.py --json evidence/verify_reference.json --shot evidence/shots/shot_04_check_7d.png"
  echo "exit_code: $RC"
  echo "env: $(uname -sr) / $(python3 -V 2>&1)"
  echo "---"
  cat "$TMP"
} > evidence/verify_reference.txt
rm -f "$TMP"

# 3) 负例（4 个改坏副本必须全部判红）
{
  echo "run_at: $STAMP"
  echo "cmd: python3 evidence/negatives/make_negatives.py"
  python3 evidence/negatives/make_negatives.py 2>/dev/null
  echo "neg_exit_code: $?"
} > evidence/verify_reference_neg.txt

# 4) 来源清单对账 + 外链/凭据扫描（先重建清单，把本轮新出的 shots 收进 manifest）
python3 verify_sources.py --build > /dev/null
{
  echo "run_at: $STAMP"
  echo "cmd: python3 verify_sources.py"
  python3 verify_sources.py
} > evidence/verify_sources.txt

echo "== verify_reference =="; head -8 evidence/verify_reference.txt; tail -1 evidence/verify_reference.txt
echo "== negatives =="; tail -6 evidence/verify_reference_neg.txt
echo "== verify_sources =="; tail -1 evidence/verify_sources.txt
