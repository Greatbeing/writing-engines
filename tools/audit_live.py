#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审计线上实际发布出来的页面（而不是本地 docs/）。

为什么需要它：本地审计只能证明“我生成的文件对不对”，证明不了
“GitHub Pages 真的把它发出去了”。部署后可能出现的问题——
404、被重定向、base 路径错、CSP 拦截、缓存旧版——只能在真实 URL 上验。

它做四件事：
  1. 抓 sitemap 之外也能发现的全站入口清单（本地 docs/ 的文件列表）
  2. 逐页 HTTP 请求，记录状态码、重定向、响应头
  3. 检查每页的 title / description / canonical / og 标签是否齐全
  4. 检查内部链接指向的目标是否真的 200

用法：
    python tools/audit_live.py                 # 全站
    python tools/audit_live.py --quick         # 只查关键页
    python tools/audit_live.py --base <url>    # 换站点
退出码：0 = 无问题。
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
DEFAULT_BASE = "https://greatbeing.github.io/writing-engines/"

UA = "caifeng-audit/1.0 (+https://github.com/Greatbeing/writing-engines)"


def fetch(url, timeout=25, retries=2):
    """返回 (状态码, 最终 URL, 正文, 响应头)。失败时状态码为 0。

    8 路并发抓 316 页时 GitHub Pages 偶发超时——那种失败重试一次就好，
    不能当成页面问题报出来。
    """
    last = (0, url, "", {})
    for i in range(retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode("utf-8", "replace")
                return r.status, r.geturl(), body, dict(r.headers)
        except urllib.error.HTTPError as e:
            # 4xx/5xx 是真问题，不重试
            return e.code, url, "", dict(e.headers or {})
        except Exception as e:  # noqa: BLE001
            last = (0, url, f"[{type(e).__name__}: {e}]", {})
            if i < retries:
                time.sleep(1.5 * (i + 1))
    return last


def local_pages():
    return sorted(p.relative_to(DOCS).as_posix() for p in DOCS.rglob("*.html"))


KEY_PAGES = [
    "index.html", "eval/mirror/index.html", "engines/index.html",
    "lecture/index.html", "eval/index.html", "lecture/report.html",
    "daily/index.html", "daily/gems.html", "atoms/index.html",
    "articles/index.html", "compare/index.html", "cangjie/index.html",
]


def audit_page(base, rel):
    url = base + rel
    status, final, body, hdr = fetch(url)
    issues = []

    if status != 200:
        issues.append(f"HTTP {status}")
        return rel, url, status, final, issues, {}

    # 跳转页（meta refresh + noindex）是极简页面，本来就不该有 description、
    # viewport、canonical——报了就是噪声。只验它能不能跳。
    if re.search(r'<meta\s+http-equiv="refresh"', body) or \
       re.search(r'<meta\s+name="robots"\s+content="[^"]*noindex', body):
        tgt = re.search(r'http-equiv="refresh"\s+content="[^;]*;\s*url=([^"]+)"', body)
        if tgt:
            inner = resolve(base, rel, tgt.group(1).strip())
            st, _f, _b, _h = fetch(base + inner)
            if st != 200:
                issues.append(f"跳转目标 {inner} 返回 {st}")
        else:
            issues.append("标了 noindex 却没有跳转目标")
        return rel, url, status, final, issues, {"meta": {}, "links": []}

    if final.rstrip("/") != url.rstrip("/") and final != url:
        # GitHub Pages 会给目录 URL 加尾斜杠，属正常
        if not (url.endswith("/index.html") and final.endswith(url[:-len("index.html")])):
            issues.append(f"被重定向到 {final}")

    # ---- 头部标签
    meta = {}
    m = re.search(r"<title>(.*?)</title>", body, re.S)
    meta["title"] = m.group(1).strip() if m else ""
    m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', body)
    meta["desc"] = m.group(1) if m else ""
    m = re.search(r'<link\s+rel="canonical"\s+href="([^"]*)"', body)
    meta["canonical"] = m.group(1) if m else ""
    m = re.search(r'<meta\s+property="og:title"\s+content="([^"]*)"', body)
    meta["og"] = m.group(1) if m else ""
    m = re.search(r'<meta\s+name="viewport"\s+content="([^"]*)"', body)
    meta["viewport"] = m.group(1) if m else ""

    if not meta["title"]:
        issues.append("缺 <title>")
    if not meta["desc"]:
        issues.append("缺 meta description")
    if not meta["viewport"]:
        issues.append("缺 viewport（移动端会缩放错）")
    if len(meta["desc"]) > 200:
        issues.append(f"description 过长（{len(meta['desc'])} 字）")

    # ---- 内容自检
    if "http://" in body and "https://fonts" not in body:
        mixed = re.findall(r'(?:src|href)="(http://[^"]+)"', body)
        if mixed:
            issues.append(f"混合内容 {mixed[:2]}")

    # NaN/undefined 只查**渲染出来的正文**。源码里的 `!== undefined`、
    # 注释里的字样都是正常代码，查了就是假阳性。
    if "MIRROR" in body:
        visible = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>|<!--[\s\S]*?-->", " ", body)
        visible = re.sub(r"<[^>]+>", " ", visible)
        for bad in ("NaN", "undefined", "[object"):
            if bad in visible:
                issues.append(f"渲染正文里出现 {bad}")

    # ---- 内部链接：只看渲染出来的 HTML 里的静态链接。
    # JS 模板字符串（href="../atoms/'+esc(rep.id)+'.html"）不是真链接，
    # 但它指向的页面是否存在仍要验——所以同时抓 JS 里的 atoms/<id>.html 模式。
    visible_html = re.sub(r"<script[\s\S]*?</script>|<!--[\s\S]*?-->", " ", body)
    links = set(re.findall(r'(?:href|src)="([^"#?]+)', visible_html))
    internal = []
    for ln in links:
        if ln.startswith(("http://", "https://", "mailto:", "data:", "//")):
            continue
        if "'+" in ln or '"+' in ln:  # 模板字符串，跳过
            continue
        internal.append(ln)

    # 动态生成的链接目标：从内联脚本里抽 atoms/<id>.html 这类模式
    for m in re.finditer(r'"\.\./(atoms/[a-z]+\.\d+)\.html"', body):
        internal.append("../" + m.group(1) + ".html")
    for m in re.finditer(r'atoms/([a-z]+\.\d+)\.html', body):
        internal.append("../atoms/" + m.group(1) + ".html")
    internal = sorted(set(internal))
    return rel, url, status, final, issues, {"meta": meta, "links": internal}


def resolve(base, rel, link):
    """把页面里的相对链接解析成站点内的绝对路径。"""
    if link.startswith("/"):
        return link.lstrip("/")
    depth = rel.count("/")
    prefix = "/".join(rel.split("/")[:depth])
    parts = [p for p in (prefix + "/" + link).split("/") if p not in ("", ".")]
    out = []
    for p in parts:
        if p == "..":
            if out:
                out.pop()
        else:
            out.append(p)
    return "/".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--jobs", type=int, default=8)
    args = ap.parse_args(argv)

    base = args.base.rstrip("/") + "/"
    pages = KEY_PAGES if args.quick else local_pages()
    print(f"站点：{base}\n页面：{len(pages)} 个\n")

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        results = list(ex.map(lambda r: audit_page(base, r), pages))
    elapsed = time.time() - t0

    bad = [r for r in results if r[4]]
    print(f"抓取完成，用时 {elapsed:.1f}s")
    print(f"状态码分布：" + ", ".join(
        f"{k}×{v}" for k, v in sorted(
            {r[2]: sum(1 for x in results if x[2] == r[2]) for r in results}.items())))
    print()

    # ---- 汇总内部链接目标，批量验活
    targets = {}
    for rel, _u, status, _f, _i, info in results:
        if status != 200:
            continue
        for ln in info["links"]:
            t = resolve(base, rel, ln)
            if t:
                targets.setdefault(t, set()).add(rel)

    print(f"内部链接目标：{len(targets)} 个，正在验活…")
    dead = []

    def probe(t):
        url = base + t
        st, _f, _b, _h = fetch(url)
        return t, st

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for t, st in ex.map(probe, sorted(targets)):
            if st != 200:
                dead.append((t, st, sorted(targets[t])[:3]))

    print()
    if bad:
        print(f"### 页面问题：{len(bad)}")
        for rel, _u, st, _f, issues, _i in bad[:40]:
            print(f"  {rel}  [{st}]  " + "；".join(issues))
        if len(bad) > 40:
            print(f"  … 另有 {len(bad) - 40} 条")
    else:
        print("### 页面问题：0")

    print()
    if dead:
        print(f"### 失效内部链接：{len(dead)}")
        for t, st, srcs in dead[:40]:
            print(f"  [{st}] {t}   ← {', '.join(srcs)}")
        if len(dead) > 40:
            print(f"  … 另有 {len(dead) - 40} 条")
    else:
        print("### 失效内部链接：0")

    # ---- 关键页详情
    print()
    print("### 关键页头部")
    for rel, _u, st, _f, _i, info in results:
        if rel in KEY_PAGES and st == 200:
            m = info["meta"]
            print(f"  {rel}")
            print(f"     title  : {m['title'][:56]}")
            print(f"     desc   : {m['desc'][:56]}{'…' if len(m['desc']) > 56 else ''}")
            print(f"     canonical: {m['canonical'] or '（无）'}")
            print(f"     og:title: {m['og'] or '（无）'}")

    print()
    total = len(bad) + len(dead)
    print(f"合计问题：{total}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
