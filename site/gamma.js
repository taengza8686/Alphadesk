// 00-7 Market Gamma — gex.py 결과(DATA.gamma) 렌더링
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const isNum = v => typeof v === 'number' && isFinite(v);
  const G = '#22c55e', R = '#f87171', B = '#60a5fa', INK = '#94a3b8', GRID = '#1e293b';
  let KEY = 'spx', EXP = 'all', DAYS = 120;
  const EXPS = [['all', '전체 만기'], ['m1', '30일 이내'], ['d0', '0~1일(당일·익일)']];
  const NAMES = { spx: ['S&P 500', 'SPX + SPY 옵션 합산'], ndx: ['Nasdaq-100', 'QQQ 옵션 · NDX 수준 환산'] };
  const bn = (v, d = 2) => isNum(v) ? `${v >= 0 ? '+' : '−'}$${Math.abs(v).toFixed(d)}B` : '-';
  const num = v => isNum(v) ? v.toLocaleString('en-US', { maximumFractionDigits: 0 }) : '-';
  const pct = v => isNum(v) ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}%` : '-';
  const CH = {};

  // ① 행사가별 감마 막대
  function barsChart(o) {
    const b = o.bars[EXP] || o.bars.all, n = b.k.length;
    if (!n) return '<div class="text-slate-500 text-sm py-8 text-center">이 만기 구간에는 현재가 ±10% 안의 미결제약정이 없습니다.</div>';
    const W = 560, H = 330, pl = 52, pr = 10, pt = 16, pb = 26, mid = pt + (H - pt - pb) / 2;
    const lo = o.spot * 0.9, hi = o.spot * 1.1, x = k => pl + (k - lo) / (hi - lo) * (W - pl - pr);
    const mx = Math.max(...b.c, ...b.p.map(Math.abs), 1e-9), h = (H - pt - pb) / 2 - 4, y = v => mid - v / mx * h;
    const bw = Math.max(1.5, (W - pl - pr) / ((hi - lo) / o.step) - 1.2);
    let s = `<line x1="${pl}" x2="${W - pr}" y1="${mid}" y2="${mid}" stroke="#334155"/>`;
    for (const f of [0.5, 1]) for (const sg of [1, -1]) s += `<line x1="${pl}" x2="${W - pr}" y1="${y(sg * mx * f)}" y2="${y(sg * mx * f)}" stroke="${GRID}"/><text x="${pl - 6}" y="${y(sg * mx * f) + 3}" text-anchor="end" font-size="13" fill="#64748b">${bn(sg * mx * f, mx * f < 1 ? 2 : 1)}</text>`;
    b.k.forEach((k, i) => {
      if (b.c[i] > 0) s += `<rect x="${x(k) - bw / 2}" y="${y(b.c[i])}" width="${bw}" height="${mid - y(b.c[i])}" fill="${G}" rx="1"/>`;
      if (b.p[i] < 0) s += `<rect x="${x(k) - bw / 2}" y="${mid}" width="${bw}" height="${y(b.p[i]) - mid}" fill="${R}" rx="1"/>`;
    });
    const vl = (k, dash, lab, anchor, yy) => isNum(k) && k > lo && k < hi ? `<line x1="${x(k)}" x2="${x(k)}" y1="${pt}" y2="${H - pb}" stroke="${INK}" stroke-width="1.3" ${dash ? 'stroke-dasharray="6 4"' : ''}/><text x="${x(k) + (anchor === 'end' ? -4 : 4)}" y="${yy}" text-anchor="${anchor}" font-size="13.5" fill="#cbd5e1">${lab}</text>` : '';
    s += vl(o.spot, 0, `현재 ${num(o.spot)}`, 'start', pt + 8) + vl(o.flip, 1, `전환 ${num(o.flip)}`, 'end', H - pb - 6);
    for (let t = Math.ceil(lo / (o.step * 8)) * o.step * 8; t <= hi; t += o.step * 8) s += `<text x="${x(t)}" y="${H - 8}" text-anchor="middle" font-size="13" fill="#64748b">${num(t)}</text>`;
    CH.bars = { b, x, W, pl, pr, lo, hi };
    return `<svg id="gm-bars" viewBox="0 0 ${W} ${H}" class="w-full cursor-crosshair">${s}<line id="gm-bars-x" y1="${pt}" y2="${H - pb}" stroke="#e2e8f0" stroke-dasharray="2 3" visibility="hidden"/></svg>`;
  }

  // ② 가격별 순감마 곡선
  function profChart(o) {
    const P = o.profile, n = P.x.length, W = 560, H = 330, pl = 52, pr = 12, pt = 14, pb = 26;
    const x = i => pl + i / (n - 1) * (W - pl - pr), mx = Math.max(...P.y.map(Math.abs), 1e-9) * 1.1;
    const y = v => pt + (H - pt - pb) / 2 - v / mx * (H - pt - pb) / 2;
    let s = '';
    for (const v of [-mx / 1.1, 0, mx / 1.1]) s += `<line x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}" stroke="${v === 0 ? '#334155' : GRID}"/><text x="${pl - 6}" y="${y(v) + 3}" text-anchor="end" font-size="13" fill="#64748b">${v === 0 ? '0' : bn(v, 1)}</text>`;
    // 부호가 같은 구간끼리 이어 그리고, 0선을 지나는 점을 양쪽 구간에 넣어 끊김 없이
    const runs = []; let cur = null;
    for (let i = 0; i < n; i++) { const sg = P.y[i] >= 0, pt0 = [x(i), y(P.y[i])];
      if (cur && cur.sg !== sg) { const t = P.y[i - 1] / (P.y[i - 1] - P.y[i]), cx = x(i - 1) + t * (x(i) - x(i - 1)); cur.pts.push([cx, y(0)]); runs.push(cur); cur = { sg, pts: [[cx, y(0)]] }; }
      if (!cur) cur = { sg, pts: [] }; cur.pts.push(pt0); }
    if (cur) runs.push(cur);
    s += runs.map(r => `<polyline points="${r.pts.map(q => q[0].toFixed(1) + ',' + q[1].toFixed(1)).join(' ')}" fill="none" stroke="${r.sg ? G : R}" stroke-width="2.2" stroke-linejoin="round"/>`).join('');
    const xi = v => pl + (v - P.x[0]) / (P.x[n - 1] - P.x[0]) * (W - pl - pr);
    const ci = P.x.reduce((bi, v, i) => Math.abs(v - o.spot) < Math.abs(P.x[bi] - o.spot) ? i : bi, 0);
    s += `<line x1="${xi(o.spot)}" x2="${xi(o.spot)}" y1="${pt}" y2="${H - pb}" stroke="${INK}" stroke-width="1.3"/><circle cx="${xi(o.spot)}" cy="${y(P.y[ci])}" r="4.5" fill="${P.y[ci] >= 0 ? G : R}" stroke="#0f1623" stroke-width="2"/><text x="${xi(o.spot) + 7}" y="${y(P.y[ci]) - 8}" font-size="13.5" fill="#e2e8f0">현재 ${bn(P.y[ci], 1)}</text>`;
    if (isNum(o.flip)) s += `<line x1="${xi(o.flip)}" x2="${xi(o.flip)}" y1="${pt}" y2="${H - pb}" stroke="${INK}" stroke-width="1.3" stroke-dasharray="6 4"/><text x="${xi(o.flip) - 4}" y="${H - pb - 6}" text-anchor="end" font-size="13.5" fill="#cbd5e1">전환 ${num(o.flip)}</text>`;
    [-10, -5, 0, 5, 10].forEach(p => { const v = o.spot * (1 + p / 100); s += `<text x="${xi(v)}" y="${H - 8}" text-anchor="${p === -10 ? 'start' : p === 10 ? 'end' : 'middle'}" font-size="13" fill="#64748b">${num(v)}${p ? ` (${p > 0 ? '+' : ''}${p}%)` : ''}</text>`; });
    CH.prof = { P, x, W, pl, pr, n, y };
    return `<svg id="gm-prof" viewBox="0 0 ${W} ${H}" class="w-full cursor-crosshair">${s}<line id="gm-prof-x" y1="${pt}" y2="${H - pb}" stroke="#e2e8f0" stroke-dasharray="2 3" visibility="hidden"/><circle id="gm-prof-d" r="3.5" fill="#e2e8f0" visibility="hidden"/></svg>`;
  }

  // ③ 순감마 추이 + 지수
  function histChart(o) {
    const Hh = o.hist; if (!Hh || !Hh.d.length) return '';
    const N = Hh.d.length, n = Math.max(1, Math.min(N, Math.round(DAYS))), off = N - n;
    const d = Hh.d.slice(off), g = Hh.net.slice(off), px = Hh.spot.slice(off), fl = (Hh.flip || []).slice(off);
    const W = 560, pl = 52, pr = 10, pt = 12, H1 = 190, gap = 10, H2 = 96, pb = 22, H = pt + H1 + gap + H2 + pb;
    const step = (W - pl - pr) / Math.max(n, 8), x = i => pl + step * (i + 0.5);
    const mx = Math.max(...g.map(v => Math.abs(v || 0)), 1e-9) * 1.1, y = v => pt + H1 / 2 - v / mx * H1 / 2;
    let s = `<line x1="${pl}" x2="${W - pr}" y1="${y(0)}" y2="${y(0)}" stroke="#334155"/><text x="${pl - 6}" y="${y(0) + 3}" text-anchor="end" font-size="13" fill="#64748b">0</text><text x="${pl - 6}" y="${y(mx / 1.1) + 3}" text-anchor="end" font-size="13" fill="#64748b">${bn(mx / 1.1, 1)}</text><text x="${pl - 6}" y="${y(-mx / 1.1) + 3}" text-anchor="end" font-size="13" fill="#64748b">${bn(-mx / 1.1, 1)}</text>`;
    const bw = Math.max(2, Math.min(18, step * 0.7));
    g.forEach((v, i) => { if (isNum(v)) s += `<rect x="${x(i) - bw / 2}" y="${v >= 0 ? y(v) : y(0)}" width="${bw}" height="${Math.abs(y(v) - y(0))}" fill="${v >= 0 ? G : R}" rx="1"/>`; });
    s += `<text x="${pl + 4}" y="${pt + 10}" font-size="13" fill="#94a3b8">순감마($bn / 1%)</text>`;
    const pv = [...px, ...fl].filter(isNum), plo = Math.min(...pv), phi = Math.max(...pv), y2 = v => pt + H1 + gap + (phi - v) / ((phi - plo) || 1) * H2;
    const line = (arr, c, dash) => { const pts = arr.map((v, i) => isNum(v) ? `${x(i).toFixed(1)},${y2(v).toFixed(1)}` : null).filter(Boolean); return pts.length > 1 ? `<polyline points="${pts.join(' ')}" fill="none" stroke="${c}" stroke-width="1.6" ${dash ? 'stroke-dasharray="4 3"' : ''}/>` : pts.length ? `<circle cx="${pts[0].split(',')[0]}" cy="${pts[0].split(',')[1]}" r="3" fill="${c}"/>` : ''; };
    s += line(px, B) + line(fl, INK, 1);
    let lk = ''; d.forEach((dd, i) => { const k = n > 160 ? dd.slice(0, 4) : dd.slice(0, 7); if (k !== lk) s += `<text x="${x(i)}" y="${H - 6}" font-size="13" fill="#64748b">${n > 160 ? dd.slice(0, 4) : dd.slice(2, 7).replace('-', '.')}</text>`; lk = k; });
    CH.hist = { d, g, px, fl, x, step, W, pl, pr, n };
    return `<svg id="gm-hist" viewBox="0 0 ${W} ${H}" class="w-full cursor-crosshair" style="touch-action:pan-y">${s}<line id="gm-hist-x" y1="${pt}" y2="${H - pb}" stroke="#e2e8f0" stroke-dasharray="2 3" visibility="hidden"/></svg>`;
  }

  function hover(id, tipId, fn) {
    const svg = $(id), tip = $(tipId); if (!svg) return;
    svg.onmousemove = e => { const r = svg.getBoundingClientRect(), res = fn((e.clientX - r.left) / r.width); if (!res) return;
      const ln = $(id + '-x'); ln.setAttribute('x1', res.X); ln.setAttribute('x2', res.X); ln.setAttribute('visibility', 'visible');
      tip.innerHTML = res.html; tip.classList.remove('hidden');
      tip.style.left = Math.min(r.width - tip.offsetWidth - 4, Math.max(0, res.X / res.W * r.width + 12)) + 'px'; };
    svg.onmouseleave = () => { tip.classList.add('hidden'); $(id + '-x')?.setAttribute('visibility', 'hidden'); $(id + '-d')?.setAttribute('visibility', 'hidden'); };
  }

  function wire(o) {
    hover('gm-bars', 'gm-bars-tip', f => { const c = CH.bars, k = c.lo + (f * c.W - c.pl) / (c.W - c.pl - c.pr) * (c.hi - c.lo);
      let bi = 0; c.b.k.forEach((v, i) => { if (Math.abs(v - k) < Math.abs(c.b.k[bi] - k)) bi = i; });
      const K = c.b.k[bi]; return { X: c.x(K), W: c.W, html: `행사가 <b class="text-white">${num(K)}</b> (${pct((K / o.spot - 1) * 100)}) · 콜 <span class="text-green-400">${bn(c.b.c[bi])}</span> · 풋 <span class="text-red-400">${bn(c.b.p[bi])}</span> · 합 <b>${bn(c.b.c[bi] + c.b.p[bi])}</b>` }; });
    hover('gm-prof', 'gm-prof-tip', f => { const c = CH.prof, i = Math.max(0, Math.min(c.n - 1, Math.round((f * c.W - c.pl) / (c.W - c.pl - c.pr) * (c.n - 1))));
      const dt = $('gm-prof-d'); dt.setAttribute('cx', c.x(i)); dt.setAttribute('cy', c.y(c.P.y[i])); dt.setAttribute('visibility', 'visible');
      return { X: c.x(i), W: c.W, html: `지수가 <b class="text-white">${num(c.P.x[i])}</b> (${pct((c.P.x[i] / o.spot - 1) * 100)})이면 순감마 <b class="${c.P.y[i] >= 0 ? 'text-green-400' : 'text-red-400'}">${bn(c.P.y[i])}</b>` }; });
    hover('gm-hist', 'gm-hist-tip', f => { const c = CH.hist; if (!c) return null; const i = Math.max(0, Math.min(c.n - 1, Math.floor((f * c.W - c.pl) / c.step)));
      return { X: c.x(i), W: c.W, html: `${c.d[i]} · 순감마 <b class="${c.g[i] >= 0 ? 'text-green-400' : 'text-red-400'}">${bn(c.g[i])}</b> · 지수 ${num(c.px[i])} · 전환 ${num(c.fl[i])}` }; });
    const hs = $('gm-hist'); if (hs) { let raf = 0; hs.onwheel = e => { e.preventDefault(); const N = o.hist.d.length;
      DAYS = Math.max(5, Math.min(Math.max(N, 5), DAYS * Math.pow(1.0015, Math.max(-300, Math.min(300, e.deltaY)))));
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; $('gm-hist-box').innerHTML = histChart(o); wire(o); }); }; }
  }

  window.gmSet = (k, v) => { if (k === 'key') KEY = v; else EXP = v; window.renderGamma(); };
  window.renderGamma = function () {
    const root = $('gamma-root'); if (!root) return;
    const D = typeof DATA !== 'undefined' && DATA && DATA.gamma;
    if (!D || (!D.spx && !D.ndx)) { root.innerHTML = '<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5 text-slate-400">감마 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.</div>'; return; }
    if (!D[KEY]) KEY = D.spx ? 'spx' : 'ndx';
    const o = D[KEY], [nm, src] = NAMES[KEY], pos = o.net >= 0;
    const btn = (k, v, lab, on) => `<button onclick="gmSet('${k}','${v}')" class="px-3 py-1.5 rounded-lg text-xs font-semibold ${on ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-white'}">${lab}</button>`;
    const kpi = (l, v, sub, cls = 'text-white') => `<div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-[11px] text-slate-400">${l}</div><div class="font-mono text-2xl font-bold mt-0.5 ${cls}">${v}</div><div class="text-[11px] text-slate-500 mt-0.5">${sub}</div></div>`;
    const tot = Math.abs(o.byDte.d1) + Math.abs(o.byDte.d7) + Math.abs(o.byDte.d30) + Math.abs(o.byDte.rest) || 1;
    const share = k => `${Math.round(Math.abs(o.byDte[k]) / tot * 100)}%`;
    const read = pos
      ? `현재 <b class="text-green-400">양(+)의 감마</b>입니다. 딜러가 지수가 오르면 팔고 내리면 사는 쪽으로 헤지한다고 보는 구간이라, 변동성이 눌리기 쉽습니다.${isNum(o.flipPct) ? ` 지수가 <b>${num(o.flip)}</b>(${pct(o.flipPct)}) 아래로 내려가면 음(−)의 감마로 바뀌는 것으로 계산됩니다.` : ''}`
      : `현재 <b class="text-red-400">음(−)의 감마</b>입니다. 딜러가 지수가 내리면 팔고 오르면 사는 쪽으로 헤지한다고 보는 구간이라, 움직임이 커지기 쉽습니다.${isNum(o.flipPct) ? ` 지수가 <b>${num(o.flip)}</b>(${pct(o.flipPct)}) 위로 올라가면 양(+)의 감마로 바뀌는 것으로 계산됩니다.` : ''}`;
    const tip = id => `<div id="${id}" class="hidden absolute top-1 pointer-events-none bg-slate-950/95 border border-slate-700 rounded-lg px-2.5 py-1.5 text-[11px] text-slate-300 whitespace-nowrap z-10"></div>`;
    const card = (title, sub, body, right = '') => `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5"><div class="flex flex-wrap items-center justify-between gap-2"><div><div class="text-sm font-bold text-white">${title}</div><div class="text-[11px] text-slate-500 mt-0.5">${sub}</div></div>${right}</div><div class="mt-3 relative">${body}</div></div>`;
    const nH = o.hist ? o.hist.d.length : 0;
    root.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        <div class="flex flex-wrap items-center justify-between gap-2"><div class="flex items-center gap-2"><h3 class="text-base font-bold text-white">Market Gamma (딜러 감마 노출 추정)</h3>${typeof methBtn === 'function' ? methBtn('gamma') : ''}</div>
          <div class="flex gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1">${['spx', 'ndx'].filter(k => D[k]).map(k => btn('key', k, NAMES[k][0], k === KEY)).join('')}</div></div>
        <div class="text-[12px] text-slate-400 mt-2">${nm} · ${src} · ${esc(D.asOf)} 미결제약정 기준(하루 한 번 갱신) · 지수 ${num(o.spot)}</div>
        <div class="text-[13px] text-slate-300 mt-3 leading-relaxed">${read}</div>
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-2 mt-3">
          ${kpi('순감마 (지수 1% 움직임당)', bn(o.net, 1), `콜 ${bn(o.callG, 1)} · 풋 ${bn(o.putG, 1)}`, pos ? 'text-green-400' : 'text-red-400')}
          ${kpi('감마 전환 가격', num(o.flip), isNum(o.flipPct) ? `현재가 대비 ${pct(o.flipPct)}` : '±10% 안에서 전환 없음')}
          ${kpi('콜 벽', num(o.callWall), `${pct(o.callWallPct)} · 현재가 위 콜 감마 최대`)}
          ${kpi('풋 벽', num(o.putWall), `${pct(o.putWallPct)} · 현재가 아래 풋 감마 최대`)}
        </div>
        ${o.topStrike ? `<div class="text-[12px] text-slate-400 mt-2">최대 집중 행사가 <b class="text-white font-mono">${num(o.topStrike.k)}</b> (${pct(o.topStrike.pct)}) · ±10% 안 감마의 ${Math.round(o.topStrike.share)}% · 콜 ${bn(o.topStrike.c, 1)} / 풋 ${bn(o.topStrike.p, 1)}${o.topStrike.exp ? ` · 그중 <b class="text-slate-200">${esc(o.topStrike.exp)} 만기</b>가 ${Math.round(o.topStrike.expShare)}%${o.topStrike.expShare >= 50 ? ' <span class="text-amber-300">(만기 지나면 크게 줄어듦)</span>' : ''}` : ''}</div>` : ''}
        <div class="text-[11px] text-slate-500 mt-2">만기별 비중(감마 절대값 기준): 0~1일 ${share('d1')} · 2~7일 ${share('d7')} · 8~30일 ${share('d30')} · 30일 초과 ${share('rest')}</div>
        <details class="mt-3 text-[12px] text-slate-400"><summary class="cursor-pointer text-slate-300">이 화면 읽는 법</summary>
          <div class="mt-2 space-y-1.5 leading-relaxed">
            <div><b class="text-slate-200">순감마</b>: 지수가 1% 움직일 때 옵션 딜러가 헤지를 위해 사고팔아야 하는 것으로 추정되는 금액입니다. <span class="text-green-400">+</span>면 오를 때 팔고 내릴 때 사서 움직임을 줄이는 쪽, <span class="text-red-400">−</span>면 같은 방향으로 따라가서 움직임을 키우는 쪽입니다.</div>
            <div><b class="text-slate-200">감마 전환 가격</b>: 지수가 그 가격으로 움직이면 순감마가 0이 되는 지점입니다. 그 아래에서는 변동성이 커지기 쉬운 구간으로 봅니다.</div>
            <div><b class="text-slate-200">콜 벽 · 풋 벽</b>: 현재가 <b>위</b>에서 콜 감마가 가장 큰 행사가(저항 후보), 현재가 <b>아래</b>에서 풋 감마가 가장 큰 행사가(지지 후보)입니다. 만기 무렵 가격이 붙는 자리로도 봅니다.</div>
            <div><b class="text-slate-200">최대 집중 행사가</b>: 위·아래와 관계없이 콜+풋 감마가 가장 많이 쌓인 행사가입니다. 한 만기에 몰려 있으면 그 만기가 지난 뒤 지형이 크게 바뀝니다. 박스 스프레드처럼 감마가 서로 상쇄되는 거래가 섞이면 실제보다 크게 계산될 수 있습니다.</div>
            <div><b class="text-slate-200">가정</b>: 딜러가 콜은 사고 풋은 판 상태라고 가정합니다(SqueezeMetrics 방식). 실제 포지션은 공개되지 않아 틀릴 수 있고, 미결제약정은 전날 기준이라 장중 0DTE 흐름은 반영되지 않습니다.</div>
          </div></details>
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-3 gap-4">
      ${card('① 행사가별 감마 (현재가 ±10%)', `초록 = 콜(+), 빨강 = 풋(−) · 실선 = 현재가, 점선 = 감마 전환 가격 · 행사가 ${o.step}pt 단위로 묶음`, barsChart(o) + tip('gm-bars-tip'), `<div class="flex gap-1 bg-slate-900 border border-slate-800 rounded-lg p-1">${EXPS.map(([k, l]) => btn('exp', k, l, k === EXP)).join('')}</div>`)}
      ${card('② 지수가 움직이면 순감마는 어떻게 바뀌나', '지수가 가로축 가격으로 움직였다고 가정하고 다시 계산(변동성·만기는 고정) · 0선을 지나는 곳이 감마 전환 가격', profChart(o) + tip('gm-prof-tip'))}
      ${card('③ 순감마 추이', nH > 1 ? `위: 순감마 막대 · 아래: <span class="text-blue-400">지수</span>와 감마 전환 가격(점선) · 매일 빌드 때 한 점씩 쌓임(${nH}일치) · 차트 위에서 스크롤 ↓ 기간 늘리기 · ↑ 줄이기` : '과거 미결제약정은 무료로 구할 수 없어, 화면을 만든 날부터 매일 한 점씩 쌓입니다.', `<div id="gm-hist-box">${histChart(o)}</div>` + tip('gm-hist-tip'))}
      </div>
      <div class="text-[11px] text-slate-500">데이터: Yahoo Finance 옵션 체인(미결제약정·호가) · 감마는 Black-Scholes로 직접 계산(IV는 옵션 가격으로 다시 구함) · ${(o.legs || []).map(l => `${esc(l.sym)} ${l.expiries}개 만기 · ${l.contracts.toLocaleString()}개 행사가 · OI ${l.oi.toLocaleString()}`).join(' / ')} · 금액 규모는 계산 방식(만기 범위·가정)에 따라 서비스마다 몇 배씩 다르게 나옵니다. <b>부호(+/−)·전환 가격·벽 위치와 이 화면 안에서의 변화</b> 위주로 보세요. 추정치이며 투자 판단의 근거로 단독 사용하지 마세요.</div>`;
    wire(o);
  };
})();
