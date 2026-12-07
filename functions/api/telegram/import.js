// 텔레그램 데스크톱 '채팅 내보내기(JSON)' 과거 글 가져오기 — 로그인한 편집자만. 화면에서 한 번에 몇 개씩 보냄
import { json, needDb, needEditor, body } from '../../../functions-lib/notes.js';
import { fileItem } from '../../../functions-lib/telegram.js';

export async function onRequestPost({ request, env, data }) {
  const e = needDb(env) || needEditor(data); if (e) return e;
  const b = await body(request);
  const items = Array.isArray(b?.items) ? b.items.slice(0, 5) : [];
  const out = [];
  for (const it of items) {
    if (!it || !it.chatId || !it.msgId || !it.date) { out.push({ error: 'bad_item' }); continue; }
    try { out.push(await fileItem(env.NOTES_DB, { chatId: String(it.chatId), chatTitle: String(it.chatTitle || ''), username: String(it.username || ''),
      msgId: Number(it.msgId), date: Number(it.date), html: String(it.html || ''), text: String(it.text || ''), fwd: String(it.fwd || '') })); }
    catch (err) { out.push({ error: String(err && err.message || err).slice(0, 200) }); }
  }
  return json({ ok: true, results: out });
}
