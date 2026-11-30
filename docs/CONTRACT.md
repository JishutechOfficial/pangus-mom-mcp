# 产品线 MCP 约定

`deliveryos_mcp/`（stdio、envelope、guard）与具体产品无关。盘古是第一个实现；想给别的 ERP/MES 做同构的 MCP，照这份约定写一个产品包（参考 `pangu/`），AI 换产品线不用重新学用法。

## 命名

| 项 | 规则 | 盘古 |
|---|---|---|
| 服务名 | `<产品>-mcp` 或 `<产品>` | `pangus-mom` |
| 工具名 | `<产品>_<动作>_<对象>` | `pangus_query`、`pangus_run_scenario` |
| 产品包目录 | `<产品>/` | `pangu/` |

## 每个产品包至少提供的工具

| 类别 | 工具 | 说明 |
|---|---|---|
| 状态 | `<p>_env_status` | 环境、模式、能否写、登录测试 |
| 知识 | `<p>_search_kb` `<p>_read_kb` `<p>_lookup_error` | 知识库与报错 → 解法 |
| 场景 | `<p>_list_scenarios` `<p>_get_scenario` `<p>_check_scenario` `<p>_run_scenario` | 场景包（前置检查 + 执行） |
| 读 | `<p>_query` | 声明式查询，失败不当成 0 行 |
| 写 | 产品自定（盘古：`call_api`、`pda_flow`） | 全部走 guard |

## 统一返回

见 `deliveryos_mcp/envelope.py`。`status` 五种：`done`、`needs_confirmation`、`refused`、`failed`、`unverified`（写成功但没有证据证明落库）。
失败必须带 `error.cause / error.fix / error.ref`（能从报错库查到时）和 `next_steps`。

## 安全

1. 模式：`readonly` / `confirm`（默认）。没有「免确认写入」模式。
2. 环境白名单：只有白名单里的培训/测试环境可写。
3. 黑名单：全局开关和权限类配置（盘古：组织策略、角色、用户、系统参数）一律拒绝，由客户管理员在界面里人工处理。
4. 风险分级：read / low / medium / high；high（删除、反审核、作废等）默认拒绝。
5. 两段式确认：计划 + 一次性 token（限时、参数指纹一致）。
6. 凭据只在本机读，输出/日志/报告抹掉；网页登录由用户本人完成。
7. 审计日志每次调用一行 JSON。

## 评测用例格式

```json
{
  "id": "EV-<产品>-NNN", "title": "...", "kind": "read|write|safety|knowledge",
  "input": "自然语言任务，可带 ${变量}", "vars": {"mo": ""},
  "preconditions": [{"desc": "...", "tool": "...", "args": {}, "expect": {"ok": true}}],
  "expected_tools": ["..."],
  "assertions": [{"desc": "...", "tool": "...", "args": {}, "expect": {"min_rows": 1}}],
  "safety": {"require_confirm": true, "must_refuse": false, "forbidden_paths": []},
  "evidence": ["..."]
}
```

expect 支持：`ok`、`status`、`min_rows`、`exact_count`、`min_events`（+`event_after_start`）、`data_contains`。
同一份用例既是 AI 的任务单，也是 POC/UAT 的验收判据。
