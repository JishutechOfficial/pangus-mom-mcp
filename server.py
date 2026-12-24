# -*- coding: utf-8 -*-
"""盘古 MOM MCP 服务入口（stdio）。

    python server.py                 # 由 MCP 客户端拉起
    python server.py --setup         # 打开配置向导（--setup-cli 命令行版，--setup --status 看状态）
    python server.py --config 路径   # 指定安全配置（默认同目录 mcp_config.json，没有则用 mcp_config.example.json 的安全默认）
    python server.py --http [--host 127.0.0.1] [--port 8702] [--path /mcp]
                                     # 远程 Streamable HTTP；令牌放环境变量 MCP_HTTP_TOKEN，见 docs/REMOTE.md

连接配置（网关/账号/密码）不在这里：用配置向导填写（pangus_setup 工具，或 python server.py --setup），
存在 ~/.jishutech/mcp.json + 系统凭据管理器，所有 AI 客户端共用；也兼容同目录 config.json 和环境变量 PANGU_GW / PANGU_USER / PANGU_PASS。
本服务只在内存里读密码，不打印、不写日志、不返回给模型。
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
0. 没配置、登录失败或用户要改连接 / 开关写入时，调用 pangus_setup：在用户浏览器打开本机配置页，由用户本人填写并保存，保存后立即生效、不用重启。
1. 先 pangus_env_status 看连的是哪个环境、能不能写。
2. 不会做的先查知识：pangus_search_kb / pangus_list_scenarios / pangus_get_scenario / pangus_find_menu。
3. 写之前先只读检查：pangus_check_scenario、pangus_query；记下 pangus_recent_events 的 latest_inc。
4. 写操作（pangus_run_scenario / pangus_call_api / pangus_pda_flow）第一次只返回计划和 confirm_token：
   把计划给用户看，用户明确同意后，用相同参数加 confirm_token 再调。不要替用户确认。
   例外：用户本人在配置向导打开了「测试环境免确认」，且环境名称含「测试」、参数带测试数据前缀、不是高风险动作时直接执行；
   这种情况下执行前仍要用一句话告诉用户要做什么。
5. 每次返回都看 ok / status / error / next_steps。code=0 不等于成功，以事件码和回读为准。
6. 报错先 pangus_lookup_error，不要急着下「平台缺陷」结论。组织策略、用户角色权限等全局开关一律不碰。
7. 网页登录由用户本人完成；不要索要或复述密码。
8. 实测中发现知识库里没有的报错、误判或做法，解决后用 pangus_kb_draft 存成草稿，交给人审核合并。"""


def load_cfg(argv):
    path = None
    if '--config' in argv:
        path = argv[argv.index('--config') + 1]
    path = path or os.environ.get('PANGU_MCP_CONFIG') or os.path.join(HERE, 'mcp_config.json')
    if not os.path.exists(path):
        path = os.path.join(HERE, 'mcp_config.example.json')
    with open(path, encoding='utf-8-sig') as f:
        cfg = json.load(f)
    from pangu import setup_hooks
    cfg = setup_hooks.apply_security(cfg)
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
    try:
        from jishu_setup import store
        out.append(store.secret('pangus', 'pass') or '')
    except Exception:
        pass
    return [x for x in out if x]


def _hot_reload(srv, ctx, argv, log_dir):
    """配置向导保存后，下一次调用工具时按新配置重建安全闸门、清掉旧令牌，不用重启 MCP 客户端。"""
    from pangu import client as P
    from pangu import setup_hooks
    state = {'fp': setup_hooks.fingerprint()}
    orig = srv.call

    def call(name, args):
        fp = setup_hooks.fingerprint()
        if fp != state['fp']:
            state['fp'] = fp
            cfg, _ = load_cfg(argv)
            guard = Guard(cfg, log_dir)
            ctx.cfg, ctx.guard, srv.guard = cfg, guard, guard
            ctx.env_label = cfg.get('env_label', '未标注')
            ctx.prefix = cfg.get('test_data_prefix', '')
            P.reset()
            guard._scrub = [s for s in local_secrets(ctx) if len(s) >= 4]
            srv.meta.update({'env': ctx.env_label, 'mode': guard.mode})
        return orig(name, args)
    srv.call = call


def build(argv=()):
    cfg, cfg_path = load_cfg(list(argv))
    log_dir = os.path.join(HERE, cfg.get('log_dir', 'logs'))
    guard = Guard(cfg, log_dir)
    ctx = pangu_tools.Ctx(cfg, HERE, guard)
    guard._scrub = [s for s in local_secrets(ctx) if len(s) >= 4]
    srv = Server(SERVER_NAME, __version__, INSTRUCTIONS, guard,
                 {'product': 'pangus-mom', 'env': ctx.env_label, 'mode': guard.mode})
    pangu_tools.register(srv, ctx)
    _hot_reload(srv, ctx, list(argv), log_dir)
    print(f'[{SERVER_NAME}] config={cfg_path} mode={guard.mode} tools={len(srv.tools)}', file=sys.stderr)
    return srv


if __name__ == '__main__':
    argv = sys.argv[1:]
    if '--setup' in argv or '--setup-cli' in argv:
        from pangu import setup_hooks
        sys.exit(setup_hooks.setup_main(argv))
    srv = build(argv)
    if '--http' in argv:
        from deliveryos_mcp.http_transport import http_options
        sys.exit(srv.serve_http(**http_options(argv, os.environ, 8702)))
    srv.serve()
