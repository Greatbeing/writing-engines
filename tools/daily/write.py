#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日自动写作（写作端）：随机挑引擎 → 自助选题 → 写作 → 质检 → 构建 → 推送。

跑在哪：Instabox 云机 being（见 tools/daily/README.md）。
模型：本机 magpie 网关（tools/daily/llm.sh），不需要外部 API key。

门禁（任一不过就打回重写，最多 3 稿；全不过则当天不发布）：
  1. 中文字数 850–2200
  2. 违禁词 0 命中
  3. ai-flavor-checker 分数低于该引擎的 pass_below
  4. 首行是 `# 标题`

用法：
  python3 tools/daily/write.py --dry-run      # 只选题、打印提示词
  python3 tools/daily/write.py --engine mao-writing
  python3 tools/daily/write.py                # 正式
"""
import argparse
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(os.environ.get("WRITING_HOME", Path(__file__).resolve().parents[2])).resolve()
# 提示词临时文件放在仓库外：它包含整份 SKILL.md，放在仓库内会被 lint 的“语料全文”规则误判
WORK = Path(tempfile.mkdtemp(prefix="writing-daily-"))
DAILY = ROOT / "drafts" / "daily"
STATE = DAILY / "state.json"
LOGDIR = DAILY / "logs"

BANNED = [
    "众所周知", "毋庸置疑", "综上所述", "总而言之", "由此可见", "值得注意的是",
    "赋能", "抓手", "闭环", "底层逻辑", "颗粒度", "范式", "彰显", "重塑", "对齐",
    "这就是生活", "我终于明白", "愿我们", "人间烟火最抚凡人心", "治愈",
    "绝绝子", "一口入魂", "yyds", "内卷的本质", "作为AI", "作为一个AI",
]


def sh(cmd, timeout=600, env=None):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          timeout=timeout, env=env, shell=isinstance(cmd, str))


def load_state():
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"runs": [], "reviews": []}


def save_state(st):
    DAILY.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def engines():
    d = ROOT / "engines"
    return sorted(p.name for p in d.iterdir() if p.is_dir() and p.name.endswith("-writing")) if d.is_dir() else []


def pass_below(engine):
    cfg = json.loads((ROOT / "tools" / "engine_profiles.json").read_text(encoding="utf-8"))
    prof = cfg["profiles"].get(engine) or cfg["profiles"]["generic"]
    return float(prof.get("pass_below", 30))


def pick_engine(st, force=None):
    if force:
        return force
    cutoff = (dt.date.today() - dt.timedelta(days=6)).isoformat()
    recent = {r["engine"] for r in st.get("runs", []) if r.get("date", "") >= cutoff}
    pool = [e for e in engines() if e not in recent] or engines()
    return random.choice(pool)


def skill_body(engine):
    text = (ROOT / "engines" / engine / "SKILL.md").read_text(encoding="utf-8")
    return re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S).strip()


def existing_titles(engine, st=None, days=30):
    titles = []
    for f in sorted((ROOT / "engines" / engine / "examples").glob("*.md")):
        t = f.read_text(encoding="utf-8")
        m = re.search(r"^#\s+(.+)$", t, re.M)
        titles.append(m.group(1).strip() if m else f.stem)
    if st:
        titles += [r["title"] for r in st.get("runs", [])][-days:]
    return titles[:40]


def recent_issues(st, limit=6):
    """把最近几次评审指出的问题汇总，避免同一个毛病反复犯。"""
    # 同一项指纹只留最新一次评审的说法：旧评审说“超量”、新评审说“没有”，
    # 两条一起喂进去会互相打架。
    latest = {}
    for rv in st.get("reviews", [])[-5:]:
        for it in rv.get("issues", []) or []:
            if not it:
                continue
            key = it.split("（")[0].strip() or it
            latest[key] = it          # 后出现的覆盖前面的
    out = list(latest.values())
    # 把“超标”类问题改写成区间目标：直接喂失败描述，模型会理解成“清零”，
    # 而指纹里写的是区间（≤3 意味着 1–3 处），归零同样不合格。
    res = []
    for x in out[:limit]:
        if "超" in x and "零" not in x:
            res.append(f"{x} —— 这次按指纹的区间取值：不要超，也不要归零")
        else:
            res.append(x)
    return res


def sys_prompt(engine, issues=None):
    avoid = ""
    if issues:
        avoid = ("\n\n近期评审反复指出的问题（这一次要对准，不是清零）：\n"
                 + "\n".join(f"- {x}" for x in issues) + "\n")
    return f"""你是一位严守写作引擎规范的中文作者。你只输出文章，不解释、不寒暄、不评论自己。{avoid}

下面是你要执行的引擎文档。**风格指纹**与**红线**两节是硬约束：

{skill_body(engine)}

## 一条硬规则：不要为了达标而清零

“风格指纹”里给的是**区间**，不是越少越好。例如“口语词 ≤3 处”意味着
**1 到 3 处**——写到 0 处同样不合格；“金句 ≤3 处”不是不许有金句；
“比喻 ≤2 个”不是不许打比方的意思，是别超。

逐条自检时，每一项都要落在指纹写的区间内：**没超，也要有。**

## 标点

中文引号一律用全角双引号 “ ”，**不要用「」『』**。
"""


def usr_prompt(engine, avoid, fb=""):
    av = "\n".join(f"- {t}" for t in avoid) if avoid else "（无）"
    return f"""用“{engine}”这个引擎写一篇中文文章。

1. 自选题目。避开这些已有题目及其近似：
{av}
2. 篇幅：正文 1000–1400 个汉字（少于 900 字直接不合格）。
3. 第一行必须是 `# 标题`，空一行后是正文，Markdown，段落之间空一行。
4. 结尾另起一行写 `> 综合创作。`
5. 不要出现：{"、".join(BANNED[:18])}。
6. 不要写成对某个具体真人的评价，也不要点名真实品牌、真实机构。
7. 直接开始写，不要写"好的""以下是"之类。

只输出文章。
{fb}
"""


def expand_prompt(engine, avoid, prev, chars):
    """字数不足时，让模型在上一稿基础上扩写；换题重写既贵又容易再犯同样的错。"""
    return f"""下面这篇用“{engine}”引擎写的稿子只有 {chars} 字，篇幅不够。

请在**保留原题目、原结构、原语气**的前提下扩写，把正文补到 1100–1400 个汉字：
- 加细节、加动作、加一句对白，不要加议论、不要加排比、不要加总结段。
- 不要另起一篇，不要换题目。

原稿：
---
{prev}
---

输出扩写后的完整文章，第一行仍是 `# 标题`，结尾保留 `> 综合创作。`。
"""


def call_llm(sysf, usrf, timeout=1500):
    """调用模型。超时不抛异常，返回空串让上层重试。

    超时值的来历：llm.sh 内部自己重试 3 次，每次读超时 600s + 连接 30s，
    最坏 ~1905s。原来这里写 900s，比内层上限还小，于是每次都在内层还没
    放弃时先把它杀掉，TimeoutExpired 一路把整条流水线打崩。
    现在外层给到 1500s（覆盖单次最长生成 + 余量），并且捕获超时：
    模型慢是常态，不该等于流程崩溃。
    """
    try:
        r = sh([str(ROOT / "tools" / "daily" / "llm.sh"), str(sysf), str(usrf)], timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"[llm] 超时（>{timeout}s），本轮放弃这次调用", file=sys.stderr)
        return ""
    if r.returncode != 0:
        print(f"[llm] 调用失败（{r.returncode}），本轮放弃这次调用：{(r.stderr or '').strip()[:200]}", file=sys.stderr)
        return ""
    return r.stdout.strip()


def check_score(engine, path):
    r = sh([sys.executable, "tools/ai-flavor-checker.py", str(path), "--engine", engine])
    m = re.search(r"合计 1 篇，均值 ([0-9.]+)", r.stdout)
    return float(m.group(1)) if m else None


def chars_of(text):
    return len(re.findall(r"[\u4e00-\u9fff]", re.sub(r"^>.*$", "", text, flags=re.M)))


def length_range(engine):
    """该引擎的篇幅区间。默认 850–2200；引擎可在 engine_profiles.json 里覆盖。

    为什么要按引擎：versailles 声明「朋友圈体 ≤200 字、段子体 ≤600 字、800 字以上会腻」，
    强制它写 1000–1400 字等于逼它注水 —— 实测该引擎发布率 0%，评审抱怨的
    「叙事太长、心理描写太满」正是注水的症状。契约冲突，不是模型能力问题。
    """
    try:
        prof = json.loads((ROOT / "tools/engine_profiles.json").read_text(encoding="utf-8"))
        rng = (prof.get("profiles") or {}).get(engine, {}).get("length")
        if isinstance(rng, (list, tuple)) and len(rng) == 2:
            return int(rng[0]), int(rng[1])
    except Exception:                         # noqa: BLE001
        pass
    return 850, 2200


def judge(text, engine):
    body = re.sub(r"^>.*$", "", text, flags=re.M)
    chars = len(re.findall(r"[\u4e00-\u9fff]", body))
    lo, hi = length_range(engine)
    bad = []
    if chars < lo:
        bad.append(f"字数 {chars} < {lo}")
    elif chars > hi:
        bad.append(f"字数 {chars} > {hi}")
    hit = [w for w in BANNED if w in body]
    if hit:
        bad.append("违禁词：" + "、".join(hit))
    if not text.lstrip().startswith("# "):
        bad.append("首行不是 `# 标题`")
    return bad


# 结尾「替读者总结/升华」的信号词。17 个引擎的评审反复点名同一件事：
# 「删掉解释性、感悟性、总结性的段落」「结尾落在实物和动作上，不要落到感受上」。
# 但 checker 只测词汇层（官方套话/抽象词/长句/排比），给这类文章 0.0 分。
# 结尾「替读者总结/升华」的信号。17 个引擎的评审反复点名同一件事：
# 「删掉解释性、感悟性、总结性的段落」「结尾落在实物和动作上，不要落到感受上」。
# 但 checker 只测词汇层（官方套话/长句/排比），给这类文章 0.0 分。
# ABSTRACT 与 tools/ai-flavor-checker.py 的同名表一致（抽象名词）。
ELEVATION = ["其实", "说到底", "归根结底", "换句话说", "这就是", "这大概", "也许这就是", "不得不承认", "原来", "所以我们", "因此我们", "生活总是", "时间会", "人总是", "我们都", "或许这就是"]
ABSTRACT = ["价值", "意义", "未来", "格局", "认知", "智慧", "本质", "真相", "层面", "维度", "系统", "力量", "精神", "灵魂", "境界", "高度", "情怀", "初心", "远方", "使命", "愿景", "担当", "责任", "人生", "生命", "时间", "记忆", "生活", "命运", "时代", "世界"]


def ending_elevation(text, tail=2):
    """检查结尾是否「飘起来」——替读者总结、升华、点破。

    返回 dict：
      signal   结尾出现的总结性信号词
      abstract 结尾出现的抽象名词
      concrete 结尾是否停在具体落点（对话或动作）
      risk     True = 疑似说教（有抽象/总结词，且没有具体落点）

    只作给评审的上下文，不做硬门禁 —— 避免误杀。
    """
    lines = [l.strip() for l in (text or "").strip().splitlines() if l.strip()]
    body = [l for l in lines if not l.startswith(("#", ">"))]
    if not body:
        return {"signal": [], "abstract": [], "concrete": False, "risk": False}
    tail_txt = "".join(body[-tail:])
    last = body[-1]
    sig = [w for w in ELEVATION if w in tail_txt]
    abst = [w for w in ABSTRACT if w in tail_txt]
    # 具体落点只看**最后一行**：评审要的是「结尾停在一个动作或一句话上」，
    # 倒数第二行有动作不算。上一版在两行里找任何动词，3 篇真实被拒稿全判「落地」，
    # 检测形同虚设。
    concrete = bool(re.search(r"[“「][^”」]{2,}[”」]", last)) or bool(re.search(
        r"(说|问|答|走|坐|放|拿|看|笑|哭|转身|低头|抬手|起身|推开|关上|递|接|夹|舀|切|洗|擦|点|熄|数)", last))
    risk = bool(sig or abst) and not concrete
    return {"signal": sig, "abstract": abst, "concrete": concrete, "risk": risk}


def slug(title, date):
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "-", title).strip("-")[:24]
    return f"{date}-{s}" if s else date


def git(*args):
    return sh(["git", *args], timeout=300)


def _abort_broken_rebase():
    """pull --rebase 冲突留下的中间态必须清掉，否则下一个 job 看到坏 worktree。"""
    g = ROOT / ".git"
    if (g / "rebase-merge").exists() or (g / "rebase-apply").exists():
        git("rebase", "--abort")


def push(times=5):
    for i in range(1, times + 1):
        p = git("pull", "--rebase", "--autostash", "origin", "master")
        if p.returncode != 0:
            print(f"  pull 第 {i} 次失败：{((p.stderr or p.stdout).strip()[-200:])}", file=sys.stderr)
            _abort_broken_rebase()
            time.sleep(8 * i)
            continue
        r = git("push", "origin", "HEAD:master")
        if r.returncode == 0:
            return True
        print(f"  push 第 {i} 次失败：{((r.stderr or r.stdout).strip()[-200:])}", file=sys.stderr)
        time.sleep(8 * i)
    return False


def prune_logs(days=45):
    """日志只留 45 天，避免长期跑把磁盘吃满（两台机器可用空间都不到 8G）。"""
    cut = time.time() - days * 86400
    for f in LOGDIR.glob("*") if LOGDIR.exists() else []:
        try:
            if f.is_file() and f.stat().st_mtime < cut:
                f.unlink()
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--engine", default="")
    ap.add_argument("--max-try", type=int, default=3)
    a = ap.parse_args()

    today = dt.date.today().isoformat()
    st = load_state()
    engine = pick_engine(st, a.engine or None)
    avoid = existing_titles(engine, st)
    limit = pass_below(engine)
    DAILY.mkdir(parents=True, exist_ok=True)
    LOGDIR.mkdir(parents=True, exist_ok=True)
    prune_logs()

    sysf, usrf = WORK / "sys.txt", WORK / "usr.txt"
    issues = recent_issues(st)
    sysf.write_text(sys_prompt(engine, issues), encoding="utf-8")
    usrf.write_text(usr_prompt(engine, avoid), encoding="utf-8")
    print(f"[daily] {today}｜引擎 {engine}（门槛 <{limit}）｜避开 {len(avoid)} 个旧题"
          f"｜评审通病 {len(issues)} 条")

    if a.dry_run:
        print(usrf.read_text(encoding="utf-8")[:800])
        return 0

    winner = None
    attempts = []  # 逐稿记录，供批改台展示“为什么被打回”
    for attempt in range(1, a.max_try + 1):
        try:
            text = call_llm(sysf, usrf)
        except RuntimeError as e:
            print(f"[daily] {e}", file=sys.stderr)
            return 2
        title_m = re.search(r"^#\s+(.+)$", text, re.M)
        title = title_m.group(1).strip() if title_m else "(无标题)"
        path = ROOT / "engines" / engine / "examples" / f"{slug(title, today)}.md"
        path.write_text(text + ("" if text.endswith("\n") else "\n"), encoding="utf-8")
        bad = judge(text, engine)
        score = check_score(engine, path)
        if score is None:
            # checker 崩溃或输出格式变了 → 拿不到分。绝不能当成「没超门槛」放行：
            # 原来的 `if score is not None` 会让 AI 腔门禁静默消失。
            bad.append("checker 未返回分数（崩溃或输出格式变化），按未通过处理")
        elif score >= limit:
            bad.append(f"checker {score} ≥ {limit}")
        print(f"[daily] 第 {attempt} 稿《{title}》 分={score} " + ("通过" if not bad else "打回：" + "；".join(bad)))
        attempts.append({"n": attempt, "title": title, "score": score,
                         "bad": bad, "passed": not bad, "text": text})
        if not bad:
            winner = (path, title, score)
            break
        if bad and all(b.startswith("字数") for b in bad):
            usrf.write_text(expand_prompt(engine, avoid, text, chars_of(text)), encoding="utf-8")
        else:
            usrf.write_text(usr_prompt(engine, avoid,
                                       f"\n上一稿被打回，原因：{'；'.join(bad)}。请重写并务必避免。"),
                            encoding="utf-8")

    # 清掉这一轮所有落选稿，只留最终稿
    for f in (ROOT / "engines" / engine / "examples").glob(f"{today}-*.md"):
        if not winner or f != winner[0]:
            f.unlink()
            print(f"  清理 {f.name}")

    if not winner:
        print("[daily] 三稿均未过质检，今天不发布。", file=sys.stderr)
        return 3

    path, title, score = winner
    proc_dir = DAILY / "process"
    proc_dir.mkdir(parents=True, exist_ok=True)
    (proc_dir / f"{today}.json").write_text(json.dumps(
        {"date": today, "engine": engine, "attempts": attempts}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    r = sh([sys.executable, "tools/build_articles.py"], timeout=600)
    if r.returncode != 0:
        print("[daily] 站点构建失败，未推送：\n" + (r.stderr or "")[-600:], file=sys.stderr)
        return 4

    # 与 build_articles 同样口径：任何一步失败都不推送。
    # seal_seo / build_sitemap 必须跑在最后，否则批改台与首页的 canonical 会被抹掉
    # （2026-12-15 实测：漏跑时全站 175 个页面失去 SEO 块）。
    for gen in ("tools/build_daily.py", "tools/build_site.py",
                "tools/seal_seo.py", "tools/build_sitemap.py"):
        g = sh([sys.executable, gen], timeout=600)
        if g.returncode != 0:
            print(f"[daily] {gen} 失败，未推送：\n" + (g.stderr or "")[-600:], file=sys.stderr)
            return 4
    # 同一天重跑时替换旧记录，不要把同一天堆成多篇
    st["runs"] = [r for r in st.get("runs", []) if r.get("date") != today]
    st["runs"].append({
        "date": today, "engine": engine, "title": title, "score": score,
        "file": path.relative_to(ROOT).as_posix(), "by": "being",
    })
    # 只跑当天一篇时，把本次生成的两份提示词也留在日志里便于复盘
    (LOGDIR / f"{today}-{engine}.log").write_text(
        f"engine: {engine}\ntitle: {title}\nscore: {score}\n\n" + usrf.read_text(encoding="utf-8"),
        encoding="utf-8")
    save_state(st)

    git("add", "-A", "docs", "drafts", "engines")
    cm = git("commit", "-m", f"daily({engine}): {title}")
    if cm.returncode != 0 and "nothing to commit" not in (cm.stdout + cm.stderr):
        print("[daily] commit 失败：" + (cm.stderr or "")[-400:], file=sys.stderr)
        return 5
    if not push():
        print("[daily] 推送失败", file=sys.stderr)
        return 6
    print(f"[daily] 已发布《{title}》 分={score} → {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())