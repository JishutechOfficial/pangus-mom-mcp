---
id: SP-DEMO-01
title: 演示单据保存与确认（假数据）
category: 场景包
modules: [DEMO]
industry: 通用
version_tested: 离线假网关
trust: 演示
contributor: 维护者
---

# SP-DEMO-01 演示单据保存与确认（假数据）

**目标**：演示一个场景包长什么样。接口 `demo/demoDoc/*` 只存在于 `evals/run_evals.py --offline` 的本机假网关里，真实盘古环境没有。

**业务价值**：让贡献者看清「前置检查 → 写入 → 事件回读 → 业务表回读」的完整写法。

## 前置配置

- [ ] 存在一张状态为「待确认」（doc_stat=1）的测试单据，单号带 `DEMO_` 前缀

## 步骤

| # | 动作 | 端 | 菜单编码 | 接口 | 关键参数 / 要点 | 成功证据 |
|---|---|---|---|---|---|---|
| 1 | 查待确认单据 | WEB | `demo1000.001` | `demo/demoDoc/select` | doc_code、doc_stat=1 | 至少 1 行 |
| 2 | 确认单据 | WEB | `demo1000.001` | `demo/demoDoc/confirm` | 带 `_menu_code_` | EVT_DEMO00001 |
| 3 | 回读 | WEB | `demo1000.001` | `demo/demoDoc/select` | — | doc_stat=2 |

## 验收

- [ ] 事件日志出现 EVT_DEMO00001
- [ ] 单据状态 doc_stat 变为 2

## 常见报错

| 报错 | 处置 |
|---|---|
| DEMO0001 单据不是待确认状态 | 换一张新的测试单据，不要去改已有单据状态 |

## 回读证据（脱敏）

```json
{"status": "done", "evidence": ["1 行", "EVT_DEMO00001（bslog 1001）", "doc_stat=2"]}
```
