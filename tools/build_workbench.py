#!/usr/bin/env python3
"""Build a public, static catalog for the private-by-default writing workbench."""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "workbench" / "engines.json"

GROUPS = {
    "个人笔法": {
        "acheng-writing", "jinyong-writing", "lijuan-writing", "luxun-writing",
        "mao-writing", "sushi-writing", "wangxiaobo-writing", "wangzengqi-writing",
        "yuhua-writing", "zhangailing-writing",
    },
    "媒体与报道": {"feature-writing", "sanlian-writing"},
    "评论与说理": {"guanfang-writing", "zhexuan-writing"},
    "公文": {"gongwen-writing"},
    "口语与短体": {"standup-writing", "versailles-writing"},
}


def parse_frontmatter(text: str, path: Path) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{path}: missing YAML frontmatter")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError(f"{path}: unterminated YAML frontmatter") from None

    metadata: dict[str, str] = {}
    i = 1
    while i < end:
        line = lines[i]
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not match:
            i += 1
            continue
        key, value = match.groups()
        if value in ("|", ">", "|-", ">-"):
            block = []
            i += 1
            while i < end and (not lines[i].strip() or lines[i].startswith((" ", "\t"))):
                block.append(lines[i].strip())
                i += 1
            metadata[key] = "\n".join(item for item in block if item).strip()
            continue
        metadata[key] = value.strip().strip("\"'")
        i += 1
    return metadata, "\n".join(lines[end + 1:])


def section(body: str, heading: str) -> str:
    lines = body.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == f"## {heading}":
            start = i + 1
            break
    if start is None:
        return ""
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[start:end]).strip()


def build_catalog(root: Path = ROOT) -> list[dict[str, str]]:
    engines_dir = root / "engines"
    catalog = []
    for skill_path in sorted(engines_dir.glob("*-writing/SKILL.md")):
        engine_id = skill_path.parent.name
        text = skill_path.read_text(encoding="utf-8")
        metadata, body = parse_frontmatter(text, skill_path)
        if metadata.get("name") != engine_id:
            raise ValueError(f"{skill_path}: frontmatter name must equal directory name")
        description = metadata.get("description", "").strip()
        boundary = section(body, "能力边界")
        title_match = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
        title = title_match.group(1).strip() if title_match else engine_id
        if not description or not boundary:
            raise ValueError(f"{skill_path}: missing description or 能力边界 section")
        category = next((label for label, names in GROUPS.items() if engine_id in names), None)
        if category is None:
            raise ValueError(f"{engine_id}: missing category mapping")
        catalog.append({
            "id": engine_id,
            "title": title,
            "category": category,
            "description": description,
            "boundary": boundary,
        })
    if not catalog:
        raise ValueError(f"no engines found under {engines_dir}")
    return catalog


def write_catalog(root: Path = ROOT, output: Path | None = None) -> Path:
    destination = output or (root / "docs" / "workbench" / "engines.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    catalog = build_catalog(root)
    destination.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def write_review_assets(root: Path = ROOT, output_dir: Path | None = None) -> tuple[Path, Path]:
    """Build the browser reviewer from the canonical Python-derived diagnostics."""
    destination = output_dir or (root / "docs" / "workbench")
    destination.mkdir(parents=True, exist_ok=True)
    tools_dir = root / "tools"
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))
    import build_mirror  # noqa: E402

    consts, data = build_mirror.build_data()
    bundle = (
        "window.MIRROR_DATA=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
        + "window.MIRROR_CONST=" + json.dumps(consts, ensure_ascii=False, separators=(",", ":")) + ";\n"
    )
    bundle_path = destination / "review-data.js"
    core_path = destination / "mirror-core.js"
    bundle_path.write_text(bundle, encoding="utf-8")
    shutil.copyfile(tools_dir / "mirror-core.js", core_path)
    return bundle_path, core_path


def main() -> None:
    destination = write_catalog()
    bundle, core = write_review_assets()
    print(f"built {destination.relative_to(ROOT)} ({len(build_catalog())} engines)")
    print(f"built {bundle.relative_to(ROOT)} and {core.relative_to(ROOT)} (shared review engine)")


if __name__ == "__main__":
    main()
