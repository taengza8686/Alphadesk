// 04-1 실제 운용 성과(펀드 방식) — 포트폴리오를 저장할 때마다 '주문'을 남기고, 미국장 10:00 ET(개장 30분 뒤) 가격으로 체결
// KV 키: pftrack:<user id> = { startedAt, events: [{ id, savedAt, holdings, exec: { date, at }, fill: { prices, src, filledAt } | null }] }
export const TRACK_KEY = id => 'pftrack:' + id;
const BENCH = '^GSPC';
// 포트폴리오별 벤치마크(04-1에서 선택)의 체결 시각 가격도 함께 기록 → 실제 운용 성과를 선택한 BM 대비로 비교
const BM_SYMS = ['^GSPC', '^NDX', '^DJI', '^RUT', '^SOX'];

// ---- 뉴욕 시간 계산 (서머타임 자동)
function nyParts(ms) {
  const f = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false, weekday: 'short' });
  const p = Object.fromEntries(f.formatToParts(new Date(ms)).map(x => [x.type, x.value]));
  return { y: +p.year, m: +p.month, d: +p.day, h: +p.hour % 24, mi: +p.minute, wd: p.weekday };
}
export function nyToUtc(y, m, d, h, mi) {          // 뉴욕 현지 시각 → UTC ms
  let t = Date.UTC(y, m - 1, d, h + 5, mi);
  for (let k = 0; k < 2; k++) { const p = nyParts(t); t += (Date.UTC(y, m - 1, d, h, mi) - Date.UTC(p.y, p.m - 1, p.d, p.h, p.mi)); }
  return t;
}
const iso = (y, m, d) => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
// 저장 시각 이후 처음 오는 평일 10:00 ET (휴장일은 체결할 때 확인해 다음 날로 미룸)
export function nextExec(ms) {
  for (let k = 0; k < 10; k++) {
    const p = nyParts(ms + k * 86400000);
    const at = nyToUtc(p.y, p.m, p.d, 10, 0);
    if (p.wd === 'Sat' || p.wd === 'Sun' || at < ms) continue;
    return { date: iso(p.y, p.m, p.d), at: new Date(at).toISOString() };
  }
  return null;
}
function shiftExec(exec) {   // 휴장일 → 다음 평일
  const [y, m, d] = exec.date.split('-').map(Number);
  return nextExec(nyToUtc(y, m, d, 10, 0) + 60000);
}

const sig = h => (h || []).filter(x => x.weight > 0).map(x => `${x.ticker}:${(+x.weight).toFixed(2)}`).sort().join(',');
const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

// 포트폴리오 저장 → 주문 기록 (같은 체결 시각 전에 여러 번 저장하면 마지막 저장만 반영)
export async function recordSave(env, uid, holdings, savedAt) {
  const key = TRACK_KEY(uid);
  const doc = (await env.PF_KV.get(key, 'json')) || { startedAt: savedAt, events: [] };
  const h = holdings.filter(x => x.weight > 0).map(x => ({ ticker: x.ticker, weight: x.weight }));
  const last = doc.events[doc.events.length - 1];
  if (last && sig(last.holdings) === sig(h)) return doc;              // 바뀐 것 없음
  const exec = nextExec(Date.parse(savedAt));
  if (last && !last.fill && last.exec?.date === exec?.date) {           // 아직 체결 전 같은 날 주문 → 덮어씀
    last.holdings = h; last.savedAt = savedAt;
    const prevSig = doc.events.length > 1 ? sig(doc.events[doc.events.length - 2].holdings) : '';
    if (prevSig === sig(h)) doc.events.pop();                           // 결국 원래대로 돌린 경우 주문 취소
  } else doc.events.push({ id: newId(), savedAt, holdings: h, exec, fill: null });
  await env.PF_KV.put(key, JSON.stringify(doc));
  return doc;
}

// ---- Yahoo 5분봉에서 10:00 ET 가격
const ySym = t => t.startsWith('^') ? t : t.replace('.', '-');
async function priceAt10(t, exec) {
  const at = Date.parse(exec.at) / 1000;
  const old = Date.now() / 1000 - at > 55 * 86400;                    // 5분봉은 약 60일까지만 제공 → 그 이전은 1시간봉
  const iv = old ? '60m' : '5m';
  const url = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(ySym(t))}?interval=${iv}&period1=${at - 1800}&period2=${at + 3600 * 2}&includePrePost=false`;
  try {
    const r = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0 AlphaMining' } });
    if (r.status === 404) return { err: 'not_found' };
    if (!r.ok) return { err: 'http_' + r.status };
    const res = (await r.json())?.chart?.result?.[0];
    const ts = res?.timestamp || [], q = res?.indicators?.quote?.[0] || {};
    if (!ts.length) return { none: true };
    if (old) {   // 09:30~10:30 봉 → 시가·종가 평균으로 10:00 근사
      const i = ts.findIndex(x => x >= at - 1800 && x < at + 1800);
      if (i < 0) return { none: true };
      const o = q.open?.[i], c = q.close?.[i];
      const v = [o, c].filter(Number.isFinite); return v.length ? { p: v.reduce((a, b) => a + b, 0) / v.length, src: '1h' } : { none: true };
    }
    let i = ts.findIndex(x => x >= at);                                // 10:00 봉의 시가 = 10:00 가격
    while (i >= 0 && i < ts.length && !Number.isFinite(q.open?.[i])) i++;
    if (i < 0 || i >= ts.length || ts[i] - at > 1800) return { none: true };
    return { p: q.open[i], src: ts[i] === at ? '5m' : '5m~' };
  } catch (e) { return { err: 'fetch' }; }
}

// 체결 대기 주문 처리 — 한 번에 최대 MAX개 종목 가격 조회(무료 Workers 외부 요청 50개 제한)
export async function fillPending(env, uid, MAX = 40) {
  const key = TRACK_KEY(uid);
  const doc = await env.PF_KV.get(key, 'json');
  if (!doc) return { doc: null, more: false };
  let budget = MAX, changed = false, more = false;
  const now = Date.now();
  // 이미 체결된 첫 주문(기준가 시작점)에 지수 가격이 없으면 보충 — 예전 기록은 S&P 500만 남겼음
  const ev0 = doc.events[0];
  if (ev0?.fill?.done) {
    for (const t of BM_SYMS) {
      if (ev0.fill.prices[t] != null || ev0.fill.missing.includes(t)) continue;
      if (budget <= 0) { more = true; break; }
      budget--;
      const r = await priceAt10(t, ev0.exec);
      if (r.p != null) { ev0.fill.prices[t] = r.p; ev0.fill.src[t] = r.src; changed = true; }
      else if (r.none || r.err === 'not_found') { ev0.fill.missing.push(t); changed = true; }
    }
  }
  for (let k = 0; k < doc.events.length; k++) {
    const ev = doc.events[k];
    if (ev.fill?.done) continue;
    if (Date.parse(ev.exec.at) + 5 * 60000 > now) break;                 // 아직 체결 시각 전
    const prevHold = k > 0 ? doc.events[k - 1].holdings : [];
    const need = [...new Set([...BM_SYMS, ...prevHold.map(x => x.ticker), ...ev.holdings.map(x => x.ticker)])];
    ev.fill = ev.fill || { prices: {}, missing: [], src: {} };
    // 휴장일 확인: 기준 지수 데이터가 그날 아예 없으면 다음 평일로
    if (ev.fill.prices[BENCH] == null) {
      if (budget <= 0) { more = true; break; }
      budget--;
      const b = await priceAt10(BENCH, ev.exec);
      if (b.none) {
        const nx = shiftExec(ev.exec);
        if (now - Date.parse(ev.exec.at) > 6 * 3600000) { ev.exec = nx; ev.fill = null; ev.note = '휴장일 → 다음 거래일로'; changed = true; k--; continue; }
        break;                                                           // 데이터가 늦게 올라오는 중일 수 있음
      }
      if (b.err) { more = true; break; }
      ev.fill.prices[BENCH] = b.p; ev.fill.src[BENCH] = b.src; changed = true;
    }
    for (const t of need) {
      if (ev.fill.prices[t] != null || ev.fill.missing.includes(t)) continue;
      if (budget <= 0) { more = true; break; }
      budget--;
      const r = await priceAt10(t, ev.exec);
      if (r.p != null) { ev.fill.prices[t] = r.p; ev.fill.src[t] = r.src; }
      else if (r.none || r.err === 'not_found') ev.fill.missing.push(t);
      else { more = true; break; }
      changed = true;
    }
    if (more) break;
    ev.fill.done = true; ev.fill.filledAt = new Date().toISOString(); changed = true;
  }
  if (changed) await env.PF_KV.put(key, JSON.stringify(doc));
  return { doc, more };
}
export { BENCH, BM_SYMS };
