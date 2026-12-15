#!/usr/bin/env bash
# 编辑部流水线定时器
#
# 架构：单机闭环。每台机器自己跑「选题 → 撰稿 → 评审 → 修改 → 发布」，
# 一篇稿子从零到发布全程不离开本机，不依赖对端是否在线。
#
# 为什么这么改：原来写作在 being、评审在 god，一篇稿子要跨机走三趟。
# 但 instabox 的 30 分钟自动挂起是强制设定（改不了），只要一台睡着，
# 链路就停在半路——god 曾因此落后 22 个提交、空转一整天没人发现。
# 改成各自闭环后，谁醒着谁就把一篇稿子推到发布。
#
#   bash tools/pipeline/install.sh loop-a   # god： 02:00 / 10:00 UTC 各跑 2 轮闭环
#   bash tools/pipeline/install.sh loop-b   # being：06:00 / 14:00 UTC 各跑 2 轮闭环
#   bash tools/pipeline/install.sh scout    # being：00:00 UTC 抓对标账号新文并拆解
#   bash tools/pipeline/install.sh status
set -euo pipefail
ROLE="${1:-status}"; H="${WRITING_HOME:-/data/home/src/writing-engines}"
U="$HOME/.config/systemd/user"; PY="$(command -v python3)"; mkdir -p "$U" "$H/drafts/daily/logs"
unit(){ # name args calendar... [env]
  n=$1; a=$2; e=$3; shift 3
  cat >"$U/writing-pipe-$n.service" <<EOF
[Service]
Type=oneshot
WorkingDirectory=$H
Environment=WRITING_HOME=$H
Environment=PATH=/data/home/.local/bin:/usr/local/bin:/usr/bin:/bin
$e
EnvironmentFile=-$HOME/.dsh/.env
# 同步失败不再静默：原来 god 上写的是 git pull ... ; python3 ...
# 分号吞掉 pull 的退出码，仓库悄悄落后 22 个提交，服务每次 2 秒跑完、
# 看不到任何新稿，日志里却全是 "Finished"——空转了整整一天没人发现。
# 现在 pull 失败打一行 ERRSYNC 到 stderr，然后照常跑（用旧代码也比不跑强）。
ExecStart=/bin/bash -lc "cd $H && (git pull -q --rebase --autostash origin master || echo '[pipeline] ERRSYNC git pull 失败，本次用当前仓库状态继续' >&2) && $PY -u tools/pipeline/pipeline.py $a"
StandardOutput=append:$H/drafts/daily/logs/pipe-$n.out
StandardError=append:$H/drafts/daily/logs/pipe-$n.err
# 闭环一轮最多 3 次生成（初稿/修改/重评），单次生成上限 1500s（call_llm），
# 最坏约 4500s；跑 2 轮留足 10800s。
TimeoutStartSec=10800
EOF
  { echo "[Timer]"; for c in "$@"; do echo "OnCalendar=$c"; done; echo "Persistent=true"; echo "[Install]"; echo "WantedBy=timers.target"; } >"$U/writing-pipe-$n.timer"
  systemctl --user daemon-reload; systemctl --user enable --now "writing-pipe-$n.timer"; echo "installed $n"
}
# 关掉旧的跨机模式单元（写评分离）
retire(){
  for n in step review review-fallback evolve; do
    systemctl --user disable --now "writing-pipe-$n.timer" 2>/dev/null || true
  done
  echo "retired: step / review / review-fallback / evolve"
}
off(){ systemctl --user disable --now "writing-daily-$1.timer" 2>/dev/null || true; }
case "$ROLE" in
  # 两台错峰、各自闭环，各跑 2 轮约 2 篇。
  # 只有 being 生成站点产物；构建者身份必须显式声明 PIPE_BUILD=1（代码默认关）。god 设 PIPE_BUILD=0，
  # 只写 drafts/ 与 engines/*/examples/，避免两边同时改 docs/ 造成 rebase 冲突。
  loop-a)   retire; off write; off review; unit loop "loop --rounds 2 --batch 1" "Environment=PIPE_BUILD=0" "*-*-* 02:00:00" "*-*-* 10:00:00"; unit evolve "evolve" "" "Sun *-*-* 08:00:00" ;;
  loop-b)   retire; off write; off review; unit loop "loop --rounds 2 --batch 1" "Environment=PIPE_BUILD=1" "*-*-* 06:00:00" "*-*-* 14:00:00" ;;
  scout)    unit scout "scout" "" "*-*-* 00:00:00" ;;
  # 兼容旧角色名
  writer)   off write; unit step "step" "" "*-*-* 01:00:00" "*-*-* 05:00:00" "*-*-* 09:00:00" ;;
  reviewer) off review; unit review "review" "" "*-*-* 02:00:00" "*-*-* 06:00:00" "*-*-* 10:00:00"; unit evolve "evolve" "" "Sun *-*-* 08:00:00" ;;
  *) systemctl --user list-timers --all | grep -E 'writing|NEXT' ;;
esac
