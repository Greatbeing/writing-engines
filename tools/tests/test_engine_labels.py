#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""锁住引擎中文显示名。

三条不变量：
  1. ENGINE_CN 与 engines/*-writing 一一对应，中文名非空、不含拉丁字母；
  2. 同一个中文名不能同时指向两个引擎（跨页面串台）；
  3. 每个引擎在批改台（ENGINE_CN）与文章页（build_articles.ENGINES）都用同一个基名；
  4. 引擎页模板 tools/templates/engines.html 的卡片名也一致
     （该页每次重建都从模板生成，改产物会被覆盖——这条专门防这个）。

历史事故：
  · zhexuan-writing（浙江宣传体）被写成「哲选体」；
  · 同时 zhexuan 在文章页叫「官方体」、guanfang 在批改台也叫「官方体」——
    同一个名字指向两个引擎，读者无从分辨；评测页还把 zhexuan 的 45% 标成「官方体」。
  · versailles / acheng 漏条目，批改台直接显示英文 id。

全部用 ast 静态解析，不 import 构建脚本（它们依赖 markdown，CI 刻意零第三方依赖）。
"""
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
RE_LATIN = re.compile(r"[A-Za-z]")
# 允许的文章页写法与 ENGINE_CN 写法的差异后缀（文体 vs 风格）
SUFFIXES = ("体", "文")


def ast_dict(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == name:
                    return ast.literal_eval(node.value)
    raise SystemExit(f"✗ 在 {path.name} 里找不到 {name}")


def base_name(s):
    """去掉括注与结尾的「体／文」，用于跨页面比对基名。"""
    s = (s or "").split("（")[0].strip()
    for suf in SUFFIXES:
        if s.endswith(suf) and len(s) > len(suf):
            s = s[: -len(suf)]
            break
    return s


def main():
    engines = sorted(p.name for p in (ROOT / "engines").iterdir()
                     if p.is_dir() and p.name.endswith("-writing"))
    cn = ast_dict(TOOLS / "build_daily.py", "ENGINE_CN")
    arts = ast_dict(TOOLS / "build_articles.py", "ENGINES")
    prof = json.loads((TOOLS / "engine_profiles.json").read_text(encoding="utf-8"))["profiles"]

    bad = []

    # 1. 一一对应
    for e in engines:
        if e not in cn:
            bad.append(f"漏了中文名：{e}（批改台会显示英文 id）")
            continue
        lab = (cn[e] or "").strip()
        if not lab:
            bad.append(f"中文名为空：{e}")
        elif RE_LATIN.search(lab):
            bad.append(f"中文名里含拉丁字母：{e} → {lab}")
    for k in sorted(cn):
        if k not in engines:
            bad.append(f"多余条目（引擎目录不存在）：{k} → {cn[k]}")

    # 2. 同一中文名不得指向两个引擎
    owner = {}
    for e in engines:
        for surface, name in (("批改台", cn.get(e)), ("文章页", (arts.get(e) or (None, None))[1])):
            if not name:
                continue
            owner.setdefault(name.strip(), set()).add((e, surface))
    for name, who in owner.items():
        ids = {e for e, _ in who}
        if len(ids) > 1:
            detail = "、".join(f"{e}({s})" for e, s in sorted(who))
            bad.append(f"同一名称「{name}」指向多个引擎：{detail}")

    # 3. 同一引擎的基名在批改台与文章页应一致
    for e in engines:
        a = (arts.get(e) or (None, None))[1]
        if not a or not cn.get(e):
            continue
        if base_name(a) != base_name(cn[e]):
            bad.append(f"跨页面名称不一致：{e} 批改台「{cn[e]}」 vs 文章页「{a}」")

    # 4. 引擎页模板：<h4>名称</h4> 紧跟 <div class="slug">引擎</div>
    tpl = TOOLS / "templates" / "engines.html"
    if tpl.exists():
        html = tpl.read_text(encoding="utf-8")
        pairs = re.findall(r"<h4>([^<]+)</h4>\s*<div class=\"slug\">([^<]+)</div>", html)
        for name, eng in pairs:
            eng = eng.strip()
            if eng not in cn:
                bad.append(f"模板里的引擎不在 ENGINE_CN：{eng}")
            elif name.strip() != cn[eng]:
                bad.append(f"模板卡片名不一致：{eng} 模板「{name.strip()}」 vs ENGINE_CN「{cn[eng]}」")

    if bad:
        for b in bad:
            print("✗", b)
        print(f"\n{len(bad)} 个问题")
        return 1
    print(f"✓ {len(engines)} 个引擎：中文名齐全、跨页面一致、无重名")
    return 0


# 中文 Windows 控制台是 GBK，直接打印 ✓/✗ 会 UnicodeEncodeError（测试其实是通过的）。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:                          # noqa: BLE001
    pass


if __name__ == "__main__":
    sys.exit(main())
