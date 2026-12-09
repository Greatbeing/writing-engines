#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 lecture/*.md 生成为 docs/lecture/ 的线上讲义。

复用 build_articles 的外壳（导航、页脚、夜读、字号），只加讲义自己的排版规则：
  - 正文窄栏 720px，行高 1.95
  - 一级标题下压一道朱红细线
  - “## 一、二、三”这类小节标题带朱红序号
  - 引用块（名家原文 / AI 反例）用左细线区分，不换色
  - “你的练习”一节加浅底框，便于打印做作业

用法：python tools/build_lecture.py
"""
import html
import re
import sys
from pathlib import Path

import markdown

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_articles as ba  # noqa: E402
from build_articles import page, ROOT  # noqa: E402

LEC = ROOT / "lecture"
OUT = ROOT / "docs" / "lecture"

CSS = """
.lec{max-width:720px;margin:0 auto;padding:56px 28px 40px}
.lec h1{font:900 clamp(28px,4vw,40px)/1.3 var(--serif);letter-spacing:.06em;margin:0 0 6px}
.lec .sub{font:12px var(--mono);color:var(--ink2);letter-spacing:.18em;margin-bottom:8px}
.lec hr.rule{border:0;border-top:1px solid var(--zhu);width:64px;margin:18px 0 34px}
.body{font-size:17px;line-height:1.95}
.body h2{font:600 21px/1.6 var(--serif);letter-spacing:.04em;margin:44px 0 14px;padding-left:14px;position:relative}
.body h2::before{content:"";position:absolute;left:0;top:.55em;width:5px;height:5px;background:var(--zhu);border-radius:1px}
.body h3{font:600 17px/1.6 var(--serif);margin:26px 0 8px;color:var(--ink2)}
.body p{margin:0 0 16px}
.body blockquote{border-left:2px solid var(--ink);padding:2px 0 2px 18px;margin:18px 0;color:var(--ink2);font:400 17px/1.9 var(--serif)}
.body blockquote p{margin:0 0 10px}
.body blockquote p:last-child{margin:0}
.body strong{font-weight:600}
.body ul,.body ol{margin:0 0 16px 1.3em}
.body li{margin:6px 0}
.body hr{border:0;border-top:1px dashed var(--rule);margin:36px 0}
.body em{font-style:normal;color:var(--ink2)}
.body table{font-size:15px}
.pager{max-width:720px;margin:0 auto;padding:0 28px 56px;display:flex;justify-content:space-between;gap:16px;font-size:14px}
.pager a{border-bottom:1px solid var(--rule)}
.pager a:hover{border-color:var(--zhu);color:var(--zhu)}
.list{max-width:900px;margin:0 auto;padding:78px 32px 40px}
.lhero{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:clamp(30px,5vw,72px);
  align-items:end;border-bottom:1px solid var(--ink);padding:0 0 46px}
.lh-l .mk{width:184px;display:block;margin:0 0 30px}
.lh-l h1{font:900 clamp(38px,5.2vw,56px)/1.2 var(--serif);letter-spacing:.18em;margin:0}
.lh-l .lead{color:var(--ink2);margin:24px 0 0;font:400 15.5px/1.95 var(--serif);max-width:30em}
.lh-l .lead .sub{display:block;color:#8B8578;margin-top:3px}
.lh-r{padding:0 2px 4px 0;align-self:end}
.lh-r{position:relative}
.lh-r .slogan{writing-mode:vertical-rl;text-orientation:upright;margin:0;white-space:nowrap;
  position:relative;padding-left:18px;font-family:'Ma Shan Zheng','Noto Serif SC',serif;
  font-size:38px;line-height:1.1;font-weight:400;color:var(--zhu);letter-spacing:.16em}
.lh-r .slogan::before{content:"";position:absolute;left:0;top:4px;bottom:6px;width:1px;background:var(--rule)}
.list .lhero + .item{border-top:0;padding-top:38px}
@media(max-width:760px){
  .lhero{grid-template-columns:1fr;gap:24px;padding-bottom:34px}
  .lh-l .mk{width:132px;margin-bottom:22px}
  .lh-r{padding-top:0}
  .lh-r .slogan{writing-mode:horizontal-tb;text-align:right;font-size:24px;letter-spacing:.14em;padding-left:0}
  .lh-r .slogan::before{display:none}
}
.item{display:block;border:0;border-top:1px solid var(--ink);padding:24px 0}
.item:last-of-type{border-bottom:1px solid var(--ink)}
.item .no{font:600 12px var(--serif);letter-spacing:.3em;color:var(--zhu)}
.item h2{font:600 20px/1.6 var(--serif);margin:6px 0 0}
.item .one{color:var(--ink2);font-size:14.5px;margin-top:6px}
.foot{max-width:820px;margin:0 auto;padding:0 32px 64px;font-size:13px;color:var(--ink2)}
.foot .box{border-top:1px solid var(--zhu);padding-top:14px;max-width:64px}
.evd{max-width:820px;margin:0 auto;padding:0 32px 44px}
.evd h2{font:600 20px/1.6 var(--serif);letter-spacing:.04em;margin:0 0 10px}
.evd p{font:400 15px/1.9 var(--sans);color:var(--ink2);margin:0 0 16px;max-width:46em}
.evd-link{display:inline-block;font:600 14px/1 var(--sans);letter-spacing:.1em;color:#F7F4EC;background:var(--ink);padding:11px 22px;border-radius:1px;text-decoration:none}
.evd-link:hover{background:var(--zhu)}
.homework{background:#EFE9DC;border-left:2px solid var(--zhu);padding:4px 20px 6px;margin:10px 0 26px}
.homework p{margin:10px 0}
.homework ol,.homework ul{margin:8px 0 10px 1.3em}
@media(max-width:640px){.lec,.pager{padding-left:20px;padding-right:20px}.body{font-size:16.5px}}
"""


def render(md_path):
    text = md_path.read_text(encoding="utf-8")
    m = re.search(r"^#\s+(.+)$", text, re.M)
    title = m.group(1).strip() if m else md_path.stem
    body_md = text[m.end():] if m else text
    body = markdown.markdown(body_md, extensions=["tables", "sane_lists"])
    # “你的练习”一节加浅底框：便于打印做作业
    body = re.sub(r'(<h2>[^<]*你的练习[^<]*</h2>)(.*?)(?=<h2>|<hr\s*/?>|\Z)',
                  lambda x: x.group(1) + '<div class="homework">' + x.group(2) + "</div>", body, flags=re.S)
    return title, body


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.html"):
        old.unlink()
    files = sorted(LEC.glob("*.md"))
    items = []
    for i, f in enumerate(files):
        title, body = render(f)
        slug = f.stem.split("-")[0]
        prev = files[i - 1] if i > 0 else None
        nxt = files[i + 1] if i + 1 < len(files) else None
        pager = ('<div class="pager">'
                 + (f'<a href="{prev.stem.split("-")[0]}.html">← {html.escape(render(prev)[0])}</a>' if prev else "<span></span>")
                 + (f'<a href="{nxt.stem.split("-")[0]}.html">{html.escape(render(nxt)[0])} →</a>' if nxt else "<span></span>")
                 + "</div>")
        content = (f'<article class="lec"><div class="sub">采风 · 写作讲义</div>'
                   f"<h1>{html.escape(title)}</h1><hr class=\"rule\">"
                   f'<div class="body">{body}</div></article>{pager}')
        lead_txt = re.sub(r"<[^>]+>", "", body)
        lead_txt = re.sub(r"\s+", "", lead_txt)[:90]
        (OUT / f"{slug}.html").write_text(page(title + " · 写作讲义", content + f"<style>{CSS}</style>", "../", desc=lead_txt), encoding="utf-8")
        one = re.search(r"^>\s*\*\*(.+?)\*\*", body_md_of(f), re.M)
        items.append((slug, title, (one.group(1) if one else "").strip()))
        print(f"  lecture/{slug}.html  {title}")

    def cn(n):
        d = "零一二三四五六七八九"
        if n < 10:
            return d[n]
        if n < 20:
            return "十" + (d[n - 10] if n > 10 else "")
        return d[n // 10] + "十" + (d[n % 10] if n % 10 else "")

    lst = "".join(
        f'<a class="item" href="{s}.html"><div class="no">第{cn(i+1)}讲</div>'
        f"<h2>{html.escape(re.sub('^第.+?讲\\s*', '', t))}</h2>"
        + (f'<div class="one">{html.escape(o)}</div>' if o else "")
        + "</a>"
        for i, (s, t, o) in enumerate(items))
    idx = (
        '<section class="list">'
        '<header class="lhero"><div class="lh-l">'
        '<svg class="mk" viewBox="0 0 96 56" width="184" fill="none" stroke-linecap="round" aria-hidden="true">'
        '<path d="M4 14 C30 6, 56 24, 92 12" stroke="#1A1A1A" stroke-width="2.8" opacity=".34"/>'
        '<path d="M12 30 C36 22, 58 38, 82 28" stroke="#B23A2B" stroke-width="2.2" opacity="1"/>'
        '<path d="M20 46 C40 39, 58, 53, 72 44" stroke="#1A1A1A" stroke-width="2.8" opacity=".34"/></svg>'
        '<h1>写作讲义</h1>'
        '<p class="lead">让人人都掌握写作这门手艺。'
        '<span class="sub">不是人人都当作家，是人人都不怕提笔。</span></p>'
        '</div><div class="lh-r"><p class="slogan">照见你的文风</p></div></header>'
        + lst + '</section>'
        + '<section class="evd"><h2>这套教法管不管用？</h2>'
        + '<p>目前只有一组模型自评试点：三个手法、45 篇稿子，读过讲透文档的稿子 18 次判断赢了 18 次；'
        + '再拆开“知道手法名”与“读全文”两个变量，看清进步到底来自哪一半。'
        + '写作者和评分者都是 AI 子代理，没有人类参与——所以它只能说明“讲义里的指令可执行”，不能说明人读了会进步。真人盲评尚未开跑。</p>'
        + '<a class="evd-link" href="report.html">看完整实验报告 →</a></section>'
        + '<div class="foot"><div class="box"></div><p>'
        + "三季共" + cn(len(items)) + "讲。每讲五节——一个动作、名家怎么写、AI 写成什么样、改一遍、你的练习。"
        + "讲义只教动作，不代写。</p></div>"
        + f"<style>{CSS}</style>")
    _head = ba.ENTER_HEAD  # 只有目录页的 slogan 用毛笔字，加完即还原
    ba.ENTER_HEAD = _head + ('<link href="https://fonts.googleapis.com/css2?family=Ma+Shan+Zheng'
                            '&display=swap" rel="stylesheet">')
    (OUT / "index.html").write_text(page("写作讲义", idx, "../", desc="22 讲写作讲义：一个手法一讲——原文示范、拆开为什么管用、换题目动手写一遍。"), encoding="utf-8")
    ba.ENTER_HEAD = _head
    print(f"built {len(items)} lecture(s) + index")


def body_md_of(f):
    return f.read_text(encoding="utf-8")


if __name__ == "__main__":
    main()