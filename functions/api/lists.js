// 로그인 사용자별 티커 리스트 저장 (Cloudflare KV · 키: lists:<id>) — 03 분포도 '내 티커 리스트'
import { json } from '../../functions-lib/auth.js';
const KINDS = ['scatter'];
export async function onRequest({ request, env, data }) {
  const u = data.user;
  if (!u) return json({ error: 'login_required' }, 401);
  if (!env.PF_KV) return json({ error: 'not_configured' }, 503);
  const key = 'lists:' + u.id;
  const doc = (await env.PF_KV.get(key, 'json')) || {};
  if (request.method === 'GET') return json(doc);
  if (request.method === 'PUT') {
    let b; try { b = await request.json(); } catch (e) { return json({ error: 'bad_json' }, 400); }
    const kind = String(b?.kind || ''); if (!KINDS.includes(kind)) return json({ error: 'bad_kind' }, 400);
    const lists = Array.isArray(b?.lists) ? b.lists : null;
    if (!lists || lists.length > 50) return json({ error: 'bad_lists', message: '리스트는 최대 50개까지 저장할 수 있습니다' }, 400);
    const out = [];
    for (const l of lists) {
      const name = String(l?.name || '').replace(/[\u0000-\u001f<>]/g, ' ').trim().slice(0, 40);
      const tickers = [...new Set((Array.isArray(l?.tickers) ? l.tickers : []).map(t => String(t).toUpperCase().trim()).filter(t => /^[A-Z0-9][A-Z0-9.\-]{0,9}$/.test(t)))].slice(0, 200);
      if (!name) return json({ error: 'bad_name' }, 400);
      if (out.some(x => x.name === name)) continue;
      out.push({ name, tickers, updatedAt: String(l?.updatedAt || new Date().toISOString()).slice(0, 30) });
    }
    doc[kind] = out; doc.savedAt = new Date().toISOString();
    await env.PF_KV.put(key, JSON.stringify(doc));
    return json({ ok: true, ...doc });
  }
  return json({ error: 'method_not_allowed' }, 405);
}
