# -*- coding: utf-8 -*-
"""统一返回格式：成功与否 + 错误原因 + 下一步建议。

每个工具都返回同一个结构，任何 LLM 只要读这几个字段就知道下一步该做什么：

{
  "ok": true/false,                 # 本次调用是否达成目的（不是 HTTP 是否 200）
  "status": "done|needs_confirmation|refused|failed|unverified",
  "summary": "一句话结果",
  "data": {...},                    # 业务数据
  "error": {"code","message","cause","fix","ref"} | null,
  "next_steps": ["..."],            # 给模型的下一步建议，按顺序
  "risk": "read|low|medium|high",   # 本次动作的风险等级
  "evidence": ["..."],              # 回读证据：事件码、行数、字段值
  "meta": {"tool","product","env","mode","elapsed_ms"}
}
"""

STATUSES = ('done', 'needs_confirmation', 'refused', 'failed', 'unverified')
RISKS = ('read', 'low', 'medium', 'high')


def make(ok, status, summary, data=None, error=None, next_steps=None, risk='read', evidence=None):
    assert status in STATUSES, status
    assert risk in RISKS, risk
    return {
        'ok': bool(ok),
        'status': status,
        'summary': summary,
        'data': data if data is not None else {},
        'error': error,
        'next_steps': list(next_steps or []),
        'risk': risk,
        'evidence': list(evidence or []),
        'meta': {},
    }


def done(summary, data=None, next_steps=None, risk='read', evidence=None):
    return make(True, 'done', summary, data, None, next_steps, risk, evidence)


def unverified(summary, data=None, next_steps=None, risk='low', evidence=None):
    """写操作返回 code=0 但没有事件/回读可以证明落库。"""
    return make(False, 'unverified', summary, data, None, next_steps, risk, evidence)


def failed(summary, code='', message='', cause='', fix='', ref='', data=None, next_steps=None,
           risk='read', evidence=None):
    err = {'code': code, 'message': message, 'cause': cause, 'fix': fix, 'ref': ref}
    return make(False, 'failed', summary, data, err, next_steps, risk, evidence)


def refused(summary, reason, next_steps=None, risk='high', data=None):
    err = {'code': 'GUARD', 'message': reason, 'cause': '安全策略拒绝', 'fix': '', 'ref': 'docs/CONTRACT.md#安全'}
    return make(False, 'refused', summary, data, err, next_steps, risk)


def needs_confirmation(summary, plan, token, risk, expires_in):
    return make(False, 'needs_confirmation', summary,
                {'plan': plan, 'confirm_token': token, 'expires_in_seconds': expires_in},
                None,
                ['把 data.plan 原样展示给用户，说明会写入哪个环境、改什么',
                 '只有用户明确同意后，才用完全相同的参数加 confirm_token 再调用一次',
                 '用户不同意或没回复就停下，不要自行重试'],
                risk)
