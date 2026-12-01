# -*- coding: utf-8 -*-
"""零依赖 MCP Streamable HTTP 传输（只用标准库）。

和 stdio 共用同一套消息处理：这里只负责收发 HTTP，不改工具、守卫和脱敏逻辑。

实现范围（MCP 2025-06-18 Streamable HTTP 的无状态子集）：
  POST <path>   请求体是一条或一批 JSON-RPC 消息，返回 application/json
                全是通知/响应时返回 202 空体
  GET  <path>   405（不提供服务端推送流）
  GET  /healthz 200 "ok"（不需要令牌，不返回任何配置）

访问控制：
  令牌二选一：请求头 Authorization: Bearer <令牌>，或把令牌放进路径 <path>/<令牌>
  （Claude 网页/App 的自定义连接器不能加请求头，所以支持路径令牌）。
  没设令牌时拒绝启动，除非显式 --allow-no-auth（只建议本机调试）。
  带 Origin 头的请求必须在白名单里，防 DNS 重绑定。
  默认只监听 127.0.0.1，由 Cloudflare Tunnel / frp / Nginx 在本机转发进来。
"""
import hmac
import json
import sys
import threading
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 2 * 1024 * 1024


def serve_http(respond, serialize, *, host="127.0.0.1", port=8700, path="/mcp",
               token=None, allow_no_auth=False, allowed_origins=(), name="mcp"):
    """respond(msg_dict) -> 完整 JSON-RPC 回复 dict 或 None（通知）
    serialize(reply_dict) -> str（在这里做出口脱敏）"""
    path = "/" + path.strip("/")
    token = (token or "").strip()
    if not token and not allow_no_auth:
        raise SystemExit(f"[{name}] 未设置访问令牌（MCP_HTTP_TOKEN），拒绝以 HTTP 方式启动。"
                         "生成一个：python -c \"import secrets;print(secrets.token_urlsafe(32))\"")
    if token and len(token) < 24:
        raise SystemExit(f"[{name}] 访问令牌太短，至少 24 个字符。")
    allowed_origins = {o.strip().rstrip("/") for o in allowed_origins if o.strip()}
    lock = threading.Lock()  # 工具实现按单线程写的，这里串行执行

    class Handler(BaseHTTPRequestHandler):
        server_version = name
        sys_version = ""

        def log_message(self, fmt, *args):  # 不把路径（可能含令牌）写进日志
            sys.stderr.write(f"[{name}] {self.address_string()} {self.command} {self._safe_path()} -> {args[1] if len(args) > 1 else ''}\n")

        def _safe_path(self):
            p = self.path.split("?", 1)[0]
            return path + "/***" if p.startswith(path + "/") else p

        def _send(self, code, body=b"", ctype="application/json", extra=None):
            self.send_response(code)
            if body:
                self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _err(self, code, msg):
            body = json.dumps({"jsonrpc": "2.0", "id": None,
                               "error": {"code": -32000, "message": msg}}, ensure_ascii=False).encode("utf-8")
            self._send(code, body)

        def _authorized(self):
            p = self.path.split("?", 1)[0].rstrip("/")
            if p == path:
                given = ""
                auth = self.headers.get("Authorization", "")
                if auth.lower().startswith("bearer "):
                    given = auth[7:].strip()
            elif p.startswith(path + "/") and p.count("/") == path.count("/") + 1:
                given = p[len(path) + 1:]
            else:
                return None  # 路径不对
            if not token:
                return True
            return hmac.compare_digest(given.encode(), token.encode())

        def _origin_ok(self):
            origin = (self.headers.get("Origin") or "").rstrip("/")
            return not origin or origin in allowed_origins

        def _guard(self):
            ok = self._authorized()
            if ok is None:
                self._send(404, b"not found", "text/plain")
                return False
            if not self._origin_ok():
                self._err(403, "Origin not allowed")
                return False
            if not ok:
                self._err(401, "Unauthorized")
                return False
            return True

        def do_GET(self):
            if self.path.split("?", 1)[0] == "/healthz":
                return self._send(200, b"ok", "text/plain")
            if self._guard():
                self._send(405, b"", extra={"Allow": "POST"})

        def do_DELETE(self):
            if self._guard():
                self._send(405, b"", extra={"Allow": "POST"})

        def do_POST(self):
            if not self._guard():
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n <= 0 or n > MAX_BODY:
                return self._err(413 if n > MAX_BODY else 400, "Bad Content-Length")
            raw = self.rfile.read(n)
            try:
                msg = json.loads(raw.decode("utf-8-sig"))
            except Exception:
                return self._send(400, json.dumps({"jsonrpc": "2.0", "id": None,
                                                   "error": {"code": -32700, "message": "Parse error"}}).encode())
            is_batch = isinstance(msg, list)
            batch = msg if is_batch else [msg]
            if not batch or not all(isinstance(m, dict) for m in batch):
                return self._err(400, "Invalid Request")
            replies = []
            with lock:
                for m in batch:
                    try:
                        r = respond(m)
                    except Exception as e:
                        traceback.print_exc(file=sys.stderr)
                        r = None if "id" not in m else {
                            "jsonrpc": "2.0", "id": m.get("id"),
                            "error": {"code": -32603, "message": f"Internal error: {type(e).__name__}"}}
                    if r is not None:
                        replies.append(serialize(r))
            if not replies:
                return self._send(202)
            body = ("[" + ",".join(replies) + "]") if is_batch else replies[0]
            extra = {}
            if any(m.get("method") == "initialize" for m in batch):
                extra["Mcp-Session-Id"] = uuid.uuid4().hex
            self._send(200, body.encode("utf-8"), extra=extra)

    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    auth = "令牌" if token else "无令牌(仅调试)"
    print(f"[{name}] HTTP MCP 监听 http://{host}:{port}{path}  访问控制={auth}", file=sys.stderr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


def http_options(argv, env, default_port):
    """从命令行 / 环境变量取 HTTP 选项。"""
    def opt(flag, env_key, default):
        if flag in argv:
            i = argv.index(flag)
            if i + 1 < len(argv):
                return argv[i + 1]
        return env.get(env_key) or default
    return dict(
        host=opt("--host", "MCP_HTTP_HOST", "127.0.0.1"),
        port=int(opt("--port", "MCP_HTTP_PORT", str(default_port))),
        path=opt("--path", "MCP_HTTP_PATH", "/mcp"),
        token=env.get("MCP_HTTP_TOKEN", ""),
        allow_no_auth="--allow-no-auth" in argv,
        allowed_origins=[o for o in (env.get("MCP_HTTP_ALLOWED_ORIGINS") or "").split(",") if o.strip()],
    )
