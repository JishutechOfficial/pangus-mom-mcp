# 远程 HTTP 部署（Streamable HTTP）

除了本机 stdio，本服务也可以用 HTTP 方式运行，这样手机、网页和其他电脑上的 Claude 都能连到它。
工具、安全守卫、密码抹除和 stdio 模式完全一样，只是换了收发方式；仍然只依赖 Python 标准库。

## 1. 选一台机器

这台机器要同时满足两条：
- 能访问盘古 MOM 网关（`config.json` 里的 `gw`）（通常在内网）；
- 能把一个 HTTPS 地址暴露到公网（推荐 Cloudflare Tunnel，内网不用开端口；也可以用 frp 或带证书的 Nginx）。

服务默认只监听 `127.0.0.1`，由隧道或反向代理在本机转发进来，不要直接把端口开到公网。

## 2. 准备连接信息和访问令牌

连接信息和 stdio 模式相同：同目录 `config.json`，或环境变量 `PANGU_GW` / `PANGU_USER` / `PANGU_PASS`；安全配置仍读 `mcp_config.json`。

再生成一个访问令牌（至少 24 个字符），放进环境变量 `MCP_HTTP_TOKEN`：

```powershell
python -c "import secrets;print(secrets.token_urlsafe(32))"
[Environment]::SetEnvironmentVariable("MCP_HTTP_TOKEN", "<上面生成的令牌>", "User")
```

没有令牌时服务拒绝以 HTTP 方式启动。令牌等同于密码：不要提交、不要写进文档或截图。

## 3. 启动

```powershell
python server.py --http --port 8702
```

| 参数 / 环境变量 | 默认 | 说明 |
|---|---|---|
| `--host` / `MCP_HTTP_HOST` | `127.0.0.1` | 监听地址 |
| `--port` / `MCP_HTTP_PORT` | `8702` | 监听端口 |
| `--path` / `MCP_HTTP_PATH` | `/mcp` | MCP 路径 |
| `MCP_HTTP_TOKEN` | 无 | 访问令牌，必填 |
| `MCP_HTTP_ALLOWED_ORIGINS` | 空 | 允许的浏览器 Origin，逗号分隔；带其他 Origin 的请求一律拒绝 |

健康检查：`GET http://127.0.0.1:8702/healthz` 返回 `ok`（不需要令牌，不返回任何配置）。

需要开机自启时，用「任务计划程序」在登录时运行上面的命令，或用 NSSM 注册成 Windows 服务；Linux 用 systemd。

## 4. 暴露成 HTTPS（以 Cloudflare Tunnel 为例）

```powershell
cloudflared tunnel login
cloudflared tunnel create pangus-mcp
cloudflared tunnel route dns pangus-mcp pangus-mcp.<你的域名>
cloudflared tunnel run --url http://127.0.0.1:8702 pangus-mcp
```

## 5. 接入 Claude

访问令牌有两种传法，服务端都接受：

- **路径令牌**：`https://pangus-mcp.<你的域名>/mcp/<令牌>`。Claude 网页 / App 的自定义连接器不能加请求头，用这种。
  在 Claude 里打开 设置 → 连接器 → 添加自定义连接器，把这个地址填进去。
- **请求头**：`Authorization: Bearer <令牌>`，地址是 `https://pangus-mcp.<你的域名>/mcp`。Claude Code 等能配请求头的客户端用这种：

```powershell
claude mcp add --transport http pangus-mom https://pangus-mcp.<你的域名>/mcp --header "Authorization: Bearer <令牌>"
```

## 安全说明

- 路径令牌会出现在完整地址里：只把地址交给需要的人；泄露后换一个新令牌、重启服务即可让旧地址失效。服务端日志里的路径令牌已打码。
- 远程模式更容易被多人、多设备访问，写开关保持默认（`mode=confirm`、写入网关白名单为空），确有需要再按 SECURITY.md 打开。
- 只实现了无状态的 POST 请求-响应（不提供服务端推送流），工具调用按顺序串行执行。
- 现在只有一个共享令牌，适合一个人使用。多人共用时应改成按人登录（OAuth）并按人审计，在此之前不要把地址分发给团队。
