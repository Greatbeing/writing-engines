<p align="center">
  <img src="docs/logo.svg" width="300" alt="采风">
</p>

<h1 align="center">采风 · Caifeng</h1>

<p align="center"><b>采其风，得其法，自成一体。</b><br>
<sub>Collect the style. Learn the method. Find your own.</sub></p>

<p align="center"><sub>中文 ｜ <a href="README.en.md">English</a></sub></p>

<p align="center">
  <a href="https://github.com/Greatbeing/writing-engines/actions/workflows/tests.yml"><img src="https://github.com/Greatbeing/writing-engines/actions/workflows/tests.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/Greatbeing/writing-engines/releases"><img src="https://img.shields.io/github/v/release/Greatbeing/writing-engines" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>


<p align="center">
  <a href="https://greatbeing.github.io/writing-engines/"><img src="assets/atoms-network.png" width="840" alt="原子总库：外圈是各家文风，内圈是公共手法族，丝线是同一套手法在不同文风里的走线"></a>
</p>

<p align="center"><sub>未连丝线的 63 个点，是各家私有的手法 · 点图打开可交互版本</sub></p>

<p align="center"><b>17 种笔法，装进你的 AI。</b><br>
鲁迅的冷、张爱玲的狠、汪曾祺的淡、王小波的贫——<br>
都拆成了可执行的零件：给一句话，出一篇稿。</p>

> **模板让你像它，引擎让你不必像它。**

---

## 它能干什么

给它一句话，它按一套可检查的工序写出一篇文章——不是“看起来像”，是“可以被检查”。

| 你说 | 它做 |
|---|---|
| “写篇讲通勤的公众号文，别像 AI 写的” | 三联体：先给一个 30 字微电影，再上观点 |
| “把这篇温吞的评论改出锋芒” | 鲁迅体：小处切入，一句断语收刀 |
| “写个会议通知，走国标版式” | 公文：15 个法定文种，直接出 GB/T 9704 版式 |
| “给这篇报道加一句有立场的按语” | 按语：先接住原文，再翻一次 |

## 一个引擎 = 三件东西

```
引擎 = 原子技法 × 风格指纹 × 红线审查
```

| 构件 | 管什么 | 例子 |
|---|---|---|
| **原子技法** | 怎么**想**出来的 | “先替读者说出嫌弃，再给清醒回答” |
| **风格指纹** | 写完怎么**验** | “每 200 字至少 1 个具体画面” |
| **红线审查** | 什么**绝对不能**出现 | 每条硬边界都配一句“改成什么” |

只有原子没有指纹，是无法自检的范文集；只有指纹没有原子，只能判卷不能写作；
只剩红线，那就是提示词模板，绕一圈回到原点。

## 17 个引擎

**个人笔法**——[鲁迅](engines/luxun-writing/SKILL.md) · [王小波](engines/wangxiaobo-writing/SKILL.md) ·
[张爱玲](engines/zhangailing-writing/SKILL.md) · [李娟](engines/lijuan-writing/SKILL.md) ·
[余华](engines/yuhua-writing/SKILL.md) · [汪曾祺](engines/wangzengqi-writing/SKILL.md) ·
[阿城](engines/acheng-writing/SKILL.md) · [金庸](engines/jinyong-writing/SKILL.md) ·
[苏轼](engines/sushi-writing/SKILL.md)

**媒体文体**——[三联体](engines/sanlian-writing/SKILL.md) ·
[人物特稿](engines/feature-writing/SKILL.md) · [人民日报评论](engines/guanfang-writing/SKILL.md) ·
[官方时评](engines/zhexuan-writing/SKILL.md)

**公文与口语**——[党政机关公文](engines/gongwen-writing/SKILL.md)（15 个法定文种） ·
[中文脱口秀](engines/standup-writing/SKILL.md) · [凡尔赛体](engines/versailles-writing/SKILL.md)

**说理**——[毛泽东文章体](engines/mao-writing/SKILL.md)

每个引擎都是一份自包含的 `SKILL.md`，带触发词、七节结构、`test-prompts.json`
与可判定的断言。共享一套契约（[`SPEC.md`](SPEC.md)），由 `tools/lint_skill.py` 守着。

## 原子总库：192 个原子

把 17 个引擎拆出来的动作摊开对照，重复率比想象的高：鲁迅的“小处切入”、
汪曾祺的“闲闲起笔”、脱口秀的“观察切口”是同一个动作。

- **192 个原子**：17 个引擎贡献 182 个，另有“[按语](atoms/anyu.md)”一族 10 个
- **19 个族**：同一个动作在不同文风里的变体，共 129 个
- **63 个独有**：只在一家出现过，各家自己的私货

一句话：**不同作者 = 同一批原子的不同组合。** 风格不是另一套零件，
是同一批零件的另一种顺序与密度。

机器可读版 [`atoms/index.json`](atoms/index.json)，人读版
[`atoms/LIBRARY.md`](atoms/LIBRARY.md)。上面的图就是官网“原子库”的互动版。

## 安装

```bash
git clone https://github.com/Greatbeing/writing-engines.git
cp -r writing-engines/engines/*-writing  你的-skills-目录/
```

| 宿主 | skills 目录 |
|---|---|
| Claude Code | `~/.claude/skills/` |
| OpenClaw | `~/.openclaw/workspace/skills/` |
| 其它支持 `SKILL.md` 的 | 对应的 skills 目录 |

`*-writing` 一次装齐 17 个引擎。每个目录自包含、无依赖，拷进去就能用；
想连“仓颉”（贴进文章自动拆作者笔法的工具）一起装，再加
`cp -r writing-engines/cangjie 你的-skills-目录/`。

## 想更深入

- **[`learn/`](learn/README.md)**——教学层：认原子、看组合、找自己，12 道识别题 + 8 道仿写 + 诊断工具
- **[写作工作台](https://greatbeing.github.io/writing-engines/workbench/)**——离线优先地搜索 17 个引擎，查看边界，生成可复制任务单
- **[`eval/`](eval/README.md)**——盲评流程：10 题 × 4 版 × 2 位评分者，判据事先定死
- **[`REVIEW.md`](REVIEW.md)**——仓库客观评审、证据缺口与 100× 提升路线
- **[`BUSINESS.md`](BUSINESS.md)**——商业化价值评估、风险、收费路径与 1000× 增长验证方案
- **[`cangjie/`](cangjie/SKILL.md)**——给不写代码的人：贴三篇文章，拆出作者真正在做的动作
- **[`tools/`](tools/README.md)**——AI 味检查、合规检查、断言核对、站点构建
- **[`CONTRIBUTING.md`](CONTRIBUTING.md)**——想贡献新引擎，先看四条准入门槛

## 许可

全部原创内容（SKILL.md、references/、atoms/、SPEC、eval、tools）采用 **MIT**，
见 [`LICENSE`](LICENSE) 与 [`NOTICE.md`](NOTICE.md)。

第三方文章不收录全文，仅存篇目元数据与技法映射；例证单条 ≤ 50 字并标注出处，
著作权归原作者与首发媒体，详见 [`sources/INDEX.md`](sources/INDEX.md)。

---

*技法原创；蒸馏素材来自公开报道，仅为评论与教学目的引用。*