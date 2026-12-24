# -*- coding: utf-8 -*-
"""安全闸门：模式、环境白名单、黑名单、确认令牌、审计日志。

写操作的放行顺序（任何一步不过就拒绝，不会发出请求）：
  1. mode == "confirm"（"readonly" 模式下所有写工具直接拒绝）
  2. 当前连接的网关在 write_allowed_gateways 里（只允许培训/测试环境）
  3. 路径和菜单编码都不在黑名单里（组织策略、用户角色权限这类全局开关）
  4. 风险为 high 的动作（删除、反审核、作废等）除非 allow_high_risk=true，一律拒绝
  5. 第一次调用只返回计划和 confirm_token；用相同参数带 token 再调一次才执行（一次性，限时）

测试环境免确认（auto_confirm_test=true，由用户本人在配置向导里打开，默认关）：
  前 1–4 步照常；另外同时满足下面全部条件时跳过第 5 步直接执行，任何一条不满足就退回逐次确认：
  环境名称含「测试」或 test；风险为 low / medium（high 永远要确认）；每个写请求的参数里都带测试数据前缀。
"""
import datetime
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.parse

SENSITIVE = re.compile(r'pass|password|pwd|token|secret|cookie|authorization', re.I)


def redact(obj, depth=0):
    if depth > 12:
        return '…'
    if isinstance(obj, dict):
        return {k: ('***' if SENSITIVE.search(str(k)) else redact(v, depth + 1)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(x, depth + 1) for x in obj[:200]]
    if isinstance(obj, str) and len(obj) > 2000:
        return obj[:2000] + '…'
    return obj


def host_of(url):
    try:
        u = urllib.parse.urlparse(url or '')
        return (u.hostname or '') + (f':{u.port}' if u.port else '')
    except Exception:
        return ''


class Guard:
    def __init__(self, cfg, log_dir, secrets_to_scrub=()):
        self.mode = cfg.get('mode', 'confirm')
        if self.mode not in ('readonly', 'confirm'):
            self.mode = 'readonly'
        self.allowed = [h.strip() for h in cfg.get('write_allowed_gateways', []) if h.strip()]
        self.blocked_paths = [p.lower() for p in cfg.get('blocked_path_keywords', [])]
        self.blocked_menus = [m.lower() for m in cfg.get('blocked_menu_prefixes', [])]
        self.high_words = [w.lower() for w in cfg.get('high_risk_path_keywords', [])]
        self.medium_words = [w.lower() for w in cfg.get('medium_risk_path_keywords', [])]
        self.allow_high = bool(cfg.get('allow_high_risk', False))
        self.auto_test = str(cfg.get('auto_confirm_test', False)).strip().lower() in ('1', 'true', 'yes', 'on')
        self.prefix = (cfg.get('test_data_prefix') or '').strip()
        self.ttl = int(cfg.get('confirm_ttl_seconds', 600))
        self.log_dir = log_dir
        self._pending = {}
        self._lock = threading.Lock()
        self._scrub = [s for s in secrets_to_scrub if s and len(s) >= 4]
        os.makedirs(log_dir, exist_ok=True)

    # ---------- 风险分级 ----------
    def classify(self, path):
        p = (path or '').lower()
        if any(w in p for w in self.high_words):
            return 'high'
        if any(w in p for w in self.medium_words):
            return 'medium'
        return 'low'

    def blocked_reason(self, path, payload=None):
        p = (path or '').lower()
        for k in self.blocked_paths:
            if k and k in p:
                return f'路径含 {k}：属于全局开关或权限类配置（组织策略、角色、用户、系统参数），本服务不碰'
        text = json.dumps(payload or {}, ensure_ascii=False).lower()
        for m in re.findall(r'"_?menu_?code_?"\s*:\s*"([^"]+)"', text):
            for pre in self.blocked_menus:
                if m.startswith(pre):
                    return f'菜单 {m} 属于黑名单前缀 {pre}（组织策略/权限类）'
        return ''

    # ---------- 写闸门 ----------
    def check_write(self, gateway, path, payload=None):
        """返回 (允许?, 风险, 拒绝原因, 建议)"""
        risk = self.classify(path)
        if self.mode == 'readonly':
            return False, risk, '当前为只读模式（mode=readonly），所有写操作关闭', \
                ['改用查询/前置检查类工具', '需要写入时由用户本人把 mcp_config.json 的 mode 改为 confirm']
        h = host_of(gateway)
        if not h or h not in self.allowed:
            return False, risk, f'当前网关 {h or "(未配置)"} 不在 write_allowed_gateways 白名单里，只允许在培训或测试环境写入', \
                ['确认这是培训/测试环境后，由用户本人把它加入 mcp_config.json 的 write_allowed_gateways']
        why = self.blocked_reason(path, payload)
        if why:
            return False, 'high', why, ['这类配置由客户管理员在界面里人工处理（见 docs/CONTRACT.md#安全）']
        if risk == 'high' and not self.allow_high:
            return False, risk, f'{path} 属于高风险动作（删除/反审核/作废/关闭类），默认关闭', \
                ['改为新建测试单据承载验证（规则：不改已有单据）', '确需执行时由用户在界面人工操作']
        return True, risk, '', []

    # ---------- 测试环境免确认 ----------
    def auto_approve(self, env_label, risk, payloads):
        """返回 (是否免确认, 不免确认的原因)。只在 check_write 全部放行之后调用。"""
        if self.mode != 'confirm' or not self.auto_test:
            return False, '未开启测试环境免确认'
        label = (env_label or '').lower()
        if '测试' not in label and 'test' not in label:
            return False, f'环境名称「{env_label}」不含「测试」，按逐次确认处理'
        if risk not in ('low', 'medium'):
            return False, '高风险动作永远需要确认'
        if not self.prefix:
            return False, '没有设置测试数据前缀，按逐次确认处理'
        for p in payloads:
            if self.prefix not in json.dumps(p or {}, ensure_ascii=False):
                return False, f'写入参数里没有测试数据前缀 {self.prefix}，按逐次确认处理'
        return True, ''

    # ---------- 确认令牌 ----------
    @staticmethod
    def fingerprint(tool, args):
        a = {k: v for k, v in (args or {}).items() if k != 'confirm_token'}
        return hashlib.sha256((tool + json.dumps(a, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()

    def issue(self, tool, args):
        tok = secrets.token_urlsafe(9)
        with self._lock:
            now = time.time()
            self._pending = {k: v for k, v in self._pending.items() if v[1] > now}
            self._pending[tok] = (self.fingerprint(tool, args), now + self.ttl)
        return tok

    def redeem(self, tool, args, tok):
        with self._lock:
            item = self._pending.pop(tok, None)
        if not item:
            return False, 'confirm_token 无效、已用过或已过期，请重新发起（不带 token）获取新计划'
        fp, exp = item
        if time.time() > exp:
            return False, 'confirm_token 已过期，请重新发起'
        if fp != self.fingerprint(tool, args):
            return False, '参数与确认时的计划不一致，已拒绝；请重新发起获取新计划'
        return True, ''

    # ---------- 审计 ----------
    def scrub_text(self, s):
        for x in self._scrub:
            s = s.replace(x, '***')
        return s

    def audit(self, tool, args, result, elapsed_ms):
        rec = {
            'time': datetime.datetime.now().isoformat(timespec='seconds'),
            'tool': tool, 'mode': self.mode,
            'args': redact(args),
            'ok': result.get('ok'), 'status': result.get('status'), 'risk': result.get('risk'),
            'summary': result.get('summary'),
            'error': (result.get('error') or {}).get('message'),
            'evidence': result.get('evidence'),
            'elapsed_ms': elapsed_ms,
        }
        line = self.scrub_text(json.dumps(rec, ensure_ascii=False))
        fn = os.path.join(self.log_dir, f'audit-{datetime.date.today():%Y%m%d}.jsonl')
        with self._lock, open(fn, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
