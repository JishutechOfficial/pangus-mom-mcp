# -*- coding: utf-8 -*-
"""接入共享配置向导（jishu_setup）：安全配置合并、连接测试、热重载、打开向导。"""
import os

from jishu_setup import spec, store, web

from . import client as P

PRODUCT = 'pangus'
SECURITY_KEYS = ('env_label', 'mode', 'write_allowed_gateways', 'test_data_prefix', 'auto_confirm_test')


def apply_security(cfg):
    """把向导里填的安全项叠加到 mcp_config.json 之上（向导由用户本人操作，以它为准）。"""
    vals = store.values(PRODUCT)
    out = dict(cfg)
    for k in SECURITY_KEYS:
        v = vals.get(k)
        if not spec.empty(v):
            out[k] = v
    if vals.get('mode') == 'readonly':
        out['write_allowed_gateways'] = []
        out['auto_confirm_test'] = False
    return out


def _tester(values):
    ok, msg = P.test_login(values.get('gw') or '', values.get('user') or '', values.get('pass') or '',
                           values.get('client_type') or 'w')
    return {'ok': ok, 'summary': msg,
            'detail': '' if ok else '网关地址从 WEB 端 serviceConfig.js 的 baseUrl 复制，不要猜端口'}


def register():
    web.register(PRODUCT, tester=_tester, env_reader=P.env_overrides)


def fingerprint():
    return store.fingerprint()


def open_wizard(open_page=True):
    register()
    info = web.start(PRODUCT, open_page=open_page)
    return {
        'url': info['url'], 'browser_opened': info['opened'],
        'status': store.status(PRODUCT, env=P.env_overrides()),
        'tell_user': ('已在浏览器打开配置页面。' if info['opened'] else '请在浏览器打开上面的链接。')
                     + '请用户本人在页面里填写并保存（密码只存进本机凭据管理器）；保存后下一次调用工具即生效，不用重启。'
                     + '不要让用户把密码发到对话里。',
    }


def setup_main(argv):
    register()
    from jishu_setup import cli
    args = [a for a in argv if a not in ('--setup', '--setup-cli')]
    if '--setup-cli' in argv:
        args.append('--cli')
    return cli.main(args, default_product=PRODUCT)
