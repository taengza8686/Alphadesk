// 로그인 사용자별 '여러 포트폴리오' 저장 (Cloudflare KV · 키: portfolios:<id>)
// 문서: { active, list: [{ id, name, benchmark, holdings: [{ticker, weight}], savedAt }], savedAt }
// 호환: 목록의 첫 번째(기본) 포트폴리오는 기존 키 portfolio:<id>에도 같이 저장 → '실제 운용 성과(펀드 방식)' 기록은 기본 포트폴리오 기준으로 계속됨
import { json } from '../../functions-lib/auth.js';
import { recordSave } from '../../functions-lib/pftrack.js';

const BMS = new Set(['SP500', 'NDX', 'DJI', 'RUT', 'SOX']);
const sig = h => JSON.stringify((h || []).map(x => [x.ticker, x.weight]));

function clean(body) {
  const list = Array.isArray(body?.list) ? body.list : null;
  if (!list || !list.length || list.length > 20) return null;
  const out = [], ids = new Set();
  for (const p of list) {
    const id = String(p?.id || '').slice(0, 24);
    if (!/^[a-z0-9_-]{1,24}$/i.test(id) || ids.has(id)) return null;
    ids.add(id);
    const name = String(p?.name || '').trim().slice(0, 40) || '포트폴리오';
    const benchmark = BMS.has(p?.benchmark) ? p.benchmark : 'SP500';
    const hs = Array.isArray(p?.holdings) ? p.holdings : [];
    if (hs.length > 100) return null;
    const holdings = [];
    for (const h of hs) {
      const t = String(h?.ticker || '').toUpperCase(), w = Number(h?.weight);
      if (!/^[A-Z0-9.\-]{1,10}$/.test(t) || !Number.isFinite(w) || w < 0 || w > 100) return null;
      holdings.push({ ticker: t, weight: Math.round(w * 100) / 100 });
    }
    out.push({ id, name, benchmark, holdings, savedAt: typeof p?.savedAt === 'string' ? p.savedAt.slice(0, 30) : null });
  }
  const active = ids.has(body?.active) ? body.active : out[0].id;
  return { active, list: out };
}

export async function onRequest({ request, env, data }) {
  const u = data.user;
  if (!u) return json({ error: 'login_required' }, 401);
  if (!env.PF_KV) return json({ error: 'not_configured' }, 503);
  const key = 'portfolios:' + u.id, oneKey = 'portfolio:' + u.id;
  if (request.method === 'GET') {
    const doc = await env.PF_KV.get(key, 'json');
    if (doc?.list?.length) return json(doc);
    // 처음: 기존 단일 포트폴리오를 '기본'으로 옮겨 보여줌(저장은 다음 PUT 때)
    const one = await env.PF_KV.get(oneKey, 'json');
    return json(one?.holdings ? { active: 'main', list: [{ id: 'main', name: '기본 포트폴리오', benchmark: 'SP500', holdings: one.holdings, savedAt: one.savedAt }], savedAt: one.savedAt, migrated: true } : { list: null });
  }
  if (request.method === 'PUT') {
    let body;
    try { body = await request.json(); } catch (e) { return json({ error: 'bad_json' }, 400); }
    const doc = clean(body);
    if (!doc) return json({ error: 'bad_portfolios' }, 400);
    const now = new Date().toISOString();
    const prev = await env.PF_KV.get(key, 'json');
    const prevById = Object.fromEntries((prev?.list || []).map(p => [p.id, p]));
    doc.list.forEach(p => { const o = prevById[p.id]; p.savedAt = (!o || sig(o.holdings) !== sig(p.holdings) || o.benchmark !== p.benchmark || o.name !== p.name) ? now : (o.savedAt || now); });
    doc.savedAt = now;
    if (prev) await env.PF_KV.put(key + ':prev', JSON.stringify(prev));
    await env.PF_KV.put(key, JSON.stringify(doc));
    // 기본(첫 번째) 포트폴리오 → 기존 키에도 반영 + 실제 운용 기록(이미 시작된 경우) 주문 처리
    const main = doc.list[0], old = await env.PF_KV.get(oneKey, 'json');
    if (!old || sig(old.holdings) !== sig(main.holdings)) {
      if (old) await env.PF_KV.put(oneKey + ':prev', JSON.stringify(old));
      await env.PF_KV.put(oneKey, JSON.stringify({ holdings: main.holdings, savedAt: now }));
      try { if (await env.PF_KV.get('pftrack:' + u.id)) await recordSave(env, u.id, main.holdings, now); } catch (e) {}
    }
    return json({ ok: true, ...doc });
  }
  return json({ error: 'method_not_allowed' }, 405);
}
