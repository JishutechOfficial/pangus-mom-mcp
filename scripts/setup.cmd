@echo off
rem 双击打开盘古 MOM MCP 配置向导（浏览器页面）。填一次，所有 AI 客户端共用。
chcp 65001 >nul
where python >nul 2>nul && (python -X utf8 "%~dp0..\server.py" --setup) || (py -3 -X utf8 "%~dp0..\server.py" --setup)
pause
