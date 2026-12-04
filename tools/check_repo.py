#!/usr/bin/env python3
"""发布前检查：密钥、本机路径和可选的私有词。

公开仓库本身不包含私有模式。要检查与本机有关的路径或无关词汇，可以创建：

    private_patterns.local.txt   每行一个正则表达式
    terms.local.txt              每行一个字面词

默认从 tools/ 目录读取。要放在仓库之外，设置 CHECK_REPO_LOCAL_DIR：

    $env:CHECK_REPO_LOCAL_DIR = "D:/private/doc-i18n-tools"
    python tools/check_repo.py

以 # 开头的行会被忽略。扫描时跳过 .local.txt 文件，避免它们报告自己。

脚本可在任意目录运行：

    python tools/check_repo.py

发现问题时退出码为 1。
"""

from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "build",
    "dist",
    ".pytest_cache",
    ".mypy_cache",
}
SKIP_FILES = {"tools/check_repo.py"}
LOCAL_SUFFIX = ".local.txt"
LOCAL_DIR = os.environ.get("CHECK_REPO_LOCAL_DIR") or os.path.join(ROOT, "tools")

SECRET_JSON = re.compile(
    r'(?i)"(api[_-]?key|secret|token|password|appid)"\s*:\s*"([^"]*)"'
)
SECRET_INI = re.compile(
    r"(?im)^\s*(api[_-]?key|apikey|secret|token|password|appid)\s*=\s*(\S+)"
)
LOCAL_PATH = re.compile(r"(?i)(C:\\Users\\|OneDrive[\\/])")
PLACEHOLDER_VALUES = {
    "",
    "...",
    "YOUR_API_KEY",
    "YOUR_APPID",
    "touristappid",
    "wx0000000000000000",
    "your-appid",
}
CONFIG_EXT = {".ini", ".cfg", ".conf", ".env", ".properties", ".toml"}

BINARY_EXT = {
    ".exe",
    ".dll",
    ".pdb",
    ".gguf",
    ".onnx",
    ".bin",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".zip",
    ".7z",
    ".rar",
    ".mp3",
    ".mp4",
    ".wav",
}
MAX_BYTES = 1024 * 1024


def load_lines(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8") as handle:
            return [
                line.strip()
                for line in handle
                if line.strip() and not line.lstrip().startswith("#")
            ]
    except OSError:
        return []


def load_private_checks() -> tuple[list[re.Pattern[str]], list[re.Pattern[str]]]:
    patterns: list[re.Pattern[str]] = []
    for pattern in load_lines(os.path.join(LOCAL_DIR, "private_patterns.local.txt")):
        try:
            patterns.append(re.compile(pattern, re.I))
        except re.error as exc:
            print(f"警告：私有模式无效 {pattern!r}：{exc}")

    terms: list[re.Pattern[str]] = []
    for term in load_lines(os.path.join(LOCAL_DIR, "terms.local.txt")):
        if term.isascii():
            terms.append(re.compile(r"\b" + re.escape(term) + r"\b", re.I))
        else:
            terms.append(re.compile(re.escape(term), re.I))
    return patterns, terms


def main() -> int:
    private_patterns, terms = load_private_checks()
    hits: list[tuple[str, int, str, str]] = []

    def add(rel: str, lineno: int, kind: str, detail: str) -> None:
        hits.append((rel, lineno, kind, detail))

    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        for name in filenames:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            if rel in SKIP_FILES or rel.endswith(LOCAL_SUFFIX):
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext in BINARY_EXT:
                add(rel, 0, "binary", ext)
                continue
            if size > MAX_BYTES:
                add(rel, 0, "large", f"{size} bytes")
                continue
            try:
                with open(path, encoding="utf-8", errors="ignore") as handle:
                    lines = handle.read().splitlines()
            except OSError:
                continue
            for lineno, line in enumerate(lines, 1):
                match = SECRET_JSON.search(line)
                if (
                    match
                    and match.group(2).strip() not in PLACEHOLDER_VALUES
                    and not match.group(2).strip().lower().startswith(("http://", "https://"))
                ):
                    add(rel, lineno, "secret", line.strip()[:140])
                if ext in CONFIG_EXT:
                    match = SECRET_INI.search(line)
                    if match and match.group(2).strip() not in PLACEHOLDER_VALUES:
                        add(rel, lineno, "secret", line.strip()[:140])
                if LOCAL_PATH.search(line):
                    add(rel, lineno, "local-path", line.strip()[:140])
                if any(pattern.search(line) for pattern in private_patterns):
                    add(rel, lineno, "private-pattern", line.strip()[:140])
                if any(term.search(line) for term in terms):
                    add(rel, lineno, "private-term", line.strip()[:140])

    if hits:
        for rel, lineno, kind, detail in hits:
            print(f"{rel}:{lineno}: [{kind}] {detail}")
        print(f"\n发现 {len(hits)} 个问题")
        return 1

    if not private_patterns and not terms:
        print("OK：没有发现密钥或通用本机路径。")
        print("未找到私有模式/词表文件，相关检查已跳过。")
    else:
        print("OK：没有发现密钥、本机路径或私有词。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
