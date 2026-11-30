# -*- coding: utf-8 -*-
"""场景包执行器：按执行规格（JSON）逐步调盘古 MOM 接口，三重回读，输出证据报告。

    python -m pangu.scenario <规格.json> [--var 名=值 ...] [--check-only] [--out 报告.md]

规格放在 knowledge/scenarios/exec/SP-xxx.json，完整模板见 knowledge/scenarios/exec/_TEMPLATE.json：
{
  "id": "SP-<模块>-<序号>", "title": "...",
  "vars": {"org": "<组织编码>", "doc": ""},          # 默认变量；--var 覆盖；值为空的必须由 --var 给出
  "steps": [
    {"name": "前置：...", "type": "select", "check": true, "table": "<模块>/<表>", "model": "<model>",
     "where": {"org_code": "${org}"}, "expect": {"min_rows": 1}, "save": {"x": "rows[0].<字段>"}},
    {"name": "WEB 动作", "type": "api", "path": "<模块>/<资源>/<动作>",
     "value": {...}, "envelope": "value",                # value=动作类信封（自动生成 attributes）；raw=原样发送
     "expect": {"code": 0, "events": ["EVT_<模块><序号>"]}},
    {"name": "PDA 动作", "type": "pda", "path": "<PDA 步骤机接口>", "menu": "<menu_code>",
     "flow": [{"fields": {...}}, {"load_table": "<表格组件名>"}, {"resend": {"<确认框字段>": "y"}}],
     "expect": {"events": ["EVT_<模块><序号>"]}},
    {"name": "回读", "type": "select", ..., "expect": {"field": {"<状态字段>": 2}}}
  ]
}
- check=true 的步骤只读；--check-only 只跑这些步骤（前置检查，不写数据）。
- 每个写步骤后等 3 秒读 bsLog 新增事件；expect.events 列出的事件必须出现。
- code=0 不等于成功：没有 events / 回读 expect 的写步骤在报告里标「未验证」。
"""
import copy
import datetime
import json
import os
import re
import sys
import time

from . import client as P
from . import pda as G

VAR = re.compile(r'\$\{(\w+)\}')


def subst(obj, vs):
    if isinstance(obj, str):
        m = VAR.fullmatch(obj)
        if m:
            return vs.get(m.group(1), obj)
        return VAR.sub(lambda m: str(vs.get(m.group(1), m.group(0))), obj)
    if isinstance(obj, list):
        return [subst(x, vs) for x in obj]
    if isinstance(obj, dict):
        return {k: subst(v, vs) for k, v in obj.items()}
    return obj


def pick(data, path):
    cur = data
    for part in re.findall(r'[^.\[\]]+|\[\d+\]', path):
        if part.startswith('['):
            idx = int(part[1:-1])
            cur = cur[idx] if isinstance(cur, list) and len(cur) > idx else None
        else:
            cur = cur.get(part) if isinstance(cur, dict) else None
        if cur is None:
            return None
    return cur


def last_inc():
    rows = P.bslog(size=1)
    return int(rows[0].get('bslog_inc') or 0) if rows else 0


def new_events(before):
    time.sleep(3)
    return [x for x in P.bslog(size=60) if int(x.get('bslog_inc') or 0) > before]


def do_select(st):
    conds = [{'columnCode': k, 'operationCode': 'eq', 'value': v} for k, v in (st.get('where') or {}).items()]
    body = {'pageNo': 1, 'pageSize': st.get('size', 50), 'modelCode': st.get('model', ''),
            'selectModel': st.get('select_model', 'complete'), 'includeTotal': 'y',
            'conditionGroups': [{'type': 'group', 'logic': 'and', 'conditionGroups': [], 'conditions': conds}]}
    if st.get('menu'):
        body['menuCode'] = st['menu']
    rows, ok, msg = [], False, ''
    for _ in range(3):                       # 单次 0 条不可信（token/网关抖动），连查取最大
        try:
            r = P.api(st['table'].rstrip('/') + '/select', body, retries=1) or {}
        except Exception as e:
            r = {'code': None, 'message': str(e)}
        if r.get('code') == 0:
            ok = True
            got = (r.get('data') or {}).get('rows') or []
            rows = got if len(got) > len(rows) else rows
            if rows:
                break
        else:
            msg = str(r.get('message'))[:150]
        time.sleep(1)
    if not ok:
        return {'code': -1, 'message': '查询失败或超时：' + (msg or '无响应'), 'rows': None}
    return {'code': 0, 'rows': rows}


def do_api(st):
    if st.get('envelope', 'value') == 'value':
        return G.call(st['path'], st['value'])
    return P.api(st['path'], st['body'])


def do_pda(st, org):
    r = G.init(st['path'], st['menu'], org, st.get('init'))
    for f in st.get('flow', []):
        if 'load_table' in f:
            name, tab, _ = G.load_table(r, f['load_table'])
            if tab is not None:
                r = G.step(st['path'], r, {name: tab})
        elif 'resend' in f:
            r = G.resend(st['path'], f['resend'])
        else:
            r = G.step(st['path'], r, f.get('fields'), f.get('drop'))
        if r.get('code') not in (0, None):
            break
    return r


def check(st, res, evts):
    exp = st.get('expect') or {}
    problems, evidence = [], []
    if res.get('code') == -1:
        problems.append(str(res.get('message')))
    elif 'code' in exp and res.get('code') != exp['code']:
        problems.append(f"code={res.get('code')} {str(res.get('message'))[:200]}")
    rows = res.get('rows')
    if rows is not None:
        evidence.append(f'{len(rows)} 行')
        if 'min_rows' in exp and len(rows) < exp['min_rows']:
            problems.append(f"行数 {len(rows)} < {exp['min_rows']}")
        for k, v in (exp.get('field') or {}).items():
            vals = [str(x.get(k)) for x in rows]
            if str(v) not in vals:
                problems.append(f'{k} 期望 {v}，实际 {vals[:3]}')
            else:
                evidence.append(f'{k}={v}')
    codes = [e.get('evt_code') for e in evts]
    for e in exp.get('events', []):
        if e in codes:
            evidence.append(f"{e}（bslog {next(x.get('bslog_inc') for x in evts if x.get('evt_code') == e)}）")
        else:
            problems.append(f'没有事件 {e}')
    verified = bool(exp.get('events') or exp.get('field') or exp.get('min_rows'))
    return problems, evidence, verified


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 1
    spec = json.load(open(args[0], encoding='utf-8'))
    vs = dict(spec.get('vars') or {})
    out = None
    check_only = '--check-only' in args
    i = 1
    while i < len(args):
        if args[i] == '--var':
            k, v = args[i + 1].split('=', 1)
            vs[k] = v
            i += 2
        elif args[i] == '--out':
            out = args[i + 1]
            i += 2
        else:
            i += 1
    missing = [k for k, v in vs.items() if v in ('', None)]
    steps = [s for s in spec['steps'] if (s.get('check') or not check_only)]
    need = {m.group(1) for s in steps for m in VAR.finditer(json.dumps(s, ensure_ascii=False))}
    missing = [k for k in missing if k in need]
    if missing:
        print('缺少变量：', ', '.join(missing), '（用 --var 名=值 给出）')
        return 2
    G.login()
    rep = [f"# 执行报告 · {spec['id']} {spec.get('title', '')}", '',
           f"- 时间：{datetime.datetime.now():%Y-%m-%d %H:%M:%S}（本机）", f"- 模式：{'只做前置检查（不写数据）' if check_only else '完整执行'}",
           f"- 变量：{json.dumps(vs, ensure_ascii=False)}", '', '| # | 步骤 | 结果 | 证据 | 问题 |', '|---|---|---|---|---|']
    ok_all = True
    for n, st in enumerate(steps, 1):
        st = subst(copy.deepcopy(st), vs)
        before = 0 if st['type'] == 'select' else last_inc()
        try:
            if st['type'] == 'select':
                res = do_select(st)
            elif st['type'] == 'api':
                res = do_api(st)
            elif st['type'] == 'pda':
                res = do_pda(st, vs.get('org', ''))
            else:
                raise ValueError('未知类型 ' + st['type'])
        except Exception as e:
            res = {'code': -1, 'message': str(e)}
        evts = [] if st['type'] == 'select' else new_events(before)
        problems, evidence, verified = check(st, res, evts)
        for k, path in (st.get('save') or {}).items():
            val = pick(res, path)
            if val is not None:
                vs[k] = val
                evidence.append(f'{k}={val}')
        status = '失败' if problems else ('通过' if verified or st['type'] == 'select' else '未验证')
        ok_all = ok_all and not problems
        rep.append(f"| {n} | {st['name']} | {status} | {'；'.join(evidence)} | {'；'.join(problems)} |")
        print(n, st['name'], status, '；'.join(problems))
        if problems and st.get('stop_on_fail', True):
            rep.append(f'\n> 第 {n} 步失败后停止。先查知识库 errors/ 下的误判对照和报错码手册（或 pangus_lookup_error）。')
            break
    rep.append(f"\n**结论：{'全部通过' if ok_all else '未通过'}**")
    out = out or os.path.join(os.getcwd(), f"执行报告_{spec['id']}_{datetime.datetime.now():%Y%m%d_%H%M}.md")
    open(out, 'w', encoding='utf-8').write('\n'.join(rep) + '\n')
    print('报告 ->', out)
    return 0 if ok_all else 3


if __name__ == '__main__':
    sys.exit(main())
