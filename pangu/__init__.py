# -*- coding: utf-8 -*-
"""盘古 MOM 产品线包。

- client.py    接口客户端（登录、调用、事件日志读取）
- pda.py       PDA 步骤机通用驱动
- scenario.py  场景包执行器（执行规格 JSON → 逐步调用 + 三重回读 + 报告）
- tools.py     13 个 MCP 工具（pangus_*），全部经过 deliveryos_mcp.guard 安全闸门
"""
