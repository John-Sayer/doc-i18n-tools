#!/usr/bin/env python3
"""mt_ref.py 的测试：用假翻译接口验证按行对齐和失败处理。

测试不打开网络端口：补丁替换 urllib.request.urlopen，接口返回在进程内构造。
这样在防火墙、代理或安全软件会重置本机回环连接的机器上也能稳定运行。
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mt_ref  # noqa: E402 - 需要先把仓库根目录加入 sys.path

TRANSLATIONS = {
    "# Install": "# 安装",
    "Run `setup.exe` from C:\\Tools.": "从 C:\\Tools 运行 `setup.exe`。",
    "Open https://example.com/docs for details.": "详情见 https://example.com/docs。",
}


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


def make_urlopen(calls: list[list[str]] | None = None):
    def fake_urlopen(request: object, timeout: float | None = None) -> FakeResponse:
        url = getattr(request, "full_url", str(request))
        query = parse_qs(urlparse(url).query, keep_blank_values=True)
        lines = query.get("q", [])
        if calls is not None:
            calls.append(lines)
        body = json.dumps(
            [TRANSLATIONS.get(line, "ZH:" + line) for line in lines],
            ensure_ascii=False,
        ).encode("utf-8")
        return FakeResponse(body)

    return fake_urlopen


def failing_urlopen(request: object, timeout: float | None = None) -> FakeResponse:
    url = getattr(request, "full_url", str(request))
    raise urllib.error.HTTPError(url, 500, "fake failure", None, None)


class MtRefTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.dir = Path(self.tempdir.name)

    def run_main(self, *args: object, endpoint: str = "http://fake.local/translate") -> tuple[int, str, str]:
        argv = [str(arg) for arg in args]
        if "--endpoint" not in argv:
            argv.extend(["--endpoint", endpoint])
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = mt_ref.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_endpoint_is_required(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            mt_ref.parse_args(["in.md", "out.md", "-s", "en", "-t", "zh-CN"])
        self.assertEqual(caught.exception.code, 2)

    def test_alignment_and_batching(self) -> None:
        calls: list[list[str]] = []
        source = self.dir / "source.md"
        output = self.dir / "reference.md"
        source.write_text(
            "# Install\n"
            "\n"
            "Run `setup.exe` from C:\\Tools.\n"
            "\n"
            "Open https://example.com/docs for details.\n"
            "\n",
            encoding="utf-8",
            newline="\n",
        )

        with mock.patch("urllib.request.urlopen", make_urlopen(calls)):
            code, stdout, stderr = self.run_main(
                source,
                output,
                "--source-lang",
                "en",
                "--target-lang",
                "zh-CN",
                "--batch-chars",
                "20",
                "--delay",
                "0",
                "--backoff",
                "0",
            )

        self.assertEqual(code, 0, stderr)
        expected_lines = [
            "# 安装",
            "",
            "从 C:\\Tools 运行 `setup.exe`。",
            "",
            "详情见 https://example.com/docs。",
            "",
            "",
        ]
        self.assertEqual(output.read_text(encoding="utf-8").split("\n"), expected_lines)
        self.assertGreaterEqual(len(calls), 2)
        self.assertIn("已写入", stdout)

    def test_crlf_input_is_normalized(self) -> None:
        source = self.dir / "crlf.md"
        output = self.dir / "crlf.out.md"
        source.write_bytes("one\r\n\r\ntwo\r\n".encode("utf-8"))

        with mock.patch("urllib.request.urlopen", make_urlopen()):
            code, _, stderr = self.run_main(
                source,
                output,
                "--source-lang",
                "en",
                "--target-lang",
                "zh-CN",
                "--delay",
                "0",
                "--backoff",
                "0",
            )

        self.assertEqual(code, 0, stderr)
        self.assertEqual(output.read_bytes(), "ZH:one\n\nZH:two\n".encode("utf-8"))

    def test_translation_newlines_do_not_break_alignment(self) -> None:
        def fake_urlopen(request: object, timeout: float | None = None) -> FakeResponse:
            url = getattr(request, "full_url", str(request))
            lines = parse_qs(urlparse(url).query, keep_blank_values=True).get("q", [])
            body = json.dumps([line + "\nsecond line" for line in lines], ensure_ascii=False)
            return FakeResponse(body.encode("utf-8"))

        source = self.dir / "source.md"
        output = self.dir / "reference.md"
        source.write_text("Hello\n", encoding="utf-8")

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            code, _, stderr = self.run_main(
                source,
                output,
                "--source-lang",
                "en",
                "--target-lang",
                "zh-CN",
                "--delay",
                "0",
                "--backoff",
                "0",
            )

        self.assertEqual(code, 0, stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), "Hello second line\n")

    def test_failure_exit_code_and_allow_errors(self) -> None:
        source = self.dir / "source.md"
        output = self.dir / "reference.md"
        source.write_text("Hello\n", encoding="utf-8")
        args = (
            source,
            output,
            "--source-lang",
            "en",
            "--target-lang",
            "zh-CN",
            "--retries",
            "1",
            "--backoff",
            "0",
            "--delay",
            "0",
        )

        with mock.patch("urllib.request.urlopen", failing_urlopen):
            code, _, stderr = self.run_main(*args)
        self.assertEqual(code, 3, stderr)
        self.assertTrue(output.read_text(encoding="utf-8").startswith("<<ERR:"))
        self.assertIn("警告", stderr)

        with mock.patch("urllib.request.urlopen", failing_urlopen):
            code, _, stderr = self.run_main(*args, "--allow-errors")
        self.assertEqual(code, 0, stderr)


if __name__ == "__main__":
    unittest.main()
