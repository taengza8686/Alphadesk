// 07 시황 및 기업펀더멘털 분석 — Notion에서 옮긴 노트를 보고·쓰고·고치는 화면
// (index.html 의 전역 함수 $, esc, isNum, benchmarkData, MACRO 등을 함께 사용)
const NT = {
  nodes: new Map(), kids: new Map(), loaded: false, loading: null, canEdit: false, error: '',
  open: new Set(), sel: { market: null, company: null }, coTab: {}, ed: null, cur: null, saveT: null, titleT: null,
  pending: null, filter: '', tblSector: null, tblCache: new Map(), coCache: new Map(),
};
const NT_RE_TICKER = /\(([A-Z0-9][A-Z0-9.\-]{0,9})(?:\s+(?:US|UN|UW|UQ|LN|JP|KS|HK))?\)\s*$/;

async function ntApi(path, opt = {}) {
  const r = await fetch('/api/notes/' + path, { cache: 'no-store', headers: opt.body && typeof opt.body === 'string' ? { 'Content-Type': 'application/json' } : (opt.headers || {}), ...opt });
  if (r.status === 401) { location.replace('/login.html?next=' + encodeURIComponent(location.pathname + location.hash)); throw new Error('로그인이 필요합니다'); }
  let j = null; try { j = await r.json(); } catch (e) {}
  if (!r.ok) { const err = new Error(j?.message || j?.error || ('HTTP ' + r.status)); err.status = r.status; err.data = j; throw err; }
  return j;
}
const ntPost = (path, obj) => ntApi(path, { method: 'POST', body: JSON.stringify(obj) });

// ------------------------------------------------------------------ 트리
async function ntLoadTree(force) {
  if (NT.loaded && !force) return;
  if (NT.loading) return NT.loading;
  NT.loading = (async () => {
    try {
      const j = await ntApi('tree');
      NT.canEdit = !!j.canEdit; NT.error = '';
      NT.nodes = new Map(j.nodes.map(n => [n.id, n]));
      ntIndex(); NT.loaded = true; NT.loadedAt = Date.now();
    } catch (e) { NT.error = e.status === 503 ? '노트 저장소가 아직 연결되지 않았습니다. 다음 자동 배포 후 사용할 수 있습니다.' : ('노트를 불러오지 못했습니다: ' + e.message); }
    finally { NT.loading = null; }
  })();
  return NT.loading;
}
function ntIndex() {
  NT.kids = new Map();
  for (const n of NT.nodes.values()) {
    const p = n.parent_id && NT.nodes.has(n.parent_id) ? n.parent_id : '';
    if (!NT.kids.has(p)) NT.kids.set(p, []);
    NT.kids.get(p).push(n);
  }
  const byTitle = (x, y) => String(x.title || '').localeCompare(String(y.title || ''), 'en', { sensitivity: 'base', numeric: true });
  for (const a of NT.kids.values()) {
    // 기업 목록(제목에 "(티커 US)"가 있는 페이지가 대부분인 폴더)은 항상 알파벳순 — 새 기업을 추가해도 제자리에 들어감
    const companies = a.filter(n => NT_RE_TICKER.test(n.title || '')).length;
    if (companies && companies >= a.length / 2) a.sort((x, y) => (NT_RE_TICKER.test(y.title || '') - NT_RE_TICKER.test(x.title || '')) || byTitle(x, y));
    else a.sort((x, y) => (x.sort - y.sort) || byTitle(x, y));
  }
}
const ntKids = id => NT.kids.get(id || '') || [];
const ntNode = id => NT.nodes.get(id);
function ntPath(id) { const out = []; let n = ntNode(id), g = 0; while (n && g++ < 40) { out.unshift(n); n = ntNode(n.parent_id); } return out; }
const ntRootBy = re => ntKids('').find(n => re.test(n.title || ''));
const ntMrRoot = () => ntRootBy(/market\s*review|시황/i);
const ntCoRoot = () => ntRootBy(/기업\s*분석|company/i);
const ntChild = (id, re) => ntKids(id).find(n => re.test(n.title || ''));
const ntTicker = n => (n?.title || '').match(NT_RE_TICKER)?.[1] || '';
const ntIsCompany = n => !!n && !!ntTicker(n) && ntPath(n.id).some(p => p.id === ntCoRoot()?.id);
const ntCompanyOf = id => ntPath(id).reverse().find(ntIsCompany);
function ntScopeOf(id) { const p = ntPath(id); if (p[0] && p[0].id === ntMrRoot()?.id) return 'market'; if (p[0] && p[0].id === ntCoRoot()?.id) return 'company'; return 'market'; }
function ntQKey(title) {
  const t = String(title || '');
  let m = t.match(/((?:19|20)\d{2})\s*[-.]?\s*([1-4])\s*Q/i) || t.match(/((?:19|20)\d{2})\s*[-.]?\s*Q\s*([1-4])/i);
  if (m) return +m[1] * 4 + (+m[2] - 1);
  m = t.match(/\b([1-4])\s*Q\s*(?:FY)?\s*'?(\d{2,4})\b/i) || t.match(/\bQ([1-4])\s*(?:FY)?\s*'?(\d{2,4})\b/i);
  if (m) { let y = +m[2]; if (y < 100) y += 2000; return y * 4 + (+m[1] - 1); }
  return null;
}
const ntQLabel = k => k == null ? '-' : `${Math.floor(k / 4)} ${k % 4 + 1}Q`;
function ntTags(title) {
  const m = String(title || '').match(/\(([^()]*)\)\s*$/);
  if (!m) return '';
  return m[1].split(/[;,/]/).map(s => s.trim()).filter(Boolean).map(s => `<span class="nt-tag ${/beat|상회/i.test(s) ? 'beat' : /miss|하회/i.test(s) ? 'miss' : 'inline'}">${esc(s)}</span>`).join(' ');
}
const ntShortTitle = t => String(t || '').replace(/\s*\([^()]*\)\s*$/, '');
const ntFmtDate = s => s ? String(s).slice(0, 16).replace('T', ' ') : '';

// ------------------------------------------------------------------ 화면 진입점
async function renderNotes(sub) {
  const host = $('nt-' + sub);
  if (!host) return;
  if (!NT.loaded) { host.innerHTML = '<div class="py-16 text-center text-slate-500 text-sm">노트 불러오는 중…</div>'; await ntLoadTree(); }
  else if (Date.now() - (NT.loadedAt || 0) > 20000 && !NT.loading) {   // 다른 창·기기에서 바뀐 폴더 구조 반영(화면은 바로 그리고 뒤에서 확인)
    const before = [...NT.nodes.values()].map(n => n.id + n.title + n.parent_id + (n.deleted_at || '')).join('|');
    ntLoadTree(true).then(() => { const after = [...NT.nodes.values()].map(n => n.id + n.title + n.parent_id + (n.deleted_at || '')).join('|');
      if (before !== after) { ntDropCaches(); ['market', 'company'].forEach(sc => { try { ntDrawTree(sc); } catch (e) {} }); if (sub === 'company' && $('nt-company-stats')) try { ntCoStats(); } catch (e) {} } });
  }
  if (NT.error) { host.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-8 text-center text-sm text-slate-400">${esc(NT.error)}</div>`; return; }
  if (!ntMrRoot() && !ntCoRoot()) return ntRenderEmpty(host);
  if (NT.pending && NT.pending.sub === sub) { const id = NT.pending.id; NT.pending = null; if (ntNode(id)) NT.sel[sub] = id; }
  if (sub === 'overview') return ntRenderOverview(host);
  if (sub === 'market' || sub === 'company') return ntRenderSplit(sub);
  if (sub === 'table') return ntRenderSectorTable(host);
  if (sub === 'earnings') return ntRenderEarnings(host);
}
function ntRenderEmpty(host) {
  host.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-8 text-center space-y-3">
    <div class="text-white font-bold">아직 옮겨온 노트가 없습니다</div>
    <p class="text-sm text-slate-400">Notion 이관이 끝나면 Market Review와 기업 분석이 자동으로 나타납니다.<br>Notion 없이 새로 시작하려면 기본 폴더를 만들 수 있습니다.</p>
    ${NT.canEdit ? `<button onclick="ntCreateDefaults()" class="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold">기본 폴더 만들기 (Market Review · 기업 분석 · GICS 11개 섹터)</button>` : '<p class="text-xs text-slate-500">편집 권한이 있는 관리자만 만들 수 있습니다.</p>'}</div>`;
}
async function ntCreateDefaults() {
  const mr = await ntPost('node', { op: 'create', parent_id: null, title: 'Market Review', icon: '📰' });
  const co = await ntPost('node', { op: 'create', parent_id: null, title: '기업 분석', icon: '🏢' });
  for (const s of ['Information Technologies', 'Communication Services', 'Consumer Discretionary', 'Consumer Staples', 'Energy', 'Financials', 'Healthcare', 'Industrials', 'Materials', 'Real Estate', 'Utilities'])
    await ntPost('node', { op: 'create', parent_id: co.id, title: s });
  await ntPost('node', { op: 'create', parent_id: mr.id, title: String(new Date().getFullYear()) });
  ntDropCaches(); await ntLoadTree(true); renderNotes(currentSub.tab6);
}

// ------------------------------------------------------------------ 좌측 트리 + 우측 페이지
function ntRenderSplit(scope) {
  const host = $('nt-' + scope);
  if (!host.dataset.ready) {
    host.innerHTML = `${scope === 'company' ? '<div id="nt-company-stats" class="mb-4"></div>' : ''}<div class="flex flex-col lg:flex-row gap-4 items-start">
      <aside class="w-full lg:w-72 shrink-0 bg-terminal-panel border border-terminal-border rounded-2xl p-3 lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] overflow-y-auto">
        <div class="flex items-center gap-2 mb-2">
          <input id="nt-${scope}-q" oninput="NT.filter=this.value; ntDrawTree('${scope}')" placeholder="${scope === 'company' ? '티커·기업명 찾기' : '페이지 찾기'}" class="flex-1 min-w-0 bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-white outline-none focus:border-blue-500">
          ${NT.canEdit ? `<button onclick="ntAddChild('${scope}', null)" title="${scope === 'company' ? '섹터·폴더 추가' : '새 페이지'}" class="w-7 h-7 rounded-lg bg-slate-800 hover:bg-blue-600 text-white text-sm">＋</button>` : ''}
        </div>
        <div id="nt-${scope}-tree" class="nt-tree"></div>
      </aside>
      <div id="nt-${scope}-page" class="flex-1 min-w-0 w-full bg-terminal-panel border border-terminal-border rounded-2xl px-5 sm:pl-16 sm:pr-10 py-6 min-h-[60vh]"></div></div>`;
    host.dataset.ready = '1';
  }
  if (!NT.sel[scope]) NT.sel[scope] = scope === 'market' ? ntLatestMr()?.id : (ntKids(ntCoRoot()?.id)[0]?.id || ntCoRoot()?.id);
  const sel = NT.sel[scope];
  ntPath(sel).slice(0, -1).forEach(n => NT.open.add(n.id));
  ntDrawTree(scope);
  ntShow(scope, sel);
}
// 07-2 맨 위: 정리 중인 기업 수 (트리가 바뀔 때마다 다시 계산 → 기업 추가·삭제·이동 즉시 반영)
function ntCompaniesUnder(id) { const out = []; const walk = x => ntKids(x).forEach(n => { if (ntTicker(n)) out.push(n); else walk(n.id); }); if (id) walk(id); return out; }
// 기업(제목에 "(티커 US)")인데 News Flow 하위 페이지가 없으면 만들어 둠 — 편집자 접속 시 한 번
async function ntEnsureNewsFlow() {
  if (!NT.canEdit || NT.nfEnsured) return; NT.nfEnsured = true;
  const root = ntCoRoot(); if (!root) return;
  const miss = ntCompaniesUnder(root.id).filter(c => !ntKids(c.id).some(n => /^news\s*flow$/i.test((n.title || '').trim())));
  if (!miss.length) return;
  let made = 0;
  for (const c of miss) { try { await ntPost('node', { op: 'create', parent_id: c.id, title: 'News Flow' }); made++; } catch (e) { break; } }
  if (made) { ntDropCaches(); await ntLoadTree(true); try { ntDrawTree('company'); } catch (e) {} }
}
// 텔레그램 데스크톱 '채팅 내보내기'(JSON) → 과거 글 가져오기
function ntTgPick() { const f = document.createElement('input'); f.type = 'file'; f.accept = '.json,application/json'; f.onchange = () => f.files[0] && ntTgImport(f.files[0]); f.click(); }
function ntTgItems(j) {
  const chatId = /channel/i.test(j.type || '') || j.type === 'public_supergroup' || j.type === 'private_supergroup' ? '-100' + j.id : String(j.id);
  const out = [];
  for (const m of j.messages || []) {
    if (m.type !== 'message') continue;
    const ents = Array.isArray(m.text_entities) ? m.text_entities : (typeof m.text === 'string' ? [{ type: 'plain', text: m.text }] : []);
    const text = ents.map(e => e.text || '').join('');
    if (!text.trim()) continue;
    const html = ents.map(e => e.type === 'link' ? `<a href="${esc(/^https?:/i.test(e.text) ? e.text : 'https://' + e.text)}" target="_blank" rel="noopener">${esc(e.text)}</a>`
      : e.type === 'text_link' ? `<a href="${esc(e.href || '')}" target="_blank" rel="noopener">${esc(e.text)}</a>` : esc(e.text || '')).join('').replace(/\r?\n/g, '<br>');
    out.push({ chatId, chatTitle: j.name || '', msgId: m.id, date: Number(m.date_unixtime) || Math.floor(Date.parse(m.date + '+09:00') / 1000), html, text, fwd: m.forwarded_from || '' });
  }
  return out;
}
async function ntTgImport(file) {
  const box = $('nt-tg-status');
  let j; try { j = JSON.parse(await file.text()); } catch (e) { alert('JSON 파일을 읽지 못했습니다. 텔레그램 데스크톱 내보내기에서 형식을 "JSON"으로 골라주세요.'); return; }
  const items = ntTgItems(j);
  const tagged = items.filter(x => /(^|[^A-Za-z0-9_&])[#$][A-Za-z]/.test(x.text)).length;
  if (!items.length) { alert('가져올 글이 없습니다'); return; }
  if (!confirm(`「${j.name || '채널'}」 글 ${items.length.toLocaleString()}개를 가져옵니다.\n· 티커(#·$)가 있는 글 ${tagged.toLocaleString()}개 → 기업별 News Flow\n· 나머지 → 📥 텔레그램 미분류\n이미 가져온 글은 건너뜁니다. 진행할까요?`)) return;
  let done = 0, matched = 0, inbox = 0, errs = 0;
  for (let i = 0; i < items.length; i += 2) {
    try {
      const r = await ntPost('../telegram/import', { items: items.slice(i, i + 2) });
      (r.results || []).forEach(x => { if (x.error) errs++; else { if (x.matched?.length) matched++; if (!x.matched?.length || x.unknown?.length) inbox++; } });
    } catch (e) { errs += 2; if (e.status === 401 || e.status === 403) break; }
    done = Math.min(items.length, i + 2);
    if (box) box.textContent = `텔레그램 가져오는 중 ${done.toLocaleString()} / ${items.length.toLocaleString()} (기업 반영 ${matched} · 미분류 ${inbox}${errs ? ' · 실패 ' + errs : ''})`;
  }
  if (box) box.textContent = `텔레그램 가져오기 완료: ${items.length.toLocaleString()}개 중 기업 반영 ${matched} · 미분류 ${inbox}${errs ? ' · 실패 ' + errs : ''}`;
  ntDropCaches(); await ntLoadTree(true); try { ntDrawTree('company'); } catch (e) {}
}
async function ntTgReclassify() {
  const box = $('nt-tg-status'); let after = '', moved = 0, checked = 0;
  for (let g = 0; g < 5000; g++) {
    let r; try { r = await ntPost('../telegram/reclassify', { after }); } catch (e) { if (box) box.textContent = '다시 분류 실패: ' + e.message; return; }
    moved += r.moved || 0; checked += r.checked || 0; after = r.cursor || after;
    if (box) box.textContent = `미분류 다시 분류 중… 확인 ${checked.toLocaleString()}건 · 기업으로 이동 ${moved.toLocaleString()}건`;
    if (r.done) break;
  }
  if (box) box.textContent = `미분류 다시 분류 완료: ${checked.toLocaleString()}건 확인 · ${moved.toLocaleString()}건을 기업 News Flow로 이동 (못 찾은 글은 미분류에 남음)`;
  ntDropCaches(); await ntLoadTree(true); try { ntDrawTree('company'); } catch (e) {}
}
async function ntTgDaily() {
  const box = $('nt-tg-status'); let after = '', added = 0, checked = 0;
  for (let g = 0; g < 5000; g++) {
    let r; try { r = await ntPost('../telegram/daily', { after }); } catch (e) { if (box) box.textContent = '일자별 묶기 실패: ' + e.message; return; }
    added += r.added || 0; checked += r.checked || 0; after = r.cursor || after;
    if (box) box.textContent = `과거 글 일자별로 묶는 중… 확인 ${checked.toLocaleString()}건 · 추가 ${added.toLocaleString()}건`;
    if (r.done) break;
  }
  if (box) box.textContent = `일자별 기업 뉴스 완료: ${checked.toLocaleString()}건 확인 · ${added.toLocaleString()}건 추가 (이미 있던 글은 건너뜀)`;
  ntDropCaches(); await ntLoadTree(true); try { ntDrawTree('company'); } catch (e) {}
}
function ntCoStats() {
  const box = $('nt-company-stats'); const root = ntCoRoot(); if (!box || !root) return;
  ntEnsureNewsFlow();
  const all = ntCompaniesUnder(root.id);
  const tickers = new Set(all.map(ntTicker));
  const withQ = all.filter(c => ntQuarterPages(c).some(x => x.k != null)).length;
  const qPages = all.reduce((a, c) => a + ntQuarterPages(c).length, 0);
  const NT_TG_SPECIAL = ['📥 텔레그램 미분류', '🏷️ 텔레그램 회사명 별칭', '🗞️ 일자별 기업 뉴스'];
  const secs = ntKids(root.id).filter(sc => !NT_TG_SPECIAL.includes((sc.title || '').trim())).map(sc => ({ sc, n: ntCompaniesUnder(sc.id).length })).sort((a, b) => b.n - a.n);
  const kpi = (l, v, sub = '') => `<div class="bg-terminal-panel border border-terminal-border rounded-2xl px-4 py-3"><div class="text-[11px] text-slate-400">${l}</div><div class="font-num text-2xl font-bold text-white mt-0.5">${v}</div>${sub ? `<div class="text-[10px] text-slate-500 mt-0.5">${sub}</div>` : ''}</div>`;
  box.innerHTML = `<div class="grid grid-cols-2 md:grid-cols-4 gap-3">
      ${kpi('정리 중인 기업', all.length.toLocaleString() + '<span class="text-sm text-slate-400 font-normal"> 개</span>', tickers.size !== all.length ? `고유 티커 ${tickers.size}개 (같은 티커가 두 폴더에 있음)` : '이름에 (티커 US)가 있는 페이지 기준')}
      ${kpi('섹터', secs.filter(x => x.n).length + '<span class="text-sm text-slate-400 font-normal"> / ' + secs.length + '</span>', '기업이 있는 섹터 / 전체 폴더')}
      ${kpi('분기 실적 있는 기업', withQ.toLocaleString() + '<span class="text-sm text-slate-400 font-normal"> 개</span>', all.length ? `전체의 ${Math.round(withQ / all.length * 100)}%` : '')}
      ${kpi('분기 실적 페이지', qPages.toLocaleString() + '<span class="text-sm text-slate-400 font-normal"> 개</span>', all.length ? `기업당 평균 ${(qPages / all.length).toFixed(1)}개` : '')}
    </div>
    <div class="flex flex-wrap gap-1.5 mt-3">${secs.map(({ sc, n }) => `<button onclick="ntSelect('company','${sc.id}')" class="nt-chip ${NT.sel.company === sc.id ? 'border-blue-600 text-white' : ''}">${esc(sc.title)} <b class="font-num text-blue-300">${n}</b></button>`).join('')}</div>
    ${NT.canEdit ? `<div class="flex flex-wrap items-center gap-2 mt-3 text-[11px]"><button onclick="ntTgPick()" class="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-semibold">📨 텔레그램 과거 글 가져오기 (내보내기 JSON)</button>${(() => { const ib = ntKids(root.id).find(n => (n.title || '').trim() === '📥 텔레그램 미분류'); const al = ntKids(root.id).find(n => (n.title || '').trim() === '🏷️ 텔레그램 회사명 별칭'); const dl = ntKids(root.id).find(n => (n.title || '').trim() === '🗞️ 일자별 기업 뉴스'); const dl1 = dl ? ntKids(dl.id).flatMap(n => /^\[\d{4}-\d{2}-\d{2}\]$/.test((n.title || '').trim()) ? [n] : ntKids(n.id)).sort((a, b) => String(b.title).localeCompare(String(a.title)))[0] : null;
        return (ib ? `<button onclick="ntSelect('company','${ib.id}')" class="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-amber-500 text-amber-300">📥 텔레그램 미분류 보기</button><button onclick="ntTgReclassify()" class="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-blue-600 text-slate-200">🏷️ 미분류를 회사명으로 다시 분류</button>` : '')
          + `${dl1 ? `<button onclick="ntSelect('company','${dl1.id}')" class="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-emerald-500 text-emerald-300">🗞️ 일자별 기업 뉴스 (최신 ${esc(dl1.title)})</button>` : ''}<button onclick="ntTgDaily()" class="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-blue-600 text-slate-200">🗞️ 과거 글을 일자별로 묶기</button>`
          + (al ? `<button onclick="ntSelect('company','${al.id}')" class="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-blue-600 text-slate-300">회사명 별칭 편집</button>` : ''); })()}<span id="nt-tg-status" class="text-slate-400"></span></div>` : ''}`;
}
function ntDrawTree(scope) {
  if (scope === 'company') ntCoStats();
  const box = $(`nt-${scope}-tree`); if (!box) return;
  const root = scope === 'market' ? ntMrRoot() : ntCoRoot();
  if (!root) { box.innerHTML = '<div class="text-xs text-slate-500 p-2">폴더가 없습니다</div>'; return; }
  const q = (NT.filter || '').trim().toLowerCase();
  const sel = NT.sel[scope];
  const row = (n, depth) => {
    const kids = ntKids(n.id);
    const open = NT.open.has(n.id);
    const icon = n.icon || (kids.length ? (open ? '📂' : '📁') : '📄');
    return `<div class="nt-row ${n.id === sel ? 'on' : ''}" style="padding-left:${4 + depth * 14}px" onclick="ntSelect('${scope}','${n.id}')">
      <span class="nt-tog" onclick="event.stopPropagation(); ntToggle('${scope}','${n.id}')">${kids.length ? (open ? '▼' : '▶') : ''}</span>
      <span class="text-[13px] mr-1">${esc(icon)}</span><span class="nt-t" title="${esc(n.title)}">${esc(ntShortTitle(n.title) || n.title || '제목 없음')} ${ntTags(n.title)}</span>
      ${NT.canEdit ? `<button class="nt-add" title="하위 페이지 추가" onclick="event.stopPropagation(); ntAddChild('${scope}','${n.id}')">＋</button>` : ''}</div>`
      + (open && kids.length ? kids.map(k => row(k, depth + 1)).join('') : '');
  };
  if (q) {
    const hits = [];
    const walk = (id, d) => ntKids(id).forEach(n => { if ((n.title || '').toLowerCase().includes(q)) hits.push(n); if (hits.length < 200) walk(n.id, d + 1); });
    walk(root.id, 0);
    box.innerHTML = hits.length ? hits.slice(0, 200).map(n => `<div class="nt-row ${n.id === sel ? 'on' : ''}" onclick="ntSelect('${scope}','${n.id}')"><span class="nt-t"><span class="text-[10px] text-slate-500">${esc(ntPath(n.id).slice(1, -1).map(p => ntShortTitle(p.title)).join(' › '))}</span><br>${esc(n.title)}</span></div>`).join('') : '<div class="text-xs text-slate-500 p-2">찾는 페이지가 없습니다</div>';
    return;
  }
  box.innerHTML = ntKids(root.id).map(n => row(n, 0)).join('') || '<div class="text-xs text-slate-500 p-2">비어 있음</div>';
}
function ntToggle(scope, id) { NT.open.has(id) ? NT.open.delete(id) : NT.open.add(id); ntDrawTree(scope); }
function ntSelect(scope, id) {
  NT.sel[scope] = id;
  if (ntKids(id).length) NT.open.add(id);
  ntDrawTree(scope); ntShow(scope, id);
  if (innerWidth < 1024) $(`nt-${scope}-page`)?.scrollIntoView({ behavior: 'smooth' });
}
function ntGo(id, tab) {
  // 다른 화면(통합·표)에서 특정 페이지로 이동
  const scope = ntScopeOf(id);
  NT.sel[scope] = id;
  if (tab) { const co = ntCompanyOf(id); if (co) NT.coTab[co.id] = tab; }
  switchTab('tab6', scope);
}
function ntLatestMr() {
  const root = ntMrRoot(); if (!root) return null;
  let n = root, g = 0;
  while (ntKids(n.id).length && g++ < 10) { const k = ntKids(n.id).filter(x => (x.title || '').trim() !== '📈 Market News'); if (!k.length) break; n = k[k.length - 1]; }
  return n;
}

// ------------------------------------------------------------------ 페이지 표시·편집
async function ntFlush() {
  clearTimeout(NT.saveT); clearTimeout(NT.titleT);
  if (NT.cur?.dirty) await ntSave();
}
function ntDestroyEditor() { try { NT.ed?.destroy(); } catch (e) {} NT.ed = null; }
// 07-1(Market Review)과 07-2(기업 분석)는 본문 칸(#nt-ed 등) 이름이 같음 → 다른 쪽에 남은 예전 칸을 비워야
// 편집기가 숨겨진 칸이 아니라 지금 보이는 칸에 내용을 채움 (이게 '본문이 빈 화면' 원인이었음)
function ntClearOtherPages(scope) { ['market', 'company'].forEach(sc => { if (sc !== scope) { const b = $(`nt-${sc}-page`); if (b && b.innerHTML) b.innerHTML = ''; } }); }
async function ntShow(scope, id) {
  const box = $(`nt-${scope}-page`); if (!box) return;
  const tok = (NT.showTok = (NT.showTok || 0) + 1);
  await ntFlush(); if (tok !== NT.showTok) return; ntDestroyEditor(); ntClearOtherPages(scope);
  let n = ntNode(id);
  if (id && !n) { await ntLoadTree(true); n = ntNode(id); if (n) ['market', 'company'].forEach(sc => { try { ntDrawTree(sc); } catch (e) {} }); }   // 목록에 없던 새 페이지 → 서버에서 다시 읽음
  try { history.replaceState(null, '', `#tab6/${scope}${id ? '/' + id : ''}`); } catch (e) {}
  if (!n) { box.innerHTML = '<div class="text-sm text-slate-500 py-10 text-center">왼쪽에서 페이지를 고르세요</div>'; return; }
  if (scope === 'company' && ntIsCompany(n)) return ntShowCompany(box, n);
  box.innerHTML = '<div class="text-sm text-slate-500 py-10 text-center">불러오는 중…</div>';
  let pg;
  try { pg = await ntApi('page?id=' + id); } catch (e) { if (tok === NT.showTok) box.innerHTML = `<div class="text-sm text-rose-300 py-10 text-center">${esc(e.message)}</div>`; return; }
  if (NT.sel[scope] !== id || tok !== NT.showTok) return;   // 그사이 다른 페이지를 눌렀으면 이 결과는 버림
  ntDestroyEditor(); ntClearOtherPages(scope);
  const co = scope === 'company' ? ntCompanyOf(id) : null;
  box.innerHTML = `${ntCrumbs(scope, id)}
    ${co ? ntCompanyStrip(co) : ''}
    ${pg.cover ? `<div class="-ml-5 -mr-5 sm:-ml-16 sm:-mr-10 -mt-2 mb-4 h-36 bg-cover bg-center rounded-t-xl" style="background-image:url('${esc(pg.cover)}')"></div>` : ''}
    <div class="flex items-start gap-3 mt-2">
      ${pg.icon ? `<span class="text-3xl leading-none mt-1">${esc(pg.icon)}</span>` : ''}
      <input id="nt-title" class="nt-title" value="${esc(pg.title)}" placeholder="제목 없음" ${NT.canEdit ? '' : 'readonly'} oninput="ntTitleChanged(this.value)">
    </div>
    <div class="flex flex-wrap items-center gap-2 mt-2 text-[11px] text-slate-500">
      ${pg.title !== undefined ? ntTags(pg.title) : ''}
      <span>수정 ${esc(ntFmtDate(pg.updated_at))}${pg.updated_by && pg.updated_by !== 'notion' ? ' · ' + esc(pg.updated_by) : (pg.source === 'notion' ? ' · Notion에서 옮김' : '')}</span>
      <span id="nt-chg-note" class="text-blue-300/80"></span>${methBtn('chg')}
      <span id="nt-save" class="ml-auto"></span>
      ${ntActions(scope, id)}
    </div>
    ${NT.canEdit ? `<div class="mt-2 text-[10.5px] text-slate-500 leading-relaxed">✏️ <b class="text-slate-400">/</b> 블록 추가 · <b class="text-slate-400">Enter</b> 새 줄 · <b class="text-slate-400">Tab / Shift+Tab</b> 들여쓰기·내어쓰기 · 줄 왼쪽 <b class="text-slate-400">＋</b> 아래에 줄 추가 · <b class="text-slate-400">⋮⋮</b> 끌어서 옮기기·클릭하면 삭제/복제/전환/색상 · <b class="text-slate-400">Ctrl+Shift+↑↓</b> 줄 이동 · <b class="text-slate-400">Ctrl+D</b> 복제 · <b class="text-slate-400">"- " "1. " "[] " "> " "# "</b> 자동 서식</div>` : ''}
    ${scope === 'market' ? '<div id="nt-days" class="flex flex-wrap gap-1.5 mt-3"></div>' : ''}
    ${ntChildChips(scope, id)}
    <div id="nt-ed" class="mt-4 ${NT.canEdit ? '' : 'ne-ro'}"></div>`;
  ntMountEditor(box.querySelector('#nt-ed'), pg);
  if (scope === 'market') ntDayChips();
  if (scope === 'company' && NT.canEdit) ntFeedPrevQuarter(pg);
}
// 분기 실적 페이지: 직전 분기 페이지의 NTM PE·시가총액을 읽어 편집기에 넘김 → "…, +x.x% QoQ" 자동 계산
async function ntFeedPrevQuarter(pg) {
  const n = ntNode(pg.id), par = n && ntNode(n.parent_id);
  if (!par || !/^earnings$/i.test((par.title || '').trim())) return;
  const k = ntQKey(pg.title); if (k == null) return;
  const sib = d => ntKids(par.id).find(x => x.id !== pg.id && ntQKey(x.title) === k - d);
  const prevQ = sib(1), prevY = sib(4);
  if (!prevQ && !prevY) return;
  try {
    const [pq, py] = await Promise.all([prevQ ? ntApi('page?id=' + prevQ.id) : null, prevY ? ntApi('page?id=' + prevY.id) : null]);
    if (NT.cur?.id !== pg.id || !NT.ed) return;
    const eq = pq ? ntParseEarnings(pq.html) : null, ey = py ? ntParseEarnings(py.html) : null;
    if (eq && NT.ed.setPrevMetrics && (isNum(eq.ntmPE) || isNum(eq.mktCap))) NT.ed.setPrevMetrics({ ntmPE: eq.ntmPE, mktCap: eq.mktCap });
    const toMap = e => e ? Object.fromEntries(e.items.filter(i => isNum(i.v) && !i.range).map(i => [i.key, { v: i.v, unit: i.unit, isMn: i.isMn }])) : null;
    const ry = ntRefIndex(ey), rq = ntRefIndex(eq);
    if (NT.ed.setChangeRefs) NT.ed.setChangeRefs({ parse: ntParseLine, skip: NT_SKIP_SEC, yoy: toMap(ey), qoq: toMap(eq),
      find: (kind, secs, parents, name, cur) => ntFindRef(kind === 'YoY' ? ry : rq, secs, parents, name, cur) });
    const note = $('nt-chg-note');
    if (note) note.textContent = `자동 계산 기준 — YoY: ${prevY ? ntQLabel(k - 4) : '1년 전 페이지 없음'} · QoQ: ${prevQ ? ntQLabel(k - 1) : '직전 분기 페이지 없음'}`;
  } catch (e) {}
}
function ntCrumbs(scope, id) {
  const p = ntPath(id);
  return `<div class="flex flex-wrap items-center gap-1 text-[11px] text-slate-500">${p.map((n, i) => `<button onclick="ntSelect('${scope}','${n.id}')" class="hover:text-white ${i === p.length - 1 ? 'text-slate-300' : ''}">${esc(ntShortTitle(n.title) || '제목 없음')}</button>`).join('<span>/</span>')}</div>`;
}
function ntActions(scope, id) {
  const btn = (fn, label, cls = '') => `<button onclick="${fn}" class="px-2 py-1 rounded-md border border-slate-700 text-slate-300 hover:text-white hover:border-slate-500 ${cls}">${label}</button>`;
  const notion = ntNode(id) && /^[0-9a-f]{32}$/.test(id) ? '' : '';
  let h = '';
  if (NT.canEdit) {
    if (scope === 'market') h += btn(`ntAddDay()`, '＋ 오늘 시황 추가', 'border-blue-600/60 text-blue-300');
    { const n = ntNode(id), par = n && ntNode(n.parent_id); if (scope === 'company' && par && /^earnings$/i.test((par.title || '').trim()) && ntQKey(n.title) != null) h += btn(`ntAiConcall('${id}')`, '🤖 컨콜 정리 추가', 'border-violet-600/60 text-violet-300'); }
    h += btn(`ntAddChild('${scope}','${id}')`, '＋ 하위 페이지') + btn(`ntMove('${id}')`, '이동') + btn(`ntRevisions('${id}')`, '이전 버전') + btn(`ntDelete('${scope}','${id}')`, '삭제', 'hover:border-rose-500 hover:text-rose-300');
  }
  return h + notion;
}
function ntChildChips(scope, id) {
  const k = ntKids(id); if (!k.length) return '';
  return `<div class="flex flex-wrap gap-1.5 mt-4">${k.map(n => `<button onclick="ntSelect('${scope}','${n.id}')" class="nt-chip">${esc(n.icon || (ntKids(n.id).length ? '📁' : '📄'))} ${esc(ntShortTitle(n.title) || '제목 없음')} ${ntTags(n.title)}</button>`).join('')}</div>`;
}
function ntMountEditor(el, pg) {
  if (typeof NoteEditor === 'undefined') { el.innerHTML = '<div class="text-rose-300 text-sm">편집기를 불러오지 못했습니다(새로고침)</div>'; return; }
  NT.cur = { id: pg.id, rev: pg.rev, dirty: false, saving: false, title: pg.title };
  NT.ed = NoteEditor.create(el, {
    html: pg.html || '', editable: NT.canEdit,
    upload: NT.canEdit ? ntUpload : null,
    // 기업 개요(개요 페이지와 그 하위)는 붙여넣은 형식 그대로 — 줄마다 자동 나누기 안 함
    splitPaste: !ntPath(pg.id).some(n => /^(개요|overview)$/i.test((n.title || '').trim())),
    onUpdate: () => { if (!NT.cur) return; NT.cur.dirty = true; ntSaveState('편집 중…'); clearTimeout(NT.saveT); NT.saveT = setTimeout(ntSave, 1500); },
    onSave: () => { clearTimeout(NT.saveT); ntSave(); },
  });
  el.addEventListener('click', e => {
    const a = e.target.closest('a[href^="#note/"]'); if (!a) return;
    e.preventDefault(); const id = a.getAttribute('href').slice(6); if (ntNode(id)) ntGo(id);
  });
}
async function ntUpload(file) {
  const r = await fetch('/api/notes/file', { method: 'POST', headers: { 'Content-Type': file.type, 'X-File-Name': encodeURIComponent(file.name || 'image') }, body: file });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.message || j.error || ('HTTP ' + r.status));
  return j.url;
}
function ntSaveState(t, cls = '') { const s = $('nt-save'); if (s) { s.textContent = t; s.className = 'ml-auto ' + cls; } }
function ntTitleChanged(v) {
  if (!NT.cur) return;
  NT.cur.title = v; NT.cur.dirty = true; ntSaveState('편집 중…');
  clearTimeout(NT.saveT); NT.saveT = setTimeout(ntSave, 1200);
}
async function ntSave(force = false) {
  const c = NT.cur; if (!c || !NT.ed || !NT.canEdit) return;
  if (c.saving) { c.again = true; return; }
  c.saving = true; c.dirty = false; ntSaveState('저장 중…', 'text-slate-400');
  const html = NT.ed.getHTML(); const title = c.title;
  try {
    const j = await ntApi('page', { method: 'PUT', body: JSON.stringify({ id: c.id, title, html, rev: c.rev, force }) });
    c.rev = j.rev; ntDropCaches(); ntSaveState('저장됨 ' + new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }), 'text-emerald-400/80');
    const n = ntNode(c.id); if (n && n.title !== title) { n.title = title; ['market', 'company'].forEach(ntDrawTree); }
  } catch (e) {
    c.dirty = true;
    if (e.status === 409) {
      c.saving = false;
      if (confirm('이 페이지가 다른 창(또는 다른 기기)에서 먼저 수정됐습니다.\n\n[확인] 지금 내 화면의 내용으로 덮어쓰기\n[취소] 최신 내용 다시 불러오기(내 변경은 버림)')) return ntSave(true);
      c.dirty = false; const scope = ntScopeOf(c.id); return ntShow(scope, c.id);
    }
    ntSaveState('저장 실패: ' + e.message + ' (자동 재시도)', 'text-rose-400');
    clearTimeout(NT.saveT); NT.saveT = setTimeout(ntSave, 5000);
  } finally { c.saving = false; if (c.again) { c.again = false; ntSave(); } }
}
addEventListener('beforeunload', e => {
  if (NT.cur?.dirty && NT.ed) {
    try { fetch('/api/notes/page', { method: 'PUT', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: NT.cur.id, title: NT.cur.title, html: NT.ed.getHTML(), rev: NT.cur.rev }) }); } catch (x) {}
    e.preventDefault(); e.returnValue = '';
  }
});

// ------------------------------------------------------------------ 트리 조작
async function ntAddChild(scope, parentId) {
  const root = scope === 'market' ? ntMrRoot() : ntCoRoot();
  const pid = parentId || root?.id || null;
  const pn = ntNode(pid);
  let title, children = [], html = '';
  if (scope === 'company' && pn && pn.id === root?.id) title = prompt('새 섹터·폴더 이름', '');
  else if (scope === 'company' && pn && ntPath(pid).length === 2) {
    title = prompt('새 기업 이름 — 형식: 회사명 (티커 US)\n예: Semtech Corporation (SMTC US)', '');
    if (title && NT_RE_TICKER.test(title)) children = ['개요', 'Earnings', 'News Flow'];
  } else if (scope === 'company' && pn && /^earnings$/i.test(pn.title || '')) return ntAddQuarter(pid);
  else title = prompt('새 페이지 제목', scope === 'market' ? ntSuggestMrTitle(pid) : '');
  if (!title) return;
  try {
    const j = await ntPost('node', { op: 'create', parent_id: pid, title, html });
    if (scope === 'company' && !children.length && NT_RE_TICKER.test(title)) children = ['개요', 'Earnings', 'News Flow'];   // 어느 위치에 만들든 기업이면 기본 하위 페이지
    for (const c of children) await ntPost('node', { op: 'create', parent_id: j.id, title: c });
    ntDropCaches(); await ntLoadTree(true);
    if (pid) NT.open.add(pid);
    NT.sel[scope] = j.id; ntDrawTree(scope); ntShow(scope, j.id);
  } catch (e) { alert('만들지 못했습니다: ' + e.message); }
}
function ntSuggestMrTitle(pid) {
  const d = new Date(Date.now() + 9 * 3600e3);
  const y = d.getUTCFullYear(), m = d.getUTCMonth() + 1, wk = Math.ceil((d.getUTCDate() + new Date(Date.UTC(y, m - 1, 1)).getUTCDay()) / 7);
  const depth = ntPath(pid).length;
  if (depth === 1) return String(y);
  if (depth === 2) return `${m}월`;
  return `${y}년 ${m}월 ${['첫째', '둘째', '셋째', '넷째', '다섯째', '여섯째'][wk - 1] || wk + '번째'} 주`;
}
async function ntDelete(scope, id) {
  const n = ntNode(id); const cnt = (function c(x) { return 1 + ntKids(x).reduce((a, k) => a + c(k.id), 0); })(id);
  if (!confirm(`"${ntShortTitle(n?.title)}"${cnt > 1 ? ` 및 하위 페이지 ${cnt - 1}개` : ''}를 휴지통으로 옮길까요?\n(07-0 통합 화면의 휴지통에서 되살릴 수 있습니다)`)) return;
  await ntFlush(); NT.cur = null;
  try { await ntPost('node', { op: 'delete', id }); } catch (e) { return alert(e.message); }
  const parent = n?.parent_id; ntDropCaches(); await ntLoadTree(true);
  NT.sel[scope] = parent && ntNode(parent) ? parent : null; ntRenderSplit(scope);
}
function ntModal(title, inner) {
  ntCloseModal();
  const el = document.createElement('div'); el.id = 'nt-modal';
  el.className = 'fixed inset-0 z-[70] bg-black/60 flex items-start justify-center p-4 pt-[8vh]';
  el.innerHTML = `<div class="w-full max-w-2xl bg-terminal-panel border border-terminal-border rounded-2xl shadow-2xl flex flex-col max-h-[84vh]">
    <div class="flex items-center justify-between px-5 py-3 border-b border-terminal-border"><div class="font-bold text-white text-sm">${title}</div><button onclick="ntCloseModal()" class="text-slate-400 hover:text-white text-lg">✕</button></div>
    <div class="p-5 overflow-y-auto" id="nt-modal-body">${inner}</div></div>`;
  el.addEventListener('mousedown', e => { if (e.target === el) ntCloseModal(); });
  document.body.appendChild(el);
}
function ntCloseModal() { const m = $('nt-modal'); if (m) { m.querySelectorAll('.nt-prev').forEach(x => x._ed?.destroy?.()); m.remove(); } }
function ntMove(id) {
  ntModal('페이지 이동 — 옮길 위치(상위 페이지)를 고르세요', `<input id="nt-mv-q" oninput="ntMoveList('${id}')" placeholder="위치 찾기" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white outline-none focus:border-blue-500 mb-3"><div id="nt-mv-list" class="space-y-0.5 text-sm"></div>`);
  ntMoveList(id); $('nt-mv-q').focus();
}
function ntMoveList(id) {
  const q = ($('nt-mv-q')?.value || '').trim().toLowerCase();
  const bad = new Set(); (function c(x) { bad.add(x); ntKids(x).forEach(k => c(k.id)); })(id);
  const out = [];
  (function walk(pid, d) { for (const n of ntKids(pid)) { if (bad.has(n.id)) continue; if (!q || (n.title || '').toLowerCase().includes(q)) out.push([n, d]); if (d < 4 || q) walk(n.id, d + 1); } })('', 0);
  $('nt-mv-list').innerHTML = out.slice(0, 300).map(([n, d]) => `<button onclick="ntDoMove('${id}','${n.id}')" class="block w-full text-left px-2 py-1.5 rounded hover:bg-slate-800 text-slate-200" style="padding-left:${8 + (q ? 0 : d * 16)}px">${q ? `<span class="text-[10px] text-slate-500">${esc(ntPath(n.id).slice(0, -1).map(p => ntShortTitle(p.title)).join(' › '))}</span> ` : ''}${esc(n.title)}</button>`).join('') || '<div class="text-slate-500 text-xs">없음</div>';
}
async function ntDoMove(id, parentId) {
  try { await ntPost('node', { op: 'move', id, parent_id: parentId }); } catch (e) { return alert(e.message); }
  ntCloseModal(); ntDropCaches(); await ntLoadTree(true); const s = ntScopeOf(id); NT.sel[s] = id; ntPath(id).forEach(n => NT.open.add(n.id));
  if (currentSub.tab6 === s) { ntDrawTree(s); ntShow(s, id); } else ntGo(id);
}
async function ntRevisions(id) {
  await ntFlush();
  ntModal('이전 버전 (10분 단위 보관, 최근 40개)', '<div class="text-slate-500 text-sm">불러오는 중…</div>');
  try {
    const j = await ntPost('node', { op: 'revisions', id });
    $('nt-modal-body').innerHTML = j.revisions.length ? `<div class="space-y-1">${j.revisions.map(r => `<button onclick="ntPreviewRev('${id}', ${r.rev})" class="w-full flex justify-between px-3 py-2 rounded-lg hover:bg-slate-800 text-sm text-slate-200"><span>${esc(r.title || '')}</span><span class="text-xs text-slate-500 font-mono">${esc(ntFmtDate(r.saved_at))} · ${esc(r.saved_by || '')} · ${Math.round((r.size || 0) / 1024)}KB</span></button>`).join('')}</div><div id="nt-rev-view" class="mt-4"></div>` : '<div class="text-slate-500 text-sm">저장된 이전 버전이 없습니다</div>';
  } catch (e) { $('nt-modal-body').innerHTML = `<div class="text-rose-300 text-sm">${esc(e.message)}</div>`; }
}
async function ntPreviewRev(id, rev) {
  const r = await ntPost('node', { op: 'revision', id, rev });
  const v = $('nt-rev-view');
  v.innerHTML = `<div class="flex items-center justify-between mb-2"><div class="text-xs text-slate-400">${esc(ntFmtDate(r.saved_at))} 버전 미리보기</div>${NT.canEdit ? `<button id="nt-rev-restore" class="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold">이 버전으로 되돌리기</button>` : ''}</div><div class="nt-prev ne-ro border border-slate-800 rounded-xl p-4 max-h-[50vh] overflow-y-auto"></div>`;
  const box = v.querySelector('.nt-prev'); box._ed = NoteEditor.create(box, { html: r.html, editable: false });
  const b = $('nt-rev-restore'); if (b) b.onclick = () => { if (NT.ed && NT.cur?.id === id) { NT.ed.commands.setContent(r.html, { emitUpdate: true }); NT.cur.dirty = true; ntSave(); } ntCloseModal(); };
}

// ------------------------------------------------------------------ Market Review 도우미
function ntDayChips() {
  const box = $('nt-days'); const ed = $('nt-ed'); if (!box || !ed) return;
  const marks = [...ed.querySelectorAll('.ne-doc > p, .ne-doc > h1, .ne-doc > h2, .ne-doc > h3')].filter(p => /Market Review\s*[-–]\s*\d{4}년\s*\d{1,2}월\s*\d{1,2}일/.test(p.textContent));
  box.innerHTML = marks.map((p, i) => { p.classList.add('nt-day-target'); const m = p.textContent.match(/(\d{1,2})월\s*(\d{1,2})일\s*(\([^)]*\))?/); return `<button data-i="${i}" class="nt-chip">📅 ${esc(m ? `${m[1]}/${m[2]} ${m[3] || ''}` : '날짜')}</button>`; }).join('');
  box.onclick = e => { const b = e.target.closest('[data-i]'); if (b) marks[+b.dataset.i].scrollIntoView({ behavior: 'smooth', block: 'start' }); };
}
async function ntMarketLines() {
  try { if (typeof MACRO !== 'undefined' && !MACRO) MACRO = await fetch('data/macro.json?ts=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null); } catch (e) {}
  const B = typeof benchmarkData !== 'undefined' ? benchmarkData : {};
  const M = Object.fromEntries(((typeof MACRO !== 'undefined' && MACRO?.items) || []).map(x => [x.key, x]));
  const pc = v => isNum(v) ? `${v > 0 ? '+' : ''}${v.toFixed(2)}%` : '';
  const n = (v, d) => isNum(v) ? v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : '';
  const lines = [];
  [['DJI', 'DOW'], ['SP500', 'S&P500'], ['NDX', 'Nasdaq100'], ['RUT', 'Russell2000']].forEach(([k, l]) => { const b = B[k]; if (b && isNum(b.level)) lines.push(`${l} ${pc(b.r1D)} (${n(b.level, 0)}p)`); });
  const px = (k, l, fmt) => { const x = M[k]; if (x && isNum(x.last)) lines.push(`${l} ${pc(x.chg?.r1D)} (${fmt(x.last)})`); };
  px('WTI', 'WTI', v => '$' + n(v, 1)); px('GOLD', '금', v => '$' + n(v, 0)); px('DXY', 'DXY', v => n(v, 2) + 'p');
  px('EURUSD', 'EUR', v => n(v, 4)); px('USDJPY', 'JPY', v => n(v, 1)); px('USDKRW', 'KRW', v => n(v, 0));
  [['UST2Y', '2y 금리'], ['UST10Y', '10y 금리']].forEach(([k, l]) => { const x = M[k]; if (x && isNum(x.last)) lines.push(`${l} ${isNum(x.chg?.r1D) ? (x.chg.r1D > 0 ? '+' : '') + x.chg.r1D.toFixed(2) + 'bp' : ''} (${x.last.toFixed(2)}%)`); });
  return lines;
}
async function ntAddDay() {
  if (!NT.ed) return;
  const d = new Date(Date.now() + 9 * 3600e3);
  const label = `Market Review - ${d.getUTCFullYear()}년 ${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일 (${'일월화수목금토'[d.getUTCDay()]})`;
  const lines = await ntMarketLines();
  const sec = t => `<p><strong>[${t}]</strong></p>`;
  const html = `<p></p><p><strong>${esc(label)}</strong></p>${sec('시장 변동')}<p>${lines.map(esc).join('<br>') || '&nbsp;'}</p>${sec('경제지표')}<ul><li><p></p></li></ul>${sec('Macro 이슈')}<ol><li><p>시황</p><ol><li><p></p></li></ol></li></ol>${sec('Company 이슈')}<ol><li><p>[티커 US]</p><ol><li><p></p></li></ol></li></ol>${sec('View')}<ol><li><p></p></li></ol>`;
  NT.ed.chain().focus('end').insertContent(html).run();
  setTimeout(ntDayChips, 50);
  const marks = document.querySelectorAll('.nt-day-target'); marks[marks.length - 1]?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ------------------------------------------------------------------ 실적 숫자 읽기
function ntParseLine(s) {
  s = String(s || '').replace(/\s+/g, ' ').trim();
  const m = s.match(/^(.+?)\s+(-?\$?\s?-?[\d,]*\.?\d+(?:\s*[~～\-–]\s*\$?[\d,]*\.?\d+)?\s*(?:[KMBT](?![a-z])|조|억)?\s*(?:%|x|bp|배)?)(?=\s*(?:,|\(|$|\s(?:YoY|QoQ)))(.*)$/i);
  if (!m) return null;
  const name = m[1].replace(/[:：]\s*$/, '').trim();
  if (!name || /^[\d$.,%\s-]+$/.test(name)) return null;
  const raw = m[2].trim(); const rest = m[3] || '';
  const unit = /%/.test(raw) ? '%' : /bp/i.test(raw) ? 'bp' : /x|배/i.test(raw) ? 'x' : /\$/.test(raw) ? '$' : '';
  const nums = raw.replace(/\$/g, '').match(/-?[\d,]*\.?\d+/g).map(x => parseFloat(x.replace(/,/g, '')));
  let v = nums.length > 1 && /[~～]/.test(raw) ? (nums[0] + Math.abs(nums[1])) / 2 : nums[0];
  if (/^-|\s-|\$-/.test(raw) && v > 0) v = -v;
  const suf = (raw.match(/([KMBT]|조|억)(?![a-z])/i) || [])[1];
  let scale = 1, money = unit === '$';
  if (suf) { const S = { K: 1e-3, M: 1, B: 1e3, T: 1e6 }[suf.toUpperCase()]; if (S) scale = S; }
  const isMn = money && !!suf;           // 금액(백만 달러 환산)인지, 주당 금액(EPS 등)인지
  const yoy = ntParseChg(rest, 'YoY'), qoq = ntParseChg(rest, 'QoQ');
  const cm = rest.match(/컨센서스\s*\(([^)]*)\)\s*(?:[+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|bp)\s*)?(상회|하회|부합)?/) || rest.match(/컨센서스\s*(상회|하회|부합)/);
  let cons = null, consTxt = '', beat = '';
  if (cm) {
    if (cm.length === 3) { consTxt = cm[1]; beat = cm[2] || ''; const c = ntParseLine('x ' + cm[1]); if (c) cons = c.v; }
    else beat = cm[1];
  }
  return { name, raw, unit, v: isMn ? v * scale : v, isMn, range: nums.length > 1 && /[~～]/.test(raw), yoy, qoq, cons, consTxt, beat };
}
function ntParseChg(rest, kw) {
  const m = rest.match(new RegExp(`([+-]?[\\d,]*\\.?\\d+)\\s*(%|bp|%p)\\s*${kw}`, 'i'));
  if (m) return { v: parseFloat(m[1].replace(/,/g, '')), u: /bp/i.test(m[2]) ? 'bp' : m[2] === '%p' ? '%p' : '%' };
  const t = rest.match(new RegExp(`(흑전|적전|적지|흑지|적확|적감|흑자전환|적자전환|적자지속|흑자지속|적자확대|적자축소|턴어라운드)\\s*${kw}`));
  return t ? { t: t[1] } : null;
}
// 섹션 제목 정규화: 분기 표시('4Q', 'Q4 FY26')·'재무제표'·'실적 요약' 같은 감싸는 제목은 빼고 비교
const NT_WRAP_SEC = /^(재무제표|실적\s*요약|요약|주요\s*실적|(?:FY\s*)?\d{2,4}\s*년?\s*\d?\s*(?:분기|Q)?.*실적\s*요약|[1-4]\s*Q(?:\s*(?:FY)?\s*'?\d{2,4})?|Q\s*[1-4](?:\s*(?:FY)?\s*'?\d{2,4})?|(?:19|20)\d{2}\s*[1-4]\s*Q|FY\s*'?\d{2,4}\s*Q?[1-4]?|\d{4}\s*년\s*\d\s*분기.*)$/i;
function ntNormSecs(path) { return path.map(x => String(x || '').replace(/[()\[\]]/g, '').replace(/\s+/g, ' ').trim()).filter(x => x && !NT_WRAP_SEC.test(x)); }
const ntNormName = s => String(s || '').toLowerCase().replace(/\([^()]*\)/g, ' ').replace(/[^a-z0-9가-힣%&]+/g, ' ').replace(/\s+/g, ' ').trim();
function ntRefIndex(e) {
  if (!e) return null;
  const items = e.items.filter(i => isNum(i.v) && !i.range).map(i => ({ v: i.v, unit: i.unit, isMn: i.isMn, secs: (i.secs || []).map(ntNormName), parents: (i.parents || []).map(ntNormName), name: ntNormName(i.name) }));
  return items;
}
// 현재 줄(섹션·상위 항목·이름)에 맞는 이전 페이지 값 찾기: 전체 경로 → 섹션 끝+이름 → 상위항목+이름 → 이름(유일할 때)
function ntFindRef(items, secs, parents, name, cur) {
  if (!items || !items.length) return null;
  // 상위 항목에 아직 숫자를 안 넣은 줄('Operating Income $K, % YoY …')은 섹션이 아니라 상위 항목으로 취급
  const metricLike = x => /YoY|QoQ|컨센서스|\$\s*[KMBT]?\s*(?:,|$)|\s%\s*(?:,|$)/.test(x);
  const nameOf = x => String(x).replace(/\s+-?\$.*$|\s*,.*$|\s+%.*$/, '').trim();
  const S = ntNormSecs(secs.filter(x => !metricLike(x))).map(ntNormName);
  const P = [...secs.filter(metricLike).map(nameOf), ...parents].map(ntNormName), N = ntNormName(name);
  const same = items.filter(i => i.name === N && (!cur || (i.unit === cur.unit && !!i.isMn === !!cur.isMn)));
  if (!same.length) return null;
  const eq = (a, b) => a.length === b.length && a.every((x, k) => x === b[k]);
  const last = S[S.length - 1] || '';
  const tries = [
    i => eq(i.secs, S) && eq(i.parents, P),
    i => (i.secs[i.secs.length - 1] || '') === last && eq(i.parents, P),
    i => (i.secs[i.secs.length - 1] || '') === last && (i.parents[i.parents.length - 1] || '') === (P[P.length - 1] || ''),
    i => (i.secs[i.secs.length - 1] || '') === last,
    i => eq(i.parents, P),
  ];
  for (let k = 0; k < tries.length; k++) { const hit = same.filter(tries[k]); if (hit.length === 1 || (hit.length > 1 && k < 4)) return hit[0]; }
  return same.length === 1 ? same[0] : null;
}
const NT_SKIP_SEC = /guidance|가이던스|conference|컨퍼런스|q&a|추가 내용|코멘트|전망/i;
function ntParseEarnings(html) {
  const doc = new DOMParser().parseFromString(html || '', 'text/html');
  const txt = doc.body.textContent || '';
  const out = { items: [], guidance: [], ntmPE: null, mktCap: null, date: '' };
  let m = txt.match(/NTM\s*P\/?E\s*[:：]?\s*([\d.,]+)\s*x/i); if (m) out.ntmPE = parseFloat(m[1].replace(/,/g, ''));
  m = txt.match(/Market\s*Cap\s*[:：]?\s*\$?\s*([\d,.]+)\s*([MBT])?/i); if (m) out.mktCap = parseFloat(m[1].replace(/,/g, '')) * ({ B: 1e3, T: 1e6 }[(m[2] || 'M').toUpperCase()] || 1);
  m = txt.match(/(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일\s*발표/); if (m) out.date = `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
  const own = li => { const p = [...li.children].find(c => c.tagName === 'P'); if (p) return p.textContent; const c = li.cloneNode(true); c.querySelectorAll('ul,ol').forEach(x => x.remove()); return c.textContent; };
  const seen = new Set();
  doc.querySelectorAll('li').forEach(li => {
    const path = [], metricParents = []; let p = li.parentElement;
    while (p && p !== doc.body) {
      if (p.tagName === 'LI') { const t = own(p).trim(); const pr = ntParseLine(t); if (pr) metricParents.unshift(pr.name); else path.unshift(t); }
      p = p.parentElement;
    }
    const line = own(li).trim(); if (!line || line.length > 260) return;
    const r = ntParseLine(line); if (!r) return;
    const secPath = ntNormSecs(path);
    r.sec = secPath.join(' › ');
    r.depth = metricParents.length;
    r.secs = secPath; r.parents = metricParents;
    r.key = [r.sec, ...metricParents, r.name].join(' › ').toLowerCase().replace(/\s+/g, ' ');
    if (path.some(x => NT_SKIP_SEC.test(x))) { if (path.some(x => /guidance|가이던스/i.test(x))) out.guidance.push(r); return; }
    if (seen.has(r.key)) return; seen.add(r.key);
    out.items.push(r);
  });
  return out;
}
function ntFmtVal(it, v = it?.v) {
  if (!isNum(v)) return '-';
  if (it.unit === '%') return v.toFixed(Math.abs(v) >= 100 ? 0 : 2) + '%';
  if (it.unit === 'x') return v.toFixed(2) + 'x';
  if (it.unit === 'bp') return v.toFixed(0) + 'bp';
  if (it.unit === '$') return it.isMn ? `${v < 0 ? '-' : ''}$${Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: Math.abs(v) >= 100 ? 0 : 1 })}M` : `${v < 0 ? '-' : ''}$${Math.abs(v).toFixed(2)}`;
  return v.toLocaleString('en-US', { maximumFractionDigits: 2 });
}
const NT_PROFIT_ITEM = /income|profit|earnings|\beps\b|\bebit(?:da)?\b|이익|손익/i, NT_NOT_PROFIT = /tax|expense|비용|세금/i;
const ntIsProfit = name => NT_PROFIT_ITEM.test(name || '') && !NT_NOT_PROFIT.test(name || '');
const NT_GOOD_T = /흑|적감|적자축소|턴어라운드/;
const ntTagHtml = (t, title = '') => `<span class="${NT_GOOD_T.test(t) ? 'nt-up' : 'nt-dn'}"${title ? ` title="${title}"` : ''}>${esc(t)}${title ? '<sup>*</sup>' : ''}</span>`;
function ntChgHtml(it, cur, prev, reported) {
  // 직접 계산(이전 분기 페이지가 있을 때) → 없으면 본문에 적힌 수치(보고치) 사용
  if (cur && prev && isNum(cur.v) && isNum(prev.v)) {
    if (cur.unit === '%') { const d = (cur.v - prev.v) * 100; return ntSigned(d, 'bp', 0); }
    if (cur.unit === 'x') return ntSigned(cur.v - prev.v, 'x', 2);
    if (ntIsProfit(it && it.name || cur.name)) {   // 이익 항목: 흑전·적전·적확·적감
      if (prev.v < 0 && cur.v > 0) return ntTagHtml('흑전');
      if (prev.v > 0 && cur.v < 0) return ntTagHtml('적전');
      if (prev.v < 0 && cur.v < 0) return Math.abs(cur.v) > Math.abs(prev.v) ? ntTagHtml('적확') : Math.abs(cur.v) < Math.abs(prev.v) ? ntTagHtml('적감') : '<span class="nt-mu">적지</span>';
      if (prev.v > 0) return ntSigned((cur.v / prev.v - 1) * 100, '%', 1);
      return '<span class="nt-mu">-</span>';
    }
    if (prev.v) return ntSigned((cur.v - prev.v) / Math.abs(prev.v) * 100, '%', 1);   // 그 외: 실제 변동률
    return '<span class="nt-mu">-</span>';
  }
  if (reported) {
    if (reported.t) return ntTagHtml(reported.t, '본문 기재값');
    return ntSigned(reported.v, reported.u === '%p' ? 'bp' : reported.u, reported.u === 'bp' ? 0 : 1, reported.u === '%p' ? 100 : 1, true);
  }
  return '<span class="nt-mu">-</span>';
}
function ntSigned(v, u, d, mult = 1, rep = false) {
  if (!isNum(v)) return '<span class="nt-mu">-</span>';
  v *= mult;
  const cls = v > 0 ? 'nt-up' : v < 0 ? 'nt-dn' : 'nt-mu';
  return `<span class="${cls} font-num"${rep ? ' title="본문 기재값(이전 분기 페이지 없음)"' : ''}>${v > 0 ? '+' : ''}${v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })}${u}${rep ? '<sup>*</sup>' : ''}</span>`;
}

// ------------------------------------------------------------------ 기업 화면
function ntCompanyStrip(co) {
  const t = ntTicker(co); const s = ntStock(t);
  return `<div class="flex flex-wrap items-center gap-2 mt-2 text-[11px]"><button onclick="ntSelect('company','${co.id}')" class="nt-chip">🏢 ${esc(ntShortTitle(co.title))} <b class="font-mono text-blue-300">${esc(t)}</b></button>${s ? `<span class="text-slate-400">${isNum(s.price) ? '$' + s.price.toFixed(2) : ''} ${typeof fmtPctHtml === 'function' ? fmtPctHtml(s.r1D) : ''}</span>` : ''}</div>`;
}
function ntStock(t) { if (!t || typeof findStock !== 'function') return null; return findStock(t) || findStock(t.replace('.', '-')) || findStock(t.replace('-', '.')) || null; }
function ntOpenDeepDive(t) { const sel = $('deepdive-ticker-select'); if (sel) { if (![...sel.options].some(o => o.value === t)) sel.add(new Option(t, t)); sel.value = t; } switchTab('tab4'); }
// ---------------------------------------------------------------- EPS 추정치 (Yahoo 컨센서스 일별 기록, Bloomberg EEG 비슷하게)
const NT_EST = {}, NT_EST_LBL = { '0q': '이번 분기', '+1q': '다음 분기', '0y': '올해', '+1y': '내년' };
async function ntRenderEst(body, co, t) {
  if (!t) { body.innerHTML = '<div class="text-sm text-slate-500 py-8 text-center">티커가 없는 기업입니다</div>'; return; }
  body.innerHTML = '<div class="text-sm text-slate-500 py-8 text-center">EPS 추정치 기록 불러오는 중…</div>';
  const tok = NT.showTok;
  if (!NT_EST[t]) { try { NT_EST[t] = await (await fetch('/api/notes/est?t=' + encodeURIComponent(t), { cache: 'no-cache' })).json(); } catch (e) { NT_EST[t] = { rows: [] }; } }
  try { if (typeof loadHist === 'function') await loadHist(t); } catch (e) {}
  if (tok !== NT.showTok) return;
  const rows = (NT_EST[t].rows || []).filter(r => isNum(r.eps));
  if (!rows.length) { body.innerHTML = `<div class="text-sm text-slate-500 py-8 text-center">아직 쌓인 추정치 기록이 없습니다.<br><span class="text-xs">매 영업일 빌드 때 Yahoo 컨센서스를 저장합니다(처음엔 7·30·60·90일 전 값 4개로 시작).</span></div>`; return; }
  const by = {}; rows.forEach(r => (by[r.pend] = by[r.pend] || []).push(r));
  const lastDay = rows.reduce((m, r) => r.src === 'snap' && r.d > m ? r.d : m, '');
  const cur = Object.entries(by).map(([pend, rs]) => ({ pend, rs, last: rs[rs.length - 1] })).filter(x => x.rs.some(r => r.d === lastDay)).sort((a, b) => a.pend.localeCompare(b.pend));
  const all = Object.keys(by).sort();
  const key = co.id + ':est';
  let pend = NT.coTab[key] && by[NT.coTab[key]] ? NT.coTab[key] : (cur.find(x => x.last.label === '0q') || cur[0] || { pend: all[all.length - 1] }).pend;
  NT.coTab[key] = pend;
  const lbl = p => { const l = (by[p].slice().reverse().find(r => r.label) || {}).label; return `${NT_EST_LBL[l] || (p[0] === 'Y' ? '지난 회계연도' : '지난 분기')} · ${p.slice(2, 9)} 종료`; };
  const R = by[pend], last = R[R.length - 1];
  const H = (typeof HIST !== 'undefined' && HIST[t]) || null;
  const d0 = R[0].d, d1 = R[R.length - 1].d > (H?.d?.[H.d.length - 1] || '') ? R[R.length - 1].d : (H?.d?.[H.d.length - 1] || R[R.length - 1].d);
  const PX = H ? H.d.map((d, i) => [d, H.c[i]]).filter(([d, c]) => d >= d0 && isNum(c)) : [];
  const W = 900, Hh = 260, pl = 50, pr = 56, pt = 12, pb = 26, X0 = Date.parse(d0), X1 = Math.max(Date.parse(d1), X0 + 864e5 * 7);
  const x = d => pl + (Date.parse(d) - X0) / (X1 - X0) * (W - pl - pr);
  const ev = R.map(r => r.eps), elo = Math.min(...ev), ehi = Math.max(...ev), ep = (ehi - elo) * 0.15 || Math.abs(ehi) * 0.05 || 0.1;
  const ey = v => pt + (ehi + ep - v) / ((ehi - elo) + 2 * ep) * (Hh - pt - pb);
  const pv = PX.map(p => p[1]), plo = Math.min(...pv), phi = Math.max(...pv), py = v => pt + (phi - v) / ((phi - plo) || 1) * (Hh - pt - pb);
  // 계단식(추정치는 바뀔 때까지 유지)
  let step = ''; R.forEach((r, i) => { const X = x(r.d).toFixed(1), Y = ey(r.eps).toFixed(1); step += i ? `H${X}V${Y}` : `M${X} ${Y}`; }); step += `H${x(d1).toFixed(1)}`;
  const pxLine = PX.length > 1 ? `<polyline points="${PX.map(([d, c]) => `${x(d).toFixed(1)},${py(c).toFixed(1)}`).join(' ')}" fill="none" stroke="#e2e8f0" stroke-width="1.2" opacity="0.85"/>` : '';
  const ticks = [0, 0.5, 1].map(f => { const v = elo - ep + f * ((ehi - elo) + 2 * ep); return `<text x="${pl - 6}" y="${ey(v) + 3}" text-anchor="end" font-size="10" fill="#f87171">${v.toFixed(2)}</text><line x1="${pl}" x2="${W - pr}" y1="${ey(v)}" y2="${ey(v)}" stroke="#1e293b"/>`; }).join('')
    + (PX.length ? [0, 0.5, 1].map(f => { const v = plo + f * (phi - plo); return `<text x="${W - pr + 6}" y="${py(v) + 3}" font-size="10" fill="#94a3b8">${v.toFixed(0)}</text>`; }).join('') : '');
  const mons = []; { let m = ''; for (let T = X0; T <= X1; T += 864e5) { const d = new Date(T).toISOString().slice(0, 10), mm = d.slice(0, 7); if (mm !== m && d.slice(8) <= '07') { mons.push(`<text x="${x(d)}" y="${Hh - 8}" font-size="10" fill="#64748b">${d.slice(2, 7).replace('-', '.')}</text>`); } m = mm; } }
  const dots = R.map(r => `<circle cx="${x(r.d).toFixed(1)}" cy="${ey(r.eps).toFixed(1)}" r="${r.src === 'trend' ? 3.5 : 2.2}" fill="${r.src === 'trend' ? '#0f1623' : '#ef4444'}" stroke="#ef4444" stroke-width="1.2"><title>${r.d} · EPS ${r.eps.toFixed(3)}${r.src === 'trend' ? ' (Yahoo가 준 과거 값)' : ''}${isNum(r.eps_n) ? ' · 애널리스트 ' + r.eps_n + '명' : ''}${isNum(r.up30) ? ` · 30일 상향 ${r.up30}/하향 ${r.dn30 ?? 0}` : ''}</title></circle>`).join('');
  const chg = n => { const tgt = new Date(Date.parse(last.d) - n * 864e5).toISOString().slice(0, 10); const b = R.filter(r => r.d <= tgt).pop(); return b && b.eps ? (last.eps / b.eps - 1) * 100 : null; };
  const pct = v => isNum(v) ? `<span class="${v > 0 ? 'text-lime-300' : v < 0 ? 'text-rose-300' : 'text-slate-400'}">${v > 0 ? '+' : ''}${v.toFixed(2)}%</span>` : '<span class="text-slate-600">-</span>';
  const fB = v => !isNum(v) ? '-' : Math.abs(v) >= 1e9 ? (v / 1e9).toFixed(2) + 'B' : Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : v.toFixed(0);
  const tbl = cur.map(c => { const L = c.last, rs = c.rs; const ch = n => { const tgt = new Date(Date.parse(L.d) - n * 864e5).toISOString().slice(0, 10); const b = rs.filter(r => r.d <= tgt).pop(); return b && b.eps ? (L.eps / b.eps - 1) * 100 : null; };
    return `<tr class="border-t border-slate-800 cursor-pointer hover:bg-slate-800/40 ${c.pend === pend ? 'bg-blue-950/40' : ''}" onclick="NT.coTab['${key}']='${c.pend}'; ntShowCompany($('nt-company-page'), ntNode('${co.id}'))">
      <td class="py-1.5 pr-2 text-slate-200">${NT_EST_LBL[L.label] || L.label || ''} <span class="text-slate-500 text-[10px]">${c.pend.slice(2, 9)} 종료</span></td><td class="text-right font-mono text-white">${L.eps.toFixed(3)}</td>
      <td class="text-right font-mono text-slate-400 text-[11px]">${isNum(L.eps_lo) ? L.eps_lo.toFixed(2) + '~' + L.eps_hi.toFixed(2) : '-'}</td><td class="text-right font-mono">${pct(ch(7))}</td><td class="text-right font-mono">${pct(ch(30))}</td><td class="text-right font-mono">${pct(ch(90))}</td>
      <td class="text-right font-mono text-slate-300">${fB(L.rev)}</td><td class="text-right font-mono text-[11px]"><span class="text-lime-300">▲${L.up30 ?? '-'}</span> <span class="text-rose-300">▼${L.dn30 ?? '-'}</span></td><td class="text-right font-mono text-slate-500">${L.eps_n ?? '-'}</td></tr>`; }).join('');
  body.innerHTML = `<div class="flex flex-wrap items-center gap-1.5 mb-2">${all.filter(p => by[p].length).map(p => `<button onclick="NT.coTab['${key}']='${p}'; ntShowCompany($('nt-company-page'), ntNode('${co.id}'))" class="px-2.5 py-1 rounded-lg text-xs ${p === pend ? 'bg-blue-600 text-white' : 'bg-slate-900 border border-slate-800 text-slate-300 hover:border-blue-600'}">${esc(lbl(p))}</button>`).join('')}</div>
    <div class="flex flex-wrap items-baseline gap-3 text-sm"><span class="text-slate-400">${esc(lbl(pend))} EPS 컨센서스</span><span class="font-mono text-xl font-bold text-rose-400">${last.eps.toFixed(3)}</span><span class="text-xs">1주 ${pct(chg(7))} · 1개월 ${pct(chg(30))} · 3개월 ${pct(chg(90))}</span>${PX.length ? `<span class="text-xs text-slate-400">주가 <b class="text-slate-200 font-mono">${PX[PX.length - 1][1].toFixed(2)}</b></span>` : ''}</div>
    <svg viewBox="0 0 ${W} ${Hh}" class="w-full mt-2">${ticks}${pxLine}<path d="${step}" fill="none" stroke="#ef4444" stroke-width="2"/>${dots}${mons.join('')}</svg>
    <div class="flex flex-wrap gap-4 text-[11px] text-slate-500"><span style="color:#ef4444">━ EPS 컨센서스 (왼쪽 축)</span><span class="text-slate-300">━ 주가 (오른쪽 축)</span><span>○ Yahoo가 준 7·30·60·90일 전 값 · ● 매일 기록한 값</span><span>기록 시작 ${esc(R.find(r => r.src === 'snap')?.d || '-')} · 마지막 ${esc(last.d)}</span></div>
    <div class="overflow-x-auto mt-4"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">기간</th><th class="text-right font-normal">EPS</th><th class="text-right font-normal">범위</th><th class="text-right font-normal">1주</th><th class="text-right font-normal">1개월</th><th class="text-right font-normal">3개월</th><th class="text-right font-normal">매출 컨센서스</th><th class="text-right font-normal">30일 상향/하향</th><th class="text-right font-normal">애널리스트</th></tr></thead><tbody>${tbl}</tbody></table></div>
    <div class="text-[10px] text-slate-500 mt-2">출처: Yahoo Finance 컨센서스(조정 EPS, 원천·기준은 Bloomberg BEst와 다를 수 있음). 2026-12부터 매 영업일 장 마감 기준으로 쌓습니다. 기간 행을 누르면 차트가 바뀝니다.</div>`;
}
const NT_CO_TABS = [['overview', '개요'], ['table', '실적 표'], ['quarters', '분기별 실적'], ['est', 'EPS 추정치'], ['news', 'News Flow']];
function ntShowCompany(box, co) {
  NT.showTok = (NT.showTok || 0) + 1; ntClearOtherPages('company');
  const t = ntTicker(co);
  const s = ntStock(t);
  const extra = ntKids(co.id).filter(n => !/^(개요|overview|earnings|news\s*flow)$/i.test((n.title || '').trim()));
  const tab = NT.coTab[co.id] || 'table';
  const kpi = (l, v) => `<div class="bg-slate-950/60 border border-slate-800 rounded-xl px-3 py-2"><div class="text-[10px] text-slate-500">${l}</div><div class="font-num text-sm font-bold text-white">${v}</div></div>`;
  box.innerHTML = `${ntCrumbs('company', co.id)}
    <div class="flex flex-wrap items-end justify-between gap-3 mt-2">
      <div><div class="text-2xl font-bold text-white">${esc(ntShortTitle(co.title))} <span class="font-mono text-blue-300 text-lg">${esc(t)}</span></div>
      <div class="text-xs text-slate-500 mt-0.5">${esc(ntPath(co.id).slice(1, -1).map(p => ntShortTitle(p.title)).join(' › '))}</div></div>
      <div class="flex flex-wrap items-center gap-1.5 text-[11px]">${NT.canEdit ? `<button onclick="ntRenameCompany('${co.id}')" class="px-2 py-1 rounded-md border border-slate-700 text-slate-300 hover:text-white">이름 변경</button><button onclick="ntMove('${co.id}')" class="px-2 py-1 rounded-md border border-slate-700 text-slate-300 hover:text-white">이동</button><button onclick="ntDelete('company','${co.id}')" class="px-2 py-1 rounded-md border border-slate-700 text-slate-300 hover:text-rose-300">삭제</button>` : ''}${s ? `<button onclick="ntOpenDeepDive('${esc(s.ticker)}')" class="px-2 py-1 rounded-md border border-blue-700 text-blue-300">05 재무제표 보기</button>` : ''}</div>
    </div>
    ${s ? `<div class="grid grid-cols-2 sm:grid-cols-5 gap-2 mt-3">${kpi('주가', isNum(s.price) ? '$' + s.price.toFixed(2) : '-')}${kpi('1D', fmtPctHtml(s.r1D))}${kpi('YTD', fmtPctHtml(s.rYTD))}${kpi('시가총액', typeof fmtUsdBig === 'function' ? fmtUsdBig(s.mktCap) : '-')}${kpi('Fwd P/E (AlphaMining)', isNum(s.fwdPe) ? s.fwdPe.toFixed(1) + 'x' : (isNum(s.peTTM) ? s.peTTM.toFixed(1) + 'x' : '-'))}</div>` : ''}
    <div class="flex flex-wrap gap-1.5 mt-4 border-b border-slate-800 pb-2">${NT_CO_TABS.map(([k, l]) => `<button onclick="NT.coTab['${co.id}']='${k}'; ntShowCompany($('nt-company-page'), ntNode('${co.id}'))" class="px-3 py-1.5 rounded-lg text-xs font-semibold ${tab === k ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${l}</button>`).join('')}
      ${extra.map(n => `<button onclick="ntSelect('company','${n.id}')" class="px-3 py-1.5 rounded-lg text-xs text-slate-400 hover:text-white">${esc(n.title)}</button>`).join('')}</div>
    <div id="nt-co-body" class="mt-4"></div>`;
  ntDestroyEditor(); NT.cur = null;
  try { history.replaceState(null, '', `#tab6/company/${co.id}`); } catch (e) {}
  const body = $('nt-co-body');
  if (tab === 'est') return ntRenderEst(body, co, t);
  if (tab === 'news') {
    const nf = ntKids(co.id).find(n => /^news\s*flow$/i.test((n.title || '').trim()));
    if (nf) {
      const days = ntKids(nf.id).filter(n => /^\[\d{4}-\d{2}-\d{2}\]$/.test((n.title || '').trim())).sort((a, b) => b.title.localeCompare(a.title));
      NT.nfSel = NT.nfSel || {};
      const pick = NT.nfSel[co.id] && ntNode(NT.nfSel[co.id]) ? NT.nfSel[co.id] : (days[0]?.id || nf.id);
      const chip = (id, label, on) => `<button onclick="NT.nfSel['${co.id}']='${id}'; ntShowCompany($('nt-company-page'), ntNode('${co.id}'))" class="px-2.5 py-1 rounded-lg text-xs font-mono ${on ? 'bg-blue-600 text-white' : 'bg-slate-900 border border-slate-800 text-slate-300 hover:border-blue-600'}">${label}</button>`;
      body.innerHTML = `<div class="flex items-center gap-2 mb-2 text-[11px] text-slate-500"><span>📨 날짜별 뉴스 ${days.length}일</span><span>· 텔레그램 채널에 <span class="font-mono text-slate-300">#${esc(ntTicker(co))}</span> 또는 <span class="font-mono text-slate-300">$${esc(ntTicker(co))}</span>를 넣어 올리면 자동으로 쌓입니다</span></div>
        <div class="flex flex-wrap gap-1.5 mb-3 max-h-28 overflow-y-auto">${days.map(d => chip(d.id, d.title.slice(1, 11), d.id === pick)).join('')}${chip(nf.id, '메모(News Flow 본문)', nf.id === pick)}</div><div id="nt-nf-body"></div>`;
      return ntInlinePage($('nt-nf-body'), pick);
    }
  }
  if (tab === 'overview' || tab === 'news') {
    const re = tab === 'overview' ? /^(개요|overview)$/i : /^news\s*flow$/i;
    const child = ntKids(co.id).find(n => re.test((n.title || '').trim()));
    if (!child) { body.innerHTML = `<div class="text-sm text-slate-500 py-8 text-center">${tab === 'overview' ? '개요' : 'News Flow'} 페이지가 없습니다 ${NT.canEdit ? `<button onclick="ntMakeSub('${co.id}','${tab === 'overview' ? '개요' : 'News Flow'}')" class="ml-2 px-3 py-1 rounded-lg bg-blue-600 text-white text-xs">만들기</button>` : ''}</div>`; return; }
    return ntInlinePage(body, child.id);
  }
  if (tab === 'quarters') return ntRenderQuarters(body, co);
  return ntRenderCompanyTable(body, co);
}
async function ntMakeSub(coId, title) { await ntPost('node', { op: 'create', parent_id: coId, title }); ntDropCaches(); await ntLoadTree(true); ntShowCompany($('nt-company-page'), ntNode(coId)); }
async function ntRenameCompany(id) {
  const n = ntNode(id); const t = prompt('기업 이름 — 형식: 회사명 (티커 US)', n.title); if (!t) return;
  await ntPost('node', { op: 'rename', id, title: t }); n.title = t; ntDrawTree('company'); ntShowCompany($('nt-company-page'), n);
}
async function ntInlinePage(body, id) {
  body.innerHTML = '<div class="text-sm text-slate-500 py-8 text-center">불러오는 중…</div>';
  const tok = NT.showTok;
  const pg = await ntApi('page?id=' + id).catch(e => ({ error: e.message }));
  if (tok !== NT.showTok || !body.isConnected) return;
  if (pg.error) { body.innerHTML = `<div class="text-rose-300 text-sm">${esc(pg.error)}</div>`; return; }
  body.innerHTML = `<div class="flex items-center gap-2 text-[11px] text-slate-500 mb-2"><span>수정 ${esc(ntFmtDate(pg.updated_at))}</span><span id="nt-save" class="ml-auto"></span>${NT.canEdit ? `<button onclick="ntRevisions('${id}')" class="px-2 py-1 rounded-md border border-slate-700 text-slate-300 hover:text-white">이전 버전</button>` : ''}<button onclick="ntSelect('company','${id}')" class="px-2 py-1 rounded-md border border-slate-700 text-slate-300 hover:text-white">페이지로 열기</button></div>
    ${pg.cover ? `<div class="h-32 bg-cover bg-center rounded-xl mb-4" style="background-image:url('${esc(pg.cover)}')"></div>` : ''}<div id="nt-ed" class="${NT.canEdit ? '' : 'ne-ro'}"></div>`;
  ntDestroyEditor(); ntClearOtherPages('company');
  ntMountEditor(body.querySelector('#nt-ed'), pg);
}
const ntEarnFolder = co => ntKids(co.id).find(n => /^earnings$/i.test((n.title || '').trim()));
function ntQuarterPages(co) {
  const f = ntEarnFolder(co); if (!f) return [];
  return ntKids(f.id).map(n => ({ n, k: ntQKey(n.title) })).sort((a, b) => (b.k ?? -1) - (a.k ?? -1));
}
function ntRenderQuarters(body, co) {
  const qs = ntQuarterPages(co); const f = ntEarnFolder(co);
  body.innerHTML = `<div class="flex items-center justify-between mb-3"><div class="text-xs text-slate-400">분기 실적 페이지 ${qs.length}개</div>${NT.canEdit ? `<button onclick="ntAddQuarter('${f ? f.id : ''}','${co.id}')" class="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold">＋ 새 분기 실적</button>` : ''}</div>
    <div class="grid sm:grid-cols-2 gap-2">${qs.map(({ n, k }) => `<button onclick="ntSelect('company','${n.id}')" class="text-left bg-slate-950/60 border border-slate-800 hover:border-blue-600 rounded-xl px-4 py-3">
      <div class="font-mono text-sm font-bold text-white">${esc(ntQLabel(k) !== '-' ? ntQLabel(k) : ntShortTitle(n.title))}</div><div class="mt-1">${ntTags(n.title) || '<span class="text-[11px] text-slate-500">' + esc(n.title) + '</span>'}</div><div class="text-[10px] text-slate-500 mt-1">수정 ${esc(ntFmtDate(n.updated_at))}</div></button>`).join('') || '<div class="text-sm text-slate-500">아직 분기 실적 페이지가 없습니다</div>'}</div>`;
}
async function ntAddQuarter(folderId, coId) {
  let fid = folderId;
  const co = coId ? ntNode(coId) : ntCompanyOf(folderId);
  if (!fid && co) { const j = await ntPost('node', { op: 'create', parent_id: co.id, title: 'Earnings' }); fid = j.id; }
  const qs = co ? ntQuarterPages(co) : [];
  const last = qs.find(x => x.k != null);
  const next = last ? last.k + 1 : null;
  const title = prompt('새 분기 페이지 제목 — 예: 2027 4Q (Beat; 가이던스 Beat)\n(결과는 나중에 제목에서 고쳐도 됩니다)', next != null ? `${ntQLabel(next)} ()` : '');
  if (!title) return;
  let html = '';
  const useTpl = last && confirm(`직전 분기(${ntQLabel(last.k)}) 페이지의 형식(항목명·색상·구조)을 복사하고 숫자만 비울까요?\n[확인] 형식 복사  [취소] 빈 페이지`);
  if (useTpl) { try { const pg = await ntApi('page?id=' + last.n.id); html = ntQuarterTemplate(pg.html); } catch (e) {} }
  const j = await ntPost('node', { op: 'create', parent_id: fid, title, html, first: false });
  ntDropCaches(); await ntLoadTree(true); NT.open.add(fid); NT.sel.company = j.id; ntDrawTree('company'); ntShow('company', j.id);
}
function ntQuarterTemplate(html) {
  const doc = new DOMParser().parseFromString(html || '', 'text/html');
  const b = doc.body; const top = [...b.children];
  let cut = top.findIndex(el => /^(UL|OL)$/.test(el.tagName) && /재무제표|Income Statement|손익/i.test(el.textContent));
  if (cut < 0) cut = top.findIndex(el => /^(UL|OL)$/.test(el.tagName));
  if (cut >= 0) top.slice(cut + 1).forEach(el => el.remove());
  b.querySelectorAll('a[href*=".pdf"], img').forEach(el => (el.closest('p') || el).remove());
  b.querySelectorAll('li').forEach(li => {
    const p = [...li.children].find(c => c.tagName === 'P');
    if (p && /conference|컨퍼런스|콜 주요/i.test(p.textContent)) [...li.children].filter(c => c !== p).forEach(c => c.remove());
  });
  const walker = doc.createTreeWalker(b, NodeFilter.SHOW_TEXT); const ts = []; while (walker.nextNode()) ts.push(walker.currentNode);
  ts.forEach(t => { t.nodeValue = t.nodeValue.replace(/\s*,\s*[+-]?\d[\d,]*(?:\.\d+)?\s*%\s*QoQ/gi, m0 => /NTM|Market\s*Cap/i.test(t.parentElement?.closest('p,li,h1,h2,h3,h4')?.textContent || '') ? '' : m0); });
  // (Guidance) 아래 내용은 직전 분기 수치를 그대로 둔다 → 새 분기 가이던스와 비교(상향/하향)용
  const ownText = li => { const p = [...li.children].find(c => c.tagName === 'P'); return (p || li).textContent || ''; };
  const inGuidance = t => { let e = t.parentElement; while (e && e !== b) { if (e.tagName === 'LI' && /guidance|가이던스/i.test(ownText(e))) return true; e = e.parentElement; } return false; };
  ts.forEach(t => {
    if (inGuidance(t)) return;
    t.nodeValue = t.nodeValue
      .replace(/\s*[+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|bp)\s*(상회|하회|부합)(?=[\s,)]|$)/g, '')
      .replace(/^\s*[+-]?\d[\d,]*(?:\.\d+)?\s*(?:%|bp)\s*(상회|하회|부합)\s*$/, '')
      .replace(/(\d{4})\s*년\s*\d{1,2}\s*월\s*\d{1,2}\s*일\s*발표/, 'YYYY년 M월 D일 발표')
      .replace(/(\s?)[+-]?(\$?)-?[\d,]*\.?\d+(\s*[~～]\s*[\d,]*\.?\d+)?(?![\d.]*\s*Q\b)/g, (m0, sp, d) => sp + d)
      .replace(/(흑전|적전|적지|흑지|적확|적감)\s*(YoY|QoQ)/g, '% $2')
      .replace(/\s*(상회|하회|부합)(?=[\s,)]|$)/g, '');
  });
  return b.innerHTML;
}
// 기업별 분기 실적: 화면에 있던 보관본을 바로 보여주고, 서버 최신본을 매번 다시 확인해 바뀌었으면 다시 그림
const ntPagesSig = pages => pages.map(p => p.id + ':' + (p.updated_at || '') + ':' + (p.title || '') + ':' + (p.html || '').length).join('|');
async function ntCompanyQuarters(co, force, onFresh) {
  const f = ntEarnFolder(co); if (!f) return [];
  const ck = co.id, cached = NT.coCache.get(ck);
  const load = async () => {
    const j = await ntApi('bulk?parent=' + f.id);
    const sig = ntPagesSig(j.pages);
    if (cached && cached.sig === sig) return { rows: cached.rows, same: true };
    const rows = j.pages.map(p => ({ id: p.id, title: p.title, k: ntQKey(p.title), ...ntParseEarnings(p.html) })).filter(x => x.k != null).sort((a, b) => a.k - b.k);
    NT.coCache.set(ck, { rows, sig }); return { rows, same: false };
  };
  if (force || !cached) return (await load()).rows;
  load().then(r => { if (!r.same && onFresh) onFresh(); }).catch(() => {});
  return cached.rows;
}
// 저장·추가·삭제·이동 뒤에는 표 보관본을 비움
function ntDropCaches() { NT.coCache.clear(); NT.tblCache.clear(); }
async function ntRenderCompanyTable(body, co, mode) {
  mode = mode || NT.coTab[co.id + ':mode'] || 'latest';
  NT.coTab[co.id + ':mode'] = mode;
  body.innerHTML = '<div class="text-sm text-slate-500 py-8 text-center">분기 페이지의 숫자를 읽는 중…</div>';
  const redraw = () => { const b = $('nt-co-body'); if (b && NT.coTab[co.id] !== 'overview' && NT.coTab[co.id] !== 'news' && NT.coTab[co.id] !== 'quarters' && NT.sel.company === co.id) ntRenderCompanyTable(b, co, NT.coTab[co.id + ':mode']); };
  let qs; try { qs = await ntCompanyQuarters(co, mode === 'refresh', redraw); } catch (e) { body.innerHTML = `<div class="text-rose-300 text-sm">${esc(e.message)}</div>`; return; }
  if (mode === 'refresh') { mode = 'latest'; NT.coTab[co.id + ':mode'] = mode; }
  if (!qs.length) { body.innerHTML = `<div class="text-sm text-slate-500 py-8 text-center">숫자를 읽을 분기 실적 페이지가 없습니다.<br><span class="text-xs">페이지 제목에 "2027 3Q"처럼 연도·분기가 있고, 본문이 "항목 $금액, +x% YoY, 컨센서스($…) 상회" 형식이면 자동으로 표가 만들어집니다.</span></div>`; return; }
  const byK = new Map(qs.map(q => [q.k, q])); const latest = qs[qs.length - 1];
  const get = (q, key) => q?.items.find(i => i.key === key);
  // 행 순서: 최신 분기 순서 → 과거에만 있는 항목 뒤에
  const keys = []; const seen = new Set();
  [latest, ...qs.slice(0, -1).reverse()].forEach(q => q.items.forEach(i => { if (!seen.has(i.key)) { seen.add(i.key); keys.push(i); } }));
  const modeBtn = (k, l) => `<button onclick="ntRenderCompanyTable($('nt-co-body'), ntNode('${co.id}'), '${k}')" class="px-3 py-1 rounded-lg text-xs font-semibold ${mode === k ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${l}</button>`;
  const head = `<div class="flex flex-wrap items-center justify-between gap-2 mb-3"><div class="flex flex-wrap gap-1 bg-slate-950 border border-slate-800 rounded-lg p-1">${modeBtn('latest', '최신 분기 한눈에')}${modeBtn('val', '분기별 값')}${modeBtn('yoy', '분기별 YoY')}${modeBtn('qoq', '분기별 QoQ')}</div>
    <div class="flex items-center gap-2 text-[11px] text-slate-500"><span>${qs.length}개 분기 · 금액 백만 달러, 마진은 bp 변화</span>${methBtn('cotable')}<button onclick="ntRenderCompanyTable($('nt-co-body'), ntNode('${co.id}'), 'refresh')" class="px-2 py-1 rounded-md border border-slate-700 text-slate-300 hover:text-white">다시 읽기</button></div></div>`;
  const secRow = (sec, cols) => `<tr class="bg-slate-900/70"><td colspan="${cols}" class="sticky-col py-1.5 px-3 text-[10px] font-bold text-slate-400 uppercase tracking-wide">${esc(sec || '기타')}</td></tr>`;
  const info = `<div class="grid grid-cols-2 sm:grid-cols-4 gap-2 mb-3">${[['분기', ntQLabel(latest.k)], ['발표일', latest.date || '-'], ['NTM P/E', isNum(latest.ntmPE) ? latest.ntmPE.toFixed(2) + 'x' : '-'], ['시가총액(기재)', isNum(latest.mktCap) ? '$' + latest.mktCap.toLocaleString('en-US', { maximumFractionDigits: 0 }) + 'M' : '-']].map(([l, v]) => `<div class="bg-slate-950/60 border border-slate-800 rounded-xl px-3 py-2"><div class="text-[10px] text-slate-500">${l}</div><div class="font-num text-sm font-bold text-white">${esc(v)}</div></div>`).join('')}</div>
    <div class="text-[11px] mb-3">${ntTags(qs[qs.length - 1].title)}</div>`;
  let table;
  if (mode === 'latest') {
    const spark = key => {
      const vals = qs.slice(-8).map(q => get(q, key)?.v); const nums = vals.filter(isNum); if (nums.length < 2) return '';
      const mx = Math.max(...nums.map(Math.abs)) || 1;
      return `<div class="flex items-end gap-[2px] h-6">${vals.map(v => `<span title="${isNum(v) ? v : '-'}" style="width:6px;height:${isNum(v) ? Math.max(2, Math.abs(v) / mx * 24) : 1}px" class="${isNum(v) ? (v < 0 ? 'bg-rose-500/70' : 'bg-blue-400/70') : 'bg-slate-800'}"></span>`).join('')}</div>`;
    };
    let last = null;
    table = `<table class="nt-kpi w-full text-xs"><thead><tr class="text-slate-400 border-b border-slate-800"><th class="sticky-col text-left py-2 px-3">항목 (${esc(ntQLabel(latest.k))})</th><th class="text-right px-3">값</th><th class="text-right px-3">YoY</th><th class="text-right px-3">QoQ</th><th class="text-left px-3">컨센서스</th><th class="px-3 text-left">최근 8분기</th></tr></thead><tbody class="divide-y divide-slate-800/60">
      ${latest.items.map(it => {
        const s = it.sec !== last ? secRow(it.sec, 6) : ''; last = it.sec;
        const y = get(byK.get(latest.k - 4), it.key), q = get(byK.get(latest.k - 1), it.key);
        return s + `<tr class="hover:bg-slate-800/40"><td class="sticky-col py-1.5 px-3 ${it.depth ? 'text-slate-400' : 'text-slate-200'}" style="padding-left:${12 + (it.depth || 0) * 14}px">${it.depth ? '└ ' : ''}${esc(it.name)}</td><td class="text-right px-3 font-num font-semibold text-white">${ntFmtVal(it)}${it.range ? '<sup class="text-slate-500">범위</sup>' : ''}</td>
          <td class="text-right px-3">${ntChgHtml(it, it, y, it.yoy)}</td><td class="text-right px-3">${ntChgHtml(it, it, q, it.qoq)}</td>
          <td class="px-3">${it.beat ? `<span class="nt-tag ${it.beat === '상회' ? 'beat' : it.beat === '하회' ? 'miss' : 'inline'}">${esc(it.beat)}</span>` : ''} <span class="text-slate-500 font-num">${esc(it.consTxt || '')}</span>${isNum(it.cons) && isNum(it.v) && it.unit !== '%' && it.cons ? ` <span class="text-[10px] ${it.v >= it.cons ? 'nt-up' : 'nt-dn'}">(${((it.v / (it.isMn ? it.cons : it.cons) - 1) * 100).toFixed(1)}%)</span>` : (it.unit === '%' && isNum(it.cons) ? ` <span class="text-[10px] ${it.v >= it.cons ? 'nt-up' : 'nt-dn'}">(${((it.v - it.cons) * 100).toFixed(0)}bp)</span>` : '')}</td>
          <td class="px-3">${spark(it.key)}</td></tr>`;
      }).join('')}</tbody></table>`;
  } else {
    const cols = qs.slice(-12);
    let last = null;
    table = `<table class="nt-kpi w-full text-xs"><thead><tr class="text-slate-400 border-b border-slate-800"><th class="sticky-col text-left py-2 px-3">항목</th>${cols.map(q => `<th class="text-right px-3"><button onclick="ntSelect('company','${q.id}')" class="hover:text-white font-mono">${esc(ntQLabel(q.k))}</button></th>`).join('')}</tr></thead><tbody class="divide-y divide-slate-800/60">
      ${keys.map(k0 => {
        const s = k0.sec !== last ? secRow(k0.sec, cols.length + 1) : ''; last = k0.sec;
        return s + `<tr class="hover:bg-slate-800/40"><td class="sticky-col py-1.5 px-3 ${k0.depth ? 'text-slate-400' : 'text-slate-200'}" style="padding-left:${12 + (k0.depth || 0) * 14}px">${k0.depth ? '└ ' : ''}${esc(k0.name)}</td>${cols.map(q => {
          const it = get(q, k0.key); if (!it) return '<td class="text-right px-3 nt-mu">-</td>';
          if (mode === 'val') return `<td class="text-right px-3 font-num text-white">${ntFmtVal(it)}</td>`;
          const prev = get(byK.get(q.k - (mode === 'yoy' ? 4 : 1)), k0.key);
          return `<td class="text-right px-3">${ntChgHtml(it, it, prev, mode === 'yoy' ? it.yoy : it.qoq)}</td>`;
        }).join('')}</tr>`;
      }).join('')}</tbody></table>`;
  }
  body.innerHTML = head + info + `<div class="overflow-x-auto border border-slate-800 rounded-xl">${table}</div>
    <p class="text-[10px] text-slate-500 mt-2">YoY·QoQ는 같은 기업의 이전 분기 페이지 숫자로 직접 계산합니다(마진·비율은 bp 차이). 이전 분기 페이지가 없으면 본문에 적힌 수치를 쓰고 <sup>*</sup>로 표시합니다. 가이던스·컨퍼런스콜 항목은 제외됩니다.</p>`;
}

// ------------------------------------------------------------------ 07-0 통합
const NT_MARKET_TITLE = '📈 Market News';
function ntMarketNews() {
  const mr = ntMrRoot(), f = mr ? ntKids(mr.id).find(n => (n.title || '').trim() === NT_MARKET_TITLE) : null;
  const day = f ? ntKids(f.id).flatMap(n => /^\[\d{4}-\d{2}-\d{2}\]$/.test((n.title || '').trim()) ? [n] : ntKids(n.id)).sort((a, b) => String(b.title).localeCompare(String(a.title)))[0] : null;
  if (day) return ntGo(day.id);
  if (f) return ntGo(f.id);
  const box = $('nt-mk-status'); if (box) box.textContent = '아직 Market News가 없습니다 — 텔레그램에 #SPX 또는 #NDX를 단 글이 들어오면 생깁니다';
  else alert('아직 Market News가 없습니다. 텔레그램에 #SPX 또는 #NDX를 단 글이 들어오면 생깁니다.');
}
async function ntMarketBackfill() {
  const box = $('nt-mk-status'); let after = '', moved = 0, checked = 0;
  for (let g = 0; g < 5000; g++) {
    let r; try { r = await ntPost('../telegram/market', { after }); } catch (e) { if (box) box.textContent = 'Market News 정리 실패: ' + e.message; return; }
    moved += r.moved || 0; checked += r.checked || 0; after = r.cursor || after;
    if (box) box.textContent = `과거 글 확인 ${checked.toLocaleString()}건 · Market News로 ${moved.toLocaleString()}건`;
    if (r.done) break;
  }
  ntDropCaches(); await ntLoadTree(true);
  const b2 = $('nt-mk-status'); if (b2) b2.textContent = `완료: ${checked.toLocaleString()}건 확인 · Market News에 ${moved.toLocaleString()}건 추가 — [📈 Market News] 버튼으로 보기`;
}
async function ntRenderOverview(host) {
  const mrRoot = ntMrRoot(), coRoot = ntCoRoot();
  const companies = []; const walk = id => ntKids(id).forEach(n => { if (ntTicker(n)) companies.push(n); else walk(n.id); }); if (coRoot) walk(coRoot.id);
  const quarters = [];
  companies.forEach(c => { const f = ntEarnFolder(c); if (f) ntKids(f.id).forEach(q => quarters.push({ q, c, k: ntQKey(q.title) })); });
  quarters.sort((a, b) => String(b.q.updated_at || '').localeCompare(String(a.q.updated_at || '')));
  const latest = ntLatestMr();
  setTimeout(() => ntMviewLoad(), 0);
  host.innerHTML = `<div class="grid xl:grid-cols-5 gap-5">
    <div class="xl:col-span-3 space-y-5">
    <div id="nt-mview" class="bg-terminal-panel border border-terminal-border rounded-2xl p-5"><div class="text-sm font-bold text-white">최근 Market View 요약 및 심리</div><div class="text-slate-500 text-sm mt-2">불러오는 중…</div></div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
      <div class="flex items-center justify-between mb-3"><div><div class="text-sm font-bold text-white">최신 Market Review</div><div class="text-[11px] text-slate-500">${esc(latest ? ntPath(latest.id).slice(1).map(p => p.title).join(' › ') : '-')}</div></div>
      <div class="flex gap-2"><button onclick="ntMarketNews()" class="px-3 py-1.5 rounded-lg border border-emerald-700/70 bg-emerald-950/30 text-xs text-emerald-300 hover:text-white" title="텔레그램 #SPX·#NDX 글을 날짜별로 모은 페이지">📈 Market News</button>
      ${latest ? `<button onclick="ntGo('${latest.id}')" class="px-3 py-1.5 rounded-lg border border-slate-700 text-xs text-slate-300 hover:text-white">전체 보기 →</button>` : ''}</div></div>
      <div id="nt-ov-mr" class="ne-ro text-sm"><div class="text-slate-500 text-sm">불러오는 중…</div></div></div></div>
    <div class="xl:col-span-2 space-y-5">
      <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        <div class="text-sm font-bold text-white mb-2">노트 검색</div>
        <input id="nt-search" placeholder="두 글자 이상 (예: HBM, 가이던스, NVDA)" onkeydown="if(event.key==='Enter') ntSearch()" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white outline-none focus:border-blue-500">
        <div id="nt-search-res" class="mt-2 space-y-1 max-h-80 overflow-y-auto"></div></div>
      <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        <div class="flex items-center justify-between mb-2"><div class="text-sm font-bold text-white">최근 수정된 분기 실적</div><span class="text-[11px] text-slate-500">기업 ${companies.length}곳 · 분기 페이지 ${quarters.length}개</span></div>
        <div class="divide-y divide-slate-800/60">${quarters.slice(0, 14).map(({ q, c, k }) => `<button onclick="ntGo('${q.id}')" class="w-full text-left py-2 flex items-center gap-2 hover:bg-slate-800/40 px-1 rounded">
          <span class="font-mono text-xs font-bold text-blue-300 w-14 shrink-0">${esc(ntTicker(c))}</span><span class="text-xs text-white w-16 shrink-0 font-mono">${esc(ntQLabel(k))}</span><span class="flex-1 truncate">${ntTags(q.title)}</span><span class="text-[10px] text-slate-500">${esc(String(q.updated_at || '').slice(5, 10))}</span></button>`).join('') || '<div class="text-xs text-slate-500 py-2">없음</div>'}</div></div>
      <div class="flex flex-wrap gap-2 text-xs">
        <span class="px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-400">전체 페이지 ${NT.nodes.size.toLocaleString()}개</span>
        <span class="px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-400">${NT.canEdit ? '✏️ 편집 가능' : '👀 읽기 전용'}</span>
        ${NT.canEdit ? '<button onclick="ntTrash()" class="px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white">🗑 휴지통</button>' : ''}
        ${NT.canEdit ? '<button onclick="ntMarketBackfill()" class="px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white" title="이미 들어온 텔레그램 글 중 #SPX·#NDX 글을 Market News로 정리">📈 과거 #SPX·#NDX 글 정리</button>' : ''}<span id="nt-mk-status" class="text-[11px] text-slate-500 self-center"></span>
        <button onclick="ntLoadTree(true).then(() => renderNotes('overview'))" class="px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white">새로고침</button></div>
    </div></div>`;
  if (latest) {
    try {
      const pg = await ntApi('page?id=' + latest.id);
      const doc = new DOMParser().parseFromString(pg.html || '', 'text/html');
      const top = [...doc.body.children];
      const idx = top.map((el, i) => /Market Review\s*[-–]\s*\d{4}년/.test(el.textContent) && el.textContent.length < 80 ? i : -1).filter(i => i >= 0);
      let part = pg.html;
      if (idx.length) { const st = idx[idx.length - 1]; const wrap = doc.createElement('div'); top.slice(st).forEach(el => wrap.appendChild(el)); part = wrap.innerHTML; if (wrap.textContent.trim().length < 40 && idx.length > 1) { const w2 = doc.createElement('div'); new DOMParser().parseFromString(pg.html, 'text/html').body.childNodes.forEach((el, i) => { if (i >= idx[idx.length - 2] && i < st) w2.appendChild(el.cloneNode(true)); }); part = w2.innerHTML + part; } }
      const box = $('nt-ov-mr'); box.innerHTML = '';
      NoteEditor.create(box, { html: part, editable: false });
    } catch (e) { $('nt-ov-mr').innerHTML = `<div class="text-rose-300 text-sm">${esc(e.message)}</div>`; }
  } else $('nt-ov-mr').innerHTML = '<div class="text-slate-500 text-sm">Market Review가 없습니다</div>';
}
// ---------------------------------------------------------------- [최근 Market View 요약 및 심리]
const NT_MV = { tab: '1W', busy: false, data: null };
const ntMvLabel = v => v == null ? '-' : v >= 80 ? '강한 Risk-On' : v >= 60 ? 'Risk-On' : v > 40 ? '중립' : v > 20 ? 'Risk-Off' : '강한 Risk-Off';
const ntMvColor = v => v == null ? '#64748b' : v >= 80 ? '#22c55e' : v >= 60 ? '#a3e635' : v > 40 ? '#facc15' : v > 20 ? '#fb923c' : '#ef4444';
async function ntMviewLoad(force) {
  const box = $('nt-mview'); if (!box) return;
  try {
    let j = force ? null : await ntApi('mview');
    if (!j || ((j.stale) && NT.canEdit && !NT_MV.busy)) {
      if (j?.result) { NT_MV.data = j; ntMviewDraw(true); }
      else if (NT_MV.data?.result) { NT_MV.busy = true; ntMviewDraw(true); NT_MV.busy = false; }
      else box.innerHTML = `<div class="text-sm font-bold text-white">최근 Market View 요약 및 심리</div><div class="text-slate-400 text-sm mt-2">${NT.canEdit ? '[View] 항목을 정리하는 중… (최대 1분)' : '아직 정리된 결과가 없습니다'}</div>`;
      if (!NT.canEdit) return;
      NT_MV.busy = true;
      try { j = await ntPost('mview', {}); } finally { NT_MV.busy = false; }
    }
    NT_MV.data = j; ntMviewDraw(false);
  } catch (e) { box.innerHTML = `<div class="text-sm font-bold text-white">최근 Market View 요약 및 심리</div><div class="text-rose-300 text-sm mt-2">${esc(e.message || e)}</div>`; }
}
// 시장 공포·탐욕 지수(사이트 01 화면, 종가 기준) — Daily Review 날짜 D는 한국 시간 기준이라 D 이전 마지막 미국 종가와 맞춤
function ntFgSeries() { const h = (typeof DATA !== 'undefined' && DATA?.fearGreed?.history) || null; return h && h.d?.length ? h : null; }
function ntFgIdxBefore(fg, date) { let lo = 0, hi = fg.d.length - 1, r = -1; while (lo <= hi) { const m = (lo + hi) >> 1; if (fg.d[m] < date) { r = m; lo = m + 1; } else hi = m - 1; } return r; }
function ntMvCompare(days) {
  const fg = ntFgSeries(); if (!fg || !days?.length) return null;
  const pairs = days.map(d => ({ d, i: ntFgIdxBefore(fg, d.date) })).filter(p => p.i >= 0);
  const corr = (a, b) => { const n = a.length; if (n < 12) return null; const ma = a.reduce((x, y) => x + y, 0) / n, mb = b.reduce((x, y) => x + y, 0) / n;
    let sab = 0, sa = 0, sb = 0; for (let k = 0; k < n; k++) { sab += (a[k] - ma) * (b[k] - mb); sa += (a[k] - ma) ** 2; sb += (b[k] - mb) ** 2; } return sa && sb ? sab / Math.sqrt(sa * sb) : null; };
  const lags = [];
  for (let L = -5; L <= 5; L++) {   // L>0: 내 View 뒤 L거래일의 시장 지수와 비교(=내 판단이 앞섬)
    const ps = pairs.filter(p => p.i + L >= 0 && p.i + L < fg.v.length && isNum(fg.v[p.i + L]));
    lags.push({ L, n: ps.length, r: corr(ps.map(p => p.d.score), ps.map(p => fg.v[p.i + L])) });
  }
  const last = Date.parse(days[days.length - 1].date), win = { '1W': 7, '1M': 30, '3M': 91 }, avg = {};
  for (const [k, n] of Object.entries(win)) { const ps = pairs.filter(p => Date.parse(p.d.date) > last - n * 86400000); avg[k] = ps.length ? Math.round(ps.reduce((a, p) => a + fg.v[p.i], 0) / ps.length) : null; }
  const ok = lags.filter(x => x.r != null);
  const best = ok.length ? ok.reduce((a, b) => (b.r > a.r ? b : a)) : null, same = lags.find(x => x.L === 0);
  return { fg, pairs, lags, best, same, avg, asOf: fg.d[fg.d.length - 1] };
}
function ntMviewSpark(days, cmp) {
  if (!days?.length) return '';
  const W = 640, H = 140, pl = 26, pr = 8, pt = 8, pb = 18;
  const t0 = Date.parse(days[0].date) - 86400000, t1 = Math.max(Date.parse(days[days.length - 1].date), cmp ? Date.parse(cmp.asOf) : 0) + 86400000;
  const x = d => pl + (Date.parse(d) - t0) / (t1 - t0) * (W - pl - pr), y = v => pt + (100 - v) * (H - pt - pb) / 100;
  const last = Date.parse(days[days.length - 1].date);
  const band = (n, col) => { const xs = x(new Date(last - n * 86400000).toISOString().slice(0, 10)); return `<rect x="${Math.max(pl, xs)}" y="${pt}" width="${W - pr - Math.max(pl, xs)}" height="${H - pt - pb}" fill="${col}"/>`; };
  const pts = days.map(d => `${x(d.date).toFixed(1)},${y(d.score).toFixed(1)}`).join(' ');
  const ma = days.map((d, i) => { const w = days.slice(Math.max(0, i - 4), i + 1); return `${x(d.date).toFixed(1)},${y(w.reduce((a, b) => a + b.score, 0) / w.length).toFixed(1)}`; }).join(' ');
  let fgLine = '';
  if (cmp) { const f = cmp.fg, seg = []; f.d.forEach((d, i) => { const t = Date.parse(d); if (t >= t0 && t <= t1 && isNum(f.v[i])) seg.push(`${x(d).toFixed(1)},${y(f.v[i]).toFixed(1)}`); });
    fgLine = seg.length ? `<polyline points="${seg.join(' ')}" fill="none" stroke="#f97316" stroke-width="1.6" stroke-dasharray="4 2" opacity="0.9"><title>시장 공포·탐욕 지수(종가 기준)</title></polyline>` : ''; }
  const ticks = [0, 50, 100].map(v => `<line x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}" stroke="#334155" stroke-dasharray="${v === 50 ? '3 3' : '0'}" stroke-width="0.6"/><text x="${pl - 4}" y="${y(v) + 3}" text-anchor="end" fill="#64748b" font-size="9">${v}</text>`).join('');
  const lbl = []; let lm = ''; days.forEach(d => { const m = d.date.slice(0, 7); if (m !== lm) { lm = m; const xm = Math.max(pl, x(m + '-01')); if (xm < W - pr - 20) lbl.push(`<text x="${xm}" y="${H - 4}" fill="#64748b" font-size="9">${+m.slice(5)}월</text>`); } });
  const dots = days.map(d => `<circle cx="${x(d.date)}" cy="${y(d.score)}" r="3" fill="${ntMvColor(d.score)}" style="cursor:pointer" onclick="ntGo('${d.page}')"><title>${esc(d.date)} · ${d.score} (${ntMvLabel(d.score)})\n${esc(d.title)}${d.why ? '\n' + esc(d.why) : ''}${d.keywords?.length ? '\n#' + esc(d.keywords.join(' #')) : ''}</title></circle>`).join('');
  return `<svg viewBox="0 0 ${W} ${H}" class="w-full" style="max-height:170px">${band(30, 'rgba(56,189,248,0.05)')}${band(7, 'rgba(56,189,248,0.08)')}${ticks}${lbl.join('')}${fgLine}<polyline points="${pts}" fill="none" stroke="#475569" stroke-width="1"/><polyline points="${ma}" fill="none" stroke="#38bdf8" stroke-width="1.6"/>${dots}</svg>
    <div class="flex flex-wrap gap-3 text-[10px] text-slate-500 mt-1"><span>● 내 View 일별 점수 (점을 누르면 그날 노트로)</span><span style="color:#38bdf8">━ 최근 5회 평균</span>${cmp ? '<span style="color:#f97316">┅ 시장 공포·탐욕 지수(01 화면, 종가)</span>' : ''}<span>음영 = 1M · 1W</span></div>`;
}
function ntMvCompareHtml(cmp, P) {
  if (!cmp) return '<div class="text-[11px] text-slate-500 mt-2">시장 공포·탐욕 지수 데이터를 불러오지 못해 비교선은 생략했습니다(01 화면 데이터 로딩 후 다시 열어 보세요).</div>';
  const rows = ['1W', '1M', '3M'].map(k => { const a = P[k]?.score, b = cmp.avg[k], g = isNum(a) && isNum(b) ? a - b : null;
    return `<td class="px-2 py-1 text-center font-mono"><span style="color:${ntMvColor(a)}">${a ?? '-'}</span> <span class="text-slate-600">vs</span> <span style="color:#f97316">${b ?? '-'}</span><div class="text-[10px] ${g == null ? 'text-slate-500' : g >= 0 ? 'text-lime-300' : 'text-rose-300'}">${g == null ? '' : (g >= 0 ? '+' : '') + g + 'p'}</div></td>`; }).join('');
  const b = cmp.best, s0 = cmp.same, f2 = v => v == null ? '-' : (v >= 0 ? '+' : '') + v.toFixed(2);
  let verdict = '비교할 날짜가 부족해 앞섬/뒤처짐을 판단하기 어렵습니다';
  if (b && s0 && s0.r != null) {
    const strong = b.r >= 0.3, gap = b.r - s0.r;
    if (!strong) verdict = `두 지수의 상관이 약합니다(최대 ${f2(b.r)}) — 내 판단이 시장 데이터와 다른 축(펀더멘털·정책 해석 등)을 보고 있을 가능성`;
    else if (b.L === 0 || gap < 0.05) verdict = `내 판단은 시장 심리와 거의 같은 날 움직입니다(같은 날 상관 ${f2(s0.r)})`;
    else if (b.L > 0) verdict = `내 판단이 시장 심리보다 약 ${b.L}거래일 <b class="text-lime-300">앞서는</b> 경향(${b.L}거래일 뒤 시장 지수와 상관 ${f2(b.r)}, 같은 날 ${f2(s0.r)})`;
    else verdict = `내 판단이 시장 심리보다 약 ${-b.L}거래일 <b class="text-amber-300">뒤따르는</b> 경향(${-b.L}거래일 전 시장 지수와 상관 ${f2(b.r)}, 같은 날 ${f2(s0.r)})`;
  }
  const bars = cmp.lags.map(l => { const v = l.r; const h = v == null ? 0 : Math.abs(v) * 26; const col = v == null ? '#334155' : v >= 0 ? (l.L === b?.L ? '#38bdf8' : '#475569') : '#7f1d1d';
    return `<div class="flex flex-col items-center w-7" title="${l.L > 0 ? '내 View ' + l.L + '거래일 뒤 시장' : l.L < 0 ? '내 View ' + (-l.L) + '거래일 전 시장' : '같은 날'} · 상관 ${f2(v)} · ${l.n}쌍"><div class="h-7 flex items-end"><div style="height:${h}px;width:10px;background:${col};border-radius:2px"></div></div><div class="text-[9px] text-slate-500">${l.L > 0 ? '+' + l.L : l.L}</div></div>`; }).join('');
  return `<div class="mt-3 rounded-xl border border-slate-800 bg-slate-950/40 p-3">
    <div class="text-xs font-bold text-orange-300 mb-2">내 View 심리 vs 시장 공포·탐욕 지수</div>
    <table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="font-normal">1W 평균</th><th class="font-normal">1M 평균</th><th class="font-normal">3M 평균</th></tr></thead><tbody><tr>${rows}</tr></tbody></table>
    <div class="text-[10px] text-slate-500 mt-1 text-center">왼쪽 = 내 View · 오른쪽 = 시장(같은 날짜들의 평균) · 차이 + = 내가 시장보다 낙관적</div>
    <div class="flex items-end gap-3 mt-3"><div class="flex items-end">${bars}</div><div class="text-[11px] text-slate-500 leading-tight pb-3">← 내가 뒤따름 · 앞섬 →<br>막대 = 시점을 옮겨 본 상관계수</div></div>
    <div class="text-[12px] text-slate-200 mt-1">${verdict}</div>
    <div class="text-[10px] text-slate-500 mt-1">시장 지수 기준일 ${esc(cmp.asOf)} · 비교 ${cmp.pairs.length}일 · Daily Review 날짜는 한국 시간이라 그 전날(직전 미국 종가) 시장 지수와 짝지음 · 표본이 적어(약 50일) 참고용</div></div>`;
}
function ntMviewDraw(refreshing) {
  const box = $('nt-mview'); if (!box) return;
  const j = NT_MV.data || {}, r = j.result;
  if (!r) { box.innerHTML = `<div class="text-sm font-bold text-white">최근 Market View 요약 및 심리</div><div class="text-slate-500 text-sm mt-2">아직 정리된 결과가 없습니다</div>`; return; }
  const P = r.periods || {}, tab = NT_MV.tab, cmp = ntMvCompare(r.days);
  if (!cmp && (NT_MV.retry = (NT_MV.retry || 0) + 1) <= 6) setTimeout(() => { if (ntFgSeries()) ntMviewDraw(); }, 2500);   // 사이트 데이터가 늦게 오면 다시 그림
  const card = k => { const p = P[k] || {}, v = p.score;
    return `<button onclick="NT_MV.tab='${k}';ntMviewDraw()" class="text-left rounded-xl border ${tab === k ? 'border-sky-500/70 bg-slate-900' : 'border-slate-800 bg-slate-950/40 hover:bg-slate-900/60'} p-3">
      <div class="flex items-center justify-between"><span class="text-xs font-bold text-slate-300">${k}</span><span class="text-[10px] text-slate-500">${p.n || 0}일${p.from ? ' · ' + esc(p.from.slice(5)) + '~' + esc(p.to.slice(5)) : ''}</span></div>
      <div class="flex items-baseline gap-2 mt-1"><span class="font-mono text-2xl font-bold" style="color:${ntMvColor(v)}">${v ?? '-'}</span><span class="text-xs" style="color:${ntMvColor(v)}">${ntMvLabel(v)}</span></div>
      <div class="relative h-1.5 rounded-full mt-2" style="background:linear-gradient(90deg,#ef4444,#fb923c,#facc15,#a3e635,#22c55e)">${v != null ? `<span class="absolute -top-1 w-1 h-3.5 bg-white rounded" style="left:calc(${v}% - 2px)"></span>` : ''}</div>
      <div class="flex justify-between text-[9px] text-slate-600 mt-0.5"><span>Risk-Off 0</span><span>100 Risk-On</span></div></button>`; };
  const p = P[tab] || {};
  const d1 = P['1W']?.score, d3 = P['3M']?.score;
  const trend = d1 != null && d3 != null ? (d1 - d3 >= 8 ? `<span class="text-lime-300">최근 1주 심리가 3개월 평균보다 ${d1 - d3}p 높음(개선)</span>` : d3 - d1 >= 8 ? `<span class="text-rose-300">최근 1주 심리가 3개월 평균보다 ${d3 - d1}p 낮음(악화)</span>` : '<span class="text-slate-400">최근 1주 심리는 3개월 평균과 비슷</span>') : '';
  box.innerHTML = `<div class="flex items-start justify-between gap-3 mb-3"><div><div class="flex items-center gap-2"><div class="text-sm font-bold text-white">최근 Market View 요약 및 심리</div>${methBtn('mview')}</div>
      <div class="text-[11px] text-slate-500">Daily Market Review의 [View] ${r.days?.length || 0}일(최근 3개월, 휴장·휴가일 제외) · 마지막 ${esc(r.lastView || '-')} · ${r.model ? '🤖 ' + esc(r.model) : '키워드 점수'} · ${esc(String(r.generatedAt || '').slice(0, 16).replace('T', ' '))} UTC</div></div>
    <div class="flex items-center gap-2 shrink-0">${refreshing || NT_MV.busy ? '<span class="text-[11px] text-amber-300">새 View 반영 중…</span>' : j.stale ? '<span class="text-[11px] text-amber-300">새 View 있음</span>' : ''}
      ${NT.canEdit ? `<button onclick="ntMviewLoad(true)" ${NT_MV.busy ? 'disabled' : ''} class="px-2.5 py-1 rounded-lg border border-slate-700 text-[11px] text-slate-300 hover:text-white">다시 계산</button>` : ''}</div></div>
    <div class="grid grid-cols-3 gap-2">${['1W', '1M', '3M'].map(card).join('')}</div>
    <div class="text-[11px] mt-2">${trend}</div>
    <div class="mt-3">${ntMviewSpark(r.days, cmp)}</div>
    <div class="mt-3 rounded-xl border border-slate-800 bg-slate-950/40 p-3">
      <div class="text-xs font-bold text-sky-300 mb-1">${tab} 요약 ${p.headline ? '· <span class="text-white">' + esc(p.headline) + '</span>' : ''}</div>
      ${p.points?.length ? `<ul class="list-disc pl-5 space-y-0.5 text-[12.5px] text-slate-200">${p.points.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<div class="text-xs text-slate-500">요약 없음</div>'}
      ${p.tone ? `<div class="text-[12px] text-slate-400 mt-2">말투·심리: ${esc(p.tone)}</div>` : ''}
      ${p.keywords?.length ? `<div class="flex flex-wrap gap-1 mt-2">${p.keywords.map(k => `<span class="px-2 py-0.5 rounded-full bg-slate-800 text-[11px] text-slate-300">#${esc(k)}</span>`).join('')}</div>` : ''}</div>
    ${ntMvCompareHtml(cmp, P)}
    <div class="text-[10px] text-slate-500 mt-2">심리 지수 = 기간 안 날짜별 점수의 평균. 날짜별 점수는 AI가 그날 [View]의 키워드·말투·방향 판단을 보고 매긴 값(100 Risk-On, 50 중립, 0 Risk-Off)이라 참고용입니다.${r.note ? ' ⚠️ ' + esc(r.note) : ''}</div>`;
}
async function ntSearch() {
  const q = $('nt-search').value.trim(); const box = $('nt-search-res');
  if (q.length < 2) { box.innerHTML = '<div class="text-xs text-slate-500">두 글자 이상 입력하세요</div>'; return; }
  box.innerHTML = '<div class="text-xs text-slate-500">찾는 중…</div>';
  try {
    const j = await ntApi('search?q=' + encodeURIComponent(q));
    const hl = s => esc(s).replace(new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), m => `<mark class="bg-amber-400/30 text-amber-100">${m}</mark>`);
    box.innerHTML = j.results.map(r => `<button onclick="ntGo('${r.id}')" class="w-full text-left px-2 py-2 rounded-lg hover:bg-slate-800/60"><div class="text-[10px] text-slate-500">${esc(ntPath(r.id).slice(0, -1).map(p => ntShortTitle(p.title)).join(' › '))}</div><div class="text-xs text-white font-semibold">${hl(r.title)}</div><div class="text-[11px] text-slate-400 line-clamp-2">${hl(r.snip || '')}</div></button>`).join('') || '<div class="text-xs text-slate-500">결과 없음</div>';
  } catch (e) { box.innerHTML = `<div class="text-xs text-rose-300">${esc(e.message)}</div>`; }
}
async function ntTrash() {
  ntModal('휴지통', '<div class="text-slate-500 text-sm">불러오는 중…</div>');
  const j = await ntApi('tree?trash=1');
  $('nt-modal-body').innerHTML = j.nodes.length ? j.nodes.map(n => `<div class="flex items-center justify-between py-2 border-b border-slate-800 text-sm"><span class="text-slate-200">${esc(n.title)}</span><span class="flex items-center gap-2"><span class="text-[10px] text-slate-500">${esc(ntFmtDate(n.deleted_at))}</span><button onclick="ntRestore('${n.id}')" class="px-2 py-1 rounded-md bg-blue-600 text-white text-xs">되살리기</button></span></div>`).join('') : '<div class="text-slate-500 text-sm">비어 있습니다</div>';
}
async function ntRestore(id) { await ntPost('node', { op: 'restore', id }); ntDropCaches(); await ntLoadTree(true); ntTrash(); }

// ------------------------------------------------------------------ 07-3 섹터별 실적 요약표
function ntPick(items, re, unit) { return items.find(i => re.test(i.name) && (!unit || i.unit === unit) && !/non-?gaap|adj/i.test(i.sec)) || items.find(i => re.test(i.name) && (!unit || i.unit === unit)); }
async function ntRenderSectorTable(host) {
  const coRoot = ntCoRoot(); if (!coRoot) { host.innerHTML = '<div class="text-slate-500 text-sm">기업 분석 폴더가 없습니다</div>'; return; }
  const sectors = ntKids(coRoot.id);
  if (!NT.tblSector || !ntNode(NT.tblSector)) NT.tblSector = sectors[0]?.id;
  host.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
    <div class="flex flex-wrap items-center justify-between gap-3 mb-4"><div class="flex flex-wrap gap-1.5">${sectors.map(s => `<button onclick="NT.tblSector='${s.id}'; renderNotes('table')" class="px-3 py-1.5 rounded-lg text-xs font-semibold ${s.id === NT.tblSector ? 'bg-blue-600 text-white' : 'bg-slate-900 border border-slate-800 text-slate-400 hover:text-white'}">${esc(s.title)}</button>`).join('')}</div>
    <span class="text-[11px] text-slate-500 flex items-center gap-2">각 기업의 가장 최근 분기 페이지 기준 ${methBtn('sectable')}</span></div>
    <div id="nt-tb-body" class="overflow-x-auto tbl-freeze"><div class="text-sm text-slate-500 py-8 text-center">불러오는 중…</div></div></div>`;
  const companies = []; const walk = id => ntKids(id).forEach(n => { if (ntTicker(n)) companies.push(n); else walk(n.id); }); walk(NT.tblSector);
  const latest = companies.map(c => ({ c, q: ntQuarterPages(c).find(x => x.k != null) })).filter(x => x.q);
  const sector = NT.tblSector;
  const fetchPages = async () => { const m = new Map(), raw = [];
    for (let i = 0; i < latest.length; i += 60) {
      const j = await ntApi('bulk?ids=' + latest.slice(i, i + 60).map(x => x.q.n.id).join(','));
      j.pages.forEach(p => { raw.push(p); m.set(p.id, ntParseEarnings(p.html)); });
    }
    m.sig = ntPagesSig(raw) + '#' + latest.map(x => x.q.n.id).join(','); return m; };
  let pages = NT.tblCache.get(sector);
  if (!pages) { pages = await fetchPages(); NT.tblCache.set(sector, pages); }
  else fetchPages().then(m => { if (m.sig !== pages.sig) { NT.tblCache.set(sector, m); if (currentSub.tab6 === 'table' && NT.tblSector === sector) renderNotes('table'); } }).catch(() => {});
  const rows = latest.map(({ c, q }) => {
    const p = pages.get(q.n.id) || { items: [] }; const it = p.items;
    return { c, q, p, rev: ntPick(it, /^(total\s+)?(net\s+)?(revenue|revenues|sales|net sales|매출)/i, '$'), gpm: ntPick(it, /(gp|gross).*margin|매출총이익률/i, '%'), opm: ntPick(it, /(op|operating).*margin|영업이익률/i, '%'),
      eps: it.find(i => /eps/i.test(i.name) && /non-?gaap|adj/i.test(i.sec + i.name)) || ntPick(it, /eps/i) };
  });
  const cell = (it, kind) => {
    if (!it) return '<td class="px-3 text-right nt-mu">-</td>';
    const chg = it.yoy ? (it.yoy.t ? ntTagHtml(it.yoy.t) : ntSigned(it.yoy.v, it.yoy.u === '%p' ? 'bp' : it.yoy.u, it.yoy.u === 'bp' ? 0 : 1, it.yoy.u === '%p' ? 100 : 1)) : '<span class="nt-mu">-</span>';
    const b = it.beat ? `<span class="nt-tag ${it.beat === '상회' ? 'beat' : it.beat === '하회' ? 'miss' : 'inline'} ml-1">${esc(it.beat)}</span>` : '';
    return `<td class="px-3 text-right whitespace-nowrap"><span class="font-num text-white">${ntFmtVal(it)}</span> <span class="text-[11px]">${chg}</span>${b}</td>`;
  };
  $('nt-tb-body').innerHTML = rows.length ? `<table class="nt-kpi w-full text-xs"><thead><tr class="text-slate-400 border-b border-slate-800"><th class="sticky-col text-left py-2 px-3">기업</th><th class="px-3 text-left">분기</th><th class="px-3 text-left">결과</th><th class="px-3 text-left">발표일</th><th class="px-3 text-right">매출 (YoY)</th><th class="px-3 text-right">GPM (YoY)</th><th class="px-3 text-right">OPM (YoY)</th><th class="px-3 text-right">EPS (YoY)</th><th class="px-3 text-right">NTM P/E</th></tr></thead>
    <tbody class="divide-y divide-slate-800/60">${rows.map(r => `<tr class="hover:bg-slate-800/40 cursor-pointer" onclick="NT.coTab['${r.c.id}']='table'; ntGo('${r.c.id}')">
      <td class="sticky-col py-2 px-3"><span class="font-mono font-bold text-blue-300">${esc(ntTicker(r.c))}</span> <span class="text-slate-400">${esc(ntShortTitle(r.c.title).replace(/,?\s*(Inc\.?|Corporation|Corp\.?|Holdings?|Ltd\.?|PLC|N\.?V\.?)\b.*$/i, ''))}</span></td>
      <td class="px-3 font-mono text-white">${esc(ntQLabel(r.q.k))}</td><td class="px-3">${ntTags(r.q.n.title)}</td><td class="px-3 text-slate-400 font-mono">${esc(r.p.date || '-')}</td>
      ${cell(r.rev)}${cell(r.gpm)}${cell(r.opm)}${cell(r.eps)}<td class="px-3 text-right font-num text-slate-200">${isNum(r.p.ntmPE) ? r.p.ntmPE.toFixed(1) + 'x' : '-'}</td></tr>`).join('')}</tbody></table>
    <p class="text-[10px] text-slate-500 mt-2">값 옆 YoY·컨센서스 결과는 분기 페이지 본문에 적힌 수치입니다. 행을 누르면 기업별 실적 표로 이동합니다. 분기 페이지가 없는 기업 ${companies.length - rows.length}곳은 빠졌습니다.</p>`
    : '<div class="text-sm text-slate-500 py-8 text-center">이 섹터에는 분기 실적 페이지가 있는 기업이 없습니다</div>';
}

// ------------------------------------------------------------------ 컨퍼런스콜 AI 정리 ([컨퍼런스 콜 최근 트렌드] · [이번 분기 컨콜 전분기 대비 변화])
const NT_AI_T1 = '[컨퍼런스 콜 최근 트렌드]', NT_AI_T2 = '[이번 분기 컨콜 전분기 대비 변화]';
async function ntAiConcall(id) {
  if (!NT.ed || NT.cur?.id !== id) return;
  const btn = [...document.querySelectorAll('button')].find(b => b.textContent.includes('컨콜 정리 추가'));
  const old = btn?.textContent; if (btn) { btn.disabled = true; btn.textContent = '🤖 정리 중… (최대 1분)'; }
  try {
    await ntFlush();
    const j = await ntApi('ai', { method: 'POST', body: JSON.stringify({ id, html: NT.ed.getHTML() }) });
    if (!NT.ed || NT.cur?.id !== id) return;
    const li = t => `<li><p>${esc(t)}</p></li>`;
    const dirTag = d => `<span style="color: ${/개선|신규/.test(d) ? '#a3e635' : /악화|축소/.test(d) ? '#f87171' : '#cbd5e1'}">${esc(d || '')}</span>`;
    const trend = (j.trend || []).filter(t => t.topic && (t.points || []).length).map(t => `<li><p><strong>${esc(t.topic)}</strong></p><ul>${t.points.map(li).join('')}</ul></li>`).join('');
    const chg = (j.change || []).filter(c => c.topic).map(c => `<li><p><strong>${esc(c.topic)}</strong> — ${dirTag(c.direction)}</p><ul>${c.before ? `<li><p>${esc(j.quarters?.[1] || '직전 분기')}: ${esc(c.before)}</p></li>` : ''}<li><p>${esc(j.quarters?.[0] || '이번 분기')}: ${esc(c.now || '')}</p></li></ul></li>`).join('');
    const basis = `<p><em><span style="color: #9b9a97">🤖 AI 정리(${esc(j.model || 'Gemini')}) · 근거: 이 기업 ${esc((j.quarters || []).join(', '))} 페이지의 컨퍼런스콜 노트만 사용 · 확인 후 고쳐 쓰세요</span></em></p>`;
    const add = `<hr><h3>${NT_AI_T1}</h3>${basis}<ul>${trend || li('정리할 내용이 없습니다')}</ul><h3>${NT_AI_T2}</h3><ul>${chg || li((j.quarters || []).length < 2 ? '직전 분기 컨퍼런스콜 노트가 없어 비교하지 못했습니다' : '정리할 내용이 없습니다')}</ul>${j.note ? `<p><em><span style="color: #cb912f">⚠️ ${esc(j.note)}</span></em></p>` : ''}`;
    // 예전에 넣은 AI 정리가 있으면 그 부분만 새것으로 바꾼다
    const doc = new DOMParser().parseFromString(NT.ed.getHTML(), 'text/html'), bd = doc.body, kids = [...bd.children];
    const i1 = kids.findIndex(el => /^H[1-4]$/.test(el.tagName) && el.textContent.trim() === NT_AI_T1);
    if (i1 >= 0) {
      let i = i1; if (kids[i - 1]?.tagName === 'HR') i--;
      let end = kids.length;
      for (let x = i1 + 1; x < kids.length; x++) { const el = kids[x]; if (/^H[1-4]$/.test(el.tagName) && el.textContent.trim() !== NT_AI_T2) { end = x; break; } }
      const tmp = doc.createElement('div'); tmp.innerHTML = add;
      kids.slice(i, end).forEach((el, n) => { if (n === 0) el.replaceWith(...tmp.childNodes); else el.remove(); });
      NT.ed.commands.setContent(bd.innerHTML, { emitUpdate: true });
    } else NT.ed.chain().focus('end').insertContent(add).run();
    NT.cur.dirty = true; ntSave();
    const h = [...document.querySelectorAll('#nt-ed h3')].find(x => x.textContent.trim() === NT_AI_T1); h?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (e) { alert('컨콜 정리 실패: ' + e.message); }
  finally { if (btn) { btn.disabled = false; btn.textContent = old; } }
}

// ---------------------------------------------------------------- 02·03·05 기업 개요 창: 07에 정리한 내 노트(기업 개요 + 최근 분기 실적 바로가기)
async function ntDrawerNotes(ticker, box) {
  if (!box) return;
  const tok = (ntDrawerNotes.tok = (ntDrawerNotes.tok || 0) + 1);
  box.innerHTML = '<h3 class="text-xs font-bold uppercase tracking-wider text-slate-400">내 노트 (07)</h3><div class="text-xs text-slate-500">불러오는 중…</div>';
  try { await ntLoadTree(); } catch (e) {}
  if (tok !== ntDrawerNotes.tok) return;
  if (!NT.loaded) { box.innerHTML = ''; return; }
  const norm = t => String(t || '').toUpperCase().replace('-', '.');
  const co = ntCompaniesUnder(ntCoRoot()?.id).find(n => norm(ntTicker(n)) === norm(ticker));
  const head = '<h3 class="text-xs font-bold uppercase tracking-wider text-slate-400">내 노트 (07 기업펀더멘털 분석)</h3>';
  if (!co) { box.innerHTML = head + `<div class="text-xs text-slate-500 bg-slate-900/40 border border-slate-800 rounded-xl p-3">07 화면에 정리된 ${esc(ticker)} 노트가 없습니다.</div>`; return; }
  const kids = ntKids(co.id);
  const ov = kids.find(n => /^(개요|overview)$/i.test((n.title || '').trim()));
  const ef = kids.find(n => /^earnings$/i.test((n.title || '').trim()));
  const qs = ef ? ntKids(ef.id).map(n => ({ n, k: ntQKey(n.title) })).filter(x => x.k != null).sort((a, b) => b.k - a.k).slice(0, 4) : [];
  const go = (id, tab) => `closeCompanyDrawer();ntGo('${id}'${tab ? `,'${tab}'` : ''})`;
  box.innerHTML = head + `<div class="bg-slate-900/60 border border-sky-900/50 rounded-xl p-3 space-y-2">
    <div class="flex items-center justify-between gap-2"><span class="text-xs font-semibold text-sky-200">${esc(co.title)}</span>
      <button onclick="${go(co.id, 'overview')}" class="px-2 py-1 rounded-lg bg-sky-800/60 hover:bg-sky-700 text-[11px] text-white shrink-0">07에서 열기 →</button></div>
    <div id="drawer-notes-ov" class="ne-ro text-xs text-slate-300 max-h-64 overflow-y-auto">${ov ? '<span class="text-slate-500">개요 불러오는 중…</span>' : '<span class="text-slate-500">개요 페이지 없음</span>'}</div>
    ${qs.length ? `<div class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-800"><span class="text-[11px] text-slate-500">분기 실적</span>${qs.map((x, i) => `<button onclick="${go(x.n.id)}" class="px-2 py-0.5 rounded-md ${i === 0 ? 'bg-emerald-800/60 text-emerald-100 border-emerald-700' : 'bg-slate-800 text-slate-300 border-slate-700'} border text-[11px] font-mono hover:text-white">${esc(ntQLabel(x.k))}${i === 0 ? ' 최신' : ''}</button>`).join('')}<button onclick="${go(co.id, 'table')}" class="px-2 py-0.5 rounded-md border border-slate-700 text-[11px] text-slate-400 hover:text-white">실적 표</button></div>` : ''}
  </div>`;
  if (ov) {
    try { const pg = await ntApi('page?id=' + ov.id); if (tok !== ntDrawerNotes.tok) return;
      const el = document.getElementById('drawer-notes-ov'); if (el) el.innerHTML = (pg.html && pg.html.replace(/<[^>]+>/g, '').trim()) ? pg.html : '<span class="text-slate-500">개요가 비어 있습니다</span>'; }
    catch (e) { const el = document.getElementById('drawer-notes-ov'); if (el) el.textContent = '개요를 불러오지 못했습니다'; }
  }
}

// ---------------------------------------------------------------- 노트 안 링크: 누르면 새 창으로 열기 (PPT·Word·Excel 파일은 Office 웹 뷰어로)
function ntLinkUrl(href) {
  const u = String(href || '').trim();
  if (/^https?:\/\//i.test(u) && /\.(pptx?|ppsx?|potx?|docx?|xlsx?)$/i.test(u.split(/[?#]/)[0]))
    return 'https://view.officeapps.live.com/op/view.aspx?src=' + encodeURIComponent(u);
  return u;
}
document.addEventListener('click', e => {
  const a = e.target?.closest?.('.ne-doc a[href], .ne-ro a[href]'); if (!a) return;
  const href = a.getAttribute('href') || ''; if (!href || href.startsWith('#')) return;
  if (e.altKey) return;                                   // Alt+클릭: 링크 글자 안에 커서 두고 고치기
  const sel = window.getSelection(); if (sel && !sel.isCollapsed && a.contains(sel.anchorNode)) return;   // 드래그로 선택 중이면 열지 않음
  e.preventDefault(); e.stopPropagation();
  window.open(ntLinkUrl(href), '_blank', 'noopener');
}, true);

// ---------------------------------------------------------------- 07-5 Earnings Calendar (07에 정리 중인 기업만 · 한국 시간)
const NT_EC = { data: null, err: null, range: 'up30', loading: false };
function ntNyToUtc(iso, h, mi) {   // 뉴욕 현지 날짜·시각 → UTC ms (서머타임 자동)
  const [y, m, d] = iso.split('-').map(Number);
  let t = Date.UTC(y, m - 1, d, h + 5, mi);
  const f = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false });
  for (let k = 0; k < 2; k++) { const p = Object.fromEntries(f.formatToParts(new Date(t)).map(x => [x.type, x.value]));
    t += Date.UTC(y, m - 1, d, h, mi) - Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour % 24, +p.minute); }
  return t;
}
const ntKst = (ms, opt) => new Date(ms).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', ...opt });
const ntKstDate = ms => new Date(ms + 9 * 3600000).toISOString().slice(0, 10);
// 발표 시점 → 한국 시간: 장전 = 미국 개장(09:30 ET) 전, 장후 = 미국 마감(16:00 ET) 뒤
function ntEcTime(r) {
  const open = ntNyToUtc(r.d, 9, 30), close = ntNyToUtc(r.d, 16, 0);
  const hm = ms => ntKst(ms, { hour: '2-digit', minute: '2-digit', hour12: false });
  if (r.h === 'bmo') return { key: open - 1, kd: ntKstDate(open), tag: '장전', col: 'bg-sky-900/60 text-sky-200 border-sky-700', when: `한국 ${hm(open)} 개장 전`, sub: '보통 미국 오전 6~9시 = 한국 저녁~밤' };
  if (r.h === 'amc') return { key: close + 1, kd: ntKstDate(close), tag: '장후', col: 'bg-violet-900/60 text-violet-200 border-violet-700', when: `한국 ${hm(close)} 마감 후`, sub: '보통 미국 오후 4~5시 = 한국 새벽' };
  if (r.h === 'dmh') return { key: open + 60000, kd: ntKstDate(open), tag: '장중', col: 'bg-amber-900/50 text-amber-200 border-amber-700', when: `한국 ${hm(open)}~${hm(close)}`, sub: '미국 장중' };
  return { key: close + 2, kd: ntKstDate(open), tag: '시간 미정', col: 'bg-slate-800 text-slate-400 border-slate-700', when: `미국 ${r.d.slice(5).replace('-', '/')} 중`, sub: '회사가 시간을 아직 확정하지 않음' };
}
const ntWd = iso => '일월화수목금토'[new Date(iso + 'T00:00:00Z').getUTCDay()];
async function ntRenderEarnings(host) {
  if (!NT_EC.data && !NT_EC.loading) {
    NT_EC.loading = true; host.innerHTML = '<div class="py-16 text-center text-slate-500 text-sm">실적 일정 불러오는 중…</div>';
    try { const r = await fetch('data/earnings.json?ts=' + Date.now(), { cache: 'no-store' }); if (!r.ok) throw new Error(r.status === 404 ? '다음 자동 갱신 후 표시됩니다' : 'HTTP ' + r.status); NT_EC.data = await r.json(); }
    catch (e) { NT_EC.err = e.message; }
    NT_EC.loading = false;
  }
  if (!NT_EC.data) { host.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-8 text-center text-sm text-slate-400">실적 일정: ${esc(NT_EC.err || '없음')}</div>`; return; }
  // 07에 정리 중인 기업: "(TICKER US)" 폴더
  const root = ntCoRoot(); const cos = root ? ntCompaniesUnder(root.id) : [];
  const norm = t => String(t || '').toUpperCase().replace('-', '.');
  const byT = new Map(); cos.forEach(c => { const t = norm(ntTicker(c)); if (t) byT.set(t, c); });
  const sectorOf = c => { const p = ntPath(c.id); return p.length > 2 ? ntShortTitle(p[1].title) : ''; };
  const now = Date.now(), today = ntKstDate(now);
  const all = (NT_EC.data.rows || []).filter(r => byT.has(norm(r.s))).map(r => ({ ...r, co: byT.get(norm(r.s)), t: ntEcTime(r) }));
  const ranges = { week: ['이번 주·다음 주', 14, 0], up30: ['앞으로 30일', 30, 0], up90: ['앞으로 90일', 100, 0], past: ['최근 발표(4주)', 0, 28] };
  const [rl, ahead, back] = ranges[NT_EC.range];
  const rows = all.filter(x => back ? (x.t.key < now && x.t.key > now - back * 86400000) : (x.t.key >= now - 6 * 3600000 && x.t.key <= now + ahead * 86400000))
    .sort((a, b) => back ? b.t.key - a.t.key : a.t.key - b.t.key);
  const withDate = new Set(all.filter(x => x.t.key >= now - 6 * 3600000).map(x => norm(x.s)));
  const noDate = cos.filter(c => ntTicker(c) && !withDate.has(norm(ntTicker(c))));
  const fmtM = v => !isNum(v) ? '-' : Math.abs(v) >= 1e9 ? '$' + (v / 1e9).toFixed(2) + 'B' : '$' + (v / 1e6).toFixed(0) + 'M';
  const surp = (a, e) => { if (!isNum(a) || !isNum(e) || !e) return ''; const p = (a / e - 1) * 100 * Math.sign(e);
    return `<span class="${p > 0.5 ? 'text-lime-300' : p < -0.5 ? 'text-rose-300' : 'text-slate-300'}">${p >= 0 ? '+' : ''}${p.toFixed(1)}% ${p > 0.5 ? '상회' : p < -0.5 ? '하회' : '부합'}</span>`; };
  let lastD = '';
  const body = rows.map(x => {
    const r = x, kd = x.t.kd, head = kd !== lastD ? `<tr class="bg-slate-900/70"><td colspan="8" class="py-1.5 px-3 text-xs font-bold ${kd === today ? 'text-amber-300' : 'text-slate-300'}">${kd.slice(5).replace('-', '/')} (${ntWd(kd)})${kd === today ? ' · 오늘' : ''} <span class="text-[10px] font-normal text-slate-500">한국 날짜 기준</span></td></tr>` : '';
    lastD = kd;
    const past = x.t.key < now;
    return head + `<tr class="border-t border-slate-800 hover:bg-slate-800/40">
      <td class="py-2 px-3 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded border text-[11px] font-semibold ${x.t.col}">${x.t.tag}</span><div class="text-[10px] text-slate-500 mt-0.5" title="${esc(x.t.sub)}">${esc(x.t.when)}</div></td>
      <td class="py-2 px-2"><button onclick="ntGo('${x.co.id}','table')" class="font-mono font-bold text-white hover:text-sky-300">${esc(r.s)}</button><div class="text-[11px] text-slate-400 truncate max-w-[200px]">${esc(ntShortTitle(x.co.title))}</div></td>
      <td class="py-2 px-2 text-[11px] text-slate-400">${esc(sectorOf(x.co))}</td>
      <td class="py-2 px-2 text-[11px] text-slate-300 whitespace-nowrap">FY${String(r.y || '').slice(-2)} ${r.q ? r.q + 'Q' : ''}<div class="text-[10px] text-slate-500">미국 ${esc(r.d.slice(5).replace('-', '/'))}(${ntWd(r.d)})</div></td>
      <td class="py-2 px-2 text-right font-mono text-xs">${isNum(r.eE) ? '$' + r.eE.toFixed(2) : '-'}${past && isNum(r.eA) ? `<div class="text-white">$${r.eA.toFixed(2)}</div>` : ''}</td>
      <td class="py-2 px-2 text-right text-[11px]">${past ? surp(r.eA, r.eE) : ''}</td>
      <td class="py-2 px-2 text-right font-mono text-xs">${fmtM(r.rE)}${past && isNum(r.rA) ? `<div class="text-white">${fmtM(r.rA)}</div>` : ''}${past ? `<div class="text-[11px]">${surp(r.rA, r.rE)}</div>` : ''}</td>
      <td class="py-2 px-3 text-right"><button onclick="ntGo('${x.co.id}','quarters')" class="px-2 py-1 rounded-md border border-slate-700 text-[11px] text-slate-300 hover:text-white">07 노트</button></td></tr>`;
  }).join('');
  const next7 = all.filter(x => x.t.key >= now && x.t.key <= now + 7 * 86400000).length;
  host.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
    <div class="flex flex-wrap items-start justify-between gap-3 mb-3">
      <div><div class="flex items-center gap-2"><div class="text-base font-bold text-white">Earnings Calendar</div>${methBtn('earnings')}</div>
        <div class="text-[11px] text-slate-500 mt-0.5">07 기업 분석에 정리 중인 <b class="text-slate-300">${cos.length}개</b> 기업만 · 발표 시각은 <b class="text-slate-300">한국 시간</b> · 앞으로 7일 안 발표 <b class="text-amber-300">${next7}개</b></div></div>
      <div class="flex flex-wrap gap-1 bg-slate-950 border border-slate-800 rounded-lg p-1">${Object.entries(ranges).map(([k, v]) => `<button onclick="NT_EC.range='${k}';ntRenderEarnings($('nt-earnings'))" class="px-3 py-1 rounded-md text-xs font-semibold ${k === NT_EC.range ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${v[0]}</button>`).join('')}</div>
    </div>
    <div class="overflow-x-auto"><table class="w-full text-sm"><thead><tr class="text-[10px] text-slate-500 uppercase"><th class="text-left font-normal px-3 py-1">발표 (한국 시간)</th><th class="text-left font-normal px-2">기업</th><th class="text-left font-normal px-2">섹터</th><th class="text-left font-normal px-2">분기 · 미국 날짜</th><th class="text-right font-normal px-2">EPS 예상${back ? ' / 실제' : ''}</th><th class="text-right font-normal px-2">${back ? 'EPS 서프라이즈' : ''}</th><th class="text-right font-normal px-2">매출 예상${back ? ' / 실제' : ''}</th><th></th></tr></thead>
      <tbody>${body || `<tr><td colspan="8" class="py-10 text-center text-slate-500 text-sm">${rl} 안에 발표하는 07 기업이 없습니다</td></tr>`}</tbody></table></div>
    ${noDate.length ? `<div class="mt-4 text-[11px] text-slate-500"><b class="text-slate-400">앞으로 100일 안 일정이 아직 안 잡힌 기업 ${noDate.length}개:</b> ${noDate.map(c => `<button onclick="ntGo('${c.id}','table')" class="font-mono text-slate-300 hover:text-white mr-1.5">${esc(ntTicker(c))}</button>`).join('')}</div>` : ''}
    <div class="mt-3 text-[10px] text-slate-500 leading-relaxed">장전 = 미국 개장(09:30 ET) 전 발표 → 한국 시간으로 그날 밤 개장 전 · 장후 = 미국 마감(16:00 ET) 뒤 발표 → 한국 시간으로 다음 날 새벽. Finnhub는 정확한 분 단위 시각 대신 장전/장후/장중만 알려줘서, 표시 시각은 개장·마감 시각 기준입니다(서머타임 자동 반영). 일정은 회사 확정 전 '예상일'일 수 있어 발표 직전 IR 공지로 확인하세요. 데이터: ${esc(NT_EC.data.source || 'Finnhub')} · ${esc(String(NT_EC.data.generatedAt || '').slice(0, 10))} 갱신</div>
  </div>`;
}
