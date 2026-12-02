# 各平台接入

本文写的是 **stdio（本机进程）** 接入方式：AI 客户端在你的电脑上启动 `python server.py`，通过标准输入输出通信。v1.0.0 只有这一种方式。
只能连**远程 HTTP / SSE** 地址的平台（ChatGPT、Gemini 网页版、Dify、扣子等），需要用 HTTP 方式自己部署一个 HTTPS 地址，见 [REMOTE.md](REMOTE.md)。HTTP 方式目前在 main 分支、尚未发版，下表中这些平台都还没有实测过。

> 核实日期：2026-12-01。中美各取用户量前 5 的 AI 平台：国内按 QuestMobile 2026 年 8 月月活榜（App + PC 网页合计）；美国按各公司公布或 Sensor Tower 估算的月活（日期见表，口径不同，只作排序参考）。客户端更新很快，入口以你手上的版本为准。标「待核实」的项，是没找到官方文档、只有第三方资料的说法。

## 0. 先准备

1. 安装 Python 3.8 或更高版本，命令行里 `python --version` 能看到版本号。
2. 克隆仓库，记下 `server.py` 的完整路径。下面统一写作 `C:\DEMO\pangus-mom-mcp\server.py`，请换成你自己的路径。
3. 先跑离线自测：`python -X utf8 evals/run_evals.py --offline`，应全部通过。
4. 连真实环境的账号密码**不在任何平台的配置界面里填**：接入后对 AI 说「打开盘古配置向导」（会调用 `pangus_setup`），或双击 `scripts\setup.cmd`，在浏览器打开的本机配置页里填一次即可。配置存在 `~/.jishutech/mcp.json`，密码存进系统凭据管理器，所有平台共用，换平台不用再填。

所有支持本地 MCP 的平台，填的都是同一组值：

| 项 | 值 |
|---|---|
| 类型 | `stdio`（有的界面叫「本地」「命令行」「STDIO」） |
| 命令 | `python`（找不到时填 Python 的完整路径，如 `C:\DEMO\Python312\python.exe`） |
| 参数 | `-X`、`utf8`、`C:\DEMO\pangus-mom-mcp\server.py`（界面要求一行一个时分三行填） |
| 环境变量（可选） | `DELIVERYOS_READONLY=1` 表示只读，给只查数据的同事用 |

通用 JSON（多数客户端的 `mcpServers` 格式）：

```json
{
  "mcpServers": {
    "pangus-mom": {
      "command": "python",
      "args": ["-X", "utf8", "C:\\DEMO\\pangus-mom-mcp\\server.py"],
      "env": {"DELIVERYOS_READONLY": "0"}
    }
  }
}
```

> Windows 路径在 JSON 里要写成双反斜杠 `\\`，或者改用正斜杠 `C:/DEMO/pangus-mom-mcp/server.py`。

## 1. 总览

### 中国前 5（按月活排序）

| # | 平台 | 月活 | 能否接入本 MCP | 在哪里配置 / 替代方式 |
|---|---|---|---|---|
| 1 | 豆包 | 约 3.82 亿 | **能**（电脑版，本地 STDIO） | 技能 · 连接器 · 伙伴 → 新建自定义连接器，见 [3.1](#31-豆包电脑版) |
| 2 | 千问 | 约 1.67 亿 | 千问应用：暂不支持；**千问办公**桌面端：能 | 见 [3.2](#32-千问办公桌面端) |
| 3 | DeepSeek | 第 3 名 | 暂不支持 | 官方应用没有自定义 MCP 入口；改用 Cherry Studio 或 Chatbox 接入 DeepSeek 模型，见 [3.4](#34-deepseekkimi腾讯元宝) |
| 4 | 腾讯元宝 | 约 8870 万 | 暂不支持 | 改用腾讯 **WorkBuddy** 桌面端（见 [3.3](#33-workbuddy腾讯)），或 Cherry Studio / Chatbox |
| 5 | Kimi | 约 5000 万 | 暂不支持 | 改用 Cherry Studio 或 Chatbox 接入 Kimi 模型 |

数据：QuestMobile，统计截至 2026 年 8 月底（经网易、知乎转载）。第 6 名文心一言同样暂不支持，替代方式相同。「暂不支持」= 截至核实日期没查到该应用能添加自定义 MCP 的官方说明。

### 美国前 5（按月活排序）

| # | 平台 | 月活（来源、日期） | 能否接入本 MCP | 在哪里配置 / 替代方式 |
|---|---|---|---|---|
| 1 | ChatGPT | 超 11 亿（Sensor Tower，2026-05） | 需 HTTP 方式自部署（见 [REMOTE.md](REMOTE.md)，未实测） | 设置 → Apps → 高级设置 → 开发者模式，只能填远程 SSE / HTTP 网址；现在请改用 Claude Desktop、VS Code 或 Cherry Studio（可选 OpenAI 模型） |
| 2 | Gemini | 超 10 亿（Google，2026-08） | 需 HTTP 方式自部署（见 [REMOTE.md](REMOTE.md)，未实测） | 网页版 Connected Apps → 自定义应用，只能填公网 MCP 网址；现在请改用 Gemini CLI（见 [4.5](#45-gemini-cli)） |
| 3 | Meta AI | 约 10 亿（Meta，2025-05 最近一次公布） | 需 HTTP 方式自部署（见 [REMOTE.md](REMOTE.md)，未实测） | 只能让助手搭建指向公网 HTTPS 地址的自定义连接器；现在请改用 Cherry Studio 或 Chatbox |
| 4 | Claude | 约 2.45 亿（Sensor Tower，2026-06） | **能**（Desktop，本地 stdio） | 设置 → 开发者 → 编辑配置，见 [2.1](#21-claude-desktop) |
| 5 | Microsoft Copilot | 约 1.5 亿（Microsoft，2026-01，含企业版） | 消费版暂不支持 | 改用 VS Code 里的 GitHub Copilot，见 [4.3](#43-vs-codegithub-copilot) |

### 通用 AI 客户端（可接任意模型）

| 平台 | 能否接入 | 说明 |
|---|---|---|
| Cherry Studio | **能** | 国内常用，可接 DeepSeek、Kimi、千问、文心等模型，见 [5.1](#51-cherry-studio) |
| Chatbox | **能**（1.14 及以上） | 见 [5.2](#52-chatbox) |

### 开发者工具

| 平台 | 能否接入 | 入口 / 配置位置 | 核实情况 |
|---|---|---|---|
| Claude Code | **能** | 命令行 `claude mcp add` | 已核实 |
| Cursor | **能** | `~/.cursor/mcp.json` 或项目内 `.cursor/mcp.json` | 已核实 |
| VS Code（GitHub Copilot） | **能** | 命令面板「MCP: Add Server」 | 已核实 |
| Windsurf | **能** | `%USERPROFILE%\.codeium\windsurf\mcp_config.json` | 已核实 |
| Gemini CLI | **能** | `~/.gemini/settings.json` 的 `mcpServers` | 已核实 |
| Trae | **能** | 设置 → MCP → 手动添加，或 `.trae/mcp.json` | 待核实 |
| 通义灵码 | **能**（智能体模式） | 头像 → 个人设置 → MCP 服务 → 「+」 | 已核实 |
| Dify | 需 HTTP 方式自部署（见 [REMOTE.md](REMOTE.md)，未实测） | 只能填 SSE / Streamable HTTP 地址 | 已核实 |
| 扣子 Coze | 需 HTTP 方式自部署（见 [REMOTE.md](REMOTE.md)，未实测） | 云端平台，无法启动本机进程 | 待核实 |

## 2. 美国大众应用

### 2.1 Claude Desktop

1. 设置 → 开发者 → 编辑配置，打开 `claude_desktop_config.json`（Windows 在 `%APPDATA%\Claude\`）。
2. 粘贴上面的通用 JSON（已有 `mcpServers` 就把 `pangus-mom` 那一段并进去）。
3. 完全退出 Claude Desktop（托盘里也要退出）再打开，对话框的工具菜单里能看到 14 个 `pangus_*` 工具。

### 2.2 ChatGPT、Gemini、Meta AI

这三家只接受公网可访问的 MCP 网址（SSE / Streamable HTTP），不能启动你电脑上的进程。可以按 [REMOTE.md](REMOTE.md) 用 HTTP 方式部署一个 HTTPS 地址再接入（main 分支、尚未发版，这三家都还没实测）。不想自己部署时的替代方式：

- 想用 GPT 模型：Cherry Studio 或 Chatbox 里配 OpenAI API Key，再启用本 MCP（见第 5 节）。
- 想用 Gemini 模型：Gemini CLI（见 4.5），或 Cherry Studio 配 Gemini API Key。
- Meta AI：Cherry Studio / Chatbox 接入 Llama 系列模型。

### 2.3 Microsoft Copilot

消费版 Copilot 应用没查到自定义 MCP 入口。微软的 MCP 支持在开发者产品里：用 VS Code + GitHub Copilot 的 Agent 模式接入（见 4.3）。

## 3. 国内大众应用

### 3.1 豆包电脑版

1. 登录豆包电脑版，左侧菜单进入「技能 · 连接器 · 伙伴」。
2. 右上角「新建」→「新建自定义连接器」。
3. 传输类型从默认的 HTTP **切换成 STDIO**，表单会变成：服务器名称、命令、参数、环境变量。
4. 名称填 `pangus-mom`，命令填 `python`，参数点「添加」逐个填 `-X`、`utf8`、`C:\DEMO\pangus-mom-mcp\server.py`；只读就在环境变量里加 `DELIVERYOS_READONLY=1`。
5. 保存，确认右侧开关已打开，然后在新任务里选用这个连接器。

待核实：步骤来自第三方教程，菜单名称可能随版本变化。网页版和手机版不能添加本地连接器。

### 3.2 千问办公（桌面端）

普通千问应用目前没查到自定义 MCP 入口。阿里的**千问办公（QwenWork）**桌面客户端支持：

1. 扩展 → 连接器 → 添加自定义 MCP，类型选 **STDIO**。
2. 填名称、命令、参数（同上表），或直接粘贴上面的通用 JSON。
3. 连接器默认关闭，保存后手动打开。

待核实：来自第三方资料。

### 3.3 WorkBuddy（腾讯）

腾讯元宝本身没查到自定义 MCP 入口；腾讯的 WorkBuddy 桌面端可以接入：

1. 打开 WorkBuddy **桌面端**（网页版不支持）→ 连接 → 自定义连接器 → 配置 MCP。
2. 会打开 `%USERPROFILE%\.workbuddy\mcp.json`，粘贴上面的通用 JSON 并保存。
3. 回到连接器列表，确认 `pangus-mom` 已启用。

待核实：入口名称和文件路径来自第三方资料。

### 3.4 DeepSeek、Kimi、腾讯元宝

暂不支持在官方应用里接入（文心一言同样）。改用 [Cherry Studio](#51-cherry-studio) 或 [Chatbox](#52-chatbox)：先在客户端的模型设置里填该厂商的 API Key，再按下面的步骤启用本 MCP。

## 4. 开发者工具

### 4.1 Claude Code

```powershell
claude mcp add pangus-mom -- python -X utf8 "C:\DEMO\pangus-mom-mcp\server.py"
```

只读：

```powershell
claude mcp add pangus-mom -e DELIVERYOS_READONLY=1 -- python -X utf8 "C:\DEMO\pangus-mom-mcp\server.py"
```

加完用 `claude mcp list` 确认状态是已连接。

### 4.2 Cursor

- 全局：`%USERPROFILE%\.cursor\mcp.json`；只对某个项目：项目根目录 `.cursor/mcp.json`。内容是上面的通用 JSON。
- 也可以在 Cursor 设置 → MCP 里点添加，打开同一个文件。保存后列表里显示绿点即可，在 Agent 模式下使用。

### 4.3 VS Code（GitHub Copilot）

推荐用命令面板：`Ctrl+Shift+P` →「MCP: Add Server」→ 选「Command (stdio)」→ 命令填 `python -X utf8 C:\DEMO\pangus-mom-mcp\server.py` → 名字填 `pangus-mom` → 范围选 Global。

手写配置时，VS Code 的格式和其他客户端**不一样**：顶层键是 `servers`，并且要写 `type`。

```json
{
  "servers": {
    "pangus-mom": {
      "type": "stdio",
      "command": "python",
      "args": ["-X", "utf8", "C:\\DEMO\\pangus-mom-mcp\\server.py"],
      "env": {"DELIVERYOS_READONLY": "0"}
    }
  }
}
```

VS Code 新版文档把工作区里的 `.vscode/mcp.json` 标为「为兼容保留」，推荐放用户配置。在 Copilot Chat 的 Agent 模式下使用。

### 4.4 Windsurf

1. Windsurf 设置 → Advanced Settings（或命令面板「Open Windsurf Settings Page」）→ Cascade → MCP → 查看原始配置。
2. 文件：`%USERPROFILE%\.codeium\windsurf\mcp_config.json`（macOS / Linux：`~/.codeium/windsurf/mcp_config.json`），内容为通用 JSON。
3. 保存后在 Cascade 面板刷新 MCP。

### 4.5 Gemini CLI

在 `%USERPROFILE%\.gemini\settings.json`（项目级：`.gemini/settings.json`）里加上通用 JSON 里的 `mcpServers` 段，重启 Gemini CLI 后用 `/mcp` 查看状态。

### 4.6 Trae

1. 设置 → MCP → 添加 → 手动添加，粘贴通用 JSON。
2. 只对某个项目：在项目根目录建 `.trae/mcp.json`，内容相同，并在设置里打开「Enable Project MCP」。
3. 在智能体里勾选 `pangus-mom` 后使用。

待核实：来自第三方资料。

### 4.7 通义灵码

1. IDE 插件右上角头像 → 个人设置 → MCP 服务 → 右上角「+」→ 手动添加。
2. 类型选 **STDIO**，名称 `pangus-mom`，命令 `python`，参数 `-X utf8 C:\DEMO\pangus-mom-mcp\server.py`，环境变量选填；也可以在 MCP 配置文件里加通用 JSON。
3. 显示连接成功后展开能看到工具列表。要在**智能体模式**下使用，最多同时连 10 个 MCP 服务。

### 4.8 Dify、扣子 Coze

两者都跑在服务器 / 云端，只能填 SSE 或 Streamable HTTP 地址，不能启动你电脑上的进程。v1.0.0 不支持；main 分支可以按 [REMOTE.md](REMOTE.md) 用 HTTP 方式部署后填地址（未实测，Dify 可用请求头 `Authorization: Bearer <令牌>`）。

## 5. 通用客户端

### 5.1 Cherry Studio

1. 设置 → MCP 服务器 → 添加服务器（也可以选从 JSON 导入，粘贴通用 JSON）。
2. 类型选 **STDIO**，名称 `pangus-mom`，命令 `python`，参数一行一个：`-X`、`utf8`、`C:\DEMO\pangus-mom-mcp\server.py`。只读就在环境变量里加 `DELIVERYOS_READONLY=1`。
3. 保存后打开开关；在对话输入框下方的 MCP 按钮里勾选 `pangus-mom` 才会生效。
4. 模型可以选 DeepSeek、Kimi、千问、文心、豆包等任意一家，在设置 → 模型服务里填对应的 API Key。

### 5.2 Chatbox

1. 需要 1.14 或更高版本。设置 → MCP → 添加服务器 → 自定义。
2. 名称 `pangus-mom`，命令 `python`，参数 `-X utf8 C:\DEMO\pangus-mom-mcp\server.py`。
3. 保存并启用，在对话里打开 MCP 工具即可。模型同样可以选任意厂商。

## 6. 接入后的第一句话

对 AI 说：「先看一下盘古连的是哪个环境，能不能写。」它应该调用 `pangus_env_status`。还没配置时它会调用 `pangus_setup` 打开配置向导，你在页面里填好保存即可，不用重启客户端；知识类工具（场景包、报错码查询）不连系统也能用。

## 7. 常见问题

| 现象 | 处理 |
|---|---|
| 客户端说找不到 `python` | 命令改成 Python 的完整路径 |
| 工具列表是空的 | 先在命令行跑 `python -X utf8 C:\DEMO\pangus-mom-mcp\server.py`，看有没有报错（正常会停在那里等输入，按 `Ctrl+C` 退出） |
| 中文乱码 | 参数里一定要带 `-X utf8` |
| 写操作一直被拒绝 | 正常：配置向导里「安全模式」是只读（默认），或没把测试环境填进「允许写入的网关」，或开了 `DELIVERYOS_READONLY=1` |
| 配置页打不开 / 没自动弹出 | 把 AI 返回的 `http://127.0.0.1:…` 链接复制到浏览器；还不行就用命令行版 `python server.py --setup-cli` |
| 改了配置页但没生效 | 看配置页「环境变量覆盖」一栏：环境变量优先于配置向导，删掉对应环境变量即可 |
| 想给同事只读权限 | 在该同事的客户端配置里加环境变量 `DELIVERYOS_READONLY=1` |

## 参考来源

- 中国用户量：[QuestMobile 2026 年 8 月国产 AI 月活榜（网易转载）](https://www.163.com/dy/article/L7GIVDQ00553E2FB.html)、[知乎转载](https://zhuanlan.zhihu.com/p/2086029193742115216)
- 美国用户量：[Sensor Tower 数据（Trending Topics）](https://www.trendingtopics.eu/sensor-tower-claude-growth-chatgpt-gemini/)、[多家月活对比（Presenc，2026-05）](https://presenc.ai/research/ai-assistant-monthly-active-users-2026)、[ChatGPT / Claude / Gemini 用户量](https://aifundingtracker.com/chatgpt-vs-claude-vs-gemini/)
- Meta AI 自定义连接器（第三方）：[Parallel：Meta Muse 自定义集成](https://parallel.ai/articles/meta-muse-custom-integrations)
- [OpenAI：ChatGPT 开发者模式](https://developers.openai.com/api/docs/guides/developer-mode)
- Gemini 自定义应用（第三方）：[Calmara MCP 兼容性表](https://calmara.app/mcp-compatibility)、[DocStash](https://docstash.ai/blog/gemini-custom-mcp-connectors)
- [VS Code：MCP 配置参考](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)、[添加和管理 MCP 服务器](https://code.visualstudio.com/docs/agent-customization/mcp-servers)
- [Windsurf：Cascade MCP](https://docs.windsurf.com/windsurf/cascade/mcp)
- [Gemini CLI：MCP 服务器](https://www.geminicli.com/docs/tools/mcp-server)
- 豆包（第三方）：[金数据：豆包工作接入教程](https://jinshuju.net/agents/doubao-work)、[豆包工作帮助中心：使用插件](https://www.doubao.com/work/docs/zh-cn/articles/705018132598)
- 千问办公（第三方）：[千问办公连接器与 MCP](https://qwenwork.org/docs/features/connector-pages)
- WorkBuddy（第三方）：[PartnerBoost 接入说明](https://docs.partnerboost.com/ai-center/mcp/workbuddy-setup/)、[Atlas Cloud 实测](https://www.atlascloud.ai/zh/blog/tips/workbuddy-mcp)
- [Cherry Studio：配置和使用 MCP](https://docs.cherry-ai.com/advanced-basic/mcp/config)
- [Chatbox：MCP 指南](https://docs.chatboxai.app/guides/mcp)
- [通义灵码：MCP 使用指南](https://help.aliyun.com/zh/lingma/user-guide/guide-for-using-mcp)
- Trae（第三方）：[掘金教程](https://juejin.cn/post/7506466734702968847)
- [Dify 插件：MCP SSE / StreamableHTTP](https://marketplace.dify.ai/plugins/junjiem/mcp_sse)
