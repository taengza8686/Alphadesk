// 04-1 실제 운용 성과(펀드 방식) — GET: 기록(+체결 대기 주문 처리) · POST {action:'reset'}: 지금 저장본으로 새로 시작
import { json } from '../../functions-lib/auth.js';
import { TRACK_KEY, recordSave, fillPending } from '../../functions-lib/pftrack.js';

export async function onRequest({ request, env, data }) {
  const u = data.user;
  if (!u) return json({ error: 'login_required' }, 401);
  if (!env.PF_KV) return json({ error: 'not_configured' }, 503);
  const key = TRACK_KEY(u.id);
  if (request.method === 'GET') {
    let doc = await env.PF_KV.get(key, 'json');
    if (!doc) {   // 처음: 현재 저장된 포트폴리오를 첫 주문으로 (지금 시각 기준 다음 10:00 ET 체결)
      const pf = await env.PF_KV.get('portfolio:' + u.id, 'json');
      if (!pf?.holdings?.length) return json({ events: [], startedAt: null, note: 'no_portfolio' });
      await recordSave(env, u.id, pf.holdings, new Date().toISOString());
    }
    const { doc: d2, more } = await fillPending(env, u.id);
    return json({ ...d2, more, now: new Date().toISOString() });
  }
  if (request.method === 'POST') {
    let b = {}; try { b = await request.json(); } catch (e) {}
    if (b.action === 'reset') {
      const pf = await env.PF_KV.get('portfolio:' + u.id, 'json');
      const old = await env.PF_KV.get(key);
      if (old) await env.PF_KV.put(key + ':prev', old);                 // 한 단계 되돌리기용 보관
      await env.PF_KV.delete(key);
      if (pf?.holdings?.length) await recordSave(env, u.id, pf.holdings, new Date().toISOString());
      const { doc, more } = await fillPending(env, u.id);
      return json({ ...(doc || { events: [] }), more, now: new Date().toISOString() });
    }
    return json({ error: 'bad_action' }, 400);
  }
  return json({ error: 'method_not_allowed' }, 405);
}
