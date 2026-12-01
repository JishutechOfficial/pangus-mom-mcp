# -*- coding: utf-8 -*-
"""共享配置：一处填写，所有 AI 客户端（Claude、Cursor、Codex…）里的同一 MCP 都读这一份。

  非敏感项   ~/.jishutech/mcp.json         （可用环境变量 JISHU_CONFIG_DIR 改目录）
  密钥       系统凭据管理器                 （见 secret_store.py）

读取优先级（高 → 低）：进程环境变量 > 共享配置 > 各 MCP 旧的本地配置文件。
环境变量是给高级用户和 CI 的；被环境变量覆盖的项，向导页面会标出「当前由环境变量决定」。
"""
import json
import os
import time

from . import secret_store, spec

FILE_NAME = 'mcp.json'


def config_dir():
    return os.environ.get('JISHU_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.jishutech')


def config_path():
    return os.path.join(config_dir(), FILE_NAME)


def _load():
    try:
        with open(config_path(), encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception:
        return {}


def _save(d):
    os.makedirs(config_dir(), exist_ok=True)
    d['_comment'] = '极枢 MCP 共享配置。用配置向导修改（让 AI 调用 kd_setup / pangus_setup，或运行 setup 脚本）。密钥不在这里，在系统凭据管理器里。'
    d['rev'] = int(d.get('rev', 0)) + 1
    d['updated_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
    tmp = config_path() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, config_path())


def secrets():
    return secret_store.backend(config_dir())


def fingerprint():
    """配置变化指纹：文件内容版本号。密钥保存时也会写一次文件，所以改密钥同样会变。"""
    try:
        st = os.stat(config_path())
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def values(product):
    """共享配置里该产品的非敏感项（不含默认值）。"""
    return dict((_load().get('products') or {}).get(product) or {})


def secret(product, key):
    try:
        return secrets().get(product, key)
    except Exception:
        return None


def secrets_set(product):
    return {k: bool(secret(product, k)) for k in spec.secret_keys(product)}


def resolved(product, env=None, legacy=None):
    """给 MCP 运行时用：合并后的完整配置（含密钥明文，只在内存里用）。

    env    {存储键: 值}，来自进程环境变量，非空即覆盖
    legacy {存储键: 值}，各 MCP 旧的本地配置文件，最低优先级
    返回 (值字典, 来源字典 {键: 'env'|'store'|'legacy'|'default'})
    """
    out, src = {}, {}
    for k, v in spec.defaults(product).items():
        out[k], src[k] = v, 'default'
    for k, v in (legacy or {}).items():
        if not spec.empty(v):
            out[k], src[k] = v, 'legacy'
    for k, v in values(product).items():
        if not spec.empty(v):
            out[k], src[k] = v, 'store'
    for k in spec.secret_keys(product):
        s = secret(product, k)
        if s:
            out[k], src[k] = s, 'store'
    for k, v in (env or {}).items():
        if not spec.empty(v):
            out[k], src[k] = v, 'env'
    return out, src


def save(product, new_values, new_secrets=None):
    """保存一个产品的配置。

    new_values   非敏感项全集（向导提交的是整页）
    new_secrets  {键: 新值}；值为空串表示「不修改」，None 表示「清除」
    """
    if product not in spec.PRODUCTS:
        raise ValueError(f'未知产品 {product}')
    allowed = {f['k'] for f in spec.fields(product) if f['t'] != 'secret'}
    clean = {}
    for k, v in (new_values or {}).items():
        if k not in allowed:
            continue
        f = spec.field(product, k)
        if f['t'] == 'switch':
            v = bool(v) if not isinstance(v, str) else v.strip().lower() in ('1', 'true', 'yes', 'on', '是')
        elif f['t'] == 'tag':
            if isinstance(v, str):
                v = [x for x in (p.strip() for p in v.replace('，', ',').split(',')) if x]
            v = [str(x).strip() for x in (v or []) if str(x).strip()]
        else:
            v = '' if v is None else str(v).strip()
        clean[k] = v
    for k, v in (new_secrets or {}).items():
        if k not in spec.secret_keys(product):
            continue
        if v is None:
            secrets().delete(product, k)
        elif v != '':
            secrets().set(product, k, v)
    d = _load()
    d.setdefault('products', {})[product] = clean
    _save(d)
    return status(product)


def status(product, env=None):
    vals, src = resolved(product, env=env)
    sset = {k: bool(vals.get(k)) for k in spec.secret_keys(product)}
    miss = spec.missing(product, {k: v for k, v in vals.items() if k not in sset}, sset)
    return {
        'product': product,
        'name': spec.PRODUCTS[product]['name'],
        'configured': not miss,
        'missing': miss,
        'env_overrides': sorted(k for k, s in src.items() if s == 'env'),
        'config_file': config_path(),
        'secret_backend': secrets().name,
    }
