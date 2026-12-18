// 00-5 Projected CTA Flows — cta.py 결과(DATA.cta) 렌더링
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const isNum = v => typeof v === 'number' && isFinite(v);
  const bn = v => !isNum(v) ? '-' : `${v >= 0 ? '+' : '−'}$${Math.abs(v).toFixed(1)}bn`;
  const bnPlain = v => !isNum(v) ? '-' : `${v < 0 ? '−' : ''}$${Math.abs(v).toFixed(1)}bn`;
  const col = v => !isNum(v) ? 'text-slate-500' : v > 0.05 ? 'text-lime-300' : v < -0.05 ? 'text-rose-300' : 'text-slate-300';
  const fmtPx = v => !isNum(v) ? '-' : v >= 1000 ? v.toLocaleString(undefined, { maximumFractionDigits: 0 }) : v.toFixed(v < 20 ? 3 : 2);
  const sigChip = v => { const c = v > 0.33 ? '#22c55e' : v > 0 ? '#86efac' : v > -0.33 ? '#fca5a5' : '#ef4444';
    return `<span class="inline-block w-12 text-center rounded font-mono text-[11px] py-0.5" style="background:${c}22;color:${c}">${v > 0 ? '+' : ''}${v.toFixed(2)}</span>`; };
  let CTA_SEL = '^GSPC', COT_SEL = 'ES';

  function lineChart(series, opt = {}) {
    const W = 900, H = opt.h || 220, pl = 54, pr = 14, pt = 10, pb = 22, d = series[0].d, n = d.length;
    const all = series.flatMap(s => s.v.filter(isNum)); if (!all.length) return '';
    let lo = Math.min(...all), hi = Math.max(...all); if (opt.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); } const pad = (hi - lo) * 0.06 || 1; lo -= pad; hi += pad; if (isNum(opt.lo)) lo = opt.lo; if (isNum(opt.hi)) hi = opt.hi;
    const x = i => pl + i * (W - pl - pr) / Math.max(1, n - 1), y = v => pt + (hi - v) / (hi - lo) * (H - pt - pb);
    const grid = [0, 0.5, 1].map(f => { const v = lo + f * (hi - lo); return `<line x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}" stroke="#1e293b"/><text x="${pl - 6}" y="${y(v) + 3}" text-anchor="end" font-size="10" fill="#64748b">${opt.fmt ? opt.fmt(v) : v.toFixed(0)}</text>`; }).join('');
    const zero = opt.zero ? `<line x1="${pl}" x2="${W - pr}" y1="${y(0)}" y2="${y(0)}" stroke="#475569" stroke-dasharray="3 3"/>` : '';
    const lines = series.map(s => `<polyline points="${s.v.map((v, i) => isNum(v) ? `${x(i).toFixed(1)},${y(v).toFixed(1)}` : null).filter(Boolean).join(' ')}" fill="none" stroke="${s.c}" stroke-width="${s.w || 1.5}" ${s.dash ? 'stroke-dasharray="4 3"' : ''}/>`).join('');
    const mons = []; let lm = ''; d.forEach((dd, i) => { const m = dd.slice(0, 7); if (m !== lm && +dd.slice(5, 7) % 3 === 1) mons.push(`<text x="${x(i)}" y="${H - 6}" font-size="10" fill="#64748b">${dd.slice(2, 7).replace('-', '.')}</text>`); lm = m; });
    const hov = d.map((dd, i) => i % 3 ? '' : `<rect x="${x(i) - 2}" y="${pt}" width="${Math.max(3, (W - pl - pr) / n * 3)}" height="${H - pt - pb}" fill="transparent"><title>${dd}\n${series.map(s => `${s.name}: ${isNum(s.v[i]) ? (opt.fmt ? opt.fmt(s.v[i]) : s.v[i]) : '-'}`).join('\n')}</title></rect>`).join('');
    return `<svg viewBox="0 0 ${W} ${H}" class="w-full">${grid}${zero}${lines}${mons.join('')}${hov}</svg>
      <div class="flex flex-wrap gap-4 text-[11px] text-slate-500">${series.map(s => `<span style="color:${s.c}">${s.dash ? '┅' : '━'} ${esc(s.name)}</span>`).join('')}</div>`;
  }

  function curveChart(a) {
    const W = 900, H = 230, pl = 54, pr = 14, pt = 12, pb = 26, C = a.curve, xs = C.map(c => c[0]), ys = C.map(c => c[1]);
    const lo = Math.min(...ys, 0), hi = Math.max(...ys, 0), pad = (hi - lo) * 0.08 || 1;
    const x = p => pl + (p + 10) / 20 * (W - pl - pr), y = v => pt + (hi + pad - v) / (hi - lo + 2 * pad) * (H - pt - pb);
    const pivots = Object.entries(a.pivots).map(([k, v]) => { const p = (v / a.px - 1) * 100; if (p < -10 || p > 10) return '';
      const lab = { p20: '단기', p120: '중기', p250: '장기' }[k];
      return `<line x1="${x(p)}" x2="${x(p)}" y1="${pt}" y2="${H - pb}" stroke="#f59e0b" stroke-dasharray="3 3"/><text x="${x(p) + 3}" y="${pt + 10}" font-size="10" fill="#f59e0b">${lab} ${fmtPx(v)}</text>`; }).join('');
    const bars = C.map(([p, v]) => `<rect x="${x(p) - 12}" y="${Math.min(y(v), y(0))}" width="24" height="${Math.abs(y(v) - y(0))}" fill="${v >= 0 ? '#22c55e' : '#ef4444'}" opacity="0.55"><title>내일 ${p > 0 ? '+' : ''}${p}% (${fmtPx(a.px * (1 + p / 100))}) → 노출 ${bnPlain(v)} · 지금 대비 ${bn(v - a.notional)}</title></rect>`).join('');
    const ticks = [-10, -5, 0, 5, 10].map(p => `<text x="${x(p)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="#64748b">${p > 0 ? '+' : ''}${p}% · ${fmtPx(a.px * (1 + p / 100))}</text>`).join('');
    const yt = [lo, 0, hi].map(v => `<text x="${pl - 6}" y="${y(v) + 3}" text-anchor="end" font-size="10" fill="#64748b">${v.toFixed(0)}</text>`).join('');
    return `<svg viewBox="0 0 ${W} ${H}" class="w-full"><line x1="${pl}" x2="${W - pr}" y1="${y(0)}" y2="${y(0)}" stroke="#475569"/><line x1="${pl}" x2="${W - pr}" y1="${y(a.notional)}" y2="${y(a.notional)}" stroke="#94a3b8" stroke-dasharray="2 4"/>${bars}${pivots}${ticks}${yt}</svg>
      <div class="text-[11px] text-slate-500">막대 = 내일 하루 이만큼 움직였을 때의 모델 노출(10억$) · 점선 = 현재 노출 · 주황 = 신호가 뒤집히는 트리거 레벨</div>`;
  }

  const SPD = [['20', '단기', '#f59e0b'], ['120', '중기', '#38bdf8'], ['250', '장기', '#a78bfa']];
  const PIV = { p20: '단기', p120: '중기', p250: '장기' };
  const card = (inner, cls = '') => `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5 ${cls}">${inner}</div>`;
  const head = (t, sub) => `<div class="flex flex-wrap items-baseline justify-between gap-2 mb-2"><div class="text-sm font-bold text-white">${t}</div>${sub ? `<div class="text-[11px] text-slate-500">${sub}</div>` : ''}</div>`;

  // 포지션 막대(−최대 ~ +최대)
  function posBar(v, max) {
    const f = Math.max(-1, Math.min(1, v / (max || 1))), w = Math.abs(f) * 50;
    return `<div class="relative h-2.5 w-28 bg-slate-800 rounded"><div class="absolute top-0 bottom-0 left-1/2 w-px bg-slate-500"></div>
      <div class="absolute top-0 bottom-0 rounded ${f >= 0 ? 'bg-lime-400/80' : 'bg-rose-400/80'}" style="${f >= 0 ? `left:50%;width:${w}%` : `right:50%;width:${w}%`}"></div></div>`;
  }
  // 최근 1년 범위 박스(최소~최대 선, 25~75% 상자, 현재 점) — GS 'Simulated Historical Net Length'
  function boxMini(b, now) {
    const lo = Math.min(b.min, now), hi = Math.max(b.max, now), r = hi - lo || 1, X = v => 4 + (v - lo) / r * 112;
    const z = lo < 0 && hi > 0 ? `<line x1="${X(0)}" x2="${X(0)}" y1="1" y2="13" stroke="#475569" stroke-dasharray="2 2"/>` : '';
    return `<svg width="120" height="14">${z}<line x1="${X(b.min)}" x2="${X(b.max)}" y1="7" y2="7" stroke="#64748b"/><rect x="${X(b.q25)}" y="3" width="${Math.max(1, X(b.q75) - X(b.q25))}" height="8" fill="#334155" stroke="#64748b"/><line x1="${X(b.med)}" x2="${X(b.med)}" y1="3" y2="11" stroke="#cbd5e1"/><circle cx="${X(now)}" cy="7" r="3.5" fill="${now >= 0 ? '#a3e635' : '#fb7185'}" stroke="#0f172a"/><title>최근 1년 최소 ${b.min} · 25% ${b.q25} · 중앙 ${b.med} · 75% ${b.q75} · 최대 ${b.max} · 현재 ${now} (10억$)</title></svg>`;
  }
  const dots = a => SPD.map(([h, l]) => { const v = a.sig[h]; const c = v > 0.15 ? '#a3e635' : v < -0.15 ? '#fb7185' : '#64748b';
    return `<span title="${l} ${v > 0 ? '+' : ''}${v.toFixed(2)}" class="inline-block w-3 h-3 rounded-full mx-0.5" style="background:${c}"></span>`; }).join('');
  const VIEW = { '추세 강화': ['text-lime-300', '현재 방향으로 더 쌓는 중'], '되돌림': ['text-amber-300', '포지션을 줄이는 쪽'], '유지': ['text-slate-300', '큰 변화 없음'], '중립': ['text-slate-400', '포지션 거의 없음'] };

  // 시나리오 막대(1주·1개월 × 5개) — GS 'Conditional Forecasts'
  function scenarioBars(A, spx) {
    const rows = [['up2', '강한 상승 +2σ'], ['up1', '상승 +1σ'], ['flat', '보합'], ['dn1', '하락 −1σ'], ['dn2', '강한 하락 −2σ']];
    const mx = Math.max(1, ...['w1', 'm1'].flatMap(k => rows.map(([s]) => Math.abs(A[k][s].global))));
    const cell = (k, sk) => { const v = A[k][sk].global, u = A[k][sk].us, w = Math.abs(v) / mx * 50, px = spx ? spx.flows[k][sk + 'Px'] : null;
      return `<td class="py-1.5 px-2"><div class="flex items-center gap-2"><div class="relative h-4 flex-1 bg-slate-900 rounded"><div class="absolute top-0 bottom-0 left-1/2 w-px bg-slate-600"></div>
        <div class="absolute top-0.5 bottom-0.5 rounded ${v >= 0 ? 'bg-lime-500/70' : 'bg-rose-500/70'}" style="${v >= 0 ? `left:50%;width:${w}%` : `right:50%;width:${w}%`}"></div></div>
        <div class="w-24 text-right font-mono"><div class="${col(v)} font-bold">${bn(v)}</div><div class="text-[10px] text-slate-500">미국 ${bn(u)}${px ? ` · S&P ${fmtPx(px)}` : ''}</div></div></div></td>`; };
    return `<table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal w-28">가격이 이렇게 가면</th><th class="text-left font-normal px-2">향후 1주 CTA 매매 (← 매도 · 매수 →)</th><th class="text-left font-normal px-2">향후 1개월</th></tr></thead>
      <tbody>${rows.map(([sk, l]) => `<tr class="border-t border-slate-800 ${sk === 'flat' ? 'bg-slate-800/30' : ''}"><td class="py-1.5 pr-2 text-slate-300">${l}</td>${cell('w1', sk)}${cell('m1', sk)}</tr>`).join('')}</tbody></table>`;
  }

  // S&P 트리거 지도: 최근 6개월 종가 + 트리거 3개 + 5거래일 예상 범위 — BofA 'Projected Paths with Trigger Levels'
  function triggerMap(a, hs) {
    const n = Math.min(126, hs.d.length), px = hs.px.slice(-n), d = hs.d.slice(-n), C = a.cone, W = 900, H = 260, pl = 56, pr = 96, pt = 12, pb = 22;
    const vals = [...px, ...C.bear, ...C.bull, ...Object.values(a.pivots)].filter(isNum), lo = Math.min(...vals) * 0.995, hi = Math.max(...vals) * 1.005;
    const N = n + 5, x = i => pl + i * (W - pl - pr) / (N - 1), y = v => pt + (hi - v) / (hi - lo) * (H - pt - pb);
    const line = (arr, off, c, w, dash) => `<polyline points="${arr.map((v, i) => `${x(i + off).toFixed(1)},${y(v).toFixed(1)}`).join(' ')}" fill="none" stroke="${c}" stroke-width="${w}" ${dash ? 'stroke-dasharray="4 3"' : ''}/>`;
    const last = n - 1, cone = `<polygon points="${[[last, a.px], ...C.bull.map((v, i) => [n + i, v])].map(([i, v]) => `${x(i)},${y(v)}`).join(' ')} ${[...C.bear.map((v, i) => [n + i, v])].reverse().map(([i, v]) => `${x(i)},${y(v)}`).join(' ')}" fill="#60a5fa" opacity="0.12"/>`;
    const cols = { p20: '#f59e0b', p120: '#38bdf8', p250: '#a78bfa' };
    const piv = Object.entries(a.pivots).map(([k, v]) => { const hit = a.inReach.includes(k);
      return `<line x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}" stroke="${cols[k]}" stroke-dasharray="5 4" stroke-width="${hit ? 1.8 : 1}"/><text x="${W - pr + 4}" y="${y(v) + 3}" font-size="10" fill="${cols[k]}">${PIV[k]} ${fmtPx(v)}${hit ? ' ◀' : ''}</text>`; }).join('');
    const yt = [lo, (lo + hi) / 2, hi].map(v => `<text x="${pl - 6}" y="${y(v) + 3}" text-anchor="end" font-size="10" fill="#64748b">${fmtPx(v)}</text>`).join('');
    const mons = []; let lm = ''; d.forEach((dd, i) => { const m = dd.slice(0, 7); if (m !== lm) mons.push(`<text x="${x(i)}" y="${H - 6}" font-size="10" fill="#64748b">${dd.slice(2, 7).replace('-', '.')}</text>`); lm = m; });
    return `<svg viewBox="0 0 ${W} ${H}" class="w-full">${yt}${cone}${piv}${line(px, 0, '#e2e8f0', 1.6)}${line([a.px, ...C.mid], last, '#93c5fd', 1.2, 1)}${line([a.px, ...C.bear], last, '#fb7185', 1, 1)}${line([a.px, ...C.bull], last, '#a3e635', 1, 1)}${mons.join('')}
      <text x="${x(n + 2)}" y="${pt + 10}" text-anchor="middle" font-size="10" fill="#93c5fd">5거래일</text></svg>
      <div class="flex flex-wrap gap-4 text-[11px] text-slate-500"><span style="color:#e2e8f0">━ 종가</span><span style="color:#fb7185">┅ 약세 경로(하위 2.5%)</span><span style="color:#93c5fd">┅ 중간</span><span style="color:#a3e635">┅ 강세 경로(상위 2.5%)</span><span>◀ = 이번 주 닿을 수 있는 트리거</span></div>`;
  }


  // ── 노무라식(근사) 5개 기간 모델: 기본 모델과 나란히 비교
  function stackChart(N) {   // 기간별 비중 이력(누적 영역)
    const d = N.d.slice(-252), n = d.length, W = 900, H = 170, pl = 40, pr = 14, pt = 8, pb = 22, hs = ['10', '21', '63', '126', '252'];
    const C = { '10': '#f472b6', '21': '#fb923c', '63': '#facc15', '126': '#4ade80', '252': '#60a5fa' };
    const x = i => pl + i * (W - pl - pr) / Math.max(1, n - 1), y = v => pt + (1 - v) * (H - pt - pb);
    let base = new Array(n).fill(0), areas = '';
    hs.forEach(h => { const w = N['w' + h].slice(-252), top = base.map((b, i) => b + (w[i] || 0));
      areas += `<polygon points="${top.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')} ${base.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).reverse().join(' ')}" fill="${C[h]}" fill-opacity=".55"/>`; base = top; });
    const grid = [0, 0.5, 1].map(v => `<line x1="${pl}" x2="${W - pr}" y1="${y(v)}" y2="${y(v)}" stroke="#1e293b"/><text x="${pl - 6}" y="${y(v) + 3}" text-anchor="end" font-size="10" fill="#64748b">${v * 100}%</text>`).join('');
    const mons = []; let lm = ''; d.forEach((dd, i) => { const m = dd.slice(0, 7); if (m !== lm && +dd.slice(5, 7) % 3 === 1) mons.push(`<text x="${x(i)}" y="${H - 6}" font-size="10" fill="#64748b">${dd.slice(2, 7).replace('-', '.')}</text>`); lm = m; });
    const hov = d.map((dd, i) => i % 3 ? '' : `<rect x="${x(i) - 2}" y="${pt}" width="${Math.max(3, (W - pl - pr) / n * 3)}" height="${H - pt - pb}" fill="transparent"><title>${dd}\n${hs.map(h => `${NOML[h]}: ${((N['w' + h][N.d.length - n + i] || 0) * 100).toFixed(0)}%`).join('\n')}</title></rect>`).join('');
    return `<svg viewBox="0 0 ${W} ${H}" class="w-full">${grid}${areas}${mons.join('')}${hov}</svg><div class="flex flex-wrap gap-4 text-[11px]">${hs.map(h => `<span style="color:${C[h]}">■ ${NOML[h]}</span>`).join('')}</div>`;
  }
  const NOML = { '10': '2주', '21': '1개월', '63': '3개월', '126': '6개월', '252': '12개월' };
  const pctTxt = v => !isNum(v) ? '-' : `${v > 0 ? '+' : ''}${Math.round(v)}% ${v >= 95 ? 'Max Long' : v <= -95 ? 'Max Short' : v > 0 ? 'Long' : v < 0 ? 'Short' : ''}`;
  function nomCard(D) {
    const N = D.nom; if (!N) return '';
    const spx = D.assets.find(a => a.sym === '^GSPC'), sn = spx?.nom;
    const hsIds = (N.horizons || [10, 21, 63, 126, 252]).map(String);
    const winRows = sn ? hsIds.map(h => { const w = sn.w[h], g = sn.g[h], t = sn.trig[h], ds = sn.dist[h], big = sn.top.h === h;
      return `<tr class="border-t border-slate-800/70 ${big ? 'bg-amber-500/5' : ''}"><td class="py-1.5 pr-2 text-slate-200">${NOML[h]} <span class="text-[10px] text-slate-500">(${h}일)</span>${big ? ' <span class="text-[10px] text-amber-300">← 가장 큰 비중</span>' : ''}</td>
        <td class="px-2"><div class="flex items-center gap-2"><div class="w-24 h-1.5 bg-slate-800 rounded overflow-hidden"><div class="h-full bg-amber-400" style="width:${(w * 100).toFixed(0)}%"></div></div><span class="font-mono">${(w * 100).toFixed(0)}%</span></div></td>
        <td class="px-2 text-center"><span class="px-2 py-0.5 rounded text-[11px] font-bold ${g > 0 ? 'bg-lime-500/15 text-lime-300' : 'bg-rose-500/15 text-rose-300'}">${g > 0 ? '롱' : '숏'}</span></td>
        <td class="px-2 text-right font-mono">${fmtPx(t)}</td><td class="px-2 text-right font-mono ${Math.abs(ds) < 2 ? 'text-amber-300 font-bold' : 'text-slate-400'}">${ds > 0 ? '−' : '+'}${Math.abs(ds).toFixed(1)}%</td>
        <td class="px-2 text-right font-mono text-slate-400">${g > 0 ? '−' : '+'}${(2 * w * 100).toFixed(0)}%p</td></tr>`; }).join('') : '';
    const rowsAll = D.assets.filter(a => a.nom).map(a => `<tr class="border-t border-slate-800/70"><td class="py-1.5 pr-2 text-slate-200">${esc(a.name)}</td>
        <td class="px-2 text-right font-mono ${col(a.S)}">${pctTxt(a.S * 100)}</td><td class="px-2 text-right font-mono ${col(a.nom.S)}">${pctTxt(a.nom.pct)}</td>
        <td class="px-2 text-right font-mono ${col(a.notional)}">${bnPlain(a.notional)}</td><td class="px-2 text-right font-mono ${col(a.nom.notional)}">${bnPlain(a.nom.notional)}</td>
        <td class="px-2 text-right font-mono ${col(a.nom.flows.w1.flat)}">${bn(a.nom.flows.w1.flat)}</td>
        <td class="px-2 text-right text-slate-300">${NOML[a.nom.top.h]} ${(a.nom.top.w * 100).toFixed(0)}%</td>
        <td class="px-2 text-center">${Math.sign(a.S) === Math.sign(a.nom.S) || Math.abs(a.S) < 0.1 ? '<span class="text-slate-500">같음</span>' : '<span class="text-amber-300 font-bold">반대</span>'}</td></tr>`).join('');
    const T = D.total, H = N.spx;
    const cmp = H ? lineChart([{ name: '노무라식(근사) 신호', v: H.S.slice(-252).map(v => v * 100), c: '#fbbf24', w: 1.8 }, { name: '기본 모델 신호', v: H.base.slice(-252).map(v => v * 100), c: '#60a5fa', w: 1.4 }].map(x => ({ ...x, d: H.d.slice(-252) })), { zero: 1, lo: -105, hi: 105, fmt: v => v.toFixed(0) + '%', h: 200 }) : '';
    return card(`<div class="flex flex-wrap items-center justify-between gap-2"><div class="flex items-center gap-2"><h3 class="text-base font-bold text-white">노무라식 5개 기간 모델 <span class="text-amber-300">(근사)</span> · 기본 모델과 비교</h3>${typeof methBtn === 'function' ? methBtn('ctanom') : ''}</div>
        <span class="text-[11px] text-slate-500">Nomura QIS 공개 설명으로 재구성 · 노무라 공식 수치 아님</span></div>
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-2 mt-3">
        ${[['S&P 500 신호', pctTxt(sn?.pct), `기본 모델 ${pctTxt(spx ? spx.S * 100 : null)}`, col(sn?.S)],
           ['글로벌 주식 포지션', bnPlain(N.global), `기본 모델 ${bnPlain(T.global)}`, col(N.global)],
           ['가장 큰 비중 기간 (S&P)', sn ? `${NOML[sn.top.h]} ${(sn.top.w * 100).toFixed(0)}%` : '-', '이 기간 신호가 뒤집히면 포지션이 가장 크게 바뀜', 'text-amber-300'],
           ['가격 그대로면 1주 (글로벌)', bn(N.w1.flat), `±1σ: ${bn(N.w1.up1)} / ${bn(N.w1.dn1)}`, col(N.w1.flat)]].map(([l, v, sub, c]) => `<div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-[11px] text-slate-400">${l}</div><div class="font-mono text-xl font-bold mt-1 ${c || ''}">${v}</div><div class="text-[11px] text-slate-500 mt-0.5">${sub}</div></div>`).join('')}
      </div>
      ${sn ? `<div class="mt-4 text-[12px] font-bold text-slate-200">S&P 500 · 기간별 신호·비중·트리거</div><div class="overflow-x-auto"><table class="w-full text-xs mt-1"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">기간</th><th class="text-left font-normal px-2">비중</th><th class="text-center font-normal px-2">신호</th><th class="text-right font-normal px-2">트리거(내일 종가 기준)</th><th class="text-right font-normal px-2">트리거까지</th><th class="text-right font-normal px-2">뒤집히면 신호 변화</th></tr></thead><tbody>${winRows}</tbody></table></div>
        <div class="text-[10px] text-slate-500 mt-1">트리거 = 내일 종가가 이 값(h거래일 전 종가)을 넘거나 밑돌면 그 기간 신호가 바뀝니다. 노란 글씨 = 2% 안. "뒤집히면 신호 변화" = 그 기간이 반대로 바뀔 때 전체 신호(−100~+100%)가 움직이는 폭(비중 × 2).</div>` : ''}
      ${cmp ? `<div class="mt-4 text-[12px] font-bold text-slate-200">S&P 500 신호 비교 (최근 1년, −100% ~ +100%)</div>${cmp}` : ''}
      ${H ? `<div class="mt-4 text-[12px] font-bold text-slate-200">S&P 500 · 기간별 비중 변화 (최근 1년)</div><div class="text-[11px] text-slate-500 mb-1">최근 1년 동안 잘 맞은 기간일수록 비중이 커집니다 — 노무라가 말한 "3개월 창 57.8%", "1년 창 약 62%" 같은 쏠림을 흉내 낸 것</div>${stackChart(H)}` : ''}
      <div class="mt-4 text-[12px] font-bold text-slate-200">지수별 비교</div><div class="overflow-x-auto"><table class="w-full text-xs mt-1"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">지수</th><th class="text-right font-normal px-2">기본 신호</th><th class="text-right font-normal px-2">노무라식 신호</th><th class="text-right font-normal px-2">기본 포지션</th><th class="text-right font-normal px-2">노무라식 포지션</th><th class="text-right font-normal px-2">노무라식 보합 1주</th><th class="text-right font-normal px-2">가장 큰 비중</th><th class="text-center font-normal px-2">방향</th></tr></thead><tbody>${rowsAll}</tbody></table></div>
      <details class="mt-3 text-[12px] text-slate-300 bg-slate-900/40 border border-slate-800 rounded-xl px-4 py-2"><summary class="cursor-pointer text-slate-400">두 모델은 무엇이 다른가</summary>
        <ul class="list-disc ml-5 mt-2 space-y-1"><li><b>기본 모델</b>: 20·120·250일 세 기간, 같은 비중, 이동평균 대비 거리에 따라 부드럽게 변하는 신호(−1~+1).</li>
        <li><b>노무라식(근사)</b>: 2주·1·3·6·12개월 다섯 기간, 기간마다 <b>롱(+1)/숏(−1)</b>, 기간별 비중은 최근 1년 성과에 따라 매일 바뀜. 그래서 비중이 큰 기간 하나가 뒤집히면 신호가 계단식으로 크게 움직입니다(예: 12개월 비중 62%가 뒤집히면 +100% → −24%).</li>
        <li>둘 다 크기는 변동성에 반비례(변동성 타깃)하고 같은 AUM 가정을 씁니다. 두 모델이 같은 방향이면 신호의 신뢰도가 높고, "반대"면 기간 구성에 따라 해석이 갈리는 구간입니다.</li></ul></details>`);
  }
  window.renderCTA = function () {
    const root = $('cta-root'); if (!root) return;
    const D = (typeof DATA !== 'undefined' && DATA) ? DATA.cta : null;
    if (!D) { root.innerHTML = card('<div class="text-slate-400">CTA 모델 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.</div>'); return; }
    const T = D.total, A = D.agg, sel = D.assets.find(a => a.sym === CTA_SEL) || D.assets[0], spx = D.assets.find(a => a.sym === '^GSPC');
    const hs = D.hist?.spx, hg = D.hist?.global, newSchema = !!(spx && spx.cone);

    // ① 한 줄 요약
    const share = T.globalMax ? T.global / T.globalMax : 0;
    const stance = Math.abs(share) < 0.15 ? '중립에 가까운' : share > 0 ? (share > 0.6 ? '강한 순매수(롱)' : '순매수(롱)') : (share < -0.6 ? '강한 순매도(숏)' : '순매도(숏)');
    const f1 = A.w1.flat.global, u1 = A.m1.up1.global, d1 = A.m1.dn1.global;
    const ratio = Math.abs(d1) > 0.1 ? Math.abs(u1 / d1) : null;
    const skew = !isNum(ratio) ? '' : ratio > 1.3 ? `오르면 살 돈이 떨어지면 팔 돈보다 약 ${ratio.toFixed(1)}배 많아 <b class="text-lime-300">상승 쪽으로 기운</b> 구조` : ratio < 0.77 ? `떨어지면 팔 돈이 오르면 살 돈보다 약 ${(1 / ratio).toFixed(1)}배 많아 <b class="text-rose-300">하락 쪽으로 기운</b> 구조` : '오를 때 매수와 떨어질 때 매도가 비슷한 <b>대칭</b> 구조';
    const nr = spx && spx.nearest;
    const summary = `CTA는 지금 글로벌 주식을 <b class="${col(T.global)}">${bnPlain(T.global)}</b> 들고 있는 <b>${stance}</b> 상태로 추정됩니다${isNum(T.pctile5y) ? ` (최근 5년 중 하위 ${T.pctile5y}% 위치)` : ''}.
      ${Math.abs(f1) < 0.5 ? '가격이 1주일 그대로면 매매는 거의 없고' : `가격이 1주일 그대로면 <b class="${col(f1)}">${bn(f1)}</b>를 ${f1 >= 0 ? '사고' : '팔고'}`}, 1개월 기준으로는 ${skew}입니다.
      ${nr ? `S&P 500의 가장 가까운 트리거는 <b class="text-amber-300">${PIV[nr.k]} ${fmtPx(nr.px)}</b> (현재가 대비 ${(-nr.dist) > 0 ? '+' : ''}${(-nr.dist).toFixed(1)}% 지점)${spx.inReach.length ? `이며, 이번 주 예상 범위 안에 <b>${spx.inReach.map(k => PIV[k]).join('·')}</b> 트리거가 있습니다` : '이며, 이번 주 예상 범위 안에는 트리거가 없습니다'}.` : ''}`;

    const kpi = (l, v, sub, extra = '') => `<div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-[11px] text-slate-400">${l}</div><div class="font-mono text-2xl font-bold mt-1 ${extra}">${v}</div><div class="text-[11px] text-slate-500 mt-0.5">${sub || ''}</div></div>`;
    const pctBar = isNum(T.pctile5y) ? `<div class="mt-1.5 h-1.5 bg-slate-800 rounded relative"><div class="absolute -top-0.5 w-1.5 h-2.5 rounded bg-amber-300" style="left:calc(${T.pctile5y}% - 3px)"></div></div><div class="flex justify-between text-[9px] text-slate-600"><span>5년 최저</span><span>최고</span></div>` : '';
    const how = `<details class="mt-3 text-[12px] text-slate-300 bg-slate-900/40 border border-slate-800 rounded-xl px-4 py-2"><summary class="cursor-pointer text-slate-400">이 화면 읽는 법 (3단계)</summary>
      <ol class="list-decimal ml-5 mt-2 space-y-1">
        <li><b>지금 얼마나 들고 있나</b> — 추세추종 펀드(CTA)는 가격이 이동평균 위에 있으면 사고 아래면 팝니다. 단기(20일)·중기(120일)·장기(250일) 세 속도의 신호를 합쳐 포지션을 추정합니다. 세 속도가 같은 방향일수록(●●●) 포지션이 크고 한꺼번에 움직입니다.</li>
        <li><b>가격이 움직이면 얼마를 사고팔까</b> — 시나리오 표는 앞으로 1주·1개월 동안 가격이 보합/±1σ/±2σ로 움직일 때 모델이 바꿀 포지션 크기입니다. 가격이 그대로여도 이동평균이 따라오면서 매매가 생깁니다.</li>
        <li><b>어디서 방향이 바뀌나</b> — 트리거는 내일 종가가 이 값을 넘거나 밑돌면 그 속도의 신호가 뒤집히는 가격입니다. 파란 범위(5거래일 예상 범위) 안에 있는 트리거가 이번 주에 실제로 건드려질 수 있는 레벨입니다.</li>
      </ol><div class="text-[11px] text-slate-500 mt-2">GS·BofA·UBS·SG 등 증권사 CTA 모델과 같은 원리(추세 신호 × 변동성 타깃 × 시나리오)로 만든 <b>추정치</b>이며, 실제 펀드 포지션 데이터가 아닙니다.</div></details>`;

    const top = card(`<div class="flex flex-wrap items-center justify-between gap-2"><div class="flex items-center gap-2"><h3 class="text-base font-bold text-white">Projected CTA Flows</h3>${typeof methBtn === 'function' ? methBtn('cta') : ''}</div>
        <span class="text-[11px] text-slate-500">${esc(D.asOf)} 종가 기준 · <b class="text-amber-300">모델 추정치</b></span></div>
      <div class="mt-3 text-[13px] leading-relaxed text-slate-200 bg-blue-950/30 border border-blue-900/50 rounded-xl px-4 py-3">${summary}</div>
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-2 mt-3">
        ${kpi('① 지금 포지션 (글로벌 주식)', bnPlain(T.global), `${stance} · 미국 ${bnPlain(T.us)}${pctBar}`, col(T.global))}
        ${kpi('② 최근 실제로 한 매매(모델)', bn(T.chg1w), `지난 1주 · 지난 1개월 ${bn(T.chg1m)}`, col(T.chg1w))}
        ${kpi('③ 가격이 그대로면 (1주)', bn(f1), `미국 ${bn(A.w1.flat.us)} · 이동평균이 따라오며 생기는 매매`, col(f1))}
        ${kpi('④ S&P 500 가장 가까운 트리거', nr ? fmtPx(nr.px) : '-', nr ? `${PIV[nr.k]} · 현재 ${fmtPx(spx.px)} 대비 ${(-nr.dist) > 0 ? '+' : ''}${(-nr.dist).toFixed(1)}%` : '', 'text-amber-300')}
      </div>${how}`);

    const scen = card(head('시나리오별 예상 CTA 매매 (글로벌 주식)', spx ? `1σ ≈ S&P 기준 1주 ${spx.flows.w1.sigma}% · 1개월 ${spx.flows.m1.sigma}% · 기간 동안 일정하게 움직인다고 가정` : '') + scenarioBars(A, spx));

    const tmap = newSchema && hs ? card(head('S&P 500 트리거 지도', '최근 6개월 종가 · 트리거 3개 · 앞으로 5거래일 예상 범위(과거 5일 움직임 분포 × 현재 변동성)') + triggerMap(spx, hs)) : '';

    const prow = a => { const v = VIEW[a.view] || ['text-slate-400', ''];
      return `<tr class="border-t border-slate-800 cursor-pointer hover:bg-slate-800/40 ${a.sym === sel.sym ? 'bg-blue-950/40' : ''}" onclick="ctaPick('${a.sym}')">
      <td class="py-1.5 pr-2"><div class="text-slate-200">${esc(a.name)}</div><div class="text-[10px] text-slate-500">${fmtPx(a.px)} <span class="${col(a.chg1d)}">${a.chg1d > 0 ? '+' : ''}${a.chg1d}%</span></div></td>
      <td class="px-2"><div class="flex items-center gap-2">${posBar(a.notional, a.max)}<span class="font-mono ${col(a.notional)}">${bnPlain(a.notional)}</span></div></td>
      <td class="px-2">${a.box1y ? boxMini(a.box1y, a.notional) + `<div class="text-[10px] text-slate-500">1년 중 ${a.pct1y}% 위치</div>` : '-'}</td>
      <td class="text-center whitespace-nowrap px-2">${dots(a)}<div class="text-[10px] text-slate-500">${isNum(a.agree) ? `${a.agree}/3 같은 방향` : ''}</div></td>
      <td class="text-right font-mono px-2 ${col(a.real?.w1)}">${a.real ? bn(a.real.w1) : '-'}</td>
      <td class="text-right font-mono px-2"><div class="${col(a.flows.w1.flat)}">${bn(a.flows.w1.flat)}</div>${a.flatDecomp ? `<div class="text-[10px] text-slate-500" title="신호 변화로 생기는 부분 / 변동성 변화로 생기는 부분">신호 ${bn(a.flatDecomp.sig)} · 변동성 ${bn(a.flatDecomp.vol)}</div>` : ''}</td>
      <td class="px-2"><div class="${v[0]} font-semibold">${esc(a.view || '-')}</div><div class="text-[10px] text-slate-500">${v[1]}</div></td>
      <td class="text-right font-mono px-2">${a.nearest ? `<div class="text-amber-300">${fmtPx(a.nearest.px)}</div><div class="text-[10px] text-slate-500">${PIV[a.nearest.k]} · ${(-a.nearest.dist) > 0 ? '+' : ''}${(-a.nearest.dist).toFixed(1)}%${a.inReach?.length ? ' · 이번 주 범위 안' : ''}</div>` : '-'}</td></tr>`; };
    const tbl = card(head('지수별 CTA 포지션 한눈에 보기', '행을 누르면 아래 차트가 그 지수로 바뀝니다') + `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500">
      <th class="text-left font-normal">지수</th><th class="text-left font-normal px-2">포지션 (← 숏 · 롱 →)</th><th class="text-left font-normal px-2">최근 1년 범위 속 위치</th><th class="text-center font-normal px-2">단·중·장 신호</th>
      <th class="text-right font-normal px-2">지난 1주 매매</th><th class="text-right font-normal px-2">보합 시 1주 예상</th><th class="text-left font-normal px-2">판정</th><th class="text-right font-normal px-2">가장 가까운 트리거</th></tr></thead>
      <tbody>${D.assets.map(prow).join('')}</tbody></table></div>
      <div class="text-[10px] text-slate-500 mt-2">● 초록 = 상승 추세 · 빨강 = 하락 추세 · 회색 = 중립 · 판정: <b>추세 강화</b> = 이미 든 방향으로 더 사거나(팔거나) 하는 중(UBS가 선호하는 '모멘텀 동행' 신호) · <b>되돌림</b> = 포지션을 줄이는 중 · 트리거 %는 그 가격까지 가야 하는 거리</div>`);

    const spdChart = hs && hs.n20 ? card(head('S&P 500 · 속도별 모델 포지션 (최근 1년, 10억$)', '세 선이 같은 쪽에 몰려 있을수록 한꺼번에 사고팔 위험이 큼 (BofA 방식)') +
      lineChart([...SPD.map(([h, l, c]) => ({ name: `${l}(${h}일)`, v: hs[`n${h}`].slice(-252), c, w: 1.2 })), { name: '합계', v: hs.n.slice(-252), c: '#e2e8f0', w: 2 }].map(x => ({ ...x, d: hs.d.slice(-252) })), { zero: 1, fmt: v => v.toFixed(0) })) : '';

    const curve = card(head(`${esc(sel.name)} · 내일 하루 가격이 움직이면 포지션은?`, '트리거 근처에서 막대 높이가 급변') + curveChart(sel));
    const gl = hg ? card(head('모델 주식 포지션 추이 (최근 2년, 10억$)') + lineChart([{ name: '글로벌', v: hg.n, d: hg.d, c: '#60a5fa' }, { name: '미국', v: hg.us, d: hg.d, c: '#f472b6' }].map(s => ({ ...s, d: hg.d })), { zero: 1, fmt: v => v.toFixed(0) })) : '';
    const xrow = a => `<tr class="border-t border-slate-800"><td class="py-1.5 pr-2 text-slate-200">${esc(a.name)}</td><td class="text-right font-mono text-white">${fmtPx(a.px)}</td>
      <td class="text-center whitespace-nowrap">${dots(a)}</td>
      ${['p20', 'p120', 'p250'].map(k => `<td class="text-right font-mono"><div class="text-slate-300">${fmtPx(a.pivots[k])}</div><div class="text-[10px] ${a.dist[k] >= 0 ? 'text-lime-300' : 'text-rose-300'}">${(-a.dist[k]) > 0 ? '+' : ''}${(-a.dist[k]).toFixed(1)}%</div></td>`).join('')}
      <td class="text-right font-mono ${a.S > 0.33 ? 'text-lime-300' : a.S < -0.33 ? 'text-rose-300' : 'text-slate-300'}">${a.S > 0.33 ? '롱' : a.S < -0.33 ? '숏' : '중립'} ${Math.round(a.S * 100)}%</td></tr>`;
    const cross = card(head('다른 자산 추세 신호', '참고용 · 금액은 계산하지 않음 · 트리거 % = 그 가격까지 거리') + `<div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">자산</th><th class="text-right font-normal">종가</th><th class="text-center font-normal">단·중·장</th><th class="text-right font-normal">단기 트리거</th><th class="text-right font-normal">중기</th><th class="text-right font-normal">장기</th><th class="text-right font-normal">종합</th></tr></thead><tbody>${(D.cross || []).map(xrow).join('')}</tbody></table></div>`);
    const C = D.cot, cm = C ? (C.markets.find(m => m.key === COT_SEL) || C.markets[0]) : null;
    const num = v => isNum(v) ? (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toLocaleString() : '-';
    const corrTxt = v => !isNum(v) ? '-' : `<span class="${v >= 0.5 ? 'text-lime-300' : v >= 0.2 ? 'text-amber-300' : 'text-slate-400'}">${v.toFixed(2)}</span>`;
    const pc = (v, l) => !isNum(v) ? '-' : `<span class="${v >= 90 ? 'text-rose-300 font-bold' : v <= 10 ? 'text-sky-300 font-bold' : 'text-slate-300'}">${v}%</span>`;
    const crowd = m => { const x = [m.pctL, m.amPctL].filter(isNum); return x.some(v => v >= 90 || v <= 10) ? `<span class="ml-1 text-[9.5px] px-1 rounded border bg-amber-500/15 text-amber-200 border-amber-500/40" title="레버리지 펀드 또는 자산운용사 순포지션이 ${yrs}년 중 상·하위 10%">포지션 쏠림</span>` : ''; };
    const yrs = C ? Math.round(Math.max(...C.markets.map(m => m.yrs || 3))) : 3;
    const cotPanel = !C ? '' : `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
      <div class="flex flex-wrap items-baseline justify-between gap-2"><div class="text-sm font-bold text-white">실제 공시 포지션 · CFTC COT (레버리지 펀드 · 자산운용사)</div><div class="text-[11px] text-slate-500">${esc(C.src)} · 화요일 ${esc(C.asOf)} 기준(금요일 공개) · 행을 누르면 아래 차트가 바뀝니다</div></div>
      <div class="overflow-x-auto"><table class="w-full text-xs mt-2"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">선물</th><th class="text-right font-normal">레버리지 펀드 순포지션</th><th class="text-right font-normal">1주 / 4주 변화</th><th class="text-right font-normal">백분위 3년 / ${yrs}년</th><th class="text-right font-normal">자산운용사 순포지션</th><th class="text-right font-normal">1주 / 4주 변화</th><th class="text-right font-normal">백분위 3년 / ${yrs}년</th><th class="text-right font-normal">모델 CTA 노출</th><th class="text-right font-normal" title="최근 2년 주간 데이터, 모델 노출과 레버리지 펀드 순포지션(계약 수) 상관">상관 수준 / 주간 변화</th></tr></thead>
      <tbody>${C.markets.map(m => `<tr class="border-t border-slate-800 cursor-pointer hover:bg-slate-800/40 ${m.key === cm.key ? 'bg-blue-950/40' : ''}" onclick="cotPick('${m.key}')">
        <td class="py-1.5 pr-2 text-slate-200">${esc(m.name)}${crowd(m)}<div class="text-[10px] text-slate-500">미결제약정 ${m.oi.toLocaleString()} · 순포지션/OI 레버리지 ${m.levPctOI}% · 운용사 ${isNum(m.amPctOI) ? m.amPctOI + '%' : '-'}</div></td>
        <td class="text-right font-mono"><div class="${col(m.lev)}">${num(m.lev)}계약</div><div class="text-[10px] ${col(m.levUsd)}">${bn(m.levUsd)}</div></td>
        <td class="text-right font-mono"><div class="${col(m.levChg)}">${num(m.levChg)}</div><div class="text-[10px] ${col(m.lev4w)}">${num(m.lev4w)}</div></td>
        <td class="text-right font-mono">${pc(m.pct)} / ${pc(m.pctL)}</td>
        <td class="text-right font-mono"><div class="${col(m.am)}">${num(m.am)}계약</div><div class="text-[10px] ${col(m.amUsd)}">${bn(m.amUsd)}</div></td>
        <td class="text-right font-mono"><div class="${col(m.amChg)}">${num(m.amChg)}</div><div class="text-[10px] ${col(m.am4w)}">${num(m.am4w)}</div></td>
        <td class="text-right font-mono">${pc(m.amPct)} / ${pc(m.amPctL)}</td>
        <td class="text-right font-mono ${col(m.modelNow)}">${isNum(m.modelNow) ? bnPlain(m.modelNow) : '<span class="text-slate-600">-</span>'}</td>
        <td class="text-right font-mono">${isNum(m.corrLvl) ? `${corrTxt(m.corrLvl)} / ${corrTxt(m.corrChg)}` : '<span class="text-slate-600">-</span>'}${isNum(m.corrAmChg) ? `<div class="text-[10px] text-slate-500">자산운용사 변화 ${m.corrAmChg.toFixed(2)}</div>` : ''}</td></tr>`).join('')}</tbody></table></div>
      ${cm ? `<div class="mt-3 text-[11px] text-slate-400">${esc(cm.name)} · 순포지션 (10억$, 주간, 최근 5년)${cm.hist.model ? ' · 파란선 = 모델 CTA 노출' : ''}</div>` + lineChart([{ name: '레버리지 펀드', v: cm.hist.levUsd.slice(-260), c: '#f59e0b' }, { name: '자산운용사', v: (cm.hist.amUsd || []).slice(-260), c: '#a78bfa' }, ...(cm.hist.model ? [{ name: '모델 CTA 노출', v: cm.hist.model.slice(-260), c: '#60a5fa' }] : [])].map(x => ({ ...x, d: cm.hist.d.slice(-260) })), { zero: 1, fmt: v => v.toFixed(0) }) : ''}
      <div class="text-[10px] text-slate-500 mt-2 leading-relaxed">레버리지 펀드 = 헤지펀드·CTA 등 투기 자금, 자산운용사 = 연기금·뮤추얼펀드·보험사 등 실수요 기관. 지수선물에서 레버리지 펀드는 주식 롱·숏 헤지·베이시스 거래 때문에 평소 순매도인 경우가 많아, <b>수준보다 변화 방향과 과거 대비 위치(백분위)</b>를 보는 것이 적절합니다. 백분위가 90% 이상(빨강)·10% 이하(하늘)이면 "쏠림"으로 표시합니다. 학술 연구에서는 COT 포지션 자체의 방향 예측력이 약하다는 결과가 많아(예: 일리노이대 farmdoc의 대형 트레이더 예측력 검증) 참고 지표로만 쓰세요. 금액 = 계약 수 × 승수(S&P·Russell $50, Nasdaq $20, 10년물·VIX $1,000) × 해당일 가격.</div>
    </div>`;
    const broker = `<details class="text-[11px] text-slate-400 bg-slate-900/40 border border-slate-800 rounded-xl px-4 py-2"><summary class="cursor-pointer">증권사 CTA 모델과의 대응</summary>
      <table class="w-full mt-2"><tbody class="[&_td]:py-1 [&_td]:pr-3 [&_tr]:border-t [&_tr]:border-slate-800">
      <tr><td class="text-slate-200">GS 선물 전략팀</td><td>보합/±σ 조건부 매매 예측 · 단·중·장 모멘텀 임계값 · 1년 포지션 범위(박스) · 실현 흐름</td><td>→ 시나리오 표 · 트리거 · 1년 범위 · 지난 1주 매매</td></tr>
      <tr><td class="text-slate-200">BofA Systematic Flows Monitor</td><td>단·중·장기 추세 모델을 함께 보고, 여러 모델이 같은 방향일 때 충격이 큼 · 5일 예상 경로(2.5/50/97.5%)와 트리거 범위</td><td>→ 단·중·장 신호 점 · 속도별 포지션 차트 · 트리거 지도</td></tr>
      <tr><td class="text-slate-200">UBS Q-Series</td><td>신호 × 1/변동성 × 자산비중 × 포트폴리오 변동성 스케일 · 예상 흐름을 신호·변동성 부분으로 분해 · '모멘텀 동행' 신호 선호</td><td>→ 포지션 계산 · 보합 시 흐름 분해 · 판정</td></tr>
      <tr><td class="text-slate-200">SG Cross Asset Quant</td><td>1·3·6·12개월 여러 기간 신호를 거의 같은 비중으로 합침(위험 균등)</td><td>→ 세 속도 단순평균</td></tr>
      </tbody></table><div class="mt-1 text-slate-500">손절(stop-loss) 모델(BofA 12개 조합)과 거래량 대비 비율(UBS %ADV)은 무료 데이터로 재현하기 어려워 아직 넣지 않았습니다.</div></details>`;
    root.innerHTML = `${top}${nomCard(D)}${scen}${tmap}${tbl}${spdChart}${curve}${gl}${cross}${cotPanel}${broker}
      <div class="text-[11px] text-slate-500">가정: 추세추종 운용자산 $${D.assume.aum}bn · 분산 배수 ${D.assume.divers} · 주식 위험비중 ${Math.round(D.assume.eqRisk * 100)}% · 목표변동성 ${Math.round(D.assume.tgtVol * 100)}% · 변동성 ${D.assume.volWin}일. 금액은 가정에 비례하므로 <b>방향·트리거 위치·상대 크기</b> 위주로 보세요. 데이터: Yahoo Finance 지수·선물 종가.</div>`;
  };
  window.ctaPick = function (sym) { CTA_SEL = sym; window.renderCTA(); };
  window.cotPick = function (k) { COT_SEL = k; window.renderCTA(); };
})();
