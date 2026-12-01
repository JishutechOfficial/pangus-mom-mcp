# -*- coding: utf-8 -*-
"""极枢 MCP 共享配置与配置向导（纯标准库）。

金蝶 AI 套件 MCP 和盘古 MOM MCP 各自带一份完全相同的副本（改动时两边同步，见 VERSION）。
两个 MCP 读写同一个配置文件和同一组凭据，所以：
  · 填一次，Claude / Cursor / Codex / 其他 AI 客户端里的同一个 MCP 都能用；
  · 在任一 MCP 的配置向导里，两个产品都能填。

  python -m jishu_setup              打开网页向导
  python -m jishu_setup --cli pangus 命令行向导
  python -m jishu_setup --status     查看配置状态
"""
VERSION = '1.0.0'

from . import spec, store, web  # noqa: E402,F401
