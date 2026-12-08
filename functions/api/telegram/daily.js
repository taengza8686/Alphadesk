// 과거 텔레그램 글 → 🗞️ 일자별 기업 뉴스 채우기 (편집자만, 화면에서 반복 호출)
import { json, needDb, needEditor, body } from '../../../functions-lib/notes.js';
import { backfillDaily } from '../../../functions-lib/telegram.js';

export async function onRequestPost({ request, env, data }) {
  const e = needDb(env) || needEditor(data); if (e) return e;
  const b = (await body(request)) || {};
  try { return json({ ok: true, ...(await backfillDaily(env.NOTES_DB, String(b.after || ''), 20)) }); }
  catch (err) { return json({ error: String(err && err.message || err).slice(0, 200) }, 500); }
}
