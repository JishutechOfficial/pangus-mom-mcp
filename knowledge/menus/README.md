# 菜单表

`pangus_find_menu` 读 `menus.json`（没有时退回 `menus.example.json`）。仓库不带完整菜单表：它来自各自的盘古环境，版本之间也有差异，请从你有权访问的环境导出。

## 格式

```json
[
  {"menu_code": "demo1000.001", "menu_name": "演示单据", "menu_url": "demo/demoDoc"}
]
```

- `menu_url` 形如 `模块/表`（WEB 列表页）时，`pangus_find_menu` 会顺带给出 `模块/表/select` 作为 `pangus_query` 的 table。
- 可选的 `pda_routes.json`：`{"<menu_url>": {"url": "<PDA 步骤机接口>", "extra": ["<附加接口>"]}}`，用于给 PDA 菜单补上步骤机接口。

## 怎么导出

用有菜单查看权限的账号登录 WEB 端，在浏览器开发者工具的网络面板里找到加载菜单树的请求，把返回里的菜单编码、名称、路由三列整理成上面的格式即可。导出的文件只放本机（`menus.json` 已在 `.gitignore` 里）。
