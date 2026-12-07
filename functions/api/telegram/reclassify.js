// 📥 텔레그램 미분류 → 회사명 사전으로 다시 분류 (편집자만, 화면에서 반복 호출)
import { json, needDb, needEditor, body } from '../../../functions-lib/notes.js';
import { reclassifyInbox } from '../../../functions-lib/telegram.js';

export async function onRequestPost({ request, env, data }) {
  const e = needDb(env) || needEditor(data); if (e) return e;
  const b = (await body(request)) || {};
  try { return json({ ok: true, ...(await reclassifyInbox(env.NOTES_DB, String(b.after || ''), 3)) }); }
  catch (err) { return json({ error: String(err && err.message || err).slice(0, 200) }, 500); }
}
