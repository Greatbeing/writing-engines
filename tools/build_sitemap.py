#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 docs/sitemap.xml 与 docs/robots.txt。

为什么需要：现在站点既没有 sitemap 也没有 robots.txt，搜索引擎只能靠外链
发现页面。304 个内容页里绝大多数没有任何外链指向，等于对爬虫隐身。

规则：
  · 跳转头（noindex）不进 sitemap——它们本来就该消失
  · 目录首页用带尾斜杠的规范 URL，单页用自身路径（与 canonical 一致）
  · lastmod 取 git 最后提交时间，没有 git 就用文件 mtime

用法：python tools/build_sitemap.py
"""
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DOCS = ROOT / "docs"
ORIGIN = "https://greatbeing.github.io/writing-engines"

RE_NOINDEX = re.compile(r'<meta\s+name="robots"\s+content="[^"]*noindex')

# 目录首页是入口页，优先级更高
PRIORITY_DIR = "0.8"
PRIORITY_HUB = "0.9"
PRIORITY_PAGE = "0.6"

HUBS = {"index.html", "eval/mirror/index.html", "engines/index.html",
        "lecture/index.html", "eval/index.html", "workbench/index.html", "atoms/index.html",
        "articles/index.html", "daily/index.html"}


def git_lastmod(p: Path) -> str:
    try:
        r = subprocess.run(
            ["git", "log", "-1", "--format=%cI", "--", str(p.relative_to(ROOT))],
            cwd=ROOT, capture_output=True, text=True, timeout=20)
        s = r.stdout.strip()
        if s:
            return s[:10]
    except Exception:  # noqa: BLE001
        pass
    return datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d")


def canon(rel: str) -> str:
    if rel.endswith("/index.html"):
        seg = rel[: -len("index.html")]
    elif rel == "index.html":
        seg = ""
    else:
        seg = rel
    return f"{ORIGIN}/{seg}"


def main():
    pages = sorted(DOCS.rglob("*.html"))
    rows, skipped = [], 0
    for p in pages:
        rel = p.relative_to(DOCS).as_posix()
        t = p.read_text(encoding="utf-8")
        if RE_NOINDEX.search(t):
            skipped += 1
            continue
        if rel in HUBS:
            pri = PRIORITY_HUB
        elif rel.endswith("/index.html") or rel == "index.html":
            pri = PRIORITY_DIR
        else:
            pri = PRIORITY_PAGE
        rows.append((canon(rel), git_lastmod(p), pri))

    rows.sort(key=lambda r: (r[2] != PRIORITY_HUB, r[2] != PRIORITY_DIR, r[0]))

    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url, lm, pri in rows:
        xml.append(f"  <url><loc>{url}</loc><lastmod>{lm}</lastmod>"
                   f"<changefreq>weekly</changefreq><priority>{pri}</priority></url>")
    xml.append("</urlset>")
    (DOCS / "sitemap.xml").write_text("\n".join(xml) + "\n", encoding="utf-8", newline="\n")

    robots = (
        "# 采风 · writing-engines\n"
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {ORIGIN}/sitemap.xml\n"
    )
    (DOCS / "robots.txt").write_text(robots, encoding="utf-8", newline="\n")

    print(f"sitemap.xml：{len(rows)} 个 URL（跳过 {skipped} 个 noindex 跳转页）")
    print(f"robots.txt：指向 {ORIGIN}/sitemap.xml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
