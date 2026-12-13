#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""英文站构建与缺译统计（已并入中文站 docs/en/，不再单独 clone/push 仓库）。

构建本身由 maintain.py 的生成器列表调用 tools/build_en_site.py 完成；
本模块负责跑一次构建并解析「缺译」数，供体检报告使用。

    python3 tools/maint/en_site.py            # 构建到 docs/en
    python3 tools/maint/en_site.py --dry-run  # 构建到临时目录，不碰 docs/en
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(os.environ.get("WRITING_HOME", Path(__file__).resolve().parents[2])).resolve()
OUT = ROOT / "docs" / "en"
BUILDER = ROOT / "tools" / "build_en_site.py"


def run(cmd, cwd, timeout=900):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def parse_missing(out):
    """build_en_site.py 输出里的『built en <类>: ... missing translations: N』→ {类: N}。"""
    miss = {}
    for kind, n in re.findall(r"built en ([\w-]+):[^\n]*?missing translations:\s*(\d+)", out or ""):
        miss[kind] = int(n)
    return miss


def en_site(dry_run=False, workdir=None):
    """构建英文站，返回 dict(ok, pages, missing, log)。不抛异常。"""
    res = {"ok": False, "pages": 0, "missing": {}, "log": []}
    log = res["log"]
    try:
        if dry_run:
            with tempfile.TemporaryDirectory(prefix="caifeng-en-") as tmp:
                dest = Path(tmp) / "en"
                b = run([sys.executable, str(BUILDER), "--out", str(dest)], ROOT)
                res["missing"] = parse_missing(b.stdout)
                if b.returncode != 0:
                    log.append(f"en site: 构建失败：{(b.stderr or '')[-300:]}")
                    return res
                res["pages"] = len(list(dest.rglob("*.html")))
                res["ok"] = True
                log.append(f"en site: dry-run 构建 {res['pages']} 页（未写入 docs/en）")
                return res

        dest = Path(workdir).resolve() if workdir else OUT
        b = run([sys.executable, str(BUILDER), "--out", str(dest)], ROOT)
        res["missing"] = parse_missing(b.stdout)
        if b.returncode != 0:
            log.append(f"en site: 构建失败：{(b.stderr or '')[-300:]}")
            return res
        res["pages"] = len(list(dest.rglob("*.html")))
        res["ok"] = True
        log.append(f"en site: 已生成 {res['pages']} 页 → {dest}")
        return res
    except Exception as exc:  # noqa: BLE001 —— 失败不让整个维护挂掉
        log.append(f"en site: 出错：{type(exc).__name__}: {exc}")
        return res


def missing_detail(missing):
    if not missing:
        return "未解析到缺译数"
    return "缺译 " + "、".join(f"{k} {v}" for k, v in missing.items())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dir")
    a = ap.parse_args()
    r = en_site(a.dry_run, a.dir)
    for line in r["log"]:
        print(line)
    print(f"en site: {missing_detail(r['missing'])}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
