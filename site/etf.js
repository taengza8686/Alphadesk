// 02-3 ETF Monitoring — etf.py 결과(data/etf.json, data/etf/<T>.json) 렌더링
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const isNum = v => typeof v === 'number' && isFinite(v);
  const CATS = ['지역', '국가', '섹터', '산업', '테마'];
  const PERS = [['1M', 1], ['3M', 3], ['6M', 6], ['YTD', 'YTD'], ['1Y', 12], ['3Y', 36], ['5Y', 60], ['10Y', 120], ['전체', 'ALL']];
  const RCOL = [['r1D', '1D'], ['r1W', '1W'], ['r1M', '1M'], ['r3M', '3M'], ['rYTD', 'YTD'], ['r1Y', '1Y'], ['r3Y', '3Y'], ['r5Y', '5Y'], ['r10Y', '10Y']];
  const S = { data: null, err: null, loading: false, hist: {}, sel: 'QQQ', cmp: 'SPY', per: '1Y', n: null, rel: 'ratio',
              cat: 'ALL', sub: 'ALL', type: 'ALL', q: '', sort: null, dir: -1, lang: 'ko', info: false };
  try { S.info = localStorage.getItem('etfInfoOpen') === '1'; } catch (e) { /* 저장소 없음 */ }

  const pct = (v, d = 1) => isNum(v) ? `${v >= 0 ? '+' : ''}${v.toFixed(d)}%` : '-';
  const aum = v => !isNum(v) ? '-' : v >= 1e9 ? `$${(v / 1e9).toFixed(v >= 1e11 ? 0 : 1)}B` : `$${(v / 1e6).toFixed(0)}M`;
  const fee = v => isNum(v) ? `${v.toFixed(2)}%` : '-';
  const heat = v => { if (!isNum(v)) return 'text-slate-500'; return v >= 0 ? (v >= 10 ? 'text-emerald-300' : 'text-emerald-400') : (v <= -10 ? 'text-rose-300' : 'text-rose-400'); };
  const bgHeat = v => { if (!isNum(v)) return ''; const a = Math.min(0.32, Math.abs(v) / 60 + 0.03); return `background:${v >= 0 ? `rgba(16,185,129,${a})` : `rgba(244,63,94,${a})`}`; };
  const item = t => S.data?.items.find(x => x.t === t);
  const card = h => `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-4 sm:p-5">${h}</div>`;

  async function loadHist(t) {
    if (S.hist[t] !== undefined) return S.hist[t];
    S.hist[t] = null;
    try { const r = await fetch(`data/etf/${encodeURIComponent(t)}.json?ts=${encodeURIComponent(S.data?.generatedAt || '')}`); if (!r.ok) throw 0; const j = await r.json(); S.hist[t] = { d: j.d, c: j.c }; }
    catch (e) { S.hist[t] = false; }
    return S.hist[t];
  }

  // ── 기간 창 계산: 시작일(기준점) 인덱스 ─────────────────────
  function startIdx(d) {
    const N = d.length; if (!N) return 0;
    if (S.n) return Math.max(0, N - S.n);
    const p = PERS.find(x => x[0] === S.per)?.[1];
    if (p === 'ALL') return 0;
    const last = new Date(d[N - 1] + 'T00:00:00Z');
    let st;
    if (p === 'YTD') st = new Date(Date.UTC(last.getUTCFullYear() - 1, 11, 31));
    else { st = new Date(last); st.setUTCMonth(st.getUTCMonth() - p); }
    const ss = st.toISOString().slice(0, 10);
    let i = N - 1; while (i > 0 && d[i] > ss) i--;   // 시작일 당일 또는 직전 거래일 = 기준점
    return i;
  }

  // ── 공용 선 차트 (SVG) ─────────────────────────────────────
  const W = 720, H = 230, PL = 56, PR = 14, PT = 12, PB = 26;
  function nice(lo, hi, m0) { const st = Math.pow(10, Math.floor(Math.log10((hi - lo) / m0 || 1))); const m = [1, 2, 2.5, 5, 10].find(m => (hi - lo) / (st * m) <= m0) * st; const o = []; for (let v = Math.ceil(lo / m) * m; v <= hi + 1e-9; v += m) o.push(+v.toFixed(6)); return o; }
  function lineSvg(id, dates, series, fmt, refY) {
    const N = dates.length;
    const all = series.flatMap(s => s.v.filter(isNum)); if (!all.length) return '<div class="flex items-center justify-center text-slate-500 text-sm" style="aspect-ratio:720/230">데이터 없음</div>';
    let lo = Math.min(...all), hi = Math.max(...all); if (isNum(refY)) { lo = Math.min(lo, refY); hi = Math.max(hi, refY); }
    const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.02 || 1; lo -= pad; hi += pad;
    const x = i => PL + (N > 1 ? i / (N - 1) : 0.5) * (W - PL - PR), y = v => PT + (1 - (v - lo) / (hi - lo)) * (H - PT - PB);
    let g = '';
    nice(lo, hi, 5).forEach(v => { g += `<line x1="${PL}" x2="${W - PR}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="#1e293b"/><text x="${PL - 6}" y="${(y(v) + 3).toFixed(1)}" text-anchor="end" font-size="10" fill="#64748b">${fmt(v)}</text>`; });
    if (isNum(refY)) g += `<line x1="${PL}" x2="${W - PR}" y1="${y(refY).toFixed(1)}" y2="${y(refY).toFixed(1)}" stroke="#94a3b8" stroke-opacity=".5" stroke-dasharray="4 4"/>`;
    // x축 라벨
    const spanD = (new Date(dates[N - 1]) - new Date(dates[0])) / 864e5, nl = 6; let lastLab = -1e9;
    for (let k = 0; k <= nl; k++) { const i = Math.round(k * (N - 1) / nl); const xx = x(i); if (xx - lastLab < 70) continue; lastLab = xx;
      const ds = dates[i]; const lab = spanD > 900 ? ds.slice(0, 7) : spanD > 120 ? ds.slice(2, 7).replace('-', '.') : ds.slice(5).replace('-', '/');
      g += `<text x="${xx.toFixed(1)}" y="${H - PB + 16}" text-anchor="${k === 0 ? 'start' : k === nl ? 'end' : 'middle'}" font-size="10" fill="#94a3b8">${lab}</text>`; }
    series.forEach((s, si) => {
      let p = '', pen = false; s.v.forEach((v, i) => { if (!isNum(v)) { pen = false; return; } p += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true; });
      if (s.area && p) { const i0 = s.v.findIndex(isNum), i1 = s.v.length - 1 - [...s.v].reverse().findIndex(isNum);
        g += `<defs><linearGradient id="${id}-g${si}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${s.color}" stop-opacity=".28"/><stop offset="1" stop-color="${s.color}" stop-opacity="0"/></linearGradient></defs><path d="${p}L${x(i1).toFixed(1)},${H - PB}L${x(i0).toFixed(1)},${H - PB}Z" fill="url(#${id}-g${si})"/>`; }
      g += `<path d="${p}" fill="none" stroke="${s.color}" stroke-width="${s.w || 1.8}" ${s.dash ? 'stroke-dasharray="5 4"' : ''} stroke-opacity="${s.op || 1}"/>`;
      const li = s.v.length - 1; if (isNum(s.v[li]) && !s.noDot) g += `<circle cx="${x(li).toFixed(1)}" cy="${y(s.v[li]).toFixed(1)}" r="3.2" fill="${s.color}"/>`;
    });
    g += `<line id="${id}-vl" x1="0" x2="0" y1="${PT}" y2="${H - PB}" stroke="#cbd5e1" stroke-opacity=".5" style="display:none"/>`;
    series.forEach((s, si) => { g += `<circle id="${id}-hd${si}" r="3.5" fill="#0f1623" stroke="${s.color}" stroke-width="2" style="display:none"/>`; });
    return `<div class="relative select-none" onmousemove="etfHover(event,'${id}')" onmouseleave="etfHover(null,'${id}')"><svg id="${id}-svg" viewBox="0 0 ${W} ${H}" class="w-full block">${g}</svg>
      <div id="${id}-tip" class="absolute pointer-events-none bg-slate-950/95 border border-slate-700 rounded-lg px-3 py-2 text-[11px] text-slate-200 shadow-xl" style="display:none;top:6px"></div></div>`;
  }
  const GEO = {};
  window.etfHover = function (e, id) {
    const G = GEO[id], tip = $(id + '-tip'), vl = $(id + '-vl'); if (!G || !tip) return;
    const hide = () => { tip.style.display = 'none'; vl.style.display = 'none'; G.series.forEach((s, si) => { const c = $(`${id}-hd${si}`); if (c) c.style.display = 'none'; }); };
    if (!e) return hide();
    const svg = $(id + '-svg'), r = svg.getBoundingClientRect(), sx = (e.clientX - r.left) * W / r.width, N = G.dates.length;
    if (sx < PL - 4 || sx > W - PR + 4) return hide();
    const i = Math.max(0, Math.min(N - 1, Math.round((sx - PL) / (W - PL - PR) * (N - 1)))), xx = PL + (N > 1 ? i / (N - 1) : .5) * (W - PL - PR);
    vl.setAttribute('x1', xx); vl.setAttribute('x2', xx); vl.style.display = '';
    G.series.forEach((s, si) => { const c = $(`${id}-hd${si}`), v = s.v[i]; if (!c) return; if (isNum(v)) { c.setAttribute('cx', xx); c.setAttribute('cy', PT + (1 - (v - G.lo) / (G.hi - G.lo)) * (H - PT - PB)); c.style.display = ''; } else c.style.display = 'none'; });
    tip.innerHTML = `<div class="font-semibold text-white mb-1">${G.dates[i]}</div>` + G.tip(i);
    tip.style.display = 'block';
    const px = xx * r.width / W, tw = tip.offsetWidth; tip.style.left = Math.max(0, Math.min(r.width - tw, px + (px > r.width / 2 ? -tw - 12 : 12))) + 'px';
  };
  function regGeo(id, dates, series, tipFn, refY) {
    const all = series.flatMap(s => s.v.filter(isNum)); let lo = Math.min(...all), hi = Math.max(...all); if (isNum(refY)) { lo = Math.min(lo, refY); hi = Math.max(hi, refY); }
    const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.02 || 1; GEO[id] = { dates, series, tip: tipFn, lo: lo - pad, hi: hi + pad };
  }

  // ── 차트 2개 ───────────────────────────────────────────────
  function chartsHtml() {
    const a = S.hist[S.sel], b = S.hist[S.cmp], A = item(S.sel), B = item(S.cmp);
    const perBtns = PERS.map(([k]) => `<button onclick="etfPer('${k}')" class="px-2 py-0.5 rounded text-[11px] font-semibold ${!S.n && S.per === k ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${k}</button>`).join('');
    const opts = (S.data.items || []).filter(x => isNum(x.px)).map(x => `<option value="${x.t}" ${x.t === S.cmp ? 'selected' : ''}>${x.t} · ${esc((x.tag || x.sub || '').slice(0, 22))}</option>`).join('');
    let left = '<div class="flex items-center justify-center text-slate-500 text-sm" style="aspect-ratio:720/230">가격 불러오는 중…</div>', right = left, lstat = '', rstat = '';
    if (a === false) left = right = '<div class="flex items-center justify-center text-slate-500 text-sm" style="aspect-ratio:720/230">가격 데이터가 없습니다</div>';
    if (a) {
      const i0 = startIdx(a.d), d = a.d.slice(i0), c = a.c.slice(i0), base = c[0], last = c[c.length - 1];
      const series = [{ v: c, color: '#60a5fa', area: true, w: 2 }];
      regGeo('etfp', d, series, i => `<div class="font-num text-sm text-white">$${c[i].toFixed(2)}</div><div class="font-num ${heat(c[i] / base * 100 - 100)}">기준일 대비 ${pct(c[i] / base * 100 - 100, 2)}</div>`);
      left = lineSvg('etfp', d, series, v => '$' + (v >= 1000 ? v.toFixed(0) : v >= 100 ? v.toFixed(0) : v.toFixed(v >= 10 ? 1 : 2)));
      const hi = Math.max(...c), lo = Math.min(...c);
      lstat = `<span class="font-num text-white text-base font-bold">$${last.toFixed(2)}</span><span class="font-num ${heat(last / base * 100 - 100)} font-semibold">${pct(last / base * 100 - 100, 2)}</span><span class="text-slate-500">· 기간 고점 $${hi.toFixed(2)} (${pct(last / hi * 100 - 100)}) · 저점 $${lo.toFixed(2)} · ${d[0]} ~ ${d[d.length - 1]}</span>`;
      if (b && S.cmp !== S.sel) {
        const mb = new Map(b.d.map((x, i) => [x, b.c[i]]));
        // 기준점: 두 ETF 모두 가격이 있는 첫 날(선택 기간 시작일 또는 비교 ETF 상장일)
        let j0 = d.findIndex(x => mb.has(x));
        if (j0 < 0) right = '<div class="flex items-center justify-center text-slate-500 text-sm" style="aspect-ratio:720/230">겹치는 기간이 없습니다</div>';
        else {
          const dd = d.slice(j0), ca = c.slice(j0), cb = dd.map(x => mb.get(x) ?? null);
          // 비교 ETF 빈 날짜는 직전 값으로
          for (let k = 1; k < cb.length; k++) if (!isNum(cb[k])) cb[k] = cb[k - 1];
          const a0 = ca[0], b0 = cb[0];
          const ia = ca.map(v => v / a0 * 100), ib = cb.map(v => isNum(v) ? v / b0 * 100 : null), ratio = ia.map((v, k) => isNum(ib[k]) ? v / ib[k] * 100 : null);
          const series2 = S.rel === 'ratio' ? [{ v: ratio, color: '#a78bfa', area: true, w: 2 }] : [{ v: ia, color: '#60a5fa', w: 2 }, { v: ib, color: '#fbbf24', w: 1.8 }];
          regGeo('etfr', dd, series2, k => `<div class="font-num"><span class="text-sky-300">${S.sel}</span> ${ia[k].toFixed(1)} · <span class="text-amber-300">${S.cmp}</span> ${isNum(ib[k]) ? ib[k].toFixed(1) : '-'}</div><div class="font-num mt-0.5">상대지수 <span class="text-violet-300 font-semibold">${isNum(ratio[k]) ? ratio[k].toFixed(1) : '-'}</span> <span class="${heat(ia[k] - ib[k])}">(${isNum(ib[k]) ? (ia[k] - ib[k] >= 0 ? '+' : '') + (ia[k] - ib[k]).toFixed(1) + '%p' : '-'})</span></div>`, 100);
          right = lineSvg('etfr', dd, series2, v => v.toFixed(0), 100);
          const L = ia.length - 1, rr = ratio[L];
          rstat = `<span class="font-num text-violet-300 text-base font-bold">${isNum(rr) ? rr.toFixed(1) : '-'}</span><span class="text-slate-400">${S.sel} <span class="font-num ${heat(ia[L] - 100)}">${pct(ia[L] - 100)}</span> vs ${S.cmp} <span class="font-num ${heat(ib[L] - 100)}">${pct(ib[L] - 100)}</span> → <span class="font-num ${heat(ia[L] - ib[L])} font-semibold">${(ia[L] - ib[L] >= 0 ? '+' : '') + (ia[L] - ib[L]).toFixed(1)}%p</span></span><span class="text-slate-500">· 기준일 ${dd[0]} = 100</span>`;
        }
      } else if (S.cmp === S.sel) right = '<div class="flex items-center justify-center text-slate-500 text-sm" style="aspect-ratio:720/230">비교 대상으로 다른 ETF를 고르세요</div>';
      else if (b === false) right = '<div class="flex items-center justify-center text-slate-500 text-sm" style="aspect-ratio:720/230">비교 ETF 가격 데이터가 없습니다</div>';
    }
    const relBtns = [['ratio', '상대지수 (선택 ÷ 비교)'], ['both', '두 ETF 각각 100 기준']].map(([k, l]) => `<button onclick="etfRel('${k}')" class="px-2 py-0.5 rounded text-[11px] font-semibold ${S.rel === k ? 'bg-violet-600 text-white' : 'text-slate-400 hover:text-white'}">${l}</button>`).join('');
    return `<div class="flex flex-wrap items-center justify-between gap-2 mb-3"><div class="text-xs text-slate-400">조회 기간 <span class="text-slate-500">(차트 위에서 마우스 휠로 확대·축소)</span></div><div class="flex flex-wrap gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1">${perBtns}${S.n ? `<span class="px-2 py-0.5 text-[11px] text-amber-300">${S.n}거래일</span>` : ''}</div></div>
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-4">
      ${card(`<div class="flex items-start justify-between gap-2 mb-2"><div><div class="text-sm font-bold text-white">가격 · <span class="text-sky-300">${S.sel}</span> <span class="text-slate-400 font-normal">${esc(A?.name || '')}</span></div><div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-[11px] mt-1">${lstat}</div></div></div><div id="etf-wheel-p">${left}</div><div class="text-[10px] text-slate-500 mt-1">일별 종가(분할 반영·분배금 미반영)</div>`)}
      ${card(`<div class="flex flex-wrap items-start justify-between gap-2 mb-2"><div><div class="text-sm font-bold text-white">상대지수 · <span class="text-sky-300">${S.sel}</span> vs <select onchange="etfCmp(this.value)" class="bg-slate-900 border border-slate-700 rounded-md px-1.5 py-0.5 text-xs text-amber-300 font-semibold">${opts}</select></div><div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-[11px] mt-1">${rstat}</div></div><div class="flex gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1">${relBtns}</div></div><div id="etf-wheel-r">${right}</div><div class="text-[10px] text-slate-500 mt-1">${S.rel === 'ratio' ? '상대지수 = (선택 ETF 지수 ÷ 비교 ETF 지수) × 100 · 100 위 = 비교 대상보다 잘함' : `<span class="text-sky-300">━ ${S.sel}</span> <span class="text-amber-300 ml-1">━ ${S.cmp}</span> · 두 ETF 모두 기준일 종가 = 100`}</div>`)}
    </div>`;
  }

  // ── 선택 ETF 정보 ─────────────────────────────────────────
  function infoHtml() {
    const x = item(S.sel); if (!x) return '';
    const sumTxt = S.lang === 'ko' && x.summaryKo ? x.summaryKo : x.summary;
    const kv = (k, v) => `<div class="bg-slate-900/60 border border-slate-800 rounded-xl px-3 py-2"><div class="text-[10px] text-slate-500">${k}</div><div class="text-sm text-white font-num font-semibold mt-0.5">${v}</div></div>`;
    const typeBadge = `<span class="px-2 py-0.5 rounded-md text-[11px] font-bold ${x.type === 'Active' ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30' : 'bg-sky-500/15 text-sky-300 border border-sky-500/30'}">${x.type}</span>`;
    const top = (x.top || []), tmax = Math.max(1, ...top.map(r => r[2] || 0)), tsum = top.reduce((s, r) => s + (r[2] || 0), 0);
    const topHtml = top.length ? `<table class="w-full text-xs"><tbody>${top.map((r, i) => `<tr class="border-b border-slate-800/60"><td class="py-1.5 pr-2 text-slate-500 w-5">${i + 1}</td><td class="py-1.5 pr-2 font-semibold text-white whitespace-nowrap">${esc(r[0])}</td><td class="py-1.5 pr-2 text-slate-400 truncate max-w-[180px]">${esc(r[1])}</td><td class="py-1.5 w-[38%]"><div class="flex items-center gap-2"><div class="h-1.5 rounded-full bg-blue-500/70" style="width:${(r[2] / tmax * 100).toFixed(0)}%"></div><span class="font-num text-slate-200 shrink-0">${isNum(r[2]) ? r[2].toFixed(2) + '%' : '-'}</span></div></td></tr>`).join('')}</tbody></table><div class="text-[10px] text-slate-500 mt-1.5">Top10 합계 ${tsum.toFixed(1)}% · 출처 Yahoo Finance(운용사 공시 기준, 기준일 표시 없음)${x.topStale ? ' · <span class="text-amber-300">최근 갱신 실패로 직전 값</span>' : ''}</div>`
      : '<div class="text-xs text-slate-500 py-4">구성종목 정보가 없습니다' + (x.t === 'SLV' ? ' (은 현물 보유 신탁)' : '') + '</div>';
    const rets = RCOL.map(([k, l]) => `<div class="text-center rounded-lg py-1.5" style="${bgHeat(x[k])}"><div class="text-[10px] text-slate-400">${l}</div><div class="font-num text-xs font-semibold ${heat(x[k])}">${pct(x[k])}</div></div>`).join('');
    if (!S.info) return `<div onclick="etfToggleInfo()" class="cursor-pointer bg-terminal-panel border border-terminal-border rounded-2xl px-4 sm:px-5 py-3 flex flex-wrap items-center justify-between gap-2 hover:border-slate-600">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs"><span class="text-base font-extrabold text-white">${x.t}</span>${typeBadge}<span class="text-slate-300 truncate max-w-[260px]">${esc(x.name || '')}</span><span class="text-slate-500">보수 <span class="text-slate-200 font-num">${fee(x.fee)}</span></span><span class="text-slate-500">AUM <span class="text-slate-200 font-num">${aum(x.aum)}</span></span><span class="text-slate-500">1Y <span class="font-num ${heat(x.r1Y)}">${pct(x.r1Y)}</span></span></div>
      <button class="flex items-center gap-1 text-[11px] text-slate-300 hover:text-white border border-slate-700 rounded-lg px-2.5 py-1">ETF 정보 펼치기 <span class="text-[10px]">▼</span></button></div>`;
    return card(`<div class="flex flex-wrap items-start justify-between gap-3">
        <div><div class="flex flex-wrap items-center gap-2"><span class="text-xl font-extrabold text-white">${x.t}</span>${typeBadge}<span class="text-[11px] text-slate-400 border border-slate-700 rounded-md px-1.5 py-0.5">${esc(x.cat)} › ${esc(x.sub)}</span>${x.mkt ? `<span class="text-[11px] text-slate-500">${esc(x.mkt)}</span>` : ''}</div>
          <div class="text-sm text-slate-300 mt-1">${esc(x.name || '')}</div><div class="text-[11px] text-slate-500 mt-0.5">${esc(x.family || '')}${x.tag ? ' · ' + esc(x.tag) : ''}${x.ycat ? ' · Morningstar 분류 ' + esc(x.ycat) : ''}</div></div>
        <button onclick="etfToggleInfo()" class="flex items-center gap-1 text-[11px] text-slate-300 hover:text-white border border-slate-700 rounded-lg px-2.5 py-1">ETF 정보 접기 <span class="text-[10px]">▲</span></button></div>
      ${true ? `<div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 mt-4">${kv('총보수 (연)', fee(x.fee))}${kv('순자산 (AUM)', aum(x.aum))}${kv('운용 방식', x.type + (x.type === 'Passive' ? ' (지수 추종)' : ''))}${kv('상장일', esc(x.inception || x.first || '-'))}${kv('52주 고점 대비', `<span class="${heat(x.dd52)}">${pct(x.dd52)}</span>`)}${kv('1년 변동성', isNum(x.vol1Y) ? x.vol1Y.toFixed(1) + '%' : '-')}</div>
      <div class="mt-2 text-xs text-slate-400">벤치마크: <span class="text-slate-200">${x.type === 'Passive' ? esc(x.bench || '있음 (지수 추종)') : '없음 (액티브 운용)'}</span>${x.typeSrc ? ` <span class="text-slate-500">· 운용 방식 판정 근거: ${esc(x.typeSrc)}</span>` : ''}</div>
      <div class="grid grid-cols-5 sm:grid-cols-9 gap-1.5 mt-3">${rets}</div>
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-5 mt-4">
        <div><div class="flex items-center justify-between mb-2"><div class="text-xs font-semibold text-slate-300">펀드 설명</div>${x.summaryKo ? `<div class="flex gap-1">${[['ko', '한국어'], ['en', '원문']].map(([k, l]) => `<button onclick="etfLang('${k}')" class="text-[10px] px-1.5 py-0.5 rounded ${S.lang === k ? 'bg-slate-700 text-white' : 'text-slate-500 hover:text-white'}">${l}</button>`).join('')}</div>` : ''}</div><div class="text-xs leading-relaxed text-slate-300 whitespace-pre-line">${esc(sumTxt || '설명 없음')}</div></div>
        <div><div class="text-xs font-semibold text-slate-300 mb-2">구성종목 Top 10</div>${topHtml}</div>
      </div>` : ''}`);
  }

  // ── 목록 ──────────────────────────────────────────────────
  function rowsFiltered() {
    let r = (S.data.items || []).filter(x => (S.cat === 'ALL' || x.cat === S.cat) && (S.sub === 'ALL' || x.sub === S.sub) && (S.type === 'ALL' || x.type === S.type));
    if (S.q) { const q = S.q.toLowerCase(); r = r.filter(x => [x.t, x.name, x.sub, x.tag, x.family].some(v => (v || '').toLowerCase().includes(q))); }
    if (S.sort) r = [...r].sort((a, b) => { const va = a[S.sort], vb = b[S.sort]; if (typeof va === 'string' || typeof vb === 'string') return S.dir * String(va || '').localeCompare(String(vb || ''), 'ko'); if (!isNum(va)) return 1; if (!isNum(vb)) return -1; return S.dir * (va - vb); });
    return r;
  }
  function listHtml() {
    const all = S.data.items || [];
    const subs = [...new Set(all.filter(x => S.cat === 'ALL' || x.cat === S.cat).map(x => x.sub))];
    const chip = (k, l, n) => `<button onclick="etfCat('${k}')" class="px-3 py-1.5 rounded-lg text-xs font-semibold ${S.cat === k ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${l} <span class="text-[10px] opacity-70">${n}</span></button>`;
    const rows = rowsFiltered();
    const th = (k, l, right = true) => `<th onclick="etfSort('${k}')" class="etf-th py-2.5 px-2 ${right ? 'text-right' : 'text-left'} cursor-pointer hover:text-white whitespace-nowrap ${k === 't' ? 'etf-th-l' : ''}">${l}${S.sort === k ? (S.dir < 0 ? ' ▼' : ' ▲') : ''}</th>`;
    let body = '', prev = null;
    rows.forEach(x => {
      const grp = `${x.cat} › ${x.sub}`;
      if (!S.sort && grp !== prev) { body += `<tr><td colspan="${8 + RCOL.length}" class="pt-4 pb-1.5 px-2 text-[11px] font-bold text-blue-300 tracking-wide">${esc(grp)}</td></tr>`; prev = grp; }
      const on = x.t === S.sel, isC = x.t === S.cmp;
      body += `<tr onclick="etfPick('${x.t}')" class="cursor-pointer border-b border-slate-800/60 ${on ? 'bg-blue-950/50' : 'hover:bg-slate-800/40'}">
        <td class="sticky-col py-1 px-2 whitespace-nowrap${on ? ' sticky-hl' : ''}"><span class="font-bold ${on ? 'text-sky-300' : 'text-white'}">${x.t}</span>${isC ? ' <span class="text-[9px] text-amber-300 border border-amber-500/40 rounded px-1">비교</span>' : ''}</td>
        <td class="py-1 px-2 text-slate-300 max-w-[220px] truncate" title="${esc(x.name || '')}">${esc(x.tag || x.name || '')}</td>
        <td class="py-1 px-2 text-center"><span class="text-[10px] font-bold ${x.type === 'Active' ? 'text-amber-300' : 'text-sky-300'}">${x.type === 'Active' ? 'A' : 'P'}</span></td>
        <td class="py-1 px-2 text-right font-num text-slate-300">${fee(x.fee)}</td>
        <td class="py-1 px-2 text-right font-num text-slate-300">${aum(x.aum)}</td>
        <td class="py-1 px-2 text-right font-num text-white">${isNum(x.px) ? x.px.toFixed(2) : '-'}</td>
        ${RCOL.map(([k]) => `<td class="py-1 px-2 text-right font-num ${heat(x[k])}" style="${bgHeat(x[k])}">${pct(x[k])}</td>`).join('')}
        <td class="py-1 px-2 text-right font-num ${heat(x.dd52)}">${pct(x.dd52)}</td>
        <td class="py-1 px-1 text-center"><button onclick="event.stopPropagation();etfCmp('${x.t}')" title="비교 대상으로" class="text-[10px] text-slate-500 hover:text-amber-300">vs</button></td></tr>`;
    });
    return card(`<div class="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div class="flex flex-wrap gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1">${chip('ALL', '전체', all.length)}${[...CATS, ...[...new Set(all.map(x => x.cat))].filter(c => !CATS.includes(c))].map(c => chip(c, c, all.filter(x => x.cat === c).length)).join('')}</div>
        <div class="flex flex-wrap items-center gap-2">
          <select onchange="etfSub(this.value)" class="bg-terminal-card border border-terminal-border rounded-lg px-2 py-1.5 text-xs text-slate-200"><option value="ALL">세부 분류 전체</option>${subs.map(s => `<option ${S.sub === s ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
          <select onchange="etfType(this.value)" class="bg-terminal-card border border-terminal-border rounded-lg px-2 py-1.5 text-xs text-slate-200">${[['ALL', 'Passive + Active'], ['Passive', 'Passive만'], ['Active', 'Active만']].map(([k, l]) => `<option value="${k}" ${S.type === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
          <input id="etf-q" value="${esc(S.q)}" oninput="etfQ(this.value)" placeholder="티커·이름 검색" class="bg-terminal-card border border-terminal-border rounded-lg px-2.5 py-1.5 text-xs text-slate-200 w-36 focus:outline-none">
        </div></div>
      <div class="text-[11px] text-slate-500 mb-2">${rows.length}개 · 행을 누르면 위 차트와 정보가 그 ETF로 바뀝니다 · <span class="text-amber-300">vs</span> = 비교 대상으로 지정 · 열 제목을 누르면 정렬${S.sort ? ` · <button onclick="etfSort(null)" class="text-blue-300 hover:underline">분류별 보기로</button>` : ''}</div>
      <div class="overflow-auto rounded-lg" style="max-height:calc(100vh - 210px)"><table class="w-full text-xs border-separate border-spacing-0"><thead class="text-slate-400"><tr class="[&>th]:border-b [&>th]:border-slate-700">${th('t', '티커', false)}${th('tag', '설명', false)}<th class="etf-th py-2.5 px-2 text-center">P/A</th>${th('fee', '보수')}${th('aum', 'AUM')}${th('px', '가격')}${RCOL.map(([k, l]) => th(k, l)).join('')}${th('dd52', '52주 고점比')}<th class="etf-th"></th></tr></thead><tbody>${body}</tbody></table></div>
      <div class="text-[10px] text-slate-500 mt-1.5">표 안에서 스크롤하면 열 제목 줄과 티커 열이 고정됩니다</div>`);
  }

  // ── 렌더 ─────────────────────────────────────────────────
  async function render() {
    const root = $('etf-root'); if (!root) return;
    if (!S.data && !S.loading) {
      S.loading = true; root.innerHTML = '<div class="flex items-center justify-center text-slate-500 text-sm" style="aspect-ratio:720/230">ETF 데이터 불러오는 중…</div>';
      try { const r = await fetch('data/etf.json?ts=' + (window.DATA?.generatedAt || Date.now()), { cache: 'no-store' }); if (!r.ok) throw new Error(r.status === 404 ? '다음 자동 갱신 후 표시됩니다' : 'HTTP ' + r.status); S.data = await r.json(); }
      catch (e) { S.err = e.message; }
      S.loading = false;
    }
    if (S.err) { root.innerHTML = card(`<div class="py-10 text-center text-slate-400 text-sm">ETF 데이터를 불러오지 못했습니다: ${esc(S.err)}</div>`); return; }
    if (!S.data) return;
    if (!item(S.sel)) S.sel = S.data.items.find(x => isNum(x.px))?.t;
    if (!item(S.cmp) || S.cmp === S.sel) S.cmp = S.sel === 'SPY' ? 'QQQ' : 'SPY';
    const need = [S.sel, S.cmp].filter(t => S.hist[t] === undefined);
    const y = window.scrollY;
    root.style.overflowAnchor = 'none';   // 다시 그릴 때 브라우저가 스크롤 위치를 임의로 옮기지 않도록
    root.innerHTML = `<div class="space-y-4">
      ${card(`<div class="flex flex-wrap items-center justify-between gap-2"><div class="flex items-center gap-2"><h3 class="text-base font-bold text-white">ETF Monitoring</h3>${typeof methBtn === 'function' ? methBtn('etf') : ''}</div><div class="text-[11px] text-slate-500">${S.data.items.length}개 ETF · 기준 ${esc(S.data.asOf || '-')} 종가 · ${esc(S.data.source || '')}</div></div>`)}
      <div id="etf-charts">${chartsHtml()}</div>
      <div id="etf-info">${infoHtml()}</div>
      <div id="etf-list">${listHtml()}</div></div>`;
    window.scrollTo(0, y);
    bindWheel();
    if (need.length) { await Promise.all(need.map(loadHist)); drawCharts(); }
  }
  function drawCharts() { const el = $('etf-charts'); if (el) { el.innerHTML = chartsHtml(); bindWheel(); } }
  function bindWheel() {
    ['etf-wheel-p', 'etf-wheel-r'].forEach(id => { const el = $(id); if (!el || el._wb) return; el._wb = 1;
      el.addEventListener('wheel', e => { const a = S.hist[S.sel]; if (!a) return; e.preventDefault();
        const N = a.d.length, cur = S.n || (N - startIdx(a.d));
        S.n = Math.max(15, Math.min(N, Math.round(cur * (e.deltaY > 0 ? 1.15 : 1 / 1.15))));
        if (S.n >= N) S.n = N; drawCharts(); }, { passive: false }); });
  }

  window.renderETF = render;
  window.etfPer = k => { S.per = k; S.n = null; drawCharts(); };
  window.etfRel = k => { S.rel = k; drawCharts(); };
  // 목록을 다시 그려도 보던 위치(페이지 스크롤·표 안 스크롤)를 그대로 유지
  function keepPos(fn) {
    const box = document.querySelector('#etf-list .overflow-auto'), st = box ? [box.scrollTop, box.scrollLeft] : null, y = window.scrollY;
    fn();
    const nb = document.querySelector('#etf-list .overflow-auto'); if (nb && st) { nb.scrollTop = st[0]; nb.scrollLeft = st[1]; }
    window.scrollTo(0, y);
  }
  window.etfCmp = async t => { S.cmp = t; if (S.hist[t] === undefined) await loadHist(t); keepPos(() => { drawCharts(); const l = $('etf-list'); if (l) l.innerHTML = listHtml(); }); };
  window.etfPick = async t => { S.sel = t; if (S.cmp === t) S.cmp = t === 'SPY' ? 'QQQ' : 'SPY';
    keepPos(() => { const l = $('etf-list'); if (l) l.innerHTML = listHtml(); const inf = $('etf-info'); if (inf) inf.innerHTML = infoHtml(); drawCharts(); });
    await Promise.all([S.sel, S.cmp].map(loadHist)); keepPos(drawCharts); };
  window.etfToggleInfo = () => { S.info = !S.info; try { localStorage.setItem('etfInfoOpen', S.info ? '1' : '0'); } catch (e) { /* 무시 */ } const inf = $('etf-info'); if (inf) inf.innerHTML = infoHtml(); };
  window.etfLang = k => { S.lang = k; const inf = $('etf-info'); if (inf) inf.innerHTML = infoHtml(); };
  const relist = () => keepPos(() => { const l = $('etf-list'); if (l) l.innerHTML = listHtml(); });
  window.etfCat = k => { S.cat = k; S.sub = 'ALL'; relist(); };
  window.etfSub = k => { S.sub = k; relist(); };
  window.etfType = k => { S.type = k; relist(); };
  window.etfQ = v => { S.q = v; relist(); const q = $('etf-q'); if (q) { q.focus(); q.setSelectionRange(v.length, v.length); } };
  window.etfSort = k => { if (!k) { S.sort = null; } else if (S.sort === k) S.dir = -S.dir; else { S.sort = k; S.dir = ['t', 'tag'].includes(k) ? 1 : -1; } relist(); };
})();
