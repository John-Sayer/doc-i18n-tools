# doc-i18n-tools

Two small tools for documentation translation, plus a minimal, screen-reader
friendly static site template.

Machine translation is a reference, never the final translation. Line-by-line
MT is especially good at silently dropping paths, commands, URLs, code
identifiers and dates: the sentence reads well, but the literal is gone. This
repository addresses that in two steps:

1. `mt_ref.py` produces a machine translation reference that stays aligned
   line by line with the source, so a human can compare them in any diff tool.
2. `check_tokens.py` verifies after translation that every literal from the
   source still appears in the target. It exits non-zero as soon as one is
   lost, so CI fails before the mistake ships.

## Contents

| Path | Purpose |
|---|---|
| `mt_ref.py` | Line-aligned source/MT reference generator |
| `check_tokens.py` | Checks paths, commands, URLs, code spans and dates |
| `site-template/` | Single-page accessible template, no JavaScript, no external requests |
| `tests/` | End-to-end tests using an in-process fake translation endpoint |
| `tools/check_repo.py` | Pre-publish scan for secrets, local paths and private terms |
| `README.md` | Chinese README |

## Requirements

- Python 3.10 or newer.
- Standard library only; no `pip install`.
- `mt_ref.py` requires `--endpoint` and network access. `check_tokens.py`
  works fully offline.

## Recommended workflow

1. Generate the MT reference with `mt_ref.py`.
2. Translate by hand; use the reference for structure and terminology only.
3. Diff source, reference and translation line by line.
4. Run `check_tokens.py`.
5. Review meaning, tone and formatting.

Do not skip step 4. Missing literals usually do not make a sentence read badly,
so a quick read-through will not catch them.

## mt_ref.py

```bash
python mt_ref.py source.md reference.zh-CN.md --source-lang en --target-lang zh-CN \
  --endpoint "https://translate.googleapis.com/translate_a/t?client=dict-chrome-ex"
```

`--endpoint` is required. The Google URL above is only a testing example; any
compatible `translate_a/t` service works.

The output has exactly the same number of lines as the input, and blank lines
stay blank, so line numbers align in a diff. Newlines are normalized to LF.
A line that fails is written as `<<ERR:reason>>`; the rest of the file is still
produced.

| Option | Meaning |
|---|---|
| `source` / `output` | Source file and reference output file |
| `-s, --source-lang` | Source language code, e.g. `en` |
| `-t, --target-lang` | Target language code, e.g. `zh-CN` |
| `--endpoint` | Translation endpoint; required. For testing, Google or a similar service can be used |
| `--batch-chars` | Maximum characters per request; default 3200 |
| `--timeout` | Request timeout in seconds; default 30 |
| `--retries` | Attempts per batch; default 4 |
| `--backoff` | Retry backoff base in seconds; default 2 |
| `--delay` | Delay between batches in seconds; default 0.25 |
| `--encoding` | File encoding; default UTF-8 |
| `--allow-errors` | Exit 0 even when some lines failed |
| `--quiet` | Suppress the success summary |

Exit codes: `0` all lines translated, `2` bad arguments or file I/O, `3` some
lines failed.

Notes:

- No endpoint is bundled; `--endpoint` is required. For testing, Google or a
  similar service can be used.
- Text is sent to a third party. Do not use an online endpoint for confidential
  documents.
- Line-by-line translation loses cross-line context, so reference quality is
  limited. The value is alignment, not fluency.

## check_tokens.py

### One pair of files

```bash
python check_tokens.py --source docs/zh/guide.md --target docs/en/guide.md
```

### Directory tree and mapping

```bash
python check_tokens.py \
  --source-dir docs/zh \
  --target-dir docs/en \
  --mapping i18n/mapping.tsv
```

The mapping file is UTF-8. Blank lines and lines starting with `#` are ignored.
Each remaining line is either a relative path, or `id<TAB>relative/path`:

```text
# id	relative path
intro	intro.md
install	guide/install.md
```

The id is ignored; it only keeps compatibility with existing workflows. Paths
must stay inside the source and target directories. Absolute paths and `..`
are rejected.

### What is checked

- Inline code: `` `setup.exe` ``
- Windows paths: `C:\Tools\app.ini`
- POSIX paths: `/var/log/app.log` (at least two segments, to limit false positives)
- URLs: `https://example.com/docs`
- ISO dates: `2026-12-05`
- Whole fenced code blocks, with `--fenced-code`

Inline code that is Chinese prose being used as a translation example (such as
`` `示例` ``) is skipped. Chinese file names (such as `` `更新日志.md` ``) are
still checked. Matching is exact and case-sensitive: the complete literal from
the source must appear somewhere in the target text.

| Option | Meaning |
|---|---|
| `--source` / `--target` | Single-file mode |
| `--source-dir` / `--target-dir` / `--mapping` | Tree mode; all three required |
| `--encoding` | Text encoding; default UTF-8 |
| `--min-length` | Ignore shorter tokens; default 3 |
| `--no-dates` | Do not check ISO dates (often localized) |
| `--fenced-code` | Also require whole fenced code blocks to appear verbatim |
| `--ignore` | Skip tokens matching a regex; repeatable |
| `--skip-missing` | Skip missing file pairs instead of failing |
| `--quiet` | Print only the error details; hide per-file passes and the final summary |
| `--json` | Write a JSON report to stdout |

Exit codes: `0` all tokens found, `1` at least one missing, `2` bad arguments
or file I/O. In CI, just use the exit code:

```bash
python check_tokens.py \
  --source-dir docs/zh --target-dir docs/en --mapping i18n/mapping.tsv
```

`--quiet` hides only the per-file passes and the final summary. Missing-token
details are still printed, so CI logs show exactly which literals disappeared.

`--json --quiet` produces a machine-readable report:

```json
{
  "checked": 1,
  "total_missing": 1,
  "files": [
    {
      "path": "intro.md",
      "status": "missing",
      "missing": [
        {"kind": "url", "token": "https://example.com/docs"}
      ]
    }
  ]
}
```

### Limitations

- It only checks verbatim presence. If a translator splits a code span across
  lines, adds spaces or changes case, it is reported as missing. That is
  usually the right outcome, because the formatting also needs fixing.
- Localized dates should be excluded with `--no-dates` or `--ignore`.
- If comments inside fenced code blocks are translated, `--fenced-code` will
  report them; check only inline code in that case.
- It cannot judge semantic correctness. It only protects literals.

## site-template

`site-template/index.html` is a single-page starting point: skip link, semantic
landmarks, visible focus, light/dark contrast, keyboard-scrollable code block.
It uses HTML and CSS only, with no JavaScript, cookies, analytics or external
requests. It contains no real site name, domain, registration number or contact
details.

Copy it and replace every string marked “（示例）”. See
`site-template/README.md` for details and multi-page notes (in Chinese).

## Tests

```bash
python -m py_compile mt_ref.py check_tokens.py tools/check_repo.py \
  tests/test_mt_ref.py tests/test_check_tokens.py
python -m unittest discover -s tests -v
```

`tests/test_mt_ref.py` patches the translation request with an in-process fake
endpoint and verifies blank-line preservation, line alignment, batching, CRLF
normalization and the failure exit code. `tests/test_check_tokens.py` uses
constructed Chinese/English files to verify that dropped URLs, POSIX paths and
dates are reported, while Chinese example phrases are not false positives.

## Pre-publish check

```bash
python tools/check_repo.py
```

It scans for secrets, Windows user-profile paths, OneDrive and similar local
paths. To check private terms, create `private_patterns.local.txt` and
`terms.local.txt` under `tools/`, or set `CHECK_REPO_LOCAL_DIR` to a directory
outside the repository. These files are never committed.

## License

Apache License 2.0. See `LICENSE` and `NOTICE`.
