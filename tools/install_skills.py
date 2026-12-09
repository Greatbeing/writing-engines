#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
install_skills.py —— 把 engines/*-writing/ 安装到 AI agent 的 skills 目录。

用法（在仓库根目录执行）：
    python tools/install_skills.py --list
    python tools/install_skills.py --target agents
    python tools/install_skills.py --target claude
    python tools/install_skills.py --target both
    python tools/install_skills.py --target both --dry-run
    python tools/install_skills.py --target claude --only sanlian-writing
    python tools/install_skills.py --target both --force
    python tools/install_skills.py --target agents --link

参数：
    --target {agents,claude,both}
        安装目标。agents = ~/.agents/skills；claude = ~/.claude/skills；
        both = 两个都装。不传时默认 both。
    --only NAME
        只安装指定引擎，可重复传。NAME 可写 sanlian-writing，也可省略
        -writing 后缀写 sanlian。
    --list
        列出仓库里可安装的引擎及其 description（从 SKILL.md frontmatter 读取）。
    --dry-run
        只打印将要做什么，不创建目录、不复制、不删除任何文件。
    --force
        目标已存在同名目录时覆盖。默认不覆盖，直接跳过并报告。
    --link
        用符号链接代替复制。Windows 下没有创建链接的权限时，自动回退为复制
        并打印提示。

只使用 Python 标准库。退出码：
    0  成功；目标已存在而全部跳过也算成功（没有需要做的事）
    1  全部安装失败
    2  没有可安装引擎，或参数错误

部分成功（有成功也有失败）返回 0，并在汇总里列出失败项。
"""

import argparse
import os
import re
import shutil
import stat
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
ENGINES_DIR = ROOT / "engines"

TARGETS = {
    "agents": Path.home() / ".agents" / "skills",
    "claude": Path.home() / ".claude" / "skills",
}

STATUS_LABELS = {
    "copy": "已安装",
    "link": "已链接",
    "skip": "跳过",
    "fail": "失败",
    "plan": "计划",
}

RE_KEY_VALUE = re.compile(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$")


class Engine(object):
    """一个可安装的引擎。"""

    def __init__(self, name, path, description):
        self.name = name
        self.path = path
        self.description = description


def path_exists(path):
    """判断路径是否存在，包括断开的符号链接。"""
    return os.path.lexists(str(path))


def collapse_whitespace(text):
    """把多行 description 压成一行，便于在终端里展示。"""
    return " ".join(text.split())


def unquote_yaml(value):
    """去掉 YAML 行内值两端成对的引号，并处理常见转义。"""
    if len(value) < 2:
        return value
    quote = value[0]
    if quote not in ("'", '"') or value[-1] != quote:
        return value
    inner = value[1:-1]
    if quote == "'":
        return inner.replace("''", "'")
    # 双引号：只处理最常见的转义，避免引入完整 YAML 解析器。
    return inner.replace('\\"', '"').replace("\\\\", "\\")


def parse_frontmatter(text):
    """
    解析 SKILL.md 开头由 --- 包裹的 YAML frontmatter。

    不依赖 PyYAML，只支持本仓库用到的子集：顶层 key: value、块标量 | 和 >、
    行内引号、以及缩进续行。返回 (fields, error)。
    """
    if text.startswith(chr(0xFEFF)):
        text = text[1:]
    lines = text.splitlines()

    start = 0
    while start < len(lines) and not lines[start].strip():
        start += 1
    if start >= len(lines) or lines[start].strip() != "---":
        return {}, "文件开头缺少 --- 包裹的 frontmatter"

    end = -1
    for index in range(start + 1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
    if end < 0:
        return {}, "frontmatter 未闭合（缺少第二个 ---）"

    fields = {}
    fm_lines = lines[start + 1:end]
    index = 0
    while index < len(fm_lines):
        raw = fm_lines[index]
        stripped = raw.strip()

        if not stripped or stripped.startswith("#"):
            index += 1
            continue

        # 顶层键必须顶格；缩进行属于上一个键的续行或块标量。
        if raw[:1].isspace():
            index += 1
            continue

        match = RE_KEY_VALUE.match(raw)
        if not match:
            index += 1
            continue

        key = match.group(1)
        value = match.group(2).strip()

        if value in ("|", "|-", "|+", ">", ">-", ">+"):
            block = []
            index += 1
            while index < len(fm_lines):
                line = fm_lines[index]
                if not line.strip():
                    block.append("")
                    index += 1
                    continue
                if line[:1].isspace():
                    block.append(line.strip())
                    index += 1
                    continue
                break

            while block and not block[0].strip():
                block.pop(0)
            while block and not block[-1].strip():
                block.pop()

            if value.startswith(">"):
                fields[key] = " ".join(part for part in block if part.strip()).strip()
            else:
                fields[key] = "\n".join(block).strip()
            continue

        fields[key] = unquote_yaml(value)
        index += 1

        # 兼容 YAML 的缩进续行：description 不写 | 而直接换行时也能读全。
        continuation = []
        while index < len(fm_lines):
            line = fm_lines[index]
            if line[:1].isspace() and line.strip():
                continuation.append(line.strip())
                index += 1
            else:
                break
        if continuation:
            fields[key] = (fields[key] + " " + " ".join(continuation)).strip()

    return fields, None


def scan_engines():
    """
    扫描 engines/，返回 (engines, skipped)。

    skipped 是 (目录名, 原因) 的列表；非目录项忽略。
    """
    engines = []
    skipped = []

    if not ENGINES_DIR.is_dir():
        skipped.append(("engines", "仓库里找不到 engines/ 目录"))
        return engines, skipped

    try:
        entries = sorted(ENGINES_DIR.iterdir(), key=lambda item: item.name.lower())
    except OSError as exc:
        skipped.append(("engines", "无法读取 engines/ 目录：%s" % exc))
        return engines, skipped

    for entry in entries:
        if not entry.is_dir():
            continue

        name = entry.name
        if not name.endswith("-writing"):
            skipped.append((name, "目录名不以 -writing 结尾"))
            continue

        skill_path = entry / "SKILL.md"
        if not skill_path.is_file():
            skipped.append((name, "缺少 SKILL.md"))
            continue

        try:
            text = skill_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            skipped.append((name, "SKILL.md 不是有效的 UTF-8：%s" % exc))
            continue
        except OSError as exc:
            skipped.append((name, "读取 SKILL.md 失败：%s" % exc))
            continue

        fields, error = parse_frontmatter(text)
        if error:
            skipped.append((name, "frontmatter 解析失败：%s" % error))
            continue

        fm_name = (fields.get("name") or "").strip()
        description = (fields.get("description") or "").strip()

        missing = []
        if not fm_name:
            missing.append("name")
        if not description:
            missing.append("description")
        if missing:
            skipped.append((name, "frontmatter 缺少 %s" % "、".join(missing)))
            continue

        if fm_name != name:
            print("警告：%s 的 frontmatter name 是 “%s”，与目录名不一致；仍按目录名安装。" % (
                name,
                collapse_whitespace(fm_name),
            ))

        engines.append(Engine(
            name=name,
            path=entry,
            description=collapse_whitespace(description),
        ))

    return engines, skipped


def select_engines(all_engines, skipped, only_names):
    """
    根据 --only 过滤。返回 (selected, problems)。

    --only 可重复；重复项自动去重；不存在的名字记入 problems。
    """
    if isinstance(only_names, str):
        only_names = [only_names]
    if not only_names:
        return list(all_engines), []

    by_name = {}
    for engine in all_engines:
        by_name[engine.name] = engine

    skipped_reasons = {}
    for name, reason in skipped:
        skipped_reasons.setdefault(name, []).append(reason)

    selected = []
    problems = []
    seen = set()

    for raw_name in only_names:
        name = raw_name.strip()
        if not name:
            continue

        candidates = [name]
        if not name.endswith("-writing"):
            candidates.append(name + "-writing")

        chosen = None
        for candidate in candidates:
            if candidate in by_name:
                chosen = candidate
                break

        if chosen is None:
            for candidate in candidates:
                if candidate in skipped_reasons:
                    problems.append("--only %s：该目录不可安装（%s）" % (
                        candidate,
                        "；".join(skipped_reasons[candidate]),
                    ))
                    break
            else:
                problems.append("--only %s：engines/ 下没有这个引擎" % name)
            continue

        if chosen in seen:
            continue
        seen.add(chosen)
        selected.append(by_name[chosen])

    return selected, problems


def resolve_targets(choice):
    """把 --target 的取值展开成目标名列表。"""
    if choice == "both":
        return ["agents", "claude"]
    return [choice]


def ensure_target_root(target_root, dry_run):
    """确保目标根目录存在。返回 None 表示正常，否则返回错误文本。"""
    if dry_run:
        if path_exists(target_root) and not target_root.is_dir():
            return "目标路径已存在但不是目录：%s" % target_root
        return None

    try:
        target_root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return "无法创建目标目录 %s：%s" % (target_root, exc)

    if not target_root.is_dir():
        return "目标路径不是目录：%s" % target_root
    return None


def _remove_readonly_handler(function, path, exc_info):
    """Windows 上遇到只读文件时，去掉只读位后重试。"""
    try:
        # 不跟随符号链接，避免改到链接目标。
        if not os.path.islink(path):
            mode = os.lstat(path).st_mode
            os.chmod(path, mode | stat.S_IWRITE)
    except OSError:
        pass
    try:
        function(path)
    except OSError:
        pass


def remove_existing(path):
    """删除已有的目标路径（文件、目录或符号链接）。"""
    if path.is_symlink():
        try:
            path.unlink()
        except OSError:
            # Windows 上目录符号链接有时需要用 rmdir 删除链接本身。
            os.rmdir(str(path))
        return

    if path.is_file():
        try:
            path.unlink()
        except OSError:
            # Windows 上只读文件直接删除会失败，去掉只读位再试一次。
            path.chmod(path.stat().st_mode | stat.S_IWRITE)
            path.unlink()
        return

    if path.is_dir():
        if sys.version_info >= (3, 12):
            shutil.rmtree(str(path), onexc=_remove_readonly_handler)
        else:
            shutil.rmtree(str(path), onerror=_remove_readonly_handler)
        return

    path.unlink()


def paths_overlap(first, second):
    """判断两个路径是否相同，或其中一个包含另一个。"""
    try:
        first_resolved = first.resolve()
        second_resolved = second.resolve()
    except (OSError, RuntimeError):
        # 无法解析时保守处理：当作有重叠，拒绝删除。
        return True

    try:
        if os.path.samefile(str(first), str(second)):
            return True
    except OSError:
        pass

    first_text = os.path.normcase(str(first_resolved))
    second_text = os.path.normcase(str(second_resolved))

    if first_text == second_text:
        return True

    if not first_text.endswith(os.sep):
        first_text += os.sep
    if not second_text.endswith(os.sep):
        second_text += os.sep

    return first_text.startswith(second_text) or second_text.startswith(first_text)


def copy_engine(source, destination):
    """复制整个引擎目录，保留 references/、examples/ 等子目录。"""
    existed_before = path_exists(destination)
    try:
        shutil.copytree(str(source), str(destination))
    except Exception:
        # 复制失败时清掉本次留下的半成品，避免宿主看到坏 skill。
        # 如果目标原本就存在，不要动它，避免误删用户内容。
        if not existed_before and path_exists(destination):
            try:
                remove_existing(destination)
            except Exception:
                pass
        raise


def install_one(engine, target_root, use_link, force):
    """
    安装一个引擎到一个目标根目录。

    返回 (status, message)，status 为 copy、link、skip 或 fail。
    """
    destination = target_root / engine.name
    replaced = False

    if path_exists(destination):
        if not force:
            return "skip", "目标已存在（默认不覆盖；加 --force 可覆盖）"

        # 防止 --force 误删源目录，或删除与源目录重叠的路径。
        if paths_overlap(destination, engine.path):
            return "skip", "目标与源目录重叠，拒绝删除"

        try:
            remove_existing(destination)
        except Exception as exc:
            return "fail", "无法删除已有目标：%s" % exc
        replaced = True

    if use_link:
        try:
            os.symlink(str(engine.path), str(destination), target_is_directory=True)
            if replaced:
                return "link", "已覆盖并创建符号链接"
            return "link", "已创建符号链接"
        except (OSError, NotImplementedError) as exc:
            print("提示：无法创建符号链接（%s），改为复制：%s" % (exc, engine.name))

    try:
        copy_engine(engine.path, destination)
        if replaced:
            return "copy", "已覆盖并复制"
        return "copy", "已复制"
    except Exception as exc:
        return "fail", "复制失败：%s" % exc


def plan_one(engine, target_root, use_link, force):
    """dry-run 时计算一个安装项的计划，不写任何文件。"""
    destination = target_root / engine.name

    if path_exists(destination) and not force:
        return "skip", "目标已存在（默认不覆盖；加 --force 可覆盖）"

    if path_exists(destination) and force and paths_overlap(destination, engine.path):
        return "skip", "目标与源目录重叠，拒绝删除"

    if use_link:
        action = "创建符号链接（失败则回退为复制）"
    else:
        action = "复制"

    if path_exists(destination) and force:
        return "plan", "将先删除已有目标，再%s：%s" % (action, destination)
    return "plan", "将%s：%s" % (action, destination)


def print_scan_skips(skipped):
    """打印扫描阶段跳过的目录及原因。"""
    if not skipped:
        return
    print("警告：%d 个目录未纳入安装：" % len(skipped))
    for name, reason in skipped:
        print("  - %s：%s" % (name, reason))


def print_summary(results, selected_count, target_names, dry_run):
    """打印中文汇总，返回 (成功数, 跳过数, 失败数, 计划数)。"""
    planned = [item for item in results if item[2] == "plan"]
    copies = [item for item in results if item[2] == "copy"]
    links = [item for item in results if item[2] == "link"]
    skipped = [item for item in results if item[2] == "skip"]
    failed = [item for item in results if item[2] == "fail"]

    print()
    print("======== 汇总 ========")
    print("本次选中引擎：%d 个；目标：%s" % (selected_count, "、".join(target_names)))
    if dry_run:
        print("计划安装：%d 个（dry-run，未写入任何文件）" % len(planned))
    else:
        print("成功安装：%d 个（复制 %d，符号链接 %d）" % (
            len(copies) + len(links),
            len(copies),
            len(links),
        ))
    print("目标已存在而跳过：%d 个" % len(skipped))
    print("失败：%d 个" % len(failed))

    if skipped:
        print()
        print("跳过明细：")
        for engine_name, target_name, _status, message in skipped:
            print("  - %s -> %s：%s" % (engine_name, target_name, message))

    if failed:
        print()
        print("失败明细：")
        for engine_name, target_name, _status, message in failed:
            print("  - %s -> %s：%s" % (engine_name, target_name, message))

    print()
    if dry_run:
        if failed:
            print("演练结束：有 %d 个目标目录不可用，见失败明细。" % len(failed))
        else:
            print("演练完成：未写入任何文件。去掉 --dry-run 再运行即可实际安装。")
    elif failed:
        print("完成，但有 %d 个失败项；请查看上面的失败明细。" % len(failed))
    elif skipped:
        print("完成：%d 个目标已存在并跳过；如需覆盖，加 --force 重新运行。" % len(skipped))
    else:
        print("完成：全部安装成功。")

    return len(copies) + len(links), len(skipped), len(failed), len(planned)


def list_command(selected, scan_skipped, selection_problems):
    """处理 --list。"""
    print("仓库：%s" % ROOT)
    if not selected:
        if selection_problems:
            print("没有匹配的引擎。")
        else:
            print("没有可安装的引擎。")
        print_scan_skips(scan_skipped)
        for problem in selection_problems:
            print("  - %s" % problem)
        return 2

    print("可安装引擎（%d 个）：" % len(selected))
    for engine in selected:
        print()
        print("  %s" % engine.name)
        print("    %s" % engine.description)

    print()
    print("安装示例：python tools/install_skills.py --target both")

    if scan_skipped:
        print()
        print_scan_skips(scan_skipped)
    if selection_problems:
        print()
        for problem in selection_problems:
            print("警告：%s" % problem)
    return 0


def configure_console():
    """尽量让中文输出在重定向到非 UTF-8 文件时也不崩溃。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError, TypeError):
            pass


def build_parser():
    parser = argparse.ArgumentParser(
        prog="install_skills.py",
        description="把 engines/*-writing/ 安装到 AI agent 的 skills 目录。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python tools/install_skills.py --list\n"
            "  python tools/install_skills.py --target both --dry-run\n"
            "  python tools/install_skills.py --target agents\n"
            "  python tools/install_skills.py --target claude --only sanlian-writing\n"
            "  python tools/install_skills.py --target both --force\n"
            "\n"
            "退出码：0 成功；1 全部安装失败；2 没有可安装引擎或参数错误。\n"
        ),
    )
    parser.add_argument(
        "--target",
        choices=("agents", "claude", "both"),
        default="both",
        help="安装目标：agents = ~/.agents/skills；claude = ~/.claude/skills；both = 两个都装（默认）。",
    )
    parser.add_argument(
        "--only",
        action="append",
        metavar="NAME",
        help="只安装指定引擎，可重复传；NAME 可写 sanlian-writing，也可省略 -writing 后缀。",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="列出可安装引擎及其 description，不安装。",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只打印将要做什么，不创建、不复制、不删除任何文件。",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="目标已存在同名目录时覆盖；默认拒绝覆盖并跳过。",
    )
    parser.add_argument(
        "--link",
        action="store_true",
        help="用符号链接代替复制；Windows 下无权限时自动回退为复制。",
    )
    return parser


def main(argv=None):
    configure_console()
    parser = build_parser()
    args = parser.parse_args(argv)

    all_engines, scan_skipped = scan_engines()
    selected, selection_problems = select_engines(all_engines, scan_skipped, args.only)

    if args.list:
        return list_command(selected, scan_skipped, selection_problems)

    if not selected:
        if selection_problems:
            print("没有匹配的引擎，未做任何修改。")
        else:
            print("没有可安装的引擎，未做任何修改。")
        print_scan_skips(scan_skipped)
        for problem in selection_problems:
            print("  - %s" % problem)
        return 2

    if selection_problems:
        for problem in selection_problems:
            print("警告：%s" % problem)

    print("仓库：%s" % ROOT)
    print("扫描结果：可安装 %d 个引擎；本次选中 %d 个。" % (len(all_engines), len(selected)))
    print_scan_skips(scan_skipped)
    if args.dry_run:
        print("模式：dry-run（只打印计划，不写任何文件）")
    if args.force:
        print("模式：--force（目标已存在时将覆盖）")
    if args.link:
        print("模式：--link（优先符号链接；失败时回退复制）")

    target_names = resolve_targets(args.target)
    target_roots = [(name, TARGETS[name]) for name in target_names]

    root_errors = {}
    for target_name, target_root in target_roots:
        error = ensure_target_root(target_root, args.dry_run)
        if error:
            root_errors[target_name] = error

    results = []
    for target_name, target_root in target_roots:
        print()
        print("目标（%s）：%s" % (target_name, target_root))
        if args.dry_run and not path_exists(target_root):
            print("  （目标目录不存在，实际安装时会创建）")

        if target_name in root_errors:
            error = root_errors[target_name]
            print("  [失败] %s" % error)
            for engine in selected:
                results.append((engine.name, target_name, "fail", error))
            continue

        for engine in selected:
            if args.dry_run:
                status, message = plan_one(engine, target_root, args.link, args.force)
            else:
                status, message = install_one(engine, target_root, args.link, args.force)
            results.append((engine.name, target_name, status, message))
            print("  [%s] %s：%s" % (
                STATUS_LABELS.get(status, status),
                engine.name,
                message,
            ))

    success_count, skip_count, fail_count, plan_count = print_summary(
        results, len(selected), target_names, args.dry_run
    )

    if args.dry_run:
        if plan_count > 0:
            return 0
        if fail_count > 0:
            return 1
        return 0
    if success_count > 0:
        return 0
    if fail_count > 0:
        return 1
    # 全部跳过：目标已经存在，视为没有需要做的事，返回 0。
    return 0


if __name__ == "__main__":
    sys.exit(main())
