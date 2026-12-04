// 08 Asia & Tonight — 장중 시세 (Yahoo Finance chart API, 5분봉, 서버에서 60초 캐시)
// GET /api/live?s=^KS11,005930.KS,ES=F ...  → { asOf, q: { SYM: { p, pc, ch, t, tz, st, path:[[unix, close]...] } } }
import { json } from '../../functions-lib/auth.js';

const OK = /^[\^A-Z0-9.=\-]{1,20}$/;

async function one(sym) {   // Yahoo 5분봉 1종목 (fetch 1회 = 하위 요청 1개)
  const url = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?range=1d&interval=5m&includePrePost=false`;
  try {
    const r = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0 AlphaMining' } });
    if (!r.ok) return null;
    const j = await r.json(), res = j?.chart?.result?.[0], m = res?.meta;
    if (!m) return null;
    const ts = res.timestamp || [], cl = res.indicators?.quote?.[0]?.close || [];
    const path = []; ts.forEach((t, i) => { if (cl[i] != null) path.push([t, +cl[i].toFixed(4)]); });
    const p = m.regularMarketPrice ?? (path.length ? path[path.length - 1][1] : null);
    const pc = m.chartPreviousClose ?? m.previousClose ?? null;
    const per = m.currentTradingPeriod?.regular, now = Date.now() / 1000;
    return { p, pc, ch: p != null && pc ? (p / pc - 1) * 100 : null, t: m.regularMarketTime || null, tz: m.exchangeTimezoneName || '',
      st: per && now >= per.start && now <= per.end ? 'open' : 'closed', cur: m.currency || '', path };
  } catch (e) { return null; }
}

// Cloudflare 무료 플랜: 요청 1번당 외부 fetch+Cache API 합계 50회 제한 → 종목 묶음 전체를 캐시 1건으로 저장(조회 1 + 저장 1 + 종목 수만큼 fetch)
export async function onRequestGet(ctx) {
  const url = new URL(ctx.request.url);
  const syms = [...new Set((url.searchParams.get('s') || '').split(',').map(s => s.trim().toUpperCase()).filter(s => OK.test(s)))].slice(0, 45);
  if (!syms.length) return json({ error: 'no symbols' }, 400);
  const cache = caches.default, key = new Request('https://live-cache.alphamining/v2?s=' + encodeURIComponent([...syms].sort().join(',')));
  const hit = await cache.match(key);
  if (hit) return new Response(hit.body, { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'private, no-store', 'X-Live-Cache': 'hit' } });
  const q = {};
  for (let i = 0; i < syms.length; i += 12) {   // 동시 요청 12개씩
    const part = syms.slice(i, i + 12);
    const res = await Promise.all(part.map(one));
    part.forEach((s, k) => { q[s] = res[k]; });
  }
  const body = JSON.stringify({ asOf: Date.now(), q });
  if (Object.values(q).some(Boolean)) ctx.waitUntil(cache.put(key, new Response(body, { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'max-age=60' } })));
  return new Response(body, { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'private, no-store' } });
}
