#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 docs/cangjie/：仓颉 skill 的介绍页。

页面只讲三件事：它给什么、长什么样、怎么用。示例从 cangjie/examples/ 的真实产出里取，
不另写范文；数字（原子数、族数、证据命中率）都从仓库文件里读，避免手写后失真。
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_articles as ba  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "cangjie"
GH = "https://github.com/Greatbeing/writing-engines"

CSS = """
.cg{max-width:760px;margin:0 auto;padding:56px 28px 40px}
.cg h1{font:900 clamp(28px,4.4vw,40px)/1.3 var(--serif);letter-spacing:.08em;margin:8px 0 6px}
.cg .lead{font:400 17.5px/1.95 var(--serif);color:var(--ink);margin:16px 0 0}
.cg hr.rule{border:0;border-top:1px solid var(--zhu);width:64px;margin:22px 0 8px}
.cg h2{font:600 20px/1.6 var(--serif);letter-spacing:.06em;margin:46px 0 12px;padding-left:14px;position:relative}
.cg h2::before{content:"";position:absolute;left:0;top:.55em;width:5px;height:5px;background:var(--zhu)}
.cg p{font:400 16.5px/1.95 var(--serif);margin:0 0 14px}
.cg ul{font:400 16px/1.95 var(--serif);margin:0 0 14px;padding-left:20px}
.cg li{margin:0 0 6px}
.cg code{font:13px var(--mono);background:#EFE9DC;padding:1px 5px}
.cg .atom{border-top:1px solid var(--rule);padding:18px 0 6px}
.cg .atom .n{font:12px var(--mono);letter-spacing:.14em;color:var(--ink2)}
.cg .atom h3{font:600 17px/1.6 var(--serif);margin:4px 0 6px}
.cg .atom .ev{font:400 15.5px/1.9 var(--serif);color:var(--ink2);border-left:2px solid var(--rule);padding-left:12px;margin:6px 0}
.cg .atom .ev b{font-weight:400;color:var(--zhu)}
.cg .kv{display:flex;gap:28px;flex-wrap:wrap;margin:18px 0 0}
.cg .kv div{font:12px var(--mono);letter-spacing:.12em;color:var(--ink2)}
.cg .kv b{display:block;font:600 26px/1.2 var(--serif);letter-spacing:0;color:var(--ink);margin-top:4px}
.cg .box{border:1px solid var(--rule);padding:16px 20px;margin:16px 0}
.cg .box .lab{font:12px var(--mono);letter-spacing:.14em;color:var(--ink2);margin-bottom:6px}
.cg a{color:var(--ink);border-bottom:1px solid var(--rule)}
.cg a:hover{color:var(--zhu);border-color:var(--zhu)}
@media(max-width:640px){.cg{padding-left:20px;padding-right:20px}}
"""


def stats():
    import json
    idx = ROOT / "atoms" / "index.json"
    n_atoms = len(json.loads(idx.read_text(encoding="utf-8"))) if idx.exists() else 0
    fam = ROOT / "cangjie" / "references" / "families.md"
    n_fam = len(re.findall(r"^## ", fam.read_text(encoding="utf-8"), re.M)) if fam.exists() else 0
    notes = ROOT / "cangjie" / "references" / "trial-notes.md"
    hit = "—"
    if notes.exists():
        m = re.findall(r"\*\*(\d+/\d+ = \d+%)\*\*", notes.read_text(encoding="utf-8"))
        hit = m[-1] if m else hit
    return n_atoms, n_fam, hit


def atoms(n=3):
    """从示范产出里取前 n 个动作，原样引用证据。"""
    ex = sorted((ROOT / "cangjie" / "examples").glob("*.md"))
    if not ex:
        return ""
    txt = ex[0].read_text(encoding="utf-8")
    blocks = re.split(r"^### ", txt, flags=re.M)[1:]
    out = []
    for b in blocks[:n]:
        head = b.splitlines()[0]
        name = head.split("·")[0].strip()
        fam = head.split("·")[1].strip() if "·" in head else ""
        seen = re.search(r"见于 (\d+) 篇", head)
        do = re.search(r"\*\*做法\*\*[:：]\s*(.+)", b)
        ev = re.search(r"\*\*证据\*\*[:：]\s*(.+)", b)
        use = re.search(r"\*\*练一下\*\*[:：]\s*(.+)", b)
        if not (do and ev):
            continue
        evs = re.sub(r"；(A\d+)([「“])", r"</div><div class='ev'>\1\2", ev.group(1))
        out.append(
            f'<div class="atom"><div class="n">{len(out)+1:02d} · {fam}'
            + (f" · 见于 {seen.group(1)} 篇" if seen else "") + "</div>"
            f"<h3>{name}</h3>"
            f"<p>{do.group(1).strip()}</p>"
            f'<div class="ev">{evs}</div>'
            + (f'<p class="ex">练一下：{use.group(1).strip()}</p>' if use else "")
            + "</div>")
    return "".join(out)


def main():
    n_atoms, n_fam, hit = stats()
    body = f"""<main class="cg">
<h1>仓颉</h1>
<p class="lead">贴进同一位作者的三篇以上文章，它拆出这位作者真正在做的写作动作——不是“文笔好”，是“先报价钱再写人”这样能照做的动作。每个动作配原文证据，和一道你今晚就能写的练习。</p>
<hr class="rule">
<div class="kv">
  <div>对照库<b>{n_atoms}</b>个原子</div>
  <div>归入<b>{n_fam}</b>族</div>
  <div>证据逐字命中<b>{hit}</b></div>
</div>

<h2>它给什么</h2>
<p>默认给<b>学习版</b>：5–8 个动作，每个都有做法、什么时候用、原文证据、库里同类、练一下。只见于一篇的，单列“单篇观察”，不硬凑成风格。</p>
<p>用户说要提交，才出<b>贡献版</b>：按 <a href="{GH}/blob/master/SPEC.md">SPEC</a> 的七节结构生成引擎草稿，交给维护者补红线、跑盲评。</p>

<h2>一次真实拆解</h2>
<p>下面是拿汪曾祺体三篇示范稿跑出来的前三个动作，证据逐字摘自原文，可逐条核对。</p>
{atoms(3)}
<p style="margin-top:18px"><a href="{GH}/blob/master/cangjie/examples/2026-11-27-汪曾祺体三篇拆解.md">看完整六条 ↗</a></p>

<h2>它不做什么</h2>
<ul>
<li>不给单篇打分——那是<a href="../daily/">批改台</a>的事。</li>
<li>不代写。练习留给你，写由你写。</li>
<li>不编证据。证据必须是原文里连续的一段，逐字可核；拼不出来就删掉这个动作，不凑数。</li>
</ul>

<h2>怎么用</h2>
<div class="box"><div class="lab">一 · 装成 skill</div>
<p>把 <code>cangjie/</code> 整个目录放进你的 skills 目录（如 <code>~/.claude/skills/</code>），之后说“拆一下这个作者”，附三篇以上全文。</p></div>
<div class="box"><div class="lab">二 · 不装也能用</div>
<p>把 <a href="{GH}/blob/master/cangjie/SKILL.md">SKILL.md</a> 和 <code>references/families.md</code> 的内容直接发给任何能读长文的模型，再说一次你的要求，效果一样。</p></div>

<h2>凭什么信它</h2>
<p>证据保真是这套东西唯一不能妥协的地方，所以它被单独测过：同一份语料跑四轮，每轮改一处提示词，统计证据能不能在原文里逐字找到。现在这一版的命中率是 {hit}，过程记在
<a href="{GH}/blob/master/cangjie/references/trial-notes.md">试跑记录</a>里，可以照着复跑。</p>
<p>对照库是仓库里 {n_atoms} 个原子、{n_fam} 个族；拆出来的动作要能对上库里的族，对不上才标“独有”。</p>

<h2>和另外三件东西的关系</h2>
<ul>
<li><a href="../engines/">写作引擎</a>：成品，装上就能写。仓颉产出的草稿走这条线入库。</li>
<li><a href="../lecture/">写作讲义</a>：把原子讲成课。想系统学，先看讲义。</li>
<li><a href="../daily/">批改台</a>：每天一篇，写—评—改全程留档。</li>
</ul>
</main>"""
    OUT.mkdir(parents=True, exist_ok=True)
    ba.SECTION = "eval"
    (OUT / "index.html").write_text(
        ba.page("仓颉 · 把风格拆成能重排的字", f"<style>{CSS}</style>" + body, "../", desc="仓颉：给不写代码的人——贴三篇文章，拆出作者真正在做的写作动作。"),
        encoding="utf-8")
    print("built cangjie page")


if __name__ == "__main__":
    main()
