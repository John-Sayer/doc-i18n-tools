#!/usr/bin/env python3
"""核对译文中的路径、命令、URL、代码片段等字面量是否与原文一致。

从原文中提取必须原样保留的字面量：

    行内代码       `setup.exe`
    Windows 路径   C:\\Tools\\app.ini
    POSIX 路径     /var/log/app.log
    URL            https://example.com/docs
    ISO 日期       2026-12-05

支持两种模式：

    # 单对文件
    python check_tokens.py --source docs/zh/guide.md --target docs/en/guide.md

    # 目录树 + 映射文件
    python check_tokens.py --source-dir docs/zh --target-dir docs/en \\
        --mapping i18n/mapping.tsv

映射文件为 UTF-8。空行和以 # 开头的行会被忽略。其余每行可以是相对路径，
也可以是“编号<TAB>相对路径”；编号只为兼容已有流程，程序不使用它。路径必须
位于原文目录和译文目录内部。

退出码：
    0  所有字面量都能在译文中找到
    1  至少缺一个字面量
    2  参数错误或文件读写失败
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

INLINE_CODE = re.compile(r"`([^`\n]+)`")
URL = re.compile(r"https?://[^\s`\"'）】|<>，。；：、！？]+", re.IGNORECASE)
WINDOWS_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/][^\s`\"'，。；、）】|<>]+")
# 至少两段，并排除 URL 里的 “//”。
POSIX_PATH = re.compile(r"(?<![\w:/])~?/(?:[\w.@%+-]+/)+[\w.@%+-]+")
ISO_DATE = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
FENCED_BLOCK = re.compile(r"(?ms)^(`{3,}|~{3,})[^\n]*\n(.*?)^\1[ \t]*$")
TRAILING_PUNCTUATION = ".,;:!?)]}"

KIND_LABELS = {
    "inline code": "代码",
    "code block": "代码块",
    "url": "链接",
    "path": "路径",
    "date": "日期",
}


@dataclass(frozen=True)
class Token:
    text: str
    kind: str

    @property
    def display(self) -> str:
        if self.kind == "code block":
            lines = self.text.count("\n") + 1
            first = self.text.split("\n", 1)[0].strip()
            if not first:
                first = "（首行为空）"
            if len(first) > 60:
                first = first[:57] + "..."
            return f"[代码块，{lines} 行] {first}"
        return self.text


def looks_literal(token: str) -> bool:
    """保留技术类字面量，跳过被举例翻译的中文短语。"""
    if re.search(r"[\\/:`]", token):
        return True
    if token.isascii():
        return True
    # 中文文件名也要保留，例如 更新日志.md
    return bool(re.search(r"\.[A-Za-z0-9]{1,8}$", token))


def clean_token(kind: str, token: str) -> str:
    token = token.strip()
    if kind not in {"inline code", "code block"}:
        token = token.rstrip(TRAILING_PUNCTUATION)
    return token


def extract_tokens(
    text: str,
    *,
    include_fenced: bool = False,
    include_dates: bool = True,
    min_length: int = 3,
) -> list[Token]:
    found: dict[str, Token] = {}

    def add(kind: str, raw: str) -> None:
        token = clean_token(kind, raw)
        if len(token) < min_length:
            return
        # 行内代码里可能有被举例翻译的中文短语；整段代码块不做这个过滤。
        if kind == "inline code" and not looks_literal(token):
            return
        found.setdefault(token, Token(token, kind))

    for match in INLINE_CODE.finditer(text):
        add("inline code", match.group(1))
    for match in URL.finditer(text):
        add("url", match.group(0))
    for match in WINDOWS_PATH.finditer(text):
        add("path", match.group(0))
    for match in POSIX_PATH.finditer(text):
        add("path", match.group(0))
    if include_dates:
        for match in ISO_DATE.finditer(text):
            add("date", match.group(0))
    if include_fenced:
        for match in FENCED_BLOCK.finditer(text):
            add("code block", match.group(2))

    return list(found.values())


def read_text(path: Path, encoding: str) -> str:
    with open(path, encoding=encoding) as handle:
        return handle.read()


def read_mapping(path: Path) -> list[tuple[int, str]]:
    entries: list[tuple[int, str]] = []
    text = read_text(path, "utf-8")
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "\t" in line:
            _, rel = line.split("\t", 1)
            rel = rel.strip()
        else:
            rel = line
        entries.append((lineno, rel))
    return entries


def safe_relative(rel: str) -> Path | None:
    if not rel:
        return None
    path = Path(rel)
    # anchor 在 Windows 上也覆盖 "\foo" 和 "C:foo" 这类根相对/盘符相对路径。
    if path.is_absolute() or path.anchor or ".." in path.parts:
        return None
    return path


def compile_ignores(patterns: list[str]) -> list[re.Pattern[str]]:
    compiled: list[re.Pattern[str]] = []
    for pattern in patterns:
        try:
            compiled.append(re.compile(pattern))
        except re.error as exc:
            raise ValueError(f"--ignore 正则无效 {pattern!r}：{exc}") from exc
    return compiled


def check_text(
    source_text: str,
    target_text: str,
    *,
    ignores: list[re.Pattern[str]],
    include_fenced: bool,
    include_dates: bool,
    min_length: int,
) -> list[Token]:
    tokens = extract_tokens(
        source_text,
        include_fenced=include_fenced,
        include_dates=include_dates,
        min_length=min_length,
    )
    return [
        token
        for token in tokens
        if token.text not in target_text
        and not any(pattern.search(token.text) for pattern in ignores)
    ]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="核对路径、命令、URL、代码等字面量在翻译后是否仍然一致。",
    )
    parser.add_argument("--source", type=Path, help="原文文件（单文件模式）")
    parser.add_argument("--target", type=Path, help="译文文件（单文件模式）")
    parser.add_argument("--source-dir", type=Path, help="原文目录（目录模式）")
    parser.add_argument("--target-dir", type=Path, help="译文目录（目录模式）")
    parser.add_argument("--mapping", type=Path, help="映射文件（目录模式）")
    parser.add_argument("--encoding", default="utf-8", help="文本编码（默认：utf-8）")
    parser.add_argument(
        "--min-length",
        type=int,
        default=3,
        help="短于该长度的字面量不检查（默认：3）",
    )
    parser.add_argument(
        "--no-dates",
        action="store_true",
        help="不检查 ISO 日期（日期常被本地化）",
    )
    parser.add_argument(
        "--fenced-code",
        action="store_true",
        help="同时要求整段围栏代码块原样出现",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="REGEX",
        help="跳过匹配该正则的字面量（可重复）",
    )
    parser.add_argument(
        "--skip-missing",
        action="store_true",
        help="原文或译文缺失时跳过该文件，不视为错误",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="只输出错误明细，隐藏逐文件通过信息和最后的汇总",
    )
    parser.add_argument("--json", action="store_true", help="向标准输出写 JSON 报告")
    args = parser.parse_args(argv)

    pair_mode = args.source is not None or args.target is not None
    tree_mode = any(value is not None for value in (args.source_dir, args.target_dir, args.mapping))
    if pair_mode and tree_mode:
        parser.error("--source/--target 与目录模式不能同时使用")
    if pair_mode:
        if args.source is None or args.target is None:
            parser.error("--source 和 --target 必须同时使用")
    elif not tree_mode:
        parser.error("没有输入：请使用 --source/--target 或目录模式")
    elif args.source_dir is None or args.target_dir is None or args.mapping is None:
        parser.error("--source-dir、--target-dir 和 --mapping 必须同时使用")
    if args.min_length < 1:
        parser.error("--min-length 不能小于 1")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        ignores = compile_ignores(args.ignore)
    except ValueError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    results: list[dict[str, object]] = []
    total_missing = 0
    checked = 0

    def run_pair(label: str, source_path: Path, target_path: Path) -> bool:
        nonlocal total_missing, checked
        if not source_path.is_file() or not target_path.is_file():
            message = f"{label} 的原文或译文文件不存在"
            if args.skip_missing:
                results.append({"path": label, "status": "skipped", "missing": []})
                if not args.quiet and not args.json:
                    print(f"[跳过] {label}（{message}）")
                return True
            print(f"错误：{message}", file=sys.stderr)
            return False

        try:
            source_text = read_text(source_path, args.encoding)
            target_text = read_text(target_path, args.encoding)
        except (OSError, UnicodeError) as exc:
            print(f"错误：无法读取 {label}：{exc}", file=sys.stderr)
            return False

        checked += 1
        missing = check_text(
            source_text,
            target_text,
            ignores=ignores,
            include_fenced=args.fenced_code,
            include_dates=not args.no_dates,
            min_length=args.min_length,
        )
        total_missing += len(missing)
        if missing:
            results.append(
                {
                    "path": label,
                    "status": "missing",
                    "missing": [{"kind": token.kind, "token": token.text} for token in missing],
                }
            )
            if not args.json:
                print(f"[缺失] {label}：{len(missing)} 项")
                for token in missing:
                    print(f"    [{KIND_LABELS.get(token.kind, token.kind)}] {token.display}")
        else:
            results.append({"path": label, "status": "ok", "missing": []})
            if not args.quiet and not args.json:
                print(f"[通过] {label}")
        return True

    if args.source is not None and args.target is not None:
        ok = run_pair(f"{args.source} -> {args.target}", args.source, args.target)
        if not ok:
            return 2
    else:
        assert args.source_dir is not None
        assert args.target_dir is not None
        assert args.mapping is not None

        try:
            entries = read_mapping(args.mapping)
        except (OSError, UnicodeError) as exc:
            print(f"错误：无法读取映射文件 {args.mapping}：{exc}", file=sys.stderr)
            return 2
        if not entries:
            print(f"错误：映射文件 {args.mapping} 没有有效条目", file=sys.stderr)
            return 2

        for lineno, rel in entries:
            relative = safe_relative(rel)
            if relative is None:
                print(
                    f"错误：{args.mapping}:{lineno}：路径必须是原文目录内的相对路径，"
                    f"当前为 {rel!r}",
                    file=sys.stderr,
                )
                return 2
            ok = run_pair(
                str(relative).replace("\\", "/"),
                args.source_dir / relative,
                args.target_dir / relative,
            )
            if not ok:
                return 2

    if args.json:
        print(
            json.dumps(
                {
                    "checked": checked,
                    "total_missing": total_missing,
                    "files": results,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    elif not args.quiet:
        print(f"\n合计缺失 {total_missing} 项；检查 {checked} 个文件。")

    return 1 if total_missing else 0


if __name__ == "__main__":
    sys.exit(main())
