# 贡献指南

## 报告问题

在 Issue 中说明：

- Python 版本和操作系统；
- 使用的命令和参数；
- 期望结果、实际结果和完整报错；
- 能复现问题的最小示例；删除私有文档、接口地址和账号信息。

`mt_ref.py` 的 `--endpoint` 如果带有私有令牌或内网地址，不要原样贴出来。

## 提交修改

1. Fork 仓库并从 `main` 创建分支。
2. 保持改动聚焦，一个 PR 解决一个问题。
3. 不引入第三方运行时依赖；工具只使用 Python 标准库。
4. 提交前运行：

```powershell
python -m unittest discover -s tests -v
python tools/check_repo.py
```

5. 在 PR 中说明改动、测试结果和兼容性影响。

## 代码风格

- `mt_ref.py` 保持一行进、一行出，空行位置不变。
- 新增字面量检查规则时，补对应测试，避免把正常中文误报为丢失。
- `site-template/` 继续保持零 JavaScript、零外部资源。
- 不提交 `*.mt-ref.md`、`private/`、`*.local.txt`、缓存或生成产物。

## 许可

提交的贡献按 Apache License 2.0 授权。
