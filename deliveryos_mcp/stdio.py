# -*- coding: utf-8 -*-
"""零依赖 MCP stdio 服务。

协议：JSON-RPC 2.0，每条消息一行 UTF-8 JSON（MCP stdio transport）。
支持 initialize / notifications/initialized / ping / tools/list / tools/call。
没有用官方 SDK，是为了在客户电脑、离线环境里只要有 Python 3.8+ 就能跑。

stdout 只给协议用：工具执行期间把 print 重定向到 stderr（旧脚本里有 print，否则会把协议流写坏）。
"""
import contextlib
import json
import sys
import time
import traceback

from . import envelope as E

PROTOCOL_VERSIONS = ('2025-06-18', '2025-03-26', '2024-11-05')


class Tool:
    def __init__(self, name, description, schema, handler, read_only=True, destructive=False, title=''):
        self.name = name
        self.description = description
        self.schema = schema
        self.handler = handler
        self.read_only = read_only
        self.destructive = destructive
        self.title = title or name

    def spec(self):
        return {
            'name': self.name,
            'title': self.title,
            'description': self.description,
            'inputSchema': self.schema,
            'annotations': {
                'title': self.title,
                'readOnlyHint': self.read_only,
                'destructiveHint': self.destructive,
                'idempotentHint': self.read_only,
                'openWorldHint': False,
            },
        }


class Server:
    def __init__(self, name, version, instructions, guard, meta):
        self.name = name
        self.version = version
        self.instructions = instructions
        self.guard = guard
        self.meta = meta            # {'product':..,'env':..,'mode':..}
        self.tools = {}
        self._out = sys.stdout.buffer

    def tool(self, **kw):
        def deco(fn):
            t = Tool(handler=fn, **kw)
            self.tools[t.name] = t
            return fn
        return deco

    # ---------- 调用 ----------
    def call(self, name, args):
        t = self.tools.get(name)
        if not t:
            return E.failed(f'没有工具 {name}', code='NO_TOOL', next_steps=['先调用 tools/list 看可用工具'])
        t0 = time.time()
        try:
            with contextlib.redirect_stdout(sys.stderr):
                res = t.handler(args or {})
        except Exception as e:  # 工具内部异常也走统一格式
            traceback.print_exc(file=sys.stderr)
            res = E.failed(f'{name} 执行异常', code='EXCEPTION', message=f'{type(e).__name__}: {str(e)[:300]}',
                           next_steps=['检查参数；若反复出现，把这条错误发给实施负责人'])
        ms = int((time.time() - t0) * 1000)
        res.setdefault('meta', {})
        res['meta'].update(self.meta)
        res['meta'].update({'tool': name, 'elapsed_ms': ms})
        try:
            self.guard.audit(name, args, res, ms)
        except Exception:
            traceback.print_exc(file=sys.stderr)
        return res

    # ---------- 协议 ----------
    def _send(self, msg):
        data = self.serialize(msg)
        self._out.write(data.encode('utf-8') + b'\n')
        self._out.flush()

    def handle(self, msg):
        mid = msg.get('id')
        method = msg.get('method')
        params = msg.get('params') or {}
        if method is None:          # 客户端发来的响应，忽略
            return None
        if method == 'initialize':
            want = params.get('protocolVersion')
            ver = want if want in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            return {'protocolVersion': ver,
                    'capabilities': {'tools': {'listChanged': False}},
                    'serverInfo': {'name': self.name, 'version': self.version},
                    'instructions': self.instructions}
        if method == 'ping':
            return {}
        if method == 'tools/list':
            return {'tools': [t.spec() for t in self.tools.values()]}
        if method == 'tools/call':
            res = self.call(params.get('name'), params.get('arguments') or {})
            text = json.dumps(res, ensure_ascii=False, indent=1)
            return {'content': [{'type': 'text', 'text': text}],
                    'structuredContent': res,
                    'isError': res.get('status') in ('failed',)}
        if method.startswith('notifications/'):
            return None
        raise LookupError(method)

    def dispatch(self, m):
        """一条消息 → 完整 JSON-RPC 回复（通知返回 None）。stdio 和 HTTP 共用。"""
        mid = m.get('id')
        try:
            result = self.handle(m)
            if mid is not None and result is not None:
                return {'jsonrpc': '2.0', 'id': mid, 'result': result}
            if mid is not None and m.get('method') and not m['method'].startswith('notifications/'):
                return {'jsonrpc': '2.0', 'id': mid, 'result': {}}
        except LookupError as e:
            if mid is not None:
                return {'jsonrpc': '2.0', 'id': mid,
                        'error': {'code': -32601, 'message': f'Method not found: {e}'}}
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            if mid is not None:
                return {'jsonrpc': '2.0', 'id': mid,
                        'error': {'code': -32603, 'message': f'{type(e).__name__}: {e}'}}
        return None

    def serialize(self, msg):
        return self.guard.scrub_text(json.dumps(msg, ensure_ascii=False))

    def serve(self):
        for raw in sys.stdin.buffer:
            raw = raw.strip()
            if not raw:
                continue
            try:
                msg = json.loads(raw.decode('utf-8-sig'))
            except Exception:
                self._send({'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}})
                continue
            batch = msg if isinstance(msg, list) else [msg]
            for m in batch:
                reply = self.dispatch(m)
                if reply is not None:
                    self._send(reply)

    def serve_http(self, **opts):
        """Streamable HTTP 方式提供服务（见 http_transport.py）。工具、守卫、密码抹除与 stdio 完全相同。"""
        from .http_transport import serve_http
        return serve_http(self.dispatch, self.serialize, name=self.name, **opts)
