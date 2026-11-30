# -*- coding: utf-8 -*-
"""PDA 步骤机通用驱动。

按服务端返回的页面元数据 pda_html_vo 驱动任意 PDA 步骤机：
  - info()   打印当前步骤、表单字段、表格组件、按钮、对话框
  - step()   把上一步 pda_data.value 原样回传，只追加本步字段
  - resend() 应答确认对话框：原请求重发 + 对话框字段='y'/'n'
  - load_table() 按 tableComponents[].url 取表格数据（解 `columnCode does not exist`）
  - evts()   提交后 3 秒读 bsLog 新增事件

用法：
    from pangu import pda as G
    G.login()
    r = G.init('<PDA 步骤机接口>', '<menu_code>', org='<组织编码>')
    G.info('init', r)
    r = G.step('<PDA 步骤机接口>', r, {'<本步字段>': 'DEMO_XXX'})
"""
import copy
import json
import time

from . import client as P


def login():
    for i in range(10):
        try:
            P.login(force=True)
            return True
        except Exception as e:  # 网关偶发超时
            print('[login retry %d] %s' % (i + 1, str(e)[:80]), flush=True)
            time.sleep(min(8, 2 + i))
    return False


def attr_type(v):
    if isinstance(v, dict):
        return 'dataTable' if 'rows' in v else 'o'
    if isinstance(v, bool):
        return 's'
    if isinstance(v, int):
        return 'i'
    if isinstance(v, float):
        return 'n'
    return 's'


def call(path, value, retries=8):
    body = {'value': value,
            'attributes': [{'name': k, 'type': attr_type(v)} for k, v in value.items()]}
    return P.api(path, body, retries=retries)


def val(r):
    return (r.get('data') or {}).get('value') or {}


def pv(r):
    return copy.deepcopy((val(r).get('pda_data') or {}).get('value') or {})


def vo(r):
    v = val(r)
    return v.get('pda_html_vo') or (v.get('pda_data') or {}).get('pda_html_vo') or {}


def info(tag, r, full=False):
    p = pv(r); h = vo(r); sm = h.get('stepModel') or {}
    print('==', tag, 'code', r.get('code'), 'msg', str(r.get('message'))[:300], '| step',
          sm.get('currentStep') or p.get('current_step'), '->', sm.get('nextStep') or p.get('next_step'), flush=True)
    fc = (h.get('formComponent') or {}).get('components') or []
    if fc:
        print('   FORM', [(c.get('name'), c.get('tag'), c.get('label'), c.get('url')) for c in fc])
    tcs = h.get('tableComponents') or []
    if tcs:
        print('   TABLES', [(t.get('name'), t.get('url'), t.get('multiSelect')) for t in tcs])
    bc = h.get('buttonComponents') or []
    if bc:
        print('   BTNS', [b.get('name') for b in bc])
    dc = h.get('dialogComponent')
    if dc:
        print('   DIALOG', json.dumps(dc, ensure_ascii=False)[:600])
    sc = {k: x for k, x in p.items() if not isinstance(x, (dict, list)) and x not in (None, '')}
    print('   PV', json.dumps(sc, ensure_ascii=False)[:6000 if full else 1800])
    return r


def init(path, menu, org, extra=None):
    v = {'_menu_code_': menu, 'org_code': org, 'select_org_skip_to_next': 'y'}
    v.update(extra or {})
    return call(path, v)


LAST = {'v': None}


def step(path, prev, fields=None, drop=None):
    v = pv(prev)
    v.update(fields or {})
    for k in (drop or []):
        v.pop(k, None)
    LAST['v'] = copy.deepcopy(v)
    return call(path, v)


def resend(path, fields):
    """应答确认框：上一次请求原样重发，加上对话框字段。"""
    v = copy.deepcopy(LAST['v']); v.update(fields or {})
    LAST['v'] = copy.deepcopy(v)
    return call(path, v)


def load_table(prev, name=None, extra=None):
    """按 tableComponents[].url 取表；返回 (表名, 表数据, 原始响应)。
    取回的表原样放进下一步 fields：{表名: 表数据}。"""
    h = vo(prev); p = pv(prev); p.update(extra or {})
    for t in h.get('tableComponents') or []:
        if name and t['name'] != name:
            continue
        r = call(t['url'].lstrip('/'), p)
        tab = val(r).get(t['name'])
        if tab is None:
            d = r.get('data') or {}
            tab = d if 'rows' in d else None
        print('   LOAD', t['name'], t['url'], 'code', r.get('code'), 'rows', len((tab or {}).get('rows') or []))
        return t['name'], tab, r
    return None, None, None


def last_inc():
    rows = P.bslog(size=1)
    return int(rows[0].get('bslog_inc') or 0) if rows else 0


def evts(before):
    time.sleep(3)
    out = [x for x in P.bslog(size=40) if int(x.get('bslog_inc') or 0) > before]
    for x in out:
        print('EVT', x.get('bslog_inc'), x.get('evt_code'), x.get('evt_date'), x.get('lpn'), x.get('mo_code'))
    return out
