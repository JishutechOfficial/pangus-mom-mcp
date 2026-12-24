# -*- coding: utf-8 -*-
"""盘古 MOM 产品线工具层。

工具分三组，名字统一为 pangus_<动作>_<对象>（其他产品包用自己的前缀并列，见 docs/CONTRACT.md）：
  知识（不连系统）：pangus_search_kb / pangus_read_kb / pangus_lookup_error / pangus_find_menu /
                    pangus_list_scenarios / pangus_get_scenario
  只读（连系统）：  pangus_env_status / pangus_query / pangus_recent_events / pangus_check_scenario
  写入（要确认）：  pangus_run_scenario / pangus_call_api / pangus_pda_flow

连接与执行在同包的 client.py（接口）、pda.py（PDA 步骤机）、scenario.py（场景执行器）。
知识库路径来自 mcp_config.json（kb_dir、scenario_dir、error_sources 等），默认指向仓库自带的 knowledge/ 示例。
环境变量 PANGUS_KB_DIR 可覆盖 kb_dir（桌面扩展设置里的「知识库文件夹」就是它）。kb_dir 下如果是
「编号目录」布局（11 场景包/、03 实测经验/ 等，见 knowledge/README.md），没有显式改过的子路径自动换成该布局。
"""
import copy
import datetime
import glob
import json
import os
import re
import sys
import time

from deliveryos_mcp import envelope as E
from deliveryos_mcp.guard import host_of, redact

CODE_RE = re.compile(r'\b([A-Z]{2,6})(\d{3,5})\b((?:/\d{3,5})*)')
TABLE_RE = re.compile(r'^[a-z][a-z0-9]*/[A-Za-z][A-Za-z0-9]*$')
PATH_RE = re.compile(r'^/?[a-z][a-z0-9]*(/[A-Za-z0-9_]+){1,6}$')
MAX_OUT = 60000

REPO_LAYOUT = {
    'scenario_dir': 'scenarios', 'scenario_exec_subdir': 'exec', 'scenario_index': '00_index.md',
    'error_sources': ['errors/error_codes.md'], 'misjudgment_sources': ['errors/misjudgments.md'],
    'menus_file': 'menus/menus.json', 'pda_routes_file': 'menus/pda_routes.json', 'draft_dir': '_草稿',
}
NUMBERED_LAYOUT = {
    'scenario_dir': '11 场景包', 'scenario_exec_subdir': '执行', 'scenario_index': '00_场景包目录.md',
    'error_sources': ['03 实测经验/报错码手册.md'], 'misjudgment_sources': ['03 实测经验/误判死结对照.md'],
    'menus_file': '07 路由与依赖/menus.json', 'pda_routes_file': '../../60_工具/pangu/scripts/pda_routes.json',
    'draft_dir': '03 实测经验/_草稿',
}


def env_kb_dir():
    v = (os.environ.get('PANGUS_KB_DIR') or '').strip()
    return '' if not v or v.startswith('${') else v


def layout(cfg, kb_dir):
    """返回知识库各子路径。编号目录布局下，仍是仓库默认值（或没写）的项自动换成编号目录的路径。"""
    numbered = os.path.isfile(os.path.join(kb_dir, NUMBERED_LAYOUT['scenario_dir'], NUMBERED_LAYOUT['scenario_index']))
    out = {}
    for k, dv in REPO_LAYOUT.items():
        v = cfg.get(k, dv)
        out[k] = NUMBERED_LAYOUT[k] if numbered and v == dv else v
    return out


def _codes(text):
    out = []
    for pre, num, more in CODE_RE.findall(text or ''):
        out.append(pre + num)
        for n in re.findall(r'\d{3,5}', more):
            out.append(pre + n)
    return out


def _bigrams(s):
    s = re.sub(r'\s+', '', (s or '').lower())
    return {s[i:i + 2] for i in range(len(s) - 1)}


class Ctx:
    """运行上下文：路径、配置、延迟加载的旧脚本模块、缓存。"""

    def __init__(self, cfg, base_dir, guard):
        self.cfg = cfg
        self.base = base_dir
        self.guard = guard
        rp = lambda p: os.path.normpath(p if os.path.isabs(p) else os.path.join(base_dir, p))
        self.kb_dir = rp(env_kb_dir() or cfg.get('kb_dir', 'knowledge'))
        kb = lambda p: os.path.normpath(p if os.path.isabs(p) else os.path.join(self.kb_dir, p))
        lay = layout(cfg, self.kb_dir)
        self.scen_dir = kb(lay['scenario_dir'])
        self.exec_dir = os.path.join(self.scen_dir, lay['scenario_exec_subdir'])
        self.scen_index = lay['scenario_index']
        self.error_sources = lay['error_sources']
        self.misjudgment_sources = lay['misjudgment_sources']
        self.menus_file = kb(lay['menus_file'])
        self.pda_routes_file = kb(lay['pda_routes_file'])
        self.draft_dir = kb((lay['draft_dir'] or REPO_LAYOUT['draft_dir']).rstrip('/\\'))
        self.kb_exclude = list(cfg.get('kb_exclude_prefixes', []))
        try:
            rel = os.path.relpath(self.draft_dir, self.kb_dir).replace('\\', '/')
        except ValueError:          # Windows 上不在同一个盘
            rel = '..'
        if not rel.startswith('..'):
            self.kb_exclude.append(rel + '/')
        self.suggested_order = cfg.get('scenario_suggested_order', '')
        self.pangu_config = rp(os.environ.get('PANGU_CONFIG') or cfg.get('pangu_config', 'config.json'))
        self.report_dir = rp(cfg.get('report_dir', 'logs/reports'))
        self.env_label = cfg.get('env_label', '未标注')
        self.prefix = cfg.get('test_data_prefix', '')
        self._mods = None
        self._kb = None
        self._errors = None

    # ---------- 接口模块 ----------
    def mods(self):
        if self._mods is None:
            from pangu import client as P   # noqa
            P.CONFIG_PATH = self.pangu_config
            from pangu import pda as G      # noqa
            from pangu import scenario as S  # noqa
            self._mods = (P, G, S)
        return self._mods

    def pangu_cfg(self):
        """只取非敏感字段；密码永不离开 pangu_api。"""
        P, _, _ = self.mods()
        c = P.config()
        return {'gw': c.get('gw', ''), 'user': c.get('user', ''), 'client_type': c.get('client_type', 'w')}

    def gateway(self):
        try:
            return self.pangu_cfg()['gw']
        except Exception:
            return ''

    # ---------- 知识库 ----------
    def kb(self):
        if self._kb is None:
            docs = []
            for fp in glob.glob(os.path.join(self.kb_dir, '**', '*.md'), recursive=True):
                rel = os.path.relpath(fp, self.kb_dir)
                if any(rel.replace(os.sep, '/').startswith(x) for x in self.kb_exclude):
                    continue
                try:
                    txt = open(fp, encoding='utf-8', errors='replace').read()
                except OSError:
                    continue
                m = re.search(r'^title:\s*[\'"]?(.+?)[\'"]?\s*$', txt[:800], re.M) or re.search(r'^#\s+(.+)$', txt, re.M)
                docs.append({'path': rel.replace('\\', '/'), 'title': (m.group(1) if m else os.path.basename(fp)).strip(),
                             'text': txt, 'low': txt.lower()})
            self._kb = docs
        return self._kb

    def errors(self):
        """报错码手册 + 误判对照（路径见配置 error_sources / misjudgment_sources）→ 错误模式库。"""
        if self._errors is not None:
            return self._errors
        src = list(self.error_sources) + list(self.misjudgment_sources)
        out = []
        for rel in src:
            fp = os.path.join(self.kb_dir, rel)
            if not os.path.exists(fp):
                continue
            txt = open(fp, encoding='utf-8', errors='replace').read()
            # ### 小节
            for sec in re.split(r'\n(?=### )', txt):
                if not sec.startswith('### '):
                    continue
                head, _, body = sec.partition('\n')
                body = body.split('\n## ')[0]
                if '|' in body and body.count('\n|') >= 2 and not re.search(r'^- ', body, re.M):
                    continue  # 纯表格小节交给下面的表格解析
                g = lambda k: (re.search(r'^- ' + k + r'[：:]\s*(.+)$', body, re.M) or [None, ''])[1]
                out.append({'codes': _codes(head + ' ' + g('原文')), 'title': head[4:].strip(),
                            'message': g('原文'), 'cause': g('根因'), 'fix': g('处置') or body.strip()[:400],
                            'ref': rel, 'text': head + '\n' + body[:1200]})
            # 表格行
            for line in txt.splitlines():
                if not line.startswith('|') or re.match(r'^\|[\s\-|:]+\|?$', line):
                    continue
                cells = [c.strip() for c in line.strip('|').split('|')]
                if not cells or cells[0] in ('码', '旧结论', '报错', '现象'):
                    continue
                codes = _codes(line)
                if rel in self.misjudgment_sources and len(cells) >= 3:
                    out.append({'codes': codes, 'title': cells[0], 'message': cells[0], 'cause': cells[1],
                                'fix': cells[2], 'ref': rel, 'text': line})
                elif codes and len(cells) >= 2:
                    out.append({'codes': codes, 'title': cells[0], 'message': cells[1] if len(cells) > 2 else '',
                                'cause': cells[1], 'fix': cells[-1], 'ref': rel, 'text': line})
        self._errors = out
        return out

    def lookup_error(self, text, limit=3):
        text = text or ''
        codes = set(_codes(text))
        hits = []
        for e in self.errors():
            score = 0
            if codes and codes & set(e['codes']):
                score += 100
            if text:
                a, b = _bigrams(text[:300]), _bigrams(e['text'])
                if a:
                    score += int(40 * len(a & b) / len(a))
            if score >= 25:
                hits.append((score, e))
        hits.sort(key=lambda x: -x[0])
        seen, res = set(), []
        for s, e in hits:
            k = (e['ref'], e['title'])
            if k in seen:
                continue
            seen.add(k)
            res.append({'score': s, **{x: e[x] for x in ('codes', 'title', 'message', 'cause', 'fix', 'ref')}})
            if len(res) >= limit:
                break
        return res

    def enrich_failure(self, summary, message, risk='read', data=None, evidence=None, extra_steps=None):
        hits = self.lookup_error(message, 1)
        steps = list(extra_steps or [])
        cause = fix = ref = ''
        code = (_codes(message) or [''])[0]
        if hits:
            h = hits[0]
            cause, fix, ref = h['cause'], h['fix'], h['ref']
            steps.insert(0, f'先按已知解法处理：{fix}（出处 {ref}）')
        steps.append('不要急着下「平台缺陷」结论；先查知识库里的误判对照（可用 pangus_lookup_error）')
        return E.failed(summary, code=code, message=str(message)[:500], cause=cause, fix=fix, ref=ref,
                        data=data, next_steps=steps, risk=risk, evidence=evidence)

    # ---------- 场景包 ----------
    def scenario_dir(self):
        return self.scen_dir

    def scenarios(self):
        d = self.scenario_dir()
        idx = os.path.join(d, self.scen_index)
        rows = []
        if os.path.exists(idx):
            for line in open(idx, encoding='utf-8').read().splitlines():
                m = re.match(r'^\|\s*\[(SP-[A-Z]+-\d+)\]\(([^)]+)\)\s*\|(.+)\|\s*$', line)
                if m:
                    cells = [c.strip() for c in m.group(3).split('|')]
                    rows.append({'id': m.group(1), 'title': cells[0], 'module': cells[1], 'industry': cells[2],
                                 'steps': cells[3]})
        for r in rows:
            sp = self.spec(r['id'])
            r['has_exec_spec'] = bool(sp)
            if sp:
                r['check_steps'] = sum(1 for s in sp['steps'] if s.get('check'))
                r['write_steps'] = sum(1 for s in sp['steps'] if s['type'] != 'select')
        return rows

    def spec(self, sid):
        fp = os.path.join(self.exec_dir, f'{sid}.json')
        if not os.path.exists(fp):
            return None
        return json.load(open(fp, encoding='utf-8'))

    def scenario_md(self, sid):
        for fp in glob.glob(os.path.join(self.scenario_dir(), f'{sid}_*.md')):
            return os.path.relpath(fp, self.kb_dir).replace('\\', '/'), open(fp, encoding='utf-8').read()
        return None, ''


# ======================================================================
def _trim_rows(rows, fields, max_rows):
    rows = rows or []
    out = []
    for r in rows[:max_rows]:
        if fields:
            r = {k: r.get(k) for k in fields}
        out.append(r)
    s = json.dumps(out, ensure_ascii=False)
    note = ''
    if len(s) > MAX_OUT:
        out = [{k: v for k, v in r.items() if not isinstance(v, (dict, list))} for r in out]
        note = '结果过大，已去掉嵌套子表；需要子表请用 fields 指定或缩小条件'
        while len(json.dumps(out, ensure_ascii=False)) > MAX_OUT and len(out) > 1:
            out = out[:max(1, len(out) // 2)]
    return out, note


def _relogin_if_needed(ctx, fn):
    P, _, _ = ctx.mods()
    r = fn()
    msg = str((r or {}).get('message') or '')
    if (r or {}).get('code') not in (0, None) and re.search(r'token|登录|login|过期|unauthori|认证', msg, re.I):
        P.login(force=True)
        r = fn()
    return r


def _select(ctx, st):
    _, _, S = ctx.mods()
    return _relogin_if_needed(ctx, lambda: S.do_select(st))


def _readback(ctx, rb, vs=None):
    _, _, S = ctx.mods()
    st = S.subst(copy.deepcopy(rb), vs or {})
    st.setdefault('type', 'select')
    res = _select(ctx, st)
    problems, evidence, _ = S.check(st, res, [])
    return problems, evidence, res


def _exec_write(ctx, kind, st, org=''):
    """执行一个写步骤并做三重回读：code、bsLog 事件、业务表字段。"""
    P, G, S = ctx.mods()
    before = S.last_inc()
    if kind == 'api':
        res = S.do_api(st)
    else:
        res = S.do_pda(st, org)
    evts = S.new_events(before)
    problems, evidence, verified = S.check(st, res, evts)
    if not problems and st.get('readback'):
        p2, e2, _ = _readback(ctx, st['readback'])
        problems += p2
        evidence += e2
        verified = True
    events = [{'bslog_inc': e.get('bslog_inc'), 'evt_code': e.get('evt_code'), 'mo_code': e.get('mo_code'),
               'lpn': e.get('lpn')} for e in evts[:30]]
    return res, problems, evidence, verified, events


def _write_report(ctx, title, rows, ok):
    os.makedirs(ctx.report_dir, exist_ok=True)
    fn = os.path.join(ctx.report_dir, f'{re.sub(r"[^A-Za-z0-9_-]", "_", title)}_{datetime.datetime.now():%Y%m%d_%H%M%S}.md')
    lines = [f'# 执行报告 · {title}', '', f'- 时间：{datetime.datetime.now():%Y-%m-%d %H:%M:%S}（本机）',
             f'- 环境：{ctx.env_label}（{host_of(ctx.gateway())}）', '',
             '| # | 步骤 | 结果 | 证据 | 问题 |', '|---|---|---|---|---|']
    for i, r in enumerate(rows, 1):
        lines.append(f"| {i} | {r['name']} | {r['status']} | {'；'.join(r['evidence'])} | {'；'.join(r['problems'])} |")
    lines.append(f"\n**结论：{'全部通过' if ok else '未通过'}**")
    open(fn, 'w', encoding='utf-8').write(ctx.guard.scrub_text('\n'.join(lines)) + '\n')
    return fn


def _gate(ctx, tool, args, path_risks, plan):
    """统一写闸门。path_risks: [(path, payload)]。返回 None 表示放行，否则返回信封。"""
    gw = ctx.gateway()
    worst = 'low'
    order = {'read': 0, 'low': 1, 'medium': 2, 'high': 3}
    for path, payload in path_risks:
        allowed, risk, why, steps = ctx.guard.check_write(gw, path, payload)
        if order[risk] > order[worst]:
            worst = risk
        if not allowed:
            return E.refused(f'已拒绝写入：{path}', why, steps, risk=risk, data={'plan': plan})
    tok = args.get('confirm_token')
    if not tok:
        auto, why_not = ctx.guard.auto_approve(ctx.env_label, worst, [p for _, p in path_risks])
        if auto:
            ctx.guard.audit(tool + ' · 测试环境免确认', args,
                            {'ok': True, 'status': 'auto_approved', 'risk': worst,
                             'summary': f'{ctx.env_label} 满足免确认条件，直接执行'}, 0)
            return None
        t = ctx.guard.issue(tool, args)
        plan = dict(plan, environment=f'{ctx.env_label}（{host_of(gw)}）', risk=worst,
                    reminders=[f'只用带项目前缀 {ctx.prefix} 的测试数据' if ctx.prefix else '只用测试数据',
                               '不改已有单据的属性/子表/状态，用新单承载',
                               'code=0 不等于成功，执行后看事件码和回读'])
        if ctx.guard.auto_test:
            plan = dict(plan, auto_confirm_skipped=why_not)
        return E.needs_confirmation('写操作需要用户确认后才执行', plan, t, worst, ctx.guard.ttl)
    ok, why = ctx.guard.redeem(tool, args, tok)
    if not ok:
        return E.refused('确认令牌校验失败', why, ['不带 confirm_token 重新调用，拿新计划给用户确认'], risk=worst)
    return None


# ======================================================================
from . import setup_hooks  # noqa: E402


def register(srv, ctx):
    T = srv.tool

    # ------------------------------------------------------------ 配置
    @T(name='pangus_setup', title='打开配置向导',
       description='在用户电脑的浏览器里打开本机配置页（只监听 127.0.0.1，一次性链接），由用户本人填写网关地址、账号密码、环境名称和写入白名单。'
                   '密码存进系统凭据管理器；配置所有 AI 客户端共用，填一次即可；保存后下一次调用工具即生效。'
                   '没配置、登录失败需要改连接、或用户想开关写入时调用。返回链接，浏览器没自动打开时把链接给用户。',
       schema={'type': 'object', 'properties': {}})
    def setup(a):
        info = setup_hooks.open_wizard()
        st = info['status']
        return E.done('已打开配置向导' if info['browser_opened'] else '配置向导已就绪，请把链接给用户',
                      {'url': info['url'], 'browser_opened': info['browser_opened'], 'setup': st},
                      next_steps=[info['tell_user']] + (['当前还缺：' + '、'.join(st['missing'])] if st['missing'] else []))

    # ------------------------------------------------------------ 知识
    @T(name='pangus_search_kb', title='搜索盘古 AI 知识库',
       description='在盘古 MOM 知识库（场景包、报错码手册、误判对照、你自己放进 knowledge/ 的文档）里按关键词搜索，返回文档路径和命中片段。'
                   '不连系统。遇到不会的业务操作、报错、前置条件，先搜这里。',
       schema={'type': 'object', 'properties': {
           'query': {'type': 'string', 'description': '关键词，多个用空格分开，如「上料 前置」'},
           'folder': {'type': 'string', 'description': '可选：只搜某个子目录，如「scenarios」「errors」'},
           'limit': {'type': 'integer', 'default': 8, 'maximum': 30}}, 'required': ['query']})
    def search_kb(a):
        q = (a.get('query') or '').strip()
        if not q:
            return E.failed('query 不能为空', code='ARG')
        terms = [t.lower() for t in q.split() if t.strip()]
        folder = (a.get('folder') or '').strip()
        hits = []
        for d in ctx.kb():
            if folder and not d['path'].startswith(folder):
                continue
            score, first = 0, -1
            for t in terms:
                c = d['low'].count(t)
                if c:
                    score += min(c, 8) + (6 if t in d['title'].lower() else 0)
                    i = d['low'].find(t)
                    first = i if first < 0 else min(first, i)
            if score and len([t for t in terms if t in d['low']]) == len(terms):
                score += 10
            if score:
                hits.append((score, first, d))
        hits.sort(key=lambda x: -x[0])
        res = []
        for score, first, d in hits[:min(int(a.get('limit') or 8), 30)]:
            s = max(0, first - 120)
            res.append({'path': d['path'], 'title': d['title'], 'score': score,
                        'snippet': re.sub(r'\s+', ' ', d['text'][s:s + 360])})
        if not res:
            return E.done('没有命中', {'results': []},
                          ['换更短或同义的关键词再搜', '试 pangus_find_menu 按菜单名找', '试 pangus_lookup_error 按报错原文找'])
        return E.done(f'命中 {len(hits)} 篇，返回前 {len(res)} 篇', {'results': res},
                      ['用 pangus_read_kb 读全文的相关段落'])

    @T(name='pangus_read_kb', title='读取知识库文档',
       description='按 pangus_search_kb 返回的 path 读取知识库文档的一段（按行）。只能读知识库目录内的文件。',
       schema={'type': 'object', 'properties': {
           'path': {'type': 'string'}, 'start_line': {'type': 'integer', 'default': 1},
           'max_lines': {'type': 'integer', 'default': 200, 'maximum': 800},
           'find': {'type': 'string', 'description': '可选：从第一处包含该文字的行开始读'}}, 'required': ['path']})
    def read_kb(a):
        fp = os.path.normpath(os.path.join(ctx.kb_dir, a.get('path', '')))
        if not fp.startswith(ctx.kb_dir + os.sep) or not os.path.isfile(fp):
            return E.failed('文件不存在或不在知识库目录内', code='ARG', next_steps=['先用 pangus_search_kb 拿到正确 path'])
        lines = open(fp, encoding='utf-8', errors='replace').read().splitlines()
        start = max(1, int(a.get('start_line') or 1))
        if a.get('find'):
            for i, l in enumerate(lines, 1):
                if a['find'] in l:
                    start = max(1, i - 3)
                    break
        n = min(int(a.get('max_lines') or 200), 800)
        seg = lines[start - 1:start - 1 + n]
        return E.done(f'{a["path"]} 第 {start}-{start + len(seg) - 1} 行（共 {len(lines)} 行）',
                      {'path': a['path'], 'start_line': start, 'total_lines': len(lines), 'text': '\n'.join(seg)},
                      [] if start - 1 + n >= len(lines) else [f'还有后续内容，用 start_line={start + n} 继续读'])

    @T(name='pangus_lookup_error', title='报错码 → 原因与解法',
       description='把盘古返回的报错原文或报错码（如 SYS0037）发进来，按知识库里的报错码手册和误判对照给出根因和处置。'
                   '写操作失败时本服务会自动查一次，结果在 error.cause / error.fix。',
       schema={'type': 'object', 'properties': {'text': {'type': 'string', 'description': '报错原文或报错码'},
                                                'limit': {'type': 'integer', 'default': 3}}, 'required': ['text']})
    def lookup_error(a):
        hits = ctx.lookup_error(a.get('text', ''), int(a.get('limit') or 3))
        if not hits:
            return E.done('知识库里没有这条报错的记录', {'matches': []},
                          ['用 pangus_search_kb 按报错里的业务名词再搜', '原则：先怀疑少传参数或前置没做全',
                           '解决后把「报错原文 → 根因 → 处置」补进 knowledge/errors/error_codes.md（欢迎提 PR）'])
        return E.done(f'找到 {len(hits)} 条相关记录', {'matches': hits}, [f'先按第一条的处置做：{hits[0]["fix"]}'])

    @T(name='pangus_kb_draft', title='把新经验存成知识库草稿',
       description='实测中遇到知识库里没有的报错、误判或做法，解决（或确认卡住）后调用：在知识库的草稿目录（默认 _草稿/，编号目录布局为 03 实测经验/_草稿/）写一篇 Markdown 草稿，'
                   '格式和报错码手册 / 误判对照一致，审核后由人合并进正式文档。只写本机文件，不连盘古系统。'
                   '不写客户名称、真实单号、IP、账号；草稿不会被 pangus_search_kb 搜到，直到合并进正式文档。',
       read_only=False, destructive=False,
       schema={'type': 'object', 'properties': {
           'kind': {'type': 'string', 'enum': ['error', 'misjudgment', 'howto'],
                    'description': 'error=报错码条目；misjudgment=误判对照（旧结论→真正原因→正解）；howto=做法/前置条件'},
           'title': {'type': 'string', 'description': '一句话标题，如「SYS0063 标签元素未定义」'},
           'error_text': {'type': 'string', 'description': '报错原文（kind=error 时必填）'},
           'cause': {'type': 'string', 'description': '根因 / 真正原因'},
           'fix': {'type': 'string', 'description': '处置 / 正解，能照着做'},
           'old_conclusion': {'type': 'string', 'description': 'kind=misjudgment 时的旧结论'},
           'scenario': {'type': 'string', 'description': '相关场景包编号，如 SP-MES-02（可选）'},
           'evidence': {'type': 'string', 'description': '复现证据：事件码、回读字段等（可选）'},
           'verified': {'type': 'boolean', 'default': False, 'description': '自己复现过填 true，否则标「待验证」'}},
           'required': ['kind', 'title', 'cause', 'fix']})
    def kb_draft(a):
        kind = a.get('kind')
        if kind == 'error' and not (a.get('error_text') or '').strip():
            return E.failed('kind=error 需要报错原文 error_text', code='ARG')
        if kind == 'misjudgment' and not (a.get('old_conclusion') or '').strip():
            return E.failed('kind=misjudgment 需要旧结论 old_conclusion', code='ARG')
        clean = lambda v: ctx.guard.scrub_text(str(v or '').strip())
        title = clean(a.get('title'))[:80]
        if not title:
            return E.failed('title 不能为空', code='ARG')
        now = datetime.datetime.now()
        trust = '实测' if a.get('verified') else '待验证'
        target = {'error': (ctx.error_sources or ['?'])[0], 'misjudgment': (ctx.misjudgment_sources or ['?'])[0],
                  'howto': '按主题放入对应文档'}[kind]
        lines = ['---', f"title: '{title.replace(chr(39), chr(39) * 2)}'", 'product: PG', 'status: 草稿',
                 f'kind: {kind}', f'trust: {trust}', f'merge_into: {target}',
                 f'scenario: {clean(a.get("scenario"))}', f'created: {now:%Y-%m-%d %H:%M}', 'source: pangus-mom-mcp',
                 '---', '']
        if kind == 'misjudgment':
            lines += [f'# 误判对照草稿：{title}', '', '| 旧结论 | 真正原因 | 正解 |', '|---|---|---|',
                      '| ' + ' | '.join(clean(a.get(k)).replace('|', '／').replace('\n', ' ')
                                       for k in ('old_conclusion', 'cause', 'fix')) + ' |']
        else:
            lines += [f'### {title}']
            if kind == 'error':
                lines.append(f'- 原文：`{clean(a.get("error_text"))}`')
            lines += [f'- 根因：{clean(a.get("cause"))}', f'- 处置：{clean(a.get("fix"))}']
        if a.get('evidence'):
            lines += ['', f'证据：{clean(a.get("evidence"))}']
        lines += ['', f'> {trust}。审核后合并进 `{target}`，再删除本草稿。']
        os.makedirs(ctx.draft_dir, exist_ok=True)
        slug = re.sub(r'[\\/:*?"<>|\s]+', '_', title)[:40].strip('_') or 'draft'
        fn = os.path.join(ctx.draft_dir, f'{now:%Y%m%d-%H%M%S}_{kind}_{slug}.md')
        open(fn, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
        rel = os.path.relpath(fn, ctx.kb_dir).replace('\\', '/')
        return E.done(f'已写入草稿 {rel}', {'path': rel, 'merge_into': target, 'trust': trust},
                      ['告诉用户草稿位置，由人审核后合并进正式文档', '没复现过的结论保持「待验证」'],
                      risk='low', evidence=[rel])

    @T(name='pangus_find_menu', title='查菜单编码与接口路径',
       description='按菜单名、菜单编码或路由片段查盘古菜单（菜单表由使用者从自己的环境导出，见 knowledge/menus/README.md）：返回 menu_code、页面路由；PDA 菜单再给出步骤机接口 url。'
                   '调 pangus_query / pangus_call_api / pangus_pda_flow 之前用它拿准确的表名和 menu。',
       schema={'type': 'object', 'properties': {'keyword': {'type': 'string'}, 'limit': {'type': 'integer', 'default': 20}},
               'required': ['keyword']})
    def find_menu(a):
        kw = (a.get('keyword') or '').strip().lower()
        if not kw:
            return E.failed('keyword 不能为空', code='ARG')
        mf = ctx.menus_file
        if not os.path.exists(mf):
            alt = mf[:-5] + '.example.json'
            if not os.path.exists(alt):
                return E.failed('没有菜单表', code='NO_MENUS',
                                next_steps=['按 knowledge/menus/README.md 从自己的环境导出 menus.json'])
            mf = alt
        menus = json.load(open(mf, encoding='utf-8'))
        routes = {}
        rf = ctx.pda_routes_file
        if os.path.exists(rf):
            routes = json.load(open(rf, encoding='utf-8'))
        res = []
        for m in menus:
            hay = f"{m.get('menu_code', '')} {m.get('menu_name', '')} {m.get('menu_url', '')}".lower()
            if kw in hay:
                r = {'menu_code': m.get('menu_code'), 'menu_name': m.get('menu_name'), 'route': m.get('menu_url')}
                pr = routes.get(m.get('menu_url') or '')
                if pr:
                    r['pda_api'] = pr.get('url')
                    if pr.get('extra'):
                        r['pda_extra_apis'] = pr['extra'][:8]
                elif m.get('menu_url') and TABLE_RE.match(m['menu_url']):
                    r['select_api'] = m['menu_url'] + '/select'
                res.append(r)
        lim = int(a.get('limit') or 20)
        if not res:
            return E.done('没有匹配的菜单', {'menus': []}, ['换关键词，或用 pangus_search_kb 搜功能索引'])
        return E.done(f'匹配 {len(res)} 个菜单', {'menus': res[:lim]},
                      ['WEB 列表类：route 就是 pangus_query 的 table', 'PDA 类：pda_api 是 pangus_pda_flow 的 path，menu_code 是 menu'])

    @T(name='pangus_list_scenarios', title='列出场景包',
       description='列出知识库里的盘古业务场景包（收料、建单投产、上料、报工、入库、质检等，社区持续补充），'
                   '以及哪些已有可执行规格（能做前置检查/自动执行）。',
       schema={'type': 'object', 'properties': {}})
    def list_scenarios(a):
        rows = ctx.scenarios()
        return E.done(f'{len(rows)} 个场景包，其中 {sum(r["has_exec_spec"] for r in rows)} 个有执行规格',
                      {'scenarios': rows, 'suggested_order': ctx.suggested_order},
                      ['用 pangus_get_scenario 看步骤和前置', '有执行规格的先跑 pangus_check_scenario 做只读前置检查'])

    @T(name='pangus_get_scenario', title='查看场景包',
       description='返回一个场景包的说明（前置配置、步骤、接口与菜单、验收、常见报错）和执行规格摘要（变量、每步读/写、期望事件）。',
       schema={'type': 'object', 'properties': {'id': {'type': 'string', 'description': '如 SP-DEMO-01'}}, 'required': ['id']})
    def get_scenario(a):
        sid = (a.get('id') or '').upper()
        path, md = ctx.scenario_md(sid)
        sp = ctx.spec(sid)
        if not md and not sp:
            return E.failed(f'没有场景包 {sid}', code='ARG', next_steps=['用 pangus_list_scenarios 看编号'])
        summary = None
        if sp:
            summary = {'vars': sp.get('vars'), 'note': sp.get('note'),
                       'steps': [{'n': i, 'name': s['name'], 'type': s['type'],
                                  'read_only': s['type'] == 'select', 'check': bool(s.get('check')),
                                  'target': s.get('table') or s.get('path'), 'expect': s.get('expect')}
                                 for i, s in enumerate(sp['steps'], 1)]}
        steps = []
        if sp:
            need = [k for k, v in (sp.get('vars') or {}).items() if v in ('', None)]
            steps.append(f'跑 pangus_check_scenario 做前置检查' + (f'，需要变量：{", ".join(need)}' if need else ''))
        else:
            steps.append('该包还没有执行规格，只能按说明人工/逐步调用；可参照 scenarios/exec/_TEMPLATE.json 补一份')
        return E.done(f'{sid} 场景包', {'doc_path': path, 'doc': md[:12000], 'exec_spec': summary}, steps)

    # ------------------------------------------------------------ 只读（连系统）
    @T(name='pangus_env_status', title='连接状态与安全模式',
       description='显示当前连接的盘古环境（网关地址、账号、环境标签）、安全模式（readonly/confirm）、能否写入及原因。'
                   'test_login=true 时实际登录一次验证连通（只读）。不会返回密码或令牌。',
       schema={'type': 'object', 'properties': {'test_login': {'type': 'boolean', 'default': False}}})
    def env_status(a):
        try:
            c = ctx.pangu_cfg()
        except Exception as e:
            return E.failed('没有可用的连接配置', code='CONFIG', message=str(e)[:200],
                            data={'setup': setup_hooks.store.status('pangus', env=setup_hooks.P.env_overrides())},
                            next_steps=['调用 pangus_setup 打开配置向导，请用户本人填写并保存（保存后立即生效，不用重启）',
                                        '不要让用户把密码发到对话里'])
        allowed, _, why, _ = ctx.guard.check_write(c['gw'], 'probe/probe/save', {})
        data = {'environment': ctx.env_label, 'gateway': host_of(c['gw']), 'user': c['user'],
                'setup': setup_hooks.store.status('pangus', env=setup_hooks.P.env_overrides()),
                'client_type': c['client_type'], 'mode': ctx.guard.mode, 'writes_allowed': allowed,
                'writes_blocked_reason': why, 'write_allowed_gateways': ctx.guard.allowed,
                'test_data_prefix': ctx.prefix, 'auto_confirm_test': ctx.guard.auto_test,
                'kb_dir': ctx.kb_dir}
        ev = []
        if a.get('test_login'):
            P, _, _ = ctx.mods()
            t0 = time.time()
            try:
                P.login(force=True)
                data['login'] = 'ok'
                ev.append(f'登录成功，用时 {int((time.time() - t0) * 1000)} ms')
            except Exception as e:
                data['login'] = 'failed'
                return E.failed('登录失败', code='LOGIN', message=ctx.guard.scrub_text(str(e))[:200], data=data,
                                next_steps=['检查网关地址（从 WEB 的 serviceConfig.js 读 baseUrl，不要猜端口）和账号；要修改就调用 pangus_setup 让用户在配置页里改',
                                            '网关偶发超时可稍后重试'])
        how = '不可写'
        if allowed:
            how = '可写（测试数据免确认）' if ctx.guard.auto_test else '可写（需确认）'
        return E.done(f'{ctx.env_label} · 模式 {ctx.guard.mode} · {how}', data,
                      evidence=ev)

    @T(name='pangus_query', title='查询业务表（只读）',
       description='查询盘古任意列表/业务表（调用 <table>/select）。例：工单 bs/bsMoGeneral（model bs_mo_general），'
                   'LPN 库存 bs/bsLpnStock（bs_lpn_stock），事件日志用 pangus_recent_events。'
                   '注意：查询失败/超时会返回 failed，不当成「没有数据」。表名不确定先用 pangus_find_menu。',
       schema={'type': 'object', 'properties': {
           'table': {'type': 'string', 'description': '如 bs/bsMoGeneral'},
           'model': {'type': 'string', 'description': '模型编码，如 bs_mo_general（多数表需要）'},
           'where': {'type': 'object', 'description': '等值条件 {字段: 值}，如 {"org_code":"<组织编码>","mo_code":"DEMO_MO001"}'},
           'conditions': {'type': 'array', 'description': '可选：[{"column","op","value"}]，op 默认 eq（eq 已实测，其他按系统支持）',
                          'items': {'type': 'object'}},
           'select_model': {'type': 'string', 'default': 'mainlist', 'description': 'mainlist 或 complete（含子表）'},
           'menu': {'type': 'string', 'description': '可选：菜单编码，部分表必须带'},
           'fields': {'type': 'array', 'items': {'type': 'string'}, 'description': '只返回这些字段，节省篇幅'},
           'size': {'type': 'integer', 'default': 50, 'maximum': 500},
           'max_rows': {'type': 'integer', 'default': 50, 'maximum': 200}}, 'required': ['table']})
    def query(a):
        table = (a.get('table') or '').strip().strip('/')
        if not TABLE_RE.match(table):
            return E.failed('table 格式应为 模块/表名，如 bs/bsMoGeneral', code='ARG', next_steps=['用 pangus_find_menu 查'])
        st = {'table': table, 'model': a.get('model', ''), 'select_model': a.get('select_model', 'mainlist'),
              'where': a.get('where') or {}, 'size': min(int(a.get('size') or 50), 500)}
        if a.get('menu'):
            st['menu'] = a['menu']
        if a.get('conditions'):
            _, _, S = ctx.mods()
            conds = [{'columnCode': c['column'], 'operationCode': c.get('op', 'eq'), 'value': c.get('value')}
                     for c in a['conditions']]
            conds += [{'columnCode': k, 'operationCode': 'eq', 'value': v} for k, v in st['where'].items()]
            body = {'pageNo': 1, 'pageSize': st['size'], 'modelCode': st['model'], 'selectModel': st['select_model'],
                    'includeTotal': 'y',
                    'conditionGroups': [{'type': 'group', 'logic': 'and', 'conditionGroups': [], 'conditions': conds}]}
            if st.get('menu'):
                body['menuCode'] = st['menu']
            P, _, _ = ctx.mods()
            r = _relogin_if_needed(ctx, lambda: P.api(table + '/select', body, retries=2) or {})
            res = {'code': 0, 'rows': (r.get('data') or {}).get('rows') or []} if r.get('code') == 0 else \
                {'code': -1, 'message': '查询失败：' + str(r.get('message'))[:200], 'rows': None}
        else:
            res = _select(ctx, st)
        if res.get('code') != 0:
            return ctx.enrich_failure(f'查询 {table} 失败', res.get('message', ''),
                                      extra_steps=['查询失败不等于没有数据；稍后重试或检查 model/menu'])
        rows, note = _trim_rows(res['rows'], a.get('fields'), min(int(a.get('max_rows') or 50), 200))
        return E.done(f'{table} 返回 {len(res["rows"])} 行' + (f'（展示 {len(rows)} 行）' if len(rows) < len(res['rows']) else ''),
                      {'count': len(res['rows']), 'rows': rows, 'note': note},
                      [] if res['rows'] else ['0 行：确认 org_code、编码前缀、model 是否正确'],
                      evidence=[f'{table} {len(res["rows"])} 行'])

    @T(name='pangus_recent_events', title='最近业务事件（bsLog）',
       description='按倒序读取盘古事件日志 bsLog（每个业务动作成功都会写一条事件码 EVT_<模块><序号>）。'
                   '用于确认写操作是否真的落库：code=0 不等于成功，要看事件。',
       schema={'type': 'object', 'properties': {
           'prefix': {'type': 'string', 'description': '只看某类事件，如 EVT_MES（前缀匹配）'},
           'since_inc': {'type': 'integer', 'description': '只看 bslog_inc 大于该值的事件'},
           'mo_code': {'type': 'string'}, 'lpn': {'type': 'string'},
           'size': {'type': 'integer', 'default': 50, 'maximum': 300}}})
    def recent_events(a):
        P, _, _ = ctx.mods()
        rows = P.bslog(size=min(int(a.get('size') or 50), 300))
        if not rows:
            return E.failed('读取 bsLog 没有返回数据（可能网关超时）', code='EMPTY',
                            next_steps=['稍后重试；不要据此判断「没有事件」'])
        out = []
        for x in rows:
            if a.get('prefix') and not str(x.get('evt_code', '')).startswith(a['prefix']):
                continue
            if a.get('since_inc') and int(x.get('bslog_inc') or 0) <= int(a['since_inc']):
                continue
            if a.get('mo_code') and x.get('mo_code') != a['mo_code']:
                continue
            if a.get('lpn') and x.get('lpn') != a['lpn']:
                continue
            out.append({k: x.get(k) for k in ('bslog_inc', 'evt_code', 'evt_name', 'evt_date', 'org_code', 'mo_code',
                                                'lpn', 'mtrl_code', 'user_code') if x.get(k) not in (None, '')})
        latest = int(rows[0].get('bslog_inc') or 0)
        return E.done(f'最新 bslog_inc={latest}，筛选后 {len(out)} 条', {'latest_inc': latest, 'events': out},
                      ['写操作前记下 latest_inc，写完用 since_inc 查新增事件'])

    @T(name='pangus_check_scenario', title='场景前置检查（只读）',
       description='只跑场景包执行规格里 check=true 的只读步骤，检查前置数据是否齐（工单在产、有可用 LPN 等）。不写任何数据。',
       schema={'type': 'object', 'properties': {
           'id': {'type': 'string', 'description': '如 SP-DEMO-01'},
           'vars': {'type': 'object', 'description': '变量，如 {"mo":"DEMO_MO001","mtrl":"DEMO_M01"}'}}, 'required': ['id']})
    def check_scenario(a):
        sid = (a.get('id') or '').upper()
        sp = ctx.spec(sid)
        if not sp:
            return E.failed(f'{sid} 没有执行规格', code='NO_SPEC', next_steps=['用 pangus_get_scenario 看说明，按步骤人工核对'])
        _, _, S = ctx.mods()
        vs = dict(sp.get('vars') or {})
        vs.update(a.get('vars') or {})
        steps = [s for s in sp['steps'] if s.get('check')]
        need = {m.group(1) for s in steps for m in S.VAR.finditer(json.dumps(s, ensure_ascii=False))}
        miss = [k for k in need if vs.get(k) in ('', None)]
        if miss:
            return E.failed(f'缺少变量：{", ".join(miss)}', code='VARS', data={'vars': vs},
                            next_steps=[f'向用户要 {", ".join(miss)}，或用 pangus_query 查出测试数据编码'])
        rows, ok = [], True
        for st in steps:
            st = S.subst(copy.deepcopy(st), vs)
            res = _select(ctx, st)
            problems, evidence, _ = S.check(st, res, [])
            for k, p in (st.get('save') or {}).items():
                v = S.pick(res, p)
                if v is not None and not isinstance(v, (dict, list)):
                    vs[k] = v
                    evidence.append(f'{k}={v}')
            ok = ok and not problems
            rows.append({'name': st['name'], 'status': '失败' if problems else '通过', 'evidence': evidence,
                         'problems': problems})
        if ok:
            return E.done(f'{sid} 前置检查全部通过（{len(rows)} 项）', {'steps': rows, 'vars': vs},
                          [f'可以用 pangus_run_scenario 执行（需要用户确认）'], evidence=[r['name'] for r in rows])
        bad = [r for r in rows if r['problems']]
        return E.failed(f'{sid} 前置检查有 {len(bad)} 项不通过', code='PRECHECK', message='；'.join(bad[0]['problems']),
                        data={'steps': rows, 'vars': vs},
                        next_steps=['先补齐不通过的前置（看场景包说明的「前置配置」）', '查询失败/超时的项稍后重跑，不当成缺数据'])

    # ------------------------------------------------------------ 写入（要确认）
    @T(name='pangus_run_scenario', title='执行场景包（写，需确认）',
       description='按场景包执行规格逐步调用盘古接口，每个写步骤后三重回读（code、bsLog 事件码、业务表字段），失败即停并给出卡在哪一步和已知解法。'
                   '第一次调用只返回执行计划和 confirm_token；必须把计划给用户看、用户明确同意后，用相同参数加 confirm_token 再调。'
                   '只在白名单里的培训/测试环境可用；只读模式下拒绝。',
       read_only=False, destructive=True,
       schema={'type': 'object', 'properties': {
           'id': {'type': 'string'}, 'vars': {'type': 'object'},
           'confirm_token': {'type': 'string', 'description': '用户确认后才填'}}, 'required': ['id']})
    def run_scenario(a):
        sid = (a.get('id') or '').upper()
        sp = ctx.spec(sid)
        if not sp:
            return E.failed(f'{sid} 没有执行规格', code='NO_SPEC')
        _, _, S = ctx.mods()
        vs = dict(sp.get('vars') or {})
        vs.update(a.get('vars') or {})
        need = {m.group(1) for s in sp['steps'] for m in S.VAR.finditer(json.dumps(s, ensure_ascii=False))}
        saved = {k for s in sp['steps'] for k in (s.get('save') or {})}
        miss = [k for k in need if vs.get(k) in ('', None) and k not in saved]
        if miss:
            return E.failed(f'缺少变量：{", ".join(miss)}', code='VARS', next_steps=[f'向用户要 {", ".join(miss)}'])
        plan_steps, paths = [], []
        for i, s in enumerate(sp['steps'], 1):
            s2 = S.subst(copy.deepcopy(s), vs)
            w = s['type'] != 'select'
            item = {'n': i, 'name': s['name'], 'write': w, 'target': s2.get('path') or s2.get('table'),
                    'expect': s2.get('expect')}
            if w:
                item['payload'] = redact(s2.get('value') or s2.get('body') or s2.get('flow'))
                paths.append((s2['path'], s2.get('value') or s2.get('body') or {'_menu_code_': s2.get('menu', '')}))
            plan_steps.append(item)
        g = _gate(ctx, 'pangus_run_scenario', a, paths,
                  {'scenario': sid, 'title': sp.get('title'), 'vars': vs, 'steps': plan_steps,
                   'note': '带 ${...} 的值由前面的查询步骤在执行时填入'})
        if g:
            return g
        rows, ok_all, halted = [], True, None
        for i, st in enumerate(sp['steps'], 1):
            st = S.subst(copy.deepcopy(st), vs)
            try:
                if st['type'] == 'select':
                    res = _select(ctx, st)
                    problems, evidence, verified = S.check(st, res, [])
                    events = []
                else:
                    res, problems, evidence, verified, events = _exec_write(ctx, st['type'], st, vs.get('org', ''))
            except Exception as e:
                res, problems, evidence, verified, events = {'code': -1, 'message': str(e)}, [str(e)[:200]], [], False, []
            for k, p in (st.get('save') or {}).items():
                v = S.pick(res, p)
                if v is not None:
                    vs[k] = v
                    if not isinstance(v, (dict, list)):
                        evidence.append(f'{k}={v}')
            status = '失败' if problems else ('通过' if verified or st['type'] == 'select' else '未验证')
            rows.append({'name': st['name'], 'status': status, 'evidence': evidence, 'problems': problems,
                         'message': str(res.get('message') or '')[:300]})
            ok_all = ok_all and not problems
            if problems and st.get('stop_on_fail', True):
                halted = i
                break
        report = _write_report(ctx, sid, rows, ok_all)
        data = {'steps': rows, 'report': report, 'halted_at': halted,
                'vars': {k: v for k, v in vs.items() if not isinstance(v, (dict, list))}}
        ev = [e for r in rows for e in r['evidence']]
        if not ok_all:
            r = rows[-1]
            return ctx.enrich_failure(f'{sid} 在第 {halted} 步「{r["name"]}」失败后停止', r['message'] or '；'.join(r['problems']),
                                      risk='medium', data=data, evidence=ev,
                                      extra_steps=['修好后从头重跑前置检查；不要自动重试写步骤'])
        if any(r['status'] == '未验证' for r in rows):
            return E.unverified(f'{sid} 执行完成，但有步骤没有事件/回读可证明落库', data,
                                ['用 pangus_query 回读相关业务表确认'], risk='medium', evidence=ev)
        return E.done(f'{sid} 全部通过（{len(rows)} 步）', data, ['把报告路径告诉用户'], risk='medium', evidence=ev)

    @T(name='pangus_call_api', title='调用业务接口（写，需确认）',
       description='直接调用一个盘古业务接口（保存、提交、确认等）。envelope=value 时按 PDA/动作类信封自动生成 attributes；raw 时 body 原样发送。'
                   '执行后自动等 3 秒读 bsLog 新增事件，expect_events 必须出现；可选 readback 再查业务表。'
                   '第一次调用只返回计划和 confirm_token，用户明确同意后带 token 用相同参数再调。'
                   '组织策略、用户角色权限、系统参数等全局配置一律拒绝；删除/反审核/作废默认拒绝。',
       read_only=False, destructive=True,
       schema={'type': 'object', 'properties': {
           'path': {'type': 'string', 'description': '模块/资源/动作，如 demo/demoDoc/confirm'},
           'envelope': {'type': 'string', 'enum': ['value', 'raw'], 'default': 'value'},
           'value': {'type': 'object', 'description': 'envelope=value 时的字段'},
           'body': {'type': 'object', 'description': 'envelope=raw 时的完整请求体'},
           'expect_events': {'type': 'array', 'items': {'type': 'string'}, 'description': '期望出现的事件码，如 ["EVT_DEMO00001"]'},
           'readback': {'type': 'object', 'description': '{table, model, select_model, where, expect:{min_rows, field}}'},
           'confirm_token': {'type': 'string'}}, 'required': ['path']})
    def call_api(a):
        path = (a.get('path') or '').strip().lstrip('/')
        if not PATH_RE.match(path):
            return E.failed('path 格式不对，应为 模块/资源/动作', code='ARG')
        if path.endswith('/select'):
            return E.failed('查询请用 pangus_query（只读，不需要确认）', code='ARG')
        env = a.get('envelope', 'value')
        payload = a.get('value') if env == 'value' else a.get('body')
        if not isinstance(payload, dict):
            return E.failed(f'envelope={env} 时必须给 {"value" if env == "value" else "body"}', code='ARG')
        g = _gate(ctx, 'pangus_call_api', a, [(path, payload)],
                  {'path': path, 'envelope': env, 'payload': redact(payload),
                   'expect_events': a.get('expect_events') or [], 'readback': a.get('readback')})
        if g:
            return g
        st = {'name': path, 'type': 'api', 'path': path, 'envelope': env,
              'value': payload if env == 'value' else None, 'body': payload if env == 'raw' else None,
              'expect': {'code': 0, 'events': a.get('expect_events') or []}, 'readback': a.get('readback')}
        risk = ctx.guard.classify(path)
        res, problems, evidence, verified, events = _exec_write(ctx, 'api', st)
        data = {'code': res.get('code'), 'message': str(res.get('message') or '')[:500], 'events': events,
                'response': redact((res.get('data') or {}))}
        if len(json.dumps(data, ensure_ascii=False)) > MAX_OUT:
            data['response'] = '（响应过大已省略）'
        if problems:
            return ctx.enrich_failure(f'{path} 未通过：{"；".join(problems)[:200]}', data['message'] or '；'.join(problems),
                                      risk=risk, data=data, evidence=evidence,
                                      extra_steps=['不要自动重试写操作；先排查再由用户确认重发'])
        if not verified:
            return E.unverified(f'{path} 返回 code=0，但没有指定期望事件或回读，无法证明落库', data,
                                ['用 pangus_recent_events 看新增事件，或用 pangus_query 回读业务表'], risk=risk, evidence=evidence)
        return E.done(f'{path} 成功并已回读确认', data, risk=risk, evidence=evidence)

    @T(name='pangus_pda_flow', title='PDA 步骤机（写，需确认）',
       description='按服务端返回的页面元数据驱动 PDA 步骤机（init → 逐步回传 pda_data → 取表 → 应答确认框），用于上料、报工、收料等 PDA 业务。'
                   'flow 每项三选一：{"fields":{...}} 追加本步字段；{"load_table":"表名"} 按 tableComponents 取表并回传；'
                   '{"resend":{"确认字段":"y"}} 应答确认框。第一次调用只返回计划和 confirm_token。',
       read_only=False, destructive=True,
       schema={'type': 'object', 'properties': {
           'path': {'type': 'string', 'description': 'PDA 步骤机接口（pangus_find_menu 的 pda_api）'},
           'menu': {'type': 'string', 'description': 'PDA 菜单编码（pangus_find_menu 的 menu_code）'},
           'org': {'type': 'string', 'description': '组织编码'},
           'init': {'type': 'object', 'description': '可选：init 时额外字段'},
           'flow': {'type': 'array', 'items': {'type': 'object'}},
           'expect_events': {'type': 'array', 'items': {'type': 'string'}},
           'readback': {'type': 'object'},
           'confirm_token': {'type': 'string'}}, 'required': ['path', 'menu', 'org', 'flow']})
    def pda_flow(a):
        path = (a.get('path') or '').strip().lstrip('/')
        if not PATH_RE.match(path):
            return E.failed('path 格式不对', code='ARG', next_steps=['用 pangus_find_menu 查 pda_api'])
        g = _gate(ctx, 'pangus_pda_flow', a, [(path, {'_menu_code_': a.get('menu', '')})],
                  {'path': path, 'menu': a.get('menu'), 'org': a.get('org'), 'init': redact(a.get('init')),
                   'flow': redact(a.get('flow')), 'expect_events': a.get('expect_events') or [],
                   'readback': a.get('readback')})
        if g:
            return g
        st = {'name': path, 'type': 'pda', 'path': path, 'menu': a['menu'], 'init': a.get('init'),
              'flow': a.get('flow') or [], 'expect': {'events': a.get('expect_events') or []},
              'readback': a.get('readback')}
        risk = ctx.guard.classify(path)
        res, problems, evidence, verified, events = _exec_write(ctx, 'pda', st, a.get('org', ''))
        _, G, _ = ctx.mods()
        v = G.vo(res)
        sm = v.get('stepModel') or {}
        data = {'code': res.get('code'), 'message': str(res.get('message') or '')[:500], 'events': events,
                'current_step': sm.get('currentStep'), 'next_step': sm.get('nextStep'),
                'form_fields': [c.get('name') for c in ((v.get('formComponent') or {}).get('components') or [])],
                'tables': [t.get('name') for t in (v.get('tableComponents') or [])],
                'dialog': v.get('dialogComponent')}
        if problems:
            return ctx.enrich_failure(f'PDA {path} 未通过', data['message'] or '；'.join(problems), risk=risk, data=data,
                                      evidence=evidence,
                                      extra_steps=['看 data.form_fields / tables / dialog：多半是少传本步字段、没先取表或没应答确认框'])
        if not verified:
            return E.unverified('PDA 流程跑完，但没有期望事件/回读证明落库', data,
                                ['用 pangus_recent_events 看新增事件'], risk=risk, evidence=evidence)
        return E.done(f'PDA {path} 成功并已回读确认', data, risk=risk, evidence=evidence)
