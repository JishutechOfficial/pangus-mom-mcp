# 更新记录

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/)，版本号遵循[语义化版本](https://semver.org/lang/zh-CN/)。

## [未发布]

- 新增配置向导：`pangus_setup` 工具 / `scripts/setup.cmd` / `python server.py --setup`，在浏览器打开本机配置页（只监听 127.0.0.1、一次性链接令牌、30 分钟无操作自动关闭），带「测试连接」。命令行版 `--setup-cli`。
- 共享配置：`~/.jishutech/mcp.json` + 系统凭据管理器（Windows 凭据管理器 / macOS 钥匙串 / Secret Service），所有 AI 客户端共用，和金蝶 AI 套件 MCP 共用同一份；纯标准库，不装任何包（`jishu_setup/`）。
- 热重载：保存配置后下一次调用工具即按新配置重建安全闸门、清掉旧令牌，不用重启客户端。
- 安全模式、写入白名单、环境名称可在配置向导里设置，默认只读；优先级 环境变量 > 配置向导 > `config.json` / `mcp_config.json`。
- 配置文件里的模板占位符（如 `<网关主机>`）按「没填」处理，不再拿去登录。
- 工具数 13 → 14。
- 远程 HTTP 方式（Streamable HTTP，`python server.py --http`）：只监听 127.0.0.1，必须设访问令牌 `MCP_HTTP_TOKEN`，支持路径令牌和 `Authorization: Bearer` 请求头，可限制浏览器 Origin；部署方法见 `docs/REMOTE.md`。暂无离线评测用例。
- 接入文档按 HTTP 方式更新：只能连远程地址的平台改为「需 HTTP 方式自部署（未实测）」。

## [v1.0.0] - 2026-11-30

首个版本（MVP）。

- 零依赖 MCP stdio 内核（`deliveryos_mcp/`）：统一返回格式、安全闸门（只读/确认模式、环境白名单、黑名单、风险分级、一次性确认令牌）、审计日志与脱敏。
- 盘古产品包（`pangu/`）：13 个工具，场景执行器，PDA 步骤机驱动。
- 知识库改为配置驱动，自带空白模板与演示示例。
- 离线评测 46 项，评测用例格式与模板。
- 示例数据统一使用 `DEMO_` 占位，不含任何真实环境地址、账号或客户数据。
- 接入文档 `docs/INSTALL.md`：中美用户量前 5 的 AI 平台、开发者工具和通用客户端的接入方式。
