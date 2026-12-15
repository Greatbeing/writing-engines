#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""站点 SEO 完整性回归。

2026-12-15 事故：pipeline 的 do_publish / rebuild_site 重建站点时只跑部分生成器，
漏了 seal_seo.py 与 build_sitemap.py。结果是每轮闭环把 175 个页面的 SEO 块
抹成裸 `<!--SEO-->` 占位符，canonical 与 og:* 全部消失，要等次日 maint-build 才补回。
生成器自己不会报错，页面照常渲染，所以没有任何信号——只能靠这条测试兜住。

三条检查：
  1. 任何页面不得残留 `<!--SEO-->` 占位符（说明 seal_seo 没跑到）；
  2. 每个页面必须有 canonical，或明确 noindex；
  3. sitemap 收录数 + noindex 页数 应等于 HTML 页面数。
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
MARK = "<!--SEO-->"
RE_CANON = re.compile(r'<link rel="canonical"')
RE_NOINDEX = re.compile(r'<meta\s+name="robots"\s+content="[^"]*noindex')
RE_LOC = re.compile(r"<loc>")


def main():
    if not DOCS.is_dir():
        print("[skip] 没有 docs/，跳过")
        return 0
    pages = sorted(DOCS.rglob("*.html"))
    if not pages:
        print("[skip] docs/ 下没有 HTML，跳过")
        return 0

    left_mark, no_canon, noindex = [], [], 0
    for p in pages:
        t = p.read_text(encoding="utf-8", errors="replace")
        rel = p.relative_to(DOCS).as_posix()
        if MARK in t:
            left_mark.append(rel)
            continue
        if RE_NOINDEX.search(t):
            noindex += 1
            continue
        if not RE_CANON.search(t):
            no_canon.append(rel)

    bad = []
    if left_mark:
        bad.append(f"{len(left_mark)} 页残留 {MARK} 占位符（seal_seo.py 没跑到）：{left_mark[:5]}")
    if no_canon:
        bad.append(f"{len(no_canon)} 页缺 canonical 且非 noindex：{no_canon[:5]}")

    sm = DOCS / "sitemap.xml"
    if sm.exists():
        n = len(RE_LOC.findall(sm.read_text(encoding="utf-8")))
        expect = len(pages) - noindex
        if n != expect:
            bad.append(f"sitemap 收录 {n} 条，应为 {expect}（{len(pages)} 页 − {noindex} noindex）")

    if bad:
        for b in bad:
            print("✗", b)
        return 1
    print(f"✓ {len(pages)} 页：无 SEO 占位符残留、canonical 齐全（{noindex} 页 noindex）、sitemap 一致")
    return 0


# 中文 Windows 控制台是 GBK，直接打印 ✓/✗ 会 UnicodeEncodeError（测试其实是通过的）。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:                          # noqa: BLE001
    pass


if __name__ == "__main__":
    sys.exit(main())
