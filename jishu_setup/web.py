# -*- coding: utf-8 -*-
"""本地网页配置向导。

只监听 127.0.0.1 的随机端口，链接里带一次性令牌；30 分钟没有操作自动关闭。
页面（setup_page.html）按 JishuTech UI 规范由公共层构建，接口如下（都要带 X-Setup-Token 头）：

  GET  /api/state                     全部产品的配置项定义、当前值（密钥只给「是否已设置」）、状态
  POST /api/save  {product, values, secrets}
  POST /api/test  {product, values, secrets}   用页面上填的值试连一次（不保存）
  POST /api/close                     关闭向导
"""
import json
import os
import secrets as _secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import spec, store

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, 'setup_page.html')
IDLE_SECONDS = 30 * 60
TEST_FAIL_LIMIT = 3          # 每个产品 10 分钟内最多失败 3 次，防止密码试错把账号锁住
TEST_FAIL_WINDOW = 600

TESTERS = {}                 # product -> fn(values: dict) -> {ok, summary, detail?}
ENV_READERS = {}             # product -> fn() -> {存储键: 值}（进程环境变量里的覆盖项）
_state = {'srv': None, 'url': None, 'last': 0.0, 'fails': {}}
_lock = threading.Lock()


def register(product, tester=None, env_reader=None):
    if tester:
        TESTERS[product] = tester
    if env_reader:
        ENV_READERS[product] = env_reader


def _env(product):
    fn = ENV_READERS.get(product)
    try:
        return fn() if fn else {}
    except Exception:
        return {}


def _product_state(p):
    vals = spec.defaults(p)
    vals.update({k: v for k, v in store.values(p).items() if not spec.empty(v)})
    env = _env(p)
    st = store.status(p, env=env)
    return {
        'values': vals,
        'secrets_set': store.secrets_set(p),
        'env_overrides': {k: True for k in env if not spec.empty(env[k])},
        'status': st,
        'testable': p in TESTERS,
    }


def _merge_for_test(p, values, secrets_in):
    vals = spec.defaults(p)
    vals.update({k: v for k, v in (values or {}).items()})
    for k in spec.secret_keys(p):
        v = (secrets_in or {}).get(k)
        vals[k] = v if v else (store.secret(p, k) or '')
    return vals


def _test(p, values, secrets_in):
    fn = TESTERS.get(p)
    if not fn:
        return {'ok': False, 'summary': '这个 MCP 里不能测试该产品的连接',
                'detail': '保存后在对应的 MCP 里测试（例如让 AI 调用 kd_ping 或 pangus_env_status）'}
    now = time.time()
    fails = [t for t in _state['fails'].get(p, []) if now - t < TEST_FAIL_WINDOW]
    if len(fails) >= TEST_FAIL_LIMIT:
        wait = int(TEST_FAIL_WINDOW - (now - fails[0]))
        return {'ok': False, 'summary': f'连续失败 {TEST_FAIL_LIMIT} 次，已暂停测试',
                'detail': f'防止密码试错把账号锁住，请核对后 {wait // 60 + 1} 分钟再试'}
    vals = _merge_for_test(p, values, secrets_in)
    miss = spec.missing(p, {k: v for k, v in vals.items() if k not in spec.secret_keys(p)},
                        {k: bool(vals.get(k)) for k in spec.secret_keys(p)})
    if miss:
        return {'ok': False, 'summary': '还有必填项没填', 'detail': '、'.join(miss)}
    try:
        res = fn(vals) or {}
    except Exception as e:
        res = {'ok': False, 'summary': '测试出错', 'detail': f'{type(e).__name__}: {str(e)[:300]}'}
    if not res.get('ok'):
        fails.append(now)
    _state['fails'][p] = fails
    return {'ok': bool(res.get('ok')), 'summary': str(res.get('summary') or ''), 'detail': str(res.get('detail') or '')}


class _Handler(BaseHTTPRequestHandler):
    server_version = 'JishuSetup/1'
    token = ''
    port = 0

    def log_message(self, *a):   # 不写访问日志（stdio MCP 的 stdout 是协议通道）
        pass

    def _host_ok(self):
        h = (self.headers.get('Host') or '').lower()
        return h in (f'127.0.0.1:{self.port}', f'localhost:{self.port}')

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(data)

    def _authed(self):
        return _secrets.compare_digest(self.headers.get('X-Setup-Token') or '', self.token)

    def do_GET(self):
        _state['last'] = time.time()
        if not self._host_ok():
            return self._send(403, {'error': 'host'})
        u = urlparse(self.path)
        if u.path in ('/', '/index.html'):
            t = (parse_qs(u.query).get('t') or [''])[0]
            if not _secrets.compare_digest(t, self.token):
                return self._send(403, '链接已失效，请回到 AI 对话里重新打开配置向导。'.encode('utf-8'),
                                  'text/plain; charset=utf-8')
            try:
                with open(PAGE, 'rb') as f:
                    return self._send(200, f.read(), 'text/html; charset=utf-8')
            except OSError:
                return self._send(500, '找不到配置页面文件 setup_page.html'.encode('utf-8'), 'text/plain; charset=utf-8')
        if u.path == '/api/state':
            if not self._authed():
                return self._send(403, {'error': 'token'})
            return self._send(200, {
                'spec': spec.PRODUCTS,
                'products': {p: _product_state(p) for p in spec.PRODUCTS},
                'focus': _state.get('focus'),
                'config_file': store.config_path(),
                'secret_backend': store.secrets().name,
            })
        return self._send(404, {'error': 'not found'})

    def do_POST(self):
        _state['last'] = time.time()
        if not self._host_ok() or not self._authed():
            return self._send(403, {'error': 'token'})
        if 'application/json' not in (self.headers.get('Content-Type') or ''):
            return self._send(415, {'error': 'json only'})
        try:
            n = min(int(self.headers.get('Content-Length') or 0), 256 * 1024)
            body = json.loads(self.rfile.read(n) or b'{}')
        except Exception:
            return self._send(400, {'error': 'bad json'})
        path = urlparse(self.path).path
        p = body.get('product')
        if path == '/api/close':
            self._send(200, {'ok': True})
            threading.Thread(target=stop, daemon=True).start()
            return
        if p not in spec.PRODUCTS:
            return self._send(400, {'error': '未知产品'})
        if path == '/api/save':
            try:
                st = store.save(p, body.get('values') or {}, body.get('secrets') or {})
            except Exception as e:
                return self._send(200, {'ok': False, 'error': f'保存失败：{e}'})
            st = store.status(p, env=_env(p))
            return self._send(200, {'ok': True, 'status': st, 'state': _product_state(p)})
        if path == '/api/test':
            return self._send(200, _test(p, body.get('values') or {}, body.get('secrets') or {}))
        return self._send(404, {'error': 'not found'})


def _watchdog():
    while True:
        time.sleep(30)
        srv = _state['srv']
        if not srv:
            return
        if time.time() - _state['last'] > IDLE_SECONDS:
            stop()
            return


def open_browser(url):
    """自己调系统命令打开浏览器：webbrowser 模块在部分平台会往 stdout 打字，会弄坏 stdio MCP 的协议通道。"""
    try:
        if sys.platform == 'win32':
            os.startfile(url)  # noqa
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(['xdg-open', url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except Exception:
        return False


def start(focus=None, open_page=True):
    """启动（或复用）向导，返回 {url, opened}。"""
    with _lock:
        _state['focus'] = focus if focus in spec.PRODUCTS else None
        _state['last'] = time.time()
        if not _state['srv']:
            tok = _secrets.token_urlsafe(24)
            handler = type('H', (_Handler,), {'token': tok})
            srv = ThreadingHTTPServer(('127.0.0.1', 0), handler)
            handler.port = srv.server_address[1]
            srv.daemon_threads = True
            _state['srv'] = srv
            _state['url'] = f'http://127.0.0.1:{handler.port}/?t={tok}'
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            threading.Thread(target=_watchdog, daemon=True).start()
        url = _state['url']
        if _state['focus']:
            url += '&p=' + _state['focus']
    opened = open_browser(url) if open_page else False
    return {'url': url, 'opened': opened}


def stop():
    with _lock:
        srv, _state['srv'], _state['url'] = _state['srv'], None, None
    if srv:
        srv.shutdown()
        srv.server_close()


def running():
    return _state['srv'] is not None


def serve_blocking(focus=None):
    """命令行 `python -m jishu_setup` 用：打开页面后一直等到页面点「完成」或超时。"""
    info = start(focus)
    print('配置向导已打开：' + info['url'])
    if not info['opened']:
        print('（没能自动打开浏览器，请复制上面的链接到浏览器）')
    print('在页面里填好、保存后点「完成」，或在这里按 Ctrl+C 结束。')
    try:
        while running():
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop()
