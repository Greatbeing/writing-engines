#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一致性测试：浏览器端 JS 移植 vs 原 Python diagnose.py。

体检页的全部判断都来自 tools/diagnose.py。移植一旦漂了，网页就会给出
和命令行不一样的结论——这比不移植更糟。所以这里逐字段比对：

  chars / sentences / avg_len / family_total
  found（族、强度、证据、依据）
  missing（缺口排序）
  generic 的 checker 分

用法：
    python tools/test_mirror_parity.py            # 跑默认样本
    python tools/test_mirror_parity.py a.md b.md  # 跑指定文件
退出码：0 = 全部一致；1 = 有差异。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import build_mirror  # noqa: E402
import diagnose as dg  # noqa: E402


def default_samples(limit=24):
    """挑有代表性的稿子：各家引擎的范文 + 每日流水线的稿 + 讲义。"""
    files = []
    for p in sorted((ROOT / "engines").glob("*-writing/examples/*.md")):
        files.append(p)
    for p in sorted((ROOT / "drafts").glob("daily/*/draft-v*.md")):
        files.append(p)
    for p in sorted((ROOT / "drafts").glob("pipeline/*/draft-v*.md")):
        files.append(p)
    if not files:
        return []
    step = max(1, len(files) // limit)
    return files[::step][:limit]


def python_side(files):
    out = {}
    for f in files:
        r = dg.diagnose(Path(f))
        if r is None:
            out[str(f)] = None
            continue
        out[str(f)] = {
            "chars": r["chars"],
            "sentences": r["sentences"],
            "avg_len": r["avg_len"],
            "family_total": r["family_total"],
            "found": r["found"],
            "missing": r["missing"],
            "generic": r["scores"]["generic"],
        }
    return out


def js_side(files):
    consts, data = build_mirror.build_data()
    with tempfile.TemporaryDirectory() as td:
        cp = Path(td) / "consts.json"
        dp = Path(td) / "data.json"
        cp.write_text(json.dumps(consts, ensure_ascii=False), encoding="utf-8")
        dp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        cmd = ["node", str(HERE / "mirror-parity.js"), str(cp), str(dp)] + [str(f) for f in files]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        if res.returncode != 0:
            raise SystemExit(f"[error] node 失败：\n{res.stderr[:2000]}")
        return json.loads(res.stdout)


def diff_one(rel, py, js):
    """返回差异描述列表；空列表＝一致。"""
    d = []
    if py is None or js is None:
        if py is not js:
            d.append("一边为空一边不为空")
        return d
    for k in ("chars", "sentences", "family_total"):
        if py[k] != js[k]:
            d.append(f"{k}: py={py[k]} js={js[k]}")
    if abs(py["avg_len"] - js["avg_len"]) > 0.05:
        d.append(f"avg_len: py={py['avg_len']} js={js['avg_len']}")

    pf, jf = py["found"], js["found"]
    for fam in sorted(set(pf) | set(jf)):
        if fam not in pf:
            d.append(f"族“{fam}”JS 多检出（强度 {jf[fam]['score']}）")
            continue
        if fam not in jf:
            d.append(f"族“{fam}”JS 漏检（py 强度 {pf[fam]['score']}）")
            continue
        if pf[fam]["score"] != jf[fam]["score"]:
            d.append(f"族“{fam}”强度 py={pf[fam]['score']} js={jf[fam]['score']}")
        pe = [str(x) for x in pf[fam]["evidence"]]
        je = [str(x) for x in jf[fam]["evidence"]]
        if pe != je:
            d.append(f"族“{fam}”证据不同\n      py={pe}\n      js={je}")
        if pf[fam]["basis"] != jf[fam]["basis"]:
            d.append(f"族“{fam}”依据不同")

    pm = [list(x) for x in py["missing"]]
    jm = [list(x) for x in js["missing"]]
    if pm != jm:
        d.append(f"缺口排序不同\n      py={pm[:5]}\n      js={jm[:5]}")

    pg, jgd = py["generic"], js["generic"]
    for k in ("total", "passed", "grade", "pass_below", "label"):
        if pg.get(k) != jgd.get(k):
            d.append(f"checker.{k}: py={pg.get(k)} js={jgd.get(k)}")
    return d


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    files = [Path(a) for a in argv] if argv else default_samples()
    if not files:
        print("[skip] 找不到样本稿")
        return 0

    print(f"比对 {len(files)} 篇稿子 …")
    py = python_side(files)
    js = js_side(files)

    bad = 0
    for f in files:
        rel = str(f.relative_to(ROOT)) if str(f).startswith(str(ROOT)) else str(f)
        d = diff_one(rel, py[str(f)], js[str(f)])
        if d:
            bad += 1
            print(f"\n✗ {rel}")
            for line in d:
                print("   " + line)

    if bad:
        print(f"\n{bad}/{len(files)} 篇不一致")
        return 1
    print(f"✓ {len(files)} 篇全部一致（族、强度、证据、依据、缺口排序、checker 分）")
    return 0


# 中文 Windows 控制台是 GBK，直接打印 ✓/✗ 会 UnicodeEncodeError（测试其实是通过的）。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:                          # noqa: BLE001
    pass


if __name__ == "__main__":
    sys.exit(main())
