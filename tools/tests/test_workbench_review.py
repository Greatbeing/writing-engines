#!/usr/bin/env python3
"""Smoke-test the workbench's browser reviewer against every engine profile."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class WorkbenchReviewTests(unittest.TestCase):
    def test_shared_reviewer_scores_each_engine_and_returns_evidence(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the browser-review smoke test")
        sample = (
            "周三晚上八点，林师傅把一只蓝色饭盒放在柜台边。\n"
            "他说，今天最后一单还没送到，饭就先凉了。\n\n"
            "我们不能只看报表上的数字，也要问清楚这些数字从哪里来。"
        )
        script = r"""
          const path = require('path');
          global.window = global;
          require(path.join(process.cwd(), 'docs/workbench/review-data.js'));
          require(path.join(process.cwd(), 'docs/workbench/mirror-core.js'));
          const data = global.MIRROR_DATA;
          const sample = process.argv[1];
          const ids = Object.keys(data.profiles).filter((key) => key !== 'generic');
          const results = [];
          for (const id of ids) {
            const input = {
              profiles: data.profiles,
              familyCount: data.familyCount,
              familyEngines: data.familyEngines,
              sharedFamilies: data.sharedFamilies,
              extraEngines: [id]
            };
            const report = global.MirrorCore.diagnose(sample, input);
            if (!report || !report.scores[id] || !Number.isFinite(report.scores[id].total)) {
              throw new Error('missing or invalid score for ' + id);
            }
            const evidence = global.MirrorCore.lineEvidence(sample, report, 6);
            if (!Array.isArray(evidence)) throw new Error('lineEvidence not an array for ' + id);
            results.push(id);
          }
          process.stdout.write(JSON.stringify({ids: results, chars: sample.replace(/\s/g, '').length}));
        """
        completed = subprocess.run(
            [node, "-e", script, sample], cwd=ROOT, capture_output=True,
            text=True, encoding="utf-8", check=True
        )
        result = json.loads(completed.stdout)
        expected = sorted(
            path.parent.name for path in (ROOT / "engines").glob("*-writing/SKILL.md")
        )
        self.assertEqual(sorted(result["ids"]), expected)
        self.assertGreater(result["chars"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
