#!/bin/sh
# 打开盘古 MOM MCP 配置向导（浏览器页面）。填一次，所有 AI 客户端共用。命令行版：加 --setup-cli
cd "$(dirname "$0")/.." && exec python3 server.py --setup "$@"
