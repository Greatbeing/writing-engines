#!/usr/bin/env python3
"""Headless-browser smoke test for the complete local workbench flow."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def find_chrome() -> str | None:
    for candidate in (
        "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"
    ):
        found = shutil.which(candidate)
        if found:
            return found
    for pattern in (
        "google-chrome*",
        "chromium*",
        "chrome-linux/chrome",
        "chromium-*/chrome-linux/chrome",
        "chromium-*/chrome-linux64/chrome",
    ):
        for base in (Path("/usr/bin"), Path("/opt/google/chrome"), Path.home() / ".cache/ms-playwright"):
            if base.exists():
                candidates = sorted(base.glob(pattern), reverse=True)
                for candidate in candidates:
                    if candidate.is_file():
                        return str(candidate)
    return None


AUTO = r"""
<script>
(async function () {
  const failures = [];
  const waitFor = async (fn, label) => {
    for (let i = 0; i < 100; i++) {
      if (fn()) return;
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    failures.push('timeout: ' + label);
  };
  try {
    await waitFor(() => document.querySelector('.engine'), 'engine catalog loaded');
    const card = document.querySelector('.engine');
    card.click();
    document.getElementById('task').value = '请依据素材写一段克制的城市生活短文。';
    document.getElementById('brand-name').value = '测试团队';
    document.getElementById('brand-voice').value = '具体、克制；不夸大。';
    document.getElementById('brand-terms').value = '读者 → 用户';
    document.getElementById('generate').click();
    const task = document.getElementById('output').value;
    if (!task.includes('测试团队') || !task.includes('用户提供的事实与素材')) failures.push('task bundle/profile missing');

    document.getElementById('draft').value = '周三晚上八点，林师傅把一只蓝色饭盒放在柜台边。林师傅说，今天最后一单还没送到，饭就先凉了。我们不能只看报表上的数字，也要问清楚这些数字从哪里来。';
    document.getElementById('review-draft').click();
    await waitFor(() => document.querySelector('#review-results .review-stats'), 'draft review rendered');
    const notes = document.getElementById('review-notes').value;
    if (!notes.includes('二次修改任务单') || !notes.includes('不要为了降分机械改写')) failures.push('revision notes missing');
    if (document.querySelector('#review-results img, #review-results script')) failures.push('untrusted draft was interpreted as HTML');
    if (!document.getElementById('copy-review').disabled) {
      // Clipboard permissions are intentionally not granted in the smoke test.
    } else failures.push('review copy button not enabled');
  } catch (error) {
    failures.push(String(error));
  }
  document.title = failures.length ? 'WORKBENCH-E2E-FAIL:' + failures.join('|') : 'WORKBENCH-E2E-PASS';
  document.documentElement.dataset.workbenchTest = failures.length ? 'fail' : 'pass';
})();
</script>
"""


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def main() -> int:
    chrome = find_chrome()
    if not chrome:
        print("[skip] 找不到 headless Chrome")
        return 0

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        shutil.copytree(ROOT / "docs/workbench", root / "workbench")
        page = root / "workbench" / "e2e.html"
        source = (root / "workbench" / "index.html").read_text(encoding="utf-8")
        page.write_text(source.replace("</body>", AUTO + "</body>"), encoding="utf-8")

        handler = lambda *args, **kwargs: Handler(*args, directory=str(root), **kwargs)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as profile:
                url = f"http://127.0.0.1:{server.server_port}/workbench/e2e.html"
                command = [
                    chrome, "--headless", "--disable-gpu", "--no-sandbox",
                    "--disable-dev-shm-usage", "--disable-service-worker",
                    "--no-first-run", f"--user-data-dir={profile}",
                    "--window-size=1280,2000", "--virtual-time-budget=10000",
                    "--dump-dom", url,
                ]
                result = subprocess.run(command, capture_output=True, text=True,
                                        encoding="utf-8", errors="replace", timeout=45)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    title = ""
    import re
    match = re.search(r"<title>(.*?)</title>", result.stdout, re.S)
    if match:
        title = match.group(1)
    if result.returncode or "WORKBENCH-E2E-PASS" not in title:
        print("[fail] workbench browser flow failed:", title or "no result title")
        if result.stderr:
            print(result.stderr[-3000:])
        return 1
    print("✓ browser flow passed: choose engine → compose brand-aware brief → review draft → export revision notes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
