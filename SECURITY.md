# 安全

## 报告漏洞

如果你发现能绕过安全闸门的问题（例如：不经确认就写入、绕过环境白名单、黑名单路径被放行、密码或 token 出现在输出/日志里），请**不要**开公开 issue。

请使用 GitHub 仓库的 **Security → Report a vulnerability**（私密报告）提交，写清复现步骤和影响范围（先脱敏）。我们会尽快确认并修复，修复发布前不会公开细节。

## 使用者须知

- `config.json`、`mcp_config.json`、`logs/` 已在 `.gitignore` 里，不要强行提交。
- 不要把生产环境加入 `write_allowed_gateways`。
- 给只需要查数据的人配置只读：`DELIVERYOS_READONLY=1`。
- 定期查看 `logs/audit-*.jsonl`，确认 AI 做过什么。
