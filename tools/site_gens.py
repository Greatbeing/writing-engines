#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""站点生成器的唯一清单 + 执行入口。

2026-12-18：四处各自维护一份生成器清单，其中 pipeline.py 只跑 5 个
（build_articles / build_daily / build_site / seal_seo / build_sitemap），
漏了 build_en_site 等 7 个。结果 being 的 pipeline 提交 docs 后，
CI 全量重建出的 docs/en/articles/index.html 与 docs/en/eval/index.html
跟提交差 2 行（「Running · 16 days」→「17 days」之类），
被「站点重建确定性」门禁判为「提交了过期产物」，CI 连续 9 次红。

现在只有这一份清单。加生成器只改这里。
顺序有依赖，别乱动：
  build_atoms → build_mirror（mirror 读 atoms 的产物）
  build_articles → build_en_site
  seal_seo / build_sitemap 必须最后（它们按 docs/ 实际页面回填 canonical / sitemap）
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SITE_GENS = (
    "tools/build_articles.py",
    "tools/build_compare.py",
    "tools/build_daily.py",
    "tools/build_lecture.py",
    "tools/build_atoms.py",
    "tools/build_cangjie.py",
    "tools/build_pilot_report.py",
    "tools/build_mirror.py",
    "tools/build_site.py",
    "tools/build_en_site.py",
    "tools/seal_seo.py",
    "tools/build_sitemap.py",
)


def run(timeout=600, python=None, quiet=False):
    """按顺序跑全部生成器。返回 (ok, log)。单个失败不中断，全部跑完再报。"""
    py = python or sys.executable
    ok = True
    log = []
    for gen in SITE_GENS:
        r = subprocess.run([py, str(ROOT / gen)], cwd=str(ROOT),
                           capture_output=True, text=True, timeout=timeout)
        good = r.returncode == 0
        ok = ok and good
        if not quiet:
            print(f"→ {gen} {'ok' if good else 'FAIL'}")
        if not good:
            log.append(f"{gen}: {(r.stderr or r.stdout or '')[-400:]}")
    return ok, log


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                              # noqa: BLE001
        pass
    ok, log = run()
    for line in log:
        print(line, file=sys.stderr)
    sys.exit(0 if ok else 1)
