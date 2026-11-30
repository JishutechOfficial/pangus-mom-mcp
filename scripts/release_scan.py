# -*- coding: utf-8 -*-
"""发布前敏感信息扫描：当前文件 + 全部 git 提交历史。

    python -X utf8 scripts/release_scan.py            # 扫当前文件和全部历史
    python -X utf8 scripts/release_scan.py --tree     # 只扫当前文件

检查类别：
  1. 环境信息：IP 地址、带端口的主机地址、内网域名
  2. 账号凭据：密码 / token / secret / cookie 赋值、常见密钥前缀
  3. 个人信息：邮箱、手机号
  4. 本地黑名单：.release_denylist.txt（不提交，见 .gitignore），逐行写真实的测试客户名、
     组织编码、测试环境主机、测试账号、单号前缀等。仓库里不能出现这些原文，所以黑名单只放本机。

有命中就返回 1。确认是误报的，把该行原文加进 ALLOW 里或改写成 DEMO 占位。
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DENYLIST = os.path.join(ROOT, '.release_denylist.txt')

RULES = [
    ('环境：IP 地址', r'\b(?:\d{1,3}\.){3}\d{1,3}\b'),
    ('环境：主机:端口', r'(?:https?://)?[A-Za-z0-9.-]+\.[A-Za-z]{2,}:\d{2,5}\b'),
    ('凭据：密码/令牌赋值', r'''(?i)\b(?:pass(?:word|wd)?|pwd|token|secret|cookie|api[_-]?key)\b["']?\s*[:=]\s*["'][^"'<{$\s][^"']{3,}["']'''),
    ('凭据：密钥前缀', r'\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})'),
    ('个人：邮箱', r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'),
    ('个人：手机号', r'(?<!\d)1[3-9]\d{9}(?!\d)'),
]

# 已知安全的命中（本机假网关、故意不在白名单的地址、GitHub noreply、文档示例）
ALLOW = [
    '127.0.0.1', '10.0.0.1:1', '0.0.0.0',
    'users.noreply.github.com', 'noreply@anthropic.com',
    "PANGU_PASS=FAKE_PASS", 'Demo-Pass-0000', 'tok-xyz',
]


def load_denylist():
    if not os.path.exists(DENYLIST):
        return []
    out = []
    for line in open(DENYLIST, encoding='utf-8-sig'):
        line = line.strip()
        if line and not line.startswith('#'):
            out.append(line)
    return out


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                          errors='replace').stdout


def grep(pattern, revs, fixed=False):
    args = ['grep', '-nIiF' if fixed else '-nIP', '-e', pattern]
    out = git(*args, *revs, '--', '.', ':!scripts/release_scan.py')
    return [l for l in out.splitlines() if l.strip()]


def main():
    tree_only = '--tree' in sys.argv
    revs = [] if tree_only else git('rev-list', '--all').split()
    hits = []
    for name, pat in RULES:
        for line in grep(pat, revs):
            if any(a in line for a in ALLOW):
                continue
            hits.append((name, line))
    deny = load_denylist()
    for word in deny:
        for line in grep(word, revs, fixed=True):
            hits.append(('黑名单：测试客户/环境/用户', line))
    seen = set()
    for name, line in hits:
        # 去掉提交号前缀，同一行在多个提交里只报一次
        key = (name, re.sub(r'^[0-9a-f]{40}:', '', line))
        if key in seen:
            continue
        seen.add(key)
        print(f'[{name}] {key[1][:240]}')
    scope = '当前文件' if tree_only else f'当前文件 + {len(revs)} 个提交'
    print(f'\n扫描范围：{scope}；本地黑名单 {len(deny)} 条' + ('' if deny else '（没有 .release_denylist.txt，发布前必须补上）'))
    print('结果：' + ('未发现问题' if not seen else f'发现 {len(seen)} 处，需要处理'))
    return 1 if seen or not deny else 0


if __name__ == '__main__':
    sys.exit(main())
