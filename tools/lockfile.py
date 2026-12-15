#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同一台机器上的仓库互斥锁。

为什么需要：maintain（重建站点）和 pipeline（每日闭环）都会改同一个 worktree。
两者由不同定时器拉起，时间表还会重叠（god 02:00/10:00、being 06:00/14:00 UTC，
单轮超时 3 小时）。它们各自都在"开始时检查工作区干净"，但检查完到跑完生成器之间
窗口是敞开的 —— 对方可以随时插进来，于是又回到 rebase 冲突 / 半写产物。

用法：
    import lockfile
    _lock = lockfile.acquire(ROOT / "drafts" / ".repo.lock", label="pipeline")
    # 进程退出时文件句柄关闭，锁自动释放

非 POSIX（本地 Windows 开发）没有 fcntl，直接返回 None 不加锁，
避免把"本机跑不了"变成"本机跑不动"。
"""
import os
import sys
import time
from pathlib import Path


def acquire(path, wait=600, label=""):
    """拿排他锁；拿不到就最多等 wait 秒，超时以非 0 退出（让定时器记一次失败）。"""
    try:
        import fcntl                     # noqa: PLC0415  仅 POSIX
    except ImportError:
        return None                      # Windows 本地开发：不加锁

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "a+", encoding="utf-8")
    deadline = time.time() + wait
    announced = False
    while True:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fh.seek(0)
            fh.truncate()
            fh.write(f"{os.getpid()} {label}\n")
            fh.flush()
            return fh
        except (BlockingIOError, OSError):
            if time.time() >= deadline:
                fh.close()
                print(f"[lock] {label}: {path} 被占用超过 {wait}s，"
                      f"另一进程仍在改仓库，本次放弃", file=sys.stderr)
                raise SystemExit(3)
            if not announced:
                print(f"[lock] {label}: 等待仓库锁（另一进程正在跑）…", file=sys.stderr)
                announced = True
            time.sleep(5)
