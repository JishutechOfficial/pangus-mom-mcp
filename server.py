# -*- coding: utf-8 -*-
"""盘古 MOM MCP 服务入口（stdio）。

    python server.py                 # 由 MCP 客户端拉起
    python server.py --config 路径   # 指定安全配置（默认同目录 mcp_config.json，没有则用 mcp_config.example.json 的安全默认）

连接配置（网关/账号/密码）不在这里：读同目录 config.json，或环境变量 PANGU_GW / PANGU_USER / PANGU_PASS，
本服务只在内存里读它，不打印、不写日志、不返回给模型。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

from deliveryos_mcp import __version__          # noqa: E402
from deliveryos_mcp.guard import Guard          # noqa: E402
from deliveryos_mcp.stdio import Server         # noqa: E402
from pangu import tools as pangu_tools          # noqa: E402

SERVER_NAME = 'pangus-mom'

INSTRUCTIONS = """盘古 MOM（IMS V6）交付工具。工作顺序：
1. 先 pangus_env_status 看连的是哪个环境、能不能写。
2. 不会做的先查知识：pangus_search_kb / pangus_list_scenarios / pangus_get_scenario / pangus_find_menu。
3. 写之前先只读检查：pangus_check_scenario、pangus_query；记下 pangus_recent_events 的 latest_inc。
4. 写操作（pangus_run_scenario / pangus_call_api / pangus_pda_flow）第一次只返回计划和 confirm_token：
   把计划给用户看，用户明确同意后，用相同参数加 confirm_token 再调。不要替用户确认。
5. 每次返回都看 ok / status / error / next_steps。code=0 不等于成功，以事件码和回读为准。
6. 报错先 pangus_lookup_error，不要急着下「平台缺陷」结论。组织策略、用户角色权限等全局开关一律不碰。
7. 网页登录由用户本人完成；不要索要或复述密码。"""


def load_cfg(argv):
    path = None
    if '--config' in argv:
        path = argv[argv.index('--config') + 1]
    path = path or os.environ.get('PANGU_MCP_CONFIG') or os.path.join(HERE, 'mcp_config.json')
    if not os.path.exists(path):
        path = os.path.join(HERE, 'mcp_config.example.json')
    with open(path, encoding='utf-8-sig') as f:
        cfg = json.load(f)
    if os.environ.get('DELIVERYOS_READONLY') in ('1', 'true', 'yes'):
        cfg['mode'] = 'readonly'
    return cfg, path


def local_secrets(ctx):
    """只用于从输出和日志里抹掉密码，不做别的用途。"""
    out = []
    try:
        with open(ctx.pangu_config, encoding='utf-8-sig') as f:
            out.append(json.load(f).get('pass') or '')
    except Exception:
        pass
    out.append(os.environ.get('PANGU_PASS') or '')
    return [x for x in out if x]


def build(argv=()):
    cfg, cfg_path = load_cfg(list(argv))
    log_dir = os.path.join(HERE, cfg.get('log_dir', 'logs'))
    guard = Guard(cfg, log_dir)
    ctx = pangu_tools.Ctx(cfg, HERE, guard)
    guard._scrub = [s for s in local_secrets(ctx) if len(s) >= 4]
    srv = Server(SERVER_NAME, __version__, INSTRUCTIONS, guard,
                 {'product': 'pangus-mom', 'env': ctx.env_label, 'mode': guard.mode})
    pangu_tools.register(srv, ctx)
    print(f'[{SERVER_NAME}] config={cfg_path} mode={guard.mode} tools={len(srv.tools)}', file=sys.stderr)
    return srv


if __name__ == '__main__':
    build(sys.argv[1:]).serve()
