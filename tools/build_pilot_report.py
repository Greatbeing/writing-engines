#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 explain-pilot + explain-pilot-r2 的结论做成官网一篇文章。

数据来源（已核对，不是手算）：
  eval/explain-pilot/REPORT.md     第一轮：B（讲透全文）vs A（只给原稿）
  eval/explain-pilot-r2/REPORT.md  第二轮：A/B/C 三组，拆开“知道手法名”与“读全文”

这是全项目目前唯一一组对真人有效的硬证据（STRATEGY.md 第一节）。
在这篇之前，官网一个字没提；现在把结论、数据、局限一次摊开。

用法：python tools/build_pilot_report.py（需先于 build_site.py 跑，不互相依赖也可）
"""
import sys
from pathlib import Path

import markdown

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_articles as ba  # noqa: E402
from build_articles import page, ROOT  # noqa: E402

OUT = ROOT / "docs" / "lecture"

CSS = """
.rep{max-width:720px;margin:0 auto;padding:56px 28px 40px}
.rep .sub{font:12px var(--mono);color:var(--ink2);letter-spacing:.18em;margin-bottom:8px}
.rep h1{font:900 clamp(26px,3.6vw,38px)/1.35 var(--serif);letter-spacing:.04em;margin:0 0 6px}
.rep hr.rule{border:0;border-top:1px solid var(--zhu);width:64px;margin:18px 0 34px}
.body{font-size:17px;line-height:1.95}
.body h2{font:600 21px/1.6 var(--serif);letter-spacing:.04em;margin:44px 0 14px;padding-left:14px;position:relative}
.body h2::before{content:"";position:absolute;left:0;top:.55em;width:5px;height:5px;background:var(--zhu);border-radius:1px}
.body p{margin:0 0 16px}
.body blockquote{border-left:2px solid var(--ink);padding:2px 0 2px 18px;margin:18px 0;color:var(--ink2);font:400 16.5px/1.9 var(--serif)}
.body table{border-collapse:collapse;width:100%;font:14px/1.7 var(--sans);margin:1.2em 0}
.body th,.body td{border-bottom:1px solid var(--rule);padding:7px 6px;text-align:left}
.body strong{font-weight:600}
.body ul,.body ol{margin:0 0 16px 1.3em}
.body li{margin:6px 0}
.caveat{background:#EFE9DC;border-left:2px solid var(--zhu);padding:4px 20px 6px;margin:18px 0 26px}
.caveat p{margin:10px 0}
@media(max-width:640px){.rep{padding-left:20px;padding-right:20px}.body{font-size:16.5px}}
"""

BODY_MD = """
> 日期：2026-11-26。两轮试点，45 篇稿子、36 次偏好判断。**先说清楚：这不是人类实验**——写作者和评分者都是互相独立的 AI 子代理，没有人类参与。所以它只能说明“讲义里的指令是可执行的”，还不能说明“人类读了会进步”。局限全部列在最后一节。

## 我们想知道什么

讲义里每一讲都在说“这个手法这样用”。但光是讲出来，写作者真的会用、真的能把文章变好吗？还是纸上谈兵、读完就忘？

我们挑了 3 个手法（小处切入、冷笔白描、淡收），做了两轮模型自评试点。每轮都是同一道题、几组不同的资料条件，写完交给模型评分者盲评——评分者不知道哪篇出自哪一组。

- **第一轮**：A 组只拿到题目和一句“改得更好”；B 组额外拿到该手法那一节的讲解（转述版，去掉了档位和相邻原子）。
- **第二轮**：把 B 组的优势拆开——A 组只给题目；C 组多了“手法名 + 一句话定义”；B 组再多了该原子讲透一节的**逐字全文**。这样能看清楚：进步是“知道该做什么”带来的，还是“读了详细讲解”带来的。

## 结论

**第一轮：B 组 18 次判断赢了 18 次**（Wilson 95% 置信区间 82.4%–100%），评分者打的 AI 腔分（1–5，越低越好）从 3.28 降到 1.72，两位评分者在全部 9 道题上判断一致。

| 原子 | B 胜 / 判断次数 | 胜率 | Wilson 95% 区间 |
|---|---|---|---|
| 小处切入 | 6/6 | 100% | 61.0%–100% |
| 冷笔白描 | 6/6 | 100% | 61.0%–100% |
| 淡收 | 6/6 | 100% | 61.0%–100% |
| **合计** | **18/18** | **100%** | **82.4%–100%** |

第二轮把优势拆开后看到：**C 组（只多了手法名 + 一句话）对 A 组已经是 15/18**（60.8%–94.2%，判为通过）——大部分提升，光靠“知道要做什么”就拿到了。**B 组对 C 组是 12/18**（43.7%–83.7%，判为不确定）：读全文讲透，整体上不能说比只知道手法名更好。

但拆到单个手法看，差别很大：

- **“淡收”这一讲多给了东西。** 它专门点出了“用过头”的两个坑（硬加“哈哈”、叹气前堆警句）。读过全文的 B 组 6/6 全部避开；只知道定义的 C 组仍有稿子踩坑——有一篇在叹气前先放了警句“跑慢一点，或许更自在些”，另两篇都以“长长地出了一口气”收尾。这一讲 B 对 C 是 6/6。
- **“冷笔白描”的全文没帮上忙。** 它的一句话定义（“情绪不出口，结尾最冷”）本身已经够用，B 对 C 只有 2/6；而且 B 稿反而写得更短更薄（平均 227 字，C 平均 258 字），读感没有更好。

## 这对写作者意味着什么

在这组模型自评里，只给手法名加一句话定义就拿到了大部分提升。
如果某个手法容易在“用过头”或“用反”上翻车（讲义里会标出这类坑），读全文的那组更能避开坑。人读了是否同样有效，这组数据答不了。

## 局限（不摊开讲就是误导）

1. **没有人类参与。** 写作者、偏好评分者、手法判定者全部是同一类模型的子代理（Codex），彼此独立、不共享上下文，但审美偏好可能一致。**这是最大的局限**：它能说明“文档里的指令是可执行的”，不能说明“人类读了会写得更好”。要验证后者需要真人——这正是我们接下来要做的。
2. **样本小。** 18～27 次判断，置信区间本身就宽；“不确定”常常只是样本不够，不是真的没有差异。第二轮 9 道题里两位评分者有 8 道排序完全一致，有效样本更接近 9。
3. **第一轮的条件不对称。** 评分者知道目标手法，A 组的写作者却不知道；B 组的优势有一部分可能来自“评分标准跟着目标手法走”。第二轮让评分者不知道手法名，才把这一层剥掉。
4. **只测了 3 个手法。** 不能直接推广到全部 192 个原子。
5. **AI 味检测器不能当证据。** 两三百字的改写稿上它几乎分不出差别，18 篇里 14 篇都是 0 分。这次只能说明两组都没有词表型 AI 腔。

原始数据、评分明细、解盲脚本全部在仓库里，可以逐条核对：
"""

LINKS = (
    '<p><a href="https://github.com/Greatbeing/writing-engines/blob/master/eval/explain-pilot/REPORT.md">'
    "第一轮完整报告 ↗</a> · "
    '<a href="https://github.com/Greatbeing/writing-engines/blob/master/eval/explain-pilot-r2/REPORT.md">'
    "第二轮完整报告 ↗</a></p>"
)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    body = markdown.markdown(BODY_MD, extensions=["tables", "sane_lists"])
    body = body.replace("<h2>局限", '<div class="caveat-wrap">') if False else body
    # 把“局限”小节之后到结尾包一层浅底框，突出“这是我们自己摊开的保留意见”
    marker = "<h2>局限（不摊开讲就是误导）</h2>"
    if marker in body:
        head, tail = body.split(marker, 1)
        body = head + marker + f'<div class="caveat">{tail}{LINKS}</div>'
    else:
        body = body + LINKS

    content = (
        '<article class="rep"><div class="sub">采风 · 写作讲义</div>'
        "<h1>我们做了个实验：把技法讲透，写作会变好吗？</h1><hr class=\"rule\">"
        f'<div class="body">{body}</div></article>'
        f"<style>{CSS}</style>"
    )
    ba.SECTION = "lecture"
    (OUT / "report.html").write_text(
        page(
            "我们做了个实验：把技法讲透，写作会变好吗？",
            content,
            "../",
            desc="两轮模型自评试点、45 篇稿子：知道手法名基本就够用，读全文讲透只在少数“容易用过头”的手法上多给了东西。写作者和评分者都是 AI 子代理，没有人类参与——这个局限写在最前面。",
        ),
        encoding="utf-8",
    )
    print("built docs/lecture/report.html")


def write_redirect():
    """旧地址 docs/eval/report.html → docs/lecture/report.html 的跳转页。

    教学有效性实验从评测线挪到讲义线后，老链接不该 404。
    """
    old = ROOT / "docs" / "eval"
    old.mkdir(parents=True, exist_ok=True)
    stub = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<title>跳转 · 采风</title>'
        '<meta http-equiv="refresh" content="0; url=../lecture/report.html">'
        '<meta name="robots" content="noindex">'
        '<style>body{background:#F5F1E8;color:#1A1A1A;'
        'font:16px/1.9 -apple-system,"PingFang SC",sans-serif;'
        'display:grid;place-items:center;height:100vh;margin:0}'
        'a{color:#B23A2B}</style></head><body>'
        '<p>这篇实验报告已挪到讲义线下：<a href="../lecture/report.html">继续阅读 →</a></p>'
        '<script>location.replace("../lecture/report.html")</script></body></html>'
    )
    (old / "report.html").write_text(stub, encoding="utf-8")
    print("built docs/eval/report.html（跳转 → lecture/report.html）")


if __name__ == "__main__":
    main()
    write_redirect()
