#!/usr/bin/env python3
"""生成按行对齐的机器翻译参考稿。

逐行翻译输入文件，输出文件的行数与输入完全一致，空行保持为空，便于用
任意 diff 工具逐行对照原文和机翻参考。

典型用法：

    python mt_ref.py guide.en.md guide.zh-CN.ref.md \\
        --source-lang en --target-lang zh-CN

必须用 --endpoint 指定翻译接口；默认不内置任何端点。测试时可以用 Google
或类似服务。文本会发送给第三方，机密材料不要使用在线接口。

退出码：
    0  全部行翻译成功
    2  参数错误或文件读写失败
    3  部分行翻译失败（输出文件里留有错误标记）
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request

ERROR_PREFIX = "<<ERR:"
USER_AGENT = "doc-i18n-tools/1.0"


def _single_line(text: str) -> str:
    """把接口可能带回的换行压成空格，保证一行进、一行出。"""
    return text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def _normalize_response(data: object, expected: int) -> list[str] | None:
    """把接口返回整理成字符串列表；结构不符时返回 None。"""
    if not isinstance(data, list) or len(data) != expected:
        return None
    result: list[str] = []
    for item in data:
        if isinstance(item, str):
            result.append(_single_line(item))
        elif isinstance(item, list) and item and isinstance(item[0], str):
            result.append(_single_line(item[0]))
        else:
            return None
    return result


def translate_batch(
    lines: list[str],
    source_lang: str,
    target_lang: str,
    endpoint: str,
    timeout: float = 30.0,
    retries: int = 4,
    backoff: float = 2.0,
) -> list[str]:
    """翻译一批行。返回列表的长度始终等于 len(lines)。"""
    params = [
        ("sl", source_lang),
        ("tl", target_lang),
    ]
    params.extend(("q", line) for line in lines)
    separator = "&" if "?" in endpoint else "?"
    url = endpoint + separator + urllib.parse.urlencode(params)

    last_error = "未知错误"
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            result = _normalize_response(data, len(lines))
            if result is not None:
                return result
            last_error = "返回结构不符合预期"
        except Exception as exc:  # 网络、JSON、HTTP、编码错误都按一次失败处理
            last_error = " ".join(str(exc).split())[:200] or exc.__class__.__name__
        if attempt < retries - 1 and backoff > 0:
            time.sleep(backoff * (attempt + 1))

    marker = ERROR_PREFIX + last_error + ">>"
    return [marker] * len(lines)


def translate_lines(
    lines: list[str],
    source_lang: str,
    target_lang: str,
    endpoint: str,
    batch_chars: int = 3200,
    timeout: float = 30.0,
    retries: int = 4,
    backoff: float = 2.0,
    delay: float = 0.25,
) -> list[str]:
    """翻译所有非空行，并保持每一行原来的位置。"""
    output = list(lines)
    batch: list[str] = []
    positions: list[int] = []
    batch_size = 0

    def flush() -> None:
        nonlocal batch, positions, batch_size
        if not batch:
            return
        result = translate_batch(
            batch,
            source_lang,
            target_lang,
            endpoint=endpoint,
            timeout=timeout,
            retries=retries,
            backoff=backoff,
        )
        if len(result) != len(batch):
            result = [
                translate_batch(
                    [line],
                    source_lang,
                    target_lang,
                    endpoint=endpoint,
                    timeout=timeout,
                    retries=retries,
                    backoff=backoff,
                )[0]
                for line in batch
            ]
        for position, text in zip(positions, result):
            output[position] = text
        batch, positions, batch_size = [], [], 0
        if delay > 0:
            time.sleep(delay)

    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if batch and batch_size + len(line) + 1 > batch_chars:
            flush()
        batch.append(line)
        positions.append(index)
        batch_size += len(line) + 1

    flush()
    return output


def count_failures(source_lines: list[str], output_lines: list[str]) -> int:
    return sum(
        1
        for source, output in zip(source_lines, output_lines)
        if source.strip() and output.startswith(ERROR_PREFIX)
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="生成按行对齐的机器翻译参考稿。",
        epilog="退出码 3 表示输出文件中含有 <<ERR:...>> 错误标记。",
    )
    parser.add_argument("source", help="原文文件（默认 UTF-8）")
    parser.add_argument("output", help="要写入的参考稿文件")
    parser.add_argument("-s", "--source-lang", required=True, help="源语言代码，例如 en")
    parser.add_argument("-t", "--target-lang", required=True, help="目标语言代码，例如 zh-CN")
    parser.add_argument(
        "--endpoint",
        required=True,
        help="翻译接口地址（必填；测试可用 Google 或类似服务）",
    )
    parser.add_argument(
        "--batch-chars",
        type=int,
        default=3200,
        help="单次请求的最大字符数（默认：3200）",
    )
    parser.add_argument("--timeout", type=float, default=30.0, help="单次请求超时秒数")
    parser.add_argument("--retries", type=int, default=4, help="每批最多尝试次数（默认：4）")
    parser.add_argument(
        "--backoff",
        type=float,
        default=2.0,
        help="重试等待基数，乘以第几次尝试（默认：2 秒）",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.25,
        help="批次之间的等待秒数（默认：0.25）",
    )
    parser.add_argument("--encoding", default="utf-8", help="文件编码（默认：utf-8）")
    parser.add_argument(
        "--allow-errors",
        action="store_true",
        help="即使有行翻译失败也返回 0",
    )
    parser.add_argument("--quiet", action="store_true", help="成功时不打印摘要")
    args = parser.parse_args(argv)
    if args.batch_chars < 1:
        parser.error("--batch-chars 不能小于 1")
    if args.retries < 1:
        parser.error("--retries 不能小于 1")
    if args.timeout <= 0:
        parser.error("--timeout 必须大于 0")
    if args.backoff < 0:
        parser.error("--backoff 不能为负数")
    if args.delay < 0:
        parser.error("--delay 不能为负数")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        with open(args.source, encoding=args.encoding) as handle:
            text = handle.read()
    except (OSError, UnicodeError) as exc:
        print(f"错误：无法读取 {args.source}：{exc}", file=sys.stderr)
        return 2

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    source_lines = text.split("\n")
    output_lines = translate_lines(
        source_lines,
        args.source_lang,
        args.target_lang,
        endpoint=args.endpoint,
        batch_chars=args.batch_chars,
        timeout=args.timeout,
        retries=args.retries,
        backoff=args.backoff,
        delay=args.delay,
    )

    try:
        with open(args.output, "w", encoding=args.encoding, newline="\n") as handle:
            handle.write("\n".join(output_lines))
    except (OSError, UnicodeError) as exc:
        print(f"错误：无法写入 {args.output}：{exc}", file=sys.stderr)
        return 2

    failures = count_failures(source_lines, output_lines)
    if failures:
        print(
            f"警告：{failures} 行翻译失败，错误标记已写入 {args.output}",
            file=sys.stderr,
        )
        if not args.allow_errors:
            return 3
    elif not args.quiet:
        print(f"已写入 {len(output_lines)} 行：{args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
