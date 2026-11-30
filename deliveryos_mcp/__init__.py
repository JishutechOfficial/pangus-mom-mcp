# -*- coding: utf-8 -*-
"""Delivery OS 通用 MCP 内核（与产品线无关）。

- stdio.py    零依赖的 MCP stdio 服务（JSON-RPC 2.0，按行分隔）
- envelope.py 统一返回格式（成功与否、错误原因、下一步建议、风险、证据）
- guard.py    只读/确认模式、确认令牌、环境白名单、黑名单路径、审计日志与脱敏

各产品线（如本仓库的 pangu/）各写自己的工具模块，复用这三个文件。约定见 docs/CONTRACT.md。
"""
__version__ = '1.0.0'
