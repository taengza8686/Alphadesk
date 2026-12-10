// 과거 텔레그램 글 중 #SPX·#NDX → 07-1 Market Review / 📈 Market News (편집자만, 화면에서 반복 호출)
import { json, needDb, needEditor, body } from '../../../functions-lib/notes.js';
import { backfillMarket } from '../../../functions-lib/telegram.js';

export async function onRequestPost({ request, env, data }) {
  const e = needDb(env) || needEditor(data); if (e) return e;
  const b = (await body(request)) || {};
  try { return json({ ok: true, ...(await backfillMarket(env.NOTES_DB, String(b.after || ''), 20)) }); }
  catch (err) { return json({ error: String(err && err.message || err).slice(0, 200) }, 500); }
}
