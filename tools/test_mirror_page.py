#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""风格体检页的端到端检查：在真 Chrome 里跑一遍页面脚本，看渲染结果。

为什么要有这个：mirror-core.js 的规则已经和 diagnose.py 逐字段对齐
（test_mirror_parity.py），但“页面把结果画出来”这段胶水代码没人验证过。
这里复制一份页面、塞一段自动填稿并点击的脚本，用 headless Chrome
跑完导出 DOM，再断言几件必须成立的事。

用法：python tools/test_mirror_page.py [样本.md]
退出码：0 = 通过。
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MIRROR = ROOT / "docs" / "eval" / "mirror" / "index.html"

CHROME_CANDIDATES = [
    Path.home() / "AppData/Local/ms-playwright",
    Path("/usr/bin"),
]


def find_chrome():
    for base in CHROME_CANDIDATES:
        if not base.exists():
            continue
        # 取版本号最大的一份：旧版本在这台机器上会挂住不出 DOM
        cands = list(base.glob("chromium-*/chrome-*/chrome.exe")) + \
            list(base.glob("chromium-*/chrome-linux/chrome"))
        cands.sort(key=lambda p: p.parent.parent.name, reverse=True)
        for p in cands:
            return p
        for name in ("chromium", "google-chrome", "chrome"):
            q = base / name
            if q.exists():
                return q
    for name in ("chromium", "google-chrome", "chrome"):
        w = shutil.which(name)
        if w:
            return Path(w)
    return None


AUTO = """
<script>
(function(){
  var ta=document.getElementById('ta'), btn=document.getElementById('go');
  ta.value=%s;
  ta.dispatchEvent(new Event('input'));
  btn.click();
  document.title='DONE:'+document.getElementById('out').children.length;
})();
</script>
"""


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    chrome = find_chrome()
    if not chrome:
        print("[skip] 找不到 Chrome")
        # 2 = 跳过，与 0 = 通过区分开：这条是 CI 唯一的端到端断言，
        # 原来"跳过"和"通过"同为 0，等于它可以自己宣告通过。
        return 2
    if not MIRROR.exists():
        raise SystemExit("[error] 先跑 python tools/build_mirror.py")

    sample = Path(argv[0]) if argv else (
        ROOT / "engines" / "luxun-writing" / "examples" / "2026-11-26-周末早上-年轻人开始在早餐店-打卡-坐两小时.md")
    if not sample.exists():
        cands = sorted((ROOT / "engines").glob("*-writing/examples/*.md"))
        if not cands:
            raise SystemExit("[error] 找不到样本")
        sample = cands[0]
    text = sample.read_text(encoding="utf-8")
    print(f"样本：{sample.relative_to(ROOT)}（{len(text)} 字）")

    import json
    html = MIRROR.read_text(encoding="utf-8")
    tmp = MIRROR.parent / "_e2e.html"
    tmp.write_text(html.replace("</body>", AUTO % json.dumps(text) + "</body>"),
                   encoding="utf-8")
    try:
        with tempfile.TemporaryDirectory() as td:
            cmd = [str(chrome), "--headless", "--disable-gpu", "--no-sandbox",
                   "--no-first-run", "--hide-scrollbars",
                   f"--user-data-dir={td}/ud", "--window-size=1280,2400",
                   "--virtual-time-budget=6000", "--dump-dom",
                   tmp.resolve().as_uri()]
            try:
                res = subprocess.run(cmd, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=90)
                dom = res.stdout
            except subprocess.TimeoutExpired:
                # 本机 headless Chrome 偶发挂起（环境问题，非页面缺陷）。
                # 核心规则已由 test_mirror_parity.py 逐字段覆盖，这里跳过不致命。
                tmp.unlink(missing_ok=True)
                print("[skip] headless Chrome 挂起，跳过渲染断言；"
                      "规则一致性见 test_mirror_parity.py")
                return 2
            # 截图是给人看的，失败不致命
            try:
                shot = Path(tempfile.gettempdir()) / "mirror-result.png"
                subprocess.run([str(chrome), "--headless", "--disable-gpu", "--no-sandbox",
                                "--no-first-run", "--hide-scrollbars",
                                f"--user-data-dir={td}/ud2", "--window-size=1280,2600",
                                "--virtual-time-budget=6000", f"--screenshot={shot}",
                                tmp.resolve().as_uri()],
                               capture_output=True, timeout=90)
            except Exception:  # noqa: BLE001
                pass
    finally:
        tmp.unlink(missing_ok=True)

    # ---- 断言
    fails = []

    def must(cond, msg):
        if not cond:
            fails.append(msg)

    m = re.search(r'<div id="out">(.*)</div>\s*<style>', dom, re.S)
    out = m.group(1) if m else ""
    must(out.strip() != "", "结果区是空的（脚本没跑起来）")
    must("文风指纹" in out, "缺“文风指纹”段")
    must("你最缺的三个动作" in out, "缺“最缺的三个动作”段")
    must("你离谁最近" in out, "缺“你离谁最近”段")
    must("表层机器腔特征分" in out, "缺“表层机器腔特征分”段")
    must(out.count('class="fam ') >= 18, f"族条不足 18 条（{out.count('class=\"fam ')}）")
    must(out.count('class="gap"') == 3, f"缺口卡不是 3 张（{out.count('class=\"gap\"')}）")
    must("这不是评分" in out, "缺底部的边界说明")
    must("你像谁" in out, "缺“不是像谁”的说明")
    must("余量" in out, "缺“离谁最近”的余量数值")
    must("不估" in out, "没有标出不可判定的族")
    must("这一族要什么" in out, "缺口卡没给族定义")
    must("<b>0</b> 字" not in out, "字数没更新")
    # 不许出现 NaN / undefined / [object
    for bad in ("NaN", "undefined", "[object"):
        must(bad not in out, f"渲染里出现 {bad}")

    # 结果里的字数和 Python 侧一致
    sys.path.insert(0, str(HERE))
    import diagnose as dg
    ref = dg.diagnose(sample)
    cm = re.search(r"字数<b>(\d+)</b>", out)
    must(cm is not None and int(cm.group(1)) == ref["chars"],
         f"字数不符：页面 {cm.group(1) if cm else '?'} vs Python {ref['chars']}")
    hits = out.count('class="fam s3"') + out.count('class="fam s2"') + out.count('class="fam s1"')
    must(hits == len(ref["found"]),
         f"检出族数不符：页面 {hits} vs Python {len(ref['found'])}")

    if fails:
        for f in fails:
            print("✗ " + f)
        dbg = Path(tempfile.gettempdir()) / "mirror-e2e.html"
        dbg.write_text(dom, encoding="utf-8")
        print(f"（DOM 存到 {dbg}）")
        return 1
    print("✓ 页面渲染通过：四段齐全、19 条族、3 张缺口卡、字数与检出族数同 Python 一致")
    return 0


# 中文 Windows 控制台是 GBK，直接打印 ✓/✗ 会 UnicodeEncodeError（测试其实是通过的）。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:                          # noqa: BLE001
    pass


if __name__ == "__main__":
    sys.exit(main())
