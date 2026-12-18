#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""采风编辑部流水线：选题 → 撰稿 → 评审 → 修改 → 发布，外加引擎迭代。

两个角色：
  撰稿人（being）：topic / draft / revise / publish
  评审人（god）  ：review / evolve 的裁判

一篇稿子一个目录 drafts/pipeline/<id>/，meta.json 记状态：
  topic → drafted → reviewed → (revise ≤2 轮) → approved → published
                                             ↘ rejected
每一步都只看 meta.json 的状态推进，所以任一台机器挂了，另一台下次接着跑。

评审标准（取代旧的“指纹逐条打勾”）：
  1. 读者会不会读下去（1–5）
  2. 最像这位作者的一处、最不像的一处（各引一句）
  3. 只改一处：原句 → 改句
  指纹只作证据，不计分。禁止“为了凑指纹而加词”的建议。

引擎迭代（evolve，每周一次/引擎）：
  汇总该引擎近期评审里“最不像”的句子 → 让模型给 SKILL.md 提一处修改 →
  同一选题用旧版、新版各写一篇 → 评审人盲比（顺序随机）→
  新版赢且 lint 通过才落盘，否则只留提案记录。

用法：
  python3 tools/pipeline/pipeline.py step          # 推进所有能推进的稿子（撰稿端）
  python3 tools/pipeline/pipeline.py review        # 评审所有待评稿（评审端）
  python3 tools/pipeline/pipeline.py evolve [--engine X] [--dry-run]
  python3 tools/pipeline/pipeline.py status
"""
import argparse
import datetime as dt
import json
import os
import random
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "daily"))
import write as W  # noqa: E402  复用门禁、checker、git、模型调用

ROOT = W.ROOT
# 同时在途的稿子数：17 个引擎轮一遍要几周，所以一轮开 2 篇；想更快可设 PIPE_BATCH=3
BATCH = max(1, int(os.environ.get("PIPE_BATCH", "2")))
PIPE = ROOT / "drafts" / "pipeline"
EVO = PIPE / "_evolve"
WORK = Path(tempfile.mkdtemp(prefix="writing-pipe-"))
MAX_REVISE = 2
PASS_STARS = 4

NO_PADDING = ("禁止的建议：为了让某条风格指纹“出现”而往句子里加词（例如在句首加“说白了”）。"
              "指纹是这位作者的自然倾向，不是配额。好的修改只会让句子更像人话、更准。")


# ---------- 基础 ----------
def llm(system, user):
    s, u = WORK / "s.txt", WORK / "u.txt"
    s.write_text(system, encoding="utf-8")
    u.write_text(user, encoding="utf-8")
    return W.call_llm(s, u)


def pieces():
    PIPE.mkdir(parents=True, exist_ok=True)
    out = []
    for d in sorted(PIPE.iterdir()):
        if d.is_dir() and (d / "meta.json").exists():
            try:
                meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError) as e:
                print(f"[pipeline] skip {d.name}: bad meta.json ({e})", file=sys.stderr)
                continue
            out.append((d, meta))
    return out


def save(d, meta):
    meta["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def last_draft(d, meta):
    return (d / f"draft-v{meta['version']}.md").read_text(encoding="utf-8")


def _repair_delim_quotes(s):
    """把「定界位置」的全角引号换回 ASCII 双引号，保留字符串内部的。

    模型常见的坏输出（2026-12-16 实测）：
        {"candidates": ["单位里的“隐形人”…", “数字枷锁”：当考核变成…", …]}
    第 2 个元素用全角 “ 开头 —— 不是合法 JSON。

    判据只看「前/后一个非空白字符是不是 JSON 结构符」：
      · 开头 “ ：前一个是 [ , : { → 它是定界符，换掉
      · 结尾 ” ：后一个是 ] , } : → 它是定界符，换掉
      · 其余位置（如「单位里的“隐形人”」里的那对）一律保留 —— 那是正文，
        用户的排版偏好就是正文用全角引号。
    只在 strict 解析已失败时调用，所以误伤的风险被限制在「本来就要失败」的输入上。
    """
    out = []
    n = len(s)
    for i, ch in enumerate(s):
        if ch not in "“”":
            out.append(ch)
            continue
        prev = ""
        for j in range(i - 1, -1, -1):
            if not s[j].isspace():
                prev = s[j]
                break
        nxt = ""
        for j in range(i + 1, n):
            if not s[j].isspace():
                nxt = s[j]
                break
        if (ch == "“" and prev in "[,:{") or (ch == "”" and nxt in "],}:"):
            out.append('"')
        else:
            out.append(ch)
    return "".join(out)


def _outer_object(text):
    """取出最外层 {...}。优先 ```json 围栏里的；否则取第一个 { 到最后一个 }。"""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        return m.group(1)
    i, j = text.find("{"), text.rfind("}")
    return text[i:j + 1] if i != -1 and j > i else ""


def json_block(text):
    """从模型输出里取出 JSON 对象。strict 失败后尝试修复定界符位置的全角引号。"""
    raw = _outer_object(text or "")
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    try:
        return json.loads(_repair_delim_quotes(raw))
    except json.JSONDecodeError:
        return {}


# 写作 agent 不用的引擎：公文体的产物不适合公开批改台（涉体制内身份与行文规范），
# 引擎本身保留在仓库里作为技术资产，只是不参与自动撰稿轮换。
# 用环境变量可临时放开：PIPE_ALLOW_ENGINES=gongwen-writing
ENGINE_BLOCKLIST = {
    e.strip() for e in os.environ.get("PIPE_BLOCK_ENGINES", "gongwen-writing").split(",") if e.strip()
}


def pick_engine():
    """轮换：选最久没写过的引擎（不再随机）。"""
    pool = [e for e in W.engines() if e not in ENGINE_BLOCKLIST]
    last = {e: "" for e in (pool or W.engines())}
    for _, m in pieces():
        # 只统计 pool 内的引擎。原来的写法会把 pool 外的引擎（含黑名单里的
        # 公文体）写进 last，sorted(last)[0] 就可能选中它 —— 实测复现：
        # 存在一篇公文体旧稿时 pick_engine() 返回 gongwen-writing。
        e = m.get("engine")
        if e in last:
            last[e] = max(last[e], m.get("created", ""))
    return sorted(last, key=lambda e: (last[e], e))[0]


# ---------- 1. 选题 ----------
JSON_STRICT = (
    "\n\n【格式硬性要求】上一次输出不是合法 JSON，请严格遵守：\n"
    "1. JSON 的字符串定界符必须是 ASCII 半角双引号 \"，不是全角 “ ”。\n"
    "2. 只有中文正文里要用的引号才写全角 “ ”。\n"
    "3. 只输出一个 JSON 对象，不要任何解释文字、不要尾随逗号。"
)


def llm_json(system, user, need=None, tries=2):
    """调 LLM 取 JSON；解析失败就带着更严的格式要求重试一次。

    返回 (dict, 原始输出)。need 给定时，该键必须有值才算成功。
    失败仍抛 RuntimeError —— 但此时已经重试过，且错误信息带上了完整原文，
    不再是只截前 200 字符（那正是这次排查困难的原因）。
    """
    last = ""
    for i in range(tries):
        last = llm(system, user if i == 0 else user + JSON_STRICT)
        j = json_block(last)
        if j and (need is None or j.get(need)):
            return j, last
    raise RuntimeError(f"模型输出无法解析为 JSON（已重试 {tries} 次）：\n{last[:1500]}")


def do_topic(engine=None, tag=None):
    engine = engine or pick_engine()
    avoid = W.existing_titles(engine) + [m.get("topic", "") for _, m in pieces()]
    _TOPIC_USER = f"""为写作引擎“{engine}”出 3 个选题，再自己挑最好的一个。

引擎文档摘要：
{W.skill_body(engine)[:1500]}

标准：这位作者真的会写的题；有具体场景和人；不追热点、不写真人真品牌。

【引号规则，两种场合别混】
· JSON 语法：字符串定界符必须用 ASCII 半角双引号 "（不是全角 “ ”）。
· 中文正文：正文里要用的引号写全角 “ ”，不写「」。
反例（会让解析失败）：{{"candidates": [“数字枷锁”...]}}
正例：{{"candidates": ["“数字枷锁”：当考核变成…"]}}
避开：{"；".join(avoid[-30:]) or "无"}

输出 ```json {{"candidates":["..","..",".."],"pick":"..","angle":"一句话切口","why":"为什么适合这个引擎"}}```"""
    out = llm("你是一位资深选题编辑。只输出 JSON。", _TOPIC_USER)
    j = json_block(out)
    if not j.get("pick"):
        # 严格解析失败 → 带着格式要求重试一次；仍失败才放弃这一轮
        out = llm("你是一位资深选题编辑。只输出 JSON。", _TOPIC_USER + JSON_STRICT)
        j = json_block(out)
    if not j.get("pick"):
        raise RuntimeError("选题输出无法解析（已重试）：" + out[:1500])
    base = f"{dt.date.today().isoformat()}-{engine.replace('-writing', '')}" + (f"-{tag}" if tag else "")
    # 目录已存在＝同日同引擎已有稿：绝不复用（复用会覆盖原稿），顺次加 -2/-3
    n, d = 2, PIPE / base
    while d.exists():
        d = PIPE / f"{base}-{n}"
        n += 1
    pid = d.name
    d.mkdir(parents=True, exist_ok=True)
    (d / "topic.md").write_text(
        f"# 选题：{j['pick']}\n\n- 引擎：`{engine}`\n- 切口：{j.get('angle', '')}\n- 理由：{j.get('why', '')}\n"
        f"- 备选：{' / '.join(j.get('candidates', []))}\n", encoding="utf-8")
    meta = {"id": pid, "engine": engine, "topic": j["pick"], "angle": j.get("angle", ""),
            "status": "topic", "version": 0, "created": dt.datetime.now().isoformat(timespec="seconds"),
            "history": []}
    save(d, meta)
    print(f"[选题] {pid}：{j['pick']}")
    return d, meta


# ---------- 2. 撰稿 / 4. 修改 ----------
def _attempted(n):
    """这一轮真正跑了几次 LLM。0 次 = 模型从未产出正文 = 瞬时故障。"""
    return n


class Transient(RuntimeError):
    """模型没产出正文（超时/网关故障/空返回）—— 基础设施问题，不是稿件质量问题。"""


def write_with_gate(engine, user, skill=None, max_tries=3):
    """撰稿并过机械门禁（字数/违禁词/checker）；最多 max_tries 稿。

    两种失败必须分开，调用方要区别对待：
      · 模型没产出正文 → 抛 Transient。调用方**保持状态不变**，下一轮重试。
      · 三稿都被门禁打回 → 返回 (None, None)。这是质量问题，可以定案 rejected。

    过去两者都返回 (None, None)，调用方一律记成「三稿均未过机械门禁」。
    实测 28 篇 rejected 里有 9 篇**从未产出过正文**，却被记成质量问题 ——
    基础设施故障被当成了质量证据。
    """
    system = W.sys_prompt(engine) if skill is None else W.sys_prompt(engine).replace(W.skill_body(engine), skill)
    fb = ""
    for _ in range(max_tries):
        text = llm(system, user + fb)
        if not text:
            print("[撰稿] 模型超时或返回空，放弃本轮（瞬时故障，非质量问题）", file=sys.stderr)
            raise Transient("模型未产出正文")
        bad = W.judge(text, engine)
        tmp = WORK / "probe.md"
        tmp.write_text(text, encoding="utf-8")
        sc = W.check_score(engine, tmp)
        if sc is not None and sc >= W.pass_below(engine):
            bad.append(f"checker {sc}")
        if not bad:
            return text, sc
        fb = f"\n\n上一稿被打回：{'；'.join(bad)}。重写。"
    return None, None


def draft_prompt(meta):
    lo, hi = W.length_range(meta["engine"])
    return (f"用“{meta['engine']}”写一篇中文文章。题目方向：{meta['topic']}。切口：{meta['angle']}。\n"
            f"正文 {lo}–{hi} 汉字（这是该文体的自然篇幅，超了会腻、少了不成立）；"
            "第一行 `# 标题`；结尾另起一行 `> 综合创作。`；不点名真人真品牌。"
            "中文引号用全角双引号 “ ”，不用「」。只输出文章。")


def _title_of(text, fallback=""):
    """成稿第一行 `# 标题` 才是真题目；没有就退回选题描述。"""
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        return s[2:].strip() if s.startswith("# ") else fallback
    return fallback


def do_draft(d, meta):
    text, sc = write_with_gate(meta["engine"], draft_prompt(meta))
    if not text:
        meta["status"] = "rejected"
        meta["history"].append("撰稿三稿均未过机械门禁（三稿都已生成，是质量问题）")
        return save(d, meta)
    meta["version"] = 1
    (d / "draft-v1.md").write_text(text, encoding="utf-8")
    meta.update(status="drafted", checker=sc, title=_title_of(text, meta.get("topic", "")))
    meta["history"].append(f"v1 撰稿 checker={sc}")
    save(d, meta)
    print(f"[撰稿] {meta['id']} v1 checker={sc}")


def _review_comment(d, meta):
    """取回上一版评审的评语正文（去掉 JSON 块），给修改环节当上下文。

    原来的修改提示词只喂 least_like + fix_to + note 三个字段，评语里
    「从哪一段开始结构坍塌」这种关键判断全丢了，模型只能盲改。
    """
    p = d / f"review-v{meta['version']}.md"
    if not p.exists():
        return ""
    t = p.read_text(encoding="utf-8")
    t = re.split(r"```json", t)[0]
    return re.sub(r"\s+", " ", t).strip()[:400]


def do_revise(d, meta):
    rv = meta["reviews"][-1]
    prev = last_draft(d, meta)
    if rv.get("stars") is None:
        # 缺 stars 时绝不能填默认值：实测 2026-12-15-feature v1 的 reviews 缺
        # stars 键被填成 3，而 review 文件里模型原话是 stars：2。
        # 伪造的分数会驱动 do_revise，也会进公开的批改台。
        raise RuntimeError(f"评审记录缺 stars，拒绝伪造分数：keys={sorted(rv)}")
    stars = int(rv["stars"])
    keep = str(rv.get("most_like") or "").strip()
    kill = str(rv.get("least_like") or "").strip()
    lesson = str(rv.get("lesson") or "").strip()
    fix_from = str(rv.get("fix_from") or "").strip()
    fix_to = str(rv.get("fix_to") or "").strip()
    note = str(rv.get("note") or "").strip()
    comment = _review_comment(d, meta)
    n_prev = W.chars_of(prev)
    lo, hi = W.length_range(meta["engine"])

    user = (
        f"上一版被评 {stars}/5。要改到 4 分以上才能发，所以这一稿必须动真格。\n\n"
        f"【评审评语】\n{comment or '（无）'}\n\n"
        f"【必须保留】全文最好的一句，改完必须还在（可微调）：\n{keep or '（评审没指定）'}\n\n"
        f"【必须消失】评审点名最差的一段，改完不许再出现：\n{kill or '（评审没指定）'}\n\n"
        f"【照这个改】{fix_from} → {fix_to}\n\n"
        f"【一条铁律】{lesson or '（无）'}\n\n"
        f"【评审总结】{note or '（无）'}\n\n"
        "改法，按顺序做：\n"
        "1. 先判断评审说的是「某几句不好」还是「结构有问题」。是后者就重排结构——"
        "题目可以留，但段落顺序和推进方式不要照抄上一版。\n"
        "2. 删掉所有解释性、感悟性、总结性的段落。上一版失分基本都在这类段落上。\n"
        "3. 删完篇幅会掉，用**新的具体场景、动作或对话**补回来；"
        "不许用形容词、排比、感叹凑字数。\n"
        f"4. 同一个意思只说一遍。上一版 {n_prev} 字，这一版不要明显更长。\n"
        f"{NO_PADDING}\n\n"
        "【硬性格式，违反会被机械门禁直接打回】\n"
        f"· 正文 {lo}–{hi} 汉字。删完如果不够，用新的具体场景、动作或对话补回来，"
        "不许用形容词、排比、感叹凑字数。\n"
        "· 第一行必须是 `# 标题`。\n"
        "· 结尾另起一行 `> 综合创作。`。\n"
        "· 中文引号用全角双引号 “ ”，不用「」。\n\n"
        f"原稿：\n---\n{prev}\n---\n输出修改后的完整文章。"
    )
    text, sc = write_with_gate(meta["engine"], user)
    if not text:
        meta["status"] = "rejected"
        meta["history"].append("修改稿未过机械门禁（稿已生成，是质量问题）")
        return save(d, meta)
    meta["version"] += 1
    (d / f"draft-v{meta['version']}.md").write_text(text, encoding="utf-8")
    meta.update(status="drafted", checker=sc, title=_title_of(text, meta.get("title", "")))
    meta["history"].append(f"v{meta['version']} 修改 checker={sc}")
    save(d, meta)
    print(f"[修改] {meta['id']} v{meta['version']}（{stars}/5 → 目标 4+）")


# ---------- 3. 评审 ----------
REVIEW_SYS = ("你是一位严苛的中文文学编辑，替读者把关。判断标准只有一个：这篇值不值得读完、像不像那位作者。"
              "评审具体到句子。" + NO_PADDING)


def review_text(engine, text):
    out = llm(REVIEW_SYS, f"""评审这篇“{engine}”引擎写的文章。

作者风格参考（只作证据，不逐条打分）：
{W.skill_body(engine)[:2000]}

文章：
---
{text}
---

先写不超过 300 字的评语，再输出 JSON（字符串定界符用 ASCII 半角双引号 "，
中文正文里的引号才写全角 “ ”）：
```json
{{"readability":1-5,"most_like":"最像作者的一句（原文）","least_like":"最不像作者/最像AI的一句（原文）",
"fix_from":"要改的原句","fix_to":"改后的句子","stars":1-5,"note":"一句话",
"lesson":"一条能直接拿去用的做法（祈使句，≤40字，如“写人物先写他手上的活，别先写心情”）；只讲道理、抽不出就空字符串",
"gem":"全文最值得重读的一句原文，逐字摘；没有就空字符串",
"gem_why":"这一句为什么经得起重读（≤30字，说手法不说感想）"}}
```
stars：5 可以署名发表；4 小瑕疵可发；3 要改；≤2 题或结构有问题。
lesson 收“怎么做”，不收“要有感染力”这类道理；gem 宁缺毋滥，多数文章一句都没有。""")
    j = json_block(out)
    j["text"] = out
    return j


def do_review(d, meta):
    body = last_draft(d, meta)
    rv = review_text(meta["engine"], body)
    # 句库只要原文里真有的句子：模型摘错一个字就丢掉，不修
    gem = str(rv.get("gem") or "").strip().strip("“”\"'“”")
    if not gem or gem not in body.replace("\n", ""):
        rv["gem"], rv["gem_why"] = "", ""
    rv["lesson"] = str(rv.get("lesson") or "").strip()[:80]
    v = meta["version"]
    (d / f"review-v{v}.md").write_text(rv.pop("text"), encoding="utf-8")
    if rv.get("stars") is None:
        # 缺 stars 时绝不能填默认值：实测 2026-12-15-feature v1 的 reviews 缺
        # stars 键被填成 3，而 review 文件里模型原话是 stars：2。
        # 伪造的分数会驱动 do_revise，也会进公开的批改台。
        raise RuntimeError(f"评审记录缺 stars，拒绝伪造分数：keys={sorted(rv)}")
    stars = int(rv["stars"])
    meta.setdefault("reviews", []).append({"version": v, **rv})
    if stars >= PASS_STARS:
        meta["status"] = "approved"
    elif stars <= 1 or v > MAX_REVISE:
        meta["status"] = "rejected"
    else:
        meta["status"] = "reviewed"
    meta["history"].append(f"v{v} 评审 {stars}/5 → {meta['status']}")
    save(d, meta)
    print(f"[评审] {meta['id']} v{v} {stars}/5 → {meta['status']}")


# ---------- 5. 发布 ----------
def do_publish(d, meta):
    text = last_draft(d, meta)
    title = _title_of(text, meta.get("topic", ""))
    dst = ROOT / "engines" / meta["engine"] / "examples" / f"{W.slug(title, meta['id'][:10])}.md"
    if dst.exists():
        # slug 截断 24 字，同日同引擎标题相近就会撞名。已发布的范文不能被静默覆盖。
        n = 2
        while (dst.parent / f"{dst.stem}-{n}{dst.suffix}").exists():
            n += 1
        dst = dst.parent / f"{dst.stem}-{n}{dst.suffix}"
        print(f"[发布] 同名已存在，改写 {dst.name}（不覆盖已发布范文）")
    dst.write_text(text, encoding="utf-8")
    if BUILD_SITE and not _run_site_gens():
        print("[发布] 站点构建失败，暂缓", file=sys.stderr)
        return
    meta.update(status="published", published=dst.relative_to(ROOT).as_posix(), title=title)
    meta["history"].append("发布")
    save(d, meta)
    print(f"[发布] {title} → {meta['published']}")


# ---------- 引擎迭代 ----------
def evolve(engine=None, dry=False):
    done = {p.name.split("__")[0] for p in EVO.glob("*.md")} if EVO.exists() else set()
    week = dt.date.today().strftime("%G-W%V")
    cands = {}
    for _, m in pieces():
        for rv in m.get("reviews", []):
            cands.setdefault(m["engine"], []).append(rv)
    pool = [engine] if engine else [e for e, rs in cands.items() if len(rs) >= 2 and f"{week}-{e}" not in done]
    if not pool:
        print("[迭代] 本周没有评审数据足够（≥2 条）的引擎。"); return
    eng = pool[0]
    rs = cands.get(eng, [])
    evidence = "\n".join(f"- {r.get('stars')}/5 最不像：{r.get('least_like')}｜建议：{r.get('fix_to')}" for r in rs[-8:])
    intel = PIPE / "_intel" / f"{eng}.md"
    if intel.exists():  # 外部情报：对标账号新文章里“引擎没写到的新手法”
        evidence += "\n\n外部对标文章拆解（节选）：\n" + intel.read_text(encoding="utf-8")[-3000:]
    old = W.skill_body(eng)
    prop = llm("你是写作引擎的维护者。只输出 JSON。" + NO_PADDING, f"""下面是引擎“{eng}”的 SKILL.md 和近期评审证据。
找出证据背后最常见的一个病根，给 SKILL.md 提**一处**修改（新增或替换一段，≤200 字）。
不要加配额式规则（“至少出现 N 次”）；写成作者的做法和理由。

证据：
{evidence or '（无）'}

SKILL.md：
{old}

输出 ```json {{"diagnosis":"病根","find":"原文中要被替换的一段（必须逐字存在；新增则填空串）","replace":"新段落","after_heading":"新增时放在哪个 ## 标题下"}}```""")
    j = json_block(prop)
    new = old
    if j.get("find") and j["find"] in old:
        new = old.replace(j["find"], j.get("replace", ""), 1)
    elif j.get("replace"):
        h = j.get("after_heading", "")
        i = old.find(h) if h else -1
        new = (old[: old.find("\n", i) + 1] + "\n" + j["replace"] + "\n" + old[old.find("\n", i) + 1:]) if i >= 0 \
            else old + "\n\n" + j["replace"] + "\n"
    if new == old:
        print("[迭代] 提案无法应用：" + prop[:200]); return

    # A/B：同一选题，旧版/新版各写一篇，盲比。tag=ab 用独立目录，不占轮换、不碰在途稿
    _, meta = do_topic(eng, tag="ab") if not dry else (None, {"engine": eng, "topic": "（dry-run）", "angle": ""})
    if dry:
        print(f"[迭代] dry-run {eng}\n病根：{j.get('diagnosis')}\n替换：{j.get('replace')}"); return
    a, _ = write_with_gate(eng, draft_prompt(meta), skill=old)
    b, _ = write_with_gate(eng, draft_prompt(meta), skill=new)
    verdict, winner = "无法比较（有一版未过门禁）", "old"
    if a and b:
        flip = random.random() < 0.5
        x, y = (b, a) if flip else (a, b)
        out = llm(REVIEW_SYS, f"两篇同题文章，哪篇更值得读完、更像“{eng}”的作者？\n\n【甲】\n{x}\n\n【乙】\n{y}\n\n"
                              "先写 100 字理由，最后一行只写“甲”或“乙”。")
        pick = out.strip().splitlines()[-1]
        new_won = ("甲" in pick) == flip
        winner, verdict = ("new" if new_won else "old"), out
    rec = EVO / f"{week}-{eng}__{winner}.md"
    EVO.mkdir(parents=True, exist_ok=True)
    rec.write_text(f"# 引擎迭代 · {eng} · {week}\n\n- 病根：{j.get('diagnosis')}\n- 结果：**{winner} 胜**\n\n"
                   f"## 提案\n\n原：\n\n> {j.get('find') or '（新增）'}\n\n新：\n\n> {j.get('replace')}\n\n"
                   f"## 盲比\n\n{verdict}\n", encoding="utf-8")
    # 拿完 meta 对应的选题目录，避免占用轮换
    (PIPE / meta["id"]).joinpath("meta.json").unlink(missing_ok=True)
    if winner == "new":
        p = ROOT / "engines" / eng / "SKILL.md"
        full = p.read_text(encoding="utf-8")
        backup = full
        p.write_text(full.replace(old, new, 1), encoding="utf-8")
        lint = W.sh([sys.executable, "tools/lint_skill.py", eng])
        if lint.returncode != 0:
            p.write_text(backup, encoding="utf-8")
            rec.write_text(rec.read_text(encoding="utf-8") + "\n\n**lint 未过，已回滚。**\n", encoding="utf-8")
            print("[迭代] 新版胜但 lint 未过，已回滚")
        else:
            print(f"[迭代] {eng} 新版胜，SKILL.md 已更新")
    else:
        print(f"[迭代] {eng} 旧版胜，只留提案记录")


# ---------- 调度 ----------
# 站点产物只能有一台机器生成。
# 两台都重建 docs/ 再各自 push，必然在 docs/articles/*.html 上 rebase 冲突——
# 2026-12-08 实测：being 卡在 rebase 中间、detached HEAD，机器直接停摆。
# 规则：非构建者只写源码（drafts/、engines/*/examples/），不碰 docs/。
# 构建者身份必须显式 opt-in：只有 PIPE_BUILD=1 的机器才写 docs/。
# 原来默认 True，方向是反的——任何忘记设 PIPE_BUILD=0 的机器都会去写产物，
# 与另一台撞在 docs/articles/*.html 上（2026-12-08 实测卡死过一次）。
BUILD_SITE = os.environ.get("PIPE_BUILD", "0") == "1"

# 重建站点必须跑的生成器。seal_seo / build_sitemap 一定要在最后：
# 它们按 docs/ 实际路径回填 canonical 与 sitemap，跑在生成器之前等于没跑。
# 2026-12-15 实测：漏掉这两步时，每轮闭环会抹掉全站 175 个页面的 SEO 块，
# 要等次日 maint-build 才补回来。
sys.path.insert(0, str(ROOT / "tools"))
from site_gens import SITE_GENS  # noqa: E402  唯一清单见 tools/site_gens.py

# 2026-12-18：这里原来只列 5 个生成器，漏了 build_en_site 等 7 个。
# being 的 pipeline 提交 docs 后，CI 全量重建出的 docs/en/* 与提交差 2 行，
# 被「站点重建确定性」门禁判为过期产物 —— 清单必须只有一份。


def _run_site_gens(timeout=600):
    """跑一遍站点生成器；单个失败不中断，返回是否全部成功。"""
    import subprocess
    ok = True
    for gen in SITE_GENS:
        try:
            r = subprocess.run([sys.executable, str(ROOT / gen)], cwd=str(ROOT),
                               capture_output=True, timeout=timeout)
            if r.returncode != 0:
                ok = False
                print(f"[站点] {gen} 失败：{(r.stderr or '')[-200:]}", file=sys.stderr)
        except Exception as exc:                    # noqa: BLE001
            ok = False
            print(f"[站点] {gen} 出错：{type(exc).__name__}: {exc}", file=sys.stderr)
    return ok


def rebuild_site():
    """把这一轮的产出立刻反映到站点（批改台 + 首页计数）。失败不阻塞流水线。"""
    if not BUILD_SITE:
        return                      # 非构建者：产物交给构建者统一生成
    _run_site_gens()                # 失败不阻塞流水线，由下一轮或 maint-build 补


def commit(msg):
    """提交本轮的产出。

    显式路径，不 `git add -A`：全仓 stage 会把别人尚未提交的改动卷进流水线提交
    （2026-12-15 实测：maintain 的 audit 就这样把一份评审修复卷进了「每日体检」）。
    commit 失败也不再 push——原来无条件 push，冲突或钩子拒绝时会推空提交或别人的状态。
    """
    rebuild_site()
    paths = ("docs", "drafts", "engines") if BUILD_SITE else ("drafts", "engines")
    for _p in paths:
        W.git("add", "-A", _p)
    c = W.git("commit", "-m", msg)
    if c.returncode != 0 and "nothing to commit" not in (c.stdout + c.stderr):
        print(f"[提交] commit 失败，未推送：{((c.stderr or c.stdout or '')[-300:])}", file=sys.stderr)
        return
    W.push()


def step(batch=None):
    """撰稿端：推进所有能推进的稿子；在途稿不足 batch 就补新题（引擎互不相同）。

    逐篇 try/except：一篇文章出错（模型超时、输出无法解析）不该拖垮整批。
    失败只记录，状态不变，下一轮定时器会再试。
    """
    batch = BATCH if batch is None else batch
    live = [(d, m) for d, m in pieces() if m["status"] not in ("published", "rejected")]
    while len(live) < batch:
        try:
            d, m = do_topic()
        except Exception as exc:                       # noqa: BLE001
            print(f"[选题] 失败，跳过：{type(exc).__name__}: {exc}", file=sys.stderr)
            break
        live.append((d, m))
    for d, m in live:
        try:
            if m["status"] == "topic":
                do_draft(d, m)
            elif m["status"] == "reviewed":
                do_revise(d, m)
            elif m["status"] == "approved":
                do_publish(d, m)
        except Exception as exc:                       # noqa: BLE001
            print(f"[撰稿] {m.get('id')} 失败，跳过：{type(exc).__name__}: {exc}", file=sys.stderr)
            continue
    commit("pipeline: 撰稿端推进")


def review_all(stale_hours=0):
    """评审所有待评稿。stale_hours>0 时只评“放了超过这么久还没人评”的稿子——
    评审机不在线时由撰稿机兜底，评审机回来照常评新的，不会重复。"""
    now = dt.datetime.now()
    n = 0
    for d, m in pieces():
        if m["status"] != "drafted":
            continue
        if stale_hours:
            try:
                age = (now - dt.datetime.fromisoformat(m.get("updated") or m.get("created"))).total_seconds() / 3600
            except ValueError:
                age = 0
            if age < stale_hours:
                continue
        try:
            do_review(d, m)
        except Exception as exc:                       # noqa: BLE001
            print(f"[评审] {m.get('id')} 失败，跳过：{type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        n += 1
    if n:
        commit("pipeline: 评审端推进")
    else:
        print("[评审] 没有待评的稿子")


def loop(rounds=2, batch=None):
    """单机闭环：一台机器内跑完「选题 → 撰稿 → 评审 → 修改/发布」。

    为什么需要它：原来写作在 being、评审在 god，一篇稿子要跨机走三趟，
    而且两台都受 instabox 的 30 分钟自动挂起约束（改不了）。只要有一台
    睡着，整条链路就停在半路——实测 god 曾因为这个落后 22 个提交、
    空转一整天。

    改成每台机器各自闭环：谁醒着谁就把一篇稿子从零推到发布，不依赖对端。
    两台各写各的、都往同一个仓库推，靠 engine 轮换天然错开选题。
    """
    batch = BATCH if batch is None else batch
    for i in range(1, rounds + 1):
        print(f"\n===== 第 {i}/{rounds} 轮 =====")
        # 先处理历史遗留：approved 的先发，drafted 的先评
        for d, m in pieces():
            try:
                if m["status"] == "approved":
                    do_publish(d, m)
                elif m["status"] == "drafted":
                    do_review(d, m)
            except Exception as exc:                   # noqa: BLE001
                print(f"[闭环] {m.get('id')} 跳过：{type(exc).__name__}: {exc}", file=sys.stderr)

        # 再新写一篇并就地评审
        try:
            d, m = do_topic()
            do_draft(d, m)
            m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            if m["status"] == "drafted":
                do_review(d, m)
                m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            # 评审不过就修一轮；修完再评一次，够了直接发
            n = 0
            while m["status"] == "reviewed" and n < MAX_REVISE:
                do_revise(d, m)
                m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
                if m["status"] == "drafted":
                    do_review(d, m)
                    m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
                n += 1
            if m["status"] == "approved":
                do_publish(d, m)
        except Exception as exc:                       # noqa: BLE001
            print(f"[闭环] 本轮失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        commit(f"pipeline: 单机闭环 第{i}轮")
    rebuild_site()


def status():
    for _, m in pieces():
        stars = "/".join(str(r.get("stars")) for r in m.get("reviews", []))
        print(f"{m['id']:28} {m['status']:10} v{m['version']} 评分[{stars}] {m['topic'][:24]}")


HEALTH = PIPE / "_health.json"


def write_health(ok, error=""):
    """写失败哨兵并返回连续失败次数。

    这个文件入库，所以「pipeline 是不是死了」可以直接从 git 历史回答，
    不必人工翻 drafts/pipeline/ 里有没有新目录。
    """
    import datetime as _dt
    prev = {}
    if HEALTH.exists():
        try:
            prev = json.loads(HEALTH.read_text(encoding="utf-8"))
        except Exception:                     # noqa: BLE001
            prev = {}
    n = 0 if ok else int(prev.get("consecutive_failures", 0)) + 1
    rec = {
        "last_run": _dt.datetime.now().isoformat(timespec="seconds"),
        "last_ok": _dt.datetime.now().isoformat(timespec="seconds") if ok
                   else prev.get("last_ok", ""),
        "consecutive_failures": n,
        "last_error": (error or "")[:500],
    }
    HEALTH.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    return n


def sync():
    """在**持锁状态下**同步远端。

    必须在锁内做：systemd 的 ExecStart 原本是 `git pull && pipeline.py loop`，
    pull 发生在拿锁之前，于是与 maint-build 的 pull 并发，撞出
    ref lock 冲突 / 未合并文件 / untracked 覆盖三类错误（2026-12-16 日志实测）。

    失败不阻塞本轮 —— 与原来 `|| echo ERRSYNC` 的语义一致；
    但会 abort 掉 rebase 中间态，否则下一个 job 看到的是坏 worktree。
    """
    r = W.git("pull", "--rebase", "--autostash", "origin", "master")
    if r.returncode != 0:
        print("[pipeline] ERRSYNC git pull 失败，本次用当前仓库状态继续："
              + (r.stderr or r.stdout or "")[-300:], file=sys.stderr)
        g = ROOT / ".git"
        if (g / "rebase-merge").exists() or (g / "rebase-apply").exists():
            W.git("rebase", "--abort")
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["step", "review", "evolve", "status", "topic", "loop"])
    ap.add_argument("--engine")
    ap.add_argument("--batch", type=int, default=None, help="同时在途稿数，默认 2")
    ap.add_argument("--rounds", type=int, default=2, help="loop 跑几轮，默认 2")
    ap.add_argument("--stale-hours", type=float, default=0, help="只评放了这么久还没人评的稿（评审机不在线时兜底）")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    # 改仓库的命令才需要锁；status 只读，不该被阻塞。
    _lock = None
    if a.cmd != "status":
        sys.path.insert(0, str(ROOT / "tools"))
        import lockfile as _lf  # noqa: PLC0415
        _lock = _lf.acquire(ROOT / "drafts" / ".repo.lock", label=f"pipeline:{a.cmd}")
        sync()
    _ok, _err = True, ""
    try:
        if a.cmd == "step":
            step(a.batch)
        elif a.cmd == "review":
            review_all(a.stale_hours)
        elif a.cmd == "loop":
            loop(a.rounds, a.batch)
        elif a.cmd == "evolve":
            evolve(a.engine, a.dry_run)
            if not a.dry_run:
                commit(f"evolve: {a.engine or '轮值引擎'}")
        elif a.cmd == "topic":
            print(pick_engine()) if a.dry_run else do_topic(a.engine)
        else:
            status()
    except Exception as exc:                   # noqa: BLE001
        _ok, _err = False, f"{type(exc).__name__}: {exc}"
        print(f"[pipeline] {a.cmd} 失败：{_err}", file=sys.stderr)
    finally:
        # 只读命令不写哨兵；其余都写，让失败在 git 历史里留痕
        if a.cmd != "status":
            n = write_health(_ok, _err)
            if not _ok:
                print(f"[pipeline] 连续失败 {n} 次", file=sys.stderr)
    return 0 if _ok else 1


if __name__ == "__main__":
    sys.exit(main())
