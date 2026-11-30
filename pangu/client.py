# -*- coding: utf-8 -*-
"""盘古 MOM 接口客户端（零依赖）。

用法:
  from pangu import client as P
  r = P.api("bs/bsLog/select", {"value": {...}, "attributes": [...]})

连接配置（环境变量优先）：
  PANGU_GW      API 网关，如 http://<网关主机>:<端口>（从 WEB 端 serviceConfig.js 的 baseUrl 读取，不要猜端口）
  PANGU_USER    登录账号
  PANGU_PASS    登录密码（只放环境变量或本机 config.json，不要提交到仓库）
  PANGU_CLIENT  client_type，默认 w
  或 PANGU_CONFIG 指向一份 config.json（格式见 config.example.json）。

规则:
  1. code=0 不等于提交成功：等 3 秒回读事件日志和业务表确认
  2. 不改已有单据的属性/子表/状态：新建测试单据承载验证
"""
import json, urllib.request, base64, time, threading, os

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.environ.get('PANGU_CONFIG') or os.path.join(os.path.dirname(HERE), 'config.json')


def _load_config():
    cfg = {}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding='utf-8') as f:
                cfg = json.load(f)
        except Exception as e:
            raise RuntimeError(f'config.json 解析失败: {e}')
    # 环境变量覆盖
    env_map = {
        'PANGU_GW': 'gw', 'PANGU_USER': 'user', 'PANGU_PASS': 'pass',
        'PANGU_CLIENT': 'client_type',
    }
    for env_k, cfg_k in env_map.items():
        if os.environ.get(env_k):
            cfg[cfg_k] = os.environ[env_k]
    cfg.setdefault('client_type', 'w')
    if not cfg.get('gw') or not cfg.get('user') or not cfg.get('pass'):
        raise RuntimeError(
            '缺少盘古 MOM 连接配置。请复制 config.example.json 为 config.json '
            '并填入 gw/user/pass，或设置环境变量 PANGU_GW/PANGU_USER/PANGU_PASS。'
        )
    return cfg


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
