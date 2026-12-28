#!/bin/bash
# run_daily_distill.sh — writing-daily-distill.service 的入口包装（2026-12-28）
# 为什么：这个周任务与 writing-pipe-loop 并发跑同一 worktree，git pull --rebase --autostash
# 会撞上 "cannot lock ref refs/remotes/origin/master" / rebase 失败 / push rejected。
# 用与 pipeline/scout 同一把仓库锁（drafts/.repo.lock，见 tools/lockfile.py）串行化整段流程。
set -u
cd /data/home/src/writing-engines || exit 1

LOCK=/data/home/src/writing-engines/drafts/.repo.lock
exec 9>>"$LOCK"
if ! flock -w 1800 9; then
  echo "distill: 等待仓库锁超过 1800s，放弃本次" >&2
  exit 3
fi

echo "[run_daily_distill] start $(date -u +%FT%TZ) pid=$$"
git pull -q --rebase --autostash origin master || echo "distill: git pull 失败（继续用当前代码）" >&2

/usr/bin/python3 -u tools/distill_backtest.py --next
rc=$?
if [ $rc -ne 0 ]; then
  echo "distill: distill_backtest 失败 rc=$rc" >&2
  exit $rc
fi

git add eval/distill-backtest.md || exit 1
if git diff --cached --quiet; then
  echo "distill: 回测报告无变化，不提交"
  exit 0
fi
git -c user.name=being -c user.email=being@caifeng commit -q -m 'eval: 蒸馏回测' || exit 1

for i in 1 2 3 4; do
  git pull -q --rebase origin master || true
  if git push -q origin HEAD:master; then
    echo "[run_daily_distill] pushed $(date -u +%FT%TZ)"
    exit 0
  fi
  sleep $((5 * i))
done
echo "distill: git push 重试后仍失败" >&2
exit 1