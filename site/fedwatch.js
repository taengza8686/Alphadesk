// 01-7 기준금리 선물 — FOMC 회의별 금리 확률 (fedwatch.py 결과 data/fedwatch.json)
const FW = { data: null, sel: 0 };
const fwKst = (iso, h, m) => { const t = ntNyToUtc(iso, h, m); return new Date(t).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false }); };
const fwRange = r => `${r.lo.toFixed(2)}–${r.hi.toFixed(2)}%`;
const fwCell = p => { if (!isNum(p) || p < 0.05) return '<td class="px-2 py-2 text-center text-slate-700 font-mono">-</td>';
  const a = Math.min(1, p / 100); return `<td class="px-2 py-2 text-center font-mono" style="background:rgba(59,130,246,${(0.08 + a * 0.62).toFixed(2)});color:${a > 0.45 ? '#fff' : '#cbd5e1'}">${p.toFixed(1)}%</td>`; };
async function renderFedWatch() {
  const root = $('fw-root'); if (!root) return;
  if (!FW.data) {
    root.innerHTML = '<div class="py-16 text-center text-slate-500 text-sm">기준금리 선물 불러오는 중…</div>';
    try { const r = await fetch('data/fedwatch.json?ts=' + Date.now(), { cache: 'no-store' }); if (!r.ok) throw new Error(r.status === 404 ? '이번 자동 갱신에서 데이터를 만들지 못했습니다. 다음 갱신 때 다시 계산됩니다' : 'HTTP ' + r.status); if (!(r.headers.get('content-type') || '').includes('json')) throw new Error('이번 자동 갱신에서 데이터를 만들지 못했습니다. 다음 갱신 때 다시 계산됩니다'); FW.data = await r.json(); }
    catch (e) { root.innerHTML = `<div class="bg-terminal-panel border border-terminal-border rounded-2xl p-8 text-center text-sm text-slate-400">기준금리 선물: ${esc(e.message)}</div>`; return; }
  }
  const D = FW.data, S = D.snap || {}, now = S.now; if (!now) return;
  const M = now.meetings, sel = Math.min(FW.sel, M.length - 1), m = M[sel];
  const cmp = ['now', 'd1', 'w1', 'm1'].filter(k => S[k]), CL = { now: '현재', d1: '1일 전', w1: '1주 전', m1: '1개월 전' };
  const pOf = (tag, date, lo) => (S[tag]?.meetings.find(x => x.date === date)?.ranges.find(r => Math.abs(r.lo - lo) < 1e-6)?.p) ?? null;
  const allLo = [...new Set(M.flatMap(x => x.ranges.filter(r => r.p >= 0.05).map(r => r.lo)))].sort((a, b) => b - a);
  const top = m.ranges.reduce((a, b) => (b.p > a.p ? b : a), m.ranges[0]);
  const bars = m.ranges.filter(r => r.p >= 0.05).sort((a, b) => b.lo - a.lo).map(r => {
    const cur = Math.abs(r.lo - D.lo) < 1e-6;
    return `<div class="flex items-center gap-3 text-xs"><div class="w-28 font-mono ${cur ? 'text-amber-200' : 'text-slate-300'}">${fwRange(r)}${cur ? ' <span class="text-[9px]">현재</span>' : ''}</div>
      <div class="flex-1 h-6 bg-slate-900 rounded relative overflow-hidden"><div class="absolute inset-y-0 left-0 rounded ${r.lo < D.lo ? 'bg-emerald-600/80' : r.lo > D.lo ? 'bg-rose-600/80' : 'bg-slate-500/80'}" style="width:${r.p}%"></div>
        <div class="absolute inset-0 flex items-center px-2 font-mono font-bold text-white">${r.p.toFixed(1)}%</div></div>
      ${cmp.slice(1).map(k => { const v = pOf(k, m.date, r.lo); return `<div class="w-16 text-right font-mono text-[11px] text-slate-400">${isNum(v) ? v.toFixed(1) + '%' : '-'}</div>`; }).join('')}</div>`; }).join('');
  // 경로 차트: 회의 후 기대 실효금리 (현재 vs 1개월 전)
  const W = 900, H = 230, pl = 52, pr = 16, pt = 14, pb = 30, n = M.length;
  const p1 = S.m1?.meetings || [], vals = [D.effr, ...M.map(x => x.end), ...p1.map(x => x.end)];
  const mn = Math.min(...vals, D.lo) - 0.1, mx = Math.max(...vals, D.hi) + 0.1, X = i => pl + (W - pl - pr) * (i + 0.5) / n, Y = v => pt + (H - pt - pb) * (1 - (v - mn) / (mx - mn));
  const ln = (arr, col, dash) => `<path d="${arr.map((x, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(x.end).toFixed(1)}`).join('')}" fill="none" stroke="${col}" stroke-width="2" ${dash ? 'stroke-dasharray="5 4"' : ''}/>${arr.map((x, i) => `<circle cx="${X(i)}" cy="${Y(x.end)}" r="3.5" fill="${col}"><title>${x.date} ${x.end.toFixed(3)}%</title></circle>`).join('')}`;
  const yt = [0, .25, .5, .75, 1].map(f => mn + (mx - mn) * f).map(v => `<text x="${pl - 6}" y="${Y(v) + 3}" text-anchor="end" fill="#64748b" font-size="10">${v.toFixed(2)}%</text><line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="#1e293b"/>`).join('');
  const band = `<rect x="${pl}" width="${W - pl - pr}" y="${Y(D.hi)}" height="${Y(D.lo) - Y(D.hi)}" fill="#f59e0b" opacity="0.08"/><text x="${W - pr - 4}" y="${Y(D.hi) - 4}" text-anchor="end" fill="#f59e0b" font-size="10">현재 목표범위</text>`;
  const p1m = p1.filter(x => M.some(y => y.date === x.date)).map(x => ({ ...x, _i: M.findIndex(y => y.date === x.date) }));
  const ln1 = p1m.length ? `<path d="${p1m.map((x, k) => `${k ? 'L' : 'M'}${X(x._i).toFixed(1)},${Y(x.end).toFixed(1)}`).join('')}" fill="none" stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="5 4"/>` : '';
  const xt = M.map((x, i) => `<text x="${X(i)}" y="${H - 8}" text-anchor="middle" fill="#64748b" font-size="10">${x.date.slice(2, 7)}</text>`).join('');
  root.innerHTML = `
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div><div class="flex items-center gap-2"><h2 class="text-lg font-bold text-white">기준금리 선물 (FOMC 회의별 확률)</h2>${methBtn('fedwatch')}</div>
        ${D.stale ? `<div class="mt-2 text-[12px] text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-1.5">⚠ 이번 자동 갱신에서 금리 데이터(FRED)를 받지 못해 <b>직전 계산 결과(${esc(D.asOf)} 기준)</b>를 보여주고 있습니다.</div>` : ''}<p class="text-xs text-slate-400 mt-1">30일 연방기금 선물(CBOT ZQ) ${esc(D.asOf)} 종가로 CME FedWatch 공개 방법론을 따라 직접 계산 · CME FedWatch 공식 수치가 아닙니다</p></div>
      <div class="flex gap-2 text-xs">
        <div class="bg-terminal-panel border border-terminal-border rounded-xl px-3 py-2"><div class="text-[10px] text-slate-500">현재 목표범위</div><div class="font-mono font-bold text-white text-base">${D.lo.toFixed(2)}–${D.hi.toFixed(2)}%</div></div>
        <div class="bg-terminal-panel border border-terminal-border rounded-xl px-3 py-2"><div class="text-[10px] text-slate-500">실효 연방기금금리 (${esc(D.effrAsOf)}${D.effrEst ? ' · 결정폭 반영 추정' : ''})</div><div class="font-mono font-bold text-white text-base">${D.effr.toFixed(2)}%</div></div>
      </div>
    </div>
    <div class="flex flex-wrap gap-1">${M.map((x, i) => `<button onclick="FW.sel=${i};renderFedWatch()" class="px-3 py-1.5 rounded-lg text-xs font-semibold border ${i === sel ? 'bg-blue-600 border-blue-500 text-white' : 'bg-slate-900 border-slate-700 text-slate-300 hover:text-white'}">${x.date.slice(2).replace(/-/g, '.')}</button>`).join('')}</div>
    <div class="grid grid-cols-1 xl:grid-cols-5 gap-5">
      <div class="xl:col-span-3 bg-terminal-panel border border-terminal-border rounded-2xl p-5 space-y-3">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <div><div class="text-base font-bold text-white">${m.date} FOMC <span class="text-xs font-normal text-slate-400">· 발표 한국 ${fwKst(m.date, 14, 0)}</span></div>
            <div class="text-xs text-slate-400 mt-0.5">가장 유력: <b class="text-white">${fwRange(top)}</b> ${top.p.toFixed(1)}% · 회의 후 기대 실효금리 ${m.end.toFixed(3)}% (현재 대비 ${m.cumBp > 0 ? '+' : ''}${m.cumBp}bp)</div></div>
          <div class="flex gap-2 text-[11px]"><span class="px-2 py-1 rounded bg-emerald-950/50 border border-emerald-800 text-emerald-200">이번 회의 인하 ${m.pCut.toFixed(1)}%</span><span class="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-slate-200">동결 ${m.pHold.toFixed(1)}%</span><span class="px-2 py-1 rounded bg-rose-950/50 border border-rose-800 text-rose-200">인상 ${m.pHike.toFixed(1)}%</span></div>
        </div>
        <div class="flex items-center gap-3 text-[10px] text-slate-500"><div class="w-28">목표범위</div><div class="flex-1">현재 확률</div>${cmp.slice(1).map(k => `<div class="w-16 text-right">${CL[k]}</div>`).join('')}</div>
        ${bars}
      </div>
      <div class="xl:col-span-2 bg-terminal-panel border border-terminal-border rounded-2xl p-5">
        <div class="text-xs font-bold text-slate-300 mb-1">회의 후 기대 실효금리 경로</div>
        <svg viewBox="0 0 ${W} ${H}" class="w-full h-[230px]" preserveAspectRatio="none">${band}${yt}${ln1}${ln(M, '#3b82f6')}${xt}</svg>
        <div class="text-[10px] text-slate-500">파란 선 = 현재 · 회색 점선 = 1개월 전(${esc(S.m1?.date || '-')}) · 주황 띠 = 현재 목표범위</div>
      </div>
    </div>
    <div class="bg-terminal-panel border border-terminal-border rounded-2xl overflow-hidden">
      <div class="px-4 py-3 border-b border-terminal-border text-xs font-bold text-slate-300">회의별 목표범위 확률 (누적) <span class="font-normal text-slate-500">· 행 = FOMC 결정일, 열 = 그 회의 직후 목표범위</span></div>
      <div class="overflow-x-auto"><table class="w-full text-[11px] whitespace-nowrap text-slate-200">
        <thead><tr class="bg-slate-900/90 text-[10px] text-slate-400"><th class="px-3 py-2 text-left">회의</th>${allLo.map(lo => `<th class="px-2 py-2 text-center font-mono ${Math.abs(lo - D.lo) < 1e-6 ? 'text-amber-200' : ''}">${lo.toFixed(2)}–${(lo + D.hi - D.lo).toFixed(2)}</th>`).join('')}<th class="px-2 text-right">인하/동결/인상</th><th class="px-3 text-right">기대금리</th><th class="px-3 text-right">누적 변화</th></tr></thead>
        <tbody class="divide-y divide-slate-800/70">${M.map((x, i) => `<tr class="cursor-pointer hover:bg-slate-800/40 ${i === sel ? 'outline outline-1 outline-blue-500/60' : ''}" onclick="FW.sel=${i};renderFedWatch()"><td class="px-3 py-2 font-mono text-white">${x.date}</td>
          ${allLo.map(lo => fwCell(x.ranges.find(r => Math.abs(r.lo - lo) < 1e-6)?.p)).join('')}
          <td class="px-2 text-right font-mono"><span class="text-emerald-300">${x.pCut.toFixed(0)}</span>/<span class="text-slate-300">${x.pHold.toFixed(0)}</span>/<span class="text-rose-300">${x.pHike.toFixed(0)}</span></td>
          <td class="px-3 text-right font-mono">${x.end.toFixed(3)}%</td><td class="px-3 text-right font-mono ${x.cumBp < 0 ? 'text-emerald-300' : x.cumBp > 0 ? 'text-rose-300' : ''}">${x.cumBp > 0 ? '+' : ''}${x.cumBp}bp</td></tr>`).join('')}</tbody></table></div>
    </div>
    <details class="bg-terminal-panel border border-terminal-border rounded-2xl"><summary class="cursor-pointer px-4 py-3 text-xs font-bold text-slate-300">사용한 선물 가격 (${D.futures.length}개 월물)</summary>
      <div class="overflow-x-auto px-4 pb-4"><table class="w-full text-[11px] font-mono text-slate-300"><thead><tr class="text-[10px] text-slate-500"><th class="text-left py-1">월물</th><th class="text-left">심볼</th><th class="text-right">가격</th><th class="text-right">내재 평균 실효금리 (100 − 가격)</th></tr></thead>
        <tbody>${D.futures.map(f => `<tr class="border-t border-slate-800"><td class="py-1">${f.month}</td><td>${esc(f.sym)}</td><td class="text-right">${f.px.toFixed(4)}</td><td class="text-right">${f.rate.toFixed(4)}%</td></tr>`).join('')}</tbody></table></div></details>`;
}
