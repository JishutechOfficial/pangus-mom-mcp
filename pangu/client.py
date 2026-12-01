# -*- coding: utf-8 -*-
"""盘古 MOM 接口客户端（零依赖）。

用法:
  from pangu import client as P
  r = P.api("bs/bsLog/select", {"value": {...}, "attributes": [...]})

连接配置（高 → 低）：环境变量 > 共享配置（配置向导写入 ~/.jishutech/mcp.json，密码在系统凭据管理器）> 本地 config.json。
推荐用配置向导填写：让 AI 调用 pangus_setup，或运行 scripts/setup.cmd。
  PANGU_GW      API 网关，如 http://<网关主机>:<端口>（从 WEB 端 serviceConfig.js 的 baseUrl 读取，不要猜端口）
  PANGU_USER    登录账号
  PANGU_PASS    登录密码（只放环境变量或本机 config.json，不要提交到仓库）
  PANGU_CLIENT  client_type，默认 w
  或 PANGU_CONFIG 指向一份 config.json（格式见 config.example.json）。

规则:
  1. code=0 不等于提交成功：等 3 秒回读事件日志和业务表确认
  2. 不改已有单据的属性/子表/状态：新建测试单据承载验证
"""
import json, urllib.request, base64, time, threading, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path:   # 共享配置包 jishu_setup 在仓库根目录
    sys.path.insert(0, os.path.dirname(HERE))
CONFIG_PATH = os.environ.get('PANGU_CONFIG') or os.path.join(os.path.dirname(HERE), 'config.json')


def _placeholder(v):
    """模板里的占位符（如 <网关主机>）当作没填。"""
    return isinstance(v, str) and '<' in v and '>' in v


def _legacy_config():
    cfg = {}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding='utf-8-sig') as f:
                cfg = json.load(f)
        except Exception as e:
            raise RuntimeError(f'config.json 解析失败: {e}')
    return {k: v for k, v in cfg.items() if k in ('gw', 'user', 'pass', 'client_type') and v and not _placeholder(v)}


ENV_MAP = {'PANGU_GW': 'gw', 'PANGU_USER': 'user', 'PANGU_PASS': 'pass', 'PANGU_CLIENT': 'client_type'}


def env_overrides():
    return {k2: os.environ[k1] for k1, k2 in ENV_MAP.items() if os.environ.get(k1) and not _placeholder(os.environ[k1])}


def _load_config():
    from jishu_setup import store
    vals, _ = store.resolved('pangus', env=env_overrides(), legacy=_legacy_config())
    cfg = {k: vals.get(k) for k in ('gw', 'user', 'pass', 'client_type')}
    cfg['client_type'] = cfg.get('client_type') or 'w'
    if not cfg.get('gw') or not cfg.get('user') or not cfg.get('pass'):
        raise RuntimeError('缺少盘古 MOM 连接配置（网关地址、账号或密码）。调用 pangus_setup 打开配置向导，请用户本人填写。')
    return cfg


def reset():
    """配置向导保存后清掉缓存的配置和令牌，下一次调用按新配置登录。"""
    global CFG
    with _lock:
        CFG = None
        _tk['v'] = None


def test_login(gw, user, password, client_type='w', timeout=15):
    """配置向导「测试连接」用：只试一次，不重试、不缓存令牌。返回 (ok, 说明)。"""
    P = base64.b64encode(password.encode('utf-8')).decode()
    body = {"value": {"user_code": user, "pass": P, "client_type": client_type or 'w', "locale_code": "zh_CN"},
            "attributes": [{"name": "user_code", "type": "s"}, {"name": "pass", "type": "s"},
                           {"name": "client_type", "type": "s"}, {"name": "locale_code", "type": "s"}]}
    try:
        req = urllib.request.Request(gw.rstrip('/') + "/system/authentication", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        r = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    except Exception as e:
        return False, f'连不上网关：{type(e).__name__}: {str(e)[:150]}'
    if r.get("code") != 0:
        return False, '登录被拒绝：' + str(r.get("message"))[:150]
    return True, '登录成功'


CFG = None
_lock = threading.Lock()
_tk = {"v": None}


def config():
    global CFG
    if CFG is None:
        CFG = _load_config()
    return CFG


def login(force=False):
    with _lock:
        if _tk["v"] and not force:
            return _tk["v"]
        c = config()
        P = base64.b64encode(c['pass'].encode('utf-8')).decode()
        body = {"value": {"user_code": c['user'], "pass": P,
                          "client_type": c['client_type'], "locale_code": "zh_CN"},
                "attributes": [{"name": "user_code", "type": "s"}, {"name": "pass", "type": "s"},
                               {"name": "client_type", "type": "s"}, {"name": "locale_code", "type": "s"}]}
        last = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(c['gw'].rstrip('/') + "/system/authentication",
                      data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
                r = json.loads(urllib.request.urlopen(req, timeout=30).read())
                if r.get("code") != 0:
                    raise RuntimeError("login failed: " + str(r.get("message")))
                _tk["v"] = r["data"]["value"]["access_token"]
                return _tk["v"]
            except RuntimeError:
                raise  # 业务性登录失败不重试
            except Exception as e:
                last = e
                if attempt < 4:
                    time.sleep(4)
        raise RuntimeError("login failed after 5 retries: " + str(last)[:120])


def api(path, body, retries=3, silent=False):
    tk = login()
    gw = config()['gw'].rstrip('/')
    for i in range(retries):
        try:
            req = urllib.request.Request(gw + "/" + path.lstrip("/"),
                  data=json.dumps(body, ensure_ascii=False).encode(),
                  headers={"Content-Type": "application/json", "access_token": tk,
                           "client_type": config()['client_type']}, method="POST")
            r = json.loads(urllib.request.urlopen(req, timeout=35).read())
            return r
        except Exception as e:
            if i == retries - 1:
                return {"code": -1, "message": f"{type(e).__name__}: {str(e)[:120]}"}
            if not silent:
                print(f"  [retry {i+1}] {type(e).__name__}")
            time.sleep(3 * (i + 1))


def select(table, where=None, menu="bs1000", size=300):
    body = {"value": {"pageNo": 1, "pageSize": size, "menuCode": menu},
            "attributes": [{"name": "_menu_code_", "type": "s"}]}
    if where:
        body["value"]["conditionGroups"] = where
    r = api(table + "/select", body)
    return r.get("data", {}).get("rows", []) if r.get("code") == 0 else []


def raw_select(table, body):
    """顶层扁平 body（bsLog 倒序必须用此格式）"""
    r = api(table + "/select", body)
    return r.get("data", {}).get("rows", []) if r.get("code") == 0 else []


def bslog(qcs_only=False, size=200, desc=True):
    """bsLog 必须顶层 body + orderBy bslog_inc desc 读最新，
    否则 select(menuCode包装) 固定返回最早 50 条，会误判无新事件。"""
    if desc:
        body = {"pageNo": 1, "pageSize": size, "conditionGroups": [],
                "orderBy": "bslog_inc desc", "modelCode": "bs_log",
                "selectModel": "mainlist", "includeTotal": "y"}
        rows = raw_select("bs/bsLog", body)
    else:
        rows = select("bs/bsLog", size=size)
    if qcs_only:
        rows = [x for x in rows if str(x.get("evt_code", "")).startswith("EVT_QCS")]
    return rows


def verify_evt(evt_prefix, before, wait=3):
    """提交后延迟回读 bsLog，返回新增事件列表"""
    time.sleep(wait)
    rows = bslog(size=500)
    new = [x for x in rows if str(x.get("evt_code", "")).startswith(evt_prefix)]
    return new[len(before):] if len(new) > len(before) else []
