// 00-8 VRP · 00-9 공매도 잔고 · 00-3-2 점프 모델 레짐 · 01-8 경기침체 확률 — 공용 시계열 차트(휠 줌·마우스 정보) 포함
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const isNum = v => typeof v === 'number' && isFinite(v);
  const D = () => (typeof DATA !== 'undefined' && DATA) || {};
  const sgn = (v, d = 1) => isNum(v) ? `${v > 0 ? '+' : ''}${v.toFixed(d)}` : '-';
  const fx = (v, d = 1) => isNum(v) ? v.toFixed(d) : '-';
  const pctCls = v => !isNum(v) ? 'text-slate-400' : v > 0 ? 'text-lime-300' : v < 0 ? 'text-rose-300' : 'text-slate-300';
  const meth = k => (typeof methBtn === 'function' ? methBtn(k) : '');
  const card = (title, sub, body, right = '') => `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5"><div class="flex flex-wrap items-center justify-between gap-2"><div><div class="text-sm font-bold text-white">${title}</div>${sub ? `<div class="text-[11px] text-slate-500 mt-0.5">${sub}</div>` : ''}</div>${right}</div><div class="mt-3 relative">${body}</div></div>`;
  const kpi = (l, v, sub, cls = 'text-white') => `<div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-[11px] text-slate-400">${l}</div><div class="font-mono text-2xl font-bold mt-0.5 ${cls}">${v}</div><div class="text-[11px] text-slate-500 mt-0.5">${sub || ''}</div></div>`;
  const head = (title, key, asOf, extra = '') => `<div class="flex flex-wrap items-center justify-between gap-2"><div class="flex items-center gap-2"><h3 class="text-base font-bold text-white">${title}</h3>${meth(key)}</div><span class="text-[11px] text-slate-500">${esc(asOf || '')}${extra}</span></div>`;
  const howto = items => `<details class="mt-3 text-[12px] text-slate-400"><summary class="cursor-pointer text-slate-300">이 화면 읽는 법</summary><div class="mt-2 space-y-1.5 leading-relaxed">${items.map(x => `<div>${x}</div>`).join('')}</div></details>`;
  const empty = (root, msg) => { const r = $(root); if (r) r.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5 text-slate-400 text-sm">${msg}</div>`; };

  // ---------------------------------------------------------------- 공용 시계열 차트
  // o = { id, d:[날짜], series:[{v, color, w, dash, label, fmt, axis:'L'|'R', area}], shade:[0/1…] (1=칠함), shadeColor, shadeLabel,
  //       hlines:[{y, label, color, dash}], H, yFmt, rFmt, n(처음 보일 개수), minN }
  const CH = {};
  function tsChart(o) {
    const st = CH[o.id] || (CH[o.id] = { n: o.n || o.d.length });
    const N = o.d.length, n = Math.max(o.minN || 10, Math.min(N, Math.round(st.n))), off = N - n;
    const W = o.W || 900, H = o.H || 240, pl = 56, pr = o.series.some(s => s.axis === 'R') ? 56 : 14, pt = 12, pb = 24;
    const sl = a => a.slice(off);
    const L = o.series.filter(s => s.axis !== 'R'), R = o.series.filter(s => s.axis === 'R');
    const rng = ss => { const v = ss.flatMap(s => sl(s.v)).concat((o.hlines || []).filter(h => (h.axis || 'L') === (ss === R ? 'R' : 'L')).map(h => h.y)).filter(isNum); if (!v.length) return [0, 1]; let lo = Math.min(...v), hi = Math.max(...v); if (lo === hi) { lo -= 1; hi += 1; } const pad = (hi - lo) * 0.06; return [lo - pad, hi + pad]; };
    let [l0, l1] = rng(L); const [r0, r1] = R.length ? rng(R) : [0, 1];
    if (isNum(o.yMin)) l0 = Math.max(l0, o.yMin);
    const x = i => pl + (n <= 1 ? 0 : i / (n - 1)) * (W - pl - pr);
    const yL = v => pt + (l1 - v) / (l1 - l0) * (H - pt - pb), yR = v => pt + (r1 - v) / (r1 - r0) * (H - pt - pb);
    let s = '';
    if (o.shade) { const sh = sl(o.shade); let i0 = null; for (let i = 0; i <= n; i++) { const on = i < n && sh[i] === 1; if (on && i0 === null) i0 = i; if (!on && i0 !== null) { s += `<rect x="${x(i0)}" y="${pt}" width="${Math.max(1, x(i - 1) - x(i0) + (W - pl - pr) / n)}" height="${H - pt - pb}" fill="${o.shadeColor || 'rgba(244,63,94,0.14)'}"/>`; i0 = null; } } }
    for (let k = 0; k <= 4; k++) { const v = l0 + (l1 - l0) * k / 4; s += `<line x1="${pl}" x2="${W - pr}" y1="${yL(v)}" y2="${yL(v)}" stroke="#1e293b"/><text x="${pl - 6}" y="${yL(v) + 3}" text-anchor="end" font-size="10" fill="#64748b">${(o.yFmt || (z => z.toFixed(1)))(v)}</text>`;
      if (R.length) { const w = r0 + (r1 - r0) * k / 4; s += `<text x="${W - pr + 6}" y="${yR(w) + 3}" font-size="10" fill="#64748b">${(o.rFmt || (z => z.toFixed(0)))(w)}</text>`; } }
    (o.hlines || []).forEach(h => { const yy = (h.axis === 'R' ? yR : yL)(h.y); if (yy < pt || yy > H - pb) return; s += `<line x1="${pl}" x2="${W - pr}" y1="${yy}" y2="${yy}" stroke="${h.color || '#94a3b8'}" stroke-width="1.2" ${h.dash === false ? '' : 'stroke-dasharray="6 4"'}/>${h.label ? `<text x="${W - pr - 4}" y="${yy - 4}" text-anchor="end" font-size="10" fill="${h.color || '#94a3b8'}">${h.label}</text>` : ''}`; });
    o.series.forEach(se => { const y = se.axis === 'R' ? yR : yL, v = sl(se.v); let seg = [], out = '';
      for (let i = 0; i <= n; i++) { if (i < n && isNum(v[i])) seg.push(`${x(i).toFixed(1)},${y(v[i]).toFixed(1)}`); else if (seg.length) { out += `<polyline points="${seg.join(' ')}" fill="none" stroke="${se.color}" stroke-width="${se.w || 1.8}" stroke-linejoin="round" ${se.dash ? `stroke-dasharray="${se.dash}"` : ''}/>`; seg = []; } }
      s += out; });
    const dd = sl(o.d), span = dd.length > 1 ? (new Date(dd[dd.length - 1]) - new Date(dd[0])) / 864e5 : 0, yearly = span > 1100;
    const keys = dd.map(d => yearly ? d.slice(0, 4) : d.slice(0, 7)), nk = new Set(keys).size, step = Math.max(1, Math.ceil(nk / 10));
    let lk = '', cnt = 0, lx = -1e9;
    keys.forEach((k, i) => { if (k !== lk) { if (cnt++ % step === 0 && x(i) - lx >= 44) { lx = x(i); s += `<text x="${x(i)}" y="${H - 6}" font-size="10" fill="#64748b">${yearly ? k : k.slice(2).replace('-', '.')}</text>`; } } lk = k; });
    st.view = { off, n, x, W, pl, pr, H, pt, pb };
    return `<div class="relative"><svg id="${o.id}" viewBox="0 0 ${W} ${H}" class="w-full cursor-crosshair" style="touch-action:pan-y">${s}<line id="${o.id}-x" y1="${pt}" y2="${H - pb}" stroke="#e2e8f0" stroke-dasharray="2 3" visibility="hidden"/></svg><div id="${o.id}-tip" class="hidden absolute top-1 pointer-events-none bg-slate-950/95 border border-slate-700 rounded-lg px-2.5 py-1.5 text-[11px] text-slate-300 whitespace-nowrap z-10"></div></div>`;
  }
  function tsWire(o, box) {
    const svg = $(o.id), tip = $(o.id + '-tip'), st = CH[o.id]; if (!svg) return;
    svg.onmousemove = e => { const v = st.view, r = svg.getBoundingClientRect(), fxp = (e.clientX - r.left) / r.width * v.W;
      const i = Math.max(0, Math.min(v.n - 1, Math.round((fxp - v.pl) / (v.W - v.pl - v.pr) * (v.n - 1)))), j = v.off + i, X = v.x(i);
      const ln = $(o.id + '-x'); ln.setAttribute('x1', X); ln.setAttribute('x2', X); ln.setAttribute('visibility', 'visible');
      tip.innerHTML = `<b class="text-white">${esc(o.d[j])}</b>` + o.series.map(se => ` · <span style="color:${se.color}">${se.label}</span> ${isNum(se.v[j]) ? (se.fmt || (z => z.toFixed(1)))(se.v[j]) : '-'}`).join('') + (o.shade && o.shadeLabel ? (o.shade[j] === 1 ? ` · <span class="text-rose-300">${o.shadeLabel}</span>` : '') : '') + (o.tipExtra ? o.tipExtra(j) : '');
      tip.classList.remove('hidden'); tip.style.left = Math.min(r.width - tip.offsetWidth - 4, Math.max(0, X / v.W * r.width + 12)) + 'px'; };
    svg.onmouseleave = () => { tip.classList.add('hidden'); $(o.id + '-x')?.setAttribute('visibility', 'hidden'); };
    let raf = 0;
    svg.onwheel = e => { e.preventDefault(); st.n = Math.max(o.minN || 10, Math.min(o.d.length, st.n * Math.pow(1.0015, Math.max(-300, Math.min(300, e.deltaY)))));
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; box.innerHTML = tsChart(o); tsWire(o, box); }); };
  }
  function mount(boxId, o) { const box = $(boxId); if (!box) return; box.innerHTML = tsChart(o); tsWire(o, box); }
  const wheelNote = '차트 위에서 스크롤 ↓ 기간 늘리기 · ↑ 줄이기';

  // ---------------------------------------------------------------- 00-8 분산 위험 프리미엄
  window.renderVRP = function () {
    const V = D().vrp; if (!V) return empty('vrp-root', 'VRP 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const B = V.buckets || [], cur = B.find(b => b.bin === V.bucket) || {}, top = B[B.length - 1] || {}, avg3 = B.length ? B.reduce((a, b) => a + (b.f3 || 0) * b.n, 0) / B.reduce((a, b) => a + b.n, 0) : null;
    const neg = V.vrp < 0;
    const read = neg
      ? `지금은 <b class="text-rose-300">실현 변동성이 VIX가 예상한 수준보다 큰 상태</b>(VRP ${fx(V.vrp)} · 1990년 이후 백분위 ${fx(V.pct, 0)}%)입니다. 급락 직후에 흔히 나타나는 모습으로, 옵션 시장이 아직 실제 흔들림만큼 공포를 가격에 넣지 않았다는 뜻입니다.`
      : `VRP ${fx(V.vrp)}로 1990년 이후 백분위 ${fx(V.pct, 0)}% 수준입니다. ${V.pct >= 80 ? '옵션 시장이 실제 흔들림보다 훨씬 큰 공포를 가격에 넣고 있어, 과거에는 이후 수익률이 높았던 구간입니다.' : V.pct <= 20 ? '공포에 대한 보상이 작은 구간입니다.' : '평균적인 수준입니다.'}`;
    const rows = B.map(b => `<tr class="border-t border-slate-800/70 ${b.bin === V.bucket ? 'bg-blue-900/30' : ''}"><td class="py-1.5 pr-2">${b.bin}분위${b.bin === V.bucket ? ' <span class="text-[10px] text-blue-300">← 지금</span>' : ''}</td><td class="px-2 text-right font-mono text-slate-400">${fx(b.lo, 0)} ~ ${fx(b.hi, 0)}</td><td class="px-2 text-right font-mono">${b.n}</td>${[1, 3, 6].map(h => `<td class="px-2 text-right font-mono ${pctCls(b['f' + h])}">${sgn(b['f' + h], 2)}%</td><td class="px-2 text-right font-mono text-slate-400">${fx(b['hit' + h], 0)}%</td>`).join('')}</tr>`).join('');
    const o = V.oos || {}, ps = V.post2009 || {};
    $('vrp-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Variance Risk Premium (분산 위험 프리미엄)', 'vrp', `${V.asOf} 종가 · ${V.since}~`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">${read}</div>
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-2 mt-3">
          ${kpi('VRP (VIX² − 실현분산)', fx(V.vrp), `백분위 ${fx(V.pct, 0)}% · 중앙값 ${fx(V.median, 0)}`, neg ? 'text-rose-300' : V.pct >= 80 ? 'text-lime-300' : 'text-white')}
          ${kpi('VIX²(내재분산)', fx(V.iv, 0), `VIX ${fx(V.vix, 2)}`)}
          ${kpi('실현분산(21일)', fx(V.rv, 0), `실현 변동성 ${fx(V.rvVol, 1)}%`)}
          ${kpi('변화', sgn(V.chg1w), `1주 · 1개월 ${sgn(V.chg1m)}`)}
          ${kpi('과거 같은 분위의 3개월 뒤', `${sgn(cur.f3, 1)}%`, `${V.bucket}분위 · 상승 확률 ${fx(cur.hit3, 0)}% (전체 평균 ${sgn(avg3, 1)}%)`, pctCls(cur.f3))}
        </div>
        ${howto(['<b class="text-slate-200">VRP</b> = 옵션 시장이 예상하는 앞으로 30일 분산(VIX²) − 최근 21거래일 실제 분산. 단위는 연율 %² (예: VIX 20 → 400).', '<b class="text-slate-200">+</b>: 투자자가 실제 흔들림보다 큰 공포를 보험료로 내는 상태 → 그 보험을 파는 쪽(주식 보유자)의 기대수익이 높음. Bollerslev·Tauchen·Zhou(2009)는 이 값이 높을수록 이후 2~4개월 수익률이 높았다고 보고했습니다.', '<b class="text-slate-200">−</b>: 급락으로 실제 변동성이 VIX보다 커진 상태. 보통 급락 직후 잠깐 나타납니다.', '원 논문은 5분 단위 고빈도 수익률로 실제 분산을 쟀습니다. 여기서는 일간 종가로 근사해 효과가 약하게 나올 수 있습니다.'])}
      </div>
      ${card('VRP 추이', `파란선 = VRP · 점선 = 전체 기간 중앙값 · ${wheelNote}`, '<div id="vrp-ch1"></div>')}
      ${card('내재 변동성(VIX) vs 실현 변동성', '둘 다 연율 % · 파란선이 위면 VRP +, 주황선이 위면 VRP −', '<div id="vrp-ch2"></div>')}
      ${card('VRP 5분위별 이후 S&P 500 총수익률 (월말 기준, 1990~)', '각 월말 VRP를 5구간으로 나눠 그 뒤 1·3·6개월 수익률 평균과 상승 확률', `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">구간</th><th class="text-right px-2">VRP 범위</th><th class="text-right px-2">개월</th><th class="text-right px-2">1개월</th><th class="text-right px-2">상승</th><th class="text-right px-2">3개월</th><th class="text-right px-2">상승</th><th class="text-right px-2">6개월</th><th class="text-right px-2">상승</th></tr></thead><tbody>${rows}</tbody></table></div>`)}
      ${card('이 데이터로 다시 검증한 결과', '원 논문 결과가 일간 데이터·최근 기간에도 유지되는지', `<div class="grid grid-cols-1 md:grid-cols-3 gap-3 text-[12px]">
          <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">상위 20% vs 하위 20% (2009년 이후)</div><div class="mt-1 font-mono text-lg ${isNum(ps.top) && ps.top > ps.bottom ? 'text-lime-300' : 'text-slate-300'}">${sgn(ps.top, 2)}% vs ${sgn(ps.bottom, 2)}%</div><div class="text-[11px] text-slate-500">3개월 뒤 평균 · 전체 ${sgn(ps.all, 2)}% · ${ps.n || '-'}개월</div></div>
          <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">선형 상관(전 기간, 월말)</div><div class="mt-1 font-mono text-lg">${fx(V.stats?.f3?.corr, 3)}</div><div class="text-[11px] text-slate-500">3개월 뒤 수익률과 · 설명력 ${fx(V.stats?.f3?.r2, 2)}%</div></div>
          <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">표본 외 예측(2000~, 직선 회귀)</div><div class="mt-1 font-mono text-lg ${(o.f3?.r2 || 0) > 0 ? 'text-lime-300' : 'text-rose-300'}">${sgn(o.f3?.r2, 1)}%</div><div class="text-[11px] text-slate-500">과거 평균 대비 오차 감소율(3개월) · 1개월 ${sgn(o.f1?.r2, 1)}%</div></div></div>
        <div class="text-[11px] text-slate-500 mt-2 leading-relaxed">해석: 상위 구간(공포 보상이 매우 큰 달) 뒤 수익률이 높았던 경향은 이 데이터에서도 보이지만, VRP를 그대로 넣은 <b>직선 회귀 예측은 과거 평균보다 못했습니다</b>(음수). 2008·2020년처럼 VRP가 극단적으로 음수가 되는 달이 직선을 크게 휘게 하기 때문입니다. 숫자 하나로 수익률을 맞히기보다 "지금이 어느 구간인가"를 보는 용도로 쓰세요.</div>`)}`;
    const H = V.hist;
    mount('vrp-ch1', { id: 'vrp1', d: H.d, n: Math.min(H.d.length, 760), series: [{ v: H.vrp, color: '#60a5fa', label: 'VRP', fmt: z => z.toFixed(0) }], hlines: [{ y: 0, color: '#475569', dash: false }, { y: V.median, label: `중앙값 ${fx(V.median, 0)}`, color: '#94a3b8' }], yFmt: z => z.toFixed(0), minN: 30 });
    mount('vrp-ch2', { id: 'vrp2', d: H.d, n: Math.min(H.d.length, 760), series: [{ v: H.iv.map(z => Math.sqrt(Math.max(z, 0))), color: '#60a5fa', label: 'VIX', fmt: z => z.toFixed(1) + '%' }, { v: H.rv.map(z => Math.sqrt(Math.max(z, 0))), color: '#fb923c', label: '실현', fmt: z => z.toFixed(1) + '%' }], yFmt: z => z.toFixed(0) + '%', minN: 30 });
  };

  // ---------------------------------------------------------------- 00-9 공매도 잔고
  window.renderShortInt = function () {
    const S = D().shortInt; if (!S) return empty('si-root', '공매도 잔고 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다(FINRA 첫 조회는 몇 분 걸립니다).');
    const f1 = S.fwd?.f1, f3 = S.fwd?.f3;
    const lvl = S.pct >= 80 ? '<b class="text-rose-300">이 기간 중 높은 편</b>' : S.pct <= 20 ? '<b class="text-lime-300">이 기간 중 낮은 편</b>' : '이 기간의 중간 수준';
    const tr = (r, i) => `<tr class="border-t border-slate-800/70"><td class="py-1 pr-2 text-slate-500">${i + 1}</td><td class="pr-2 font-mono text-white">${esc(r.t)}</td><td class="pr-2 text-slate-400 truncate max-w-[160px]">${esc(r.name)}</td><td class="px-2 text-right font-mono">${fx(r.sir, 2)}%</td><td class="px-2 text-right font-mono ${pctCls(isNum(r.chg) ? -r.chg : r.chg)}">${sgn(r.chg, 2)}%p</td><td class="px-2 text-right font-mono text-slate-400">${fx(r.dtc, 1)}</td></tr>`;
    const thead = `<thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">#</th><th class="text-left">티커</th><th class="text-left">이름</th><th class="text-right px-2">공매도/상장주식</th><th class="text-right px-2">직전 대비</th><th class="text-right px-2">커버 일수</th></tr></thead>`;
    $('si-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Short Interest (시장 전체 공매도 잔고)', 'shortint', `결산일 ${S.asOf} · FINRA · S&P 500 ${S.nStocks}종목`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">S&P 500 종목들의 평균 공매도 비율은 <b class="text-white">${fx(S.ew, 2)}%</b>로, 데이터가 있는 ${esc(S.since)} 이후 ${S.nDates}번의 결산일 중 ${lvl}입니다(백분위 ${fx(S.pct, 0)}% · z ${sgn(S.z, 2)}). 연구에서는 시장 전체 공매도 잔고가 높을수록 이후 시장 수익률이 낮았습니다.</div>
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-2 mt-3">
          ${kpi('평균 공매도 비율(동일가중)', `${fx(S.ew, 2)}%`, `직전 결산 대비 ${sgn(S.chgPrev, 3)}%p`, S.pct >= 80 ? 'text-rose-300' : S.pct <= 20 ? 'text-lime-300' : 'text-white')}
          ${kpi('시가총액 가중', `${fx(S.cw, 2)}%`, '대형주 비중 반영')}
          ${kpi('커버 일수(전체)', fx(S.dtc, 2), '합계 공매도 ÷ 합계 일평균 거래량')}
          ${kpi('1년 전 대비', `${sgn(S.chg1y, 3)}%p`, '동일가중 기준')}
          ${kpi('이 기간 내 위치', `${fx(S.pct, 0)}%`, `z점수 ${sgn(S.z, 2)} · ${S.nDates}회`)}
        </div>
        ${howto(['<b class="text-slate-200">공매도 비율</b> = 종목별 공매도 잔고 ÷ 상장주식 수. 화면 값은 S&P 500 종목들의 단순평균(동일가중)으로, Rapach·Ringgenberg·Zhou(2016)가 쓴 방식입니다.', '이 논문은 1973~2014년 데이터로 시장 전체 공매도 잔고를 "가장 강력한 시장 수익률 예측 변수 중 하나"로 보고했습니다(높을수록 이후 수익률 낮음).', 'FINRA는 매달 두 번(15일 무렵·말일 무렵) 결산일 기준 잔고를 약 8영업일 뒤 공개합니다. 그래서 화면 값은 늘 2~3주 전 기준입니다.', '여기서는 2021년 6월 이후 데이터만 무료로 받을 수 있어, 논문처럼 장기 추세를 제거하지 않고 이 기간 안에서의 상대적 위치만 보여줍니다.'])}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
      ${card('평균 공매도 비율 추이', `파란선 = 동일가중 · 주황선 = 시가총액 가중(오른쪽 축) · ${wheelNote}`, '<div id="si-ch1"></div>')}
      ${card('커버 일수(Days to Cover) 추이', '지금 공매도 물량을 평소 거래량으로 다 되사는 데 걸리는 날 수', '<div id="si-ch2"></div>')}
      </div>
      ${card('이 기간 데이터로 본 관계', '결산일 공개 무렵부터 측정한 S&P 500 수익률 · 표본이 짧아 참고용', `<div class="grid grid-cols-1 md:grid-cols-2 gap-3 text-[12px]">
          ${[['1개월 뒤', f1], ['3개월 뒤', f3]].map(([l, f]) => `<div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">${l} S&P 500 수익률</div>${f ? `<div class="mt-1 font-mono">공매도 높았던 때 <b class="${pctCls(f.high)}">${sgn(f.high, 2)}%</b> · 낮았던 때 <b class="${pctCls(f.low)}">${sgn(f.low, 2)}%</b></div><div class="text-[11px] text-slate-500 mt-0.5">상관 ${fx(f.corr, 3)} · ${f.n}회 (중앙값 기준으로 나눔)</div>` : '<div class="text-slate-500 mt-1">표본 부족</div>'}</div>`).join('')}</div>
        <div class="text-[11px] text-slate-500 mt-2">약 5년(결산일 ${S.nDates}회, 겹치는 구간 포함)이라 통계적으로 의미 있는 결론을 내기에는 짧습니다. 논문 결과(1973~2014)를 대신 검증하는 것이 아니라, 지금 수준을 최근 몇 년과 비교하는 용도입니다.</div>`)}
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('공매도 비율 상위 20 (S&P 500)', `결산일 ${esc(S.asOf)}`, `<div class="overflow-x-auto"><table class="w-full text-xs">${thead}<tbody>${(S.top || []).map(tr).join('')}</tbody></table></div>`)}
        ${card('직전 결산 대비 변화가 큰 종목', '공매도 비율 변화(%p) 절대값 기준', `<div class="overflow-x-auto"><table class="w-full text-xs">${thead}<tbody>${(S.movers || []).map(tr).join('')}</tbody></table></div>`)}
      </div>`;
    const H = S.hist;
    mount('si-ch1', { id: 'si1', d: H.d, series: [{ v: H.ew, color: '#60a5fa', label: '동일가중', fmt: z => z.toFixed(2) + '%' }, { v: H.cw, color: '#fb923c', label: '시총가중', axis: 'R', fmt: z => z.toFixed(2) + '%' }], yFmt: z => z.toFixed(2) + '%', rFmt: z => z.toFixed(2) + '%', minN: 8, W: 600, H: 280 });
    mount('si-ch2', { id: 'si2', d: H.d, series: [{ v: H.dtc, color: '#a78bfa', label: '커버 일수', fmt: z => z.toFixed(2) }], yFmt: z => z.toFixed(2), minN: 8, W: 600, H: 280 });
  };

  // ---------------------------------------------------------------- 00-10 수급 캘린더
  const bn = v => !isNum(v) ? '-' : `${v < 0 ? '주식 매도' : '주식 매수'} 약 $${Math.abs(v).toLocaleString()}bn`;
  const dLeft = (cal, d) => { const i = (cal || []).findIndex(c => c.d === d); return i < 0 ? null : i + 1; };
  function bars(id, labels, vals, o = {}) {
    const W = o.W || 600, H = o.H || 220, pl = 44, pr = 10, pt = 12, pb = 28, n = vals.length;
    const v = vals.filter(isNum); let lo = Math.min(0, ...v), hi = Math.max(0, ...v); if (lo === hi) hi = lo + 1; const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
    const bw = (W - pl - pr) / n, y = z => pt + (hi - z) / (hi - lo) * (H - pt - pb);
    let s = '';
    for (let k = 0; k <= 4; k++) { const z = lo + (hi - lo) * k / 4; s += `<line x1="${pl}" x2="${W - pr}" y1="${y(z)}" y2="${y(z)}" stroke="#1e293b"/><text x="${pl - 6}" y="${y(z) + 3}" text-anchor="end" font-size="10" fill="#64748b">${(o.fmt || (q => q.toFixed(1)))(z)}</text>`; }
    s += `<line x1="${pl}" x2="${W - pr}" y1="${y(0)}" y2="${y(0)}" stroke="#475569"/>`;
    vals.forEach((z, i) => { if (!isNum(z)) return; const x = pl + i * bw + bw * 0.15, c = (o.color ? o.color(z, i) : (z >= 0 ? '#84cc16' : '#f43f5e'));
      s += `<rect x="${x}" y="${Math.min(y(z), y(0))}" width="${bw * 0.7}" height="${Math.max(1, Math.abs(y(z) - y(0)))}" fill="${c}" rx="1.5"><title>${esc(labels[i])}: ${(o.tip || (q => q.toFixed(2)))(z, i)}</title></rect>`;
      if (o.every ? i % o.every === 0 : true) s += `<text x="${x + bw * 0.35}" y="${H - 8}" text-anchor="middle" font-size="10" fill="#64748b">${esc(o.lab ? o.lab(labels[i], i) : labels[i])}</text>`; });
    return `<svg id="${id}" viewBox="0 0 ${W} ${H}" class="w-full">${s}</svg>`;
  }
  window.renderFlowCal = function () {
    const F = D().flowCal; if (!F) return empty('flow-root', '수급 캘린더 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const R = F.rebal || {}, B = F.blackout || {}, cal = F.cal || [], st = R.stats || {}, T = F.tom || {}, FO = F.fomc || {};
    const nextTom = cal.find(c => c.tags.includes('월말')), nextT5 = cal.find(c => c.tags.includes('T-5'));
    const fdl = dLeft(cal, F.nextFomc);
    const read = [
      `<b class="text-white">리밸런싱</b>: 이번 달 주식 ${sgn(R.eqM, 1)}% · 채권 ${sgn(R.bdM, 1)}%로 60/40 포트폴리오의 주식 비중이 ${sgn(R.driftM, 2)}%p 벗어났습니다. 연기금·TDF가 월말에 되돌린다면 <b class="${pctCls(R.flowM)}">${bn(R.flowM)}</b>(가정 기반 추정)입니다. 분기 기준으로는 ${bn(R.flowQ)}.`,
      `<b class="text-white">자사주 블랙아웃</b>: 지금 S&P 500 기업의 약 <b class="text-white">${fx(B.now, 0)}%</b>가 매입 중단 기간으로 추정됩니다${isNum(B.peak) ? ` · 다음 정점 ${fx(B.peak, 0)}%(${esc(B.peakDate || '')})${B.release50 ? `, ${esc(B.release50)}쯤 50% 아래로 풀림` : ''}` : ''}.`,
      `<b class="text-white">달력</b>: ${nextT5 ? `월말 직전 5거래일 구간 시작 ${esc(nextT5.d)} · ` : ''}${nextTom ? `월말 ${esc(nextTom.d)}` : ''}${F.nextFomc ? ` · 다음 FOMC ${esc(F.nextFomc)}${fdl ? ` (${fdl}거래일 뒤)` : ''}` : ''}.`];
    // 달력 격자(월~금)
    const cells = []; let wk = [];
    cal.forEach((c, i) => { if (i === 0) for (let k = 0; k < c.dow; k++) wk.push(null); else if (c.dow <= cal[i - 1].dow) { while (wk.length < 5) wk.push(null); cells.push(wk); wk = []; for (let k = 0; k < c.dow; k++) wk.push(null); } wk.push(c); });
    if (wk.length) { while (wk.length < 5) wk.push(null); cells.push(wk); }
    const tagCls = t => t === 'FOMC' ? 'bg-violet-500/25 text-violet-200 border-violet-500/40' : t.startsWith('T-') ? 'bg-amber-500/15 text-amber-200 border-amber-500/30' : t === '월말' || t === '분기말' ? 'bg-rose-500/20 text-rose-200 border-rose-500/40' : 'bg-lime-500/15 text-lime-200 border-lime-500/30';
    const tagLab = t => t.startsWith('T-') ? `리밸 ${t}` : t.startsWith('월초') ? `월초 ${t.slice(2)}일` : t;
    const cell = c => !c ? '<div></div>' : `<div class="rounded-lg border border-slate-800 p-1.5 min-h-[64px]" style="background:rgba(244,63,94,${isNum(c.bo) ? (c.bo / 100 * 0.28).toFixed(3) : 0})"><div class="flex justify-between items-baseline"><span class="font-mono text-[11px] text-slate-200">${c.d.slice(5).replace('-', '/')}</span><span class="font-mono text-[10px] text-slate-400" title="블랙아웃 기업 비율(추정)">${isNum(c.bo) ? fx(c.bo, 0) + '%' : ''}</span></div><div class="flex flex-wrap gap-0.5 mt-1">${c.tags.map(t => `<span class="text-[9.5px] px-1 rounded border ${tagCls(t)}">${tagLab(t)}</span>`).join('')}</div></div>`;
    const grid = `<div class="grid grid-cols-5 gap-1.5 text-center text-[10px] text-slate-500 mb-1">${['월', '화', '수', '목', '금'].map(x => `<div>${x}</div>`).join('')}</div><div class="space-y-1.5">${cells.map(w => `<div class="grid grid-cols-5 gap-1.5">${w.map(cell).join('')}</div>`).join('')}</div>
      <div class="flex flex-wrap gap-2 mt-2 text-[10.5px] text-slate-400"><span><span class="px-1 rounded border ${tagCls('T-1')}">리밸 T-n</span> 월말 직전 5거래일</span><span><span class="px-1 rounded border ${tagCls('월말')}">월말</span>·<span class="px-1 rounded border ${tagCls('월초1')}">월초</span> 월말 효과 4일</span><span><span class="px-1 rounded border ${tagCls('FOMC')}">FOMC</span> 결정일</span><span>칸 색이 진할수록 자사주 매입 중단 기업이 많음(숫자 = 추정 비율)</span></div>`;
    const rbRow = (l, x) => x ? `<tr class="border-t border-slate-800/70"><td class="py-1.5 pr-2">${l}</td><td class="px-2 text-right font-mono">${x.n}</td><td class="px-2 text-right font-mono ${pctCls(x.lo)}">${sgn(x.lo, 2)}%</td><td class="px-2 text-right font-mono ${pctCls(x.mid)}">${sgn(x.mid, 2)}%</td><td class="px-2 text-right font-mono ${pctCls(x.hi)}">${sgn(x.hi, 2)}%</td><td class="px-2 text-right font-mono">${fx(x.corr, 2)}</td></tr>` : '';
    const sRow = (l, a, b) => `<tr class="border-t border-slate-800/70"><td class="py-1.5 pr-2">${l}</td><td class="px-2 text-right font-mono ${pctCls(a?.in)}">${sgn(a?.in, 3)}%</td><td class="px-2 text-right font-mono text-slate-400">${sgn(a?.out, 3)}%</td><td class="px-2 text-right font-mono ${pctCls(b?.in)}">${sgn(b?.in, 3)}%</td><td class="px-2 text-right font-mono text-slate-400">${sgn(b?.out, 3)}%</td></tr>`;
    const BR = B.rel || {};
    $('flow-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Flow Calendar (수급 캘린더)', 'flow', `${esc(F.asOf)} 종가 기준`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed space-y-1">${read.map(x => `<div>${x}</div>`).join('')}</div>
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-2 mt-3">
          ${kpi('월말 리밸런싱 추정', isNum(R.flowM) ? `${R.flowM < 0 ? '−' : '+'}$${Math.abs(R.flowM)}bn` : '-', `주식−채권 ${sgn(R.sigM, 1)}%p · 이번 달`, pctCls(R.flowM))}
          ${kpi('분기말 리밸런싱 추정', isNum(R.flowQ) ? `${R.flowQ < 0 ? '−' : '+'}$${Math.abs(R.flowQ)}bn` : '-', `주식−채권 ${sgn(R.sigQ, 1)}%p · 이번 분기`, pctCls(R.flowQ))}
          ${kpi('자사주 블랙아웃', `${fx(B.now, 0)}%`, `1주 전 대비 ${sgn(B.chg1w, 0)}%p · ${B.nCos || '-'}개 기업`, B.now >= 60 ? 'text-rose-300' : B.now <= 20 ? 'text-lime-300' : 'text-white')}
          ${kpi('다음 월말', nextTom ? nextTom.d.slice(5).replace('-', '/') : '-', nextTom ? `${dLeft(cal, nextTom.d)}거래일 뒤${nextTom.tags.includes('분기말') ? ' · 분기말' : ''}` : '')}
          ${kpi('다음 FOMC', F.nextFomc ? F.nextFomc.slice(5).replace('-', '/') : '-', fdl ? `${fdl}거래일 뒤` : '')}
        </div>
        ${howto(['<b class="text-slate-200">리밸런싱</b>: 주식이 채권보다 많이 오르면 60/40 같은 고정 비중 펀드는 월말·분기말에 주식을 팔아 비중을 되돌립니다. Harvey·Mazzoleni·Melone(2025)은 이 매매가 예측 가능해 시장 수익률을 움직인다고 보고했습니다. 금액은 60/40·20조 달러 가정에 따른 대략적인 값입니다.', '<b class="text-slate-200">자사주 블랙아웃</b>: 기업은 보통 실적 발표 약 5주 전부터 발표 이틀 뒤까지 자사주를 사지 않습니다. 이 기간에는 하락장의 큰 매수 주체 하나가 빠집니다.', '<b class="text-slate-200">월말 효과</b>: 월 마지막 거래일~다음 달 3거래일에 수익이 몰리는 현상(McConnell·Xu 2008). 월말 현금 수요로 직전에 팔고 월초에 다시 사는 흐름이 원인으로 제시됩니다(Etula 외 2020).', '<b class="text-slate-200">FOMC</b>: 1994~2011년에는 발표 직전 상승이 뚜렷했지만(Lucca·Moench 2015), 2015년 이후 사라졌다는 연구가 있습니다. 아래 검증 표도 같은 결과입니다.'])}
      </div>
      ${card('앞으로 6주 수급 달력', '미국 거래일 기준(NYSE 휴장일 제외)', grid)}
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('자사주 블랙아웃 비율 추이', `빨간선 = 실제 발표일 기준 · 점선 = 예정·추정 발표일 기준 앞으로 60거래일 · ${wheelNote}`, '<div id="flow-ch1"></div>')}
        ${card('월별 "주식 − 채권" 수익률 차이 (최근 48개월)', '막대 = 그 달 S&P 500 총수익 − 채권 종합지수 수익률(%p) · + 이면 월말 주식 매도 압력', bars('flow-bars', R.hist?.m || [], R.hist?.sig || [], { color: z => z >= 0 ? '#f43f5e' : '#84cc16', fmt: q => q.toFixed(0) + '%', tip: (z, i) => `${sgn(z, 2)}%p · 마지막 5일 수익 ${sgn(R.hist.last5[i], 2)}%`, every: 6, lab: l => l.slice(2).replace('-', '.') }))}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('리밸런싱 검증 — 월말 5거래일 전 신호와 마지막 5거래일 수익률', `${esc(st.since || '')}~ · 매달 T−5 시점의 "주식 − 채권" 월간 수익률 차이를 3등분`, `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">기간</th><th class="text-right px-2">개월</th><th class="text-right px-2">채권 우위</th><th class="text-right px-2">중간</th><th class="text-right px-2">주식 우위</th><th class="text-right px-2">상관</th></tr></thead><tbody>${rbRow('전체', st.all)}${rbRow('2010년 이후', st.since2010)}${rbRow('분기말 달만', st.qEnd)}</tbody></table></div>
          <div class="text-[11px] text-slate-500 mt-2 leading-relaxed">주식이 채권보다 많이 오른 달(주식 우위)은 월말 마지막 5거래일 수익률이 낮고, 채권이 앞선 달은 높았습니다. 리밸런싱 매매 방향과 일치하지만, 단기 반전 효과도 섞여 있을 수 있습니다.</div>`)}
        ${card('월말 효과·FOMC 검증 (S&P 500 하루 평균 수익률)', '해당 날 / 나머지 날', `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">구분</th><th class="text-right px-2" colspan="2">2015년 이전</th><th class="text-right px-2" colspan="2">2015·16년 이후</th></tr></thead><tbody>${sRow('월말·월초 4일', T.early, T.recent)}${sRow('FOMC 결정일', FO.early, FO.recent)}</tbody></table></div>
          <div class="mt-3 text-[11px] text-slate-400">월말 기준 날짜별 평균 수익률 (막대 = 1990~ · 2015~는 툴팁)</div>
          ${bars('flow-prof', (T.profile || []).map(p => p.k < 0 ? `T${p.k + 1 === 0 ? '' : p.k + 1}` : `+${p.k + 1}`), (T.profile || []).map(p => p.all), { H: 170, color: (z, i) => (T.profile[i].k === -1 || T.profile[i].k >= 0 && T.profile[i].k <= 2) ? '#60a5fa' : '#475569', fmt: q => q.toFixed(2), tip: (z, i) => `1990~ ${sgn(z, 3)}% · 2015~ ${sgn(T.profile[i].recent, 3)}%`, lab: l => l === 'T' ? '말일' : l })}
          <div class="text-[11px] text-slate-500 mt-1 leading-relaxed">파란 막대 = 월말 효과 구간(말일 + 월초 3일). 월말 효과는 최근에도 남아 있지만 약해졌고, FOMC 결정일 효과는 2016년 이후 거의 없습니다.</div>`)}
      </div>
      ${card('블랙아웃과 다음 주 시장', '주간 평균 블랙아웃 비율로 나눠 본 다음 주 S&P 500 · 2019년~', `<div class="grid grid-cols-1 md:grid-cols-2 gap-3 text-[12px]">
          <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">블랙아웃 60% 이상인 주 (${BR.nHi || '-'}주)</div><div class="mt-1 font-mono">다음 주 수익 <b class="${pctCls(BR.hiRet)}">${sgn(BR.hiRet, 2)}%</b> · 변동성 ${fx(BR.hiVol, 1)}%</div></div>
          <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">블랙아웃 30% 미만인 주 (${BR.nLo || '-'}주)</div><div class="mt-1 font-mono">다음 주 수익 <b class="${pctCls(BR.loRet)}">${sgn(BR.loRet, 2)}%</b> · 변동성 ${fx(BR.loVol, 1)}%</div></div></div>
        <div class="text-[11px] text-slate-500 mt-2">약 8년이라 표본이 짧습니다. ${isNum(BR.hiVol) && isNum(BR.loVol) ? (BR.hiVol > BR.loVol ? '블랙아웃이 많은 주의 다음 주 변동성이 더 높아, GS 데스크 설명(블랙아웃 기간 변동성·분산 확대)과 같은 방향입니다.' : '이 기간에는 블랙아웃이 많은 주의 다음 주 변동성이 오히려 낮아, GS 데스크 설명(블랙아웃 기간 변동성 확대)과 다르게 나왔습니다.') : ''} 실적 시즌 자체의 영향이 섞여 있어 블랙아웃만의 효과로 보기는 어렵습니다.</div>`)}`;
    const H = B.hist;
    if (H) { const nh = H.nHist, rv = H.v.map((z, i) => i < nh ? z : null), fv = H.v.map((z, i) => i >= nh - 1 ? z : null);
      mount('flow-ch1', { id: 'flow1', d: H.d, n: Math.min(H.d.length, 320), series: [{ v: rv, color: '#f43f5e', label: '블랙아웃', fmt: z => z.toFixed(0) + '%' }, { v: fv, color: '#fb923c', dash: '5 4', label: '예상', fmt: z => z.toFixed(0) + '%' }], hlines: [{ y: 50, color: '#94a3b8', label: '50%' }], yFmt: z => z.toFixed(0) + '%', minN: 40, W: 600, H: 260 }); }
  };

  // ---------------------------------------------------------------- 00-11 평균 상관관계
  window.renderAvgCorr = function () {
    const A = D().avgCorr; if (!A) return empty('corr-root', '평균 상관관계 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const S = A.sec || {}, K = A.stk || {}, T = A.test || {}, Q = T.quint || [], cur = Q[(S.bucket || 1) - 1] || {};
    const lvl = p => p >= 80 ? '<b class="text-rose-300">높은 편</b>' : p <= 20 ? '<b class="text-lime-300">낮은 편</b>' : '중간 수준';
    const read = `S&P 500 구성종목의 최근 63거래일 평균 상관관계는 <b class="text-white">${fx(K.now, 2)}</b>로 최근 5년 중 ${lvl(K.pct)}(백분위 ${fx(K.pct, 0)}%)입니다. 섹터 ETF 9개 기준으로는 ${fx(S.now, 2)}로 1999년 이후 백분위 ${fx(S.pct, 0)}%, 5분위 중 <b class="text-white">${S.bucket}분위</b>입니다. 과거 같은 분위였던 분기의 다음 분기 평균 초과수익은 <b class="${pctCls(cur.fx)}">${sgn(cur.fx, 2)}%</b>(상승 확률 ${fx(cur.hit, 0)}%)였습니다. ${S.pct <= 30 ? '상관이 낮다는 건 종목별 재료로 움직이는 장세라는 뜻으로, 분산 효과는 크지만 Pollet·Wilson(2010) 기준으로는 시장 전체 기대수익도 낮은 구간입니다.' : S.pct >= 70 ? '종목들이 한 방향으로 움직이는 위험 국면으로, 연구에 따르면 그만큼 이후 기대수익도 높았습니다.' : ''}`;
    const qrow = (q, i) => `<tr class="border-t border-slate-800/70 ${i + 1 === S.bucket ? 'bg-blue-900/30' : ''}"><td class="py-1.5 pr-2">${i + 1}분위${i + 1 === S.bucket ? ' <span class="text-[10px] text-blue-300">← 지금</span>' : ''}</td><td class="px-2 text-right font-mono text-slate-400">${fx(q.lo, 2)} ~ ${fx(q.hi, 2)}</td><td class="px-2 text-right font-mono">${q.n}</td><td class="px-2 text-right font-mono ${pctCls(q.fx)}">${sgn(q.fx, 2)}%</td><td class="px-2 text-right font-mono text-slate-400">${fx(q.hit, 0)}%</td></tr>`;
    $('corr-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Average Correlation (평균 상관관계·분산)', 'corr', `${esc(A.asOf)} 종가 · 63거래일`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">${read}</div>
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-2 mt-3">
          ${kpi('종목 평균 상관(63일)', fx(K.now, 2), `5년 백분위 ${fx(K.pct, 0)}% · 중앙값 ${fx(K.median, 2)}`, K.pct >= 80 ? 'text-rose-300' : K.pct <= 20 ? 'text-lime-300' : 'text-white')}
          ${kpi('종목 평균 상관(21일)', fx(K.ac21, 2), '최근 1개월 · 더 빠른 신호')}
          ${kpi('섹터 ETF 평균 상관', fx(S.now, 2), `1999~ 백분위 ${fx(S.pct, 0)}% · 1개월 ${sgn(S.chg1m, 2)}`)}
          ${kpi('종목 변동성(분산 평균)', `${fx(K.avgVol, 1)}%`, `동일가중 지수 ${fx(K.mktVol, 1)}% · 5년 백분위 ${fx(K.avgVolPct, 0)}%`)}
          ${kpi('같은 분위 다음 분기', `${sgn(cur.fx, 1)}%`, `${S.bucket}분위 · 상승 ${fx(cur.hit, 0)}% (S&P 500 초과수익)`, pctCls(cur.fx))}
        </div>
        ${howto(['<b class="text-slate-200">평균 상관관계</b>: 종목 쌍마다 최근 63거래일 일별 수익률의 상관계수를 구해 평균한 값. 1이면 모두 똑같이, 0이면 제각각 움직입니다.', '<b class="text-slate-200">왜 보나</b>: 지수 변동성 ≈ 평균 상관 × 평균 종목 변동성². 지수가 조용해도 종목은 크게 움직일 수 있고(상관 하락), 위기 때는 상관이 급등합니다. Pollet·Wilson(2010)은 평균 상관이 높을수록 다음 분기 시장 초과수익이 높았다고 보고했습니다(위험이 클 때 보상도 큼).', '<b class="text-slate-200">두 기준</b>: S&P 500 구성종목(최근 5년, 현재 종목만이라 생존 편향)과 섹터 ETF 9개(1999년~, 긴 검증용). 섹터끼리의 상관이 종목끼리보다 높게 나오므로 각자의 과거 대비 위치로 보세요.'])}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('S&P 500 구성종목 평균 상관 · 변동성 (최근 5년)', `파란선 = 평균 상관(왼쪽) · 주황 = 평균 종목 변동성 · 회색 = 동일가중 지수 변동성(오른쪽, %) · ${wheelNote}`, '<div id="corr-ch1"></div>')}
        ${card('섹터 ETF 9개 평균 상관 (1999~)', '63거래일 · 점선 = 전체 기간 중앙값', '<div id="corr-ch2"></div>')}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('평균 상관 5분위별 다음 분기 S&P 500 초과수익', `섹터 ETF 기준 · ${esc(T.since || '')}~ 분기 ${T.n || '-'}개(겹치지 않음) · 초과수익 = 총수익 − 3개월 국채`, `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">구간</th><th class="text-right px-2">평균 상관 범위</th><th class="text-right px-2">분기</th><th class="text-right px-2">다음 분기</th><th class="text-right px-2">상승</th></tr></thead><tbody>${Q.map(qrow).join('')}</tbody></table></div>`)}
        ${card('이 데이터로 다시 검증한 결과', 'Pollet·Wilson(2010) 결과가 1999년 이후 섹터 데이터에서도 유지되는지', `<div class="grid grid-cols-1 md:grid-cols-3 gap-3 text-[12px]">
            <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">상관(다음 분기 초과수익과)</div><div class="mt-1 font-mono text-lg ${T.corr > 0 ? 'text-lime-300' : 'text-slate-300'}">${fx(T.corr, 2)}</div><div class="text-[11px] text-slate-500">2010년 이후 ${fx(T.corrPost2010, 2)} · 논문 방향: +</div></div>
            <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">표본 외 R² (2008~)</div><div class="mt-1 font-mono text-lg ${(T.oos2008 || 0) > 0 ? 'text-lime-300' : 'text-rose-300'}">${sgn(T.oos2008, 1)}%</div><div class="text-[11px] text-slate-500">과거 평균 대비 오차 감소율</div></div>
            <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">표본 외 R² (2012~)</div><div class="mt-1 font-mono text-lg ${(T.oos2012 || 0) > 0 ? 'text-lime-300' : 'text-rose-300'}">${sgn(T.oos2012, 1)}%</div><div class="text-[11px] text-slate-500">금융위기 이후만</div></div></div>
          <div class="text-[11px] text-slate-500 mt-2 leading-relaxed">상관이 높았던 분기 뒤 수익률이 높았고, 그때까지 데이터로만 추정한 표본 외 예측도 과거 평균보다 나았습니다(R² 양수). 다만 분기 표본이 ${T.n || '-'}개뿐이라 불확실성이 크고, 상위 분위 결과는 2008·2020년 같은 급락 뒤 반등 분기의 영향을 크게 받습니다.</div>
          <div class="mt-2 text-[11px] text-slate-400">최근 분기: ${(T.recent || []).map(r => `${esc(r.q)} 상관 ${fx(r.ac, 2)} → 다음 분기 <span class="${pctCls(r.fx)}">${sgn(r.fx, 1)}%</span>`).join(' · ')}</div>`)}
      </div>`;
    const H1 = A.histStk; if (H1) mount('corr-ch1', { id: 'corr1', d: H1.d, series: [{ v: H1.ac, color: '#60a5fa', label: '평균 상관', fmt: z => z.toFixed(2) }, { v: H1.avgVol, color: '#fb923c', axis: 'R', label: '종목 변동성', fmt: z => z.toFixed(1) + '%' }, { v: H1.mktVol, color: '#94a3b8', axis: 'R', w: 1.3, label: '지수 변동성', fmt: z => z.toFixed(1) + '%' }], hlines: [{ y: K.median, color: '#60a5fa', label: `중앙값 ${fx(K.median, 2)}` }], yFmt: z => z.toFixed(2), rFmt: z => z.toFixed(0) + '%', minN: 40, W: 600, H: 280 });
    const H2 = A.histSec; if (H2) mount('corr-ch2', { id: 'corr2', d: H2.d, series: [{ v: H2.ac, color: '#a78bfa', label: '섹터 평균 상관', fmt: z => z.toFixed(2) }], hlines: [{ y: S.median, color: '#94a3b8', label: `중앙값 ${fx(S.median, 2)}` }], yFmt: z => z.toFixed(2), minN: 40, W: 600, H: 280 });
  };

  // ---------------------------------------------------------------- 00-12 이익 추정치 수정 비율
  window.renderEpsRev = function () {
    const E = D().epsRev; if (!E) return empty('eps-root', '이익 추정치 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const P = E.per || {}, y1 = P['+1y'] || {}, y0 = P['0y'] || {}, q0 = P['0q'] || {}, q1 = P['+1q'] || {};
    const tone = v => !isNum(v) ? '' : v >= 20 ? '<b class="text-lime-300">상향이 뚜렷하게 많음</b>' : v >= 5 ? '<b class="text-lime-300">상향 우위</b>' : v <= -20 ? '<b class="text-rose-300">하향이 뚜렷하게 많음</b>' : v <= -5 ? '<b class="text-rose-300">하향 우위</b>' : '상향·하향이 비슷함';
    const read = `최근 30일 동안 S&P 500 ${E.nFirms}개 기업의 <b class="text-white">내년 EPS</b> 추정치는 애널리스트 상향 ${y1.up30?.toLocaleString()}건 · 하향 ${y1.dn30?.toLocaleString()}건으로 수정 비율 <b class="${pctCls(y1.b30)}">${sgn(y1.b30, 1)}%</b>(${tone(y1.b30)})입니다. 시가총액 가중으로 본 내년 EPS 컨센서스는 30일 전보다 ${sgn(y1.cw30, 2)}%, 90일 전보다 ${sgn(y1.cw90, 2)}% 바뀌었습니다. 올해 EPS ${sgn(y0.b30, 1)}% · 이번 분기 ${sgn(q0.b30, 1)}% · 다음 분기 ${sgn(q1.b30, 1)}%.`;
    const pr = (p, e) => `<tr class="border-t border-slate-800/70"><td class="py-1.5 pr-2">${esc(e.label)} <span class="text-slate-500 font-mono text-[10px]">${p}</span></td><td class="px-2 text-right font-mono ${pctCls(e.b30)}">${sgn(e.b30, 1)}%</td><td class="px-2 text-right font-mono ${pctCls(e.b7)}">${sgn(e.b7, 1)}%</td><td class="px-2 text-right font-mono text-slate-400">${e.up30} / ${e.dn30}</td><td class="px-2 text-right font-mono text-slate-400">${e.firmsUp} / ${e.firmsDn}</td>${['7', '30', '60', '90'].map(k => `<td class="px-2 text-right font-mono ${pctCls(e['cw' + k])}">${sgn(e['cw' + k], 2)}%</td>`).join('')}</tr>`;
    const S = E.sec || [];
    const secBars = S.map(s => { const v = s.b30 || 0, w = Math.min(100, Math.abs(v)); return `<div class="flex items-center gap-2 text-[11.5px]"><div class="w-36 shrink-0 truncate text-slate-300" title="${esc(s.sec)}">${esc(s.sec)} <span class="text-slate-500">${s.n}</span></div><div class="flex-1 flex items-center"><div class="w-1/2 flex justify-end">${v < 0 ? `<div class="h-3 rounded-l bg-rose-500/70" style="width:${w}%"></div>` : ''}</div><div class="w-px h-4 bg-slate-600"></div><div class="w-1/2">${v > 0 ? `<div class="h-3 rounded-r bg-lime-500/70" style="width:${w}%"></div>` : ''}</div></div><div class="w-14 text-right font-mono ${pctCls(s.b30)}">${sgn(s.b30, 0)}%</div><div class="w-16 text-right font-mono text-slate-400" title="시총가중 내년 EPS 30일 변화">${sgn(s.cw30, 1)}%</div></div>`; }).join('');
    const tr = r => `<tr class="border-t border-slate-800/70"><td class="py-1 pr-2 font-mono text-white">${esc(r.t)}</td><td class="pr-2 text-slate-400 truncate max-w-[150px]">${esc(r.sec)}</td><td class="px-2 text-right font-mono ${pctCls(r.chg)}">${sgn(r.chg, 1)}%</td><td class="px-2 text-right font-mono text-slate-400">${r.up == null ? '-' : `${r.up} / ${r.dn}`}</td></tr>`;
    const MV = E.movers || { '1M': { up: E.topUp || [], dn: E.topDn || [] } };
    const MVL = { '1W': ['1W', '7일 전'], '1M': ['1M', '30일 전'], '3M': ['3M', '90일 전'], '6M': ['6M', '약 6개월 전'] };
    let mk = window._epsMv && MVL[window._epsMv] ? window._epsMv : '1M';
    const th = k => `<thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">티커</th><th class="text-left">섹터</th><th class="text-right px-2">${MVL[k][0]} 변화</th><th class="text-right px-2">${k === '1W' ? '7일 ' : k === '1M' ? '30일 ' : ''}상향/하향</th></tr></thead>`;
    const mvBody = (k, side) => { const m = MV[k];
      if (!m) return '<tr><td class="py-6 text-center text-slate-500" colspan="4">이 기간 자료가 아직 없습니다</td></tr>';
      if (m.pending) return `<tr><td class="py-6 text-center text-slate-500 leading-relaxed" colspan="4">6개월 변화는 무료로 받을 수 없어 ${esc(m.since || '')}부터 매일 쌓고 있습니다(현재 ${m.days ?? 0}일).<br>약 90일이 쌓이면 표시됩니다.</td></tr>`;
      const rows = m[side] || []; return rows.length ? rows.map(tr).join('') : '<tr><td class="py-6 text-center text-slate-500" colspan="4">해당 종목 없음</td></tr>'; };
    const mvSub = k => `${MVL[k][1]} 대비 컨센서스 변화${k === '6M' && MV['6M'] && MV['6M'].ref ? ` (기준일 ${esc(MV['6M'].ref)}, 회계연도가 바뀐 종목 제외)` : ''}`;
    const mvSel = `<select id="eps-mv-sel" class="bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 text-xs text-slate-200">${Object.keys(MVL).map(k => `<option value="${k}" ${k === mk ? 'selected' : ''}>${MVL[k][0]} 변화</option>`).join('')}</select>`;
    const path = ['+1y', '0y'].map(p => { const e = P[p] || {}; return { p, lab: e.label, v: [e.cw90, e.cw60, e.cw30, e.cw7] }; });
    const H = E.hist || [], hd = H.map(h => h.d);
    $('eps-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Earnings Revisions (이익 추정치 수정 비율)', 'epsrev', `${esc(E.asOf)} · Yahoo 컨센서스 · S&P 500 ${E.nFirms}/${E.of}개`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">${read}</div>
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-2 mt-3">
          ${kpi('내년 EPS 수정 비율(30일)', `${sgn(y1.b30, 1)}%`, `상향 ${y1.up30} · 하향 ${y1.dn30}`, pctCls(y1.b30))}
          ${kpi('내년 EPS 수정 비율(7일)', `${sgn(y1.b7, 1)}%`, `상향 ${y1.up7} · 하향 ${y1.dn7}`, pctCls(y1.b7))}
          ${kpi('내년 EPS 변화(30일)', `${sgn(y1.cw30, 2)}%`, `시총가중 · 중앙값 ${sgn(y1.md30, 2)}%`, pctCls(y1.cw30))}
          ${kpi('내년 EPS 변화(90일)', `${sgn(y1.cw90, 2)}%`, `시총가중 · 중앙값 ${sgn(y1.md90, 2)}%`, pctCls(y1.cw90))}
          ${kpi('올해 EPS 수정 비율(30일)', `${sgn(y0.b30, 1)}%`, `시총가중 30일 ${sgn(y0.cw30, 2)}%`, pctCls(y0.b30))}
        </div>
        ${howto(['<b class="text-slate-200">수정 비율</b> = (최근 30일 EPS 추정치를 올린 애널리스트 수 − 내린 수) ÷ (올린 수 + 내린 수). +면 상향이 많음. Citi Earnings Revision Index와 같은 방식이며 범위는 −100~+100%입니다.', '<b class="text-slate-200">EPS 변화</b>: 종목별 컨센서스 EPS가 7·30·60·90일 전보다 몇 % 바뀌었는지를 시가총액으로 가중 평균(±50% 밖은 자름).', '<b class="text-slate-200">근거</b>: Howe·Unlu·Yan(2009)은 시장 전체로 합친 애널리스트 의견 변화가 이후 시장 초과수익과 다음 분기 이익 성장을 예측했다고 보고했습니다. 다만 Kothari·Lewellen·Warner(2006)에 따르면 미국은 이익이 감소한 분기에 오히려 주가가 더 올랐습니다. 매수 신호보다 "이익 모멘텀이 어느 쪽인가"를 보는 용도입니다.', '회계연도는 기업마다 다릅니다(올해·내년 = 각 기업의 이번·다음 회계연도). 12월 결산 기업은 연말에 "올해" 추정치가 거의 확정치가 되므로 내년 값을 중심으로 보세요.'])}
      </div>
      ${card('기간별 수정 현황', '수정 비율은 애널리스트 건수 기준 · 상향/하향 기업 = 상향 건수가 더 많은 기업 수 / 하향이 더 많은 기업 수 · EPS 변화는 시총가중', `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">기간</th><th class="text-right px-2">수정 비율 30일</th><th class="text-right px-2">7일</th><th class="text-right px-2">상향/하향 건</th><th class="text-right px-2">상향/하향 기업</th><th class="text-right px-2">EPS 7일</th><th class="text-right px-2">30일</th><th class="text-right px-2">60일</th><th class="text-right px-2">90일</th></tr></thead><tbody>${['+1y', '0y', '+1q', '0q'].map(p => P[p] ? pr(p, P[p]) : '').join('')}</tbody></table></div>`)}
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('섹터별 내년 EPS 수정 비율 (30일)', '막대 = 수정 비율 · 오른쪽 숫자 = 시총가중 내년 EPS 30일 변화', `<div class="space-y-1.5">${secBars}</div>`)}
        ${card('EPS 컨센서스 변화 경로 (시총가중)', '각 시점 대비 지금까지 바뀐 비율 · 왼쪽부터 90·60·30·7일 전 대비', `<div class="grid grid-cols-2 gap-3">${path.map(o => `<div><div class="text-[11px] text-slate-400 mb-1">${esc(o.lab || '')} EPS</div>${bars('eps-path-' + o.p.replace('+', 'n'), ['90일 전 대비', '60일 전 대비', '30일 전 대비', '7일 전 대비'], o.v, { W: 300, H: 180, fmt: q => q.toFixed(1) + '%', tip: z => sgn(z, 2) + '%', lab: l => l.replace(' 전 대비', '') })}</div>`).join('')}</div>`)}
      </div>
      ${card('수정 비율 추이', H.length >= 5 ? `파란선 = 내년 EPS · 주황선 = 올해 EPS (30일 수정 비율) · ${wheelNote}` : `과거 수정 비율은 무료로 받을 수 없어 ${esc(H[0]?.d || E.asOf)}부터 매일 쌓고 있습니다(현재 ${H.length}일). 5일 이상 쌓이면 추이 차트가 나타납니다.`, H.length >= 5 ? '<div id="eps-ch1"></div>' : '')}
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('내년 EPS 상향폭 상위 (시총 상위 250개 중)', `<span class="eps-mv-sub">${mvSub(mk)}</span>`, `<div class="overflow-x-auto"><table class="w-full text-xs" id="eps-mv-up">${th(mk)}<tbody>${mvBody(mk, 'up')}</tbody></table></div>`, mvSel)}
        ${card('내년 EPS 하향폭 상위 (시총 상위 250개 중)', `<span class="eps-mv-sub">${mvSub(mk)}</span>`, `<div class="overflow-x-auto"><table class="w-full text-xs" id="eps-mv-dn">${th(mk)}<tbody>${mvBody(mk, 'dn')}</tbody></table></div>`)}
      </div>`;
    const sel = document.getElementById('eps-mv-sel');
    if (sel) sel.onchange = () => { const k = sel.value; window._epsMv = k;
      [['eps-mv-up', 'up'], ['eps-mv-dn', 'dn']].forEach(([id, side]) => { const t = document.getElementById(id); if (t) t.innerHTML = th(k) + `<tbody>${mvBody(k, side)}</tbody>`; });
      document.querySelectorAll('.eps-mv-sub').forEach(x => x.innerHTML = mvSub(k)); };
    if (H.length >= 5) mount('eps-ch1', { id: 'eps1', d: hd, series: [{ v: H.map(h => h['+1y']?.[0]), color: '#60a5fa', label: '내년', fmt: z => z.toFixed(1) + '%' }, { v: H.map(h => h['0y']?.[0]), color: '#fb923c', label: '올해', fmt: z => z.toFixed(1) + '%' }], hlines: [{ y: 0, color: '#475569', dash: false }], yFmt: z => z.toFixed(0) + '%', minN: 5 });
  };

  // ---------------------------------------------------------------- 00-13 신용 심리
  const qTable = (T, unit, cur) => `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">구간</th><th class="text-right px-2">범위</th><th class="text-right px-2">3개월 안 −10% 하락 확률</th><th class="text-right px-2">12개월 수익률</th></tr></thead><tbody>${(T.q || []).map((q, i) => `<tr class="border-t border-slate-800/70 ${i + 1 === T.bucket ? 'bg-blue-900/30' : ''}"><td class="py-1.5 pr-2">${i + 1}분위${i + 1 === T.bucket ? ' <span class="text-[10px] text-blue-300">← 지금</span>' : ''}</td><td class="px-2 text-right font-mono text-slate-400">${fx(q.lo, 2)} ~ ${fx(q.hi, 2)}${unit}</td><td class="px-2 text-right font-mono ${q.dd >= T.base * 1.5 ? 'text-rose-300' : ''}">${fx(q.dd, 1)}%</td><td class="px-2 text-right font-mono ${pctCls(q.f12)}">${sgn(q.f12, 1)}%</td></tr>`).join('')}</tbody></table></div><div class="text-[11px] text-slate-500 mt-1.5">${esc(T.from || '').slice(0, 4)}~ 월말 ${T.n}개 · 전체 평균 −10% 하락 확률 ${fx(T.base, 1)}% · AUC ${fx(T.auc, 2)} (0.5 = 무작위, 1 = 완벽)</div>`;
  window.renderCredit = function () {
    const C = D().credit; if (!C) return empty('credit-root', '신용 심리 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const E = C.ebp || {}, N = C.nfci || {}, O = C.oas || {}, T = C.tests || {}, rec = C.usrec || {};
    const read = [
      E.ebp != null ? `<b class="text-white">초과 채권 프리미엄(EBP)</b>은 ${esc(E.asOf)} 기준 <b class="${E.ebp > 0.5 ? 'text-rose-300' : E.ebp < -0.3 ? 'text-lime-300' : 'text-white'}">${sgn(E.ebp, 2)}%p</b>(1973년 이후 백분위 ${fx(E.pct, 0)}%)로 3개월 전보다 ${sgn(E.chg3m, 2)}%p ${E.chg3m > 0 ? '<b class="text-rose-300">올랐습니다</b>(신용시장 위험선호 약화)' : '내렸습니다(위험선호 개선)'}. 연준 모델의 12개월 안 경기침체 확률은 <b class="text-white">${fx(E.prob, 1)}%</b>(3개월 ${sgn(E.probChg3m, 1)}%p)입니다.` : '',
      N.now != null ? `<b class="text-white">시카고 연준 NFCI</b>는 ${sgn(N.now, 2)}(${esc(N.asOf)})로 ${N.now > 0 ? '평균보다 <b class="text-rose-300">긴축</b>' : '평균보다 완화'}된 금융여건입니다. 4주 변화 ${sgn(N.chg4w, 2)}.` : '',
      O.hy != null ? `<b class="text-white">하이일드 회사채 스프레드</b> ${fx(O.hy, 2)}%p · 투자등급 ${fx(O.ig, 2)}%p (최근 3년 범위 ${fx(O.hyMin, 2)}~${fx(O.hyMax, 2)}).` : ''].filter(Boolean);
    $('credit-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Credit Sentiment (신용 심리)', 'credit', `EBP ${esc(E.asOf || '-')} · NFCI ${esc(N.asOf || '-')} · OAS ${esc(O.asOf || '-')}`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed space-y-1">${read.map(x => `<div>${x}</div>`).join('')}</div>
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-2 mt-3">
          ${kpi('초과 채권 프리미엄(EBP)', `${sgn(E.ebp, 2)}`, `백분위 ${fx(E.pct, 0)}% · 1개월 ${sgn(E.chg1m, 2)}`, E.ebp > 0.5 ? 'text-rose-300' : 'text-white')}
          ${kpi('GZ 회사채 스프레드', `${fx(E.gz, 2)}%p`, `백분위 ${fx(E.gzPct, 0)}%`)}
          ${kpi('12개월 침체 확률(연준 EBP 모델)', `${fx(E.prob, 1)}%`, `3개월 ${sgn(E.probChg3m, 1)}%p · 과거 최고 ${fx(E.probMax, 0)}%`, E.prob >= 40 ? 'text-rose-300' : 'text-white')}
          ${kpi('NFCI (금융여건)', sgn(N.now, 2), `+ 긴축 / − 완화 · 백분위 ${fx(N.pct, 0)}%`, N.now > 0 ? 'text-rose-300' : 'text-white')}
          ${kpi('하이일드 OAS', `${fx(O.hy, 2)}%p`, `1개월 ${sgn(O.hyChg1m, 2)}%p · 투자등급 ${fx(O.ig, 2)}%p`)}
        </div>
        ${howto(['<b class="text-slate-200">EBP</b>: 회사채 스프레드 중 기업의 부도 가능성으로 설명되지 않는 부분. Gilchrist·Zakrajšek(2012)은 이것이 채권 투자자의 위험선호(위험을 떠안을 여력)를 보여주며, 1980년대 중반 이후 신용 스프레드의 경기 예측력은 대부분 EBP에서 나온다고 보고했습니다. 연준이 매달 갱신하고, 과거 값도 매달 조금씩 수정될 수 있습니다.', '<b class="text-slate-200">NFCI</b>: 시카고 연준이 105개 금융지표(위험·신용·레버리지)로 만든 주간 지수. 0이 평균, +면 평균보다 긴축.', '<b class="text-slate-200">하이일드 OAS</b>: 투기등급 회사채의 국채 대비 가산금리(ICE BofA, FRED). FRED는 라이선스 때문에 최근 3년만 제공합니다.', '아래 검증에서 이 지표들은 <b class="text-slate-200">수익률 크기</b>보다 <b class="text-slate-200">큰 하락 위험</b>을 구분하는 데 더 쓸모가 있었습니다.'])}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('EBP와 12개월 침체 확률 (1973~)', `파란선 = EBP(왼쪽, %p) · 주황선 = 침체 확률(오른쪽, %) · 회색 음영 = NBER 경기침체 · ${wheelNote}`, '<div id="cr-ch1"></div>')}
        ${card('시카고 연준 NFCI (주간, 1971~)', '보라선 = NFCI · 회색선 = 조정 NFCI(경기 영향 제거) · 0 = 평균', '<div id="cr-ch2"></div>')}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('EBP 5분위별 이후 S&P 500', '월말 EBP 기준 · 이후 3개월 안에 −10% 이상 하락한 비율과 12개월 수익률', qTable(T.ebp || {}, '%p'))}
        ${card('NFCI 5분위별 이후 S&P 500', '월말 NFCI 기준', qTable(T.nfci || {}, ''))}
      </div>
      ${card('하이일드·투자등급 회사채 스프레드 (최근 3년)', '빨간선 = 하이일드 OAS · 파란선 = 투자등급 OAS (%p)', '<div id="cr-ch3"></div>')}
      ${card('이 데이터로 다시 검증한 결과', '', `<div class="text-[12px] text-slate-300 leading-relaxed">EBP 최상위 분위(위험선호가 가장 약한 달) 뒤에는 3개월 안 −10% 이상 하락 확률이 ${fx(T.ebp?.q?.[4]?.dd, 0)}%로 평균(${fx(T.ebp?.base, 0)}%)의 약 ${isNum(T.ebp?.q?.[4]?.dd) && T.ebp?.base ? (T.ebp.q[4].dd / T.ebp.base).toFixed(1) : '-'}배였고, 12개월 수익률도 가장 낮았습니다(${sgn(T.ebp?.q?.[4]?.f12, 1)}%). 하지만 EBP 값을 그대로 넣은 수익률 회귀 예측은 과거 평균보다 나아지지 않았습니다(이전 검증: 표본 외 R² 음수). <b>수익률을 맞히는 지표가 아니라 큰 하락 위험이 커졌는지 보는 경고등</b>으로 쓰세요.</div>`)}`;
    const H = C.histEbp; if (H) mount('cr-ch1', { id: 'cr1', d: H.d, n: Math.min(H.d.length, 240), series: [{ v: H.ebp, color: '#60a5fa', label: 'EBP', fmt: z => z.toFixed(2) }, { v: H.prob, color: '#fb923c', axis: 'R', label: '침체 확률', fmt: z => z.toFixed(1) + '%' }], shade: H.d.map(d => rec[d] ? 1 : 0), shadeColor: 'rgba(148,163,184,0.18)', shadeLabel: '경기침체', hlines: [{ y: 0, color: '#475569', dash: false }], yFmt: z => z.toFixed(1), rFmt: z => z.toFixed(0) + '%', minN: 24, W: 600, H: 280 });
    const N2 = C.histNfci; if (N2) mount('cr-ch2', { id: 'cr2', d: N2.d, n: Math.min(N2.d.length, 520), series: [{ v: N2.v, color: '#a78bfa', label: 'NFCI', fmt: z => z.toFixed(2) }, ...(N2.anfci ? [{ v: N2.anfci, color: '#94a3b8', w: 1.2, label: '조정 NFCI', fmt: z => z.toFixed(2) }] : [])], shade: N2.d.map(d => rec[d.slice(0, 7)] ? 1 : 0), shadeColor: 'rgba(148,163,184,0.18)', shadeLabel: '경기침체', hlines: [{ y: 0, color: '#475569', dash: false }], yFmt: z => z.toFixed(1), minN: 26, W: 600, H: 280 });
    const O2 = C.histOas; if (O2) mount('cr-ch3', { id: 'cr3', d: O2.d, series: [{ v: O2.hy, color: '#f43f5e', label: '하이일드', fmt: z => z.toFixed(2) + '%p' }, ...(O2.ig ? [{ v: O2.ig, color: '#60a5fa', axis: 'R', label: '투자등급', fmt: z => z.toFixed(2) + '%p' }] : [])], yFmt: z => z.toFixed(1), rFmt: z => z.toFixed(2), minN: 40, H: 220 });
  };

  // ---------------------------------------------------------------- 00-14 밸류에이션·장기 기대수익
  function scatter(pts, nowX, b, o = {}) {
    const W = o.W || 600, H = o.H || 300, pl = 44, pr = 12, pt = 12, pb = 30;
    const xs = pts.map(p => p[0]).concat([nowX]), ys = pts.map(p => p[1]);
    const x0 = 0, x1 = Math.ceil(Math.max(...xs) / 5) * 5, y0 = Math.floor(Math.min(...ys) / 5) * 5, y1 = Math.ceil(Math.max(...ys) / 5) * 5;
    const X = v => pl + (v - x0) / (x1 - x0) * (W - pl - pr), Y = v => pt + (y1 - v) / (y1 - y0) * (H - pt - pb);
    let s = '';
    for (let v = y0; v <= y1; v += 5) s += `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="#1e293b"/><text x="${pl - 6}" y="${Y(v) + 3}" text-anchor="end" font-size="10" fill="#64748b">${v}%</text>`;
    for (let v = 0; v <= x1; v += 5) s += `<text x="${X(v)}" y="${H - 10}" text-anchor="middle" font-size="10" fill="#64748b">${v}</text>`;
    s += `<line x1="${pl}" x2="${W - pr}" y1="${Y(0)}" y2="${Y(0)}" stroke="#475569"/>`;
    pts.forEach(p => { s += `<circle cx="${X(p[0]).toFixed(1)}" cy="${Y(p[1]).toFixed(1)}" r="2.2" fill="${+p[2] >= 1990 ? '#60a5fa' : '#64748b'}" fill-opacity="0.55"><title>${p[2]} · CAPE ${p[0]} → 10년 실질 ${sgn(p[1], 1)}%/년</title></circle>`; });
    let ln = []; for (let c = 5; c <= x1; c += 0.5) { const v = (b[0] * Math.log(c) + b[1]) * 100; if (v >= y0 && v <= y1) ln.push(`${X(c).toFixed(1)},${Y(v).toFixed(1)}`); }
    s += `<polyline points="${ln.join(' ')}" fill="none" stroke="#fb923c" stroke-width="2"/>`;
    s += `<line x1="${X(nowX)}" x2="${X(nowX)}" y1="${pt}" y2="${H - pb}" stroke="#f43f5e" stroke-width="1.5" stroke-dasharray="5 4"/><text x="${X(nowX) - 4}" y="${pt + 10}" text-anchor="end" font-size="10.5" fill="#f43f5e">지금 ${nowX}</text>`;
    s += `<text x="${W - pr}" y="${H - 1}" text-anchor="end" font-size="10" fill="#64748b">CAPE →</text>`;
    return `<svg viewBox="0 0 ${W} ${H}" class="w-full">${s}</svg>`;
  }
  window.renderValuation = function () {
    const V = D().valuation; if (!V) return empty('val-root', '밸류에이션 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const C = V.cape || {}, M = V.model || {}, Y = V.ecy || {}, P = V.pe || {}, Q = V.quint || [];
    const read = `Shiller CAPE는 <b class="text-white">${fx(C.now, 1)}배</b>(${esc(V.asOf)})로 ${esc(C.since)}년 이후 백분위 <b class="text-rose-300">${fx(C.pct, 0)}%</b>(1990년 이후 ${fx(C.pct1990, 0)}%)입니다. 과거 관계(로그 CAPE → 이후 10년 실질 총수익)로 보면 향후 10년 S&P 500 실질수익률은 연 <b class="${pctCls(M.implied)}">${sgn(M.implied, 1)}%</b>(±1표준편차 ${sgn(M.lo, 1)}% ~ ${sgn(M.hi, 1)}%) 정도가 예상됩니다. ${M.nearN ? `CAPE가 지금과 비슷했던(±10%) ${M.nearN}개월의 실제 10년 실질수익은 연 ${sgn(M.nearMin, 1)}% ~ ${sgn(M.nearMax, 1)}%(평균 ${sgn(M.nearMean, 1)}%)였습니다.` : 'CAPE가 지금 수준이었던 달 중 10년 결과가 확정된 경우는 없습니다(과거 최고 구간).'}`;
    const qrow = (q, i) => { const on = C.now >= q.lo && C.now <= q.hi || (i === 4 && C.now > q.hi); return `<tr class="border-t border-slate-800/70 ${on ? 'bg-blue-900/30' : ''}"><td class="py-1.5 pr-2">${i + 1}분위${on ? ' <span class="text-[10px] text-blue-300">← 지금</span>' : ''}</td><td class="px-2 text-right font-mono text-slate-400">${fx(q.lo, 1)} ~ ${fx(q.hi, 1)}</td><td class="px-2 text-right font-mono ${pctCls(q.f10)}">${sgn(q.f10, 1)}%</td><td class="px-2 text-right font-mono text-slate-400">${sgn(q.min, 1)}% ~ ${sgn(q.max, 1)}%</td></tr>`; };
    $('val-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Valuation & Long-run Return (밸류에이션·장기 기대수익)', 'valuation', `CAPE ${esc(V.asOf)} · 이익 ${esc(V.eAsOf)}까지 · Shiller 데이터`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">${read}</div>
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-2 mt-3">
          ${kpi('Shiller CAPE', `${fx(C.now, 1)}배`, `백분위 ${fx(C.pct, 0)}% · 중앙값 ${fx(C.median, 1)} · 최고 ${fx(C.max, 1)}(${esc(C.maxDate)})`, C.pct >= 90 ? 'text-rose-300' : 'text-white')}
          ${kpi('향후 10년 실질수익(CAPE 모델)', `${sgn(M.implied, 1)}%`, `연율 · 범위 ${sgn(M.lo, 1)} ~ ${sgn(M.hi, 1)}%`, pctCls(M.implied))}
          ${kpi('초과 CAPE 수익률', `${sgn(Y.now, 2)}%`, `1/CAPE − 실질 10년 금리 · 백분위 ${fx(Y.pct, 0)}%`, Y.pct <= 10 ? 'text-rose-300' : 'text-white')}
          ${kpi('S&P 500 선행 P/E', P.fwd ? `${fx(P.fwd, 1)}배` : '-', P.fwd ? `후행 ${fx(P.ttm, 1)}배 · ${P.nFwd}/${P.of}종목 합산` : '')}
          ${kpi('주식 위험 프리미엄(선행)', P.erp != null ? `${sgn(P.erp, 2)}%p` : '-', P.erp != null ? `이익수익률 ${fx(P.ey, 2)}% − 10년 TIPS ${fx(P.tips, 2)}%` : '')}
        </div>
        ${howto(['<b class="text-slate-200">CAPE</b>: 주가 ÷ 최근 10년 평균 실질이익. 경기에 따라 크게 출렁이는 1년 이익 대신 10년 평균을 써서 밸류에이션을 봅니다(Campbell·Shiller).', '<b class="text-slate-200">기대수익 모델</b>: 1881년 이후 매달의 로그 CAPE와 그 뒤 10년 실질 총수익(배당 재투자)의 직선 관계. 표본 외 검증(1931~, 그때까지 결과가 확정된 데이터로만 추정)에서도 과거 평균보다 오차가 ' + fx(M.oos, 0) + '% 작았습니다.', '<b class="text-slate-200">주의</b>: 밸류에이션은 1년 이하 단기 예측력이 약합니다(Goyal·Welch 2008). 비싼 시장이 몇 년 더 비싸질 수 있습니다. "향후 10년 기대수익 범위"로만 보세요.', '<b class="text-slate-200">선행 P/E·위험 프리미엄</b>: 이 사이트 유니버스의 S&P 500 종목 시가총액 합 ÷ 선행 이익 합(적자 기업 제외). 과거 이력은 없습니다.'])}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('Shiller CAPE (1881~)', `파란선 = CAPE · 회색선 = 초과 CAPE 수익률(오른쪽, %) · ${wheelNote}`, '<div id="val-ch1"></div>')}
        ${card('CAPE와 이후 10년 실질수익률', `점 = 매 분기 (파랑 = 1990년 이후) · 주황선 = 회귀선 · 설명력 ${fx(M.r2, 0)}% · 마지막 결과 ${esc(M.lastOutcome)}`, scatter(V.scatter || [], C.now, M.b || [0, 0]))}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${card('CAPE 5분위별 이후 10년 실질수익률 (연율)', `${esc(C.since)}~ 결과가 확정된 ${M.n || '-'}개월`, `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">구간</th><th class="text-right px-2">CAPE 범위</th><th class="text-right px-2">평균</th><th class="text-right px-2">최저 ~ 최고</th></tr></thead><tbody>${Q.map(qrow).join('')}</tbody></table></div>`)}
        ${card('이 데이터로 다시 검증한 결과', '', `<div class="grid grid-cols-1 md:grid-cols-3 gap-3 text-[12px]">
            <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">설명력(표본 내)</div><div class="mt-1 font-mono text-lg">${fx(M.r2, 0)}%</div><div class="text-[11px] text-slate-500">10년 실질수익 변동 중</div></div>
            <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">표본 외 R² (1931~)</div><div class="mt-1 font-mono text-lg ${M.oos > 0 ? 'text-lime-300' : 'text-rose-300'}">${sgn(M.oos, 1)}%</div><div class="text-[11px] text-slate-500">과거 평균 대비 오차 감소</div></div>
            <div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-slate-400 text-[11px]">예측 오차(1표준편차)</div><div class="mt-1 font-mono text-lg">±${fx(M.sd, 1)}%p</div><div class="text-[11px] text-slate-500">연율 기준</div></div></div>
          <div class="text-[11px] text-slate-500 mt-2 leading-relaxed">10년이라는 긴 기간에서는 CAPE가 표본 외에서도 쓸모가 있었습니다. 다만 1990년 이후 CAPE가 구조적으로 높아져(회계 기준 변화·이익률 상승 등), 같은 CAPE에서도 실제 수익이 회귀선보다 높게 나온 경우가 많았습니다(파란 점). 지금 CAPE는 과거 데이터 대부분보다 높아 회귀선 끝부분의 불확실성이 큽니다.</div>`)}
      </div>`;
    const H = V.hist; if (H) mount('val-ch1', { id: 'val1', d: H.d, series: [{ v: H.cape, color: '#60a5fa', label: 'CAPE', fmt: z => z.toFixed(1) }, { v: H.ecy, color: '#94a3b8', axis: 'R', w: 1.2, label: '초과 CAPE 수익률', fmt: z => z.toFixed(2) + '%' }], hlines: [{ y: C.median, color: '#94a3b8', label: `중앙값 ${fx(C.median, 1)}` }], yFmt: z => z.toFixed(0), rFmt: z => z.toFixed(0) + '%', minN: 60, W: 600, H: 300 });
  };

  // ---------------------------------------------------------------- 01-9 연준 위원 스탠스
  const fsTone = v => !isNum(v) ? ['발언 부족', 'text-slate-500'] : v >= 0.75 ? ['매파', 'text-rose-300'] : v >= 0.25 ? ['약한 매파', 'text-rose-200'] : v <= -0.75 ? ['비둘기파', 'text-sky-300'] : v <= -0.25 ? ['약한 비둘기파', 'text-sky-200'] : ['중립', 'text-slate-300'];
  const fsIni = n => { const p = n.replace(/\./g, '').split(' ').filter(Boolean); return (p[0][0] + p[p.length - 1][0]).toUpperCase(); };
  const fsCol = c => c.board ? '#3b82f6' : '#14b8a6';
  let fsSort = 'role', fsOpen = new Set();
  window.fsSet = function (k) { fsSort = k; renderFedSpeak(); };
  window.fsToggle = function (n) { fsOpen.has(n) ? fsOpen.delete(n) : fsOpen.add(n); renderFedSpeak(); };
  window.renderFedSpeak = function () {
    const F = D().fedSpeak; if (!F) return empty('fs-root', '연준 위원 스탠스 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const S = F.sum || {}, C = F.cards || [], I = F.index || {}, N = F.counts || {}, G = F.gem || {};
    const rank = c => (c.title === '의장' ? 0 : c.title.startsWith('부의장') ? 1 : c.voter ? (c.board ? 2 : 3) : 4);
    const cards = [...C].sort((a, b) => fsSort === 'hawk' ? (b.now ?? -9) - (a.now ?? -9) : fsSort === 'chg' ? (b.chg30 ?? -9) - (a.chg30 ?? -9) : rank(a) - rank(b) || (b.now ?? -9) - (a.now ?? -9));
    const idxTone = v => !isNum(v) ? '' : v >= 25 ? '매파 쪽' : v <= -25 ? '비둘기 쪽' : '중립 부근';
    // 스펙트럼: −2~+2, 같은 위치는 위아래로 쌓음
    // 한 줄 2칸 배치에 맞춘 크기(가로 600) — 점이 겹치면 위로 쌓음
    const W = 600, H = 250, pl = 22, pr = 22, BY = 195, X = v => pl + (Math.max(-2, Math.min(2, v)) + 2) / 4 * (W - pl - pr);
    const placed = []; let dots = '', ghosts = '';
    [...C].filter(c => isNum(c.now)).sort((a, b) => a.now - b.now).forEach(c => {
      const x = X(c.now); let lvl = 0; while (placed.some(p => p.l === lvl && Math.abs(p.x - x) < 27)) lvl++; placed.push({ x, l: lvl });
      const y = BY - 40 - lvl * 27, col = fsCol(c);
      if (isNum(c.prior)) ghosts += `<line x1="${X(c.prior)}" y1="${y}" x2="${x}" y2="${y}" stroke="${col}" stroke-opacity="0.35" stroke-width="2" stroke-dasharray="3 3"/><circle cx="${X(c.prior)}" cy="${y}" r="5" fill="${col}" fill-opacity="0.3"/>`;
      const [tl] = fsTone(c.now);
      const tip = `<div class="font-bold text-white text-[12.5px]">${esc(c.name)}</div><div class="text-slate-400">${esc(c.title)}${c.bank ? ' · ' + esc(c.bank) : ''}${c.voter ? ` · <span class="text-slate-200">${esc((F.asOf || '').slice(0, 4))} 투표권</span>` : ''}</div>`
        + `<div class="mt-1">최근 점수 <b class="font-mono" style="color:${col}">${sgn(c.now, 2)}</b> (${esc(tl)})</div>`
        + (isNum(c.prior) ? `<div>기존 성향 <span class="font-mono">${sgn(c.prior, 2)}</span> (지난 1년 평균)</div>` : '')
        + (isNum(c.chg30) ? `<div>30일 변화 <span class="font-mono">${sgn(c.chg30, 2)}</span></div>` : '')
        + (c.n ? `<div class="text-slate-500">최근 60일 발언 ${c.n}건</div>` : '');
      dots += `<g class="fs-dot" style="cursor:pointer" data-tip="${esc(tip)}"><circle cx="${x}" cy="${y}" r="12.5" fill="${col}" ${c.voter ? 'stroke="#e2e8f0" stroke-width="2.2"' : ''}/><text x="${x}" y="${y + 3.6}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff" pointer-events="none">${fsIni(c.name)}</text></g>`;
    });
    const spec = `<svg id="fs-spec" viewBox="0 0 ${W} ${H}" class="w-full"><defs><linearGradient id="fsg" x1="0" x2="1"><stop offset="0" stop-color="#38bdf8"/><stop offset="0.5" stop-color="#64748b"/><stop offset="1" stop-color="#f43f5e"/></linearGradient></defs>
      <rect x="${pl}" y="${BY}" width="${W - pl - pr}" height="6" rx="3" fill="url(#fsg)"/>${[-2, -1, 0, 1, 2].map(v => `<line x1="${X(v)}" x2="${X(v)}" y1="${BY - 6}" y2="${BY + 12}" stroke="#475569"/><text x="${X(v)}" y="${BY + 28}" text-anchor="middle" font-size="12" fill="#94a3b8">${v > 0 ? '+' + v : v}</text>`).join('')}
      <text x="${pl}" y="${BY + 48}" font-size="11.5" fill="#38bdf8">◀ 비둘기 (인하 선호)</text><text x="${W - pr}" y="${BY + 48}" text-anchor="end" font-size="11.5" fill="#f43f5e">매 (인상·긴축 선호) ▶</text>${ghosts}${dots}</svg>`;
    const chip = v => `<span class="inline-block min-w-[34px] text-center px-1 rounded text-[10.5px] font-mono font-bold ${v >= 0.5 ? 'bg-rose-500/20 text-rose-200' : v <= -0.5 ? 'bg-sky-500/20 text-sky-200' : 'bg-slate-700/40 text-slate-300'}">${sgn(v, 1)}</span>`;
    const mcard = c => { const [tl, tc] = fsTone(c.now), [pl_, pc] = fsTone(c.prior), open = fsOpen.has(c.name), rec = (c.recent || []).slice(0, open ? 8 : 3);
      return `<div class="bg-slate-900/40 border border-slate-800 rounded-xl p-3">
        <div class="flex items-center gap-2.5"><div class="w-10 h-10 shrink-0 rounded-full flex items-center justify-center text-[12px] font-bold text-white" style="background:${fsCol(c)};${c.voter ? 'box-shadow:0 0 0 2px #e2e8f0' : ''}" title="${esc(c.name)}">${fsIni(c.name)}</div>
          <div class="flex-1 min-w-0"><div class="text-[13px] font-bold text-white truncate">${esc(c.name)}${c.voter ? ' <span class="text-[10px] px-1.5 py-px rounded bg-slate-700/60 text-slate-200 align-middle">' + esc((F.asOf || '').slice(0, 4)) + ' 투표</span>' : ''}</div><div class="text-[11px] text-slate-400">${esc(c.title)}${c.bank ? ' · ' + esc(c.bank) + ' 연은' : ' · 연준 이사회'}${c.nameSrc ? ' · 이름: ' + esc(c.nameSrc) : ''}</div></div>
          <div class="text-right"><div class="font-mono text-lg font-bold ${tc}">${isNum(c.now) ? sgn(c.now, 2) : '-'}</div><div class="text-[10.5px] ${tc}">최근 ${tl}</div></div></div>
        <div class="text-[11.5px] text-slate-400 mt-2 leading-relaxed">기존 성향: <b class="${pc}">${pl_}</b>${isNum(c.prior) ? ` (지난 1년 평균 ${sgn(c.prior, 2)}, ${c.priorN}일)` : ''}${isNum(c.chg30) ? ` · 30일 변화 <span class="${c.chg30 >= 0.3 ? 'text-rose-300' : c.chg30 <= -0.3 ? 'text-sky-300' : 'text-slate-300'}">${sgn(c.chg30, 2)}${c.chg30 >= 0.3 ? ' 매파 쪽' : c.chg30 <= -0.3 ? ' 비둘기 쪽' : ''}</span>` : ''} · 최근 60일 발언 ${c.n}일</div>
        ${(c.dissents || []).length ? `<div class="text-[11px] mt-1 text-amber-200">FOMC 반대표: ${c.dissents.map(d => `${esc(d.d)} ${esc(d.dir)}`).join(' · ')}</div>` : ''}
        <div class="mt-2 space-y-1.5">${rec.map(r => `<div class="text-[11.5px] leading-snug flex gap-1.5"><span class="shrink-0 font-mono text-[10.5px] text-slate-500 w-[64px]">${esc(r.d.slice(2))}</span>${chip(r.s)}<div class="min-w-0"><a href="${esc(r.u || '#')}" target="_blank" rel="noopener" class="text-slate-200 hover:text-blue-300">${esc(r.q ? '“' + r.q + '”' : r.t)}</a><div class="text-[10.5px] text-slate-500">${r.k === 's' ? '연설 전문' + ((r.n || 1) > 1 ? ` · 같은 내용 보도 ${r.n - 1}건 연결` : '') : esc(r.src || '뉴스') + ((r.n || 1) > 1 ? ` 외 ${r.n - 1}건(같은 발언 묶음: ${esc((r.srcs || []).slice(1, 4).join(', '))})` : '')}${r.fix ? ' · 발행일 확인됨' : ''}${r.k === 'h' && r.pub && r.pub !== r.d ? ` · 늦은 보도 ${esc(r.pub.slice(5))}까지` : ''}${r.why ? ' · ' + esc(r.why) : ''}</div></div></div>`).join('') || '<div class="text-[11px] text-slate-500">최근 통화정책 관련 발언이 없습니다.</div>'}</div>
        ${(c.recent || []).length > 3 ? `<button onclick="fsToggle('${esc(c.name)}')" class="mt-1.5 text-[11px] text-blue-400 hover:text-blue-300">${open ? '접기' : '발언 더 보기'}</button>` : ''}</div>`; };
    const sortBtn = (k, l) => `<button onclick="fsSet('${k}')" class="px-2.5 py-1 rounded-lg text-[11px] font-semibold ${fsSort === k ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${l}</button>`;
    const D2 = (F.dissents || []).filter(d => d.dis.length).slice(-8).reverse();
    $('fs-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Fed Speak (연준 위원 스탠스)', 'fedspeak', `${esc(F.asOf)}까지 발언 · 연설 ${N.speeches || 0}건 · 헤드라인 ${(N.heads || 0).toLocaleString()}건 · 채점 ${(N.scored || 0).toLocaleString()}건`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">최근 60일 발언 기준 Fed Tone Index는 <b class="${(S.all || 0) >= 0 ? 'text-rose-300' : 'text-sky-300'}">${sgn(S.all, 0)}</b>(${idxTone(S.all)}, 1개월 전 ${sgn(S.all1m, 0)})이고, 올해 투표권자만 보면 ${sgn(S.voters, 0)}입니다. 19명 중 매파 성향 <b class="text-rose-300">${S.hawks}명</b>, 비둘기 성향 <b class="text-sky-300">${S.doves}명</b>이며, 최근 30일 동안 ${S.toHawk}명이 매파 쪽으로, ${S.toDove}명이 비둘기 쪽으로 이동했습니다.</div>
        <div class="grid grid-cols-2 lg:grid-cols-5 gap-2 mt-3">
          ${kpi('Fed Tone Index (19명)', sgn(S.all, 0), `−100 비둘기 ~ +100 매 · 1개월 전 ${sgn(S.all1m, 0)}`, (S.all || 0) >= 25 ? 'text-rose-300' : (S.all || 0) <= -25 ? 'text-sky-300' : 'text-white')}
          ${kpi('투표권자 12명', sgn(S.voters, 0), `1개월 전 ${sgn(S.voters1m, 0)}`, (S.voters || 0) >= 25 ? 'text-rose-300' : (S.voters || 0) <= -25 ? 'text-sky-300' : 'text-white')}
          ${kpi('의장', sgn(S.chair, 0), esc((C.find(c => c.title === '의장') || {}).name || ''))}
          ${kpi('매파 / 비둘기 위원', `${S.hawks} / ${S.doves}`, '최근 점수 ±0.5 이상')}
          ${kpi('30일 이동', `매 ${S.toHawk} · 비 ${S.toDove}`, '점수 ±0.3 이상 변화')}
        </div>
        ${howto(['<b class="text-slate-200">점수</b>: 위원 본인의 통화정책 견해를 −2(강한 비둘기: 빠른 인하 선호) ~ +2(강한 매: 인상·긴축 유지 선호)로 AI(Gemini)가 채점. 정책과 무관한 발언(규제·결제·정치 등)과 위원 본인 발언이 아닌 논평·추측 기사는 빼고, 같은 발언을 다룬 여러 기사는 최초 보도일 1건으로 묶습니다. 재게시·요약 사이트 기사는 쓰지 않습니다. 연설 전문은 헤드라인의 2배 가중.', '<b class="text-slate-200">최근 스탠스</b> = 최근 60일 발언 점수의 가중 평균(최근일수록 큰 가중, 반감기 21일). <b class="text-slate-200">기존 성향</b> = 그 이전 1년(60일~1년 전) 평균. FOMC 성명서의 공식 반대표도 함께 표시합니다.', '<b class="text-slate-200">Fed Tone Index</b> = 그날 기준 위원들 최근 스탠스의 평균 × 50(−100~+100). Bloomberg Economics의 Fed 심리지수(헤드라인 기반)·JPMorgan Hawk-Dove Score와 같은 발상이며, 계산은 이 사이트가 직접 합니다.', '아이콘: 파랑 = 연준 이사, 청록 = 지역 연은 총재, 흰 테두리 = 올해 투표권. 흐린 점과 점선 = 기존 성향 위치 → 진한 점 = 최근 위치.'])}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
      ${card('위원 스탠스 스펙트럼', `최근 60일 기준 · 동그라미에 마우스를 올리면 위원·점수 · 흰 테두리 = 올해 투표권 · 흐린 점 = 기존 성향(1년 평균)`, spec + '<div id="fs-tip" class="hidden absolute z-20 pointer-events-none bg-slate-950/95 border border-slate-600 rounded-lg px-3 py-2 text-[11.5px] text-slate-300 leading-relaxed shadow-xl whitespace-nowrap"></div>')}
      ${card('Fed Tone Index 추이', `빨간선 = 19명 전체 · 주황 = 투표권자 · 보라 = 의장 · 회색 = 2년 국채금리(오른쪽, %) · ${wheelNote}`, '<div id="fs-ch1"></div>')}
      </div>
      <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        <div class="flex flex-wrap items-center justify-between gap-2 mb-3"><div class="text-sm font-bold text-white">위원별 카드 (${C.length}명)</div><div class="inline-flex rounded-xl bg-slate-900 p-1 border border-terminal-border">${sortBtn('role', '직책순')}${sortBtn('hawk', '매파순')}${sortBtn('chg', '30일 변화순')}</div></div>
        <div class="grid grid-cols-1 md:grid-cols-2 2xl:grid-cols-3 gap-3">${cards.map(mcard).join('')}</div>
      </div>
      ${card('최근 FOMC 반대표', '연준 FOMC 성명서의 "Voting against" 기록 · 최근 2년', D2.length ? `<div class="space-y-1 text-[12px]">${D2.map(d => `<div class="flex gap-3 border-t border-slate-800/70 pt-1"><a href="${esc(d.u)}" target="_blank" rel="noopener" class="font-mono text-slate-400 hover:text-blue-300 w-24 shrink-0">${esc(d.d)}</a><div>${d.dis.map(x => `<b class="text-slate-200">${esc(x.name)}</b> <span class="${x.sign < 0 ? 'text-sky-300' : x.sign > 0 ? 'text-rose-300' : 'text-slate-300'}">${esc(x.dir)}</span>`).join(' · ')}</div></div>`).join('')}</div>` : '<div class="text-[12px] text-slate-500">최근 2년 반대표 없음</div>')}
      <div class="text-[11px] text-slate-500 px-1">수집: 연준 이사회 연설 전문 · 뉴욕·리치먼드 연은 연설 전문 · 구글 뉴스 헤드라인(위원별 검색) · ${esc(N.since || '')}부터. 채점 대기 ${G.pending || 0}건${G.rescore ? ` · 새 기준 재채점 대기 ${G.rescore}건` : ''} · 과거 12개월 헤드라인 채우기 ${G.backfillDone || 0}/${G.of || '-'}명 완료(매일 조금씩 채움).${F.audit ? `<br>데이터 검증: 재게시·요약 사이트 기사 ${(F.audit.rp || 0).toLocaleString()}건 제외 · 같은 발언 보도 ${(F.audit.merged || 0).toLocaleString()}건 묶음 · 연설 전문과 같은 내용 보도 ${F.audit.linked || 0}건 연결 · 발언일 보정 ${F.audit.redated || 0}건 · 기사 주소로 발행일 확인 ${F.audit.checked || 0}건(보정 ${F.audit.fixed || 0}건) · 본인 발언 아닌 기사 ${F.audit.nown || 0}건 · 지난 일 기사 ${F.audit.old || 0}건 제외` : ''}</div>`;
    // 스펙트럼 동그라미 마우스 표시
    const sv = $('fs-spec'), tipEl = $('fs-tip');
    if (sv && tipEl) {
      const box = tipEl.parentElement;
      sv.addEventListener('mousemove', e => { const g = e.target.closest && e.target.closest('.fs-dot'); if (!g) { tipEl.classList.add('hidden'); return; }
        tipEl.innerHTML = g.dataset.tip; tipEl.classList.remove('hidden');
        const r = box.getBoundingClientRect(), tw = tipEl.offsetWidth, th = tipEl.offsetHeight;
        let lx = e.clientX - r.left + 14, ly = e.clientY - r.top - th - 10;
        if (lx + tw > r.width) lx = e.clientX - r.left - tw - 14;
        if (ly < 0) ly = e.clientY - r.top + 16;
        tipEl.style.left = Math.max(0, lx) + 'px'; tipEl.style.top = ly + 'px'; });
      sv.addEventListener('mouseleave', () => tipEl.classList.add('hidden'));
    }
    const fs0 = Math.max(0, (I.all || []).findIndex(v => v != null) - 15), cut = a => (a || []).slice(fs0);
    if (I.d) mount('fs-ch1', { id: 'fs1', d: cut(I.d), series: [{ v: cut(I.all), color: '#f43f5e', label: '전체', fmt: z => z.toFixed(0) }, { v: cut(I.voters), color: '#fb923c', w: 1.4, label: '투표권자', fmt: z => z.toFixed(0) }, { v: cut(I.chair), color: '#a78bfa', w: 1.2, label: '의장', fmt: z => z.toFixed(0) }, ...(I.dgs2 ? [{ v: cut(I.dgs2), color: '#94a3b8', axis: 'R', w: 1.2, label: '2년 국채', fmt: z => z.toFixed(2) + '%' }] : [])], hlines: [{ y: 0, color: '#475569', dash: false }], yFmt: z => z.toFixed(0), rFmt: z => z.toFixed(1) + '%', minN: 5, W: 600, H: 250 });
  };

  // ---------------------------------------------------------------- 00-3-2 통계적 점프 모델
  let RG_SUB = 'sum';
  window.rgSub = k => { RG_SUB = k; window.renderRegimeBar(); window.scrollTo({ top: 0 }); };
  window.renderRegimeBar = function () {
    const bar = $('rg-subbar'); if (!bar) return;
    const b = (k, l) => `<button onclick="rgSub('${k}')" class="px-3 py-1.5 rounded-lg text-xs font-semibold ${RG_SUB === k ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${l}</button>`;
    bar.innerHTML = `<div class="flex flex-wrap items-center gap-2"><div class="flex gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1">${b('sum', '00-3 요약')}${b('v1', '00-3-1 위험 체감도')}${b('jm', '00-3-2 통계적 점프 모델')}</div></div>`;
    $('rg-sum')?.classList.toggle('hidden', RG_SUB !== 'sum');
    $('rg-root')?.classList.toggle('hidden', RG_SUB !== 'v1');
    $('jm-root')?.classList.toggle('hidden', RG_SUB !== 'jm');
    if (RG_SUB === 'sum') window.renderRegimeSummary();
    if (RG_SUB === 'jm') window.renderJump();
  };

  // ---------------------------------------------------------------- 00-3 요약 (위험 체감도 + 점프 모델)
  window.renderRegimeSummary = function () {
    const R = D().riskRegime, J = D().jumpRegime;
    if (!R && !J) return empty('rg-sum', 'Risk Regime 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const PH = (typeof RG_PHASE !== 'undefined' && RG_PHASE) || {};
    const lvl = r => (typeof rkLevel === 'function' ? rkLevel(r) : ['-', '#94a3b8']);
    const rOn = R && isNum(R.score) ? R.score >= 50 : null, jOn = J ? J.state === 0 : null;
    // 종합 판단: 두 지표의 방향 조합
    let v;
    if (rOn === null || jOn === null) v = { t: '판단 보류', c: '#94a3b8', d: '한쪽 지표 데이터가 없어 하나만 보여줍니다.' };
    else if (rOn && jOn) v = { t: '위험 선호', c: '#22c55e', d: '시장 심리(위험 체감도)와 가격 추세(점프 모델)가 모두 위험 선호 쪽입니다. 두 지표가 같은 방향이라 신호가 비교적 뚜렷합니다.' };
    else if (!rOn && !jOn) v = { t: '위험 회피', c: '#ef4444', d: '시장 심리(위험 체감도)와 가격 추세(점프 모델)가 모두 위험 회피 쪽입니다. 두 지표가 같은 방향이라 신호가 비교적 뚜렷합니다.' };
    else if (!rOn && jOn) v = { t: '혼조 — 심리 악화, 추세는 아직 강세', c: '#fb923c', d: '교차자산 심리 지표는 위험 회피로 돌아섰지만, 주가 수익률 패턴은 아직 강세 국면으로 분류됩니다. 심리가 가격보다 먼저 움직이는 초기 경고일 수도, 일시적 흔들림일 수도 있습니다.' };
    else v = { t: '혼조 — 심리 회복, 추세는 아직 약세', c: '#facc15', d: '교차자산 심리 지표는 위험 선호로 회복했지만, 주가 수익률 패턴은 아직 약세 국면입니다. 점프 모델은 국면 전환에 벌점을 줘 일부러 늦게 바뀌므로, 회복 초기에는 이런 조합이 자주 나타납니다.' };
    const K = R?.risk?.targets || {}, d1 = K.dd1m, d3 = K.dd3m;
    const [pc, pdsc] = R ? (PH[R.phase] || ['#94a3b8', '']) : ['#94a3b8', ''];
    const lastSw = J?.switches?.length ? J.switches[J.switches.length - 1] : null;

    // 최근 2년: 두 지표 조합별 비중과 이후 1개월(21거래일) S&P 500 수익률
    let combo = '', chart = null;
    if (R?.history?.d && J?.hist?.d) {
      const jm = {}; J.hist.d.forEach((d, i) => { jm[d] = J.hist.s[i]; });
      const H = R.history, n = H.d.length, js = H.d.map(d => (d in jm ? jm[d] : null));
      const G = { onB: [], onR: [], offB: [], offR: [] };
      for (let i = 0; i < n; i++) {
        if (!isNum(H.score[i]) || js[i] === null) continue;
        const k = (H.score[i] >= 50 ? 'on' : 'off') + (js[i] === 0 ? 'B' : 'R');
        const f = i + 21 < n && isNum(H.spx[i]) && isNum(H.spx[i + 21]) ? (H.spx[i + 21] / H.spx[i] - 1) * 100 : null;
        G[k].push(f);
      }
      const tot = Object.values(G).reduce((a, x) => a + x.length, 0) || 1;
      const nowK = rOn === null || jOn === null ? '' : (rOn ? 'on' : 'off') + (jOn ? 'B' : 'R');
      const row = (k, l, c) => { const a = G[k], f = a.filter(isNum), avg = f.length ? f.reduce((x, y) => x + y, 0) / f.length : null, up = f.length ? f.filter(x => x > 0).length / f.length * 100 : null;
        return `<tr class="border-t border-slate-800/70 ${k === nowK ? 'bg-blue-500/10' : ''}"><td class="py-1.5 pr-2" style="color:${c}">${l}${k === nowK ? ' <span class="text-[10px] text-blue-300">← 지금</span>' : ''}</td><td class="px-2 text-right font-mono">${fx(a.length / tot * 100, 0)}%</td><td class="px-2 text-right font-mono ${pctCls(avg)}">${sgn(avg, 2)}%</td><td class="px-2 text-right font-mono">${fx(up, 0)}%</td><td class="px-2 text-right font-mono text-slate-500">${f.length}</td></tr>`; };
      combo = `<table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">조합 (체감도 / 점프 모델)</th><th class="text-right px-2">기간 비중</th><th class="text-right px-2">이후 1개월 평균</th><th class="text-right px-2">상승 확률</th><th class="text-right px-2">표본(일)</th></tr></thead><tbody>
        ${row('onB', '위험 선호 / 강세', '#22c55e')}${row('offB', '위험 회피 / 강세', '#fb923c')}${row('onR', '위험 선호 / 약세', '#facc15')}${row('offR', '위험 회피 / 약세', '#ef4444')}</tbody></table>
        <div class="text-[11px] text-slate-500 mt-2">위험 체감도 50 이상 = 위험 선호. 기간은 위험 체감도 이력이 있는 최근 약 2년(${esc(H.d[0])}~)뿐이고 날짜끼리 겹치는 1개월 수익률이라, 통계적 결론이 아니라 참고용입니다.</div>`;
      chart = { d: H.d, spx: H.spx, score: H.score, shade: js.map(x => (x === 1 ? 1 : 0)) };
    }

    const sideCard = (no, title, sub, body, k) => `<button onclick="rgSub('${k}')" class="h-full w-full text-left bg-terminal-panel border border-terminal-border hover:border-blue-500/60 rounded-2xl p-5 transition">
      <div class="flex items-center justify-between gap-2"><div><div class="text-[11px] text-blue-300 font-bold">${no}</div><div class="text-sm font-bold text-white">${title}</div><div class="text-[11px] text-slate-500">${sub}</div></div><span class="text-[11px] text-slate-400 shrink-0">자세히 보기 →</span></div>${body}</button>`;
    const rBody = R ? `<div class="flex items-baseline gap-3 mt-3"><span class="font-mono text-4xl font-bold" style="color:${pc}">${Math.round(R.score)}</span><span class="text-base font-bold" style="color:${pc}">${esc(R.phase || '-')}</span></div>
        <div class="text-xs text-slate-400 mt-1">${esc(pdsc)} · 1주 ${sgn(R.chg5)} · 1개월 ${sgn(R.chg20)}</div>
        <div class="grid grid-cols-5 gap-1.5 mt-3">${(R.buckets || []).map(bk => `<div><div class="h-1.5 rounded-full bg-slate-800 overflow-hidden"><div class="h-full" style="width:${bk.score || 0}%;background:${PH ? (bk.score >= 50 ? '#22c55e' : bk.score >= 30 ? '#fb923c' : '#ef4444') : '#94a3b8'}"></div></div><div class="text-[10px] text-slate-500 mt-1 truncate">${esc(bk.name)} <span class="font-mono text-slate-300">${isNum(bk.score) ? Math.round(bk.score) : '-'}</span></div></div>`).join('')}</div>
        ${d1 ? `<div class="grid grid-cols-2 gap-2 mt-3">${[d1, d3].filter(Boolean).map(t => { const [lv, lc] = lvl(t.ratio); return `<div class="bg-slate-900/50 rounded-lg p-2"><div class="text-[10px] text-slate-500">${esc(t.name)} 확률</div><div class="font-mono text-lg font-bold text-white">${fx(t.p, 1)}% <span class="text-[11px]" style="color:${lc}">${lv}</span></div><div class="text-[10px] text-slate-500">평소 ${fx(t.base, 1)}%</div></div>`; }).join('')}</div>` : ''}`
      : '<div class="text-sm text-slate-400 mt-3">데이터 없음</div>';
    const jBody = J ? `<div class="flex items-baseline gap-3 mt-3"><span class="font-mono text-4xl font-bold ${jOn ? 'text-lime-300' : 'text-rose-300'}">${jOn ? '강세' : '약세'}</span><span class="text-base font-bold text-slate-300">${J.runDays}거래일째</span></div>
        <div class="text-xs text-slate-400 mt-1">${esc(J.label)} · ${lastSw ? `${esc(lastSw.d)}에 ${esc(lastSw.to)} 전환` : ''}</div>
        <div class="grid grid-cols-2 gap-2 mt-3">
          <div class="bg-slate-900/50 rounded-lg p-2"><div class="text-[10px] text-slate-500">판단 강도</div><div class="font-mono text-lg font-bold text-white">${fx(J.marginPct, 0)}%</div><div class="text-[10px] text-slate-500">과거 대비 · 높을수록 뚜렷</div></div>
          <div class="bg-slate-900/50 rounded-lg p-2"><div class="text-[10px] text-slate-500">모델 주식 비중</div><div class="font-mono text-lg font-bold ${jOn ? 'text-lime-300' : 'text-rose-300'}">${fx((J.exposure ?? (jOn ? 1 : 0)) * 100, 0)}%</div><div class="text-[10px] text-slate-500">강세 100% · 약세 0%(단기국채)</div></div></div>
        <div class="text-[11px] text-slate-500 mt-2">표본 외(${esc((J.oosFrom || '').slice(0, 4))}~) 샤프 ${fx(J.perf?.model?.sharpe, 2)} vs 보유 ${fx(J.perf?.buyhold?.sharpe, 2)} · 최대 낙폭 ${fx(J.perf?.model?.mdd, 1)}% vs ${fx(J.perf?.buyhold?.mdd, 1)}%</div>`
      : '<div class="text-sm text-slate-400 mt-3">데이터 없음</div>';

    $('rg-sum').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('리스크 환경 요약', 'regime', `${esc(R?.asOf || J?.asOf || '')} 종가`)}
        <div class="flex flex-wrap items-baseline gap-3 mt-3"><span class="text-[11px] text-slate-400">종합 판단</span><span class="text-2xl font-bold" style="color:${v.c}">${v.t}</span></div>
        <div class="text-[13px] text-slate-300 mt-2 leading-relaxed">${v.d}</div>
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-2 mt-4">
          ${kpi('위험 체감도 (00-3-1)', R ? Math.round(R.score) : '-', R ? esc(R.phase) : '', R ? (rOn ? 'text-lime-300' : 'text-rose-300') : '')}
          ${kpi('점프 모델 국면 (00-3-2)', J ? (jOn ? '강세' : '약세') : '-', J ? `${J.runDays}거래일째` : '', J ? (jOn ? 'text-lime-300' : 'text-rose-300') : '')}
          ${kpi('1개월 안 −5% 하락 확률', d1 ? `${fx(d1.p, 1)}%` : '-', d1 ? `평소 ${fx(d1.base, 1)}% · ${fx(d1.ratio, 2)}배` : '')}
          ${kpi('두 지표 방향', rOn === null || jOn === null ? '-' : rOn === jOn ? '일치' : '엇갈림', rOn === jOn ? '신호가 같은 쪽' : '해석에 주의', rOn === null || jOn === null ? '' : rOn === jOn ? 'text-white' : 'text-amber-300')}
        </div>
        ${howto(['<b class="text-slate-200">00-3-1 위험 체감도</b>: 변동성·신용·금리·달러·위험선호·시장 내부 지표 17개를 최근 3년 중 위치로 점수화한 <b>교차자산 심리</b> 지표입니다. 빠르게 반응합니다.', '<b class="text-slate-200">00-3-2 통계적 점프 모델</b>: S&P 500 자체의 수익률·하락 변동성 패턴으로 강세/약세를 나누는 <b>가격 추세</b> 지표입니다. 국면 전환에 벌점을 줘 잘 바뀌지 않습니다.', '<b class="text-slate-200">종합 판단</b>: 두 지표가 같은 방향이면 그 방향, 엇갈리면 "혼조"로 표시합니다. 별도로 학습한 모델이 아니라 두 결과를 나란히 놓은 규칙입니다.', '각 카드를 누르면 해당 화면으로 이동합니다.'])}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
        ${sideCard('00-3-1', '위험 체감도', '교차자산 심리 · 0(위험 회피)~100(위험 선호)', rBody, 'v1')}
        ${sideCard('00-3-2', '통계적 점프 모델', 'S&P 500 수익률 패턴 · 강세/약세 2국면', jBody, 'jm')}
      </div>
      ${chart ? card('S&P 500 · 위험 체감도 · 점프 모델 약세 구간 (최근 2년)', `파랑 = S&P 500(왼쪽) · 주황 = 위험 체감도(오른쪽, 50 기준선) · 빨간 배경 = 점프 모델 약세 · ${'마우스 휠로 기간 조절'}`, '<div id="rgs-ch1"></div>') : ''}
      ${combo ? card('두 지표 조합별 이후 S&P 500 성과 (최근 2년)', '같은 조합이었던 날들의 21거래일 뒤 수익률', combo) : ''}`;
    if (chart) mount('rgs-ch1', { id: 'rgs1', d: chart.d, series: [{ v: chart.spx, color: '#60a5fa', label: 'S&P 500', fmt: z => z.toLocaleString('en-US', { maximumFractionDigits: 0 }) }, { v: chart.score, color: '#fb923c', label: '위험 체감도', axis: 'R', w: 1.3, fmt: z => z.toFixed(0) }], shade: chart.shade, shadeLabel: '점프 모델 약세', hlines: [{ y: 50, axis: 'R', label: '체감도 50', color: '#fb923c' }], yFmt: z => z.toLocaleString('en-US', { maximumFractionDigits: 0 }), rFmt: z => z.toFixed(0), minN: 40, H: 260 });
  };
  window.renderJump = function () {
    const J = D().jumpRegime; if (!J) return empty('jm-root', '점프 모델 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const bull = J.state === 0, pm = J.perf?.model || {}, pb = J.perf?.buyhold || {}, rm = J.perfRecent?.model || {}, rb = J.perfRecent?.buyhold || {};
    const prow = (l, a, b, d = 2, suf = '%', better = 'hi') => { const good = isNum(a) && isNum(b) && (better === 'hi' ? a > b : a < b); return `<tr class="border-t border-slate-800/70"><td class="py-1.5 pr-2 text-slate-300">${l}</td><td class="px-2 text-right font-mono ${good ? 'text-lime-300' : 'text-slate-200'}">${fx(a, d)}${suf}</td><td class="px-2 text-right font-mono text-slate-400">${fx(b, d)}${suf}</td></tr>`; };
    const ptab = (m, b, title) => `<div><div class="text-[11px] text-slate-400 mb-1">${title}</div><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">지표</th><th class="text-right px-2">모델</th><th class="text-right px-2">계속 보유</th></tr></thead><tbody>${prow('연평균 수익률', m.cagr, b.cagr)}${prow('변동성', m.vol, b.vol, 2, '%', 'lo')}${prow('샤프비율', m.sharpe, b.sharpe, 2, '')}${prow('최대 낙폭', m.mdd, b.mdd, 1, '%', 'hi')}</tbody></table></div>`;
    const FL = { ret5: '5일 평균수익', dd5: '5일 하방편차', sor5: '5일 소르티노', ret21: '21일 평균수익', dd21: '21일 하방편차', sor21: '21일 소르티노', ret63: '63일 평균수익', dd63: '63일 하방편차', sor63: '63일 소르티노' };
    const frows = Object.entries(J.features || {}).map(([k, f]) => { const nearBear = Math.abs(f.now - f.bear) < Math.abs(f.now - f.bull); return `<tr class="border-t border-slate-800/70"><td class="py-1 pr-2 text-slate-300">${FL[k] || k}</td><td class="px-2 text-right font-mono ${nearBear ? 'text-rose-300' : 'text-lime-300'}">${sgn(f.now, 2)}</td><td class="px-2 text-right font-mono text-slate-400">${sgn(f.bull, 2)}</td><td class="px-2 text-right font-mono text-slate-400">${sgn(f.bear, 2)}</td></tr>`; }).join('');
    const st = (J.stats || []).map(s => `<tr class="border-t border-slate-800/70"><td class="py-1.5 pr-2 ${s.k === 0 ? 'text-lime-300' : 'text-rose-300'}">${s.name}</td><td class="px-2 text-right font-mono">${fx(s.share, 0)}%</td><td class="px-2 text-right font-mono ${pctCls(s.annRet)}">${sgn(s.annRet, 1)}%</td><td class="px-2 text-right font-mono">${fx(s.annVol, 1)}%</td><td class="px-2 text-right font-mono text-slate-400">${fx(s.avgDays, 0)}일</td></tr>`).join('');
    $('jm-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('통계적 점프 모델 레짐 (Statistical Jump Model)', 'jump', `${J.asOf} 종가 · 표본 외 ${J.oosFrom}~`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">현재 국면은 <b class="${bull ? 'text-lime-300' : 'text-rose-300'}">${esc(J.label)}</b>이고, ${J.runDays}거래일째 이어지고 있습니다. 판단 강도(두 국면 간 거리 차이)는 과거 대비 ${fx(J.marginPct, 0)}% 수준입니다. 모델대로라면 ${bull ? '주식을 보유' : '주식 대신 단기국채로 피신'}하는 구간입니다.</div>
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-2 mt-3">
          ${kpi('현재 국면', bull ? '강세' : '약세', `${J.runDays}거래일째`, bull ? 'text-lime-300' : 'text-rose-300')}
          ${kpi('판단 강도', `${fx(J.marginPct, 0)}%`, '높을수록 다른 국면과 뚜렷이 구분')}
          ${kpi('표본 외 최대 낙폭', `${fx(pm.mdd, 1)}%`, `계속 보유 ${fx(pb.mdd, 1)}%`, 'text-lime-300')}
          ${kpi('표본 외 샤프비율', fx(pm.sharpe, 2), `계속 보유 ${fx(pb.sharpe, 2)} · 연수익 ${fx(pm.cagr, 1)}% vs ${fx(pb.cagr, 1)}%`)}
        </div>
        ${howto(['<b class="text-slate-200">무엇을 하나</b>: S&P 500의 최근 수익률·하락 변동성 패턴(5·21·63일)을 보고 매일 "강세"와 "약세" 두 국면 중 하나로 분류합니다.', '<b class="text-slate-200">점프 벌점</b>: 국면이 바뀔 때마다 벌점(λ)을 줘서 하루이틀 흔들림에 국면이 뒤집히지 않게 합니다. 기존 은닉 마르코프 모델(HMM)보다 국면이 덜 자주 바뀌고 해석이 쉽다는 것이 Nystrup 외(2020)·Shu·Yu·Mulvey(2024)의 결과입니다.', '<b class="text-slate-200">미래 정보 없음</b>: 2005년부터는 매년 그 전까지의 데이터로만 다시 학습하고, 매일 그날까지의 데이터로만 국면을 정했습니다. 아래 성과는 그렇게 실제로 운용했다면의 결과입니다(다음 날부터 적용, 매매비용 반영).', '<b class="text-slate-200">00-3-1과 차이</b>: 00-3-1은 여러 자산 지표로 "위험 체감 온도"를 재고, 이 화면은 S&P 500 가격 움직임 자체에서 숨은 국면을 통계적으로 찾습니다.'])}
      </div>
      ${card('국면 이력 (빨간 배경 = 약세 국면)', `S&P 500 지수 · 2005년 이후는 실제 표본 외 판단 · ${wheelNote}`, '<div id="jm-ch1"></div>')}
      ${card('표본 외 누적 성과 (2005~)', '초록 = 모델(강세면 S&P 500 총수익지수, 약세면 단기국채) · 회색 = 계속 보유 · 로그 아님', '<div id="jm-ch2"></div>')}
      <div class="grid grid-cols-1 xl:grid-cols-3 gap-5">
        ${card('성과 비교', `점프 벌점 λ = ${J.lambda} (1990–2004 데이터만으로 선택)`, `<div class="space-y-4">${ptab(pm, pb, `표본 외 ${J.oosFrom.slice(0, 4)}년~ · 국면 전환 ${J.nSwitchesOOS}회 · 약세 비중 ${fx(J.bearShareOOS, 0)}%`)}${ptab(rm, rb, '2020년 이후만')}</div>`)}
        ${card('국면별 특징 (전체 기간)', '그 국면에 있던 날들의 S&P 500 성과', `<table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">국면</th><th class="text-right px-2">기간 비중</th><th class="text-right px-2">연환산 수익</th><th class="text-right px-2">연환산 변동성</th><th class="text-right px-2">평균 지속</th></tr></thead><tbody>${st}</tbody></table>
          <div class="text-[11px] text-slate-400 mt-3">최근 국면 전환</div><div class="flex flex-wrap gap-1.5 mt-1">${(J.switches || []).slice().reverse().map(x => `<span class="text-[11px] px-2 py-0.5 rounded border ${x.to === '강세' ? 'border-lime-700 text-lime-300' : 'border-rose-700 text-rose-300'}">${esc(x.d)} → ${x.to}</span>`).join('')}</div>`)}
        ${card('지금 특성값 vs 국면 중심', '표준화 점수(학습 기간 평균 0, 표준편차 1) · 색 = 더 가까운 국면', `<table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">특성</th><th class="text-right px-2">지금</th><th class="text-right px-2">강세 중심</th><th class="text-right px-2">약세 중심</th></tr></thead><tbody>${frows}</tbody></table>`)}
      </div>`;
    const H = J.hist, E = J.equity;
    mount('jm-ch1', { id: 'jm1', d: H.d, n: Math.min(H.d.length, 1000), series: [{ v: H.px, color: '#60a5fa', label: 'S&P 500', fmt: z => z.toLocaleString('en-US', { maximumFractionDigits: 0 }) }], shade: H.s, shadeLabel: '약세 국면', yFmt: z => z.toLocaleString('en-US', { maximumFractionDigits: 0 }), minN: 40 });
    mount('jm-ch2', { id: 'jm2', d: E.d, series: [{ v: E.m, color: '#22c55e', label: '모델', fmt: z => z.toFixed(2) + '배' }, { v: E.b, color: '#94a3b8', label: '계속 보유', fmt: z => z.toFixed(2) + '배' }], yFmt: z => z.toFixed(1) + '배', minN: 20, H: 220 });
  };

  // ---------------------------------------------------------------- 01-8 경기침체 확률
  window.renderRecession = function () {
    const R = D().recession; if (!R) return empty('rec-root', '경기침체 확률 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.');
    const p = R.pNY, lvl = p >= 50 ? 'text-rose-300' : p >= 30 ? 'text-amber-300' : 'text-lime-300';
    const sig = (R.signals || []).map(s => `<tr class="border-t border-slate-800/70"><td class="py-1 pr-2 font-mono">${esc(s.d)}</td><td class="px-2 font-mono">${esc(s.rec || '— (없음)')}</td><td class="px-2 text-right font-mono">${s.lead != null ? s.lead + '개월' : '-'}</td><td class="px-2 ${s.hit ? 'text-lime-300' : 'text-slate-500'}">${s.hit ? '18개월 안 침체' : s.rec ? '18개월 넘어 침체' : '아직 침체 없음'}</td></tr>`).join('');
    $('rec-root').innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        ${head('Recession Probability (경기침체 확률)', 'recession', `${R.asOf}${R.partial ? ' 월중 평균(일간 금리로 계산)' : ''} 금리 기준`)}
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">뉴욕연준 방식으로 계산한 <b>${esc(R.target)}</b> 시점의 경기침체 확률은 <b class="${lvl}">${fx(p, 1)}%</b>입니다(10년−3개월 금리차 ${sgn(R.spread, 2)}%p). 삼의 법칙 지표는 ${fx(R.sahm, 2)}%p로 ${isNum(R.sahm) && R.sahm >= 0.5 ? '<b class="text-rose-300">침체 신호 기준(0.5)을 넘었습니다</b>' : '침체 신호 기준(0.5) 아래입니다'}.</div>
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-2 mt-3">
          ${kpi(`12개월 뒤(${esc(R.target)}) 침체 확률`, `${fx(p, 1)}%`, `뉴욕연준 계수 · 직전 달 ${fx(R.pNYPrev, 1)}%`, lvl)}
          ${kpi('10년 − 3개월 금리차', `${sgn(R.spread, 2)}%p`, `직전 달 ${sgn(R.spreadPrev, 2)}%p · 마이너스 = 장단기 역전`, R.spread < 0 ? 'text-rose-300' : 'text-white')}
          ${kpi('재추정 모델 확률', `${fx(R.pRe, 1)}%`, `${esc(R.reSample)} 데이터로 다시 추정`)}
          ${kpi('삼의 법칙(실시간)', `${sgn(R.sahm, 2)}%p`, `${esc(R.sahmAsOf || '')} · 최근 12개월 최고 ${fx(R.sahmMax12, 2)} · 기준 0.5`, isNum(R.sahm) && R.sahm >= 0.5 ? 'text-rose-300' : 'text-white')}
        </div>
        ${howto(['<b class="text-slate-200">원리</b>: 장기금리(10년)가 단기금리(3개월)보다 낮아지는 "장단기 역전"은 시장이 앞으로 금리 인하(경기 둔화)를 예상한다는 뜻으로, 1960년대 이후 미국 경기침체 대부분에 앞서 나타났습니다.', '<b class="text-slate-200">확률 계산</b>: 뉴욕연준이 공개한 식 P = Φ(−0.5333 − 0.6330 × 금리차)를 그대로 씁니다(1959~2009년 추정). 금리차는 10년 국채와 3개월 국채(채권등가수익률로 환산)의 월평균 차이입니다.', '<b class="text-slate-200">재추정</b>: 같은 식을 최신 데이터까지 넣어 다시 추정한 값입니다. 최근 장단기 역전(2022~2024) 뒤 침체가 오지 않아, 다시 추정하면 금리차의 영향이 약해집니다.', '<b class="text-slate-200">삼의 법칙</b>: 실업률 3개월 평균이 지난 12개월 최저치보다 0.5%p 이상 오르면 침체가 이미 시작됐을 가능성이 높다는 신호(연준 Claudia Sahm). 금리차가 "예고"라면 삼의 법칙은 "확인"입니다.'])}
      </div>
      ${card('12개월 뒤 경기침체 확률', `빨간 배경 = NBER 공식 침체 기간 · 점선 = 30% · 회색 점선 = 재추정 모델 · ${wheelNote}`, '<div id="rec-ch1"></div>')}
      ${card('10년 − 3개월 금리차', '0 아래 = 장단기 역전', '<div id="rec-ch2"></div>')}
      ${card('삼의 법칙 지표 (실시간)', '0.5%p 위 = 침체 시작 신호', '<div id="rec-ch3"></div>')}
      ${card('과거 신호 점검: 확률이 30%를 처음 넘은 시점', `${R.nSig30}번 중 ${R.hit30}번 18개월 안에 침체가 시작 · 정확도(AUC): 뉴욕연준 계수 ${fx(R.aucNY, 2)} · 표본 외(1990~) ${fx(R.aucOOS, 2)}`, `<table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">30% 첫 돌파</th><th class="text-left px-2">다음 침체 시작</th><th class="text-right px-2">시차</th><th class="text-left px-2">결과</th></tr></thead><tbody>${sig}</tbody></table>
        <div class="text-[11px] text-slate-500 mt-2">AUC: 침체가 온 달과 오지 않은 달을 확률로 얼마나 잘 구분하는지(0.5 = 동전 던지기, 1 = 완벽). 표본 외는 1990년부터 매달 그때까지 결과가 확정된 데이터로만 다시 추정해 예측한 값입니다.</div>`)}`;
    const H = R.hist;
    mount('rec-ch1', { id: 'rec1', d: H.d, series: [{ v: H.p, color: '#f59e0b', label: '침체 확률', fmt: z => z.toFixed(1) + '%' }, { v: H.pRe, color: '#94a3b8', label: '재추정', dash: '3 3', w: 1.2, fmt: z => z.toFixed(1) + '%' }], shade: H.rec, shadeLabel: 'NBER 침체', hlines: [{ y: 30, label: '30%', color: '#f87171' }], yFmt: z => z.toFixed(0) + '%', minN: 24, yMin: 0 });
    mount('rec-ch2', { id: 'rec2', d: H.d, series: [{ v: H.spread, color: '#60a5fa', label: '금리차', fmt: z => z.toFixed(2) + '%p' }], shade: H.rec, shadeLabel: 'NBER 침체', hlines: [{ y: 0, color: '#f87171', dash: false }], yFmt: z => z.toFixed(1), minN: 24, H: 200 });
    mount('rec-ch3', { id: 'rec3', d: H.d, series: [{ v: H.sahm, color: '#a78bfa', label: '삼의 법칙', fmt: z => z.toFixed(2) + '%p' }], shade: H.rec, shadeLabel: 'NBER 침체', hlines: [{ y: 0.5, label: '0.5 기준', color: '#f87171' }], yFmt: z => z.toFixed(1), minN: 24, H: 180 });
  };
})();
