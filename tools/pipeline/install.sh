#!/usr/bin/env bash
# 编辑部流水线定时器（替换旧的 daily write/review）
#   bash tools/pipeline/install.sh writer    # being：01:00 / 05:00 / 09:00 推进（选题→撰稿→修改→发布），每轮在途 2 篇
#   bash tools/pipeline/install.sh reviewer  # god：02:00 / 06:00 / 10:00 评审；周日 08:00 引擎迭代
#   bash tools/pipeline/install.sh scout     # being：每天 00:00 UTC（北京 08:00）抓对标账号新文并拆解
#   bash tools/pipeline/install.sh status
set -euo pipefail
ROLE="${1:-status}"; H="${WRITING_HOME:-/data/home/src/writing-engines}"
U="$HOME/.config/systemd/user"; PY="$(command -v python3)"; mkdir -p "$U" "$H/drafts/daily/logs"
unit(){ # name args calendar...
  n=$1; a=$2; shift 2
  cat >"$U/writing-pipe-$n.service" <<EOF
[Service]
Type=oneshot
WorkingDirectory=$H
Environment=WRITING_HOME=$H
Environment=PATH=/data/home/.local/bin:/usr/local/bin:/usr/bin:/bin
EnvironmentFile=-$HOME/.dsh/.env
# 同步失败不再静默：原来 god 上写的是 `git pull ...; python3 ...`，
# 分号吞掉 pull 的退出码，仓库悄悄落后 22 个提交，服务每次 2 秒跑完、
# 看不到任何新稿，日志里却全是 "Finished" —— 空转了整整一天没人发现。
# 现在 pull 失败打一行 ERRSYNC 到 stderr，然后照常跑（用旧代码也比不跑强）。
ExecStart=/bin/bash -lc "cd $H && (git pull -q --rebase --autostash origin master || echo '[pipeline] ERRSYNC git pull 失败，本次用当前仓库状态继续' >&2) && $PY -u tools/pipeline/pipeline.py $a"
StandardOutput=append:$H/drafts/daily/logs/pipe-$n.out
StandardError=append:$H/drafts/daily/logs/pipe-$n.err
# 一轮 step 最多推进 2 篇，每篇最多 3 次生成，单次生成上限 1500s（call_llm），
# 最坏 ~9000s。原来 5400s 会在最慢的情况下被 systemd 杀掉，跑了一半不留痕。
TimeoutStartSec=10800
EOF
  { echo "[Timer]"; for c in "$@"; do echo "OnCalendar=$c"; done; echo "Persistent=true"; echo "[Install]"; echo "WantedBy=timers.target"; } >"$U/writing-pipe-$n.timer"
  systemctl --user daemon-reload; systemctl --user enable --now "writing-pipe-$n.timer"; echo "installed $n"
}
off(){ systemctl --user disable --now "writing-daily-$1.timer" 2>/dev/null || true; }
case "$ROLE" in
  writer)   off write; unit step step "*-*-* 01:00:00" "*-*-* 05:00:00" "*-*-* 09:00:00" ;;
  scout)    unit scout scout "*-*-* 00:00:00" ;;
  reviewer) off review; unit review review "*-*-* 02:00:00" "*-*-* 06:00:00" "*-*-* 10:00:00"; unit evolve evolve "Sun *-*-* 08:00:00" ;;
  *) systemctl --user list-timers --all | grep -E 'writing|NEXT' ;;
esac