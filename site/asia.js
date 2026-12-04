// 08 Asia & Tonight — 한국 업무시간용 화면: ① 아시아 세션 실시간 보드 ② 오늘 밤 미국장 준비 ③ 대만 월매출 트래커
// 의존: index.html 전역($, esc, isNum, stocksData, DATA, switchTab, openCompanyDrawer, MI, renderMacroInd, methBtn) · notes.js(ntLoadTree, ntCoRoot …)

const AS_GROUPS = [
  ['아시아 지수', [['^KS11', 'KOSPI'], ['^KQ11', 'KOSDAQ'], ['^N225', '닛케이225'], ['^TWII', '대만 가권'], ['^HSI', '항셍'], ['000001.SS', '상해종합']]],
  ['아시아 반도체·AI', [['005930.KS', '삼성전자'], ['000660.KS', 'SK하이닉스'], ['042700.KS', '한미반도체'], ['2330.TW', 'TSMC'], ['2317.TW', '폭스콘(홍하이)'], ['2454.TW', '미디어텍'],
    ['8035.T', '도쿄일렉트론'], ['6857.T', '어드밴테스트'], ['6146.T', '디스코'], ['9984.T', '소프트뱅크G']]],
  ['미국 선물·매크로 (24시간)', [['ES=F', 'S&P 500 선물'], ['NQ=F', '나스닥100 선물'], ['RTY=F', '러셀2000 선물'], ['^TNX', '미 10년물 금리'], ['DX-Y.NYB', '달러지수'],
    ['KRW=X', '달러/원'], ['JPY=X', '달러/엔'], ['TWD=X', '달러/대만달러'], ['CL=F', 'WTI 원유'], ['GC=F', '금'], ['BTC-USD', '비트코인']]],
  ['간밤 미국 (전 거래일 종가)', [['^GSPC', 'S&P 500'], ['^IXIC', '나스닥'], ['^SOX', '필라델피아 반도체'], ['NVDA', 'NVIDIA'], ['AMD', 'AMD'], ['AVGO', 'Broadcom'], ['MU', 'Micron'], ['TSM', 'TSMC ADR']]],
];
const AS = { live: null, at: 0, loading: false, timer: null, err: '' };
const AS_ALL = AS_GROUPS.flatMap(g => g[1].map(x => x[0]));
const AS_YIELD = new Set(['^TNX']);
const asName = s => { for (const [, l] of AS_GROUPS) for (const [k, n] of l) if (k === s) return n; return s; };

async function asFetch(force) {
  if (AS.loading || (!force && AS.live && Date.now() - AS.at < 55000)) return;
  AS.loading = true;
  try {
    const r = await fetch('/api/live?s=' + encodeURIComponent(AS_ALL.join(',')), { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const j = await r.json(); AS.live = j.q || {}; AS.at = Date.now(); AS.err = '';
  } catch (e) { AS.err = e.message; }
  AS.loading = false;
}
function asTick() {   // 08 화면(아시아·오늘 밤)이 열려 있을 때만 1분마다 갱신
  clearInterval(AS.timer);
  AS.timer = setInterval(async () => {
    if (document.hidden || currentTab !== 'tab7' || !['asia', 'tonight'].includes(currentSub.tab7)) return;
    await asFetch(true); currentSub.tab7 === 'asia' ? renderAsia() : renderTonight(true);
  }, 60000);
}
const asPct = v => isNum(v) ? `<span class="${v > 0 ? 'text-emerald-400' : v < 0 ? 'text-rose-400' : 'text-slate-400'}">${v > 0 ? '+' : ''}${v.toFixed(2)}%</span>` : '<span class="text-slate-600">-</span>';
const asPx = (v, s) => !isNum(v) ? '-' : v.toLocaleString('en-US', { maximumFractionDigits: v >= 1000 ? (s.endsWith('=X') ? 2 : 2) : v >= 10 ? 2 : 4, minimumFractionDigits: v >= 1000 ? 0 : 2 });
const asKst = ms => new Date(ms).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', hour12: false });
function asSpark(q, w = 120, h = 34) {
  if (!q || !q.path || q.path.length < 2) return `<svg width="${w}" height="${h}"></svg>`;
  const v = q.path.map(p => p[1]), base = q.pc ?? v[0];
  const mn = Math.min(...v, base), mx = Math.max(...v, base), r = mx - mn || 1;
  const X = i => (i / (v.length - 1)) * (w - 2) + 1, Y = x => h - 2 - ((x - mn) / r) * (h - 4);
  const col = (q.ch ?? 0) >= 0 ? '#34d399' : '#fb7185';
  return `<svg width="${w}" height="${h}" class="block"><line x1="0" x2="${w}" y1="${Y(base).toFixed(1)}" y2="${Y(base).toFixed(1)}" stroke="#475569" stroke-dasharray="2 2"/>
    <path d="${v.map((x, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(x).toFixed(1)}`).join('')}" fill="none" stroke="${col}" stroke-width="1.5"/></svg>`;
}
function asBp(q) { const d = isNum(q.p) && isNum(q.pc) ? (q.p - q.pc) * 100 : null; return isNum(d) ? `<span class="${d > 0 ? 'text-rose-400' : d < 0 ? 'text-emerald-400' : 'text-slate-400'}">${d > 0 ? '+' : ''}${d.toFixed(1)}bp</span>` : '<span class="text-slate-600">-</span>'; }
function asCard(s) {
  const q = AS.live?.[s];
  const dot = q ? (q.st === 'open' ? '<span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" title="장중"></span>' : '<span class="w-1.5 h-1.5 rounded-full bg-slate-600" title="장 마감·휴장"></span>') : '';
  return `<div class="bg-slate-950/50 border border-slate-800 rounded-xl px-3 py-2.5 flex items-center justify-between gap-2 min-w-0">
    <div class="min-w-0"><div class="flex items-center gap-1.5 text-[11px] text-slate-400 truncate">${dot}<span class="truncate">${esc(asName(s))}</span></div>
      <div class="font-num text-[15px] font-bold text-white leading-tight mt-0.5">${q ? (AS_YIELD.has(s) ? (isNum(q.p) ? q.p.toFixed(3) + '%' : '-') : asPx(q.p, s)) : '-'}</div>
      <div class="text-[11px] font-mono">${q ? (AS_YIELD.has(s) ? asBp(q) : asPct(q.ch)) : '<span class="text-slate-600">데이터 없음</span>'}${q?.t ? `<span class="text-slate-600 ml-1.5">${asKst(q.t * 1000)}</span>` : ''}</div></div>
    <div class="shrink-0 opacity-90">${asSpark(q)}</div></div>`;
}
function asSessions() {
  const now = new Date(), kst = new Date(now.getTime() + 9 * 3600000), wd = kst.getUTCDay(), hm = kst.getUTCHours() * 60 + kst.getUTCMinutes(), wk = wd >= 1 && wd <= 5;
  const inR = (a, b) => wk && hm >= a && hm < b;
  const etD = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(now);
  const etWd = new Date(etD + 'T12:00:00Z').getUTCDay();
  const o = ntNyToUtc(etD, 9, 30), c = ntNyToUtc(etD, 16, 0), pre = ntNyToUtc(etD, 4, 0), t = now.getTime(), usWk = etWd >= 1 && etWd <= 5;
  const S = [['한국', inR(540, 930), '09:00–15:30'], ['일본', inR(540, 690) || inR(750, 930), '09:00–11:30 · 12:30–15:30'], ['대만', inR(600, 870), '10:00–14:30'],
    ['홍콩', inR(630, 780) || inR(840, 1020), '10:30–13:00 · 14:00–17:00'],
    ['미국 프리마켓', usWk && t >= pre && t < o, `${asKst(pre)}–${asKst(o)}`], ['미국 정규장', usWk && t >= o && t < c, `${asKst(o)}–${asKst(c)}`]];
  return S.map(([n, on, tm]) => `<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] ${on ? 'border-emerald-700 bg-emerald-950/40 text-emerald-200' : 'border-slate-800 bg-slate-900 text-slate-400'}" title="한국 시간 ${tm} (공휴일 미반영)">
    <span class="w-1.5 h-1.5 rounded-full ${on ? 'bg-emerald-400' : 'bg-slate-600'}"></span>${n} <span class="text-slate-500">${tm}</span></span>`).join('');
}
async function renderAsia() {
  const root = $('as-root'); if (!root) return;
  if (!AS.live) { root.innerHTML = '<div class="py-16 text-center text-slate-500 text-sm">아시아 시세 불러오는 중…</div>'; await asFetch(); }
  asTick();
  const L = AS.live || {};
  // 간밤 미국 반도체 vs 오늘 아시아 반도체
  const us = ['^SOX', 'NVDA', 'AMD', 'AVGO', 'MU', 'TSM'], as = ['000660.KS', '005930.KS', '042700.KS', '2330.TW', '8035.T', '6857.T', '6146.T'];
  const mx = Math.max(3, ...[...us, ...as].map(s => Math.abs(L[s]?.ch ?? 0)));
  const bar = s => { const v = L[s]?.ch; const w = isNum(v) ? Math.abs(v) / mx * 50 : 0;
    return `<div class="flex items-center gap-2 text-[11px]"><div class="w-28 truncate text-slate-300">${esc(asName(s))}</div><div class="relative flex-1 h-4 bg-slate-900 rounded">
      <div class="absolute top-0 bottom-0 left-1/2 w-px bg-slate-600"></div>${isNum(v) ? `<div class="absolute top-0.5 bottom-0.5 rounded-sm ${v >= 0 ? 'bg-emerald-500/80' : 'bg-rose-500/80'}" style="${v >= 0 ? 'left:50%' : `right:50%`};width:${w}%"></div>` : ''}</div><div class="w-16 text-right font-mono">${asPct(v)}</div></div>`; };
  // TSMC ADR 프리미엄: ADR 1주 = 본주 5주
  const adr = L['TSM']?.p, tw = L['2330.TW']?.p, fx = L['TWD=X']?.p;
  const prem = isNum(adr) && isNum(tw) && isNum(fx) ? (adr / (tw * 5 / fx) - 1) * 100 : null;
  root.innerHTML = `
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div><div class="flex items-center gap-2"><h2 class="text-lg font-bold text-white">아시아 세션</h2>${methBtn('asia')}</div>
        <p class="text-xs text-slate-400 mt-1">한국 업무시간 실시간 보드 · Yahoo Finance 5분봉 (거래소에 따라 최대 15~20분 지연) · 1분마다 자동 갱신 · 마지막 조회 ${AS.at ? asKst(AS.at) : '-'}${AS.err ? ` <span class="text-amber-300">(${esc(AS.err)})</span>` : ''}</p></div>
      <button onclick="asFetch(true).then(renderAsia)" class="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200">↻ 지금 갱신</button>
    </div>
    <div class="flex flex-wrap gap-1.5">${asSessions()}</div>
    ${AS_GROUPS.map(([g, l]) => `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-4">
      <div class="text-xs font-bold text-slate-300 mb-2.5">${esc(g)}</div>
      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-2">${l.map(([s]) => asCard(s)).join('')}</div></div>`).join('')}
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
      <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-4 space-y-1.5">
        <div class="text-xs font-bold text-slate-300 mb-1">간밤 미국 반도체 → 오늘 아시아 반도체</div>
        <div class="text-[10px] text-slate-500 mb-1">미국 = 전 거래일 종가 등락 · 아시아 = 오늘 장중(또는 종가) 등락 · 막대 길이는 같은 눈금(±${mx.toFixed(1)}%)</div>
        ${us.map(bar).join('')}<div class="border-t border-slate-800 my-1.5"></div>${as.map(bar).join('')}
      </div>
      <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-4">
        <div class="text-xs font-bold text-slate-300 mb-2">TSMC ADR 프리미엄</div>
        <div class="font-num text-3xl font-bold ${isNum(prem) ? (prem >= 0 ? 'text-emerald-300' : 'text-rose-300') : 'text-slate-500'}">${isNum(prem) ? (prem > 0 ? '+' : '') + prem.toFixed(1) + '%' : '-'}</div>
        <div class="text-[11px] text-slate-400 mt-2 leading-relaxed">= TSM(미국 ADR, 전 거래일 종가) ÷ [대만 본주(2330) × 5 ÷ 달러/대만달러] − 1<br>
          ADR ${isNum(adr) ? '$' + adr.toFixed(2) : '-'} · 본주 ${isNum(tw) ? 'NT$' + tw.toFixed(0) : '-'} · 환율 ${isNum(fx) ? fx.toFixed(3) : '-'}<br>
          <span class="text-slate-500">두 가격의 시점이 다릅니다(ADR은 간밤 종가, 본주는 오늘 장중). 프리미엄이 크면 간밤 미국 투자자 수요가 대만 본주보다 강했다는 뜻으로 많이 읽힙니다.</span></div>
      </div>
    </div>`;
}

// ---------------------------------------------------------------- ② 오늘 밤 미국장
const TN = { ec: null, mi: null, err: '' };
function tnTarget() {   // 다가오는(또는 진행 중인) 미국 정규장 날짜(뉴욕 기준) = 지금 + 12시간의 뉴욕 날짜, 주말이면 월요일
  let d = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date(Date.now() + 12 * 3600000));
  for (let k = 0; k < 3; k++) { const wd = new Date(d + 'T12:00:00Z').getUTCDay(); if (wd !== 0 && wd !== 6) break; d = new Date(Date.parse(d + 'T12:00:00Z') + 864e5).toISOString().slice(0, 10); }
  return d;
}
async function renderTonight(quiet) {
  const root = $('tn-root'); if (!root) return;
  if (!quiet) root.innerHTML = '<div class="py-16 text-center text-slate-500 text-sm">오늘 밤 일정 불러오는 중…</div>';
  const jobs = [];
  if (!TN.ec) jobs.push((NT_EC.data ? Promise.resolve(NT_EC.data) : fetch('data/earnings.json?ts=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null)).then(j => { TN.ec = j; }).catch(() => {}));
  if (!TN.mi) jobs.push((MI.data ? Promise.resolve(MI.data) : fetch('data/macro_indices.json?ts=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null)).then(j => { TN.mi = j; if (j && !MI.data) MI.data = j; }).catch(() => {}));
  jobs.push(asFetch());
  jobs.push((async () => { try { await ntLoadTree(); } catch (e) {} })());
  await Promise.all(jobs);
  asTick();
  const D = tnTarget(), wdK = '일월화수목금토'[new Date(D + 'T12:00:00Z').getUTCDay()];
  const o = ntNyToUtc(D, 9, 30), c = ntNyToUtc(D, 16, 0), pre = ntNyToUtc(D, 4, 0), now = Date.now();
  const kd = ms => new Date(ms).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false });
  const state = now < pre ? '개장 전' : now < o ? '프리마켓 진행 중' : now < c ? '정규장 진행 중' : '장 마감';
  // 경제지표
  const flat = {}; (TN.mi?.groups || []).forEach(g => g.items.forEach(it => { flat[it.key] = it; }));
  const cal = (TN.mi?.calendar || []);
  const relRow = x => { const t = ntNyToUtc(x.date, +x.et.slice(0, 2), +x.et.slice(3)); const it = flat[x.key];
    return `<tr class="border-t border-slate-800 hover:bg-slate-800/40 cursor-pointer" onclick="MI.key='${x.key}';switchTab('tab0','macroind')">
      <td class="py-2 px-3 font-mono text-xs text-amber-200 whitespace-nowrap">${asKst(t)}<div class="text-[10px] text-slate-500">미국 ${esc(x.et)}</div></td>
      <td class="py-2 px-2 text-sm text-white">${esc(x.name)}<div class="text-[10px] text-slate-500">${esc(x.src || '')}</div></td>
      <td class="py-2 px-2 text-right text-xs text-slate-300 whitespace-nowrap">${it && isNum(it.last) ? `직전 ${esc(miPeriod(it, it.asOf))}: <b class="text-white">${miVal(it, it.last)}</b> ${it.kind === 'rate' ? '' : esc(it.unit)}` : '-'}
        ${it ? `<div class="text-[10px]">${MI_FREQ[it.freq]?.[0] || ''} ${miChgHtml(it, it.chg, 'c1')} · YoY ${miChgHtml(it, it.yoy, 'cy')}</div>` : ''}</td></tr>`; };
  const todayRel = cal.filter(x => x.date === D);
  const weekRel = cal.filter(x => x.date > D && x.date <= new Date(Date.parse(D) + 7 * 864e5).toISOString().slice(0, 10));
  // 실적
  const norm = t => String(t || '').toUpperCase().replace('-', '.');
  let byT = new Map(); try { const root7 = ntCoRoot(); (root7 ? ntCompaniesUnder(root7.id) : []).forEach(co => { const t = norm(ntTicker(co)); if (t) byT.set(t, co); }); } catch (e) {}
  const stk = new Map((stocksData || []).map(s => [norm(s.ticker), s]));
  const ers = (TN.ec?.rows || []).filter(r => r.d === D).map(r => ({ ...r, st: stk.get(norm(r.s)), co: byT.get(norm(r.s)), tm: ntEcTime(r) }));
  const mine = ers.filter(r => r.co), big = ers.filter(r => !r.co && r.st).sort((a, b) => (b.st.mktCap || 0) - (a.st.mktCap || 0)).slice(0, 40);
  const fmtM = v => !isNum(v) ? '-' : Math.abs(v) >= 1e9 ? '$' + (v / 1e9).toFixed(2) + 'B' : '$' + (v / 1e6).toFixed(0) + 'M';
  const erRow = r => `<tr class="border-t border-slate-800 hover:bg-slate-800/40">
    <td class="py-2 px-3 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded border text-[11px] font-semibold ${r.tm.col}">${r.tm.tag}</span><div class="text-[10px] text-slate-500 mt-0.5">${esc(r.tm.when)}</div></td>
    <td class="py-2 px-2"><button onclick="${r.co ? `ntGo('${r.co.id}','quarters')` : `openCompanyDrawer('${esc(r.st?.ticker || r.s)}')`}" class="font-mono font-bold text-white hover:text-sky-300">${esc(r.s)}</button>
      <div class="text-[11px] text-slate-400 truncate max-w-[220px]">${esc(r.st?.name || (r.co ? ntShortTitle(r.co.title) : ''))}</div></td>
    <td class="py-2 px-2 text-right font-mono text-xs">${r.st && isNum(r.st.mktCap) ? '$' + (r.st.mktCap / 1e9).toFixed(0) + 'B' : '-'}</td>
    <td class="py-2 px-2 text-right font-mono text-xs">${isNum(r.eE) ? '$' + r.eE.toFixed(2) : '-'}</td>
    <td class="py-2 px-2 text-right font-mono text-xs">${fmtM(r.rE)}</td>
    <td class="py-2 px-2 text-right font-mono text-xs">${r.st ? asPct(r.st.r1M) : '-'}</td>
    <td class="py-2 px-3 text-right">${r.co ? `<button onclick="ntGo('${r.co.id}','quarters')" class="px-2 py-1 rounded-md border border-sky-800 text-[11px] text-sky-200 hover:text-white">07 노트</button>` : `<button onclick="openCompanyDrawer('${esc(r.st?.ticker || r.s)}')" class="px-2 py-1 rounded-md border border-slate-700 text-[11px] text-slate-300 hover:text-white">기업 개요</button>`}</td></tr>`;
  const erHead = `<thead><tr class="text-[10px] text-slate-500 uppercase"><th class="py-2 px-3 text-left">시간(한국)</th><th class="py-2 px-2 text-left">종목</th><th class="py-2 px-2 text-right">시총</th><th class="py-2 px-2 text-right">EPS 예상</th><th class="py-2 px-2 text-right">매출 예상</th><th class="py-2 px-2 text-right">1M 수익률</th><th></th></tr></thead>`;
  const fut = ['ES=F', 'NQ=F', 'RTY=F', '^TNX', 'DX-Y.NYB', 'KRW=X', 'CL=F', 'GC=F', 'BTC-USD'];
  root.innerHTML = `
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div><div class="flex items-center gap-2"><h2 class="text-lg font-bold text-white">오늘 밤 미국장</h2>${methBtn('tonight')}</div>
        <p class="text-xs text-slate-400 mt-1">미국 <b class="text-white">${D.slice(5).replace('-', '/')}(${wdK})</b> 정규장 · 한국 <b class="text-white">${kd(o)}</b> 개장 · <b class="text-white">${kd(c)}</b> 마감 · 프리마켓 ${kd(pre)}부터 · 지금: <b class="text-amber-300">${state}</b></p></div>
    </div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-4">
      <div class="text-xs font-bold text-slate-300 mb-2.5">미국 선물·매크로 지금 <span class="font-normal text-slate-500">(1분마다 갱신)</span></div>
      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-5 gap-2">${fut.map(asCard).join('')}</div></div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl overflow-hidden">
      <div class="px-4 py-3 border-b border-terminal-border text-xs font-bold text-slate-300">경제지표 발표 <span class="font-normal text-slate-500">· 행을 누르면 01-6 Macro Indices 차트로 이동 · 발표 날짜 = FRED 일정, 시각 = 기관 통상 발표 시각</span></div>
      <div class="overflow-x-auto"><table class="w-full">${todayRel.length ? todayRel.map(relRow).join('') : `<tr><td class="py-5 px-4 text-sm text-slate-500">${TN.mi ? '오늘 밤 예정된 주요 지표가 없습니다' : '경제지표 일정 데이터가 아직 없습니다(다음 자동 갱신 후 표시)'}</td></tr>`}
        ${weekRel.length ? `<tr><td colspan="3" class="pt-3 pb-1 px-3 text-[10px] font-bold text-slate-500 uppercase bg-slate-900/50">이후 7일</td></tr>` + weekRel.map(x => relRow(x).replace('<td class="py-2 px-3 font-mono text-xs text-amber-200 whitespace-nowrap">', `<td class="py-2 px-3 font-mono text-xs text-slate-300 whitespace-nowrap"><div class="text-[10px] text-slate-500">${x.date.slice(5).replace('-', '/')}(${'일월화수목금토'[new Date(x.date + 'T12:00:00Z').getUTCDay()]})</div>`)).join('') : ''}</table></div></div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl overflow-hidden">
      <div class="px-4 py-3 border-b border-terminal-border text-xs font-bold text-slate-300">07에서 정리 중인 기업 실적 <span class="font-normal text-slate-500">· ${mine.length}곳</span></div>
      <div class="overflow-x-auto"><table class="w-full whitespace-nowrap">${mine.length ? erHead + mine.sort((a, b) => a.tm.key - b.tm.key).map(erRow).join('') : '<tr><td class="py-5 px-4 text-sm text-slate-500">오늘 밤 발표 예정인 07 정리 기업이 없습니다</td></tr>'}</table></div></div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl overflow-hidden">
      <div class="px-4 py-3 border-b border-terminal-border text-xs font-bold text-slate-300">유니버스 실적 발표 (시가총액 순, 최대 40곳) <span class="font-normal text-slate-500">· 전체 ${ers.length}곳 · 출처 Finnhub</span></div>
      <div class="overflow-x-auto"><table class="w-full whitespace-nowrap">${big.length ? erHead + big.map(erRow).join('') : `<tr><td class="py-5 px-4 text-sm text-slate-500">${TN.ec ? '오늘 밤 발표 예정인 유니버스 기업이 없습니다' : '실적 일정 데이터를 불러오지 못했습니다'}</td></tr>`}</table></div></div>`;
}

// ---------------------------------------------------------------- ③ 대만 월매출
const TW = { data: null, err: '', sel: '2330', grp: 'ALL', sort: 'yoy', asc: false };
async function renderTwrev() {
  const root = $('tw-root'); if (!root) return;
  if (!TW.data) {
    root.innerHTML = '<div class="py-16 text-center text-slate-500 text-sm">대만 월매출 불러오는 중…</div>';
    try { const r = await fetch('data/twrev.json?ts=' + Date.now(), { cache: 'no-store' }); if (!r.ok) throw new Error(r.status === 404 ? '다음 자동 갱신 후 표시됩니다' : 'HTTP ' + r.status); TW.data = await r.json(); }
    catch (e) { root.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-8 text-center text-sm text-slate-400">대만 월매출: ${esc(e.message)}</div>`; return; }
  }
  const D = TW.data, cs = D.companies || [], L = D.latest;
  const last = c => c.hist[c.hist.length - 1];
  const groups = [...new Set(cs.map(c => c.group))];
  const rev = v => isNum(v) ? 'NT$' + (v / 1e6).toLocaleString('en-US', { maximumFractionDigits: 1, minimumFractionDigits: 1 }) + 'B' : '-';
  // 그룹 합계 YoY: 최신 월에 발표한 기업들의 (이번 달 합 ÷ 작년 같은 달 합) − 1
  const grpYoy = g => { let a = 0, b = 0, n = 0; cs.filter(c => c.group === g).forEach(c => { const h = last(c); if (!h || h.ym !== L) return;
    const ly = c.hist.find(x => x.ym === `${+L.slice(0, 4) - 1}${L.slice(4)}`); if (ly) { a += h.rev; b += ly.rev; n++; } }); return b ? [(a / b - 1) * 100, n] : [null, n]; };
  const reported = cs.filter(c => c.hist.length && last(c).ym === L).length;
  let list = cs.filter(c => TW.grp === 'ALL' || c.group === TW.grp);
  const key = c => { const h = last(c); if (!h) return null; return TW.sort === 'name' ? c.name : TW.sort === 'rev' ? h.rev : h[TW.sort]; };
  list.sort((a, b) => { const x = key(a), y = key(b); if (TW.sort === 'name') return TW.asc ? String(x).localeCompare(y) : String(y).localeCompare(x); if (!isNum(x)) return 1; if (!isNum(y)) return -1; return TW.asc ? x - y : y - x; });
  const sel = cs.find(c => c.code === TW.sel) || cs[0];
  const mini = c => { const h = c.hist.slice(-12); if (!h.length) return ''; const m = Math.max(10, ...h.map(x => Math.abs(x.yoy ?? 0)));
    return `<div class="flex items-center gap-[2px] h-6">${h.map(x => { const v = x.yoy; const hh = isNum(v) ? Math.max(1, Math.abs(v) / m * 11) : 0;
      return `<div class="w-[5px] h-full relative" title="${x.ym} YoY ${isNum(v) ? v.toFixed(1) + '%' : '-'}"><div class="absolute w-full ${isNum(v) && v >= 0 ? 'bg-emerald-500' : 'bg-rose-500'}" style="${isNum(v) && v >= 0 ? `bottom:50%;height:${hh}px` : `top:50%;height:${hh}px`}"></div></div>`; }).join('')}</div>`; };
  const th = (k, l, al = 'text-right') => `<th onclick="TW.sort==='${k}'?TW.asc=!TW.asc:(TW.sort='${k}',TW.asc=${k === 'name'});renderTwrev()" class="py-2.5 px-3 ${al} cursor-pointer hover:text-white ${TW.sort === k ? 'text-white' : ''}">${l}${TW.sort === k ? (TW.asc ? ' ▲' : ' ▼') : ''}</th>`;
  const rows = list.map(c => { const h = last(c); const stale = !h || h.ym !== L;
    return `<tr onclick="TW.sel='${c.code}';renderTwrev()" class="cursor-pointer hover:bg-slate-800/60 ${c.code === sel?.code ? 'bg-blue-950/40' : ''}">
      <td class="py-2 px-3"><div class="font-semibold text-white">${esc(c.name)} <span class="font-mono text-[10px] text-slate-500">${c.code}</span></div><div class="text-[10px] text-slate-500">${esc(c.group)} · ${esc(c.desc)}</div></td>
      <td class="py-2 px-3 text-right font-mono text-[11px] ${stale ? 'text-amber-300' : 'text-slate-400'}">${h ? h.ym : '-'}${stale && h ? '<div class="text-[10px]">최신월 미발표</div>' : ''}</td>
      <td class="py-2 px-3 text-right font-num text-white">${h ? rev(h.rev) : '-'}</td>
      <td class="py-2 px-3 text-right font-mono text-xs">${asPct(h?.mom)}</td><td class="py-2 px-3 text-right font-mono text-xs font-bold">${asPct(h?.yoy)}</td>
      <td class="py-2 px-3 text-right font-mono text-xs">${asPct(h?.yoy3m)}</td><td class="py-2 px-3 text-right font-mono text-xs">${asPct(h?.cumYoy)}</td>
      <td class="py-2 px-3">${mini(c)}</td></tr>`; }).join('');
  root.innerHTML = `
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div><div class="flex items-center gap-2"><h2 class="text-lg font-bold text-white">대만 AI·반도체 공급망 월매출</h2>${methBtn('twrev')}</div>
        <p class="text-xs text-slate-400 mt-1">최신 <b class="text-white">${esc(L || '-')}</b> 매출 · 발표 ${reported}/${cs.length}곳 · 대만 상장사는 매월 10일까지 전월 매출 공시 · 출처 ${esc(D.source || '')}${D.mopsBlocked ? ' · <span class="text-amber-300">과거 이력 일부 수집 실패</span>' : ''}</p></div>
      <div class="flex flex-wrap gap-1 bg-slate-950 border border-slate-800 rounded-lg p-1">${['ALL', ...groups].map(g => `<button onclick="TW.grp='${g}';renderTwrev()" class="px-2.5 py-1 rounded-md text-[11px] font-semibold ${TW.grp === g ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${g === 'ALL' ? '전체' : esc(g)}</button>`).join('')}</div>
    </div>
    <div class="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2">${groups.map(g => { const [v, n] = grpYoy(g);
      return `<div class="bg-terminal-panel border border-terminal-border rounded-xl px-3 py-2"><div class="text-[10px] text-slate-400 truncate">${esc(g)}</div><div class="font-mono text-sm font-bold">${asPct(v)}</div><div class="text-[10px] text-slate-500">합계 YoY · ${n}곳</div></div>`; }).join('')}</div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5" id="tw-chart-box"></div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl overflow-hidden"><div class="overflow-x-auto"><table class="w-full text-xs whitespace-nowrap text-slate-200">
      <thead><tr class="bg-slate-900/90 border-b border-terminal-border text-[10px] text-slate-400 uppercase">${th('name', '기업', 'text-left')}<th class="py-2.5 px-3 text-right">기준월</th>${th('rev', '월매출')}${th('mom', 'MoM')}${th('yoy', 'YoY')}${th('yoy3m', '3개월 YoY')}${th('cumYoy', '누적 YoY')}<th class="py-2.5 px-3 text-left">최근 12개월 YoY</th></tr></thead>
      <tbody class="divide-y divide-slate-800/70">${rows}</tbody></table></div></div>`;
  twChart(sel);
}
function twChart(c) {
  const box = $('tw-chart-box'); if (!box || !c) return;
  const h = c.hist.slice(-36);
  if (h.length < 2) { box.innerHTML = '<div class="text-sm text-slate-500">이력 데이터가 부족합니다</div>'; return; }
  const W = 900, H = 260, pl = 56, pr = 46, pt = 12, pb = 26, n = h.length, bw = (W - pl - pr) / n;
  const mx = Math.max(...h.map(x => x.rev)) * 1.08, ys = h.map(x => x.yoy).filter(isNum), ymn = Math.min(0, ...ys), ymx = Math.max(0, ...ys), yr = (ymx - ymn) || 1;
  const Yb = v => pt + (H - pt - pb) * (1 - v / mx), Yl = v => pt + (H - pt - pb) * (1 - (v - ymn) / yr);
  const bars = h.map((x, i) => `<rect x="${(pl + i * bw + bw * 0.15).toFixed(1)}" width="${(bw * 0.7).toFixed(1)}" y="${Yb(x.rev).toFixed(1)}" height="${(H - pb - Yb(x.rev)).toFixed(1)}" fill="#3b82f6" opacity="0.55"><title>${x.ym} NT$${(x.rev / 1e6).toFixed(1)}B · MoM ${isNum(x.mom) ? x.mom.toFixed(1) + '%' : '-'} · YoY ${isNum(x.yoy) ? x.yoy.toFixed(1) + '%' : '-'}</title></rect>`).join('');
  const pts = h.map((x, i) => isNum(x.yoy) ? [pl + (i + 0.5) * bw, Yl(x.yoy)] : null).filter(Boolean);
  const line = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('');
  const yl = [0, 0.5, 1].map(f => mx / 1.08 * f).map(v => `<text x="${pl - 6}" y="${Yb(v) + 3}" text-anchor="end" fill="#64748b" font-size="10">${(v / 1e6).toFixed(0)}B</text><line x1="${pl}" x2="${W - pr}" y1="${Yb(v)}" y2="${Yb(v)}" stroke="#1e293b"/>`).join('');
  const yr2 = [ymn, 0, ymx].map(v => `<text x="${W - pr + 6}" y="${Yl(v) + 3}" fill="#f59e0b" font-size="10">${v.toFixed(0)}%</text>`).join('');
  const xl = h.map((x, i) => (i % 6 === 0 || i === n - 1) ? `<text x="${pl + (i + 0.5) * bw}" y="${H - 8}" text-anchor="middle" fill="#64748b" font-size="10">${x.ym.slice(2)}</text>` : '').join('');
  const L = h[n - 1];
  box.innerHTML = `<div class="flex flex-wrap items-baseline justify-between gap-2 mb-2"><div><span class="text-base font-bold text-white">${esc(c.name)}</span> <span class="font-mono text-xs text-slate-500">${c.code}.TW</span>
      <span class="text-[11px] text-slate-400 ml-2">${esc(c.group)} · ${esc(c.desc)}</span></div>
      <div class="text-xs text-slate-300">${L.ym} <b class="text-white">NT$${(L.rev / 1e6).toFixed(1)}B</b> · MoM ${asPct(L.mom)} · YoY ${asPct(L.yoy)} · 누적 YoY ${asPct(L.cumYoy)}${L.note && L.note !== '-' ? ` <span class="text-slate-500">· 비고: ${esc(L.note)}</span>` : ''}</div></div>
    <svg viewBox="0 0 ${W} ${H}" class="w-full h-[260px]" preserveAspectRatio="none">${yl}${yr2}<line x1="${pl}" x2="${W - pr}" y1="${Yl(0)}" y2="${Yl(0)}" stroke="#f59e0b" stroke-opacity="0.3" stroke-dasharray="3 3"/>${bars}<path d="${line}" fill="none" stroke="#f59e0b" stroke-width="2"/>${xl}</svg>
    <div class="text-[10px] text-slate-500 mt-1">파란 막대 = 월매출(NT$ 십억, 왼쪽 축) · 주황 선 = 전년 동월 대비(YoY, 오른쪽 축) · 막대에 마우스를 올리면 상세 · 표에서 기업을 누르면 바뀝니다</div>`;
}

function renderTab7(cs) { if (cs === 'tonight') renderTonight(); else if (cs === 'twrev') renderTwrev(); else renderAsia(); }
