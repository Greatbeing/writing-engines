#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全站构建完后，按**实际文件路径**回填 canonical 与 og:* 标签。

为什么单独一步：page() 的二十来个调用点只知道 rel（相对前缀），
不知道自己写出的是哪个文件；靠栈帧猜不可靠。事后按路径补，100% 对得上。

canonical 指向规范化 URL：目录的 index.html 归到目录本身（带尾斜杠），
避免同一页被 `x/`、`x/index.html`、`x` 三个 URL 索引成重复内容。

用法：python tools/seal_seo.py        （须在全站构建之后）
"""
import html
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DOCS = ROOT / "docs"
ORIGIN = "https://greatbeing.github.io/writing-engines"

MARK = "<!--SEO-->"

RE_TITLE = re.compile(r"<title>(.*?)</title>", re.S)
RE_DESC = re.compile(r'<meta\s+name="description"\s+content="([^"]*)"')
RE_NOINDEX = re.compile(r'<meta\s+name="robots"\s+content="[^"]*noindex')


def canon_for(rel: str) -> str:
    """docs 内的相对路径 → 站点上的规范 URL。"""
    if rel.endswith("/index.html"):
        seg = rel[: -len("index.html")]
    elif rel == "index.html":
        seg = ""
    else:
        seg = rel
    return f"{ORIGIN}/{seg}"


def seal_one(p: Path) -> tuple[bool, str]:
    t = p.read_text(encoding="utf-8")
    rel = p.relative_to(DOCS).as_posix()

    m = RE_TITLE.search(t)
    if not m:
        return False, "无 <title>"
    title = m.group(1).strip()
    # title 里已经带了“ · 采风”后缀，og:title 用原样
    d = RE_DESC.search(t)
    desc = d.group(1) if d else ""
    url = canon_for(rel)

    # 跳转页（noindex）不加 canonical：它们本来就不该被索引
    if RE_NOINDEX.search(t):
        block = ""
    elif not desc:
        block = f'<link rel="canonical" href="{url}">'
    else:
        # 目录首页是集合页，用 website；单篇内容用 article
        og_type = "website" if rel.endswith("/index.html") or rel == "index.html" else "article"
        # 英文站（docs/en/）用英文站名，避免中文站名出现在英文页的分享卡片里
        site_name = "Caifeng" if rel.startswith("en/") else "采风"
        block = (
            f'<link rel="canonical" href="{url}">'
            f'<meta property="og:type" content="{og_type}">'
            f'<meta property="og:site_name" content="{site_name}">'
            f'<meta property="og:title" content="{html.escape(title)}">'
            f'<meta property="og:description" content="{html.escape(desc)}">'
            f'<meta property="og:url" content="{url}">'
            f'<meta name="twitter:card" content="summary">'
        )

    if MARK in t:
        new = t.replace(MARK, block, 1)
    elif not block:
        # noindex 页没有 SEO 要写（block 为空），也没有占位符 —— 无事可做。
        # 这里若落到下面的 else 分支，会往 </title> 后插一个空行，且每跑一次多一行
        # （实测 report.html 行数 2 → 3 → 4），属非幂等。
        return False, ""
    elif '<link rel="canonical"' in t:
        # 已经补过：整体替换旧块
        new = re.sub(r'<link rel="canonical"[^>]*>(?:<meta property="og:[^>]*>|<meta name="twitter:[^>]*>)*',
                     block, t, count=1)
    else:
        # 没有占位也没有旧块：插到 </title> 之后
        new = t.replace("</title>", "</title>\n" + block, 1)

    if new == t:
        return False, ""
    p.write_text(new, encoding="utf-8", newline="\n")
    return True, url


def main():
    pages = sorted(DOCS.rglob("*.html"))
    n, skip, urls = 0, [], []
    for p in pages:
        ok, info = seal_one(p)
        if ok:
            n += 1
            urls.append(info)
        elif info:
            skip.append((p.relative_to(DOCS).as_posix(), info))

    dup = [u for u in set(urls) if urls.count(u) > 1]
    print(f"回填 {n}/{len(pages)} 页")
    if skip:
        print(f"跳过 {len(skip)} 页（无 <title>）：{[s[0] for s in skip][:5]}")
    if dup:
        print(f"!! canonical 重复：{dup[:5]}")

    # 自检：每页都必须有 canonical 或 noindex
    bad = []
    for p in pages:
        t = p.read_text(encoding="utf-8")
        if '<link rel="canonical"' not in t and not RE_NOINDEX.search(t):
            bad.append(p.relative_to(DOCS).as_posix())
    print(f"缺 canonical 且非 noindex：{len(bad)}" + (f" → {bad[:5]}" if bad else " ✓"))
    return 1 if (bad or dup) else 0


if __name__ == "__main__":
    sys.exit(main())
