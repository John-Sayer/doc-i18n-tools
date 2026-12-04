#!/usr/bin/env python3
"""check_tokens.py 的端到端测试：构造中英文件，确认能抓出被译丢的字面量。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "check_tokens.py"
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")

SOURCE = """# 安装说明

运行 `setup.exe`，然后打开 https://example.com/docs 查看说明。

日志写到 /var/log/app.log，配置在 C:\\Tools\\App\\config.ini。

发布日期：2026-12-05。

这段中文代码 `示例` 不应被当成字面量。
"""

TARGET_BROKEN = """# Installation

Run setup.exe, then open the documentation page.

Logs go to the log file, and the config lives in C:\\Tools\\App\\config.ini.

Release date: December 5, 2026.

This Chinese code `示例` is not a literal token.
"""

TARGET_OK = """# Installation

Run `setup.exe`, then open https://example.com/docs.

Logs go to /var/log/app.log, and the config lives in C:\\Tools\\App\\config.ini.

Release date: 2026-12-05.

This Chinese code `示例` is not a literal token.
"""


class CheckTokensTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.dir = Path(self.tempdir.name)

    def run_tool(self, *args: object) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=ENV,
        )

    def write(self, name: str, text: str) -> Path:
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_single_file_reports_missing_tokens(self) -> None:
        source = self.write("zh.md", SOURCE)
        target = self.write("en.md", TARGET_BROKEN)

        result = self.run_tool("--source", source, "--target", target)

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("[缺失]", result.stdout)
        self.assertIn("https://example.com/docs", result.stdout)
        self.assertIn("/var/log/app.log", result.stdout)
        self.assertIn("2026-12-05", result.stdout)
        self.assertNotIn("setup.exe\n", result.stdout)
        self.assertNotIn("C:\\Tools\\App\\config.ini\n", result.stdout)
        self.assertIn("合计缺失 3 项", result.stdout)

    def test_single_file_passes_when_tokens_survive(self) -> None:
        source = self.write("zh.md", SOURCE)
        target = self.write("en.md", TARGET_OK)

        result = self.run_tool("--source", source, "--target", target)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[通过]", result.stdout)

    def test_markdown_url_with_punctuation_passes(self) -> None:
        source = self.write(
            "zh.md",
            "说明见 [文档](https://example.com/docs)。\n",
        )
        target = self.write(
            "en.md",
            "See [docs](https://example.com/docs).\n",
        )

        result = self.run_tool("--source", source, "--target", target)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_no_dates_skips_date_tokens(self) -> None:
        source = self.write("zh.md", SOURCE)
        target = self.write("en.md", TARGET_BROKEN)

        result = self.run_tool("--source", source, "--target", target, "--no-dates")

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn("2026-12-05", result.stdout)
        self.assertIn("合计缺失 2 项", result.stdout)

    def test_json_report(self) -> None:
        source = self.write("zh.md", SOURCE)
        target = self.write("en.md", TARGET_BROKEN)

        result = self.run_tool(
            "--source", source, "--target", target, "--json", "--quiet"
        )

        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["total_missing"], 3)
        self.assertEqual(report["checked"], 1)
        missing = {entry["token"] for entry in report["files"][0]["missing"]}
        self.assertEqual(
            missing,
            {"https://example.com/docs", "/var/log/app.log", "2026-12-05"},
        )

    def test_quiet_still_reports_missing_tokens(self) -> None:
        source = self.write("zh.md", SOURCE)
        target = self.write("en.md", TARGET_BROKEN)

        result = self.run_tool("--source", source, "--target", target, "--quiet")

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("[缺失]", result.stdout)
        self.assertIn("https://example.com/docs", result.stdout)
        self.assertIn("/var/log/app.log", result.stdout)
        self.assertNotIn("合计缺失", result.stdout)

    def test_quiet_passes_silently(self) -> None:
        source = self.write("zh.md", SOURCE)
        target = self.write("en.md", TARGET_OK)

        result = self.run_tool("--source", source, "--target", target, "--quiet")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_mapping_mode(self) -> None:
        source_dir = self.dir / "zh"
        target_dir = self.dir / "en"
        self.write("zh/intro.md", SOURCE)
        self.write("en/intro.md", TARGET_BROKEN)
        self.write("zh/good.md", "Run `tool --help`.\n")
        self.write("en/good.md", "Run `tool --help`.\n")
        mapping = self.write(
            "mapping.tsv",
            "# 编号\t相对路径\n\nintro\tintro.md\ngood\tgood.md\n",
        )

        result = self.run_tool(
            "--source-dir",
            source_dir,
            "--target-dir",
            target_dir,
            "--mapping",
            mapping,
        )

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("[缺失] intro.md", result.stdout)
        self.assertIn("[通过] good.md", result.stdout)
        self.assertIn("检查 2 个文件", result.stdout)

    def test_mapping_rejects_parent_traversal(self) -> None:
        source_dir = self.dir / "zh"
        target_dir = self.dir / "en"
        source_dir.mkdir()
        target_dir.mkdir()
        mapping = self.write("mapping.tsv", "../outside.md\n")

        result = self.run_tool(
            "--source-dir",
            source_dir,
            "--target-dir",
            target_dir,
            "--mapping",
            mapping,
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("相对路径", result.stderr)

    def test_mapping_rejects_rooted_path(self) -> None:
        source_dir = self.dir / "zh"
        target_dir = self.dir / "en"
        source_dir.mkdir()
        target_dir.mkdir()
        mapping = self.write("mapping.tsv", "/etc/passwd\n")

        result = self.run_tool(
            "--source-dir",
            source_dir,
            "--target-dir",
            target_dir,
            "--mapping",
            mapping,
        )

        self.assertEqual(result.returncode, 2)
        self.assertIn("相对路径", result.stderr)

    def test_missing_pair_is_an_error_unless_skipped(self) -> None:
        source = self.write("zh.md", SOURCE)
        target = self.dir / "missing.md"

        result = self.run_tool("--source", source, "--target", target)
        self.assertEqual(result.returncode, 2)

        result = self.run_tool(
            "--source", source, "--target", target, "--skip-missing"
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[跳过]", result.stdout)


if __name__ == "__main__":
    unittest.main()
