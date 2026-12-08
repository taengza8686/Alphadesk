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

// 전일 종가 보정: Yahoo 차트 meta의 전일 종가가 가끔 하루 이상 묵은 값으로 나옴(예: 대만 가권·항셍·상해 — 2026-12 확인)
// → spark(일봉 종가, 20종목씩 1회 요청)로 '오늘 전 마지막 거래일 종가'를 다시 계산. 24시간 거래 자산(선물·환율·코인)은 기존 값 유지
const DAILY_FIX = s => !/(=F|=X|-USD)$/.test(s);
const exDay = (t, tz) => { try { return new Intl.DateTimeFormat('en-CA', { timeZone: tz || 'UTC' }).format(new Date(t * 1000)); } catch (e) { return null; } };
async function fixPrevClose(q, syms) {
  const list = syms.filter(s => q[s] && q[s].t && DAILY_FIX(s));
  for (let i = 0; i < list.length; i += 20) {
    const part = list.slice(i, i + 20);
    try {
      const r = await fetch(`https://query1.finance.yahoo.com/v8/finance/spark?symbols=${part.map(encodeURIComponent).join(',')}&range=5d&interval=1d`, { headers: { 'User-Agent': 'Mozilla/5.0 AlphaMining' } });
      if (!r.ok) continue;
      const j = await r.json();
      for (const s of part) {
        const d = j[s], x = q[s];
        if (!d || !Array.isArray(d.timestamp) || !Array.isArray(d.close)) continue;
        const bars = d.timestamp.map((t, k) => [exDay(t, x.tz), d.close[k]]).filter(b => b[0] && b[1] != null);
        const today = exDay(x.t, x.tz), prev = bars.filter(b => b[0] < today).pop();
        if (!prev) continue;
        const pc = +prev[1];
        if (x.pc == null || Math.abs(pc / x.pc - 1) > 0.0005) { x.pcMeta = x.pc; x.pc = pc; x.pcFix = prev[0]; }
        x.ch = x.p != null && x.pc ? (x.p / x.pc - 1) * 100 : null;
      }
    } catch (e) { /* 보정 실패 시 기존 값 유지 */ }
  }
}

// Cloudflare 무료 플랜: 요청 1번당 외부 fetch+Cache API 합계 50회 제한 → 종목 묶음 전체를 캐시 1건으로 저장(조회 1 + 저장 1 + 종목 수만큼 fetch)
export async function onRequestGet(ctx) {
  const url = new URL(ctx.request.url);
  const syms = [...new Set((url.searchParams.get('s') || '').split(',').map(s => s.trim().toUpperCase()).filter(s => OK.test(s)))].slice(0, 44);   // 종목 수 + spark 묶음(20개당 1) + 캐시 2 ≤ 50
  if (!syms.length) return json({ error: 'no symbols' }, 400);
  const cache = caches.default, key = new Request('https://live-cache.alphamining/v3?s=' + encodeURIComponent([...syms].sort().join(',')));
  const hit = await cache.match(key);
  if (hit) return new Response(hit.body, { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'private, no-store', 'X-Live-Cache': 'hit' } });
  const q = {};
  for (let i = 0; i < syms.length; i += 12) {   // 동시 요청 12개씩
    const part = syms.slice(i, i + 12);
    const res = await Promise.all(part.map(one));
    part.forEach((s, k) => { q[s] = res[k]; });
  }
  await fixPrevClose(q, syms);
  const body = JSON.stringify({ asOf: Date.now(), q });
  if (Object.values(q).some(Boolean)) ctx.waitUntil(cache.put(key, new Response(body, { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'max-age=60' } })));
  return new Response(body, { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'private, no-store' } });
}
