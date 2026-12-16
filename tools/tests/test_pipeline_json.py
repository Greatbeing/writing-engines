#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""锁住 pipeline 的模型输出解析。

2026-12-16 事故：选题提示词里写着「中文引号用全角双引号 “ 」，不用「」」，
模型照做时连 **JSON 的字符串定界符**也换成全角，于是输出不是合法 JSON：

    {"candidates": ["单位里的“隐形人”…", “数字枷锁”：当考核变成…", …]}

第 2 个元素以全角 “ 开头 —— json.loads 必然失败 → json_block 返回 {} →
do_topic 抛「选题输出无法解析」。每轮闭环都走同一条路，是**系统性**失败。

这个测试用日志里的真实失败样本锁住三件事：
  1. 正常 JSON 不得回归
  2. 定界位置的全角引号能被修复
  3. 字符串内部的全角引号必须原样保留（正文排版偏好就是全角）

样本来源：god 的 drafts/daily/logs/pipe-loop.err。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "tools/pipeline/pipeline.py").read_text(encoding="utf-8")

# 只取被测函数，不 import 整个模块（它依赖 write/llm/网关）
_ns = {"re": re, "json": json}
_i = SRC.index("def _repair_delim_quotes(")
_j = SRC.index("def json_block(")
_k = SRC.index("\n\n\n", _j)
exec(SRC[_i:_j], _ns)
exec(SRC[_j:_k], _ns)
_repair = _ns["_repair_delim_quotes"]
json_block = _ns["json_block"]

fails = []


def check(name, got, want):
    ok = got == want
    print(("  OK  " if ok else "  FAIL"), name)
    if not ok:
        print("        got :", repr(got)[:160])
        print("        want:", repr(want)[:160])
        fails.append(name)


# 日志里的真实失败样本（按原文结构补全成完整对象）
SAMPLE_A = '''{
  "candidates": [
    "“微权力”下的职场隐形摩擦：当流程正义遭遇熟人社会惯性，年轻体制内人的沉默困境与破局之道",
    “算法茧房”与“认知主权”：在信息过载时代，如何重建个体的独立思考能力与精神秩序",
    “新中式”消费热潮背后的文化自信：从国潮兴起看传统文化与现代生活方式的深度融合"
  ],
  "pick": "“微权力”下的职场隐形摩擦：当流程正义遭遇熟人社会惯性",
  "angle": "从一次被越过的汇报写起",
  "why": "有具体场景和人"
}'''

SAMPLE_B = ('{"candidates": ["单位里的“隐形人”：为什么最努力的往往在汇报时消失，而最会“表演”的却占据了C位", '
            '“数字枷锁”：当考核变成唯一的指挥棒，基层干部如何从“填表机器”中找回治理的主体性", '
            '“会议室里的沉默螺旋”：从“领导发言前必须有人捧场”到“集体失语”，职场安全感是如何被结构性消解的"], '
            '"pick": "单位里的“隐形人”：为什么最努力的往往在汇报时消失", '
            '"angle": "从一次汇报写起", "why": "有场景"}')


def main():
    print("=== 1. 正常 JSON 不得回归 ===")
    check("围栏正常 JSON",
          json_block('```json\n{"pick":"甲"}\n```').get("pick"), "甲")
    check("裸 JSON", json_block('{"pick":"甲"}').get("pick"), "甲")

    print("\n=== 2. 真实失败样本必须能修复 ===")
    ja = json_block(SAMPLE_A)
    check("样本A 能解析", ja.get("pick"), "“微权力”下的职场隐形摩擦：当流程正义遭遇熟人社会惯性")
    check("样本A 候选数", len(ja.get("candidates", [])), 3)
    # 取舍：第 2 个元素的起始全角 “ 同时充当定界符与正文首引号。要让 JSON 可解析，
    # 定界符必须换成 ASCII，于是正文那个引号被消费掉（引号不成对）。
    # 这是不可消除的歧义 —— 同一个字符不能既是语法又是内容。
    # 取舍是「能解析」优先于「引号成对」：候选标题少一个引号是外观问题，整轮失败是功能问题。
    c1 = ja["candidates"][1]
    check("样本A 主体完整", "算法茧房" in c1 and "认知主权" in c1, True)
    check("样本A 非歧义引号保留", "“认知主权”" in c1, True)
    check("样本A pick 的引号完整保留", ja["pick"].startswith("“微权力”"), True)

    jb = json_block(SAMPLE_B)
    check("样本B 能解析", jb.get("pick"), "单位里的“隐形人”：为什么最努力的往往在汇报时消失")
    check("样本B 候选数", len(jb.get("candidates", [])), 3)
    check("样本B 内部全角引号保留", "“填表机器”" in jb["candidates"][1], True)

    print("\n=== 3. 修复不得误伤正文 ===")
    check("正文全角引号结尾不被误换",
          json_block('{"gem":"他说“算了吧。”"}').get("gem"), "他说“算了吧。”")
    check("正文含结构符不破",
          json_block('{"note":"他说{a,b}然后[走了]","stars":4}').get("stars"), 4)

    print("\n=== 4. 修不了就返回空，交给上层重试 ===")
    check("非 JSON 返回 {}", json_block("这不是 JSON"), {})
    check("空输入返回 {}", json_block(""), {})

    print("\n=== 5. 修复函数边界 ===")
    check("定界位置换", _repair("[“甲”, “乙”]"), '["甲", "乙"]')
    check("正文位置保留", _repair('"单位里的“隐形人”"'), '"单位里的“隐形人”"')
    check("冒号后定界", _repair('{"pick": “甲”}'), '{"pick": "甲"}')

    print()
    if fails:
        print(f"✗ {len(fails)} 项失败：{fails}")
        return 1
    print("✓ 模型输出解析全部通过")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                              # noqa: BLE001
        pass
    sys.exit(main())
