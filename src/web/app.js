/* RuleForge 1.0.0 — front-end */
'use strict';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const KIND_LABEL = {
  'geosite': 'geosite',
  'geoip': 'geoip',
  'domain-set': '域名集',
  'ipcidr-set': 'IP 集',
  'rules': '规则集',
};

const FORMAT_LABEL = { dat: 'DAT', mrs: 'MRS', txt: 'TXT', list: 'LIST', yaml: 'YAML' };

// L1 match atoms, L2 references, L3 environment/logic, L4 unknown lines.
// The authoritative table comes from GET /api/types at boot; this is the fallback.
const TYPE_META = {
  domain:   { label: 'DOMAIN-SUFFIX', cls: 't-l1', group: 'L1', hint: '域名后缀，匹配自身及所有子域' },
  full:     { label: 'DOMAIN', cls: 't-l1', group: 'L1', hint: '精确域名，只匹配它本身' },
  keyword:  { label: 'DOMAIN-KEYWORD', cls: 't-l1', group: 'L1', hint: '域名包含的子串' },
  regexp:   { label: 'DOMAIN-REGEX', cls: 't-l1', group: 'L1', hint: '匹配域名的正则表达式' },
  dotless:  { label: 'DOTLESS', cls: 't-l1', group: 'L1', hint: '无点主机名，如 localhost' },
  wildcard: { label: 'DOMAIN-WILDCARD', cls: 't-l1', group: 'L1', hint: '路由规则通配：* 任意字符（含点），? 单字符' },
  pattern:  { label: 'PATTERN', cls: 't-l1', group: 'L1', hint: 'mihomo 写法：+.example.com（含子域）/ .example.com（仅子域）/ *.example.com（单层）/ example.com（精确）' },
  cidr:     { label: 'IP-CIDR', cls: 't-l1', group: 'L1', hint: 'IP 段，如 10.0.0.0/8 或 2001:db8::/32' },
  geosite:  { label: 'GEOSITE', cls: 't-l2', group: 'L2', hint: 'geosite 代码，如 cn / category-ads' },
  geoip:    { label: 'GEOIP', cls: 't-l2', group: 'L2', hint: '国家/地区代码，如 CN' },
  'rule-set': { label: 'RULE-SET', cls: 't-l2', group: 'L2', hint: '规则集名称（rule-provider 的 name）' },
  process:  { label: 'PROCESS', cls: 't-l3', group: 'L3', hint: '进程名或进程路径' },
  port:     { label: 'PORT', cls: 't-l3', group: 'L3', hint: '端口或端口范围，如 443 / 8000-9000' },
  network:  { label: 'NETWORK', cls: 't-l3', group: 'L3', hint: 'tcp 或 udp' },
  logic:    { label: 'LOGIC', cls: 't-l3', group: 'L3', hint: 'AND / OR / NOT 逻辑规则（整行编辑）', readonly: true },
  rule:     { label: 'RULE', cls: 't-l4', group: 'L4', hint: '无法识别的规则行（原样保留）', readonly: true },
};

const TYPE_ALIASES = {
  domain:   'mihomo DOMAIN-SUFFIX · QX host-suffix · Surge / Shadowrocket DOMAIN-SUFFIX · v2rayN domain: · sing-box domain_suffix',
  full:     'mihomo DOMAIN · QX host · Surge / Shadowrocket DOMAIN · v2rayN full: · sing-box domain',
  keyword:  'mihomo DOMAIN-KEYWORD · QX host-keyword · Surge / Shadowrocket DOMAIN-KEYWORD · v2rayN keyword: · sing-box domain_keyword',
  regexp:   'mihomo DOMAIN-REGEX · QX host-regex · Surge / Shadowrocket DOMAIN-REGEX · v2rayN regexp: · sing-box domain_regex',
  dotless:  'v2rayN dotless:（geosite Plain 无点主机名）',
  wildcard: 'mihomo DOMAIN-WILDCARD（glob） · Surge / Shadowrocket DOMAIN-WILDCARD',
  pattern:  'mihomo 域名集写法：+.x / .x / *.x / x',
  cidr:     'mihomo IP-CIDR / IP-CIDR6 · QX ip-cidr / ip6-cidr · Surge / Shadowrocket IP-CIDR · sing-box ip_cidr',
  geosite:  'mihomo GEOSITE · v2rayN geosite.dat 里的分类',
  geoip:    'mihomo GEOIP · QX geoip · Surge / Shadowrocket GEOIP · v2rayN geoip.dat',
  'rule-set': 'mihomo RULE-SET · Surge RULE-SET',
  process:  'mihomo PROCESS-NAME / PROCESS-PATH · Surge / Shadowrocket PROCESS-NAME',
  port:     'mihomo DST-PORT / SRC-PORT / IN-PORT',
  network:  'mihomo NETWORK',
  logic:    'mihomo AND / OR / NOT',
  rule:     '任意客户端的未识别规则行',
};

const TYPE_GROUPS = [
  ['L1', '匹配原子 · mihomo / QX / Surge / v2rayN 通用'],
  ['L2', '引用 · mihomo / v2rayN / Surge'],
  ['L3', '环境与逻辑 · mihomo / QX / Surge'],
  ['L4', '原样保留'],
];

const TYPES_BY_KIND = {
  'geosite': ['domain', 'full', 'regexp', 'keyword', 'dotless', 'wildcard', 'pattern', 'cidr',
              'geosite', 'geoip', 'rule-set', 'process', 'port', 'network', 'logic', 'rule'],
  'geoip': ['cidr', 'geosite', 'geoip', 'rule-set', 'process', 'port', 'network', 'logic', 'rule'],
  'domain-set': ['pattern', 'domain', 'full', 'wildcard', 'cidr', 'geosite', 'geoip',
                 'rule-set', 'process', 'port', 'network', 'logic', 'rule'],
  'ipcidr-set': ['cidr', 'geosite', 'geoip', 'rule-set', 'process', 'port', 'network', 'logic', 'rule'],
  'rules': ['rule', 'domain', 'full', 'keyword', 'regexp', 'wildcard', 'cidr',
            'geosite', 'geoip', 'rule-set', 'process', 'port', 'network', 'logic'],
};

const FORMATS_BY_KIND = {
  'geosite': ['dat'],
  'geoip': ['dat'],
  'domain-set': ['mrs', 'txt', 'yaml'],
  'ipcidr-set': ['mrs', 'txt', 'yaml'],
  'rules': ['txt', 'list', 'yaml'],
};

const DEFAULT_TYPE = {
  'geosite': 'domain', 'geoip': 'cidr', 'domain-set': 'pattern',
  'ipcidr-set': 'cidr', 'rules': 'rule',
};

const LARGE_FILE = 30 * 1024 * 1024;

const S = {
  doc: null,
  cats: [],
  cat: 0,
  q: '',
  catQ: '',
  page: 0,
  pageSize: Number(localStorage.getItem('gv.pageSize.v2') || 100),
  total: 0,
  filtered: 0,
  items: [],
  selected: new Set(),
  selectAll: false,
  selectAllQuery: '',
  valueCache: new Map(),
  clients: [],
  scope: 'cat',
  scrollCooldown: false,
  catSel: new Set(),
  tabs: [],
  startTabs: [],
  startSeq: 0,
  activeView: null,
};

/* ------------------------------------------------------------------ helpers */

function t(key, fallback) {
  const table = window.RF_TEXT || {};
  return Object.prototype.hasOwnProperty.call(table, key) ? table[key] : (fallback || '');
}

function applyTypeTexts() {
  const extra = window.RF_TYPE || {};
  Object.keys(TYPE_META).forEach((key) => {
    if (extra.hint && extra.hint[key]) TYPE_META[key].hint = extra.hint[key];
    if (extra.alias && extra.alias[key]) TYPE_ALIASES[key] = extra.alias[key];
  });
  if (extra.groups) {
    TYPE_GROUPS.forEach((group) => {
      if (extra.groups[group[0]]) group[1] = extra.groups[group[0]];
    });
  }
  if (extra.kinds) {
    Object.keys(extra.kinds).forEach((key) => { KIND_LABEL[key] = extra.kinds[key]; });
  }
}

function applyTexts() {
  document.querySelectorAll('[data-t]').forEach((el) => {
    const value = t(el.dataset.t, el.textContent);
    if (value) el.textContent = value;
  });
  document.querySelectorAll('[data-t-title]').forEach((el) => {
    el.title = t(el.dataset.tTitle, el.title);
  });
  document.querySelectorAll('[data-t-ph]').forEach((el) => {
    el.placeholder = t(el.dataset.tPh, el.placeholder);
  });
}

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

function toast(title, detail = '', kind = 'ok', ttl = 4200) {
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.innerHTML = `<div class="tt">${esc(title)}</div>${detail ? `<div class="td">${esc(detail)}</div>` : ''}`;
  $('#toasts').appendChild(el);
  setTimeout(() => {
    el.style.transition = 'opacity .25s, transform .25s';
    el.style.opacity = '0';
    el.style.transform = 'translateX(14px)';
    setTimeout(() => el.remove(), 260);
  }, ttl);
}

function progress(on, value = null) {
  const bar = $('#bar');
  if (!on) {
    bar.style.width = '100%';
    bar.classList.remove('on');
    setTimeout(() => { bar.style.width = '0%'; }, 320);
    return;
  }
  bar.classList.add('on');
  bar.style.width = `${value ?? 25}%`;
}

function setStatus(text) { $('#statusState').textContent = text; }

async function api(path, options = {}) {
  const res = await fetch(path, options);
  const type = res.headers.get('Content-Type') || '';
  if (!type.includes('application/json')) {
    if (!res.ok) throw new Error(`请求失败 (${res.status})`);
    return res;
  }
  const data = await res.json();
  if (!res.ok || data.error) {
    const err = new Error(data.error || `请求失败 (${res.status})`);
    err.detail = data.detail || '';
    throw err;
  }
  return data;
}

async function postJSON(path, body) {
  return api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  });
}

function fail(err) {
  console.error(err);
  toast(err.message || '操作失败', err.detail || '', 'err');
  setStatus(t('E1', '就绪'));
  progress(false);
}

function debounce(fn, wait = 220) {
  let timer = 0;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

/* -------------------------------------------------------------------- modal */

let modalOnKey = null;

function closeModal() {
  $('#modalRoot').classList.remove('on');
  $('#modalRoot').innerHTML = '';
  if (modalOnKey) { document.removeEventListener('keydown', modalOnKey, true); modalOnKey = null; }
}

function openModal(html, { onMount, onEnter } = {}) {
  const root = $('#modalRoot');
  root.innerHTML = html;
  root.classList.add('on');
  const first = root.querySelector('input, textarea, select, button.primary');
  if (first) setTimeout(() => first.focus(), 30);

  modalOnKey = (event) => {
    if (event.key === 'Escape') { event.stopPropagation(); closeModal(); }
    else if (event.key === 'Enter' && onEnter && !(event.target instanceof HTMLTextAreaElement)) {
      event.stopPropagation();
      onEnter();
    }
  };
  document.addEventListener('keydown', modalOnKey, true);

  $$('[data-close]', root).forEach((btn) => btn.addEventListener('click', closeModal));
  root.addEventListener('mousedown', (event) => { if (event.target === root) closeModal(); });
  if (onMount) onMount(root);
  return root;
}

function confirmModal({ title, message, detail = '', okText = '确定', danger = false }) {
  return new Promise((resolve) => {
    let settled = false;
    const done = (value) => { if (!settled) { settled = true; closeModal(); resolve(value); } };
    openModal(`
      <div class="modal">
        <h3>${esc(title)}</h3>
        <div class="body">
          <div>${message}</div>
          ${detail ? `<div class="hint">${esc(detail)}</div>` : ''}
        </div>
        <div class="footer">
          <button class="btn ghost" data-close>取消</button>
          <button class="btn ${danger ? 'danger' : 'primary'}" id="mOk">${esc(okText)}</button>
        </div>
      </div>`, {
      onMount: (root) => {
        $('#mOk', root).addEventListener('click', () => done(true));
        root.addEventListener('mousedown', (e) => { if (e.target === root) done(false); });
        root.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => done(false)));
      },
      onEnter: () => done(true),
    });
    document.addEventListener('keydown', function esc2(event) {
      if (event.key === 'Escape') { document.removeEventListener('keydown', esc2, true); done(false); }
    }, true);
  });
}

/* --------------------------------------------------------------- doc loading */

function showEmpty() {
  $('#viewEmpty').hidden = false;
  $('#viewDoc').hidden = true;
  $('#fileInfo').hidden = true;
  $('#btnExport').disabled = true;
  $('#btnClose').disabled = true;
  $('#btnAddCat').disabled = true;
  $('#statusDoc').textContent = t('E2', '未打开文件');
  if ($('#statusSel')) $('#statusSel').textContent = '';
  if ($('#curCatName')) $('#curCatName').textContent = '—';
  if ($('#curCatStats')) $('#curCatStats').textContent = '';
  if ($('#pageInfo')) $('#pageInfo').textContent = '';
  if ($('#pageButtons')) $('#pageButtons').innerHTML = '';
  if ($('#ruleBody')) $('#ruleBody').innerHTML = '';
  if ($('#selBar')) $('#selBar').hidden = true;
  S.doc = null;
  S.cats = [];
  S.items = [];
  S.total = 0;
  S.selected.clear();
  S.selectAll = false;
  S.catSel.clear();
  renderCats();
}

function applyDoc(doc) {
  S.doc = doc;
  S.catSel.clear();
  if (!doc) { showEmpty(); return; }
  $('#viewEmpty').hidden = true;
  $('#viewDoc').hidden = false;
  $('#fileInfo').hidden = false;
  $('#fileName').textContent = doc.name;
  $('#fileKind').textContent = KIND_LABEL[doc.kind] || doc.kind;
  $('#fileFormat').textContent = FORMAT_LABEL[doc.format] || doc.format;
  $('#dirtyDot').hidden = !doc.dirty;
  $('#btnExport').disabled = false;
  $('#btnClose').disabled = false;
  $('#btnAddCat').disabled = false;
  $('#pageSize').value = String(S.pageSize);
  const stats = doc.stats || { categories: 0, entries: 0 };
  $('#statusDoc').textContent = `${doc.name} · ${stats.categories} 分类 · ${stats.entries} 条规则`;
  if (doc.warnings && doc.warnings.length) {
    doc.warnings.forEach((w) => toast('提示', w, 'warn'));
  }
}

async function refreshDoc() {
  const data = await api('/api/doc');
  applyDoc(data.doc);
  if (data.doc) {
    S.cat = Math.min(S.cat, Math.max(0, (data.doc.stats?.categories || 1) - 1));
    await loadCats();
    await loadEntries();
  } else {
    renderCats();
  }
}

async function loadCats() {
  if (!S.doc) return;
  const data = await api(`/api/categories?q=${encodeURIComponent(S.catQ)}`);
  S.cats = data.categories || [];
  renderCats();
}

async function loadEntries() {
  if (!S.doc) return;
  clearSelection();
  const offset = S.page * S.pageSize;
  if (S.scope === 'all') {
    const params = new URLSearchParams({
      q: S.q, offset: String(offset), limit: String(S.pageSize),
    });
    const data = await api(`/api/entries-all?${params}`);
    S.items = data.items || [];
    S.total = data.total || 0;
    renderEntries();
    return;
  }
  const params = new URLSearchParams({
    cat: String(S.cat),
    q: S.q,
    offset: String(offset),
    limit: String(S.pageSize),
  });
  S.valueCache.clear();
  S.valueCacheCategory = S.cat;
  const data = await api(`/api/entries?${params}`);
  S.items = data.items || [];
  S.items.forEach((it) => S.valueCache.set(it.index, it.value));
  S.total = data.total || 0;
  renderEntries();
}


async function openLookup() {
  if (!S.doc) { toast('请先打开文件', '', 'warn'); return; }
  openModal(`
    <div class="modal wide">
      <h3>${t('H10', '域名 / IP 反查')}</h3>
      <div class="body">
        <div class="field">
          <label>${t('H11', '输入域名或 IP')}</label>
          <input type="text" id="lookupValue" placeholder="${t('J1', '例如 www.google.com 或 8.8.8.8')}" spellcheck="false" autocomplete="off">
          <div class="hint">${t('J2', '查询当前文件里能直接判定的域名 / IP 原子规则；GEOSITE、GEOIP、IP-ASN、IP-SUFFIX、RULE-SET、MATCH、逻辑规则和需要 DNS / 来源 IP 的规则不参与查询')}</div>
        </div>
        <div class="field">
          <label>${t('J17', '查询范围')}</label>
          <div class="seg" id="lookupScope">
            <button data-scope="all" class="on">${t('J18', '全部分类')}</button>
            <button data-scope="cat">${t('J19', '当前分类')}</button>
          </div>
        </div>
        <div class="field">
          <label>${t('J20', '匹配方式')}</label>
          <div class="seg" id="lookupMode">
            <button data-mode="match" class="on">${t('J21', '命中匹配')}</button>
            <button data-mode="contains">${t('J22', '包含匹配')}</button>
          </div>
          <div class="hint">${t('J24', '命中匹配 = 这条域名 / IP 原子规则确实命中查询值；来源 IP、依赖 DNS 或引用其他规则集的规则需在客户端判断。包含匹配 = 规则值里含有这段文字')}</div>
        </div>
        <div id="lookupResult" class="lookup-result"><div class="hint">${t('H12', '输入后按回车开始查询')}</div></div>
      </div>
      <div class="footer">
        <button class="btn ghost" data-close>${t('H14', '关闭')}</button>
        <button class="btn primary" id="lookupGo">${t('H13', '查询')}</button>
      </div>
    </div>`, {
    onMount: (root) => {
      const input = $('#lookupValue', root);
      input.focus();
      const result = $('#lookupResult', root);

      let scopeCat = false;
      let lookupMode = 'match';
      $$('#lookupScope button', root).forEach((btn) => btn.addEventListener('click', () => {
        scopeCat = btn.dataset.scope === 'cat';
        $$('#lookupScope button', root).forEach((b) => b.classList.toggle('on', b === btn));
      }));
      $$('#lookupMode button', root).forEach((btn) => btn.addEventListener('click', () => {
        lookupMode = btn.dataset.mode;
        $$('#lookupMode button', root).forEach((b) => b.classList.toggle('on', b === btn));
      }));

      const run = async () => {
        const value = input.value.trim();
        if (!value) { toast('请输入域名或 IP', '', 'warn'); return; }
        result.innerHTML = `<div class="hint">${t('J3', '查询中…')}</div>`;
        try {
          const query = `${scopeCat ? `&cat=${S.cat}` : ''}&mode=${lookupMode}`;
          const data = await api(`/api/lookup?value=${encodeURIComponent(value)}${query}`);
          if (!data.total) {
            const hint = lookupMode === 'match'
              ? t('J23', '没有原子规则会命中它，可切换「包含匹配」查找相关规则')
              : t('J25', '没有任何规则的值包含这段文字');
            result.innerHTML = `<div class="hint">${t('J4', '没有结果：{value}（{kind}）').replace('{value}', `<b>${esc(value)}</b>`).replace('{kind}', data.isIp ? 'IP' : '域名')}<br>${hint}</div>`;
            return;
          }
          const cats = data.categories.map((c) => `${esc(c.name)} × ${c.count}`).join('，');
          const rows = data.matches.map((m) => `
            <div class="lk-row">
              <span class="lk-cat" title="${esc(m.catName)}">${esc(m.catName)}</span>
              ${typeChip(m.type)}
              <span class="lk-val">${esc(m.value)}</span>
              <button class="btn sm ghost" data-jump="${m.cat}:${m.index}">${t('J7', '定位')}</button>
            </div>`).join('');
          result.innerHTML = `
            <div class="lk-summary">${t('J5', '共 {n} 条命中（{kind}）').replace('{n}', `<b>${data.total}</b>`).replace('{kind}', data.isIp ? 'IP' : '域名')}${data.truncated ? '，仅显示前 ' + data.matches.length + ' 条' : ''}</div>
            <div class="hint">${t('J6', '分类：{cats}').replace('{cats}', cats)}</div>
            <div class="lk-list">${rows}</div>`;
          $$('[data-jump]', result).forEach((btn) => btn.addEventListener('click', () => {
            const [cat, index] = btn.dataset.jump.split(':').map(Number);
            jumpToEntry(cat, index);
          }));
        } catch (err) {
          result.innerHTML = `<div class="hint">${t('J8', '查询失败：{message}').replace('{message}', esc(err.message))}</div>`;
        }
      };

      $('#lookupGo', root).addEventListener('click', run);
      input.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') { event.preventDefault(); run(); }
      });
    },
  });
}

async function jumpToEntry(catIndex, entryIndex) {
  closeModal();
  S.scope = 'cat';
  S.cat = catIndex;
  S.q = '';
  S.page = Math.floor(entryIndex / S.pageSize);
  $('#ruleSearch').value = '';
  await loadEntries();
  await loadCats();
  const row = document.querySelector(`#ruleBody tr[data-index="${entryIndex}"]`);
  if (row) {
    row.classList.add('flash');
    row.scrollIntoView({ block: 'center' });
    setTimeout(() => row.classList.remove('flash'), 1800);
  }
}

/* ------------------------------------------------------------------ renders */

function renderCats() {
  const list = $('#catList');
  $('#catCount').textContent = S.cats.length || 0;
  if (!S.doc) { list.innerHTML = `<div class="empty-state">${t('C4', '未打开文件')}</div>`; return; }
  if (!S.cats.length) {
    list.innerHTML = `<div class="empty-state">${S.catQ ? t('J9', '没有匹配的分类') : t('J10', '还没有分类')}</div>`;
    return;
  }
  const allRow = `
    <div class="cat allcats ${S.scope === 'all' ? 'active' : ''}" data-all="1">
      <span class="nm">${t('D17', '全部分类')}</span>
      <span class="ct">${S.doc.stats ? S.doc.stats.entries : ''}</span>
    </div>`;
  list.innerHTML = allRow + S.cats.map((cat) => `
    <div class="cat ${S.scope === 'cat' && cat.index === S.cat ? 'active' : ''} ${S.catSel.has(cat.index) ? 'picked' : ''}" data-cat="${cat.index}">
      <input type="checkbox" class="catsel" data-catsel="${cat.index}" ${S.catSel.has(cat.index) ? 'checked' : ''} title="${t('C5', '选择这个分类（用于打包导出）')}">
      <span class="nm" data-name="${cat.index}">${esc(cat.name)}</span>
      <span class="ct">${cat.matched !== cat.count ? `${cat.matched}/${cat.count}` : cat.count}</span>
      <span class="acts">
        <button data-rename="${cat.index}" title="${t('J11', '重命名')}">✏️</button>
        <button data-delcat="${cat.index}" title="${t('J12', '删除分类')}">🗑</button>
      </span>
    </div>`).join('');

  $$('[data-catsel]', list).forEach((box) => {
    box.addEventListener('click', (event) => event.stopPropagation());
    box.addEventListener('change', () => {
      const index = Number(box.dataset.catsel);
      if (box.checked) S.catSel.add(index);
      else S.catSel.delete(index);
      box.closest('.cat').classList.toggle('picked', box.checked);
      updateCatBulk();
    });
  });
  updateCatBulk();

  $$('.cat', list).forEach((el) => {
    el.addEventListener('click', async (event) => {
      if (event.target.closest('button')) return;
      if (el.dataset.all) {
        if (S.scope === 'all') return;
        S.scope = 'all';
        S.page = 0;
        await loadEntries();
        renderCats();
        return;
      }
      const index = Number(el.dataset.cat);
      S.scope = 'cat';
      if (index === S.cat && S.scope === 'cat') { renderCats(); return; }
      S.cat = index;
      S.page = 0;
      await loadEntries();
      renderCats();
    });
    el.addEventListener('dblclick', (event) => {
      if (event.target.closest('input,button')) return;
      startRename(Number(el.dataset.cat));
    });
  });
  $$('[data-rename]', list).forEach((btn) => btn.addEventListener('click', (e) => {
    e.stopPropagation(); startRename(Number(btn.dataset.rename));
  }));
  $$('[data-delcat]', list).forEach((btn) => btn.addEventListener('click', async (e) => {
    e.stopPropagation();
    const index = Number(btn.dataset.delcat);
    const cat = S.cats.find((c) => c.index === index);
    if (!cat) return;
    const ok = await confirmModal({
      title: '删除分类',
      message: `确定删除分类 <b>${esc(cat.name)}</b> 及其 ${cat.count} 条规则吗？`,
      detail: '该操作在导出覆盖原文件前不会影响磁盘上的文件。',
      okText: '删除', danger: true,
    });
    if (!ok) return;
    try {
      await postJSON('/api/delete-category', { cat: index });
      toast('分类已删除', cat.name);
      S.cat = 0; S.page = 0;
      await refreshDoc();
    } catch (err) { fail(err); }
  }));
}

function startRename(index) {
  const el = $(`.cat .nm[data-name="${index}"]`);
  if (!el) return;
  const old = el.textContent;
  const input = document.createElement('input');
  input.value = old;
  el.replaceWith(input);
  input.focus();
  input.select();
  let done = false;
  const commit = async () => {
    if (done) return;
    done = true;
    const value = input.value.trim();
    if (!value || value === old) { renderCats(); return; }
    try {
      await postJSON('/api/rename-category', { cat: index, name: value });
      toast('分类已重命名', `${old} → ${value}`);
      await refreshDoc();
    } catch (err) { fail(err); renderCats(); }
  };
  input.addEventListener('blur', commit);
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') { event.preventDefault(); commit(); }
    if (event.key === 'Escape') { done = true; renderCats(); }
  });
}

function typeChip(type) {
  const meta = TYPE_META[type] || { label: (type || '?').toUpperCase(), cls: 't-l4' };
  return `<span class="chip-type ${meta.cls}" title="${esc(meta.hint || '')}">${esc(meta.label)}</span>`;
}

function renderEntries() {
  const body = $('#ruleBody');
  const empty = $('#rulesEmpty');
  const isAll = S.scope === 'all';
  const cat = S.cats.find((c) => c.index === S.cat);
  const catName = isAll ? t('D17', '全部分类') : (cat ? cat.name : '—');
  $('#curCatName').textContent = catName;
  $('#curCatStats').textContent = S.doc
    ? (isAll ? `${S.total} 条` : `${S.total}${S.q ? ` / ${cat ? cat.count : S.total}` : ''} 条`)
    : '';
  const table = $('#ruleTable');
  if (table) table.classList.toggle('no-catcol', !isAll);

  if (!S.items.length) {
    body.innerHTML = '';
    empty.hidden = false;
    empty.innerHTML = S.q
      ? t('J13', '没有匹配“{q}”的规则').replace('{q}', `<b>${esc(S.q)}</b>`)
      : t('J14', '该分类还没有规则，点击「新增规则」或按 Ctrl+V 批量粘贴');
  } else {
    empty.hidden = true;
    body.innerHTML = S.items.map((item) => {
      const meta = TYPE_META[item.type] || {};
      const chips = (item.attrs || []).map((x) => `<span class="attr">@${esc(x)}</span>`);
      if (item.policy) chips.push(`<span class="attr policy">${esc(item.policy)}</span>`);
      (item.options || []).forEach((x) => chips.push(`<span class="attr option">${esc(x)}</span>`));
      const attrs = chips.join('');
      const isSel = S.selectAll || S.selected.has(item.index);
      const checked = isSel ? 'checked' : '';
      const rowClass = isSel ? ' class="selected"' : '';
      if (isAll) {
        return `<tr data-index="${item.index}">
          <td class="sel"><input type="checkbox" disabled></td>
          <td class="idx">${item.index}</td>
          <td class="typ">${typeChip(item.type)}</td>
          <td class="val">${esc(item.value)}</td>
          <td class="catcell"><button class="catlink" data-catjump="${item.cat}:${item.index}">${esc(item.catName)}</button></td>
          <td class="att">${attrs}</td>
          <td class="ops"></td>
        </tr>`;
      }
      return `<tr data-index="${item.index}"${rowClass}>
        <td class="sel"><input type="checkbox" data-sel="${item.index}" ${checked}></td>
        <td class="idx">${item.index}</td>
        <td class="typ">${typeChip(item.type)}</td>
        <td class="val" data-edit="${item.index}" title="双击编辑">${esc(item.value)}</td>
        <td class="catcell"></td>
        <td class="att">${attrs}</td>
        <td class="ops">
          <button class="rowbtn" data-editbtn="${item.index}" title="编辑"><svg width="13" height="13"><use href="#i-edit"/></svg></button>
          <button class="rowbtn del" data-del="${item.index}" title="删除"><svg width="13" height="13"><use href="#i-trash"/></svg></button>
        </td>
      </tr>`;
    }).join('');

    $$('#ruleBody [data-catjump]').forEach((btn) => btn.addEventListener('click', () => {
      const [catIndex, entryIndex] = btn.dataset.catjump.split(':').map(Number);
      jumpToEntry(catIndex, entryIndex);
    }));
    $$('#ruleBody td.val').forEach((td) => {
      td.addEventListener('click', () => startInlineEdit(Number(td.dataset.edit)));
    });
    $$('#ruleBody [data-editbtn]').forEach((btn) => btn.addEventListener('click', () => {
      const index = Number(btn.dataset.editbtn);
      const item = S.items.find((it) => it.index === index);
      openRuleEditor(index, item);
    }));
    $$('#ruleBody [data-sel]').forEach((box) => box.addEventListener('change', () => {
      const index = Number(box.dataset.sel);
      if (S.selectAll) {
        // turning "select all" into an explicit selection of the visible page
        S.selectAll = false;
        S.selectAllQuery = '';
        S.selected.clear();
        S.items.forEach((item) => {
          if (item.index !== index) S.selected.add(item.index);
        });
        renderEntries();
        return;
      }
      if (box.checked) S.selected.add(index); else S.selected.delete(index);
      const row = box.closest('tr');
      if (row) row.classList.toggle('selected', box.checked);
      updateSelectionBar();
    }));
    $$('#ruleBody [data-del]').forEach((btn) => btn.addEventListener('click', async () => {
      const index = Number(btn.dataset.del);
      const item = S.items.find((it) => it.index === index);
      try {
        await postJSON('/api/entry-delete', { cat: S.cat, indices: [index] });
        toast('已删除', item ? item.value : '');
        await refreshAfterMutation();
      } catch (err) { fail(err); }
    }));
  }
  renderPager();
  syncSelectAll();
  updateSelectionBar();
  $('#statusSel').textContent = S.doc
    ? (isAll ? t('D18', '全部分类（只读）') : `第 ${S.cat + 1}/${Math.max(1, S.cats.length)} 分类`)
    : '';
}

function selectedValues() {
  const total = S.total || 0;
  const values = [];
  // selection is index based and may span pages, so resolve from the model cache
  // when the entry is not on the current page
  for (const index of S.selected) {
    const hit = S.items.find((it) => it.index === index);
    if (hit) values.push(hit.value);
    else if (S.valueCache.has(index)) values.push(S.valueCache.get(index));
  }
  return values.filter(Boolean);
}

function selectionCount() {
  return S.selectAll ? (S.total || 0) : S.selected.size;
}

function updateSelectionBar() {
  const bar = $('#selBar');
  const count = selectionCount();
  if (bar) {
    bar.hidden = count === 0;
    $('#selInfo').textContent = S.selectAll
      ? (S.selectAllQuery
          ? t('D15', '已全选 {n} 条（筛选：{q}）').replace('{n}', count).replace('{q}', S.selectAllQuery)
          : t('D14', '已全选 {n} 条').replace('{n}', count))
      : t('D13', '已选 {n} 条').replace('{n}', count);
  }
}

function clearSelection() {
  S.selected.clear();
  S.selectAll = false;
  S.selectAllQuery = '';
}

function syncSelectAll() {
  const all = $('#selAll');
  if (!all) return;
  const pageIndices = S.items.map((it) => it.index);
  const checked = pageIndices.filter((index) => S.selected.has(index)).length;
  if (S.selectAll) {
    all.checked = true;
    all.indeterminate = false;
    all.title = '全部规则已选中，点击取消';
    return;
  }
  all.checked = pageIndices.length > 0 && checked === pageIndices.length;
  all.indeterminate = checked > 0 && checked < pageIndices.length;
  all.title = pageIndices.length ? `全选（本分类共 ${S.total} 条）` : '全选';
}

async function deleteSelected() {
  const count = selectionCount();
  if (!count) return;
  const scope = S.selectAll
    ? `全部 <b>${count}</b> 条${S.selectAllQuery ? `（筛选：${S.selectAllQuery}）` : ''}`
    : `选中的 <b>${count}</b> 条`;
  const ok = await confirmModal({
    title: '删除规则',
    message: `确定删除${scope}规则吗？`,
    detail: S.selectAll ? '这会清空当前分类（或所有匹配筛选的规则）。' : '',
    okText: '删除', danger: true,
  });
  if (!ok) return;
  try {
    const payload = S.selectAll
      ? { cat: S.cat, all: true, q: S.selectAllQuery }
      : { cat: S.cat, indices: Array.from(S.selected) };
    const data = await postJSON('/api/entry-delete', payload);
    const removed = (data.result || {}).removed || count;
    clearSelection();
    toast(t('I3', '已删除'), `${removed} 条`);
    await refreshAfterMutation();
  } catch (err) { fail(err); }
}

async function copySelected(mode = 'values') {
  const payload = { mode };
  if (S.selectAll) {
    payload.cat = S.cat;
    payload.all = true;
    payload.q = S.selectAllQuery || '';
  } else {
    const indices = Array.from(S.selected);
    if (!indices.length) { toast(t('I10', '没有可复制的内容'), '', 'warn'); return; }
    payload.cat = S.cat;
    payload.indices = indices;
  }

  let result;
  try {
    setStatus(t('E9', '解析中…'));
    const data = await postJSON('/api/copy', payload);
    result = data.result || {};
  } catch (err) { fail(err); return; }
  finally { setStatus(''); }

  const text = result.text || '';
  if (!text) { toast(t('I10', '没有可复制的内容'), '', 'warn'); return; }
  const label = result.mode === 'rules' ? '条规则行' : '条域名/IP';
  const truncated = result.truncated
    ? `（共 ${result.total} 条，只复制前 ${result.count} 条）`
    : '';

  try {
    await navigator.clipboard.writeText(text);
    toast('已复制', `${result.count} ${label}到剪贴板${truncated}`);
  } catch (err) {
    // clipboard API can be unavailable in some webviews: fall back to a textarea
    try {
      const area = document.createElement('textarea');
      area.value = text;
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      document.execCommand('copy');
      area.remove();
      toast('已复制', `${result.count} ${label}到剪贴板${truncated}`);
    } catch (err2) { toast(t('I11', '复制失败'), String(err2), 'err'); }
  }
}

function bindAutoNextPage() {
  const wrap = $('.tablewrap');
  if (!wrap) return;
  wrap.addEventListener('scroll', async () => {
    if (S.scrollCooldown) return;
    const nearBottom = wrap.scrollTop + wrap.clientHeight >= wrap.scrollHeight - 24;
    if (!nearBottom) return;
    const totalPages = Math.max(1, Math.ceil(S.total / S.pageSize));
    if (S.page >= totalPages - 1) return;
    S.scrollCooldown = true;
    S.page += 1;
    try {
      await loadEntries();
      wrap.scrollTo({ top: 0 });
    } finally {
      setTimeout(() => { S.scrollCooldown = false; }, 350);
    }
  });
}

function renderPager() {
  const totalPages = Math.max(1, Math.ceil(S.total / S.pageSize));
  const page = Math.min(S.page, totalPages - 1);
  $('#pageInfo').textContent = S.total
    ? `${page * S.pageSize + 1}–${Math.min(S.total, (page + 1) * S.pageSize)} / 共 ${S.total} 条`
    : '0 条';

  const buttons = [];
  const push = (label, target, opts = {}) => {
    buttons.push(`<button class="pagebtn ${opts.active ? 'active' : ''}" ${opts.disabled ? 'disabled' : ''} data-page="${target}">${label}</button>`);
  };
  push('<svg width="13" height="13" style="vertical-align:-2px"><use href="#i-left"/></svg>', page - 1, { disabled: page === 0 });

  const windowSize = 7;
  let start = Math.max(0, page - 3);
  let end = Math.min(totalPages - 1, start + windowSize - 1);
  start = Math.max(0, end - windowSize + 1);
  if (start > 0) { push('1', 0, { active: page === 0 }); if (start > 1) push('…', -1, { disabled: true }); }
  for (let i = start; i <= end; i += 1) push(String(i + 1), i, { active: i === page });
  if (end < totalPages - 1) {
    if (end < totalPages - 2) push('…', -1, { disabled: true });
    push(String(totalPages), totalPages - 1, { active: page === totalPages - 1 });
  }
  push('<svg width="13" height="13" style="vertical-align:-2px"><use href="#i-right"/></svg>', page + 1, { disabled: page >= totalPages - 1 });

  const wrap = $('#pageButtons');
  wrap.innerHTML = buttons.join('');
  $$('.pagebtn', wrap).forEach((btn) => btn.addEventListener('click', async () => {
    const target = Number(btn.dataset.page);
    if (target < 0) return;
    S.page = target;
    await loadEntries();
    $('.tablewrap')?.scrollTo({ top: 0 });
  }));
}

/* ------------------------------------------------------------ inline editing */

function startInlineEdit(index) {
  const td = $(`#ruleBody td.val[data-edit="${index}"]`);
  const item = S.items.find((it) => it.index === index);
  if (!td || !item) return;
  const old = item.value;
  const input = document.createElement('input');
  input.className = 'inline-edit';
  input.value = old;
  td.textContent = '';
  td.appendChild(input);
  input.focus();
  input.select();

  let done = false;
  const finish = async (commit) => {
    if (done) return;
    done = true;
    const value = input.value;
    if (!commit || value === old || !value.trim()) { renderEntries(); return; }
    try {
      setStatus(t('F12', '保存中…'));
      await postJSON('/api/entry', {
        cat: S.cat, index,
        entry: { type: item.type, value, attrs: item.attrs || [] },
      });
      setStatus(t('E1', '就绪'));
      toast('已保存', value);
      await refreshAfterMutation();
    } catch (err) { fail(err); renderEntries(); }
  };
  input.addEventListener('blur', () => finish(true));
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') { event.preventDefault(); finish(true); }
    if (event.key === 'Escape') { done = true; renderEntries(); }
  });
}

async function refreshAfterMutation() {
  if (!S.doc) return;
  const docData = await api('/api/doc');
  applyDoc(docData.doc);
  await loadCats();
  await loadEntries();
}

/* ------------------------------------------------------------------- modals */

function typeOptions(current) {
  const keys = Object.keys(TYPE_META);
  return TYPE_GROUPS.map(([group, title]) => {
    const items = keys.filter((key) => (TYPE_META[key].group || 'L1') === group);
    if (!items.length) return '';
    return `<optgroup label="${group} · ${title}">`
      + items.map((key) => `<option value="${key}" ${key === current ? 'selected' : ''}>${esc(TYPE_META[key].label)}</option>`).join('')
      + '</optgroup>';
  }).join('');
}

function openRuleEditor(index, item) {
  const kind = S.doc.kind;
  const current = item || { type: DEFAULT_TYPE[kind] || 'domain', value: '', attrs: [] };
  const isNew = !item;
  const attrsValue = (current.attrs || []).join(' ');
  const meta = TYPE_META[current.type] || {};
  const readonly = Boolean(meta.readonly);
  const allowAttrs = ['dat', 'txt'].includes(String(S.doc.format || '').toLowerCase());

  openModal(`
    <div class="modal">
      <h3>${isNew ? t('F1', '新增规则') : t('F2', '编辑规则')}</h3>
      <div class="body">
        <div class="field">
          <label>${t('F3', '类型')}</label>
          <select id="typeSel">${typeOptions(current.type)}</select>
          <div class="hint" id="typeHint">${esc(meta.param || meta.hint || '')}</div>
          <div class="hint aliases" id="typeAliases">${esc((TYPE_ALIASES[current.type] || ''))}</div>
        </div>
        <div class="field">
          <label id="valueLabel">${t('F4', '规则内容')}</label>
          <input type="text" id="ruleValue" value="${esc(current.value || '')}" spellcheck="false" autocomplete="off" placeholder="${esc(valuePlaceholder(current.type))}" ${readonly ? 'readonly' : ''}>
        </div>
        <div class="field" id="attrsField" ${(kind === 'geosite' || kind === 'domain-set') && !readonly && allowAttrs ? '' : 'hidden'}>
          <label>${t('F6', 'geosite 属性（可选，空格分隔）')}</label>
          <input type="text" id="ruleAttrs" value="${esc(attrsValue)}" spellcheck="false" placeholder="ads cn">
        </div>
      </div>
      <div class="footer">
        <button class="btn ghost" data-close>${t('F7', '取消')}</button>
        <button class="btn primary" id="ruleSave">${isNew ? t('F8', '新增') : t('F9', '保存')}</button>
      </div>
    </div>`, {
    onMount: (root) => {
      let type = current.type;
      const select = $('#typeSel', root);
      const sync = () => {
        const info = TYPE_META[type] || {};
        $('#typeHint', root).textContent = info.param || info.hint || '';
        const aliasBox = $('#typeAliases', root);
        if (aliasBox) aliasBox.textContent = TYPE_ALIASES[type] || '';
        const valueInput = $('#ruleValue', root);
        valueInput.placeholder = valuePlaceholder(type);
        const ro = Boolean(info.readonly);
        valueInput.readOnly = ro;
        $('#attrsField', root).hidden = ro || !allowAttrs || !(kind === 'geosite' || kind === 'domain-set');
        $('#valueLabel', root).textContent = ro ? t('F10', '整行内容（原样保留）') : t('F4', '规则内容');
      };
      select.addEventListener('change', () => { type = select.value; sync(); });
      sync();

      const save = async () => {
        const value = $('#ruleValue', root).value.trim();
        if (!value) { toast(t('F11', '规则内容不能为空'), '', 'warn'); return; }
        const entry = { type, value };
        const attrsEl = $('#ruleAttrs', root);
        if (attrsEl && !attrsEl.closest('.field').hidden) {
          const attrs = attrsEl.value.split(/[\s,]+/).filter(Boolean);
          if (attrs.length) entry.attrs = attrs;
        }
        try {
          setStatus(t('F12', '保存中…'));
          if (isNew) {
            const res = await postJSON('/api/entry-add', { cat: S.cat, entry });
            toast(t('F13', '规则已新增'), value);
            S.page = Math.floor(res.result.index / S.pageSize);
          } else {
            await postJSON('/api/entry', { cat: S.cat, index, entry });
            toast(t('F14', '规则已保存'), value);
          }
          closeModal();
          setStatus(t('E1', '就绪'));
          await refreshAfterMutation();
        } catch (err) { fail(err); }
      };
      $('#ruleSave', root).addEventListener('click', save);
      root.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); save(); }
      });
    },
  });
}

function valuePlaceholder(type) {
  switch (type) {
    case 'cidr': return '10.0.0.0/8 或 1.2.3.4';
    case 'regexp': return '^ads?\\..*\\.com$';
    case 'keyword': return 'doubleclick';
    case 'rule': return 'MATCH,DIRECT';
    case 'logic': return 'AND,((DOMAIN,example.com),(NETWORK,UDP))';
    case 'pattern': return '+.example.com';
    case 'wildcard': return '*.example.com';
    case 'dotless': return 'localhost';
    case 'geosite': return 'cn';
    case 'geoip': return 'CN';
    case 'rule-set': return 'adblock';
    case 'process': return 'Telegram.exe';
    case 'port': return '443 或 8000-9000';
    case 'network': return 'tcp';
    default: return 'example.com';
  }
}

async function loadDemo() {
  try {
    progress(true, 40);
    setStatus(t('E5', '加载示例…'));
    const data = await postJSON('/api/demo', {});
    progress(false);
    S.cat = 0; S.page = 0; S.q = ''; S.catQ = '';
    $('#ruleSearch').value = '';
    $('#catSearch').value = '';
    applyDoc(data.doc);
    await loadCats();
    await loadEntries();
    toast(t('I5', '示例已载入'), '可以随便改，不会写回任何文件');
    setStatus(t('E1', '就绪'));
  } catch (err) { fail(err); }
}

function openNewFile(defaultKind, defaultFormat) {
  let kind = defaultKind || 'geosite';
  let format = defaultFormat || 'dat';
  openModal(`
    <div class="modal">
      <h3>${t('H1', '创建规则文件')}</h3>
      <div class="body">
        <div class="field">
          <label>${t('H2', '文件类型')}</label>
          <div class="seg" id="kindSeg">
            <button data-kind="geosite" class="on">geosite</button>
            <button data-kind="geoip">geoip</button>
            <button data-kind="domain-set">域名集</button>
            <button data-kind="ipcidr-set">IP 集</button>
            <button data-kind="rules">规则集</button>
          </div>
        </div>
        <div class="field">
          <label>${t('H3', '保存格式')}</label>
          <div class="seg" id="fmtSeg"></div>
          <div class="hint" id="fmtHint"></div>
        </div>
        <div class="field">
          <label>${t('H4', '文件名')}</label>
          <input type="text" id="newName" value="untitled" spellcheck="false">
        </div>
      </div>
      <div class="footer">
        <button class="btn ghost" data-close>取消</button>
        <button class="btn primary" id="newCreate">${t('H5', '创建')}</button>
      </div>
    </div>`, {
    onMount: (root) => {
      const fmtHint = {
        dat: 'V2Ray/Xray 的 protobuf 二进制格式',
        mrs: 'Mihomo 规则集，zstd 压缩的域名/IP 集合',
        txt: '纯文本规则列表，便于阅读与 diff',
        list: 'Clash 规则行列表（.list），QuantumultX / Surge / Clash 通用',
        yaml: 'Clash/Mihomo rule-provider 的 payload 列表',
      };
      $$('#kindSeg button', root).forEach((btn) => {
        btn.classList.toggle('on', btn.dataset.kind === kind);
      });
      const fmtSeg = $('#fmtSeg', root);
      const syncFormats = () => {
        const formats = FORMATS_BY_KIND[kind];
        if (!formats.includes(format)) format = formats[0];
        fmtSeg.innerHTML = formats.map((f) => `<button data-fmt="${f}" class="${f === format ? 'on' : ''}">${FORMAT_LABEL[f] || f}</button>`).join('');
        $$('#fmtSeg button', root).forEach((btn) => btn.addEventListener('click', () => {
          format = btn.dataset.fmt;
          $$('#fmtSeg button', root).forEach((b) => b.classList.toggle('on', b === btn));
          $('#fmtHint', root).textContent = fmtHint[format] || '';
        }));
        $('#fmtHint', root).textContent = fmtHint[format] || '';
      };
      $$('#kindSeg button', root).forEach((btn) => btn.addEventListener('click', () => {
        kind = btn.dataset.kind;
        $$('#kindSeg button', root).forEach((b) => b.classList.toggle('on', b === btn));
        syncFormats();
      }));
      syncFormats();
      $('#newCreate', root).addEventListener('click', async () => {
        const name = ($('#newName', root).value || 'untitled').trim() || 'untitled';
        try {
          setStatus(t('E6', '创建中…'));
          const data = await postJSON('/api/new', { kind, format, name });
          if (S.activeView && S.activeView.startsWith('start:')) {
            S.activeViewWasStart = S.activeView;
          }
          closeModal();
          await applyDocState(data);
          toast(t('I4', '文件已创建'), `${data.doc.name}`);
          setStatus(t('E1', '就绪'));
        } catch (err) { fail(err); }
      });
    },
  });
}

function openUrlImport() {
  openModal(`
    <div class="modal">
      <h3>从 URL 加载</h3>
      <div class="body">
        <div class="field">
          <label>文件链接</label>
          <input type="url" id="urlValue" placeholder="https://example.com/geosite.dat" spellcheck="false">
          <div class="hint">支持 .dat / .mrs / .txt / .yaml，服务端下载后立即校验格式。</div>
        </div>
      </div>
      <div class="footer">
        <button class="btn ghost" data-close>取消</button>
        <button class="btn primary" id="urlGo">下载并打开</button>
      </div>
    </div>`, {
    onMount: (root) => {
      const go = async () => {
        const url = ($('#urlValue', root).value || '').trim();
        if (!url) { toast('请输入链接', '', 'warn'); return; }
        try {
          progress(true, 30);
          setStatus(t('E7', '下载中…'));
          const data = await postJSON('/api/open-url', { url });
          if (S.activeView && S.activeView.startsWith('start:')) {
            S.activeViewWasStart = S.activeView;
          }
          progress(false);
          closeModal();
          await applyDocState(data);
          toast('已加载', data.doc.name);
          setStatus(t('E1', '就绪'));
        } catch (err) { fail(err); }
      };
      $('#urlGo', root).addEventListener('click', go);
      root.addEventListener('keydown', (event) => { if (event.key === 'Enter') go(); });
    },
  });
}

function renderTabs() {
  const bar = $('#tabBar');
  const list = $('#tabs');
  if (!bar || !list) return;
  const total = S.tabs.length + S.startTabs.length;
  bar.classList.toggle('collapsed', !total);
  const docTabs = S.tabs.map((tab) => `
    <div class="tab ${S.activeView === 'doc:' + tab.id ? 'active' : ''}" data-tab="${esc(tab.id)}" title="${esc(tab.name)} · ${tab.entries} 条">
      <span class="tdot ${tab.dirty ? 'on' : ''}"></span>
      <span class="tname">${esc(tab.name)}</span>
      <button class="tclose" data-tabclose="${esc(tab.id)}" title="关闭这个文件">✕</button>
    </div>`).join('');
  const startTabs = S.startTabs.map((tab) => `
    <div class="tab start ${S.activeView === 'start:' + tab.id ? 'active' : ''}" data-start="${esc(tab.id)}" title="${t('C7', '新标签页')}">
      <span class="tdot"></span>
      <span class="tname">${t('C7', '新标签页')}</span>
      <button class="tclose" data-startclose="${esc(tab.id)}" title="关闭这个标签页">✕</button>
    </div>`).join('');
  list.innerHTML = docTabs + startTabs;

  $$('[data-tab]', list).forEach((el) => el.addEventListener('click', (event) => {
    if (event.target.closest('[data-tabclose]')) return;
    if (S.activeView === 'doc:' + el.dataset.tab) return;
    activateTab(el.dataset.tab);
  }));
  $$('[data-start]', list).forEach((el) => el.addEventListener('click', (event) => {
    if (event.target.closest('[data-startclose]')) return;
    if (S.activeView === 'start:' + el.dataset.start) return;
    activateStartTab(el.dataset.start);
  }));
  $$('[data-tabclose]', list).forEach((btn) => btn.addEventListener('click', (event) => {
    event.stopPropagation();
    closeTab(btn.dataset.tabclose);
  }));
  $$('[data-startclose]', list).forEach((btn) => btn.addEventListener('click', (event) => {
    event.stopPropagation();
    closeStartTab(btn.dataset.startclose);
  }));
}

function addStartTab() {
  S.startSeq += 1;
  const id = 's' + S.startSeq;
  S.startTabs.push({ id });
  activateStartTab(id);
}

function activateStartTab(id) {
  if (!S.startTabs.some((tab) => tab.id === id)) return;
  S.activeView = 'start:' + id;
  showEmpty();
  renderTabs();
  setStatus(t('E1', '就绪'));
}

async function closeStartTab(id) {
  const index = S.startTabs.findIndex((tab) => tab.id === id);
  if (index < 0) return;
  const wasActive = S.activeView === 'start:' + id;
  S.startTabs.splice(index, 1);
  if (!wasActive) { renderTabs(); return; }
  S.activeView = null;
  if (S.tabs.length) {
    const docId = S.tabs[S.tabs.length - 1].id;
    await activateTab(docId);
    return;
  }
  if (S.startTabs.length) {
    activateStartTab(S.startTabs[S.startTabs.length - 1].id);
    return;
  }
  showEmpty();
  renderTabs();
}

async function applyDocState(data) {
  S.tabs = data.tabs || [];
  if (data.id) {
    S.activeView = 'doc:' + data.id;
    // a document opened from a start page takes that tab's place
    if (S.activeViewWasStart) {
      S.startTabs = S.startTabs.filter((tab) => 'start:' + tab.id !== S.activeViewWasStart);
      S.activeViewWasStart = null;
    }
  }
  S.cat = 0;
  S.page = 0;
  S.q = '';
  S.catQ = '';
  S.scope = 'cat';
  S.catSel.clear();
  if ($('#ruleSearch')) $('#ruleSearch').value = '';
  if ($('#catSearch')) $('#catSearch').value = '';
  renderTabs();
  if (data.doc) {
    applyDoc(data.doc);
    await loadCats();
    await loadEntries();
  } else {
    applyDoc(null);
  }
}

async function activateTab(id) {
  try {
    const data = await postJSON('/api/doc/activate', { id });
    await applyDocState(data);
    S.activeView = 'doc:' + (data.id || id);
    renderTabs();
    setStatus(t('E1', '就绪'));
  } catch (err) { fail(err); }
}

async function closeTab(id) {
  const tab = S.tabs.find((item) => item.id === id);
  if (!tab) return;
  if (tab.dirty) {
    const ok = await confirmModal({
      title: '关闭文件',
      message: `<b>${esc(tab.name)}</b> 还有未导出的修改，确定关闭吗？`,
      detail: '关闭后修改会丢失（磁盘上的原文件不受影响）。',
      okText: '关闭', danger: true,
    });
    if (!ok) return;
  }
  try {
    const data = await postJSON('/api/close-doc', { id });
    await applyDocState(data);
    setStatus(t('E1', '就绪'));
  } catch (err) { fail(err); }
}

function openExport(initialScope) {
  if (!S.doc) return;
  const clients = S.clients || [];
  if (!clients.length) { toast('导出目标不可用', '请刷新后重试', 'warn'); return; }
  let clientKey = localStorage.getItem('rf.client') || clients[0].key;
  if (!clients.some((c) => c.key === clientKey)) clientKey = clients[0].key;
  let formatKey = clients.find((c) => c.key === clientKey).default;
  const pickedCount = S.catSel.size;
  let scope = pickedCount ? 'sel' : 'all';
  if (initialScope === 'cat') scope = 'cat';
  if (initialScope === 'all') scope = 'all';

  const clientOptions = clients
    .map((c) => `<option value="${c.key}" ${c.key === clientKey ? 'selected' : ''}>${esc(c.name)}</option>`)
    .join('');

  openModal(`
    <div class="modal">
      <h3>${t('G1', '导出文件')}</h3>
      <div class="body">
        <div class="field">
          <label>${t('G2', '目标客户端')}</label>
          <select id="expClient">${clientOptions}</select>
          <div class="hint" id="expClientHint"></div>
        </div>
        <div class="field">
          <label>${t('G3', '导出格式')}</label>
          <select id="expFormat"></select>
          <div class="hint" id="expHint"></div>
        </div>
        <div class="field">
          <label>${t('G4', '导出范围')}</label>
          <div class="seg" id="scopeSeg">
            <button data-scope="all" class="${scope === 'all' ? 'on' : ''}">${t('G5', '全部 {n} 条').replace('{n}', S.doc.stats.entries)}</button>
            <button data-scope="cat" class="${scope === 'cat' ? 'on' : ''}">${t('G6', '当前分类')}</button>
            ${pickedCount ? `<button data-scope="sel" class="${scope === 'sel' ? 'on' : ''}">${t('G13', '打包已选 {n} 个分类').replace('{n}', pickedCount)}</button>` : ''}
          </div>
        </div>
        <div class="hint">${t('G7', '导出会按所选客户端重新编码，无法表示的规则会被跳过并提示。')}</div>
      </div>
      <div class="footer">
        <button class="btn ghost" data-close>${t('G9', '取消')}</button>
        <button class="btn primary" id="expGo"><svg><use href="#i-export"/></svg><span>${t('G10', '导出')}</span></button>
      </div>
    </div>`, {
    onMount: (root) => {
      const clientSel = $('#expClient', root);
      const formatSel = $('#expFormat', root);

      const syncFormats = () => {
        const client = clients.find((c) => c.key === clientKey);
        const current = client.formats.find((f) => f.key === formatKey);
        if (!current) formatKey = client.default;
        formatSel.innerHTML = client.formats
          .map((f) => `<option value="${f.key}" ${f.key === formatKey ? 'selected' : ''}>${esc(f.label)}</option>`)
          .join('');
        const picked = client.formats.find((f) => f.key === formatKey);
        $('#expHint', root).textContent = picked ? picked.desc : '';
        $('#expClientHint', root).textContent = client.key === 'mihomo'
          ? t('G8', 'config 里 rule-provider 怎么写，就选哪个格式')
          : '';
      };

      clientSel.addEventListener('change', () => {
        clientKey = clientSel.value;
        formatKey = clients.find((c) => c.key === clientKey).default;
        localStorage.setItem('rf.client', clientKey);
        syncFormats();
      });
      formatSel.addEventListener('change', () => {
        formatKey = formatSel.value;
        const client = clients.find((c) => c.key === clientKey);
        const picked = client.formats.find((f) => f.key === formatKey);
        $('#expHint', root).textContent = picked ? picked.desc : '';
      });
      $$('#scopeSeg button', root).forEach((btn) => btn.addEventListener('click', () => {
        scope = btn.dataset.scope;
        $$('#scopeSeg button', root).forEach((b) => b.classList.toggle('on', b === btn));
      }));
      syncFormats();

      $('#expGo', root).addEventListener('click', async () => {
        try {
          progress(true, 40);
          setStatus(t('G11', '导出中…'));
          const options = { client: clientKey, format: formatKey };
          if (scope === 'cat') options.cat = S.cat;
          if (scope === 'sel') options.cats = Array.from(S.catSel);
          await downloadExport(options);
          progress(false);
          setStatus(t('E1', '就绪'));
          closeModal();
        } catch (err) { fail(err); }
      });
    },
  });
}

async function downloadExport(options) {
  const spec = typeof options === 'string' ? { format: options, cat: null } : (options || {});
  const params = new URLSearchParams();
  if (spec.client) params.set('client', spec.client);
  params.set('format', spec.format || 'txt');
  if (spec.cat !== null && spec.cat !== undefined) params.set('cat', String(spec.cat));
  if (spec.cats && spec.cats.length) params.set('cats', spec.cats.join(','));
  const res = await fetch(`/api/export?${params.toString()}`);
  if (!res.ok) {
    let message = t('G12', '导出失败 ({status})').replace('{status}', res.status);
    try { const data = await res.json(); message = data.error || message; } catch (_) { /* ignore */ }
    throw new Error(message);
  }
  const warnings = JSON.parse(decodeURIComponent(res.headers.get('X-Warnings') || '%5B%5D'));
  const filename = decodeURIComponent(res.headers.get('X-Filename') || `export.${format}`);
  const blob = await res.blob();

  const bridge = window.pywebview && window.pywebview.api;
  let saved = false;
  if (bridge && typeof bridge.save_file === 'function') {
    try {
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(blob);
      });
      const b64 = String(dataUrl).split(',')[1] || '';
      const result = await bridge.save_file(filename, b64);
      saved = Boolean(result);
      if (!saved) { toast('已取消保存', filename, 'warn'); return; }
      if (result) toast('已导出', String(result));
    } catch (err) {
      console.error(err);
    }
  }

  if (!saved && window.showSaveFilePicker) {
    try {
      const handle = await window.showSaveFilePicker({
        suggestedName: filename,
        startIn: 'desktop',
        types: [{
          description: (format || '').toUpperCase() + ' 文件',
          accept: { 'application/octet-stream': ['.' + format] },
        }],
      });
      const writable = await handle.createWritable();
      await writable.write(blob);
      await writable.close();
      saved = true;
      toast(t('I2', '已保存'), handle.name);
    } catch (err) {
      if (err && err.name === 'AbortError') { toast('已取消保存', filename, 'warn'); return; }
      console.warn('save picker failed', err);
    }
  }

  if (!saved) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    toast(t('I1', '已导出'), `${filename} · ${(blob.size / 1024).toFixed(1)} KB`);
  }
  warnings.forEach((w) => toast(t('I6', '导出提示'), w, 'warn', 6000));
}

/* ---------------------------------------------------------------- open files */

function pickFile() { $('#filePicker').click(); }

async function openFile(file) {
  if (!file) return;
  if (S.activeView && S.activeView.startsWith('start:')) {
    S.activeViewWasStart = S.activeView;
  }
  if (file.size > LARGE_FILE) {
    const ok = await confirmModal({
      title: '文件较大',
      message: `文件 <b>${esc(file.name)}</b> 有 <b>${(file.size / 1024 / 1024).toFixed(1)} MB</b>，超过建议的 30 MB。`,
      detail: '解析与编辑会占用较多内存和数秒时间，是否继续？',
      okText: '继续打开',
    });
    if (!ok) return;
  }
  await uploadFile(file);
}

function uploadFile(file) {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/open');
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.setRequestHeader('X-Filename', encodeURIComponent(file.name));
    setStatus(t('E8', '上传中… {name}').replace('{name}', file.name));
    progress(true, 5);

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        progress(true, Math.max(5, Math.round((event.loaded / event.total) * 88)));
      }
    };
    xhr.onload = async () => {
      progress(false);
      let data = {};
      try { data = JSON.parse(xhr.responseText || '{}'); } catch (_) { /* ignore */ }
      if (xhr.status !== 200 || data.error) {
        toast('打开失败', data.detail || data.error || `HTTP ${xhr.status}`, 'err', 7000);
        setStatus(t('E1', '就绪'));
        resolve(false);
        return;
      }
      await applyDocState(data);
      toast('已打开', `${data.doc.name} · ${data.doc.stats.entries} 条规则`);
      setStatus(t('E1', '就绪'));
      resolve(true);
    };
    xhr.onerror = () => {
      progress(false);
      toast('上传失败', '无法连接到本地服务', 'err');
      setStatus(t('E1', '就绪'));
      resolve(false);
    };
    xhr.send(file);
  });
}

/* ------------------------------------------------------------------- events */

async function quickBundleExport() {
  if (!S.doc || !S.catSel.size) return;
  const cats = Array.from(S.catSel);
  const kind = S.doc.kind;
  let client = 'v2ray';
  let format = 'geosite';
  if (kind === 'geoip' || kind === 'ipcidr-set') format = 'geoip';
  else if (kind !== 'geosite' && kind !== 'domain-set') {
    // rules / mixed docs may not fit a DAT: let the user pick a format
    openExport('sel');
    return;
  }
  try {
    progress(true, 40);
    setStatus(t('G11', '导出中…'));
    await downloadExport({ client, format, cats });
    setStatus(t('E1', '就绪'));
  } catch (err) { fail(err); }
  finally { progress(false); }
}

function updateCatBulk() {
  const bar = $('#catBulk');
  if (!bar) return;
  const count = S.catSel.size;
  bar.hidden = count === 0;
  if (count) {
    $('#catBulkInfo').textContent = t('C6', '已选 {n} 个分类').replace('{n}', count);
  }
}

function wire() {
  $('#btnOpen').addEventListener('click', pickFile);
  $('#heroOpen').addEventListener('click', pickFile);
  $('#filePicker').addEventListener('change', async (event) => {
    const file = event.target.files && event.target.files[0];
    event.target.value = '';
    if (file) await openFile(file);
  });

  $('#tabAdd').addEventListener('click', () => addStartTab());

  $('#btnNew').addEventListener('click', () => openNewFile());
  $('#heroNew').addEventListener('click', () => openNewFile());
  $('#btnUrl').addEventListener('click', openUrlImport);
  $('#heroUrl').addEventListener('click', openUrlImport);
  $('#btnExport').addEventListener('click', () => openExport());
  $('#btnClose').addEventListener('click', async () => {
    if (!S.doc) return;
    const ok = await confirmModal({ title: '关闭文件', message: '关闭当前文件？未导出的修改会丢失。', okText: '关闭', danger: true });
    if (!ok) return;
    try {
      const data = await postJSON('/api/close');
      await applyDocState(data);
    } catch (err) { /* ignore */ }
    setStatus(t('E1', '就绪'));
  });

  $('#btnAddCat').addEventListener('click', async () => {
    if (!S.doc) return;
    const name = await promptModal('新增分类', '分类名称', `category-${S.cats.length + 1}`);
    if (!name) return;
    try {
      await postJSON('/api/add-category', { name });
      toast('分类已新增', name);
      S.cat = S.cats.length;
      await refreshDoc();
    } catch (err) { fail(err); }
  });

  $('#btnLookup').addEventListener('click', openLookup);

  const selAll = $('#selAll');
  if (selAll) {
    selAll.addEventListener('change', () => {
      if (selAll.checked) {
        S.selectAll = true;
        S.selectAllQuery = S.q;
        S.selected.clear();
      } else {
        S.selectAll = false;
        S.selectAllQuery = '';
        S.selected.clear();
      }
      renderEntries();
    });
  }
  $('#btnDelSel').addEventListener('click', deleteSelected);
  $('#btnCopySel').addEventListener('click', () => copySelected('values'));
  $('#btnCopyRules').addEventListener('click', () => copySelected('rules'));
  $('#btnClearSel').addEventListener('click', () => { clearSelection(); renderEntries(); });

  $('#catBulkExport').addEventListener('click', () => quickBundleExport());
  $('#catBulkClear').addEventListener('click', () => {
    S.catSel.clear();
    renderCats();
  });

  $('#btnAddRule').addEventListener('click', () => openRuleEditor(-1, null));
  $('#btnPaste').addEventListener('click', openPasteModal);

  $('#pageSize').addEventListener('change', async (event) => {
    S.pageSize = Number(event.target.value) || 100;
    localStorage.setItem('gv.pageSize.v2', String(S.pageSize));
    S.page = 0;
    await loadEntries();
  });

  const onCatSearch = debounce(async () => {
    S.catQ = $('#catSearch').value.trim();
    await loadCats();
  }, 200);
  $('#catSearch').addEventListener('input', onCatSearch);

  const onRuleSearch = debounce(async () => {
    S.q = $('#ruleSearch').value.trim();
    S.page = 0;
    clearSelection();
    await loadEntries();
    await loadCats();
  }, 200);
  $('#ruleSearch').addEventListener('input', onRuleSearch);

  // hero format cards
  $$('[data-quick]').forEach((card) => card.addEventListener('click', async () => {
    const kind = card.dataset.quick;
    if (kind === 'demo') { await loadDemo(); return; }
    if (kind === 'geosite') { openNewFile('geosite', 'dat'); return; }
    if (kind === 'geoip') { openNewFile('geoip', 'dat'); return; }
    if (kind === 'rules') { openNewFile('rules', 'txt'); return; }
    openNewFile();
  }));

  // drag & drop
  let dragDepth = 0;
  const overlay = $('#dropOverlay');
  window.addEventListener('dragenter', (event) => {
    if (!event.dataTransfer || !Array.from(event.dataTransfer.types).includes('Files')) return;
    dragDepth += 1;
    overlay.classList.add('on');
  });
  window.addEventListener('dragover', (event) => {
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
    event.preventDefault();
  });
  window.addEventListener('dragleave', () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (!dragDepth) overlay.classList.remove('on');
  });
  window.addEventListener('drop', async (event) => {
    event.preventDefault();
    dragDepth = 0;
    overlay.classList.remove('on');
    const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
    if (file) await openFile(file);
  });

  // keyboard shortcuts
  document.addEventListener('keydown', (event) => {
    const inField = event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement;
    const mod = event.ctrlKey || event.metaKey;
    if (mod && event.key.toLowerCase() === 'v' && !inField && S.doc) {
      event.preventDefault();
      openPasteModal();
      return;
    }
    if (mod && event.key.toLowerCase() === 'c' && !inField && S.doc) {
      if (S.selected.size) {
        event.preventDefault();
        copySelected(event.shiftKey ? 'rules' : 'values');
      }
      return;
    }
    if (mod && event.key.toLowerCase() === 'f') {
      event.preventDefault();
      ($('#ruleSearch') || {}).focus?.();
      return;
    }
    if (mod && event.key.toLowerCase() === 'o') { event.preventDefault(); pickFile(); return; }
    if (mod && event.key.toLowerCase() === 'n') { event.preventDefault(); openNewFile(); return; }
    if (mod && event.key.toLowerCase() === 'e') { event.preventDefault(); openExport(); }
  });

  window.addEventListener('beforeunload', (event) => {
    if (S.doc && S.doc.dirty) { event.preventDefault(); event.returnValue = ''; }
  });
}

function promptModal(title, label, value = '') {
  return new Promise((resolve) => {
    let settled = false;
    const done = (result) => { if (!settled) { settled = true; closeModal(); resolve(result); } };
    openModal(`
      <div class="modal">
        <h3>${esc(title)}</h3>
        <div class="body">
          <div class="field">
            <label>${esc(label)}</label>
            <input type="text" id="pmValue" value="${esc(value)}" spellcheck="false">
          </div>
        </div>
        <div class="footer">
          <button class="btn ghost" data-close>取消</button>
          <button class="btn primary" id="pmOk">确定</button>
        </div>
      </div>`, {
      onMount: (root) => {
        const input = $('#pmValue', root);
        input.focus();
        input.select();
        const submit = () => {
          const text = input.value.trim();
          if (!text) { toast('名称不能为空', '', 'warn'); return; }
          done(text);
        };
        $('#pmOk', root).addEventListener('click', submit);
        input.addEventListener('keydown', (event) => {
          if (event.key === 'Enter') { event.preventDefault(); submit(); }
        });
        root.addEventListener('mousedown', (e) => { if (e.target === root) done(null); });
        root.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => done(null)));
      },
    });
  });
}

function pasteFormatOptions() {
  const groups = new Map();
  (S.pasteFormats || []).forEach((item) => {
    if (!groups.has(item.client)) groups.set(item.client, []);
    groups.get(item.client).push(item);
  });
  let html = '';
  groups.forEach((items, client) => {
    html += `<optgroup label="${esc(client)}">`;
    items.forEach((item) => {
      html += `<option value="preset:${esc(item.value)}">${esc(item.label)}</option>`;
    });
    html += '</optgroup>';
  });
  return html;
}

async function openPasteModal() {
  if (!S.doc) { toast(t('I7', '请先打开文件'), '', 'warn'); return; }
  const modeHint = {
    rule: '每行一条 Clash 规则，例如 DOMAIN-SUFFIX,example.com,PROXY',
    cidr: '每行一个 IP/CIDR，例 IPv4 会自动补全前缀',
    pattern: '每行一个域名模式：+.example.com（含子域）/ .example.com（仅子域）/ *.example.com（单层）/ example.com（精确）',
    geosite: '每行一条：裸域名 / domain:x / DOMAIN-SUFFIX,x / 10.0.0.0/8 都可以',
    domain: '每行一个域名',
  };
  const preset = '';

  openModal(`
    <div class="modal">
      <h3>${t('H6', '批量粘贴')}</h3>
      <div class="body">
        <div class="field">
          <label>${t('H15', '识别方式')}</label>
          <select id="pasteType">
            <option value="">${t('H16', '自动识别（推荐）')}</option>
            ${pasteFormatOptions()}
            ${typeOptions('')}
          </select>
          <div class="hint">${esc(modeHint[S.doc.paste_mode] || '')}</div>
        </div>
        <div class="field">
          <label>${t('H7', '粘贴内容（重复项自动跳过）')}</label>
          <textarea id="pasteArea" placeholder="${esc(modeHint[S.doc.paste_mode] || '')}" spellcheck="false">${esc(preset || '')}</textarea>
          <div class="hint">自动识别支持 Clash 规则行、QuantumultX 小写规则、geosite 前缀、裸域名 / 裸 IP</div>
        </div>
      </div>
      <div class="footer">
        <button class="btn ghost" id="pasteFromClipboard" title="从系统剪贴板读取内容">${t('H8', '读取剪贴板')}</button>
        <span class="spacer"></span>
        <button class="btn ghost" data-close>取消</button>
        <button class="btn primary" id="pasteGo">${t('H9', '添加到「{name}」').replace('{name}', esc(currentCatName()))}</button>
      </div>
    </div>`, {
    onMount: (root) => {
      const area = $('#pasteArea', root);
      area.focus();
      let forcedType = '';
      let forcedPreset = '';
      $('#pasteType', root).addEventListener('change', (event) => {
        const value = event.target.value;
        forcedPreset = value.startsWith('preset:') ? value.slice(7) : '';
        forcedType = value && !forcedPreset ? value : '';
      });

      const fromClipboard = $('#pasteFromClipboard', root);
      if (fromClipboard) {
        fromClipboard.addEventListener('click', async () => {
          try {
            const text = await navigator.clipboard.readText();
            if (text) {
              area.value = text;
              toast('已读取剪贴板', `${text.split(/\r?\n/).filter(Boolean).length} 行`);
            } else {
              toast(t('I9', '剪贴板是空的'), '', 'warn');
            }
          } catch (err) {
            toast(t('I8', '无法读取剪贴板'), '请直接在输入框里按 Ctrl+V', 'warn');
          }
        });
      }
      const go = async () => {
        const text = area.value;
        if (!text.trim()) { toast('没有可粘贴的内容', '', 'warn'); return; }
        try {
          setStatus(t('E9', '解析中…'));
          const body = { cat: S.cat, text };
          if (forcedPreset) body.preset = forcedPreset;
          else if (forcedType) body.type = forcedType;
          const data = await postJSON('/api/paste', body);
          const { added, duplicates, invalid } = data.result;
          closeModal();
          await refreshAfterMutation();
          setStatus(t('E1', '就绪'));
          if (added) toast('已添加规则', `新增 ${added} 条，跳过重复 ${duplicates} 条`);
          else toast('没有新增规则', `全部重复（${duplicates} 条）`, 'warn');
          if (invalid && invalid.length) {
            toast('部分行无法识别', `${invalid.length} 行被跳过：${invalid[0].reason}`, 'warn', 7000);
          }
        } catch (err) { fail(err); }
      };
      $('#pasteGo', root).addEventListener('click', go);
      area.addEventListener('keydown', (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') go();
      });
    },
  });
}

function currentCatName() {
  const cat = S.cats.find((c) => c.index === S.cat);
  return cat ? cat.name : '当前分类';
}

/* --------------------------------------------------------------------- boot */

async function loadClients() {
  try {
    const data = await api('/api/clients');
    S.clients = data.clients || [];
    S.pasteFormats = data.paste_formats || [];
  } catch (err) { console.warn('clients load failed', err); }
}

async function loadTypes() {
  try {
    const data = await api('/api/types');
    (data.types || []).forEach((meta) => {
      TYPE_META[meta.key] = {
        label: meta.label,
        group: meta.group,
        cls: `t-${String(meta.group || 'L1').toLowerCase()}`,
        param: meta.param,
        hint: meta.param,
        readonly: Boolean(meta.readonly),
        dat: Boolean(meta.dat),
        mrs: Boolean(meta.mrs),
        token: meta.token,
      };
    });
  } catch (err) { console.warn('types load failed', err); }
}

async function boot() {
  applyTexts();
  bindAutoNextPage();
  applyTypeTexts();
  await loadTypes();
  await loadClients();
  wire();
  try {
    const health = await api('/api/health');
    const version = health.version || '1.0.0';
    if ($('#appVer')) $('#appVer').textContent = version;
    document.title = `RuleForge ${version}`;
  } catch (_) { /* keep default */ }

  try {
    const data = await api('/api/doc');
    S.tabs = data.tabs || [];
    renderTabs();
    if (data.doc) {
      applyDoc(data.doc);
      await loadCats();
      await loadEntries();
    } else {
      showEmpty();
    }
  } catch (err) {
    showEmpty();
    toast('初始化失败', err.message, 'err');
  }
  setStatus(t('E1', '就绪'));
  $('#pageSize').value = String(S.pageSize);

  // Deep link: ?catsel=0,2 preselects categories (screenshots/demos)
  if (S.doc) {
    const raw = new URLSearchParams(location.search).get('catsel');
    if (raw) {
      raw.split(',').forEach((part) => {
        const index = Number(part.trim());
        if (Number.isInteger(index)) S.catSel.add(index);
      });
      renderCats();
    }
  }

  // Deep link: ?sel=all preselects every rule of the current category (screenshots/demos)
  if (S.doc && new URLSearchParams(location.search).get('sel') === 'all') {
    S.selectAll = true;
    S.selectAllQuery = S.q;
    renderEntries();
    updateSelectionBar();
  }

  // Deep link: ?scope=all opens the all-categories browser
  if (S.doc && new URLSearchParams(location.search).get('scope') === 'all') {
    S.scope = 'all';
    S.page = 0;
    await loadEntries();
    await loadCats();
  }

  // Deep link used for screenshots and demos: ?modal=new|url|export|paste|edit
  const wanted = new URLSearchParams(location.search).get('modal');
  if (wanted) {
    setTimeout(() => {
      if (wanted === 'new') openNewFile(new URLSearchParams(location.search).get('kind') || undefined);
      else if (wanted === 'url') openUrlImport();
      else if (wanted === 'export' && S.doc) openExport();
      else if (wanted === 'paste' && S.doc) openPasteModal();
      else if (wanted === 'lookup' && S.doc) openLookup();
      else if (wanted === 'edit' && S.doc) openRuleEditor(-1, null);
      else if (wanted === 'rule' && S.doc) {
        const index = Number(new URLSearchParams(location.search).get('index') || 0);
        const item = (S.items || []).find((it) => it.index === index) || null;
        openRuleEditor(index, item);
      }
    }, 120);
  }
}

boot();
