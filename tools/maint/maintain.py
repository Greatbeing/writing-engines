#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""项目维护：体检、构建一致性、周报。

两种角色，两台机器各跑自己的：
  being  --mode build   每天：重建站点，产物与源不一致才提交；顺带轻体检
  god    --mode audit   每天：只读体检（不改仓库），把问题记进报告
  god    --mode weekly  每周：汇总一周的发布/评审/体检，出周报

原则
----
1. **只读的活不提交。** audit 模式一律不动仓库，报告写进 drafts/maint/。
2. **确定性的活才自动修。** build 模式只做“重跑生成器、产物过期就重提交”这一件事，
   因为它的结果完全由源文件决定，人不需要判断。
3. **失败不掩盖。** 任一检查失败都会进报告并让退出码非 0，但不中断、不回滚。

用法：
    python3 tools/maint/maintain.py --mode build
    python3 tools/maint/maintain.py --mode audit
    python3 tools/maint/maintain.py --mode weekly
    python3 tools/maint/maintain.py --mode audit --no-push   # 只跑不提交
"""
import argparse
import datetime as dt
import json
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("WRITING_HOME", Path(__file__).resolve().parents[2])).resolve()
MAINT = ROOT / "drafts" / "maint"
LOGDIR = ROOT / "drafts" / "daily" / "logs"


def sh(cmd, timeout=900):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          timeout=timeout, shell=isinstance(cmd, str))


def today():
    return dt.date.today().isoformat()


def _abort_broken_rebase():
    """pull --rebase 冲突会留下 rebase 中间态（detached HEAD / 未合并路径）。
    不 abort 的话，下一个 job 会看到坏 worktree —— 2026-12-08 就这样停摆过。"""
    g = ROOT / ".git"
    if (g / "rebase-merge").exists() or (g / "rebase-apply").exists():
        sh(["git", "rebase", "--abort"])


def push(times=5):
    for i in range(1, times + 1):
        p = sh(["git", "pull", "--rebase", "--autostash", "origin", "master"])
        if p.returncode != 0:
            _abort_broken_rebase()
            time.sleep(8 * i)
            continue
        r = sh(["git", "push", "origin", "HEAD:master"])
        if r.returncode == 0:
            return True
        time.sleep(8 * i)
    return False


def commit(msg, paths=("docs", "drafts")):
    """提交指定路径。绝不 `git add -A`：audit/weekly 只该提交自己的报告，
    否则会把别人尚未提交的改动卷进提交（2026-12-15 实测发生过）。"""
    sh(["git", "add", "-A", *paths])
    c = sh(["git", "commit", "-m", msg])
    return c.returncode == 0 and "nothing to commit" not in (c.stdout + c.stderr)


# ---------------------------------------------------------------- 检查项
def check_lint():
    r = sh([sys.executable, "tools/lint_skill.py", "--all"])
    tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
    return r.returncode == 0, tail[0]


def check_prompts():
    r = sh([sys.executable, "tools/run_prompts.py", "--all"])
    m = re.search(r"失败断言 (\d+) 条", r.stdout or "")
    n = int(m.group(1)) if m else -1
    return n == 0, f"失败断言 {n} 条"


def check_checker():
    r = sh([sys.executable, "tools/tests/test_checker.py"])
    return r.returncode == 0, (r.stdout or "").strip().splitlines()[-1:] and \
        (r.stdout or "").strip().splitlines()[-1] or ""


def check_quotes():
    r = sh([sys.executable, "tools/check_quotes.py"])
    m = re.search(r"疑似自造 (\d+)", r.stdout or "")
    n = int(m.group(1)) if m else -1
    return n == 0, f"疑似自造 {n} 处"


def check_links():
    """docs/ 下所有本地链接与资源是否都能落到文件。

    扫 href 与 src，目录按 index.html 解析。原来只认 href="*.html"，
    漏掉图片/样式/脚本和目录型链接，读不了的文件还会静默 continue。
    """
    from urllib.parse import unquote, urlsplit

    bad = []
    base = ROOT / "docs"
    for p in sorted(base.glob("**/*.html")):
        try:
            t = p.read_text(encoding="utf-8")
        except OSError as exc:
            bad.append(f"{p.relative_to(base)} → 读取失败 {exc}")
            continue
        # 只扫渲染出来的 HTML：<script> 里的 JS 模板串（href="../atoms/'+id+'.html"）
        # 不是真链接，扫进去就是假阳性
        vis = re.sub(r"(?s)<script.*?</script>|<style.*?</style>|<!--.*?-->", "", t)
        for raw in re.findall(r'(?:href|src)="([^"]+)"', vis):
            if not raw or raw.startswith(("#", "mailto:", "data:", "javascript:", "tel:")):
                continue
            sp = urlsplit(raw)
            if sp.scheme or raw.startswith("//"):
                continue
            path = unquote(sp.path)
            if not path:
                continue                      # 纯锚点
            target = (p.parent / path).resolve()
            if target.is_dir():
                if not (target / "index.html").exists():
                    bad.append(f"{p.relative_to(base)} → {raw}（目录缺 index.html）")
            elif not target.exists():
                bad.append(f"{p.relative_to(base)} → {raw}")
    return not bad, f"断裂 {len(bad)} 处" + ("；" + "；".join(bad[:3]) if bad else "")


def check_pending():
    """统计引文未经逐字核对的引擎。

    这是**已知限制**，不是失败：需要人工对书核对，代码修不了。所以按
    check_en_site 处理缺译的方式上报 —— ok=True + ⚠️ 警告，计数精确，
    但不会让体检永远挂着"有问题"（永久红灯会让人开始忽略体检）。
    """
    n_unverified = 0
    files = []
    # 同义写法都要算：「未逐字核对」「未经…逐字核对」「待核」。
    # 只匹配字面串会漏掉换过措辞的声明（实测漏掉 4 个引擎）。
    _unverified = re.compile(r"未逐字核对|待核|未经[^。\n]{0,12}逐字核对")
    for f in (ROOT).glob("engines/*-writing/references/sources.md"):
        t = f.read_text(encoding="utf-8")
        if _unverified.search(t):
            n_unverified += 1
            files.append(f.parent.parent.name)
    if not n_unverified:
        return True, "全部引擎的引文都已逐字核对"
    return True, (f"⚠️ {n_unverified} 个引擎的引文未经逐字核对（需人工对书，"
                  f"见各自 references/sources.md）：" + "、".join(files[:6]))


def check_examples():
    """每个引擎至少 1 篇 examples；新引擎常漏。"""
    missing = []
    # 引擎在 engines/ 下，不在仓库根。原来的 ROOT.iterdir() 让这项检查恒通过
    # （实测：仓库根下 *-writing 目录数为 0）。
    for d in sorted(p for p in (ROOT / "engines").iterdir()
                    if p.is_dir() and p.name.endswith("-writing")):
        if not list((d / "examples").glob("*.md")):
            missing.append(d.name)
    return not missing, ("缺 examples：" + "、".join(missing)) if missing else "全部有示例"


def check_en_site():
    """英文站：docs/en 是否已生成；在临时目录重建一次拿缺译数（不碰 docs/en）。"""
    d = ROOT / "docs" / "en"
    if not (d / "index.html").exists():
        return False, "docs/en 未生成（生成器列表应含 tools/build_en_site.py）"
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import en_site as es
        r = es.en_site(dry_run=True)
        if not r["ok"]:
            return False, "；".join(r["log"])[-300:]
        n = len(list(d.rglob("*.html")))
        total = sum(r["missing"].values())
        prefix = "⚠️ 警告：" if total > 0 else ""
        return True, f"{prefix}{n} 页；{es.missing_detail(r['missing'])}"
    except Exception as exc:                          # noqa: BLE001
        return False, f"检查出错：{type(exc).__name__}: {exc}"


def check_pipeline_health():
    """pipeline 是否还在出活——读 drafts/pipeline/_health.json。

    原来的 9 项体检没有一项看 pipeline 活性；周报读的是 2026-12-06 起就不再
    更新的 state.json，所以每周固定误报「发布文章 0 篇」而体检全绿。
    """
    import json as _json
    hp = ROOT / "drafts/pipeline/_health.json"
    if not hp.exists():
        return False, "没有 _health.json（pipeline 从未跑过，或版本过旧）"
    try:
        h = _json.loads(hp.read_text(encoding="utf-8"))
    except Exception as exc:                  # noqa: BLE001
        return False, f"_health.json 读不了：{exc}"
    n = int(h.get("consecutive_failures", 0))
    last_ok = h.get("last_ok") or "从未"
    if n >= 3:
        return False, (f"连续失败 {n} 次；上次成功 {last_ok}；"
                       f"最近错误：{(h.get('last_error') or '')[:160]}")
    if n > 0:
        return True, f"⚠️ 最近失败 {n} 次（未达 3 次阈值）；上次成功 {last_ok}"
    return True, f"上次成功 {last_ok}"


def check_live():
    """线上真实 URL 是否可达（audit_live --quick）。

    check_links 只验本地 docs/ 内部的链接是否落得到文件，验不了
    "GitHub Pages 真的把它发出去了"：404、重定向、base 路径错、缓存旧版
    都只能在真实 URL 上看到。--quick 只查关键页，几秒完成。
    """
    r = sh([sys.executable, "tools/audit_live.py", "--quick"])
    tail = [l for l in (r.stdout or "").strip().splitlines() if l.strip()][-1:]
    return r.returncode == 0, (tail[0] if tail else f"退出码 {r.returncode}")[:200]


CHECKS = [
    ("引擎契约 lint", check_lint),
    ("引擎断言", check_prompts),
    ("checker 回归", check_checker),
    ("引语核对", check_quotes),
    ("站点链接", check_links),
    ("示例齐全", check_examples),
    ("语料待核", check_pending),
    ("英文站", check_en_site),
    ("线上可达", check_live),
    ("pipeline 活性", check_pipeline_health),
]


# ---------------------------------------------------------------- build 模式
def mode_build():
    """重建站点（含英文站 docs/en/）并推送。英文站已是同仓库的一部分，无需单独推送。"""
    return mode_build_zh()


def mode_build_zh():
    """重建站点（含英文站 docs/en/）；产物与源不一致才提交。这是唯一允许自动改仓库的模式。

    重建前必须确认工作区干净：loop 与 maint-build 可能并发，
    build_daily 读到半成品稿件目录会漏收（2026-12-10 实测：
    04:52 的重建没生成当日页，06:54 的 loop 才补上）。
    """
    # 先同步远端：god 也在推稿子，being 本地可能落后
    sh(["git", "pull", "-q", "--rebase", "--autostash", "origin", "master"])
    dirty_src = sh(["git", "status", "--porcelain", "drafts", "engines"]).stdout.strip()
    # drafts/daily/reviews/ 是 build_daily 的生成物，不是"源改动"。
    # 不排除它的话，任何一轮失败留下的残留都会让后续每轮重建被永久跳过。
    dirty_src = "\n".join(
        l for l in dirty_src.splitlines() if "drafts/daily/reviews/" not in l).strip()
    if dirty_src:
        n = len(dirty_src.splitlines())
        return False, [f"工作区有 {n} 处未提交的源改动，跳过重建（等 loop 跑完再试）"], ""
    log = []
    ok = True
    for gen in ("tools/build_articles.py", "tools/build_compare.py",
                "tools/build_daily.py", "tools/build_lecture.py",
                "tools/build_atoms.py", "tools/build_cangjie.py",
                "tools/build_pilot_report.py", "tools/build_mirror.py",
                "tools/build_site.py", "tools/build_en_site.py",
                "tools/seal_seo.py", "tools/build_sitemap.py"):
        r = sh([sys.executable, gen])
        log.append(f"- `{gen}` → {'ok' if r.returncode == 0 else 'FAIL'}"
                   + ("" if r.returncode == 0 else f"：{(r.stderr or '')[-200:]}"))
        ok &= r.returncode == 0
    if not ok:
        return False, log + ["构建失败，未提交"], ""

    dirty = sh(["git", "status", "--porcelain", "docs"]).stdout.strip()
    if not dirty:
        return True, log + ["站点产物已是最新，无需提交"], ""

    # 产物有变化：先跑一遍体检，全过才提交（避免把坏产物推上线）
    results = run_checks()
    bad = [f"{n}：{d}" for n, o, d in results if not o]
    if bad:
        return False, log + ["产物有变化但体检未过，未提交"] + bad, ""

    n = len(dirty.splitlines())
    if commit(f"chore(site): 重建站点产物（{n} 个文件有变化）"):
        pushed = push()
        log.append(f"- 已提交 {n} 个产物文件，推送{'成功' if pushed else '失败'}")
        return pushed, log, ""
    return False, log + ["提交失败"], ""


# ---------------------------------------------------------------- audit 模式
def run_checks():
    out = []
    for name, fn in CHECKS:
        try:
            ok, detail = fn()
        except Exception as exc:                      # noqa: BLE001
            ok, detail = False, f"检查自身出错：{type(exc).__name__}: {exc}"
        out.append((name, ok, detail))
    return out


def mode_audit(no_push=False):
    results = run_checks()
    bad = [x for x in results if not x[1]]
    lines = [f"# 体检 · {today()}", "",
             f"- 结论：**{'通过' if not bad else f'{len(bad)} 项有问题'}**",
             f"- 机器：{platform.node()}", ""]
    lines += ["| 检查项 | 结果 | 详情 |", "|---|---|---|"]
    for name, ok, detail in results:
        lines.append(f"| {name} | {'✅' if ok else '❌'} | {detail or ''} |")
    # 未核对清单单独列：它不是错误，是需要人工处理的技术债
    unv = [x for x in results if x[0] == "引语核对"]
    if unv and not unv[0][1]:
        lines += ["", "> 未核对是技术债不是 bug：语料原文不入库，核对要人工对书。", ""]
    lines += ["", "## 本周待办提示", ""]
    runs, reviews = load_state()
    needs = [r for r in reviews if r.get("verdict") == "needs_fix"]
    if needs:
        lines.append(f"- 评审不合格待处理：{len(needs)} 篇（最近：{needs[-1].get('title','')}）")
    else:
        lines.append("- 无待处理的评审不合格项")
    # 「语料待核」已由 CHECKS 里的 check_pending 实际统计并出现在上表，这里不再写静态提示。

    MAINT.mkdir(parents=True, exist_ok=True)
    path = MAINT / f"health-{today()}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:6]))
    print(f"[maint] 报告 → {path.relative_to(ROOT)}")

    if not no_push:
        if commit(f"chore(maint): 每日体检 {today()}（{len(bad)} 项待处理）",
                  paths=("drafts/maint",)):
            push()
    return not bad, [], ""


# ---------------------------------------------------------------- weekly 模式
def load_state():
    p = ROOT / "drafts" / "daily" / "state.json"
    if not p.exists():
        return [], []
    d = json.loads(p.read_text(encoding="utf-8"))
    # 同一天重跑会有多条记录，只保留最后一次
    def dedup(items):
        by = {}
        for it in items:
            by[it.get("date")] = it
        return [by[k] for k in sorted(by)]
    return dedup(d.get("runs", [])), dedup(d.get("reviews", []))


def mode_weekly(no_push=False):
    runs, reviews = load_state()
    week_ago = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    r7 = [r for r in runs if r.get("date", "") >= week_ago]
    v7 = [v for v in reviews if v.get("date", "") >= week_ago]
    stars = [v.get("stars") for v in v7 if isinstance(v.get("stars"), int)]
    avg = round(sum(stars) / len(stars), 2) if stars else None

    gitlog = sh(["git", "log", "--since=7 days ago", "--oneline"]).stdout.strip().splitlines()

    lines = [f"# 周报 · {dt.date.today().isocalendar()[0]}-W{dt.date.today().isocalendar()[1]:02d}", "",
             f"周期：{week_ago} 起七天", "",
             "## 产出", "",
             f"- 发布文章 **{len(r7)}** 篇",
             f"- 收到评审 **{len(v7)}** 篇"
             + (f"，平均 **{avg}/5**" if avg is not None else ""),
             f"- 仓库提交 **{len(gitlog)}** 次", ""]
    if r7:
        lines += ["| 日期 | 引擎 | 机检 | 评审 | 标题 |", "|---|---|---|---|---|"]
        rv = {v["date"]: v for v in v7}
        for r in r7:
            v = rv.get(r["date"], {})
            lines.append(f"| {r['date']} | {r['engine']} | {r.get('score','-')} | "
                         f"{v.get('stars','-')}/5 | {r.get('title','')[:24]} |")
    # 通病汇总
    iss = []
    for v in v7:
        for x in v.get("issues", []) or []:
            k = x.split("（")[0].strip()
            if k and k not in iss:
                iss.append(k)
    lines += ["", "## 这周反复出现的问题", ""]
    lines += [f"- {x}" for x in iss[:8]] or ["- 无"]

    lines += ["", "## 下周建议", ""]
    if avg is not None and avg < 3.5:
        lines.append("- 评审均分偏低：先别加引擎，回到出问题的引擎修“风格指纹”的写法和提示词。")
    if len(r7) < 5:
        lines.append("- 发布天数不足：检查定时器是否被重启打断（`bash tools/daily/status.sh`）。")
    if not iss:
        lines.append("- 本周无重复问题，可以尝试提高篇幅要求或增加一次跨引擎对照。")

    MAINT.mkdir(parents=True, exist_ok=True)
    path = MAINT / f"weekly-{dt.date.today().isoformat()}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:10]))
    print(f"[maint] 周报 → {path.relative_to(ROOT)}")

    if not no_push:
        if commit(f"chore(maint): 周报 {today()}", paths=("drafts/maint",)):
            push()
    return True, [], ""


def prune_logs(days=45):
    cut = time.time() - days * 86400
    for d in (LOGDIR, MAINT):
        if not d.exists():
            continue
        for f in d.glob("*"):
            try:
                if f.is_file() and f.stat().st_mtime < cut:
                    f.unlink()
            except OSError:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["build", "audit", "weekly"], required=True)
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()
    # 与 pipeline 互斥：两边都改同一个 worktree。
    sys.path.insert(0, str(ROOT / "tools"))
    import lockfile as _lf  # noqa: PLC0415
    _lock = _lf.acquire(ROOT / "drafts" / ".repo.lock", label=f"maintain:{a.mode}")
    prune_logs()
    if a.mode == "build":
        ok, log, _ = mode_build()
    elif a.mode == "audit":
        ok, log, _ = mode_audit(a.no_push)
    else:
        ok, log, _ = mode_weekly(a.no_push)
    for line in log:
        print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())