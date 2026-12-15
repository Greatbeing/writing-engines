#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""锁住批改台引擎中文显示名：ENGINE_CN 与 engines/*-writing 必须一一对应。

历史事故：zhexuan-writing（浙江宣传体）被写成「哲选体」；
versailles-writing / acheng-writing 漏了条目，批改台直接显示英文 id。
这些错误都不会让任何测试失败，只会安静地上线，所以需要这一条。

用 ast 静态读取 ENGINE_CN，不 import build_daily——那个模块依赖 markdown，
而 CI 刻意保持零第三方依赖。
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "tools" / "build_daily.py"
RE_LATIN = re.compile(r"[A-Za-z]")


def load_engine_cn():
    tree = ast.parse(SRC.read_text(encoding="utf-8"), filename=str(SRC))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "ENGINE_CN":
                    return ast.literal_eval(node.value)
    raise SystemExit("✗ 在 tools/build_daily.py 里找不到 ENGINE_CN")


def main():
    engines = sorted(p.name for p in (ROOT / "engines").iterdir()
                     if p.is_dir() and p.name.endswith("-writing"))
    cn = load_engine_cn()
    bad = []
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
    if bad:
        for b in bad:
            print("✗", b)
        print(f"\n{len(bad)} 个问题")
        return 1
    print(f"✓ {len(engines)} 个引擎的中文显示名齐全、无多余条目")
    return 0


if __name__ == "__main__":
    sys.exit(main())
