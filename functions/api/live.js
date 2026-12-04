// 08 Asia & Tonight — 장중 시세 (Yahoo Finance chart API, 5분봉, 서버에서 60초 캐시)
// GET /api/live?s=^KS11,005930.KS,ES=F ...  → { asOf, q: { SYM: { p, pc, ch, t, tz, st, path:[[unix, close]...] } } }
import { json } from '../../functions-lib/auth.js';

const OK = /^[\^A-Z0-9.=\-]{1,20}$/;

async function one(sym, ctx) {
  const url = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?range=1d&interval=5m&includePrePost=false`;
  const cache = caches.default, key = new Request('https://live-cache.alphamining/' + encodeURIComponent(sym));
  const hit = await cache.match(key);
  if (hit) return hit.json();
  let out = null;
  try {
    const r = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0 AlphaMining' } });
    if (r.ok) {
      const j = await r.json(), res = j?.chart?.result?.[0], m = res?.meta;
      if (m) {
        const ts = res.timestamp || [], cl = res.indicators?.quote?.[0]?.close || [];
        const path = []; ts.forEach((t, i) => { if (cl[i] != null) path.push([t, +cl[i].toFixed(4)]); });
        const p = m.regularMarketPrice ?? (path.length ? path[path.length - 1][1] : null);
        const pc = m.chartPreviousClose ?? m.previousClose ?? null;
        const per = m.currentTradingPeriod?.regular, now = Date.now() / 1000;
        out = { p, pc, ch: p != null && pc ? (p / pc - 1) * 100 : null, t: m.regularMarketTime || null, tz: m.exchangeTimezoneName || '',
          st: per && now >= per.start && now <= per.end ? 'open' : 'closed', cur: m.currency || '', path };
      }
    }
  } catch (e) { out = null; }
  if (out) ctx.waitUntil(cache.put(key, new Response(JSON.stringify(out), { headers: { 'Cache-Control': 'max-age=60', 'Content-Type': 'application/json' } })));
  return out;
}

export async function onRequestGet(ctx) {
  const url = new URL(ctx.request.url);
  const syms = [...new Set((url.searchParams.get('s') || '').split(',').map(s => s.trim().toUpperCase()).filter(s => OK.test(s)))].slice(0, 60);
  if (!syms.length) return json({ error: 'no symbols' }, 400);
  const q = {};
  for (let i = 0; i < syms.length; i += 12) {   // 동시 요청 12개씩
    const part = syms.slice(i, i + 12);
    const res = await Promise.all(part.map(s => one(s, ctx)));
    part.forEach((s, k) => { q[s] = res[k]; });
  }
  return json({ asOf: Date.now(), q });
}
