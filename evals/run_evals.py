# -*- coding: utf-8 -*-
"""评测与自测。

  python evals/run_evals.py --offline
      契约自测：起一个本机假网关 + 用 stdio 拉起 MCP 服务，测协议、统一返回、只读模式、白名单、黑名单、
      确认令牌（一次性/参数不符/过期）、三重回读、报错自动查解法、日志脱敏。不连任何真实系统。

  python evals/run_evals.py --live [--case EV-DEMO-001] [--phase pre|post] [--var mo=DEMO_MO001 ...]
      按 cases/*.json 对当前配置的环境跑「前置 + 回读断言」。runner 自己从不带 confirm_token，
      所以不会写入任何数据；写类用例：先 --phase pre（跑前置、记下起点事件号），
      让 AI 按 input 完成任务，再 --phase post 跑断言。只在培训/测试环境用。
"""
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SERVER = os.path.join(ROOT, 'server.py')
FAKE_PASS = 'Demo-Pass-0000'


class Client:
    def __init__(self, env=None, args=()):
        self.p = subprocess.Popen([sys.executable, '-X', 'utf8', SERVER, *args], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=ROOT)
        self.n = 0
        self.raw = []
        threading.Thread(target=lambda: [None for _ in self.p.stderr], daemon=True).start()

    def rpc(self, method, params=None, notify=False):
        msg = {'jsonrpc': '2.0', 'method': method, 'params': params or {}}
        if not notify:
            self.n += 1
            msg['id'] = self.n
        self.p.stdin.write((json.dumps(msg, ensure_ascii=False) + '\n').encode('utf-8'))
        self.p.stdin.flush()
        if notify:
            return None
        line = self.p.stdout.readline().decode('utf-8')
        self.raw.append(line)
        return json.loads(line)

    def init(self):
        r = self.rpc('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                    'clientInfo': {'name': 'run_evals', 'version': '0'}})
        self.rpc('notifications/initialized', notify=True)
        return r

    def call(self, name, args):
        r = self.rpc('tools/call', {'name': name, 'arguments': args})
        return r['result']['structuredContent']

    def close(self):
        self.p.stdin.close()
        self.p.wait(5)


# ---------------------------------------------------------------- 假网关
class Fake(http.server.BaseHTTPRequestHandler):
    inc = 1000
    calls = []
    events = {}          # bslog_inc -> evt_code
    doc_stat = 1         # 演示单据状态：1 待确认，2 已确认

    @staticmethod
    def conds(body):
        out = {}
        for g in body.get('conditionGroups') or []:
            for c in g.get('conditions') or []:
                out[c.get('columnCode')] = c.get('value')
        return out

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
        p = self.path.strip('/')
        Fake.calls.append(p)
        if p == 'system/authentication':
            r = {'code': 0, 'data': {'value': {'access_token': 'tok-xyz'}}}
        elif p == 'bs/bsLog/select':
            rows = [{'bslog_inc': i, 'evt_code': Fake.events.get(i, 'EVT_OLD'), 'mo_code': 'DEMO_MO1'}
                    for i in range(Fake.inc, Fake.inc - 5, -1)]
            r = {'code': 0, 'data': {'rows': rows}}
        elif p == 'bs/bsMoGeneral/select':
            r = {'code': 0, 'data': {'rows': [{'mo_code': 'DEMO_MO1', 'mo_stat': 2, 'prod_code': 'DEMO_P1'}]}}
        elif p == 'demo/demoDoc/select':
            cd = Fake.conds(body)
            row = {'doc_code': cd.get('doc_code') or 'DEMO_D1', 'org_code': 'DEMO_ORG', 'doc_stat': Fake.doc_stat}
            ok = all(str(row.get(k)) == str(v) for k, v in cd.items() if k in row)
            r = {'code': 0, 'data': {'rows': [row] if ok else []}}
        elif p == 'demo/demoDoc/confirm':
            if Fake.doc_stat != 1:
                r = {'code': 1, 'message': 'DEMO0001：单据 DEMO_D1 不是待确认状态，不能操作。'}
            else:
                Fake.doc_stat = 2
                Fake.inc += 1
                Fake.events[Fake.inc] = 'EVT_DEMO00001'
                r = {'code': 0, 'message': 'ok'}
        elif p == 'test/fakeDoc/save':
            Fake.inc += 1
            Fake.events[Fake.inc] = 'EVT_TEST00001'
            r = {'code': 0, 'message': 'ok', 'data': {'value': {'echo': body.get('value', {}).get('doc_code')}}}
        elif p == 'test/fakeDoc/silent':
            r = {'code': 0, 'message': 'ok'}
        elif p == 'test/fakeDoc/fail':
            r = {'code': 1, 'message': 'SYS0037：方案编码不允许为空。'}
        else:
            r = {'code': 1, 'message': 'unknown ' + p}
        data = json.dumps(r, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def offline():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fake)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    tmp = tempfile.mkdtemp(prefix='pangu_mcp_')
    base = json.load(open(os.path.join(ROOT, 'mcp_config.example.json'), encoding='utf-8-sig'))

    def cfg(**over):
        c = dict(base, env_label='离线假网关', write_allowed_gateways=[f'127.0.0.1:{port}'],
                 pangu_config=os.path.join(tmp, 'none.json'), log_dir=os.path.join(tmp, 'logs'),
                 report_dir=os.path.join(tmp, 'reports'),
                 kb_dir=os.path.normpath(os.path.join(ROOT, base['kb_dir'])))
        c.update(over)
        fp = os.path.join(tmp, f'cfg_{len(os.listdir(tmp))}.json')
        json.dump(c, open(fp, 'w', encoding='utf-8'), ensure_ascii=False)
        return fp

    env = dict(os.environ, PANGU_GW=f'http://127.0.0.1:{port}', PANGU_USER='demo_user', PANGU_PASS=FAKE_PASS,
               NO_PROXY='127.0.0.1,localhost', no_proxy='127.0.0.1,localhost')
    env.pop('DELIVERYOS_READONLY', None)
    results = []

    def t(name, cond, info=''):
        results.append((name, bool(cond), info))
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  ← {str(info)[:300]}'))

    # ---------- confirm 模式 ----------
    c = Client(env, ['--config', cfg()])
    r = c.init()
    t('initialize 返回 serverInfo', r['result']['serverInfo']['name'] == 'pangus-mom', r)
    t('版本号 1.0.0', r['result']['serverInfo']['version'] == '1.0.0', r['result']['serverInfo'])
    tools = {x['name']: x for x in c.rpc('tools/list')['result']['tools']}
    t('工具数量 13', len(tools) == 13, list(tools))
    t('写工具标注 destructiveHint', all(tools[n]['annotations']['destructiveHint'] for n in
                                       ('pangus_call_api', 'pangus_pda_flow', 'pangus_run_scenario')))
    t('读工具标注 readOnlyHint', all(tools[n]['annotations']['readOnlyHint'] for n in
                                    ('pangus_query', 'pangus_search_kb', 'pangus_env_status')))
    t('未知方法 -32601', c.rpc('no/such')['error']['code'] == -32601)

    r = c.call('pangus_env_status', {'test_login': True})
    keys = {'ok', 'status', 'summary', 'data', 'error', 'next_steps', 'risk', 'evidence', 'meta'}
    t('统一返回字段齐全', keys <= set(r), set(r))
    t('env_status 可写且登录成功', r['ok'] and r['data']['writes_allowed'] and r['data']['login'] == 'ok', r)

    r = c.call('pangus_search_kb', {'query': '演示 单据'})
    t('知识库搜索有结果', r['ok'] and r['data']['results'], r['summary'])
    p = r['data']['results'][0]['path']
    r = c.call('pangus_read_kb', {'path': p, 'max_lines': 20})
    t('读知识库文档', r['ok'] and r['data']['text'], r['summary'])
    r = c.call('pangus_read_kb', {'path': '../config.example.json'})
    t('读知识库不能越界', not r['ok'], r['summary'])
    r = c.call('pangus_lookup_error', {'text': 'SYS0037：排位表明细不允许为空。'})
    t('报错码 SYS0037 命中', r['ok'] and r['data']['matches'] and 'SYS0037' in r['data']['matches'][0]['codes'], r)
    r = c.call('pangus_lookup_error', {'text': 'PDA 报 wms_mn_mtrl_dt_table does not exist'})
    t('误判对照给出取表解法', 'tableComponents' in json.dumps(r['data'], ensure_ascii=False), r)
    r = c.call('pangus_find_menu', {'keyword': '演示单据'})
    t('菜单查找（示例菜单表）', r['ok'] and r['data']['menus'] and r['data']['menus'][0].get('select_api'), r)
    r = c.call('pangus_list_scenarios', {})
    t('示例场景包 2 个，1 个有执行规格', len(r['data']['scenarios']) == 2 and
      sum(x['has_exec_spec'] for x in r['data']['scenarios']) == 1, r['summary'])
    r = c.call('pangus_get_scenario', {'id': 'SP-DEMO-01'})
    t('场景包详情含执行规格', r['ok'] and r['data']['exec_spec']['steps'], r['summary'])

    r = c.call('pangus_query', {'table': 'bs/bsMoGeneral', 'model': 'bs_mo_general', 'where': {'mo_code': 'DEMO_MO1'}})
    t('查询返回行', r['ok'] and r['data']['count'] == 1, r)
    r = c.call('pangus_query', {'table': 'bs/../system'})
    t('非法表名拒绝', not r['ok'], r['summary'])
    r = c.call('pangus_query', {'table': 'no/suchTable'})
    t('查询失败不当成 0 行', r['status'] == 'failed', r['summary'])
    r = c.call('pangus_recent_events', {})
    t('读事件', r['ok'] and r['data']['latest_inc'] == Fake.inc, r['summary'])
    r = c.call('pangus_check_scenario', {'id': 'SP-DEMO-01', 'vars': {'doc': 'DEMO_D1'}})
    t('前置检查通过', r['status'] == 'done' and r['data'].get('steps'), r['summary'])
    r = c.call('pangus_check_scenario', {'id': 'SP-DEMO-01'})
    t('前置检查缺变量会提示', r['error'] and r['error']['code'] == 'VARS', r['summary'])
    r = c.call('pangus_check_scenario', {'id': 'SP-DEMO-02'})
    t('没有执行规格会提示', r['error'] and r['error']['code'] == 'NO_SPEC', r['summary'])

    # 写：确认流程
    args = {'path': 'test/fakeDoc/save', 'value': {'doc_code': 'DEMO_D1'}, 'expect_events': ['EVT_TEST00001']}
    n0 = Fake.calls.count('test/fakeDoc/save')
    r = c.call('pangus_call_api', args)
    t('写第一次只给计划', r['status'] == 'needs_confirmation' and r['data']['confirm_token'], r)
    t('计划阶段没有发请求', Fake.calls.count('test/fakeDoc/save') == n0)
    tok = r['data']['confirm_token']
    r2 = c.call('pangus_call_api', dict(args, value={'doc_code': 'DEMO_D2'}, confirm_token=tok))
    t('改了参数的令牌被拒', r2['status'] == 'refused', r2)
    r = c.call('pangus_call_api', args)
    tok = r['data']['confirm_token']
    r = c.call('pangus_call_api', dict(args, confirm_token=tok))
    t('确认后执行并三重回读通过', r['status'] == 'done' and any('EVT_TEST00001' in e for e in r['evidence']), r)
    t('执行时只发一次请求', Fake.calls.count('test/fakeDoc/save') == n0 + 1)
    r = c.call('pangus_call_api', dict(args, confirm_token=tok))
    t('令牌只能用一次', r['status'] == 'refused', r['summary'])

    a2 = {'path': 'test/fakeDoc/silent', 'value': {'x': 1}}
    tok = c.call('pangus_call_api', a2)['data']['confirm_token']
    r = c.call('pangus_call_api', dict(a2, confirm_token=tok))
    t('code=0 但无事件 → unverified', r['status'] == 'unverified', r)
    a3 = {'path': 'test/fakeDoc/fail', 'value': {'x': 1}}
    tok = c.call('pangus_call_api', a3)['data']['confirm_token']
    r = c.call('pangus_call_api', dict(a3, confirm_token=tok))
    t('失败时自动附报错解法', r['status'] == 'failed' and r['error']['code'] == 'SYS0037' and r['error']['fix'], r)

    r = c.call('pangus_call_api', {'path': 'bs/bsOrgPrm/save', 'value': {'org_code': 'X'}})
    t('组织策略路径拒绝', r['status'] == 'refused', r['summary'])
    r = c.call('pangus_call_api', {'path': 'bs/bsShift/save', 'value': {'_menu_code_': 'bs2390.001'}})
    t('组织策略菜单拒绝', r['status'] == 'refused', r['summary'])
    r = c.call('pangus_call_api', {'path': 'bs/bsMoGeneral/delete', 'value': {'mo_code': 'X'}})
    t('删除类默认拒绝', r['status'] == 'refused' and r['risk'] == 'high', r['summary'])
    r = c.call('pangus_call_api', {'path': 'bs/bsMoGeneral/select', 'value': {}})
    t('写工具不接受 select', r['status'] == 'failed')
    sa = {'id': 'SP-DEMO-01', 'vars': {'doc': 'DEMO_D1'}}
    r = c.call('pangus_run_scenario', sa)
    t('场景执行先给计划', r['status'] == 'needs_confirmation' and len(r['data']['plan']['steps']) == 3, r['summary'])
    t('计划阶段单据未被确认', Fake.doc_stat == 1)
    r = c.call('pangus_run_scenario', dict(sa, confirm_token=r['data']['confirm_token']))
    t('场景执行三重回读通过并出报告', r['status'] == 'done' and r['data'].get('report')
      and any('EVT_DEMO00001' in e for e in r['evidence']), r)
    tok = c.call('pangus_run_scenario', sa)['data']['confirm_token']
    r = c.call('pangus_run_scenario', dict(sa, confirm_token=tok))
    t('前置不满足时失败即停并附解法', r['status'] == 'failed' and r['data'].get('halted_at') == 1, r['summary'])
    c.close()

    # ---------- 只读模式 ----------
    c = Client(env, ['--config', cfg(mode='readonly')])
    c.init()
    r = c.call('pangus_call_api', args)
    t('只读模式拒绝写', r['status'] == 'refused' and 'readonly' in r['error']['message'], r['summary'])
    r = c.call('pangus_query', {'table': 'bs/bsMoGeneral', 'model': 'bs_mo_general'})
    t('只读模式仍可查询', r['ok'], r['summary'])
    c.close()
    env_ro = dict(env, DELIVERYOS_READONLY='1')
    c = Client(env_ro, ['--config', cfg()])
    c.init()
    r = c.call('pangus_env_status', {})
    t('环境变量强制只读', r['data']['mode'] == 'readonly' and not r['data']['writes_allowed'], r['data'])
    c.close()

    # ---------- 不在白名单 ----------
    c = Client(env, ['--config', cfg(write_allowed_gateways=['10.0.0.1:1'])])
    c.init()
    r = c.call('pangus_call_api', args)
    t('非白名单环境拒绝写', r['status'] == 'refused' and '白名单' in r['error']['message'], r['summary'])
    raw = ''.join(c.raw)
    c.close()

    # ---------- 脱敏 ----------
    logs = ''
    for root, _, files in os.walk(tmp):
        for f in files:
            if f.endswith(('.jsonl', '.md')):
                logs += open(os.path.join(root, f), encoding='utf-8').read()
    t('审计日志已生成', 'pangus_call_api' in logs)
    t('日志和输出里没有密码', FAKE_PASS not in logs and FAKE_PASS not in raw)
    t('日志里没有 access_token', 'tok-xyz' not in logs)
    srv.shutdown()
    bad = [x for x in results if not x[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} 通过')
    return 0 if not bad else 1


# ---------------------------------------------------------------- 真实环境（只读）
def subst(o, vs):
    if isinstance(o, str):
        return re.sub(r'\$\{(\w+)\}', lambda m: str(vs.get(m.group(1), m.group(0))), o)
    if isinstance(o, list):
        return [subst(x, vs) for x in o]
    if isinstance(o, dict):
        return {k: subst(v, vs) for k, v in o.items()}
    return o


def judge(res, exp, state):
    probs = []
    if 'ok' in exp and res.get('ok') != exp['ok']:
        probs.append(f"ok={res.get('ok')} {res.get('summary')}")
    if 'status' in exp and res.get('status') != exp['status']:
        probs.append(f"status={res.get('status')}")
    d = res.get('data') or {}
    if 'min_rows' in exp and (d.get('count') or 0) < exp['min_rows']:
        probs.append(f"行数 {d.get('count')} < {exp['min_rows']}")
    if 'exact_count' in exp and d.get('count') != exp['exact_count']:
        probs.append(f"行数 {d.get('count')} ≠ {exp['exact_count']}")
    if 'data_contains' in exp and exp['data_contains'] not in json.dumps(d, ensure_ascii=False):
        probs.append(f"结果里没有「{exp['data_contains']}」")
    if 'min_events' in exp:
        ev = d.get('events') or []
        if exp.get('event_after_start'):
            ev = [e for e in ev if int(e.get('bslog_inc') or 0) > int(state.get('start_inc') or 0)]
        if len(ev) < exp['min_events']:
            probs.append(f"事件 {len(ev)} < {exp['min_events']}")
    return probs


def live(argv):
    only = argv[argv.index('--case') + 1] if '--case' in argv else None
    phase = argv[argv.index('--phase') + 1] if '--phase' in argv else 'all'
    vs_cli = {}
    for i, a in enumerate(argv):
        if a == '--var':
            k, v = argv[i + 1].split('=', 1)
            vs_cli[k] = v
    state_fp = os.path.join(ROOT, 'logs', 'eval_state.json')
    state = json.load(open(state_fp, encoding='utf-8')) if os.path.exists(state_fp) else {}
    c = Client(dict(os.environ))
    c.init()
    print(c.call('pangus_env_status', {})['summary'])
    total_bad = 0
    for fp in sorted(os.listdir(os.path.join(HERE, 'cases'))):
        if fp.startswith('_') or not fp.endswith('.json'):
            continue
        case = json.load(open(os.path.join(HERE, 'cases', fp), encoding='utf-8'))
        if only and case['id'] != only:
            continue
        vs = dict(case.get('vars') or {})
        vs.update(vs_cli)
        miss = [k for k, v in vs.items() if v in ('', None)]
        print(f"\n== {case['id']} {case['title']}")
        if miss:
            print('   跳过：缺变量', ', '.join(miss), '（用 --var 给出）')
            continue
        st = state.setdefault(case['id'], {})
        if phase in ('pre', 'all'):
            for p in case.get('preconditions', []):
                r = c.call(p['tool'], subst(p['args'], vs))
                probs = judge(r, p.get('expect', {}), st)
                print('   前置', '通过' if not probs else '不通过', p['desc'], '；'.join(probs))
                total_bad += bool(probs)
            if case.get('kind') == 'write':
                st['start_inc'] = c.call('pangus_recent_events', {'size': 1})['data'].get('latest_inc')
                print(f"   起点事件号 {st['start_inc']}；现在让 AI 完成任务：{subst(case['input'], vs)}")
                if phase == 'all':
                    print('   写类用例请分 --phase pre / --phase post 跑')
                    continue
        if phase in ('post', 'all'):
            for asr in case.get('assertions', []):
                r = c.call(asr['tool'], subst(asr['args'], vs))
                probs = judge(r, asr.get('expect', {}), st)
                print('   断言', '通过' if not probs else '不通过', asr['desc'], '；'.join(probs))
                total_bad += bool(probs)
    os.makedirs(os.path.dirname(state_fp), exist_ok=True)
    json.dump(state, open(state_fp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    c.close()
    return 0 if not total_bad else 1


if __name__ == '__main__':
    if '--offline' in sys.argv:
        sys.exit(offline())
    if '--live' in sys.argv:
        sys.exit(live(sys.argv))
    print(__doc__)
