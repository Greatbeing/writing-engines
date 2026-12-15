#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""锁住批改台引擎中文显示名：ENGINE_CN 与 engines/*-writing 必须一一对应。

历史事故：zhexuan-writing（浙江宣传体）被写成「哲选体」；
versailles-writing / acheng-writing 漏了条目，批改台直接显示英文 id。
这些错误都不会让任何测试失败，只会安静地上线，所以需要这一条。
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_daily as bd  # noqa: E402

RE_LATIN = re.compile(r"[A-Za-z]")


def main():
    engines = sorted(p.name for p in (ROOT / "engines").iterdir()
                     if p.is_dir() and p.name.endswith("-writing"))
    cn = dict(bd.ENGINE_CN)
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
