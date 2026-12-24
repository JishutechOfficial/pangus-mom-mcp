# -*- coding: utf-8 -*-
"""两个 MCP 的配置项定义（网页向导、命令行向导、校验共用这一份）。

字段：
  k     存储键（金蝶用环境变量名，盘古用 config.json 的键）
  n     显示名
  t     text | select | switch | tag | secret
        secret = 存进系统凭据管理器，不落盘、不回显
  req   必填（只在 show 条件成立时生效）
  def   默认值
  opts  select 的选项 [{v, t}]
  show  显示条件 {键: 值}，不成立时该项不显示、不校验
  hint  输入框下方提示
  ph    占位示例
"""

PRODUCTS = {
    'kingdee': {
        'name': '金蝶 AI 套件',
        'mcp': 'kingdee-ai-suite',
        'sub': '金蝶 AI 套件 / 星空旗舰版的 OpenAPI 连接，只读账号即可',
        'sections': [
            {'t': '连接地址', 'fields': [
                {'k': 'KDMCP_AISUITE_BASE_URL', 'n': '金蝶地址', 't': 'text', 'req': True,
                 'ph': 'http://<金蝶主机>:<端口>/ierp', 'hint': '浏览器登录金蝶时的地址，到 /ierp 为止'},
                {'k': 'KDMCP_AISUITE_ACCOUNT_ID', 'n': '数据中心 ID', 't': 'text', 'req': True,
                 'hint': '登录页数据中心下拉对应的 accountId，管理员在「数据中心管理」里可查'},
                {'k': 'KDMCP_AISUITE_NO_PROXY', 'n': '不走系统代理', 't': 'switch', 'def': True,
                 'hint': '内网地址建议开启'},
            ]},
            {'t': '认证', 'fields': [
                {'k': 'KDMCP_AISUITE_AUTH_MODE', 'n': '认证方式', 't': 'select', 'def': 'oauth2', 'req': True,
                 'opts': [{'v': 'oauth2', 't': '第三方应用（OAuth2，推荐）'}, {'v': 'apptoken', 't': '旧版 AppToken'}]},
                {'k': 'KDMCP_AISUITE_CLIENT_ID', 'n': '应用系统编码', 't': 'text', 'req': True,
                 'show': {'KDMCP_AISUITE_AUTH_MODE': 'oauth2'}, 'hint': '「第三方应用」里的系统编码（client_id）'},
                {'k': 'KDMCP_AISUITE_CLIENT_SECRET', 'n': '认证密钥', 't': 'secret', 'req': True,
                 'show': {'KDMCP_AISUITE_AUTH_MODE': 'oauth2'}, 'hint': '「第三方应用」里的 AccessToken 认证密钥，存进本机凭据管理器，不写进任何文件'},
                {'k': 'KDMCP_AISUITE_APP_ID', 'n': '应用 ID', 't': 'text', 'req': True,
                 'show': {'KDMCP_AISUITE_AUTH_MODE': 'apptoken'}, 'hint': '旧接口的 AppID'},
                {'k': 'KDMCP_AISUITE_APP_SECRET', 'n': '应用密钥', 't': 'secret', 'req': True,
                 'show': {'KDMCP_AISUITE_AUTH_MODE': 'apptoken'}, 'hint': '旧接口的 AppSecret，存进本机凭据管理器，不写进任何文件'},
                {'k': 'KDMCP_AISUITE_TENANT_ID', 'n': '租户 ID', 't': 'text',
                 'show': {'KDMCP_AISUITE_AUTH_MODE': 'apptoken'}},
                {'k': 'KDMCP_AISUITE_USERNAME', 'n': '代理用户', 't': 'text', 'req': True,
                 'hint': '专用只读账号，不要用 administrator'},
            ]},
            {'t': '安全边界', 'fields': [
                {'k': 'KDMCP_ALLOWED_ORGS', 'n': '允许的组织', 't': 'tag', 'req': True,
                 'hint': '输入一个编码后回车；不在这里的组织一律拒绝访问'},
                {'k': 'KDMCP_ENABLE_WRITE', 'n': '开放写工具', 't': 'switch', 'def': False,
                 'hint': '默认关闭，只能查询。开启后保存、提交、审核类工具才会出现，高风险操作仍不执行'},
                {'k': 'KDMCP_KNOWLEDGE_ROOT', 'n': '知识库文件夹', 't': 'text',
                 'hint': '「00 AI交付管理系统」文件夹的完整路径；放在默认位置时可留空'},
            ]},
        ],
    },
    'pangus': {
        'name': '盘古 MOM',
        'mcp': 'pangus-mom',
        'sub': '盘古 MOM（IMS V6）API 网关连接与写入安全闸门',
        'sections': [
            {'t': '连接', 'fields': [
                {'k': 'gw', 'n': '网关地址', 't': 'text', 'req': True, 'ph': 'http://<网关主机>:<端口>',
                 'hint': '打开 http://<WEB地址>/serviceConfig.js，复制 baseUrl，不要猜端口'},
                {'k': 'user', 'n': '登录账号', 't': 'text', 'req': True},
                {'k': 'pass', 'n': '登录密码', 't': 'secret', 'req': True,
                 'hint': '存进本机凭据管理器，不写进任何文件'},
                {'k': 'client_type', 'n': '客户端类型', 't': 'text', 'def': 'w', 'hint': '一般保持 w'},
            ]},
            {'t': '环境与写入', 'fields': [
                {'k': 'env_label', 'n': '环境名称', 't': 'text', 'req': True, 'ph': '培训环境',
                 'hint': '每次返回结果都会带上，防止连错环境'},
                {'k': 'mode', 'n': '安全模式', 't': 'select', 'def': 'readonly', 'req': True,
                 'opts': [{'v': 'readonly', 't': '只读（推荐）'}, {'v': 'confirm', 't': '可写，每次写入需确认'}]},
                {'k': 'write_allowed_gateways', 'n': '允许写入的网关', 't': 'tag',
                 'show': {'mode': 'confirm'},
                 'hint': '只填培训或测试环境的网关（主机:端口），输入后回车；不在名单里的网关一律不写'},
                {'k': 'test_data_prefix', 'n': '测试数据前缀', 't': 'text', 'def': 'DEMO_',
                 'show': {'mode': 'confirm'}, 'hint': '写入的测试单据编码必须以它开头'},
                {'k': 'auto_confirm_test', 'n': '测试环境免确认', 't': 'switch', 'def': False,
                 'show': {'mode': 'confirm'},
                 'hint': '默认关。打开后，环境名称含「测试」、写入参数带测试数据前缀、且不是高风险动作的写入直接执行，不再逐次确认；任何一条不满足仍要确认'},
            ]},
        ],
    },
}


def fields(product):
    out = []
    for s in PRODUCTS[product]['sections']:
        out.extend(s['fields'])
    return out


def field(product, key):
    for f in fields(product):
        if f['k'] == key:
            return f
    return None


def secret_keys(product):
    return [f['k'] for f in fields(product) if f['t'] == 'secret']


def defaults(product):
    return {f['k']: f['def'] for f in fields(product) if 'def' in f}


def visible(f, values):
    cond = f.get('show') or {}
    return all(str(values.get(k, '')) == str(v) for k, v in cond.items())


def empty(v):
    return v is None or v == '' or v == [] or (isinstance(v, str) and v.strip() == '')


def missing(product, values, secrets_set):
    """values：非敏感值（已合并默认值）；secrets_set：{secret_key: bool}。返回缺少的字段显示名。"""
    vals = dict(defaults(product))
    vals.update({k: v for k, v in values.items() if not empty(v)})
    out = []
    for f in fields(product):
        if not f.get('req') or not visible(f, vals):
            continue
        if f['t'] == 'secret':
            if not secrets_set.get(f['k']):
                out.append(f['n'])
        elif empty(vals.get(f['k'])):
            out.append(f['n'])
    return out
