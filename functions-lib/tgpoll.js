// 공개 채널 미리보기(t.me/s/<채널>) 읽기 — 다른 봇(예: Muse 예약 게시)이 올린 글은 텔레그램이 우리 봇 웹훅으로 보내주지 않으므로
// 공개 웹 미리보기를 주기적으로 읽어 웹훅이 놓친 글만 같은 경로(fileItem)로 넣는다. 중복은 tg_posts(chat_id, msg_id)로 판단.
import { fileItem } from './telegram.js';

const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
const decode = s => String(s || '').replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) =>
  e[0] === '#' ? String.fromCodePoint(e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10)) : (ENT[e.toLowerCase()] ?? m));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// 미리보기 본문 HTML → { text, html } (줄바꿈·외부 링크만 살림)
export function previewToItem(inner) {
  let text = '', html = '', link = null, ltext = '';
  const re = /<(\/?)([a-z0-9-]+)([^>]*)>|([^<]+)/gi; let m;
  while ((m = re.exec(inner))) {
    if (m[4] != null) { const t = decode(m[4]); text += t; if (link) ltext += t; else html += esc(t); continue; }
    const close = m[1] === '/', tag = m[2].toLowerCase(), attrs = m[3] || '';
    if (tag === 'br') { text += '\n'; if (link) ltext += '\n'; else html += '<br>'; }
    else if (tag === 'a' && !close) { const h = decode((attrs.match(/href="([^"]*)"/i) || [])[1] || ''); link = /^https?:\/\//i.test(h) ? h : ''; ltext = ''; }
    else if (tag === 'a' && close && link !== null) { html += link ? `<a href="${esc(link)}" target="_blank" rel="noopener">${esc(ltext)}</a>` : esc(ltext).replace(/\n/g, '<br>'); link = null; }
  }
  if (link !== null) html += esc(ltext);
  return { text, html };
}

// t.me/s 페이지 → 글 목록
export function parsePreview(page, username) {
  const out = [], parts = String(page).split(/(?=<div class="tgme_widget_message_wrap)/);
  for (const p of parts) {
    const post = (p.match(/data-post="([^"\/]+)\/(\d+)"/) || []);
    if (!post[2] || post[1].toLowerCase() !== username.toLowerCase()) continue;
    const body = p.match(/<div class="tgme_widget_message_text js-message_text"[^>]*>([\s\S]*?)<\/div>/);
    const when = p.match(/<time[^>]*datetime="([^"]+)"/);
    if (!body || !when) continue;
    const fwd = p.match(/tgme_widget_message_forwarded_from_name[^>]*>([\s\S]*?)<\/(?:a|span)>\s*<\/(?:a|div)>/);
    const { text, html } = previewToItem(body[1]);
    out.push({ msgId: Number(post[2]), date: Math.floor(Date.parse(when[1]) / 1000), text, html,
               fwd: fwd ? decode(fwd[1].replace(/<[^>]+>/g, '')).trim() : '', edited: /tgme_widget_message_meta[\s\S]{0,200}edited/.test(p) });
  }
  return out;
}

async function channelInfo(env) {
  let chatId = String(env.TELEGRAM_CHANNEL_ID || '').trim();
  if (!chatId) chatId = (await env.NOTES_DB.prepare('SELECT chat_id, COUNT(*) n FROM tg_posts GROUP BY chat_id ORDER BY n DESC LIMIT 1').first())?.chat_id || '';
  if (!chatId) return null;
  const key = 'tg:chan:' + chatId;
  let info = env.PF_KV ? await env.PF_KV.get(key, 'json') : null;
  if (!info?.username) {
    const r = await fetch(`https://api.telegram.org/bot${String(env.TELEGRAM_BOT_TOKEN).trim()}/getChat?chat_id=${encodeURIComponent(chatId)}`);
    const j = await r.json().catch(() => null);
    if (!j?.ok || !j.result?.username) return { chatId, username: '', error: j?.description || '채널 사용자명 없음(비공개 채널)' };
    info = { username: j.result.username, title: j.result.title || '' };
    if (env.PF_KV) await env.PF_KV.put(key, JSON.stringify(info), { expirationTtl: 86400 });
  }
  return { chatId, ...info };
}

// force=false 이면 4분에 한 번만 실행
export async function pollPublic(env, { force = false, pages = 3 } = {}) {
  if (!env.TELEGRAM_BOT_TOKEN || !env.NOTES_DB) return { skipped: 'not configured' };
  if (!force && env.PF_KV) {
    const last = await env.PF_KV.get('tg:lastpoll');
    if (last && Date.now() - Date.parse(last) < 4 * 60e3) return { skipped: 'recent' };
    await env.PF_KV.put('tg:lastpoll', new Date().toISOString());
  }
  const ch = await channelInfo(env);
  if (!ch?.username) return { skipped: ch?.error || 'no channel' };
  const posts = [], cutoff = Date.now() / 1000 - 3 * 86400;     // 최근 3일 안의 글만 (그 이전은 07-2 '내보내기 가져오기'로)
  let before = '';
  for (let i = 0; i < pages; i++) {
    const r = await fetch(`https://t.me/s/${encodeURIComponent(ch.username)}${before ? '?before=' + before : ''}`, { headers: { 'User-Agent': 'AlphaDesk/1.0 (personal dashboard)' } });
    if (!r.ok) return { error: 't.me HTTP ' + r.status, filed: 0 };
    const got = parsePreview(await r.text(), ch.username);
    if (!got.length) break;
    posts.push(...got);
    const minId = Math.min(...got.map(x => x.msgId)), oldest = Math.min(...got.map(x => x.date));
    if (oldest < cutoff || minId <= 1) break;
    const ids = got.map(x => x.msgId), seen = await seenIds(env.NOTES_DB, ch.chatId, ids);
    if (seen.size >= ids.length / 2) break;                        // 절반 이상 이미 있으면 더 과거로 갈 필요 없음
    before = String(minId);
  }
  const fresh = posts.filter(x => x.date >= cutoff && x.text.trim());
  const seen = await seenIds(env.NOTES_DB, ch.chatId, fresh.map(x => x.msgId));
  const todo = [...new Map(fresh.filter(x => !seen.has(x.msgId)).map(x => [x.msgId, x])).values()].sort((a, b) => a.msgId - b.msgId);
  const res = [];
  for (const x of todo) {
    try {
      const r = await fileItem(env.NOTES_DB, { chatId: ch.chatId, chatTitle: ch.title || '', username: ch.username, msgId: x.msgId, date: x.date, html: x.html, text: x.text, fwd: x.fwd });
      res.push({ id: x.msgId, ...r });
    } catch (e) { res.push({ id: x.msgId, error: String(e?.message || e) }); }
  }
  return { channel: ch.username, checked: fresh.length, filed: res.length, items: res };
}

async function seenIds(db, chatId, ids) {
  if (!ids.length) return new Set();
  const rows = (await db.prepare(`SELECT DISTINCT msg_id FROM tg_posts WHERE chat_id = ? AND msg_id IN (${ids.map(() => '?').join(',')})`).bind(String(chatId), ...ids).all()).results || [];
  return new Set(rows.map(r => Number(r.msg_id)));
}
