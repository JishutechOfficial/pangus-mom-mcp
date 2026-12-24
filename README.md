# 盘古 MOM MCP（pangus-mom-mcp）

让 Claude、Cursor、WorkBuddy、Cherry Studio 等任何支持 MCP 的 AI，**安全地**查询和操作盘古 MOM（IMS V6）：查业务表、读事件日志、按场景包做前置检查和执行、报错自动查解法。

> 非官方项目，与盘古 MOM 原厂无隶属关系，见 [NOTICE.md](NOTICE.md)。只建议在**培训 / 测试环境**使用写入能力。

当前版本：**v1.1.0**（变更见 [CHANGELOG.md](CHANGELOG.md)）

## 为什么做这个

实施顾问每天在做三件事：查数据、按步骤操作、看报错找原因。这个 MCP 把三件事交给 AI，同时守住三条底线：

- **默认安全**：写操作必须先出计划、人确认后才执行；只有白名单里的测试环境能写；组织策略、角色权限等全局开关永远不碰；删除/反审核默认拒绝。
- **不信 code=0**：每个写步骤做「返回码 + 事件码 + 业务表回读」三重确认，没有证据就标「未验证」。
- **知识可共建**：场景包、报错码手册都是 Markdown + JSON，同行可以一包一包贡献（见 [CONTRIBUTING.md](CONTRIBUTING.md)）。

## 特点

- 零依赖：只要 Python 3.8+，不用装 `mcp` 包，离线、内网、客户电脑都能跑。
- 15 个工具（含配置向导 pangus_setup、知识库草稿 pangus_kb_draft），统一返回 `ok / status / summary / data / error{code,message,cause,fix,ref} / next_steps / risk / evidence / meta`，任何模型读这几个字段就知道下一步。
- 自带离线评测：本机假网关 + 真实 stdio 协议，55 项契约测试，不连任何系统。

## 工具一览

| 组 | 工具 | 作用 | 连系统 | 风险 |
|---|---|---|---|---|
| 知识 | `pangus_search_kb` / `pangus_read_kb` | 知识库搜索、读文档（不能越出知识库目录） | 否 | 只读 |
| 知识 | `pangus_lookup_error` | 报错原文/报错码 → 根因、处置、出处 | 否 | 只读 |
| 知识 | `pangus_find_menu` | 菜单名/编码 → menu_code、表名、PDA 接口 | 否 | 只读 |
| 知识 | `pangus_list_scenarios` / `pangus_get_scenario` | 场景包及执行规格 | 否 | 只读 |
| 只读 | `pangus_env_status` | 当前环境、模式、能否写、登录测试 | 是 | 只读 |
| 只读 | `pangus_query` | 查任意业务表，失败不当成 0 行 | 是 | 只读 |
| 只读 | `pangus_recent_events` | 倒序读事件日志 | 是 | 只读 |
| 只读 | `pangus_check_scenario` | 只跑场景包的前置检查步骤 | 是 | 只读 |
| 写 | `pangus_run_scenario` | 按场景包执行，逐步三重回读，失败即停 | 是 | 需确认 |
| 写 | `pangus_call_api` | 调单个业务接口 + 事件/业务表回读 | 是 | 按路径分级，需确认 |
| 写 | `pangus_pda_flow` | 驱动 PDA 步骤机（字段 / 取表 / 应答确认框） | 是 | 按路径分级，需确认 |

## 快速开始

```powershell
git clone https://github.com/JishutechOfficial/pangus-mom-mcp.git
cd pangus-mom-mcp
python -X utf8 evals/run_evals.py --offline     # 先跑离线自测，应显示 55/55 通过
```

连真实环境（只做你自己有权访问的培训/测试环境）：

1. 按下面任一客户端接入（所有平台都是同一条命令）。
2. 对 AI 说「打开盘古配置向导」，AI 会调用 `pangus_setup`，在你的浏览器里打开本机配置页；也可以双击 `scripts/setup.cmd`（macOS / Linux 运行 `scripts/setup.sh`）。
3. 在页面里填网关地址、账号、密码、环境名称，点保存，页面会自动测试一次登录。网关地址从 `http://<WEB地址>/serviceConfig.js` 的 `baseUrl` 复制，不要猜端口。

**只填一次**：配置存在 `~/.jishutech/mcp.json`，密码存进系统凭据管理器（Windows 凭据管理器 / macOS 钥匙串），Claude、Cursor、Cherry Studio 等所有客户端里的这个 MCP 都读同一份，换客户端不用再填。保存后下一次调用工具就生效，不用重启客户端。

**写入默认关闭**：配置页的「安全模式」默认是只读。要在测试环境写入，选「可写，每次写入需确认」，再把测试环境的 `主机:端口` 填进「允许写入的网关」。

旧方式仍然可用：`config.json`、`mcp_config.json` 和环境变量 `PANGU_GW / PANGU_USER / PANGU_PASS`。优先级是 环境变量 > 配置向导 > `config.json`；配置页会标出哪些项被环境变量覆盖。

页面打不开时用命令行版：`python server.py --setup-cli`；查看状态：`python server.py --setup --status`。

## 接入各平台

完整说明见 **[docs/INSTALL.md](docs/INSTALL.md)**：中美用户量前 5 的 AI 平台（豆包、千问、DeepSeek、腾讯元宝、Kimi；ChatGPT、Gemini、Meta AI、Claude、Microsoft Copilot）逐个写明能否接入、在哪里配置、怎么写；不支持的给出替代方式。另有开发者工具（Claude Code、Cursor、VS Code、Windsurf、Gemini CLI、Trae、通义灵码、Dify、扣子）和通用客户端（Cherry Studio、Chatbox）。

本机接入用 stdio，所有平台填的都是同一条命令：

```json
{
  "mcpServers": {
    "pangus-mom": {
      "command": "python",
      "args": ["-X", "utf8", "C:\\DEMO\\pangus-mom-mcp\\server.py"]
    }
  }
}
```

Claude Code 一行搞定：

```powershell
claude mcp add pangus-mom -- python -X utf8 "C:\DEMO\pangus-mom-mcp\server.py"
```

**远程使用（v1.1.0 起）**：除本机 stdio 外也可以用 HTTP 方式运行（`--http`），部署到能访问盘古网关的机器上，手机、网页版 Claude 也能连。见 **[docs/REMOTE.md](docs/REMOTE.md)**。

## 安全模型

| 规则 | 怎么实现 |
|---|---|
| 写操作默认要确认 | 写工具第一次只返回计划和一次性 `confirm_token`（默认 10 分钟有效、参数必须一致）；用户同意后带 token 再调才执行 |
| 可配置只读 | `mcp_config.json` 里 `"mode": "readonly"`，或环境变量 `DELIVERYOS_READONLY=1` |
| 只在测试环境写 | 当前网关必须在 `write_allowed_gateways` 白名单里，否则所有写操作拒绝 |
| 不改全局开关 | 组织策略、工艺段策略、收料策略、用户/角色/权限、系统参数 → 路径或菜单命中即拒绝 |
| 高风险默认关 | 删除、反审核、作废、关闭、重置、初始化类路径默认拒绝（`allow_high_risk`） |
| 密码不外泄 | 只在内存里读 `config.json` / 环境变量；输出、审计日志、报告都会抹掉密码；不返回 access_token |
| 留痕 | 每次调用写 `logs/audit-YYYYMMDD.jsonl`（参数已脱敏）；场景执行报告在 `logs/reports/` |

改 `mode`、白名单、`allow_high_risk` 只能由人改，AI 不应替改。详细约定见 [docs/CONTRACT.md](docs/CONTRACT.md)。

## 推荐工作流

1. `pangus_env_status` 看环境和能否写。
2. 查知识：场景包、菜单、报错。
3. 只读检查：`pangus_check_scenario` / `pangus_query`，记下 `pangus_recent_events` 的 `latest_inc`。
4. 写工具出计划 → 人确认 → 带 token 执行。
5. 看 `status`：`done` 才算完成，`unverified` 要再回读。

## 评测

```powershell
python -X utf8 evals/run_evals.py --offline
```

不连任何系统，测协议、统一返回、只读模式、白名单、黑名单、令牌一次性/改参拒绝、三重回读、报错自动查解法、日志无密码。

```powershell
python -X utf8 evals/run_evals.py --live --var org=<组织编码>
```

按 `evals/cases/*.json` 对你配置的环境跑「前置 + 回读断言」。runner 从不带 confirm_token，不会写数据。写类用例分两段：`--phase pre` → 让 AI 按用例 input 完成 → `--phase post`。

## 目录

```
pangus-mom-mcp/
  server.py                 入口
  deliveryos_mcp/           产品无关内核：stdio 协议、统一返回、安全闸门与审计
  pangu/                    盘古产品包：接口客户端、PDA 步骤机、场景执行器、15 个工具
  knowledge/                知识库：场景包、报错码手册、误判对照、菜单表（模板 + 演示示例）
  evals/                    评测器与用例
  docs/CONTRACT.md          产品线 MCP 约定（想给别的系统做同构 MCP 看这里）
  mcp_config.example.json   安全配置模板
  config.example.json       连接配置模板
```

## 路线图

**当前版本 v1.1.0 已包含**：15 个工具（含配置向导 `pangus_setup`、知识库草稿 `pangus_kb_draft`）；安全闸门（只读 / 确认模式、可选的测试环境免确认、环境白名单、黑名单、风险分级、一次性确认令牌）；统一返回格式与审计日志；stdio 与 HTTP 两种接入方式（HTTP 未在第三方平台实测）；场景包、执行规格和评测用例模板及 DEMO 示例；离线评测 55 项；中美主流平台接入文档。

**后续规划（不承诺版本号）**：

- 在测试环境实跑写类用例
- 首批社区场景包：收料、建单投产、上料、报工、入库
- 质检、SMT、注塑、机加场景包
- HTTP 传输：基础版已随 v1.1.0 发布（见 docs/REMOTE.md）；后续补离线评测、在 ChatGPT、Gemini、Dify、扣子等平台实测，多人使用时改为按人登录（OAuth）
- 同一套内核接第二个 ERP / MES 产品包

版本号遵循[语义化版本](https://semver.org/lang/zh-CN/)：兼容的修复和补充只升小版本，不兼容的变更才升主版本号。服务的 `serverInfo.version` 与 README、CHANGELOG 保持一致。

## 贡献

最欢迎的贡献是**一个场景包**：一个说明 md + 一个评测用例 + 脱敏后的回读证据。详见 [CONTRIBUTING.md](CONTRIBUTING.md)。发现安全问题请看 [SECURITY.md](SECURITY.md)，不要直接开公开 issue。

## 许可

[MIT](LICENSE) © JishuTech
