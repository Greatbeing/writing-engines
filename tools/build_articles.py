#!/usr/bin/env python3
"""把各引擎 examples/*.md 生成为官网文章页：docs/articles/。

用法：python tools/build_articles.py
新增文章：把 .md 放进某个引擎的 examples/，重新运行本脚本并提交 docs/。
"""
import html, json, re, sys
from pathlib import Path
import markdown

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "articles"
ENGINES = {  # 引擎目录 -> (风名, 文体, 短名)
    # 风名与 docs/index.html 的分组一致：议论 / 叙事 / 散文 / 实用 / 公文
    "zhexuan-writing":         ("庙堂之风", "浙宣体",   "zhexuan"),
    "luxun-writing":           ("议论之风", "鲁迅体",   "luxun"),
    "wangxiaobo-writing":      ("议论之风", "王小波体", "wangxiaobo"),
    "guanfang-writing":        ("议论之风", "官方体",   "rmrb"),
    "mao-writing":             ("议论之风", "毛泽东体", "mao"),
    "feature-writing":         ("人间之风", "特稿体",   "feature"),
    "yuhua-writing":           ("叙事之风", "余华体",   "yuhua"),
    "jinyong-writing":         ("叙事之风", "金庸体",   "jinyong"),
    "acheng-writing":          ("叙事之风", "阿城体",   "acheng"),
    "sanlian-writing":         ("城市之风", "三联体",   "sanlian"),
    "sushi-writing":           ("散文之风", "苏轼白话体",   "sushi"),
    "wangzengqi-writing":      ("散文之风", "汪曾祺体", "wangzengqi"),
    "lijuan-writing":          ("散文之风", "李娟体",   "lijuan"),
    "zhangailing-writing":     ("散文之风", "张爱玲体", "zhangailing"),
    "standup-writing":         ("实用之风", "脱口秀体",   "standup"),
    "versailles-writing":      ("实用之风", "凡尔赛体", "versailles"),
    "gongwen-writing":         ("公文之风", "公文体",     "gongwen"),
}

LOGO = ('<svg viewBox="0 0 96 56" width="{w}" fill="none" stroke-linecap="round" aria-hidden="true">'
        '<path d="M4 14 C30 6, 56 24, 92 12" stroke="#1A1A1A" stroke-width="2.6"/>'
        '<path d="M12 30 C36 22, 58 38, 82 28" stroke="#1A1A1A" stroke-width="2"/>'
        '<path d="M20 46 C40 39, 58 53, 72 44" stroke="#B23A2B" stroke-width="2.6"/></svg>')

CSS = """
:root{--paper:#F5F1E8;--ink:#1A1A1A;--ink2:#5A564E;--rule:#D8D1C2;--zhu:#B23A2B;
--serif:'Noto Serif SC','Source Han Serif SC','Songti SC',serif;
--sans:-apple-system,'PingFang SC','Microsoft YaHei','Noto Sans SC',sans-serif;
--mono:'JetBrains Mono',ui-monospace,Consolas,monospace;--fs:18px}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{background:var(--paper);color:var(--ink);font:16px/1.9 var(--sans);-webkit-font-smoothing:antialiased}
body.night{--paper:#1C1B19;--ink:#E6E0D3;--ink2:#9C968A;--rule:#3A3731}
/* logo 三道笔触跟随主题：夜间把固定墨色换成 --ink，否则深底上几乎看不见 */
svg path[stroke="#1A1A1A"]{stroke:var(--ink)}
svg path[stroke="#B23A2B"]{stroke:var(--zhu)}
::selection{background:var(--zhu);color:var(--paper)}
a{color:inherit;text-decoration:none;border-bottom:1px solid var(--rule)}
a:hover{border-color:var(--zhu)}
nav{position:sticky;top:0;z-index:5;background:var(--paper);border-bottom:1px solid var(--rule)}
nav .in{max-width:1080px;margin:0 auto;padding:0 32px;display:flex;justify-content:space-between;align-items:center;height:56px}
nav .brand{font:600 17px var(--serif);letter-spacing:.2em;border:0;display:flex;gap:10px;align-items:center}
nav .in{gap:24px}
nav .snav{display:flex;gap:26px;font-size:13.5px;letter-spacing:.16em;margin-left:auto}
nav .snav a{border:0;color:var(--ink2);padding:17px 0 16px;border-bottom:1px solid transparent}
nav .snav a:hover{color:var(--zhu)}
nav .snav a.on{color:var(--ink);border-bottom-color:var(--ink)}
@media(max-width:600px){nav .snav{gap:14px;letter-spacing:.06em}nav .snav a:last-child{display:none}}
nav .tools{display:flex;gap:6px;font-size:13px;color:var(--ink2)}
nav .tools a,nav .tools button{border:1px solid var(--rule);background:none;color:inherit;font:13px var(--sans);padding:3px 10px;cursor:pointer}
nav .tools button:hover,nav .tools a:hover{border-color:var(--zhu);color:var(--zhu)}
#bar{position:fixed;top:56px;left:0;height:2px;background:var(--zhu);width:0;z-index:6}
/* 列表 */
.list{max-width:760px;margin:0 auto;padding:72px 32px 40px}
.list h1{font:900 34px/1.4 var(--serif);letter-spacing:.12em}
.list .intro{color:var(--ink2);margin:12px 0 48px}
.item{display:block;border:0;border-top:1px solid var(--ink);padding:28px 0}
.item:last-child{border-bottom:1px solid var(--ink)}
.item .feng{font:600 12px var(--serif);letter-spacing:.3em;color:var(--zhu)}
.item h2{font:600 23px/1.6 var(--serif);margin:6px 0 8px}
.item:hover h2{color:var(--zhu)}
.item p{color:var(--ink2);font-size:15px}
.item .meta{font:12px var(--mono);color:var(--ink2);margin-top:10px;letter-spacing:.05em}
/* 正文 */
article{max-width:34em;margin:0 auto;padding:64px 24px 40px;font-size:var(--fs)}
article .head{border-bottom:1px solid var(--ink);padding-bottom:28px;margin-bottom:36px}
article .feng{font:600 13px var(--serif);letter-spacing:.3em;color:var(--zhu)}
article h1{font:900 1.75em/1.45 var(--serif);letter-spacing:.04em;margin:10px 0 14px}
article .meta{font:13px var(--sans);color:var(--ink2);letter-spacing:.05em}
.body{font-family:var(--serif);line-height:2;text-align:justify}
.body p{margin:0 0 1.15em}
.body h2{font:600 1.15em/1.6 var(--serif);margin:2.2em 0 .9em;padding-left:14px;border-left:3px solid var(--zhu)}
.body h3{font:600 1.05em var(--serif);margin:1.8em 0 .7em}
.body blockquote{border-left:2px solid var(--rule);padding:2px 0 2px 18px;color:var(--ink2);margin:1.4em 0}
.body ul,.body ol{padding-left:1.6em;margin:0 0 1.15em}
.body strong{font-weight:600;background:linear-gradient(transparent 62%,rgba(178,58,43,.16) 0)}
.body hr{border:0;text-align:center;margin:2.4em 0}.body hr::after{content:"· · ·";color:var(--ink2);letter-spacing:.6em}
.body table{border-collapse:collapse;width:100%;font:14px/1.7 var(--sans);margin:1.4em 0}
.body th,.body td{border-bottom:1px solid var(--rule);padding:8px 6px;text-align:left}
.body img{max-width:100%}
.note{max-width:34em;margin:0 auto;padding:0 24px 24px;font-size:13px;color:var(--ink2)}
.note .box{border-top:1px solid var(--ink);padding-top:16px}
.pager{max-width:34em;margin:0 auto;padding:8px 24px 64px;display:flex;justify-content:space-between;gap:16px;font-size:14px}
.pager a{border:0;color:var(--ink2)}.pager a:hover{color:var(--zhu)}
footer{max-width:1080px;margin:0 auto;padding:40px 32px 56px;border-top:1px solid var(--rule);display:flex;gap:14px;align-items:center;font:600 14px var(--serif);letter-spacing:.2em}
@media(max-width:600px){article{padding-top:40px}.list{padding-top:48px}nav .in{padding:0 16px}}
@media print{nav,#bar,.pager,footer{display:none}body{background:#fff}}
"""

JS = """
const b=document.body,k='cf-read';
const s=JSON.parse(localStorage.getItem(k)||'{}');
if(s.fs)document.documentElement.style.setProperty('--fs',s.fs+'px');
if(s.night)b.classList.add('night');
function save(){localStorage.setItem(k,JSON.stringify(s))}
document.querySelectorAll('[data-fs]').forEach(x=>x.onclick=()=>{
  s.fs=Math.min(24,Math.max(15,(s.fs||18)+(+x.dataset.fs)));
  document.documentElement.style.setProperty('--fs',s.fs+'px');save()});
const n=document.getElementById('night');
if(n)n.onclick=()=>{s.night=!s.night;b.classList.toggle('night',s.night);save()};
const bar=document.getElementById('bar');
if(bar)addEventListener('scroll',()=>{const h=document.documentElement;
  bar.style.width=(h.scrollTop/(h.scrollHeight-h.clientHeight)*100||0)+'%'},{passive:true});
"""


# 内页入场：缩短版——顶部墨线划过、品牌风痕重描、朱印落款、正文墨显（约 1.2s，不遮屏）
ENTER_CSS = """
.js nav .brand svg path{stroke-dasharray:140;stroke-dashoffset:140;animation:e-draw .9s cubic-bezier(.6,0,.2,1) forwards}
.js nav .brand svg path:nth-child(2){animation-delay:.12s}.js nav .brand svg path:nth-child(3){animation-delay:.24s}
@keyframes e-draw{to{stroke-dashoffset:0}}
.js nav::after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:1px;background:var(--ink);
  transform:scaleX(0);transform-origin:left;animation:e-rule 1.1s cubic-bezier(.7,0,.2,1) .1s forwards}
nav{position:sticky}
@keyframes e-rule{to{transform:scaleX(1)}}
.js .e-in{opacity:0;animation:e-ink .9s cubic-bezier(.2,.7,.2,1) forwards;animation-delay:calc(.35s + var(--k,0) * 90ms)}
@keyframes e-ink{from{opacity:0;filter:blur(8px);transform:translateY(12px)}to{opacity:1;filter:none;transform:none}}
@media(prefers-reduced-motion:reduce){.js nav .brand svg path,.js nav::after,.js .e-in{animation:none;opacity:1;stroke-dashoffset:0;transform:none;filter:none}}
"""
ENTER_HEAD = "<script>document.documentElement.classList.add('js')</script>"
ENTER_JS = """
(()=>{let k=0;document.querySelectorAll('main > *, body > section, body > article, body > .how').forEach(el=>{
  if(k>5)return;el.classList.add('e-in');el.style.setProperty('--k',k++)});
 setTimeout(()=>document.querySelectorAll('.e-in').forEach(el=>{el.classList.remove('e-in')}),2200)})();
"""

SECTION = None  # 由 build_site 显式设置；其余脚本按调用者文件名推断
_SEC_BY_CALLER = {"build_articles": "engines", "build_compare": "engines", "build_atoms": "engines",
                  "build_lecture": "lecture", "build_daily": "eval", "build_mirror": "eval"}
# 导航固定三项：体检是评测线里的工具，不占独立导航位
SITE_NAV = [("engines", "引擎", "engines/"), ("lecture", "讲义", "lecture/"), ("eval", "评测", "eval/")]


def site_nav(rel):
    sec = SECTION if SECTION is not None else _SEC_BY_CALLER.get(Path(sys.argv[0]).stem)
    items = "".join(f'<a class="{"on" if s == sec else ""}" href="{rel}{h}">{n}</a>' for s, n, h in SITE_NAV)
    return (f'<div class="snav">{items}'
            '<a href="https://github.com/Greatbeing/writing-engines">GitHub ↗</a></div>')


EN_SITE = "https://greatbeing.github.io/writing-engines/en/"
EN_SITE_LINK = (f'<a class="ensite" href="{EN_SITE}" style="margin-left:auto;border:0;font:400 12px var(--mono);'
                'letter-spacing:.12em;color:var(--ink2)">English site ↗</a>')


SITE_ORIGIN = "https://greatbeing.github.io/writing-engines"


def clip_excerpt(plain, n=90):
    """截摘要，保证引号成对。

    直接 plain[:90] 会把句子截在引号中间，索引页上就出现一个只有开引号、
    没有闭引号的摘要。宁可少留几个字，也不留半个引号。
    """
    if len(plain) <= n:
        return plain
    cut = plain[:n]
    # 开引号比闭引号多 → 截断点落在引号内，退到该引号之前
    if cut.count("\u201c") > cut.count("\u201d"):
        back = cut.rfind("\u201c")
        if back > n // 3:
            cut = cut[:back]
    return cut + "…"


def page(title, body, rel, reader=False, desc=None):
    tools = ('<div class="tools"><button data-fs="-1" aria-label="缩小字号">A−</button>'
             '<button data-fs="1" aria-label="放大字号">A＋</button>'
             '<button id="night" aria-label="夜读">夜读</button>'
             '</div>') if reader else \
            '<div class="tools"><button id="night">夜读</button></div>'
    # og:* 与 canonical 由 seal_seo() 在全站构建完后按**实际文件路径**回填：
    # page() 的调用点只知道 rel（相对前缀），不知道自己是哪个文件，
    # 靠栈帧猜不可靠；事后按路径补，100% 对得上。
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · 采风</title>
{f'<meta name="description" content="{html.escape(desc)}">' if desc else ''}
<!--SEO-->
<link rel="icon" href="{rel}favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;600;900&family=JetBrains+Mono&display=swap" rel="stylesheet">
<style>{CSS}{ENTER_CSS}</style>{ENTER_HEAD}</head><body>
<nav><div class="in"><a class="brand" href="{rel or './'}">{LOGO.format(w=26)}采风</a>{site_nav(rel)}{tools}</div></nav>
{'<div id="bar"></div>' if reader else ''}
{body}
<footer>{LOGO.format(w=40)}采风 · CAIFENG{EN_SITE_LINK}</footer>
<script>{JS}{ENTER_JS}</script></body></html>
"""


# slug 清单：src 路径 → 已发布的 slug。文章 URL 一旦上线就不能再变，
# 所以固化到文件里，而不是每次按排序位置重算。
SLUGMAP = ROOT / "docs" / "articles" / "_slugs.json"


def _load_slugmap():
    """读 slug 清单。文件不存在＝首次生成，返回 {}；存在但读失败＝必须报错。

    读失败时返回 {} 会让 first_run=True，于是按位置公式重新播种并**覆盖**
    已提交的清单 —— 全站文章 URL 随之重排，已收录的外链全部 404。
    「文件不存在」与「文件读不了」必须分开对待。
    """
    import json as _json
    if not SLUGMAP.exists():
        return {}
    return _json.loads(SLUGMAP.read_text(encoding="utf-8"))


def _save_slugmap(m):
    import json as _json
    SLUGMAP.parent.mkdir(parents=True, exist_ok=True)
    SLUGMAP.write_text(_json.dumps(m, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                       encoding="utf-8", newline="\n")


def _stem_slug(stem):
    """文件名主干 → ASCII slug。去掉中文与标点，只留字母数字与连字符。"""
    import re as _re
    s = _re.sub(r"[^a-zA-Z0-9]+", "-", stem).strip("-").lower()
    return s or "x"


def collect():
    arts = []
    slugmap = _load_slugmap()
    first_run = not slugmap          # 首次：按原公式播种，保证已有 URL 不变
    used = set(slugmap.values())  # 同日同引擎可能有多篇；slug 撞车会让一篇覆盖另一篇
    for eng, (feng, kind, short) in ENGINES.items():
        for k, f in enumerate(sorted((ROOT / "engines" / eng / "examples").glob("*.md")), 1):
            text = f.read_text(encoding="utf-8")
            # 有些稿子开头有一行 "> 示范稿…" 说明，标题不在第一行，
            # 所以用 MULTILINE 找第一个一级标题，而不是只看行首
            m = re.search(r"^#\s+(.+)$", text, re.M)
            title = m.group(1).strip() if m else f.stem
            body_md = text[m.end():] if m else text
            date = f.stem[:10] if re.match(r"\d{4}-\d{2}-\d{2}", f.stem) else ""
            paras = [p.strip() for p in body_md.split("\n\n") if p.strip() and not p.lstrip().startswith(("#", ">", "|", "-"))]
            # 索引摘要跳过试写说明、引擎回应等生产备注，取第一段正文
            paras = [p for p in paras
                     if not re.search(r"(试写稿|虚构示范|用户原话|引擎回应|模板示范|占位|待核)", p)] or paras
            plain = re.sub(r"[*_`]", "", paras[0]) if paras else ""
            plain = plain.replace("××万元", "某笔金额").replace("×××", "某某").replace("××", "某某")
            chars = len(re.sub(r"\s|[#>*_`|\-]", "", body_md))
            src_rel = f.relative_to(ROOT).as_posix()
            slug = slugmap.get(src_rel)
            if slug is None:
                # 首次播种沿用原公式；之后新增的稿子用文件名主干，位置再变也不影响。
                base = (f"{date}-{short}" if date
                        else (f"{short}-{k}" if first_run else f"{short}-{_stem_slug(f.stem)}"))
                slug, n = base, 2
                while slug in used:
                    slug = f"{base}-{n}"
                    n += 1
                slugmap[src_rel] = slug
            used.add(slug)
            arts.append(dict(src=f.relative_to(ROOT).as_posix(), title=title, md=body_md, date=date,
                             feng=feng, kind=kind, eng=eng, excerpt=clip_excerpt(plain, 90),
                             chars=chars, mins=max(1, round(chars / 450)), slug=slug))
    arts.sort(key=lambda a: a["date"], reverse=True)
    _save_slugmap(slugmap)
    return arts


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.html"):
        old.unlink()
    arts = collect()
    for i, a in enumerate(arts):
        body = markdown.markdown(a["md"], extensions=["tables", "sane_lists"])
        prev = arts[i - 1] if i > 0 else None
        nxt = arts[i + 1] if i + 1 < len(arts) else None
        pager = ('<div class="pager">'
                 + (f'<a href="{prev["slug"]}.html">← {html.escape(prev["title"])}</a>' if prev else '<span></span>')
                 + (f'<a href="{nxt["slug"]}.html">{html.escape(nxt["title"])} →</a>' if nxt else '<span></span>')
                 + '</div>')
        content = f"""<article>
<div class="head"><div class="feng">{a['feng']} · {a['kind']}</div>
<h1>{html.escape(a['title'])}</h1>
<div class="meta">{a['date'] + ' · ' if a['date'] else ''}约 {a['chars']} 字 · 读完约 {a['mins']} 分钟</div></div>
<div class="body">{body}</div></article>
<div class="note"><div class="box">本文是引擎 <code>{a['eng']}</code> 的模型产出示例，不是语料原文。
源文件：<a href="https://github.com/Greatbeing/writing-engines/blob/master/{a['src']}">{html.escape(a['src'])}</a></div></div>
{pager}"""
        page_desc = a["excerpt"] or ""
        if len(page_desc) < 24:
            page_desc = f"{page_desc}——《{a['title']}》，{a['kind']}体引擎产出范文。"
        (OUT / f"{a['slug']}.html").write_text(
            page(a["title"], content, "../", reader=True, desc=page_desc), encoding="utf-8")
    items = "".join(f"""<a class="item" href="{a['slug']}.html"><div class="feng">{a['feng']} · {a['kind']}</div>
<h2>{html.escape(a['title'])}</h2><p>{html.escape(a['excerpt'])}</p>
<div class="meta">{a['date'] + ' · ' if a['date'] else ''}{a['chars']} 字 · {a['mins']} 分钟</div></a>""" for a in arts)
    idx = f"""<section class="list"><h1>范文</h1>
<p class="intro">引擎写出来的东西。成品与拆解，看结果，也看过程。<br>想看差别：<a href="../compare/">同题四体 · 同一份素材，几种写法 →</a></p>{items}</section>"""
    (OUT / "index.html").write_text(page("范文", idx, "../", desc="引擎产出范文：同题四体对照与单篇成稿，每篇附源文件与字数。"), encoding="utf-8")
    # 旧链接跳转：引擎改名后 slug 变了，老书签不该 404。
    # 映射表由 tools/redirects.json 维护；与现存 slug 冲突的一律跳过。
    rp = ROOT / "tools" / "redirects.json"
    if rp.exists():
        red = json.loads(rp.read_text(encoding="utf-8"))
        live = {a["slug"] for a in arts}
        made = 0
        for old_slug, new_slug in red.items():
            if old_slug in live or new_slug not in live:
                continue
            stub = (
                '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                '<title>跳转 · 采风</title>'
                f'<link rel="canonical" href="{new_slug}.html">'
                f'<meta http-equiv="refresh" content="0; url={new_slug}.html">'
                '<meta name="robots" content="noindex">'
                '<style>body{background:#F5F1E8;color:#1A1A1A;'
                'font:16px/1.9 -apple-system,"PingFang SC",sans-serif;'
                'display:grid;place-items:center;height:100vh;margin:0}'
                'a{color:#B23A2B}</style></head><body>'
                f'<p>这一篇换了地址：<a href="{new_slug}.html">继续阅读 →</a></p>'
                f'<script>location.replace("{new_slug}.html")</script></body></html>'
            )
            (OUT / f"{old_slug}.html").write_text(stub, encoding="utf-8")
            made += 1
        if made:
            print(f"  + {made} redirect page(s)")
    print(f"built {len(arts)} articles -> {OUT.relative_to(ROOT)}")
    for a in arts:
        print(f"  {a['slug']}.html  {a['title']}")


if __name__ == "__main__":
    sys.exit(main())
