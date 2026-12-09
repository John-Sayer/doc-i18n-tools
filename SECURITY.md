# 安全策略

## 支持的版本

当前 `main` 分支接收安全修复。

## 报告漏洞

请不要在公开 Issue 中粘贴私有文档、接口地址、令牌或可复现的敏感内容。

优先使用 GitHub 的私密漏洞报告：

https://github.com/John-Sayer/doc-i18n-tools/security/advisories/new

如果该入口不可用，请开一个不含敏感信息的 Issue，说明需要私密渠道。

## 范围

- `mt_ref.py` 的接口地址处理、查询参数构造和重定向行为；
- `check_tokens.py` 的文件读取、路径处理和规则绕过；
- `site-template/` 的 HTML 注入、外部资源或脚本引入；
- 依赖和构建链。

## 不在范围

- 用户自己把私有文档、接口地址或凭据提交到公开仓库；
- 第三方翻译服务自身的服务条款、限流或数据政策。
