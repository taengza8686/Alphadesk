// 텔레그램 채널 글 → 07-2 기업 분석 / 기업 / News Flow / [YYYY-MM-DD] 페이지에 덧붙이기
import { now, newId, sanitize, stripText } from './notes.js';

const ROOT_RE = /기업\s*분석|company/i;
const NF_RE = /^news\s*flow$/i;
export const INBOX_TITLE = '📥 텔레그램 미분류';
export const ALIAS_TITLE = '🏷️ 텔레그램 회사명 별칭';
export const DAILY_TITLE = '🗞️ 일자별 기업 뉴스';
export const MARKET_TITLE = '📈 Market News';
export const MARKET_TAGS = new Set(['SPX', 'NDX']);   // 이 해시태그가 달린 글 → 07-1 Market Review / 📈 Market News / [날짜]
const MR_ROOT_RE = /market\s*review|시황/i;
const NO_CO = '미분류';
const TICK_RE = /\(([A-Z0-9][A-Z0-9.\-]{0,9})(?:\s+(?:US|UN|UW|UQ|LN|JP|KS|HK))?\)\s*$/;
// 한글 별칭 기본값(07-2에 있는 기업만 별칭 페이지에 채움 — 이후 페이지에서 직접 고치기)
const KO_SEED = {
  NVDA: ['엔비디아'], AMD: ['AMD'], INTC: ['인텔'], AVGO: ['브로드컴'], MU: ['마이크론'], TSM: ['TSMC', '대만반도체'], ASML: ['ASML'], QCOM: ['퀄컴'],
  MRVL: ['마벨'], ARM: ['ARM홀딩스', 'Arm'], AMAT: ['어플라이드 머티어리얼즈', '어플라이드머티어리얼즈'], LRCX: ['램리서치'], KLAC: ['KLA'], TXN: ['텍사스 인스트루먼트'],
  ADI: ['아날로그디바이스'], NXPI: ['NXP'], ON: ['온세미'], MCHP: ['마이크로칩'], SNPS: ['시놉시스'], CDNS: ['케이던스'], SMCI: ['슈퍼마이크로'], DELL: ['델 테크놀로지스'],
  HPE: ['HPE'], ANET: ['아리스타'], CSCO: ['시스코'], COHR: ['코히런트'], LITE: ['루멘텀'], FN: ['패브리넷'], CIEN: ['시에나'], CRDO: ['크레도'], ALAB: ['아스테라랩스'],
  VRT: ['버티브'], ETN: ['이튼'], GEV: ['GE 버노바', 'GE버노바'], VST: ['비스트라'], CEG: ['컨스텔레이션 에너지'], AAPL: ['애플'], MSFT: ['마이크로소프트'],
  GOOGL: ['구글', '알파벳'], GOOG: ['구글', '알파벳'], AMZN: ['아마존'], META: ['메타'], TSLA: ['테슬라'], NFLX: ['넷플릭스'], ORCL: ['오라클'], CRM: ['세일즈포스'],
  PLTR: ['팔란티어'], ADBE: ['어도비'], NOW: ['서비스나우'], SNOW: ['스노우플레이크'], CRWD: ['크라우드스트라이크'], PANW: ['팔로알토'], IBM: ['IBM'], WDC: ['웨스턴디지털'],
  STX: ['씨게이트'], SNDK: ['샌디스크'], GLW: ['코닝'], APH: ['암페놀'], TER: ['테라다인'], ENTG: ['엔테그리스'], MPWR: ['모놀리식 파워'],
  LLY: ['일라이릴리', '릴리'], NVO: ['노보노디스크'], JPM: ['JP모건', 'JP모간'], BRK: ['버크셔'], WMT: ['월마트'], COST: ['코스트코'], UBER: ['우버'], COIN: ['코인베이스'],
  BA: ['보잉'], CAT: ['캐터필러'], RTX: ['RTX'], LMT: ['록히드마틴'], XOM: ['엑슨모빌'], CVX: ['셰브론'], OKLO: ['오클로'], SMR: ['뉴스케일'], CCJ: ['카메코'],
  IONQ: ['아이온큐'], RGTI: ['리게티'], AAOI: ['어플라이드 옵토', 'AAOI'], NBIS: ['네비우스'], CRWV: ['코어위브'], APP: ['앱러빈'], SHOP: ['쇼피파이'], DDOG: ['데이터독'],
  MDB: ['몽고DB'], NET: ['클라우드플레어'], ZS: ['지스케일러'], AVAV: ['에어로바이론먼트'], RKLB: ['로켓랩'], ASTS: ['AST스페이스모바일'], KEYS: ['키사이트'], AMKR: ['앰코'],
};
const EN_STOP = new Set(['ALL', 'NOW', 'CAT', 'KEY', 'ARE', 'FOR', 'CEO', 'CFO', 'COO', 'USA', 'ETF', 'IPO', 'GDP', 'CPI', 'PPI', 'FED', 'EPS', 'YOY', 'QOQ', 'NEW', 'ONE', 'TWO',
  'BIG', 'CAN', 'HAS', 'ANY', 'SEE', 'WAY', 'OUT', 'LOW', 'HIGH', 'REAL', 'OPEN', 'FAST', 'TRUE', 'BEST', 'GOOD', 'LIFE', 'PLAY', 'CASH', 'NEXT', 'EDGE', 'CORE', 'HOOD', 'WELL']);
const SUFFIX = /(,?\s+(inc\.?|incorporated|corporation|corp\.?|company|co\.?|ltd\.?|limited|plc|holdings?|group|n\.v\.|s\.a\.|se|ag|class [a-c]|adr|the))+$/i;
const isHangul = c => /[\uac00-\ud7a3]/.test(c || '');
const KO_PARTICLE = new Set([...'가는은이의에와과도를을로랑만까부께']);

export async function tgSecret(token) {   // 웹훅 비밀값 = 봇 토큰의 SHA-256 (토큰을 아는 쪽만 계산 가능)
  const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(String(token || '').trim()));
  return Array.from(new Uint8Array(h), b => b.toString(16).padStart(2, '0')).join('');
}
const kst = unix => new Date(Number(unix) * 1000 + 9 * 3600e3).toISOString();
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const escRe = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

// #NVDA, $TSM → ['NVDA','TSM']  (앞이 글자·숫자면 무시: 'AT&T$5' 등)
export function tickersOf(text) {
  const out = new Set(); const re = /(^|[^A-Za-z0-9_&])[#$]([A-Za-z][A-Za-z0-9.]{0,9})(?![A-Za-z0-9])/g; let m;
  while ((m = re.exec(String(text || '')))) out.add(m[2].replace(/\.+$/, '').toUpperCase());
  return [...out];
}

// Bot API 메시지 → 본문 HTML (링크 엔티티만 살리고 나머지는 글자 그대로)
export function botToHtml(text, entities = []) {
  const ls = (entities || []).filter(e => e.type === 'url' || e.type === 'text_link').sort((a, b) => a.offset - b.offset);
  let out = '', i = 0;
  for (const e of ls) {
    if (e.offset < i) continue;
    out += esc(text.slice(i, e.offset));
    const t = text.slice(e.offset, e.offset + e.length), href = e.type === 'url' ? (/^https?:\/\//i.test(t) ? t : 'https://' + t) : e.url;
    out += `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(t)}</a>`; i = e.offset + e.length;
  }
  out += esc(text.slice(i));
  return out.replace(/\r?\n/g, '<br>');
}

export function fromBot(p) {
  const text = p.text || p.caption || '';
  const fo = p.forward_origin;
  const fwd = fo ? (fo.chat?.title || fo.sender_user?.first_name || fo.sender_user_name || fo.sender_chat?.title || '') : (p.forward_from_chat?.title || '');
  return { chatId: String(p.chat.id), chatTitle: p.chat.title || '', username: p.chat.username || '', msgId: p.message_id, date: p.date,
           html: botToHtml(text, p.entities || p.caption_entities), text, fwd };
}

function postLink(it) {
  if (it.username) return `https://t.me/${it.username}/${it.msgId}`;
  const cid = String(it.chatId).replace(/^-100/, '');
  return `https://t.me/c/${cid}/${it.msgId}`;
}
function block(it, opts = {}) {
  const ts = kst(it.date), day = ts.slice(0, 10), hm = ts.slice(11, 16);
  const head = `${opts.inbox ? `[${day}] ` : ''}${hm}`;
  const cos = opts.cos ? ` · <strong>🏢 ${esc(opts.cos.length ? opts.cos.join(' · ') : NO_CO)}</strong>` : '';
  const meta = [`<a href="${esc(postLink(it))}" target="_blank" rel="noopener">텔레그램 원문</a>`];
  if (it.fwd) meta.push(`출처: ${esc(it.fwd)}`);
  if (opts.unknown?.length) meta.push(`07-2에 없는 티커: ${esc(opts.unknown.join(', '))}`);
  if (opts.byName) meta.push('자동 분류(회사명)');
  if (opts.edited) meta.push('수정됨');
  return `<p><strong>🕘 ${head}</strong>${cos} · ${meta.join(' · ')}</p><p>${sanitize(it.html)}</p><hr>`;
}

async function kids(db, pid) {
  return (await db.prepare('SELECT id, title FROM nodes WHERE parent_id IS ? AND deleted_at IS NULL').bind(pid).all()).results || [];
}
async function createNode(db, parent, title, sort) {
  const id = newId(), t = now();
  await db.prepare("INSERT INTO nodes (id, parent_id, title, sort, html, text, source, rev, created_at, updated_at, updated_by) VALUES (?, ?, ?, ?, '', '', 'telegram', 1, ?, ?, 'telegram')")
    .bind(id, parent, title, sort, t, t).run();
  return id;
}
async function ensureChild(db, pid, re, title, sort) {
  const k = (await kids(db, pid)).find(n => re.test((n.title || '').trim()));
  return k ? k.id : createNode(db, pid, title, sort);
}
async function marketDayPage(db, day) {
  const r = (await kids(db, null)).find(n => MR_ROOT_RE.test(n.title || ''));
  const pid = r ? r.id : null;
  const f = (await kids(db, pid)).find(n => (n.title || '').trim() === MARKET_TITLE)?.id || await createNode(db, pid, MARKET_TITLE, -999999999);
  await archiveDaily(db, f);                 // 지난달 일자 페이지 → 'YYYY년 MM월' 폴더
  const curM = kst(Date.now() / 1000).slice(0, 7), ym = day.slice(0, 7);
  const parent = ym < curM ? await monthFolder(db, f, ym) : f;
  return ensureChild(db, parent, new RegExp(`^\\[${day}\\]$`), `[${day}]`, -Number(day.replace(/-/g, '')));
}
async function removeBlock(db, pageId, chat, msg) {
  const prev = await db.prepare('SELECT block FROM tg_posts WHERE chat_id = ? AND msg_id = ? AND node_id = ?').bind(chat, msg, pageId).first();
  if (!prev) return false;
  const cur = await db.prepare('SELECT html FROM nodes WHERE id = ?').bind(pageId).first();
  const h = (cur?.html || '').replace(prev.block, '');
  await db.prepare("UPDATE nodes SET html = ?, text = ?, rev = rev + 1, updated_at = ?, updated_by = 'telegram' WHERE id = ?").bind(h, stripText(h).slice(0, 200000), now(), pageId).run();
  await db.prepare('DELETE FROM tg_posts WHERE chat_id = ? AND msg_id = ? AND node_id = ?').bind(chat, msg, pageId).run();
  return true;
}
async function companyRoot(db) { return (await kids(db, null)).find(n => ROOT_RE.test(n.title || '')) || null; }
async function findCompany(db, rootId, T) {
  const rs = (await db.prepare('SELECT id, title, parent_id FROM nodes WHERE deleted_at IS NULL AND title LIKE ?').bind(`%(${T}%`).all()).results || [];
  const re = new RegExp(`\\(${escRe(T)}(?:\\s+(?:US|UN|UW|UQ|LN|JP|KS|HK))?\\)\\s*$`, 'i');
  for (const r of rs.filter(x => re.test(x.title || ''))) {
    let pid = r.parent_id, g = 0;
    while (pid && g++ < 8) {
      if (pid === rootId) return r;
      pid = (await db.prepare('SELECT parent_id FROM nodes WHERE id = ?').bind(pid).first())?.parent_id;
    }
  }
  return null;
}
// 07-2 / 🗞️ 일자별 기업 뉴스 / [YYYY-MM-DD] — 그날 텔레그램으로 들어온 글을 기업 구분 없이 한곳에 (글 하나당 한 번)
// 지난달 일자 페이지는 'YYYY년 MM월' 폴더로 묶음(한국 시간 기준 달이 바뀌면 다음 글이 들어올 때 자동 정리)
const monthTitle = ym => `${ym.slice(0, 4)}년 ${ym.slice(5, 7)}월`;
async function monthFolder(db, f, ym) {
  return ensureChild(db, f, new RegExp(`^${ym.slice(0, 4)}년\\s*${ym.slice(5, 7)}월$`), monthTitle(ym), -(Number(ym.replace('-', '')) * 100 + 32));
}
const ARCHIVED = new Set();
async function archiveDaily(db, f) {
  const curM = kst(Date.now() / 1000).slice(0, 7);
  if (ARCHIVED.has(f + curM)) return;
  for (const n of await kids(db, f)) {
    const d = ((n.title || '').trim().match(/^\[(\d{4}-\d{2})-\d{2}\]$/) || [])[1];
    if (d && d < curM) await db.prepare('UPDATE nodes SET parent_id = ?, updated_at = ? WHERE id = ?').bind(await monthFolder(db, f, d), now(), n.id).run();
  }
  ARCHIVED.add(f + curM);
}
async function dailyFolder(db, root) {
  const pid = root ? root.id : null;
  return (await kids(db, pid)).find(n => (n.title || '').trim() === DAILY_TITLE)?.id || await createNode(db, pid, DAILY_TITLE, 9998);
}
async function dailyDayIds(db, f) {           // 일자 페이지 전체(월 폴더 안 포함)
  const out = new Set();
  for (const n of await kids(db, f)) { if (/^\[\d{4}-\d{2}-\d{2}\]$/.test((n.title || '').trim())) out.add(n.id); else for (const c of await kids(db, n.id)) out.add(c.id); }
  return out;
}
async function dailyPage(db, root, day) {
  const f = await dailyFolder(db, root);
  await archiveDaily(db, f);
  const curM = kst(Date.now() / 1000).slice(0, 7), ym = day.slice(0, 7);
  const parent = ym < curM ? await monthFolder(db, f, ym) : f;
  return ensureChild(db, parent, new RegExp(`^\\[${day}\\]$`), `[${day}]`, -Number(day.replace(/-/g, '')));
}
const coLabel = t => { const m = String(t || '').trim().match(/^(.*?)\s*\(([A-Z0-9.\-]+)(?:\s+[A-Z]{2})?\)\s*$/); return m ? `${cleanName(m[1]) || m[1]} (${m[2]})` : String(t || '').trim(); };

async function append(db, pageId, html) {
  const cur = await db.prepare('SELECT html FROM nodes WHERE id = ?').bind(pageId).first();
  const nh = (cur?.html || '') + html;
  await db.prepare("UPDATE nodes SET html = ?, text = ?, rev = rev + 1, updated_at = ?, updated_by = 'telegram' WHERE id = ?")
    .bind(nh, stripText(nh).slice(0, 200000), now(), pageId).run();
}
async function replaceOrAppend(db, pageId, oldB, newB) {
  const cur = await db.prepare('SELECT html FROM nodes WHERE id = ?').bind(pageId).first();
  const h = cur?.html || '';
  const nh = oldB && h.includes(oldB) ? h.replace(oldB, newB) : h + newB;
  await db.prepare("UPDATE nodes SET html = ?, text = ?, rev = rev + 1, updated_at = ?, updated_by = 'telegram' WHERE id = ?")
    .bind(nh, stripText(nh).slice(0, 200000), now(), pageId).run();
}

function cleanName(n) { let x = String(n || '').replace(/^the\s+/i, '').trim(); for (let g = 0; g < 4; g++) x = x.replace(SUFFIX, '').trim(); return x.replace(/[,.]$/, '').trim(); }
// 회사명 사전: 07-2 기업 제목(영문명) + 별칭 페이지(한글 등)
export async function aliasTable(db, root) {
  const rs = (await db.prepare("SELECT id, title FROM nodes WHERE deleted_at IS NULL AND title LIKE '%(%)%'").all()).results || [];
  const cos = [];
  for (const r of rs) { const m = (r.title || '').match(TICK_RE); if (m) cos.push({ T: m[1].toUpperCase(), en: cleanName((r.title || '').replace(TICK_RE, '')) }); }
  const user = [];
  if (root) {
    let pg = (await kids(db, root.id)).find(n => (n.title || '').trim() === ALIAS_TITLE);
    if (!pg) {   // 처음 한 번: 07-2에 있는 기업의 기본 한글 별칭으로 채움
      const have = new Set(cos.map(c => c.T));
      const lines = Object.entries(KO_SEED).filter(([t, a]) => have.has(t) && a.length).map(([t, a]) => `<p>${esc(a.join(', '))} = ${t}</p>`);
      const html = '<p># 텔레그램 글에 #티커/$티커가 없을 때 쓰는 회사명 별칭입니다. 한 줄에 "별칭1, 별칭2 = 티커". #으로 시작하는 줄은 무시.</p><p># 영문 회사명(07-2 기업 제목)은 자동으로 인식하므로 따로 적지 않아도 됩니다.</p>' + lines.join('');
      const id = await createNode(db, root.id, ALIAS_TITLE, 9998);
      await db.prepare('UPDATE nodes SET html = ?, text = ? WHERE id = ?').bind(html, stripText(html), id).run();
      pg = { id };
    }
    const row = await db.prepare('SELECT html FROM nodes WHERE id = ?').bind(pg.id).first();
    for (const line of stripText(row?.html || '').split('\n')) {
      const t = line.trim(); if (!t || t.startsWith('#')) continue;
      const m = t.match(/^(.+?)\s*=\s*([A-Za-z0-9.\-]{1,10})\s*$/); if (!m) continue;
      for (const a of m[1].split(/[,，、]/).map(x => x.trim()).filter(x => x.length >= 2)) user.push({ a, T: m[2].toUpperCase() });
    }
  }
  return { cos, user };
}
const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
function hitLatin(text, w, caseSensitive = true) {
  const re = new RegExp(`(^|[^A-Za-z0-9])${reEsc(w)}(?![A-Za-z0-9])`, caseSensitive ? '' : 'i'); return re.test(text);
}
function hitHangul(text, w) {   // 한글은 조사가 붙으므로 부분 일치 + 바로 뒤가 한글이면 조사일 때만 (인텔 ≠ 인텔리전스)
  let i = text.indexOf(w);
  while (i >= 0) { const nx = text[i + w.length], pv = text[i - 1]; if ((!isHangul(nx) || KO_PARTICLE.has(nx)) && !isHangul(pv)) return true; i = text.indexOf(w, i + 1); }
  return false;
}
export function namesIn(text, tbl) {
  const t = String(text || ''), out = new Set();
  for (const c of tbl.cos) {
    if (c.en && c.en.length >= 4 && hitLatin(t, c.en)) out.add(c.T);
    else if (c.T.length >= 3 && !EN_STOP.has(c.T) && /^[A-Z]+$/.test(c.T) && hitLatin(t, c.T)) out.add(c.T);   // 본문의 맨 티커(대문자 단어)
  }
  for (const u of tbl.user) { if (/[\uac00-\ud7a3]/.test(u.a) ? hitHangul(t, u.a) : hitLatin(t, u.a)) out.add(u.T); }
  return [...out];
}

// 한 글 처리. edited=true면 이전에 넣은 블록을 새 내용으로 교체
export async function fileItem(db, it, edited = false) {
  if (!String(it.text || '').trim()) return { skipped: 'empty' };
  const day = kst(it.date).slice(0, 10);
  const all = tickersOf(it.text), mkt = all.filter(t => MARKET_TAGS.has(t));
  let tks = all.filter(t => !MARKET_TAGS.has(t)), how = 'tag';
  const root = await companyRoot(db);
  if (!tks.length && !mkt.length && root) { tks = namesIn(it.text, await aliasTable(db, root)); how = 'name'; }
  const targets = [], unknown = [];
  for (const T of tks) {
    const co = root ? await findCompany(db, root.id, T) : null;
    if (co) targets.push(co); else unknown.push(T);
  }
  const done = [];
  const place = async (pageId, html) => {
    const prev = await db.prepare('SELECT block FROM tg_posts WHERE chat_id = ? AND msg_id = ? AND node_id = ?').bind(String(it.chatId), it.msgId, pageId).first();
    if (prev && !edited) return;                         // 같은 글 재전송·재가져오기 → 건너뜀
    if (prev) await replaceOrAppend(db, pageId, prev.block, html); else await append(db, pageId, html);
    await db.prepare('INSERT OR REPLACE INTO tg_posts (chat_id, msg_id, node_id, block, created_at) VALUES (?, ?, ?, ?, ?)').bind(String(it.chatId), it.msgId, pageId, html, now()).run();
    done.push(pageId);
  };
  const ymd = Number(day.replace(/-/g, ''));
  for (const co of targets) {
    const nf = await ensureChild(db, co.id, NF_RE, 'News Flow', 99);
    const page = await ensureChild(db, nf, new RegExp(`^\\[${day}\\]$`), `[${day}]`, -ymd);   // 최신 날짜가 위로
    await place(page, block(it, { edited, byName: how === 'name' }));
  }
  if (how === 'name') unknown.length = 0;   // 회사명으로 찾은 경우엔 '없는 티커' 개념이 없음
  if (mkt.length) {                          // #SPX·#NDX → Market News 일자별 페이지
    await place(await marketDayPage(db, day), block(it, { edited, cos: mkt.map(t => '#' + t) }).replace('<strong>🏢 ', '<strong>📈 '));
    if (!tks.length) return { tickers: all, how: 'market', matched: [], unknown: [], pages: done.length };
  }
  // 일자별 기업 뉴스: 같은 글은 그날 페이지에 한 번만, 맨 앞에 관련 기업 표시
  await place(await dailyPage(db, root, day), block(it, { edited, unknown, byName: how === 'name' && targets.length > 0, cos: [...new Set(targets.map(c => coLabel(c.title)))] }));
  if (!targets.length || unknown.length) {
    const pid = root ? root.id : null;   // 07-2 기업 분석 트리 맨 아래에 보이도록
    const inbox = (await kids(db, pid)).find(n => (n.title || '').trim() === INBOX_TITLE)?.id || await createNode(db, pid, INBOX_TITLE, 9999);
    await place(inbox, block(it, { inbox: true, unknown, edited }));
  }
  return { tickers: tks, how, matched: targets.map(c => c.title), unknown, pages: done.length };
}

// 미분류에 쌓인 글을 회사명 사전으로 다시 분류 (찾은 것만 기업 News Flow로 옮김)
export async function reclassifyInbox(db, after = '', limit = 3) {
  const root = await companyRoot(db); if (!root) return { done: true, moved: 0, checked: 0 };
  const inbox = (await kids(db, root.id)).find(n => (n.title || '').trim() === INBOX_TITLE); if (!inbox) return { done: true, moved: 0, checked: 0 };
  const tbl = await aliasTable(db, root);
  const rows = (await db.prepare("SELECT chat_id, msg_id, block FROM tg_posts WHERE node_id = ? AND (chat_id || ':' || printf('%012d', msg_id)) > ? ORDER BY chat_id, msg_id LIMIT ?")
    .bind(inbox.id, after, limit).all()).results || [];
  let moved = 0, cursor = after;
  for (const r of rows) {
    cursor = `${r.chat_id}:${String(r.msg_id).padStart(12, '0')}`;
    const b = r.block || '';
    if (/07-2에 없는 티커/.test(b)) continue;                     // 티커를 달았는데 기업이 없던 글은 그대로 둠
    const body = (b.match(/<\/p><p>([\s\S]*)<\/p><hr>$/) || [])[1] || '';
    const T = namesIn(stripText(body), tbl); if (!T.length) continue;
    const day = (b.match(/\[(\d{4}-\d{2}-\d{2})\]/) || [])[1]; if (!day) continue;
    const nb = b.replace(`[${day}] `, '').replace('텔레그램 원문</a>', '텔레그램 원문</a> · 자동 분류(회사명)');
    let ok = 0;
    for (const t of T) {
      const co = await findCompany(db, root.id, t); if (!co) continue;
      const nf = await ensureChild(db, co.id, NF_RE, 'News Flow', 99);
      const page = await ensureChild(db, nf, new RegExp(`^\\[${day}\\]$`), `[${day}]`, -Number(day.replace(/-/g, '')));
      const prev = await db.prepare('SELECT 1 FROM tg_posts WHERE chat_id = ? AND msg_id = ? AND node_id = ?').bind(r.chat_id, r.msg_id, page).first();
      if (!prev) { await append(db, page, nb); await db.prepare('INSERT OR REPLACE INTO tg_posts (chat_id, msg_id, node_id, block, created_at) VALUES (?, ?, ?, ?, ?)').bind(r.chat_id, r.msg_id, page, nb, now()).run(); }
      ok++;
    }
    if (ok) {
      const dp = await dailyPage(db, root, day);
      const dprev = await db.prepare('SELECT block FROM tg_posts WHERE chat_id = ? AND msg_id = ? AND node_id = ?').bind(r.chat_id, r.msg_id, dp).first();
      if (dprev?.block) {
        const labs = [];
        for (const t of T) { const co = await findCompany(db, root.id, t); if (co) labs.push(coLabel(co.title)); }
        const nd = dprev.block.replace(`🏢 ${NO_CO}`, `🏢 ${esc([...new Set(labs)].join(' · '))}`).replace('텔레그램 원문</a>', '텔레그램 원문</a> · 자동 분류(회사명)');
        await replaceOrAppend(db, dp, dprev.block, nd);
        await db.prepare('UPDATE tg_posts SET block = ? WHERE chat_id = ? AND msg_id = ? AND node_id = ?').bind(nd, r.chat_id, r.msg_id, dp).run();
      }
      const cur = await db.prepare('SELECT html FROM nodes WHERE id = ?').bind(inbox.id).first();
      const nh = (cur?.html || '').replace(b, '');
      await db.prepare("UPDATE nodes SET html = ?, text = ?, rev = rev + 1, updated_at = ?, updated_by = 'telegram' WHERE id = ?").bind(nh, stripText(nh).slice(0, 200000), now(), inbox.id).run();
      await db.prepare('DELETE FROM tg_posts WHERE chat_id = ? AND msg_id = ? AND node_id = ?').bind(r.chat_id, r.msg_id, inbox.id).run();
      moved++;
    }
  }
  return { done: rows.length < limit, moved, checked: rows.length, cursor };
}

// 이미 기업 News Flow·미분류에 들어간 과거 글로 일자별 기업 뉴스 채우기 (편집자 버튼, 몇 건씩 반복 호출)
export async function backfillDaily(db, after = '', limit = 20) {
  const root = await companyRoot(db); if (!root) return { done: true, added: 0, checked: 0 };
  const daily = (await kids(db, root.id)).find(n => (n.title || '').trim() === DAILY_TITLE);
  if (daily) await archiveDaily(db, daily.id);
  const dayIds = daily ? await dailyDayIds(db, daily.id) : new Set();
  const keys = (await db.prepare("SELECT DISTINCT chat_id, msg_id FROM tg_posts WHERE (chat_id || ':' || printf('%012d', msg_id)) > ? ORDER BY chat_id, msg_id LIMIT ?").bind(after, limit).all()).results || [];
  let added = 0, cursor = after;
  for (const k of keys) {
    cursor = `${k.chat_id}:${String(k.msg_id).padStart(12, '0')}`;
    const rows = (await db.prepare('SELECT p.node_id, p.block, n.title, n.parent_id FROM tg_posts p LEFT JOIN nodes n ON n.id = p.node_id WHERE p.chat_id = ? AND p.msg_id = ?').bind(k.chat_id, k.msg_id).all()).results || [];
    if (rows.some(r => dayIds.has(r.node_id))) continue;                         // 이미 있음
    let day = null, src = null; const labs = [];
    for (const r of rows) {
      if (!r.title) continue;                                                    // 지워진 페이지
      const dm = (r.title.match(/^\[(\d{4}-\d{2}-\d{2})\]$/) || [])[1];
      if (dm) {                                                                  // 기업 / News Flow / [날짜]
        const nf = await db.prepare('SELECT parent_id FROM nodes WHERE id = ?').bind(r.parent_id).first();
        const co = nf ? await db.prepare('SELECT title FROM nodes WHERE id = ?').bind(nf.parent_id).first() : null;
        if (co) labs.push(coLabel(co.title));
        day = day || dm; src = src || r.block;
      } else if (r.title.trim() === INBOX_TITLE) {
        day = day || (r.block.match(/\[(\d{4}-\d{2}-\d{2})\]/) || [])[1];
        src = src || (r.block || '').replace(/\[\d{4}-\d{2}-\d{2}\] /, '');
      }
    }
    if (!day || !src) continue;
    const lab = ` · <strong>🏢 ${esc(labs.length ? [...new Set(labs)].join(' · ') : NO_CO)}</strong>`;
    const nb = src.replace(/^(<p><strong>🕘 [^<]*<\/strong>)/, `$1${lab}`);
    const dp = await dailyPage(db, root, day); dayIds.add(dp);
    await append(db, dp, nb);
    await db.prepare('INSERT OR REPLACE INTO tg_posts (chat_id, msg_id, node_id, block, created_at) VALUES (?, ?, ?, ?, ?)').bind(k.chat_id, k.msg_id, dp, nb, now()).run();
    added++;
  }
  return { done: keys.length < limit, added, checked: keys.length, cursor };
}

// 과거 글 중 #SPX·#NDX 달린 글 → Market News로 옮기기 (미분류·일자별 기업 뉴스에 시장 글만 들어가 있던 것은 거기서 뺌)
export async function backfillMarket(db, after = '', limit = 20) {
  const root = await companyRoot(db);
  const inbox = root ? (await kids(db, root.id)).find(n => (n.title || '').trim() === INBOX_TITLE) : null;
  const daily = root ? (await kids(db, root.id)).find(n => (n.title || '').trim() === DAILY_TITLE) : null;
  const dayIds = daily ? await dailyDayIds(db, daily.id) : new Set();
  const keys = (await db.prepare("SELECT DISTINCT chat_id, msg_id FROM tg_posts WHERE (chat_id || ':' || printf('%012d', msg_id)) > ? ORDER BY chat_id, msg_id LIMIT ?").bind(after, limit).all()).results || [];
  let moved = 0, cursor = after;
  for (const k of keys) {
    cursor = `${k.chat_id}:${String(k.msg_id).padStart(12, '0')}`;
    const rows = (await db.prepare('SELECT p.node_id, p.block, n.title, n.parent_id FROM tg_posts p LEFT JOIN nodes n ON n.id = p.node_id WHERE p.chat_id = ? AND p.msg_id = ?').bind(k.chat_id, k.msg_id).all()).results || [];
    const src = rows.find(r => r.block)?.block || '';
    const body = (src.match(/<\/p><p>([\s\S]*)<\/p><hr>$/) || [])[1] || '';
    const all = tickersOf(stripText(body)), mkt = all.filter(t => MARKET_TAGS.has(t));
    if (!mkt.length) continue;
    let day = null;
    for (const r of rows) {
      day = day || (r.title || '').match(/^\[(\d{4}-\d{2}-\d{2})\]$/)?.[1] || (r.block || '').match(/\[(\d{4}-\d{2}-\d{2})\]/)?.[1];
    }
    if (!day) continue;
    const mp = await marketDayPage(db, day);
    if (!rows.some(r => r.node_id === mp)) {
      const head = src.replace(/\[\d{4}-\d{2}-\d{2}\] /, '').replace(/ · <strong>🏢 [^<]*<\/strong>/, '').replace(/ · 07-2에 없는 티커: [^·<]*/, '');
      const nb = head.replace(/^(<p><strong>🕘 [^<]*<\/strong>)/, `$1 · <strong>📈 ${esc(mkt.map(t => '#' + t).join(' · '))}</strong>`);
      await append(db, mp, nb);
      await db.prepare('INSERT OR REPLACE INTO tg_posts (chat_id, msg_id, node_id, block, created_at) VALUES (?, ?, ?, ?, ?)').bind(k.chat_id, k.msg_id, mp, nb, now()).run();
      moved++;
    }
    if (!all.some(t => !MARKET_TAGS.has(t))) {               // 시장 태그만 단 글 → 미분류·일자별 기업 뉴스에서 제거
      if (inbox) await removeBlock(db, inbox.id, k.chat_id, k.msg_id);
      for (const r of rows) if (dayIds.has(r.node_id)) await removeBlock(db, r.node_id, k.chat_id, k.msg_id);
    }
  }
  return { done: keys.length < limit, moved, checked: keys.length, cursor };
}
