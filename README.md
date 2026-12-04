# doc-i18n-tools

文档翻译用的两个小工具，加一个极简、读屏友好的静态站模板。

机翻只能当参考，不能直接当译文。逐行机翻最容易丢的是路径、命令、URL、代码
标识符和日期：译文读起来通顺，这些字面量却被顺手译掉。这个仓库解决两件事：

1. `mt_ref.py` 生成与原文逐行对齐的机翻参考，方便人工对照；
2. `check_tokens.py` 在译完后自动核对字面量，缺一个就报错，可接入 CI。

## 目录

| 路径 | 用途 |
|---|---|
| `mt_ref.py` | 按行对齐原文和机翻，输出参考稿 |
| `check_tokens.py` | 校验译文中的路径、命令、URL、代码片段、日期 |
| `site-template/` | 单页无障碍静态站模板，零 JavaScript、零外部请求 |
| `tests/` | 两个工具的端到端测试，使用进程内假接口，不访问网络 |
| `tools/check_repo.py` | 发布前检查密钥、本机路径和私有词 |
| `README.en.md` | English README |

## 环境

- Python 3.10 或更高版本；
- 只用标准库，不需要 `pip install`；
- `mt_ref.py` 必须用 `--endpoint` 指定翻译接口，需要网络；`check_tokens.py` 完全离线。

## 推荐流程

1. 用 `mt_ref.py` 生成机翻参考；
2. 人工翻译，机翻只用来理解句子结构和术语；
3. 用 diff 工具逐行对照原文、参考稿和译文；
4. 用 `check_tokens.py` 检查字面量；
5. 人工复核语义、语气和格式。

不要跳过第 4 步。字面量缺失通常不影响句子通顺，读一遍很难发现。

## mt_ref.py

```bash
python mt_ref.py 原文.md 参考.机翻.md --source-lang en --target-lang zh-CN \
  --endpoint "https://translate.googleapis.com/translate_a/t?client=dict-chrome-ex"
```

`--endpoint` 必填；上面只是测试用的 Google 示例，也可以换成其他兼容 `translate_a/t` 的服务。

输出文件与原文行数完全一致，空行仍是空行，行号可以直接对齐。换行统一为
LF。某一行翻译失败时，该行会写成 `<<ERR:原因>>`，其余行照常输出。

| 参数 | 说明 |
|---|---|
| `source` / `output` | 原文文件、参考稿输出文件 |
| `-s, --source-lang` | 源语言代码，例如 `en` |
| `-t, --target-lang` | 目标语言代码，例如 `zh-CN` |
| `--endpoint` | 翻译接口，必填；测试可用 Google 或类似服务 |
| `--batch-chars` | 单次请求最大字符数，默认 3200 |
| `--timeout` | 单次请求超时秒数，默认 30 |
| `--retries` | 每批最多尝试次数，默认 4 |
| `--backoff` | 重试等待基数，默认 2 秒 |
| `--delay` | 批次之间等待秒数，默认 0.25 |
| `--encoding` | 文件编码，默认 UTF-8 |
| `--allow-errors` | 有失败行时仍返回 0 |
| `--quiet` | 成功时不打印摘要 |

退出码：`0` 全部成功；`2` 参数或文件读写错误；`3` 有行翻译失败。

注意：

- 默认不内置翻译接口，`--endpoint` 必须自己填。测试时可以用 Google 或类似服务。
- 文本会发送给第三方。机密文档不要用在线接口。
- 逐行翻译会丢掉跨行上下文，参考稿的句子质量有限；它的价值在行号对齐，
  不在译文质量。

## check_tokens.py

### 单对文件

```bash
python check_tokens.py --source docs/zh/guide.md --target docs/en/guide.md
```

### 目录树加映射

```bash
python check_tokens.py \
  --source-dir docs/zh \
  --target-dir docs/en \
  --mapping i18n/mapping.tsv
```

映射文件是 UTF-8，空行和 `#` 开头的行会被忽略。每行可以只写相对路径，也可以
写成“编号 + Tab + 相对路径”：

```text
# 编号	相对路径
intro	intro.md
install	guide/install.md
```

编号只为兼容已有流程，程序不使用。路径必须是目录内的相对路径，包含 `..` 或
绝对路径会直接报错。

### 检查什么

- 行内代码：`` `setup.exe` ``；
- Windows 路径：`C:\Tools\app.ini`；
- POSIX 路径：`/var/log/app.log`（至少两段，避免误报）；
- URL：`https://example.com/docs`；
- ISO 日期：`2026-12-05`；
- 可选的整段围栏代码块：加 `--fenced-code`。

行内代码如果只是被举例翻译的中文短语（如 `` `示例` ``），会被跳过；中文文件名
（如 `` `更新日志.md` ``）仍会检查。比较方式是原文的完整字面量是否出现在译文
文本中，区分大小写。

| 参数 | 说明 |
|---|---|
| `--source` / `--target` | 单文件模式 |
| `--source-dir` / `--target-dir` / `--mapping` | 目录模式，三者必须同时给出 |
| `--encoding` | 文本编码，默认 UTF-8 |
| `--min-length` | 短于该长度的字面量不检查，默认 3 |
| `--no-dates` | 不检查 ISO 日期（日期常被本地化） |
| `--fenced-code` | 同时要求整段围栏代码块原样出现 |
| `--ignore` | 跳过匹配正则的字面量，可重复 |
| `--skip-missing` | 原文或译文缺失时跳过，不视为错误 |
| `--quiet` | 只输出错误明细，隐藏逐文件通过信息和最后的汇总 |
| `--json` | 向标准输出写 JSON 报告 |

退出码：`0` 全部找到；`1` 有缺失；`2` 参数或文件读写错误。CI 里只要看退出码，
不需要解析输出：

```bash
python check_tokens.py \
  --source-dir docs/zh --target-dir docs/en --mapping i18n/mapping.tsv
```

`--quiet` 只收起逐文件的通过信息和最后的汇总；有缺失时错误清单照常打印，CI 日志里
仍能看到具体缺了哪些字面量。

`--json --quiet` 输出机器可读结果：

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

### 局限

- 只做“原样出现”检查。译文中把代码拆成两行、加了空格或改了大小写，都会算缺失；
  这通常正是需要人工修的地方。
- 日期被本地化时，用 `--no-dates` 跳过，或把日期写进 `--ignore` 正则。
- 围栏代码块里的注释如果被翻译，`--fenced-code` 会报缺失；这种情况下只检查
  行内代码即可。
- 它不能判断译文语义是否正确，只负责字面量不丢。

## site-template

`site-template/index.html` 是单页起点：跳过导航、语义标签、可见焦点、深浅色
对比度、代码块键盘滚动，全部只用 HTML 和 CSS，没有 JavaScript、Cookie、
统计代码或外部请求。模板不含任何真实站点名称、域名、备案号或联系方式。

复制后替换带“（示例）”的文字即可。详细说明和多页站点的改法见
`site-template/README.md`。

## 测试

```bash
python -m py_compile mt_ref.py check_tokens.py tools/check_repo.py \
  tests/test_mt_ref.py tests/test_check_tokens.py
python -m unittest discover -s tests -v
```

`tests/test_mt_ref.py` 用补丁替换翻译请求，在进程内构造假接口，验证空行保留、
行数对齐、分批请求、CRLF 归一化和失败退出码；`tests/test_check_tokens.py` 用
构造的中英文件验证能抓出被译丢的 URL、POSIX 路径和日期，中文示例短语不会误报。

## 发布前检查

```bash
python tools/check_repo.py
```

脚本会扫描密钥、Windows 用户目录、OneDrive 等本机路径。要检查私有词，在
`tools/` 下创建 `private_patterns.local.txt` 和 `terms.local.txt`，或设置
`CHECK_REPO_LOCAL_DIR` 指向仓库外的目录。两类文件都不会被提交。

## 许可

Apache License 2.0，见 `LICENSE` 和 `NOTICE`。
