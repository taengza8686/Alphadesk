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
    let lo = Math.min(...all), hi = Math.max(...all); if (opt.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); } const pad = (hi - lo) * 0.06 || 1; lo -= pad; hi += pad;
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

  window.renderCTA = function () {
    const root = $('cta-root'); if (!root) return;
    const D = (typeof DATA !== 'undefined' && DATA) ? DATA.cta : null;
    if (!D) { root.innerHTML = '<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-6 text-slate-400">CTA 모델 데이터가 아직 없습니다. 다음 자동 갱신 때 처음 계산됩니다.</div>'; return; }
    const T = D.total, A = D.agg, sel = D.assets.find(a => a.sym === CTA_SEL) || D.assets[0];
    const kpi = (l, v, sub) => `<div class="bg-slate-900/50 border border-slate-800 rounded-xl p-3"><div class="text-[11px] text-slate-400">${l}</div><div class="font-mono text-2xl font-bold text-white mt-1">${v}</div><div class="text-[11px] text-slate-500 mt-0.5">${sub || ''}</div></div>`;
    const scen = k => `<tr class="border-t border-slate-800"><td class="py-2 pr-3 text-slate-300">${k === 'w1' ? '향후 1주' : '향후 1개월'}</td>${['flat', 'up1', 'dn1', 'up2', 'dn2'].map(s => `<td class="text-right font-mono"><div class="${col(A[k][s].global)} font-bold">${bn(A[k][s].global)}</div><div class="text-[10px] ${col(A[k][s].us)}">미국 ${bn(A[k][s].us)}</div></td>`).join('')}</tr>`;
    const spx = D.assets.find(a => a.sym === '^GSPC');
    const sigTxt = spx ? `S&P 500 기준 1σ ≈ 1주 ${spx.flows.w1.sigma}% · 1개월 ${spx.flows.m1.sigma}%` : '';
    const prow = a => `<tr class="border-t border-slate-800 cursor-pointer hover:bg-slate-800/40 ${a.sym === sel.sym ? 'bg-blue-950/40' : ''}" onclick="ctaPick('${a.sym}')">
      <td class="py-1.5 pr-2"><div class="text-slate-200">${esc(a.name)}</div><div class="text-[10px] text-slate-500">${esc(a.region)} · 변동성 ${a.vol}%</div></td>
      <td class="text-right font-mono text-white">${fmtPx(a.px)}<div class="text-[10px] ${col(a.chg1d)}">${a.chg1d > 0 ? '+' : ''}${a.chg1d}%</div></td>
      <td class="text-center whitespace-nowrap">${['20', '120', '250'].map(h => sigChip(a.sig[h])).join(' ')}</td>
      ${['p20', 'p120', 'p250'].map(k => `<td class="text-right font-mono"><div class="text-slate-200">${fmtPx(a.pivots[k])}</div><div class="text-[10px] ${a.dist[k] >= 0 ? 'text-lime-300' : 'text-rose-300'}">${a.dist[k] > 0 ? '+' : ''}${a.dist[k]}%</div></td>`).join('')}
      <td class="text-right font-mono"><div class="${col(a.notional)}">${bnPlain(a.notional)}</div><div class="text-[10px] text-slate-500">최대의 ${Math.round(a.S * 100)}%</div></td>
      <td class="text-right font-mono"><div class="${col(a.flows.m1.dn2)}">${bn(a.flows.m1.dn2)}</div><div class="text-[10px] ${col(a.flows.m1.up2)}">${bn(a.flows.m1.up2)}</div></td></tr>`;
    const xrow = a => `<tr class="border-t border-slate-800"><td class="py-1.5 pr-2 text-slate-200">${esc(a.name)}</td><td class="text-right font-mono text-white">${fmtPx(a.px)}</td>
      <td class="text-center whitespace-nowrap">${['20', '120', '250'].map(h => sigChip(a.sig[h])).join(' ')}</td>
      ${['p20', 'p120', 'p250'].map(k => `<td class="text-right font-mono"><div class="text-slate-300">${fmtPx(a.pivots[k])}</div><div class="text-[10px] ${a.dist[k] >= 0 ? 'text-lime-300' : 'text-rose-300'}">${a.dist[k] > 0 ? '+' : ''}${a.dist[k]}%</div></td>`).join('')}
      <td class="text-right font-mono ${a.S > 0.33 ? 'text-lime-300' : a.S < -0.33 ? 'text-rose-300' : 'text-slate-300'}">${a.S > 0.33 ? '롱' : a.S < -0.33 ? '숏' : '중립'} ${Math.round(a.S * 100)}%</td></tr>`;
    const hs = D.hist?.spx, hg = D.hist?.global;
    const C = D.cot, cm = C ? (C.markets.find(m => m.key === COT_SEL) || C.markets[0]) : null;
    const num = v => isNum(v) ? (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toLocaleString() : '-';
    const corrTxt = v => !isNum(v) ? '-' : `<span class="${v >= 0.5 ? 'text-lime-300' : v >= 0.2 ? 'text-amber-300' : 'text-slate-400'}">${v.toFixed(2)}</span>`;
    const cotPanel = !C ? '' : `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
      <div class="flex flex-wrap items-baseline justify-between gap-2"><div class="text-sm font-bold text-white">실제 공시 포지션 비교 · CFTC COT 레버리지 펀드</div><div class="text-[11px] text-slate-500">${esc(C.src)} · 화요일 ${esc(C.asOf)} 기준(금요일 공개) · 행을 누르면 아래 차트가 바뀝니다</div></div>
      <div class="overflow-x-auto"><table class="w-full text-xs mt-2"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">선물</th><th class="text-right font-normal">레버리지 펀드 순포지션</th><th class="text-right font-normal">1주 변화</th><th class="text-right font-normal">3년 백분위</th><th class="text-right font-normal">자산운용사 순포지션</th><th class="text-right font-normal">모델 CTA 노출</th><th class="text-right font-normal" title="최근 2년 주간 데이터, 모델 노출과 레버리지 펀드 순포지션(계약 수) 상관">상관 수준 / 주간 변화</th></tr></thead>
      <tbody>${C.markets.map(m => `<tr class="border-t border-slate-800 cursor-pointer hover:bg-slate-800/40 ${m.key === cm.key ? 'bg-blue-950/40' : ''}" onclick="cotPick('${m.key}')">
        <td class="py-1.5 pr-2 text-slate-200">${esc(m.name)}<div class="text-[10px] text-slate-500">미결제약정 ${m.oi.toLocaleString()} · 순포지션/OI ${m.levPctOI}%</div></td>
        <td class="text-right font-mono"><div class="${col(m.lev)}">${num(m.lev)}계약</div><div class="text-[10px] ${col(m.levUsd)}">${bn(m.levUsd)}</div></td>
        <td class="text-right font-mono"><div class="${col(m.levChg)}">${num(m.levChg)}</div><div class="text-[10px] ${col(m.levUsdChg)}">${bn(m.levUsdChg)}</div></td>
        <td class="text-right font-mono text-slate-300">${m.pct}%</td>
        <td class="text-right font-mono ${col(m.amUsd)}">${bn(m.amUsd)}</td>
        <td class="text-right font-mono ${col(m.modelNow)}">${isNum(m.modelNow) ? bnPlain(m.modelNow) : '<span class="text-slate-600">-</span>'}</td>
        <td class="text-right font-mono">${corrTxt(m.corrLvl)} / ${corrTxt(m.corrChg)}${isNum(m.corrAmChg) ? `<div class="text-[10px] text-slate-500">자산운용사 변화 ${m.corrAmChg.toFixed(2)}</div>` : ''}</td></tr>`).join('')}</tbody></table></div>
      ${cm && cm.hist.model ? `<div class="mt-3 text-[11px] text-slate-400">${esc(cm.name)} · 모델 CTA 노출 vs 레버리지 펀드 순포지션 (10억$, 주간)</div>` + lineChart([{ name: '레버리지 펀드 순포지션(CFTC)', v: cm.hist.levUsd.slice(-104), c: '#f59e0b' }, { name: '모델 CTA 노출', v: cm.hist.model.slice(-104), c: '#60a5fa' }].map(x => ({ ...x, d: cm.hist.d.slice(-104) })), { zero: 1, fmt: v => v.toFixed(0) })
        : cm ? `<div class="mt-3 text-[11px] text-slate-400">${esc(cm.name)} · 레버리지 펀드 순포지션 (10억$, 주간)</div>` + lineChart([{ name: '레버리지 펀드', v: cm.hist.levUsd.slice(-156), c: '#f59e0b' }].map(x => ({ ...x, d: cm.hist.d.slice(-156) })), { zero: 1, fmt: v => v.toFixed(0) }) : ''}
      <div class="text-[10px] text-slate-500 mt-2">레버리지 펀드 = 헤지펀드·CTA 등 투기 자금 전체(CTA만이 아님). 주식 롱·숏 헤지나 베이시스 거래 때문에 지수선물에서는 평소 순매도인 경우가 많아, <b>수준보다 주간 변화의 방향</b>을 모델과 비교하는 것이 적절합니다. 계약 수 × 승수(S&P·Russell $50, Nasdaq $20, 10년물 $1,000) × 해당일 가격으로 금액 환산.</div>
    </div>`;
    root.innerHTML = `
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
      <div class="flex flex-wrap items-center justify-between gap-2"><div class="flex items-center gap-2"><h3 class="text-base font-bold text-white">Projected CTA Flows</h3>${typeof methBtn === 'function' ? methBtn('cta') : ''}</div>
        <span class="text-[11px] text-slate-500">${esc(D.asOf)} 종가 · 추세추종 CTA를 공개 방법론으로 근사한 <b class="text-amber-300">모델 추정치</b>(실제 포지션 아님)</span></div>
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-2 mt-3">
        ${kpi('글로벌 주식 노출(추정)', bnPlain(T.global), `가능 최대 ${bnPlain(T.globalMax)} 대비 ${Math.round(T.global / T.globalMax * 100)}%`)}
        ${kpi('미국 주식 노출', bnPlain(T.us), 'S&P 500 · Nasdaq 100 · Russell 2000')}
        ${kpi('5년 중 위치', isNum(T.pctile5y) ? `${T.pctile5y}%` : '-', '글로벌 노출의 최근 5년 백분위')}
        ${kpi('지난 1주 변화', bn(T.chg1w), '모델상 순매수(+)/순매도(−)')}
      </div>
      <div class="mt-5"><div class="flex flex-wrap items-baseline justify-between gap-2"><div class="text-sm font-bold text-white">시나리오별 예상 매매 (글로벌 주식, 미국은 아래 작은 글씨)</div><div class="text-[11px] text-slate-500">${sigTxt} · 기간 동안 일정하게 움직인다고 가정</div></div>
        <div class="overflow-x-auto"><table class="w-full text-xs mt-1"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">기간</th><th class="text-right font-normal">보합</th><th class="text-right font-normal">상승 +1σ</th><th class="text-right font-normal">하락 −1σ</th><th class="text-right font-normal">강한 상승 +2σ</th><th class="text-right font-normal">강한 하락 −2σ</th></tr></thead><tbody>${scen('w1')}${scen('m1')}</tbody></table></div></div>
    </div>
    ${cotPanel}
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5">
      <div class="text-sm font-bold text-white">지수별 신호·트리거 레벨</div>
      <div class="text-[11px] text-slate-500 mb-2">신호 = 단기(20일)·중기(120일)·장기(250일) −1~+1 · 트리거 = 내일 종가가 이 값을 지나면 그 기간 신호의 부호가 바뀜(아래 % = 현재가와의 거리) · 행을 누르면 아래 차트가 바뀝니다</div>
      <div class="overflow-x-auto"><table class="w-full text-xs"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">지수</th><th class="text-right font-normal">종가</th><th class="text-center font-normal">신호 단·중·장</th><th class="text-right font-normal">단기 트리거</th><th class="text-right font-normal">중기 트리거</th><th class="text-right font-normal">장기 트리거</th><th class="text-right font-normal">노출(추정)</th><th class="text-right font-normal">1개월 −2σ / +2σ</th></tr></thead>
      <tbody>${D.assets.map(prow).join('')}</tbody></table></div>
    </div>
    <div class="space-y-5">
      <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5"><div class="text-sm font-bold text-white mb-1">${esc(sel.name)} · 내일 가격별 모델 노출</div>${curveChart(sel)}</div>
      <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5"><div class="text-sm font-bold text-white mb-1">S&P 500 · 종가와 트리거 레벨 (최근 2년)</div>
        ${hs ? lineChart([{ name: 'S&P 500', v: hs.px, d: hs.d, c: '#e2e8f0' }, { name: '단기 트리거(20일)', v: hs.p20, c: '#f59e0b', dash: 1, w: 1 }, { name: '중기(120일)', v: hs.p120, c: '#38bdf8', dash: 1, w: 1 }, { name: '장기(250일)', v: hs.p250, c: '#a78bfa', dash: 1, w: 1 }].map(s => ({ ...s, d: hs.d })), { fmt: v => v.toFixed(0) }) : ''}</div>
    </div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5"><div class="text-sm font-bold text-white mb-1">모델 주식 노출 추이 (최근 2년, 10억$)</div>
      ${hg ? lineChart([{ name: '글로벌', v: hg.n, d: hg.d, c: '#60a5fa' }, { name: '미국', v: hg.us, d: hg.d, c: '#f472b6' }].map(s => ({ ...s, d: hg.d })), { zero: 1, fmt: v => v.toFixed(0) }) : ''}</div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl p-5"><div class="text-sm font-bold text-white">다른 자산 추세 신호 (참고 · 노출 금액은 계산하지 않음)</div>
      <div class="overflow-x-auto"><table class="w-full text-xs mt-1"><thead><tr class="text-[10px] text-slate-500"><th class="text-left font-normal">자산</th><th class="text-right font-normal">종가</th><th class="text-center font-normal">신호 단·중·장</th><th class="text-right font-normal">단기 트리거</th><th class="text-right font-normal">중기</th><th class="text-right font-normal">장기</th><th class="text-right font-normal">종합</th></tr></thead><tbody>${(D.cross || []).map(xrow).join('')}</tbody></table></div></div>
    <div class="text-[11px] text-slate-500">가정: 추세추종 운용자산 $${D.assume.aum}bn · 분산 배수 ${D.assume.divers} · 주식 위험비중 ${Math.round(D.assume.eqRisk * 100)}% · 목표변동성 ${Math.round(D.assume.tgtVol * 100)}% · 변동성 ${D.assume.volWin}일. 금액은 가정에 비례하므로 <b>방향·트리거 위치·상대 크기</b> 위주로 보세요. 데이터: Yahoo Finance 지수·선물 종가.</div>`;
  };
  window.ctaPick = function (sym) { CTA_SEL = sym; window.renderCTA(); };
  window.cotPick = function (k) { COT_SEL = k; window.renderCTA(); };
})();
