"""把 atoms/explain/*.md 生成为线上原子库 docs/atoms/。

页面结构：
  /atoms/            网络图（引擎在环上、族在中间、丝线缝合公共手法）+ 按“档位 → 族”的完整清单
  /atoms/<id>.html   单个原子讲透页
数据来源：atoms/index.json（权威编号与族）+ atoms/explain/<engine>.md（讲透正文）
"""
import html
import json
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

import markdown

sys.path.insert(0, str(Path(__file__).parent))
import build_articles as ba  # noqa: E402
from build_articles import ROOT, page  # noqa: E402

OUT = ROOT / "docs" / "atoms"
EXP = ROOT / "atoms" / "explain"
ASSET = Path(__file__).parent / "assets" / "atoms_network.js"
TIERS = ["核心", "常用", "签名"]
TIER_NOTE = {
    "核心": "跨文体通用、决定文章成败。学写作先练这一档。",
    "常用": "多数文体可用，要看场合。",
    "签名": "某位作者的标志动作。学来理解与欣赏，初学不建议直接模仿。",
}

# 17 家引擎 + 按语·评点的颜色：都压在纸墨这一路上——灰、赭、靛、苔，不出现荧光色。
# 位置本身已经分开了簇，颜色只是第二重线索，所以允许彼此接近。
COLORS = {
    "luxun-writing": "#2B2926",
    "zhangailing-writing": "#8E4F57",
    "wangxiaobo-writing": "#3D4E63",
    "sushi-writing": "#8A6236",
    "mao-writing": "#7A4A2A",
    "guanfang-writing": "#46545E",
    "gongwen-writing": "#38423C",
    "sanlian-writing": "#6E5A3E",
    "yuhua-writing": "#55616B",
    "wangzengqi-writing": "#62704F",
    "acheng-writing": "#4A5A57",
    "jinyong-writing": "#7C4432",
    "lijuan-writing": "#93794A",
    "standup-writing": "#5E4050",
    "feature-writing": "#3E4A44",
    "versailles-writing": "#8A6B3C",
    "zhexuan-writing": "#4F5A66",
    "anyu": "#B23A2B",
}

NET_CSS = """/* ---- 网络图 ---- */
.netsec{margin:0 0 64px}
.netbar{display:flex;flex-wrap:wrap;align-items:baseline;gap:10px 20px;margin:0 0 12px}
.netfoot{display:flex;flex-wrap:wrap;align-items:flex-start;gap:8px 22px;margin:12px 0 0}
.nstat{font:12px var(--mono);letter-spacing:.14em;color:var(--ink2);white-space:nowrap}
@media(max-width:560px){.nstat{white-space:normal;letter-spacing:.06em;line-height:1.9}}
.nlegend{display:flex;flex-wrap:wrap;gap:5px}
.nlegend button{display:inline-flex;align-items:center;gap:5px;border:1px solid transparent;background:none;
  color:var(--ink2);font:12px var(--sans);padding:2px 8px;cursor:pointer}
.nlegend button i{width:6px;height:6px;border-radius:50%;display:block;flex:none}
.nlegend button.on,.nlegend button:hover{border-color:var(--rule);color:var(--ink)}
.nlegend button.on{border-color:var(--ink)}
.netwrap{position:relative;border-top:1px solid var(--ink);border-bottom:1px solid var(--ink);background:var(--paper)}
#net{display:block;width:100%;height:clamp(520px,70vh,720px);touch-action:none}
.netpanel{position:absolute;left:16px;bottom:16px;max-width:300px;padding:11px 15px 12px;
  background:var(--paper);border-left:2px solid var(--zhu);pointer-events:none}
.netpanel .np-k{font:11px var(--mono);letter-spacing:.12em;color:var(--ink2)}
.netpanel .np-t{font:600 17px/1.5 var(--serif);margin:3px 0 4px}
.netpanel .np-o{font:400 13.5px/1.75 var(--serif);color:var(--ink2)}
.netpanel .np-a{display:inline-block;margin-top:7px;font:12px var(--mono);letter-spacing:.08em;
  color:var(--zhu);border-bottom:1px solid var(--zhu);pointer-events:auto}
.netreset{position:absolute;right:14px;bottom:16px;border:1px solid var(--rule);background:var(--paper);
  color:var(--ink2);font:11.5px var(--mono);letter-spacing:.1em;padding:3px 10px;cursor:pointer}
.netreset:hover{border-color:var(--ink);color:var(--ink)}
.nethint{font:400 13px/1.85 var(--serif);color:var(--ink2);margin:0;flex:1 1 420px;max-width:52em}
.allhead{border-top:1px solid var(--ink);padding-top:26px;margin-top:8px}
.allhead h2{font:900 24px/1.4 var(--serif);letter-spacing:.14em}
.allhead p{color:var(--ink2);font-size:14px;margin:6px 0 20px}
@media(max-width:640px){.al,.ad{padding-left:20px;padding-right:20px}
  #net{height:clamp(440px,64vh,560px)}
  .netpanel{max-width:calc(100% - 32px);left:12px;bottom:12px;padding:9px 12px 10px}
  .netpanel .np-t{font-size:15.5px}.nethint{font-size:12.5px}}
#net:focus{outline:none}
#net:focus-visible{outline:1.5px solid var(--zhu);outline-offset:-3px}
.nlegend button:focus-visible{outline:1px solid var(--zhu);outline-offset:2px}
.nsr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
"""

CSS = """
.al{max-width:1080px;margin:0 auto;padding:44px 32px 40px}
.al h1{font:900 36px/1.4 var(--serif);letter-spacing:.12em}
.al .lead{font:400 16px/1.95 var(--serif);color:var(--ink2);margin:12px 0 20px;max-width:40em}
.al .stat{font:12px var(--mono);letter-spacing:.14em;color:var(--ink2);margin-bottom:28px}
.filt{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 36px}
.filt button{border:1px solid var(--rule);background:none;color:var(--ink2);font:13px var(--sans);padding:3px 11px;cursor:pointer}
.filt button.on,.filt button:hover{border-color:var(--ink);color:var(--ink)}
.tier{border-top:1px solid var(--ink);padding:30px 0 10px}
.tier>h2{font:900 26px/1.4 var(--serif);letter-spacing:.14em}
.tier>p{color:var(--ink2);font-size:14.5px;margin:6px 0 18px}
.fam{margin:20px 0 8px}
.fam h3{font:600 16px var(--serif);letter-spacing:.1em;margin-bottom:10px}
.fam h3 small{font:12px var(--mono);color:var(--ink2);margin-left:8px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));border-top:1px solid var(--rule);border-left:1px solid var(--rule)}
.card{display:block;background:var(--paper);border:0;border-right:1px solid var(--rule);border-bottom:1px solid var(--rule);padding:14px 16px}
.card:hover{background:#EFE9DC}
.card b{display:block;font:600 15.5px/1.5 var(--serif)}
.card .eng{font:11px var(--mono);letter-spacing:.1em;color:var(--ink2)}
.card .one{font-size:13.5px;color:var(--ink2);margin-top:4px;line-height:1.7}
.tier.core>h2{color:var(--zhu)}
.ad{max-width:36em;margin:0 auto;padding:56px 24px 40px}
.ad .crumb{font:12px var(--mono);letter-spacing:.14em;color:var(--ink2)}
.ad h1{font:900 30px/1.45 var(--serif);letter-spacing:.06em;margin:10px 0 8px}
.ad .tags{font-size:13px;color:var(--ink2);margin-bottom:26px}
.ad .tags span{border:1px solid var(--rule);padding:1px 8px;margin-right:6px}
.ad .body{font:400 16.5px/2 var(--serif)}
.ad .body p{margin:0 0 1em}
.ad .body strong{font-weight:600;color:var(--ink)}
.ad .body blockquote{border-left:2px solid var(--zhu);margin:.6em 0 1.2em;padding:2px 0 2px 16px;color:var(--ink2)}
.ad .body ul{padding-left:1.4em;margin:0 0 1em}
"""

JS = """
document.querySelectorAll('.filt button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('.filt button').forEach(x=>x.classList.toggle('on',x===b));
 const e=b.dataset.e;document.querySelectorAll('.card').forEach(c=>c.style.display=(!e||c.dataset.e===e)?'':'none');
 document.querySelectorAll('.fam').forEach(f=>f.style.display=[...f.querySelectorAll('.card')].some(c=>c.style.display!=='none')?'':'none');
 document.querySelectorAll('.tier').forEach(t=>t.style.display=[...t.querySelectorAll('.card')].some(c=>c.style.display!=='none')?'':'none')});
"""


def esc(s):
    return html.escape(str(s or ""))


def slug(aid):
    return re.sub(r"[^0-9A-Za-z_.-]", "_", aid)


def parse_explain(path):
    """返回 {id: {name, family, tier, one, md}}；engine 总述单独返回。"""
    t = path.read_text(encoding="utf-8")
    parts = re.split(r"^## +", t, flags=re.M)
    head, out = parts[0], {}
    for p in parts[1:]:
        first, _, body = p.partition("\n")
        m = re.match(r"(\S+)\s+(.*)", first.strip())
        if not m:
            continue
        aid, name = m.group(1), m.group(2).strip()
        fam = re.search(r"\*\*族\*\*[:：]\s*([^*\n]+?)\s*(\*\*|$)", body, re.M)
        tier = re.search(r"\*\*档位\*\*[:：]\s*(核心|常用|签名)", body)
        one = re.search(r"\*\*一句话\*\*[:：]\s*(.+)", body)
        out[aid] = dict(name=name, family=fam.group(1).strip() if fam else "",
                        tier=tier.group(1) if tier else "常用",
                        one=one.group(1).strip() if one else "", md=body.strip())
    intro = re.sub(r"^#.*\n", "", head).strip()
    return intro, out


def graph_payload(items, short):
    """网络图的数据：引擎、族、原子。族“独有”不进图——它没有丝线，这正是它的意思。"""
    eng_order = [e for e in ba.ENGINES if e in {i["engine"] for i in items}]
    for e in sorted({i["engine"] for i in items}):
        if e not in eng_order:
            eng_order.append(e)

    engines = []
    for e in eng_order:
        n = sum(1 for i in items if i["engine"] == e)
        engines.append({"id": e, "name": short.get(e, e), "color": COLORS.get(e, "#5A564E"), "n": n})

    fams = {}
    for it in items:
        f = it["family"]
        if f in ("独有", "（未入库）"):
            continue
        d = fams.setdefault(f, {"id": f, "n": 0, "engines": []})
        d["n"] += 1
        if it["engine"] not in d["engines"]:
            d["engines"].append(it["engine"])
    families = sorted(fams.values(), key=lambda d: (-d["n"], d["id"]))

    atoms = [{"id": i["id"], "name": i["name"], "e": i["engine"], "f": i["family"],
              "t": i["tier"], "o": i["one"]} for i in items]

    private = sum(1 for i in items if i["family"] in ("独有", "（未入库）"))
    # anyu（按语·评点）是原子族，不是第 18 个引擎；图上仍单列，计数时分开
    eng_count = sum(1 for e in engines if e["id"] != "anyu")
    notes = len(engines) - eng_count
    return {
        "stats": {"atoms": len(items), "engines": eng_count, "notes": notes, "families": len(families),
                  "private": private, "shared": len(items) - private},
        "engines": engines, "families": families, "atoms": atoms,
    }


def main():
    idx = json.loads((ROOT / "atoms/index.json").read_text(encoding="utf-8"))
    order = {a["id"]: i for i, a in enumerate(idx)}
    meta = {a["id"]: a for a in idx}
    items, intros = [], {}
    for f in sorted(EXP.glob("*.md")):
        eng = f.stem
        intro, d = parse_explain(f)
        intros[eng] = intro
        for aid, v in d.items():
            m = meta.get(aid, {})
            items.append(dict(id=aid, engine=m.get("engine", eng), name=m.get("name", v["name"]),
                              family=m.get("family") or v["family"] or "（未入库）",
                              tier=v["tier"], one=v["one"], md=v["md"], inlib=aid in meta))
    items.sort(key=lambda x: order.get(x["id"], 10 ** 6))
    OUT.mkdir(parents=True, exist_ok=True)
    ba.SECTION = "engines"
    short = {k: v[1] for k, v in ba.ENGINES.items()}
    short.setdefault('anyu', '按语·评点')

    for it in items:
        src = re.sub(r"^\*\*族\*\*.*$", "", it["md"], count=1, flags=re.M)
        # 列表/引用前补空行，否则 markdown 会把“- ”并进上一段
        src = re.sub(r"(?m)^(?![ \t]*(?:[-*+] |\d+\. |>))(.+)\n(?=[ \t]*(?:[-*+] |\d+\. |>))", r"\1\n\n", src)
        body = markdown.markdown(src, extensions=["sane_lists"])
        content = (f'<article class="ad"><div class="crumb"><a href="index.html">原子库</a> · '
                   f'{esc(short.get(it["engine"], it["engine"]))} · {esc(it["id"])}</div>'
                   f'<h1>{esc(it["name"])}</h1><div class="tags"><span>{esc(it["tier"])}</span>'
                   f'<span>族 · {esc(it["family"])}</span></div><div class="body">{body}</div></article>'
                   '<div class="pager" style="max-width:36em;margin:0 auto;padding:0 24px 56px">'
                   '<a href="index.html">← 原子库</a></div>')
        html = page(f"{it['name']} · 原子库", content + f"<style>{CSS}</style>", "../", desc=(it.get("one") or "")[:120])
        (OUT / f"{slug(it['id'])}.html").write_text(html, encoding="utf-8")

    # ---- 网络图数据与脚本 ----
    payload = graph_payload(items, short)
    (OUT / "graph.js").write_text(
        "window.ATOMS_GRAPH=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")
    shutil.copyfile(ASSET, OUT / "network.js")

    st = payload["stats"]
    netsrc = (f'<section class="netsec">'
              f'<div class="netbar"><div class="nstat">{st["atoms"]} 原子 · {st["engines"]} 引擎 + 按语 · '
              f'{st["families"]} 族 · {st["private"]} 独有 · {st["shared"]} 共用</div></div>'
              f'<div class="netwrap"><canvas id="net" role="application" aria-roledescription="可交互关系图" tabindex="0"'
              f' aria-label="原子关系网络图：外环是 {st["engines"]} 家写作引擎，另含按语·评点；内环是 {st["families"]} 个公共手法族，'
              f'丝线是同一套手法在不同文风里的走线。{st["shared"]} 个共用原子有丝线，'
              f'{st["private"]} 个独有原子没有丝线——那是各家私有的手法。"'
              f' aria-describedby="nethelp netcmt"></canvas>'
              f'<div class="netpanel" id="netpanel" hidden></div>'
              f'<div class="nsr" id="netlive" role="status" aria-live="polite"></div>'
              f'<button class="netreset" id="netreset">复位</button></div>'
              f'<div class="netfoot"><div class="nlegend" id="nlegend" role="group" aria-label="按引擎筛选"></div>'
              f'<p class="nethint" id="nethelp">引擎列在四周，族浮在中间——丝线是同一套手法在不同文风里的走线；'
              f'没有丝线的点，是各家私有的手法。拖动可重排，点引擎只看它一家，点族看它跨了几家。'
              f'键盘：Tab 进入此图，方向键在节点间移动，回车选中，Esc 放下，R 复位。</p></div>'
              f'<div class="nsr" id="netcmt">此图按形状和位置阅读：外圈为引擎，内圈为族，'
              f'连到内圈的为共用原子，孤立的为独有原子。颜色只是第二重线索。</div>'
              f'</section>')

    # ---- 清单：档位 → 族 ----
    tree = defaultdict(lambda: defaultdict(list))
    for it in items:
        tree[it["tier"]][it["family"]].append(it)
    engs = sorted({it["engine"] for it in items}, key=lambda e: list(ba.ENGINES).index(e) if e in ba.ENGINES else 99)
    filt = '<button class="on" data-e="">全部</button>' + "".join(
        f'<button data-e="{esc(e)}">{esc(short.get(e, e))}</button>' for e in engs)
    sec = []
    for tr in TIERS:
        fams = tree.get(tr)
        if not fams:
            continue
        n = sum(len(v) for v in fams.values())
        blocks = []
        for fam, lst in sorted(fams.items(), key=lambda kv: (kv[0] in ("独有", "（未入库）"), -len(kv[1]))):
            cards = "".join(
                f'<a class="card" data-e="{esc(i["engine"])}" href="{slug(i["id"])}.html">'
                f'<span class="eng">{esc(short.get(i["engine"], i["engine"]))}</span>'
                f'<b>{esc(i["name"])}</b><div class="one">{esc(i["one"])}</div></a>' for i in lst)
            blocks.append(f'<div class="fam"><h3>{esc(fam)}<small>{len(lst)}</small></h3>'
                          f'<div class="cards">{cards}</div></div>')
        sec.append(f'<section class="tier{" core" if tr == "核心" else ""}"><h2>{tr}<small style="font:12px var(--mono);'
                   f'margin-left:10px;color:var(--ink2)">{n}</small></h2><p>{TIER_NOTE[tr]}</p>{"".join(blocks)}</section>')
    cnt = {t: sum(len(v) for v in tree.get(t, {}).values()) for t in TIERS}

    content = (f'<main class="al"><h1>原子库</h1>'
               '<p class="lead">每一种文风，都由十来个到二十个可拆、可练、可重组的动作构成。'
               '外环是十七家引擎，另含按语·评点；内环是公共手法——丝线是同一套动作在不同文风里的走线；'
               '没有丝线的点，是各家私有的手法。</p>'
               f'{netsrc}'
               f'<div class="allhead"><h2>全部原子</h2>'
               f'<p>{len(items)} 个原子 · 核心 {cnt["核心"]} · 常用 {cnt["常用"]} · 签名 {cnt["签名"]}。'
               '每个原子都有一页讲透：它是什么、为什么管用、用过头会怎样、什么时候别用，以及一道五分钟的练习。</p></div>'
               f'<div class="filt">{filt}</div>{"".join(sec)}</main>')
    net_desc = f'{st["atoms"]} 个原子、{st["families"]} 个族、{st["private"]} 个独有：跨引擎原子总库，附可交互的关系网络图。'
    t = page("原子库", content + f'<style>{CSS}{NET_CSS}</style><script>{JS}</script>'
             f'<script src="graph.js"></script><script src="network.js"></script>', "../", desc=net_desc)
    (OUT / "index.html").write_text(t, encoding="utf-8")
    print(f"built atoms: {len(items)} atom page(s); tiers {cnt}; engines {len(engs)}; "
          f"network {st['atoms']}+{st['families']} nodes, {st['shared']} threads")


if __name__ == "__main__":
    main()
