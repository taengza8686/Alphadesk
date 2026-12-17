// 00-6 ADR — adr.py 결과(DATA.adr) 렌더링
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const isNum = v => typeof v === 'number' && isFinite(v);
  const RANGES = [['3M', 63], ['6M', 126], ['1Y', 252], ['3Y', 756], ['5Y', 9999]];
  let RANGE = '1Y', DAYS = 252;                       // DAYS = 화면에 보이는 거래일 수(휠로 연속 조절)
  const spanTxt = n => n < 42 ? `${n}거래일` : n < 252 ? `${Math.round(n / 21)}개월` : `${(n / 252).toFixed(n < 756 ? 1 : 0)}년`;
  const NAMES = { spx: ['S&P 500', '#60a5fa'], ndx: ['Nasdaq-100', '#c084fc'] };

  const state = (v, b) => !isNum(v) ? ['-', 'text-slate-400'] : v >= b.p90 ? ['과열권', 'text-rose-300'] : v <= b.p10 ? ['침체권', 'text-lime-300'] : v >= 100 ? ['상승 우위', 'text-sky-300'] : ['하락 우위', 'text-amber-300'];

  // 위: 20일 ADR(선) + 100 기준선 + 5년 10%/90% 띠 · 아래: 지수 종가
  function chart(o, color) {
    const H0 = o.hist, n = Math.max(2, Math.min(H0.d.length, Math.round(DAYS)));
    const d = H0.d.slice(-n), a = H0.a20.slice(-n), dl = H0.daily.slice(-n), px = (H0.px || []).slice(-n);
    const W = 640, pl = 48, pr = 14, H1 = 220, H2 = 84, gap = 8, pt = 10, pb = 22, H = pt + H1 + gap + H2 + pb;
    const x = i => pl + i * (W - pl - pr) / Math.max(1, n - 1);
    const av = [...a, 100, o.band.p10, o.band.p90].filter(isNum), lo = Math.min(...av) * 0.97, hi = Math.max(...av) * 1.03;
    const y = v => pt + (hi - v) / (hi - lo) * H1;
    const pv = px.filter(isNum), plo = Math.min(...pv), phi = Math.max(...pv), y2 = v => pt + H1 + gap + (phi - v) / ((phi - plo) || 1) * H2;
    const hl = (v, c, dash, lab) => `<line x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}" stroke="${c}" ${dash ? 'stroke-dasharray="4 4"' : ''}/><text x="${W - pr - 2}" y="${y(v) - 3}" text-anchor="end" font-size="11.5" fill="${c}">${lab}</text>`;
    const poly = (arr, f, c, w) => `<polyline points="${arr.map((v, i) => isNum(v) ? `${x(i).toFixed(1)},${f(v).toFixed(1)}` : null).filter(Boolean).join(' ')}" fill="none" stroke="${c}" stroke-width="${w}"/>`;
    const yt = [lo, (lo + hi) / 2, hi].map(v => `<text x="${pl - 6}" y="${y(v) + 3}" text-anchor="end" font-size="11.5" fill="#64748b">${v.toFixed(0)}</text>`).join('');
    const step = n > 500 ? 'Y' : n > 130 ? 'Q' : 'M';
    const ticks = []; let lk = ''; d.forEach((dd, i) => { const m = +dd.slice(5, 7), k = step === 'Y' ? dd.slice(0, 4) : dd.slice(0, 7);
      if (k !== lk && (step !== 'Q' || m % 3 === 1)) ticks.push(`<text x="${x(i)}" y="${H - 6}" font-size="11.5" fill="#64748b">${step === 'Y' ? dd.slice(0, 4) : dd.slice(2, 7).replace('-', '.')}</text>`); lk = k; });
    const key = o._key;
    const hov = `<line id="adr-x-${key}" y1="${pt}" y2="${pt + H1 + gap + H2}" stroke="#94a3b8" stroke-dasharray="3 3" visibility="hidden"/><circle id="adr-d-${key}" r="3.5" fill="${color}" visibility="hidden"/><circle id="adr-p-${key}" r="3" fill="#e2e8f0" visibility="hidden"/><rect x="${pl}" y="${pt}" width="${W - pl - pr}" height="${H1 + gap + H2}" fill="transparent"/>`;
    CH[key] = { n, off: H0.d.length - n, d, a, dl, px, x, y, y2, W, pl, pr };
    return `<svg id="adr-svg-${key}" viewBox="0 0 ${W} ${H}" class="w-full cursor-crosshair" style="touch-action:pan-y">
      ${yt}${hl(100, '#94a3b8', 0, '100 (상승=하락)')}${hl(o.band.p90, '#fb7185', 1, `과열 ${o.band.p90} (상위 10%)`)}${hl(o.band.p10, '#a3e635', 1, `침체 ${o.band.p10} (하위 10%)`)}
      ${poly(a, y, color, 1.8)}
      ${pv.length ? `<line x1="${pl}" x2="${W - pr}" y1="${pt + H1 + gap / 2}" y2="${pt + H1 + gap / 2}" stroke="#1e293b"/>${poly(px, y2, '#e2e8f0', 1.2)}<text x="${pl + 4}" y="${pt + H1 + gap + 11}" font-size="11.5" fill="#94a3b8">지수 종가</text>` : ''}
      ${ticks.join('')}${hov}</svg>`;
  }

  const CH = {};
  // 크로스헤어 + 휠 줌(아래로 스크롤 = 기간 늘림, 위로 = 줄임 · 오른쪽 끝=최신 고정). 두 지수 차트 기간은 함께 움직임
  function wire(key) {
    const svg = $('adr-svg-' + key), tip = $('adr-tip-' + key), o = DATA.adr[key]; if (!svg) return;
    svg.onmousemove = e => { const c = CH[key], r = svg.getBoundingClientRect(), fx = (e.clientX - r.left) / r.width * c.W;
      const i = Math.max(0, Math.min(c.n - 1, Math.round((fx - c.pl) / (c.W - c.pl - c.pr) * (c.n - 1)))), X = c.x(i);
      const ln = $('adr-x-' + key); ln.setAttribute('x1', X); ln.setAttribute('x2', X); ln.setAttribute('visibility', 'visible');
      const dt = $('adr-d-' + key); if (isNum(c.a[i])) { dt.setAttribute('cx', X); dt.setAttribute('cy', c.y(c.a[i])); dt.setAttribute('visibility', 'visible'); } else dt.setAttribute('visibility', 'hidden');
      const pp = $('adr-p-' + key); if (isNum(c.px[i])) { pp.setAttribute('cx', X); pp.setAttribute('cy', c.y2(c.px[i])); pp.setAttribute('visibility', 'visible'); } else pp.setAttribute('visibility', 'hidden');
      const H0 = o.hist, j = c.off + i;
      tip.innerHTML = `${c.d[i]} · 20일 ADR <b class="text-white">${isNum(c.a[i]) ? c.a[i].toFixed(1) + '%' : '-'}</b> · 상승 <span class="text-lime-300">${H0.adv[j]}</span> / 하락 <span class="text-rose-300">${H0.dec[j]}</span> (일간 ${isNum(c.dl[i]) ? c.dl[i].toFixed(2) : '-'})${isNum(c.px[i]) ? ` · 지수 ${c.px[i].toLocaleString('en-US', { maximumFractionDigits: 2 })}` : ''}`;
      tip.classList.remove('hidden');
      tip.style.left = Math.min(r.width - tip.offsetWidth - 4, Math.max(0, X / c.W * r.width + 12)) + 'px'; };
    svg.onmouseleave = () => { tip.classList.add('hidden'); ['x', 'd', 'p'].forEach(t => $(`adr-${t}-${key}`)?.setAttribute('visibility', 'hidden')); };
    let raf = 0;
    svg.onwheel = e => { e.preventDefault();
      const maxN = Math.max(...Object.keys(NAMES).map(k => DATA.adr[k]?.hist?.d?.length || 0));
      DAYS = Math.max(20, Math.min(maxN, DAYS * Math.pow(1.0015, Math.max(-300, Math.min(300, e.deltaY)))));
      RANGE = '';
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; redrawCharts(); }); };
  }
  function redrawCharts() {
    const maxN = Math.max(2, ...Object.keys(NAMES).map(k => DATA.adr[k]?.hist?.d?.length || 0)); DAYS = Math.min(DAYS, maxN);
    for (const key of Object.keys(NAMES)) { const o = DATA.adr[key], box = $('adr-ch-' + key); if (!o || !box) continue;
      o._key = key; box.innerHTML = chart(o, NAMES[key][1]); wire(key); }
    const lab = $('adr-span'); if (lab) lab.textContent = `표시 기간 ${spanTxt(Math.round(DAYS))}`;
    document.querySelectorAll('[data-adr-r]').forEach(b => { const on = b.dataset.adrR === RANGE;
      b.className = `px-2.5 py-1 rounded-lg text-xs font-semibold ${on ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}`; });
  }

  function block(key) {
    const o = DATA.adr && DATA.adr[key]; const [nm, color] = NAMES[key];
    if (!o) return `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5 text-slate-400 text-sm">${nm}: 데이터가 아직 없습니다.</div>`;
    const N = o.now, [st, sc] = state(N.a20, o.band);
    const kpi = (l, v, sub, cls = 'text-white') => `<div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-[11px] text-slate-400">${l}</div><div class="font-mono text-2xl font-bold mt-0.5 ${cls}">${v}</div><div class="text-[11px] text-slate-500 mt-0.5">${sub}</div></div>`;
    return `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
      <div class="flex flex-wrap items-baseline justify-between gap-2"><div class="text-base font-bold text-white">${nm}</div><div class="text-[11px] text-slate-500">${esc(o.asOf)} 종가 기준 · 구성종목 ${o.used}/${o.members}개</div></div>
      <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-3 2xl:grid-cols-5 gap-2 mt-3">
        ${kpi('20일 ADR (현재)', N.a20.toFixed(1) + '%', `<span class="${sc} font-semibold">${st}</span> · ${o.band.years}년 중 ${N.a20Pct}% 위치`, sc)}
        ${kpi('오늘 상승 / 하락', `<span class="text-lime-300">${N.adv}</span><span class="text-slate-600 text-lg"> / </span><span class="text-rose-300">${N.dec}</span>`, `일간 ADR ${isNum(N.daily) ? N.daily.toFixed(2) : '-'}${N.unch ? ` · 보합 ${N.unch}` : ''}`)}
        ${['m3', 'm6', 'y1'].map((k, i) => kpi(`최근 ${['3개월', '6개월', '1년'][i]} 평균`, o.avg[k].a20.toFixed(1) + '%', `20일 ADR 평균 · 일간 ADR 평균 ${o.avg[k].daily.toFixed(2)}`)).join('')}
      </div>
      <div class="mt-3 relative"><div id="adr-ch-${key}"></div><div id="adr-tip-${key}" class="hidden absolute top-1 pointer-events-none bg-slate-950/95 border border-slate-700 rounded-lg px-2.5 py-1.5 text-[11px] text-slate-300 whitespace-nowrap z-10"></div></div>
      <div class="flex flex-wrap gap-4 text-[11px] text-slate-500"><span style="color:${color}">━ 20일 ADR(%)</span><span style="color:#fb7185">┅ 과열(최근 ${o.band.years}년 상위 10%)</span><span style="color:#a3e635">┅ 침체(하위 10%)</span><span style="color:#e2e8f0">━ 지수 종가</span><span>마우스를 올리면 날짜별 상승·하락 종목 수 · 차트 위에서 스크롤 ↓ 기간 늘리기 · ↑ 줄이기</span></div>
    </div>`;
  }

  window.adrRange = r => { RANGE = r; DAYS = (RANGES.find(x => x[0] === r) || [0, 252])[1]; redrawCharts(); };
  window.renderADR = function () {
    const root = $('adr-root'); if (!root) return;
    if (typeof DATA === 'undefined' || !DATA || !DATA.adr) { root.innerHTML = '<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5 text-slate-400">ADR 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.</div>'; return; }
    const btns = RANGES.map(([r]) => `<button data-adr-r="${r}" onclick="adrRange('${r}')" class="px-2.5 py-1 rounded-lg text-xs font-semibold ${r === RANGE ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${r}</button>`).join('');
    root.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        <div class="flex flex-wrap items-center justify-between gap-2"><div class="flex items-center gap-2"><h3 class="text-base font-bold text-white">ADR (상승·하락 비율)</h3>${typeof methBtn === 'function' ? methBtn('adr') : ''}</div><div class="flex items-center gap-2"><span id="adr-span" class="text-[11px] text-slate-500"></span><div class="flex gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1">${btns}</div></div></div>
        <div class="text-[12px] text-slate-400 mt-2"><b class="text-slate-200">20일 ADR</b> = 최근 20거래일 동안 오른 종목 수 합 ÷ 내린 종목 수 합 × 100. 100보다 크면 오른 종목이 더 많았다는 뜻입니다. 지수는 소수 대형주가 끌어올려도 오르지만 ADR은 <b>종목 전체의 체력(시장 폭)</b>을 보여줘서, 지수는 오르는데 ADR이 떨어지면 상승이 좁아지고 있다는 신호로 봅니다.</div></div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">${block('spx')}${block('ndx')}</div>
      <div class="text-[11px] text-slate-500">데이터: Yahoo Finance 종가 · 구성종목은 현재 명단(S&P 500: Wikipedia · Nasdaq-100: Nasdaq 공식 목록, 과거 편출입 미반영) · 과열/침체 기준은 이 화면 데이터 기간의 상·하위 10%로, 공식 기준이 아닙니다.</div>`;
    redrawCharts();
  };
})();
