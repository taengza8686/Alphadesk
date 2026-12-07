// 텔레그램 채널 글 → 07-2 기업 분석 / 기업 / News Flow / [YYYY-MM-DD] 페이지에 덧붙이기
import { now, newId, sanitize, stripText } from './notes.js';

const ROOT_RE = /기업\s*분석|company/i;
const NF_RE = /^news\s*flow$/i;
export const INBOX_TITLE = '📥 텔레그램 미분류';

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
  const meta = [`<a href="${esc(postLink(it))}" target="_blank" rel="noopener">텔레그램 원문</a>`];
  if (it.fwd) meta.push(`출처: ${esc(it.fwd)}`);
  if (opts.unknown?.length) meta.push(`07-2에 없는 티커: ${esc(opts.unknown.join(', '))}`);
  if (opts.edited) meta.push('수정됨');
  return `<p><strong>🕘 ${head}</strong> · ${meta.join(' · ')}</p><p>${sanitize(it.html)}</p><hr>`;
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

// 한 글 처리. edited=true면 이전에 넣은 블록을 새 내용으로 교체
export async function fileItem(db, it, edited = false) {
  if (!String(it.text || '').trim()) return { skipped: 'empty' };
  const day = kst(it.date).slice(0, 10);
  const tks = tickersOf(it.text);
  const root = await companyRoot(db);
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
    await place(page, block(it, { edited }));
  }
  if (!targets.length || unknown.length) {
    const pid = root ? root.id : null;   // 07-2 기업 분석 트리 맨 아래에 보이도록
    const inbox = (await kids(db, pid)).find(n => (n.title || '').trim() === INBOX_TITLE)?.id || await createNode(db, pid, INBOX_TITLE, 9999);
    await place(inbox, block(it, { inbox: true, unknown, edited }));
  }
  return { tickers: tks, matched: targets.map(c => c.title), unknown, pages: done.length };
}
