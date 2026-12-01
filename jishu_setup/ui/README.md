# 配置向导页面源码

`../setup_page.html` 是构建产物（单文件、离线），由 JishuTech UI 规范 V1.8.3 的公共层组装：

- `mcp-setup.js`：页面定义（业务层），配置项来自 `../spec.py`，构建前由 `gen_module.py` 写入 `SPEC`。
- 重建步骤（在 JishuTech UI 工程里）：
  1. `node <skill>/scripts/init.mjs ui-setup`，把 `mcp-setup.js` 放到 `ui-setup/public/src/pages/`
  2. `python gen_module.py ui-setup/public/src/pages/mcp-setup.js <含 jishu_setup 的上级目录>`
  3. `node public/build.mjs mcp-setup --cloud 平台 --name MCP连接配置`
  4. `node tools/guard/check-all.mjs public/dist/JishuTech_平台_MCP连接配置.html`（需在 `tools/guard/samples.json` 登记 `"MCP连接配置": {"ledger": "EX-06", "allow": ["SHL-02"]}`）
  5. 产物复制为 `../setup_page.html`，两个 MCP 仓库同步替换

规范登记（待规范负责人评审）：

| 编号 | 内容 |
|---|---|
| EX-06（例外台账，待批准） | SHL-02：本机单用户工具，没有角色与授权、没有应用级参数，菜单只保留 仪表板 › 连接配置 |
| D-001（派生登记，待评审） | 密钥输入框掩码：公共层没有密码字段类型，密钥字段获得焦点时把 input 的 type 改为 password，不改外观；建议公共层增加 `t: 'password'` |

检查结果（2026-12-01）：ui-guard 55/55 通过；ui-audit 82 项通过 81、例外 1（SHL-02，EX-06）。
