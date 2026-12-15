#!/usr/bin/env python3
"""Regression tests for the generated local-first workbench catalog."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from build_workbench import build_catalog, parse_frontmatter, write_review_assets  # noqa: E402


class WorkbenchCatalogTests(unittest.TestCase):
    def test_catalog_covers_every_engine_and_has_boundary(self):
        catalog = build_catalog(ROOT)
        expected = sorted(path.parent.name for path in (ROOT / "engines").glob("*-writing/SKILL.md"))
        self.assertEqual([row["id"] for row in catalog], expected)
        self.assertEqual(len({row["id"] for row in catalog}), len(catalog))
        self.assertTrue(all(row["title"] and row["description"] and row["boundary"] for row in catalog))
        self.assertEqual({row["category"] for row in catalog}, {
            "个人笔法", "媒体与报道", "评论与说理", "公文", "口语与短体"
        })

    def test_checked_in_json_matches_source_documents(self):
        committed = json.loads((ROOT / "docs/workbench/engines.json").read_text(encoding="utf-8"))
        self.assertEqual(committed, build_catalog(ROOT))

    def test_review_assets_stay_in_sync_with_canonical_diagnostics(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            bundle, core = write_review_assets(ROOT, Path(directory))
            self.assertEqual(bundle.read_bytes(), (ROOT / "docs/workbench/review-data.js").read_bytes())
            self.assertEqual(core.read_bytes(), (ROOT / "docs/workbench/mirror-core.js").read_bytes())
            self.assertEqual(core.read_bytes(), (ROOT / "tools/mirror-core.js").read_bytes())

    def test_parser_handles_block_and_scalar_descriptions(self):
        text = "---\nname: sample-writing\ndescription: |\n  one line\n  second line\nversion: '1'\n---\n# Sample\n"
        metadata, body = parse_frontmatter(text, Path("sample/SKILL.md"))
        self.assertEqual(metadata["name"], "sample-writing")
        self.assertEqual(metadata["description"], "one line\nsecond line")
        self.assertEqual(metadata["version"], "1")
        self.assertIn("# Sample", body)

    def test_workbench_is_local_only_and_has_task_builder_controls(self):
        page = (ROOT / "docs/workbench/index.html").read_text(encoding="utf-8")
        self.assertIn('id="search"', page)
        self.assertIn('id="task"', page)
        self.assertIn('id="facts"', page)
        self.assertIn('id="brand-voice"', page)
        self.assertIn('id="profile-file"', page)
        self.assertIn('id="import-profile"', page)
        self.assertIn('id="export-profile"', page)
        self.assertIn('id="generate"', page)
        self.assertIn('id="draft"', page)
        self.assertIn('id="review-draft"', page)
        self.assertIn('src="./review-data.js"', page)
        self.assertIn('src="./mirror-core.js"', page)
        self.assertIn("fetch('./engines.json'", page)
        self.assertIn("serviceWorker.register('./sw.js')", page)
        self.assertIn('rel="manifest"', page)
        self.assertEqual(page.count("fetch("), 1)
        self.assertNotIn("innerHTML", page)
        self.assertNotIn("localStorage", page)
        self.assertNotIn("XMLHttpRequest", page)
        self.assertNotIn("sendBeacon", page)

    def test_offline_cache_is_limited_to_public_app_shell(self):
        sw = (ROOT / "docs/workbench/sw.js").read_text(encoding="utf-8")
        manifest = json.loads((ROOT / "docs/workbench/manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertIn("./engines.json", sw)
        self.assertIn("./review-data.js", sw)
        self.assertIn("./mirror-core.js", sw)
        self.assertIn("./index.html", sw)
        self.assertIn("request.method !== 'GET'", sw)
        self.assertLess(sw.index("if (!allowed.includes(url.href)) return"), sw.index("event.respondWith"))
        self.assertLess(sw.index("event.respondWith"), sw.index("cache.put(request"))
        self.assertEqual(manifest["scope"], "./")
        self.assertEqual(manifest["start_url"], "./")

    def test_parser_rejects_missing_or_unterminated_frontmatter(self):
        with self.assertRaisesRegex(ValueError, "missing YAML frontmatter"):
            parse_frontmatter("# no metadata", Path("bad.md"))
        with self.assertRaisesRegex(ValueError, "unterminated YAML frontmatter"):
            parse_frontmatter("---\nname: broken", Path("bad.md"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
