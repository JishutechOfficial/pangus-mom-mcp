/* ============================================================================
   MCP 连接配置（JishuTech UI V1.8.3）
   ----------------------------------------------------------------------------
   本地配置向导页：由 MCP 进程在 127.0.0.1 上提供，配置项定义来自 jishu_setup/spec.py
   （构建前由 gen_module.py 写入下方 SPEC，Python 与页面共用一份定义）。
   数据只在本机：页面 → 127.0.0.1 本地接口 → ~/.jishutech/mcp.json + 系统凭据管理器。
   不写样式、不拼 DOM（ENG-03）；外观全部来自公共层。
   ========================================================================== */
(function (L) {
  'use strict';
  const SPEC = /*SPEC*/{"kingdee": {"name": "金蝶 AI 套件", "mcp": "kingdee-ai-suite", "sub": "金蝶 AI 套件 / 星空旗舰版的 OpenAPI 连接，只读账号即可", "sections": [{"t": "连接地址", "fields": [{"k": "KDMCP_AISUITE_BASE_URL", "n": "金蝶地址", "t": "text", "req": true, "ph": "http://<金蝶主机>:<端口>/ierp", "hint": "浏览器登录金蝶时的地址，到 /ierp 为止"}, {"k": "KDMCP_AISUITE_ACCOUNT_ID", "n": "数据中心 ID", "t": "text", "req": true, "hint": "登录页数据中心下拉对应的 accountId，管理员在「数据中心管理」里可查"}, {"k": "KDMCP_AISUITE_NO_PROXY", "n": "不走系统代理", "t": "switch", "def": true, "hint": "内网地址建议开启"}]}, {"t": "认证", "fields": [{"k": "KDMCP_AISUITE_AUTH_MODE", "n": "认证方式", "t": "select", "def": "oauth2", "req": true, "opts": [{"v": "oauth2", "t": "第三方应用（OAuth2，推荐）"}, {"v": "apptoken", "t": "旧版 AppToken"}]}, {"k": "KDMCP_AISUITE_CLIENT_ID", "n": "应用系统编码", "t": "text", "req": true, "show": {"KDMCP_AISUITE_AUTH_MODE": "oauth2"}, "hint": "「第三方应用」里的系统编码（client_id）"}, {"k": "KDMCP_AISUITE_CLIENT_SECRET", "n": "认证密钥", "t": "secret", "req": true, "show": {"KDMCP_AISUITE_AUTH_MODE": "oauth2"}, "hint": "「第三方应用」里的 AccessToken 认证密钥，存进本机凭据管理器，不写进任何文件"}, {"k": "KDMCP_AISUITE_APP_ID", "n": "应用 ID", "t": "text", "req": true, "show": {"KDMCP_AISUITE_AUTH_MODE": "apptoken"}, "hint": "旧接口的 AppID"}, {"k": "KDMCP_AISUITE_APP_SECRET", "n": "应用密钥", "t": "secret", "req": true, "show": {"KDMCP_AISUITE_AUTH_MODE": "apptoken"}, "hint": "旧接口的 AppSecret，存进本机凭据管理器，不写进任何文件"}, {"k": "KDMCP_AISUITE_TENANT_ID", "n": "租户 ID", "t": "text", "show": {"KDMCP_AISUITE_AUTH_MODE": "apptoken"}}, {"k": "KDMCP_AISUITE_USERNAME", "n": "代理用户", "t": "text", "req": true, "hint": "专用只读账号，不要用 administrator"}]}, {"t": "安全边界", "fields": [{"k": "KDMCP_ALLOWED_ORGS", "n": "允许的组织", "t": "tag", "req": true, "hint": "输入一个编码后回车；不在这里的组织一律拒绝访问"}, {"k": "KDMCP_ENABLE_WRITE", "n": "开放写工具", "t": "switch", "def": false, "hint": "默认关闭，只能查询。开启后保存、提交、审核类工具才会出现，高风险操作仍不执行"}, {"k": "KDMCP_KNOWLEDGE_ROOT", "n": "知识库文件夹", "t": "text", "hint": "「00 AI交付管理系统」文件夹的完整路径；放在默认位置时可留空"}]}]}, "pangus": {"name": "盘古 MOM", "mcp": "pangus-mom", "sub": "盘古 MOM（IMS V6）API 网关连接与写入安全闸门", "sections": [{"t": "连接", "fields": [{"k": "gw", "n": "网关地址", "t": "text", "req": true, "ph": "http://<网关主机>:<端口>", "hint": "打开 http://<WEB地址>/serviceConfig.js，复制 baseUrl，不要猜端口"}, {"k": "user", "n": "登录账号", "t": "text", "req": true}, {"k": "pass", "n": "登录密码", "t": "secret", "req": true, "hint": "存进本机凭据管理器，不写进任何文件"}, {"k": "client_type", "n": "客户端类型", "t": "text", "def": "w", "hint": "一般保持 w"}]}, {"t": "环境与写入", "fields": [{"k": "env_label", "n": "环境名称", "t": "text", "req": true, "ph": "培训环境", "hint": "每次返回结果都会带上，防止连错环境"}, {"k": "mode", "n": "安全模式", "t": "select", "def": "readonly", "req": true, "opts": [{"v": "readonly", "t": "只读（推荐）"}, {"v": "confirm", "t": "可写，每次写入需确认"}]}, {"k": "write_allowed_gateways", "n": "允许写入的网关", "t": "tag", "show": {"mode": "confirm"}, "hint": "只填培训或测试环境的网关（主机:端口），输入后回车；不在名单里的网关一律不写"}, {"k": "test_data_prefix", "n": "测试数据前缀", "t": "text", "def": "DEMO_", "show": {"mode": "confirm"}, "hint": "写入的测试单据编码必须以它开头"}, {"k": "auto_confirm_test", "n": "测试环境免确认", "t": "switch", "def": false, "show": {"mode": "confirm"}, "hint": "默认关。打开后，环境名称含「测试」、写入参数带测试数据前缀、且不是高风险动作的写入直接执行，不再逐次确认；任何一条不满足仍要确认"}]}]}}/*END*/;
  const APP = { code: 'MCP', name: 'MCP 连接配置', icon: 'solar:plug-circle-bold-duotone' };
  const Q = new URLSearchParams(location.search);
  const TOKEN = Q.get('t') || '';
  const FOCUS = Q.get('p') || '';
  const LIVE = !!TOKEN;
  const MENU_OF = { kingdee: '金蝶连接', pangus: '盘古连接' };
  const PAGE_OF = { kingdee: 'conn-kingdee', pangus: 'conn-pangus' };
  const ICON_OF = { kingdee: 'solar:database-bold-duotone', pangus: 'solar:server-square-bold-duotone' };
  const LIST_COLS = {
    kingdee: { KDMCP_AISUITE_BASE_URL: 260, KDMCP_AISUITE_USERNAME: 120, KDMCP_ALLOWED_ORGS: 160, KDMCP_ENABLE_WRITE: 100 },
    pangus: { gw: 240, user: 120, env_label: 120, mode: 150 }
  };
  const ST_TAG = { '已配置': 'tg-ok', '缺必填项': 'tg-w', '未配置': 'tg-d' };
  const SECRET_TAG = { '已设置': 'tg-ok', '未设置': 'tg-d' };

  /* ── 1. 配置项定义 → 公共层字段 ── */
  const specFields = p => SPEC[p].sections.reduce((a, s) => a.concat(s.fields.map(f => Object.assign({ sec: s.t }, f))), []);
  const optText = (f, v) => ((f.opts || []).filter(o => o.v === v)[0] || {}).t || '';

  function toFields(p) {
    const cols = LIST_COLS[p];
    const out = [
      { k: 'prod', n: '产品', t: 'text', w: 140, cls: 'pk', ed: false, inEdit: false, sec: '状态' },
      { k: 'st', n: '配置状态', t: 'select', w: 100, opts: Object.keys(ST_TAG).map(v => ({ v: v, t: v })), tagMap: ST_TAG, inEdit: false, sec: '状态' },
      { k: 'miss', n: '缺少项', t: 'textarea', inList: false, inEdit: false, sec: '状态' },
      { k: 'envNote', n: '环境变量覆盖', t: 'textarea', inList: false, inEdit: false, sec: '状态',
        tip: '这些项以本机环境变量为准，在这里修改不生效；要改请先删除对应的环境变量' }
    ];
    specFields(p).forEach(f => {
      const cond = f.show ? Object.keys(f.show).map(k => {
        const cf = specFields(p).filter(x => x.k === k)[0];
        return '「' + cf.n + '」选「' + optText(cf, f.show[k]) + '」时' + (f.req ? '必填' : '填写');
      }).join('，') + '。' : '';
      const base = { k: f.k, n: f.n, sec: f.sec, hint: cond + (f.hint || ''), req: !!f.req && !f.show && f.t !== 'secret' };
      if (cols[f.k]) base.w = cols[f.k]; else base.inList = false;
      if (f.t === 'secret') {
        out.push(Object.assign(base, { t: 'text', inList: false, inView: false,
          hint: (f.hint || '') + '。已设置时留空表示不修改' }));
        out.push({ k: f.k + '__st', n: f.n, t: 'select', opts: [{ v: '已设置', t: '已设置' }, { v: '未设置', t: '未设置' }],
          tagMap: SECRET_TAG, inList: false, inEdit: false, sec: f.sec });
      } else if (f.t === 'select') {
        out.push(Object.assign(base, { t: 'select', opts: f.opts }));
      } else if (f.t === 'switch') {
        out.push(Object.assign(base, { t: 'switch', sw: ['开启', '关闭'] }));
      } else if (f.t === 'tag') {
        out.push(Object.assign(base, { t: 'tag' }));
      } else {
        out.push(Object.assign(base, { t: 'text', cls: f.k.indexOf('URL') > -1 || f.k === 'gw' ? 'mono' : undefined }));
      }
    });
    return out;
  }

  /* ── 2. 行数据：每个产品一行（当前连接） ── */
  const STATE = { products: {}, backend: '', file: '' };
  function rowOf(p) {
    const s = STATE.products[p] || { values: {}, secrets_set: {}, env_overrides: {}, status: null };
    const row = { id: p, prod: SPEC[p].name };
    specFields(p).forEach(f => {
      if (f.t === 'secret') { row[f.k] = ''; row[f.k + '__st'] = s.secrets_set[f.k] ? '已设置' : '未设置'; }
      else row[f.k] = s.values[f.k] !== undefined ? s.values[f.k] : (f.def !== undefined ? f.def : (f.t === 'tag' ? [] : ''));
    });
    const miss = s.status ? s.status.missing : specFields(p).filter(f => f.req && !f.show).map(f => f.n);
    row.st = !s.status ? '未配置' : (miss.length ? '缺必填项' : '已配置');
    row.miss = miss.length ? miss.join('、') : '';
    const env = Object.keys(s.env_overrides || {});
    row.envNote = env.length ? env.map(k => (specFields(p).filter(f => f.k === k)[0] || { n: k }).n + '（' + k + '）').join('、') : '';
    return row;
  }

  /* ── 3. 本地接口 ── */
  function api(path, body) {
    if (!LIVE) return Promise.reject(new Error('预览模式'));
    return fetch(path, {
      method: body ? 'POST' : 'GET',
      headers: Object.assign({ 'X-Setup-Token': TOKEN }, body ? { 'Content-Type': 'application/json' } : {}),
      body: body ? JSON.stringify(body) : undefined
    }).then(r => { if (r.status === 403) throw new Error('链接已失效'); return r.json(); });
  }

  /* 从编辑抽屉读值（下拉存选项值，不存显示文本） */
  function readDrawer(p, dr) {
    const values = {}, secrets = {};
    specFields(p).forEach(f => {
      const el = dr.querySelector('[data-fk="' + f.k + '"]');
      if (!el) return;
      if (f.t === 'secret') { if (el.value) secrets[f.k] = el.value; return; }
      if (f.t === 'switch') { values[f.k] = el.checked; return; }
      if (f.t === 'select') { const o = (f.opts || []).filter(x => x.t === el.value)[0]; values[f.k] = o ? o.v : (f.def || ''); return; }
      if (f.t === 'tag') { values[f.k] = Array.prototype.map.call(el.querySelectorAll('.tag-item'), x => x.firstChild.textContent.trim()).filter(Boolean); return; }
      values[f.k] = el.value.trim();
    });
    return { values: values, secrets: secrets };
  }

  /* 密钥输入框掩码（D-001）：获得焦点时把 input 的 type 改为 password，不改外观 */
  const SECRET_KEYS = Object.keys(SPEC).reduce((a, p) => a.concat(specFields(p).filter(f => f.t === 'secret').map(f => f.k)), []);
  document.addEventListener('focusin', e => {
    const el = e.target;
    if (!el || el.tagName !== 'INPUT' || SECRET_KEYS.indexOf(el.getAttribute('data-fk')) < 0 || el.type === 'password') return;
    el.type = 'password'; el.autocomplete = 'new-password'; el.placeholder = '输入新值；留空表示不修改';
  });

  function showTest(p, r) {
    L.modal({
      title: SPEC[p].name + ' · 测试连接',
      msg: (r.ok ? '连接成功。' : '连接失败。') + (r.summary ? r.summary : '') + (r.detail ? '：' + r.detail : ''),
      level: r.ok ? undefined : 'danger', okText: '确认'
    });
  }

  function runTest(p, row) {
    if (!LIVE) { L.toast('预览模式不能测试连接', 'info'); return; }
    const s = STATE.products[p] || {};
    if (!s.testable) { L.toast('请在' + SPEC[p].name + ' 的 MCP 里测试：让 AI 调用它的状态检查工具', 'info'); return; }
    const values = {};
    specFields(p).forEach(f => { if (f.t !== 'secret') values[f.k] = row[f.k]; });
    L.toast('正在测试连接…', 'info');
    api('/api/test', { product: p, values: values, secrets: {} }).then(r => showTest(p, r)).catch(e => L.toast(e.message, 'err'));
  }

  function refresh(p, state) {
    STATE.products[p] = state;
    const def = PAGES[PAGE_OF[p]];
    def.rows[0] = rowOf(p);
    updateDash();
    L.repaint();
  }

  /* ── 4. 业务页面：每个产品一页 ── */
  const PAGES = {};
  Object.keys(SPEC).forEach(p => {
    PAGES[PAGE_OF[p]] = {
      id: PAGE_OF[p], title: MENU_OF[p] + '配置', sub: SPEC[p].sub + '。保存后下一次调用 MCP 工具即生效，不用重启 AI 客户端',
      icon: ICON_OF[p], objName: '连接配置', rowKey: 'prod', rows: [rowOf(p)], fields: toFields(p),
      docLike: false, flow: false, dw: 'dw-2',
      actions: [{ t: '完成', cls: 'bp', act: 'finish' }, { t: '测试连接', cls: 'bs', act: 'test' }],
      rowActs: [{ t: '查看', act: 'view' }, { t: '编辑', act: 'edit' }, { t: '测试连接', act: 'handle' }],
      notice: (row, editable) => editable && row.envNote ? '以下项由本机环境变量决定，在这里修改不生效：' + row.envNote : '',
      onAct: (act, el) => {
        const row = PAGES[PAGE_OF[p]].rows[0];
        if (act === 'handle' || act === 'test') { runTest(p, row); return; }
        if (act === 'finish') { finish(); return; }
      },
      onSave: el => {
        const dr = el.closest('.drawer');
        if (!LIVE) { L.closeDrawer(); L.toast('预览模式不保存', 'info'); return; }
        const v = readDrawer(p, dr);
        api('/api/save', { product: p, values: v.values, secrets: v.secrets }).then(r => {
          if (!r.ok) { L.toast(r.error || '保存失败', 'err'); return; }
          L.closeDrawer();
          refresh(p, r.state);
          const miss = r.status.missing;
          if (miss.length) { L.toast('已保存，还缺：' + miss.join('、'), 'warn'); return; }
          if (r.state.testable) runTest(p, PAGES[PAGE_OF[p]].rows[0]);
          else L.toast('已保存，配置完整', 'ok');
        }).catch(e => L.toast(e.message, 'err'));
      }
    };
  });

  function finish() {
    const left = Object.keys(SPEC).filter(p => PAGES[PAGE_OF[p]].rows[0].st !== '已配置').map(p => SPEC[p].name);
    L.modal({
      title: '完成配置',
      msg: (left.length ? '「' + left.join('、') + '」还没配置完整，以后可以随时让 AI 重新打开向导。' : '全部配置完整。') +
        '确认后关闭向导，回到 AI 对话继续即可。',
      okText: '确认',
      onOk: () => { api('/api/close', {}).catch(() => null); L.toast('向导已关闭，可以关掉这个页面了', 'ok'); }
    });
  }

  /* ── 5. 外壳：仪表板（连接总览） ── */
  const KPIS = [];
  const DOMAINS = Object.keys(SPEC).map(p => ({
    src: '本机 · ' + SPEC[p].mcp, icon: p === 'kingdee' ? 'v7:base-int' : 'v7:mfg-shop', c: 'p',
    n: SPEC[p].name, code: SPEC[p].mcp, meta: [], sub: SPEC[p].sub, page: PAGE_OF[p]
  }));
  function updateDash() {
    KPIS.length = 0;
    Object.keys(SPEC).forEach(p => {
      const row = PAGES[PAGE_OF[p]].rows[0], ok = row.st === '已配置';
      KPIS.push({ icon: ICON_OF[p], c: ok ? 'ok' : 'w', t: SPEC[p].name, v: row.st,
        s: ok ? '下一次调用工具即生效' : (row.miss ? '还缺：' + L.esc(row.miss) : '点击下方卡片开始填写') });
    });
    KPIS.push({ icon: 'solar:shield-keyhole-bold-duotone', c: 'p', t: '密钥存放', v: L.esc(STATE.backend || '系统凭据管理器'), s: '密钥不写进任何文件' });
    KPIS.push({ icon: 'solar:settings-bold-duotone', c: 'p', t: '共享配置', v: '1 份', s: L.esc(STATE.file || '~/.jishutech/mcp.json') });
    DOMAINS.forEach(d => {
      const p = Object.keys(PAGE_OF).filter(k => PAGE_OF[k] === d.page)[0], row = PAGES[d.page].rows[0];
      d.meta = [[row.st, '状态'], [String(specFields(p).length), '配置项']];
    });
  }
  updateDash();

  const SHELL = L.appShell({
    app: APP,
    dashboard: { sub: '填一次，Claude、Cursor 等所有 AI 客户端里的同一个 MCP 都能用', kpis: KPIS, domains: DOMAINS },
    perm: { roles: [], users: [], matrix: { menus: [] }, dims: [], logs: [] },
    settings: []
  });
  PAGES.dashboard = SHELL.pages.dashboard;

  /* ── 6. 菜单：本机工具没有角色与授权，只保留仪表板 + 业务分组（例外见交付说明） ── */
  const NAV = [
    { t: '仪表板', icon: 'solar:widget-2-bold-duotone', leaf: 'dashboard' },
    { t: '连接配置', icon: APP.icon, items: Object.keys(SPEC).map(p => ({ k: PAGE_OF[p], t: MENU_OF[p] })) }
  ];

  L.boot({ nav: NAV, pages: PAGES, home: PAGE_OF[FOCUS] || 'dashboard', verLabel: { edition: '通用版', industry: false } });

  /* ── 7. 读取本机当前配置 ── */
  if (LIVE) {
    api('/api/state').then(s => {
      STATE.backend = s.secret_backend; STATE.file = s.config_file;
      Object.keys(SPEC).forEach(p => { if (s.products[p]) STATE.products[p] = s.products[p]; PAGES[PAGE_OF[p]].rows[0] = rowOf(p); });
      updateDash(); L.repaint();
    }).catch(e => L.pageState('error'));
  }
})(window.LEGE);
