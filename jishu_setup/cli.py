# -*- coding: utf-8 -*-
"""命令行配置向导（网页打不开时的备用）：逐项提问，回车保留当前值，密钥输入不显示。"""
import getpass
import sys

from . import spec, store, web


def _ask(prompt, cur):
    shown = '、'.join(cur) if isinstance(cur, list) else ('' if cur is None else str(cur))
    try:
        v = input(f'{prompt} [{shown}]: ').strip()
    except EOFError:
        v = ''
    return v


def run(product, test=True):
    p = spec.PRODUCTS[product]
    print(f'== {p["name"]} 配置（保存到 {store.config_path()}，密钥存到 {store.secrets().name}）==')
    print('直接回车 = 保留方括号里的当前值。\n')
    vals = spec.defaults(product)
    vals.update({k: v for k, v in store.values(product).items() if not spec.empty(v)})
    sset = store.secrets_set(product)
    new_secrets = {}
    for sec in p['sections']:
        print(f'-- {sec["t"]} --')
        for f in sec['fields']:
            if not spec.visible(f, vals):
                continue
            label = f['n'] + ('（必填）' if f.get('req') else '')
            if f.get('hint'):
                print(f'   {f["hint"]}')
            if f['t'] == 'secret':
                hint = '已设置，回车保留' if sset.get(f['k']) else '未设置'
                s = getpass.getpass(f'{label}（{hint}，输入不显示）: ')
                if s:
                    new_secrets[f['k']] = s
                continue
            if f['t'] == 'select':
                opts = '  '.join(f'{i + 1}={o["t"]}' for i, o in enumerate(f['opts']))
                cur = next((o['t'] for o in f['opts'] if o['v'] == vals.get(f['k'])), '')
                v = _ask(f'{label} {opts}', cur)
                if v.isdigit() and 1 <= int(v) <= len(f['opts']):
                    vals[f['k']] = f['opts'][int(v) - 1]['v']
                continue
            if f['t'] == 'switch':
                v = _ask(f'{label}（y/n）', '是' if vals.get(f['k']) else '否')
                if v:
                    vals[f['k']] = v.lower() in ('y', 'yes', '1', '是', 'true')
                continue
            if f['t'] == 'tag':
                v = _ask(f'{label}（多个用逗号分隔）', vals.get(f['k']) or [])
                if v:
                    vals[f['k']] = [x.strip() for x in v.replace('，', ',').split(',') if x.strip()]
                continue
            v = _ask(label, vals.get(f['k'], ''))
            if v:
                vals[f['k']] = v
        print()
    st = store.save(product, vals, new_secrets)
    if st['missing']:
        print('已保存。还缺：' + '、'.join(st['missing']))
    else:
        print('已保存，配置完整。')
    if test and product in web.TESTERS and not st['missing']:
        print('正在测试连接…')
        r = web._test(product, vals, {})
        print(('✓ ' if r['ok'] else '✗ ') + r['summary'] + (('：' + r['detail']) if r['detail'] else ''))
    print('不用重启 AI 客户端，下一次调用 MCP 工具时自动生效。')
    return 0 if not st['missing'] else 1


def main(argv=None, default_product=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    prod = next((a for a in argv if a in spec.PRODUCTS), default_product)
    if '--status' in argv:
        for p in ([prod] if prod else list(spec.PRODUCTS)):
            st = store.status(p)
            print(f'{st["name"]}: {"已配置" if st["configured"] else "缺 " + "、".join(st["missing"])}')
        return 0
    if '--cli' in argv:
        if not prod:
            print('请指定产品：' + ' / '.join(spec.PRODUCTS))
            return 2
        return run(prod)
    web.serve_blocking(prod)
    return 0
