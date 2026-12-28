#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""10908 · 素材来源清单对账 + 外链/凭据扫描。

用法：
    python3 verify_sources.py            # 按 source-manifest.json 对账（默认）
    python3 verify_sources.py --build    # 重建 source-manifest.json（新增/改动素材后跑）

输出固定一行汇总（缺一不可）：
    verify_sources: files=<N> missing=0 mismatch=0 extra=0 external_links=0 credentials=0
退出码：0 = 五项全零；1 = 有非零项（明细打印在汇总行之前）。
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "source-manifest.json"

# 不纳入清单的易变/元文件（每次跑 evidence 都会重写，或本身就是清单）
VOLATILE = {
    "source-manifest.json",
    "evidence/verify_reference.txt",
    "evidence/verify_reference.json",
    "evidence/verify_reference_neg.txt",
    "evidence/verify_sources.txt",
    "evidence/check_reference.stderr",
    "evidence/shots/shot_04_check_7d.png",
}
VOLATILE_DIRS = (".git/", "__pycache__/", "evidence/negatives/__pycache__/")
TEXT_EXT = {".md", ".json", ".py", ".js", ".css", ".html", ".csv", ".sh", ".txt"}
ALLOWED_URLS = (
    "www.w3.org/2000/svg",                       # SVG 命名空间（不是网络请求）
    "github.com/jack-chen-08/clawhunt-10908-dcpue",  # 交付仓库地址
)
CRED_PATTERNS = [
    r"AKIA[0-9A-Z]{16}",
    r"ghp_[A-Za-z0-9]{20,}",
    r"gho_[A-Za-z0-9]{20,}",
    r"xox[baprs]-[A-Za-z0-9-]{10,}",
    r"BEGIN [A-Z ]*PRIVATE KEY",
    r"(?i)\b(api[_-]?key|access[_-]?token|secret[_-]?key|password|passwd)\b\s*[:=]",
]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def walk():
    out = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel in VOLATILE or any(rel.startswith(d) or ("/" + d) in ("/" + rel) for d in VOLATILE_DIRS):
            continue
        if "/__pycache__/" in "/" + rel or rel.startswith("__pycache__/"):
            continue
        out.append(rel)
    return out


def build():
    files = walk()
    entries = [dict(path=rel, bytes=(ROOT / rel).stat().st_size, sha256=sha256(ROOT / rel)) for rel in files]
    MANIFEST.write_text(json.dumps(dict(count=len(entries), files=entries), ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print("manifest rebuilt: %d files -> %s" % (len(entries), MANIFEST.name))
    return 0


def main():
    if "--build" in sys.argv:
        return build()
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries = {e["path"]: e for e in man["files"]}
    have = set(walk())
    missing = sorted(set(entries) - have)
    extra = sorted(have - set(entries))
    mismatch = []
    for rel, e in entries.items():
        p = ROOT / rel
        if not p.is_file():
            continue
        if p.stat().st_size != e["bytes"] or sha256(p) != e["sha256"]:
            mismatch.append(rel)
    # 外链与凭据扫描（文本文件）
    links, creds, cred_hits = [], [], []
    for rel in sorted(have):
        p = ROOT / rel
        if p.suffix.lower() not in TEXT_EXT:
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"https?://[^\s)」\"'>]+", txt):
            u = m.group(0)
            if not any(a in u for a in ALLOWED_URLS):
                links.append("%s: %s" % (rel, u[:80]))
        for pat in CRED_PATTERNS:
            for m in re.finditer(pat, txt):
                creds.append("%s: %s" % (rel, m.group(0)[:60]))
                cred_hits.append(rel)
    for rel in missing:
        print("MISSING  %s" % rel)
    for rel in mismatch:
        print("MISMATCH %s" % rel)
    for rel in extra:
        print("EXTRA    %s" % rel)
    for x in links:
        print("LINK     %s" % x)
    for x in creds:
        print("CRED     %s" % x)
    print("verify_sources: files=%d missing=%d mismatch=%d extra=%d external_links=%d credentials=%d" % (
        len(entries), len(missing), len(mismatch), len(extra), len(links), len(creds)))
    bad = len(missing) + len(mismatch) + len(extra) + len(links) + len(creds)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
