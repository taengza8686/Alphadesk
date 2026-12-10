"""01-7 기준금리 선물 — 30일 연방기금 선물(ZQ) 가격으로 FOMC 회의별 금리 확률 계산.

CME FedWatch가 공개한 방법론(30일 연방기금 선물 → 회의월 시작·끝 실효금리 → 25bp 단위 이항 확률 트리)을 그대로 구현.
CME FedWatch 수치를 가져오는 것이 아님(CME 사이트 자료는 화면 그대로의 개인 열람만 허용, FedWatch API는 유료).
데이터: 선물 가격 = Yahoo Finance(ZQ 월물, CBOT), 실효금리·목표범위 = FRED(EFFR, DFEDTARL/DFEDTARU)
"""
from __future__ import annotations

import calendar
import datetime as dt

import pandas as pd

# FOMC 정책 결정일(2일 회의의 둘째 날, 미 동부 14:00 발표). 출처: 연준 보도자료(2025-09-05, 2026-11-12 수정 일정) · fomccalendars
# 2027년 10월 26~27일 회의는 정책 결정 없음(전략 논의)이라 제외.
FOMC = ["2026-12-09", "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-11-17", "2028-01-26"]
CODES = "FGHJKMNQUVXZ"

# 발표된 FOMC 결정(결정일 → 새 목표범위 하단·상단). FRED(DFEDTARL/U·EFFR)는 결정 후 1영업일 이상 늦게 반영되므로
# 결정 다음 날(효력 발생일)부터는 FRED가 아직 갱신되지 않았어도 이 표를 우선 적용한다.
# 출처: 연준 FOMC 성명 2026-09-16(3.75–4.00%), 2026-12-09(4.00–4.25%, 12-0 만장일치 인상)
DECISIONS = {"2026-09-16": (3.75, 4.00), "2026-12-09": (4.00, 4.25)}


def _apply_decisions(lo_s: pd.Series, hi_s: pd.Series, effr_s: pd.Series, today: dt.date):
    """FRED가 아직 반영하지 않은 결정을 목표범위·실효금리 시계열 끝에 덧붙인다(실효금리는 범위 변화폭만큼 이동)."""
    for d, (lo, hi) in sorted(DECISIONS.items()):
        eff = pd.Timestamp(dt.date.fromisoformat(d) + dt.timedelta(days=1))
        if eff.date() > today:
            continue
        if lo_s.index[-1] < eff or abs(float(lo_s.iloc[-1]) - lo) > 1e-9:
            if lo_s.index[-1] < eff:
                lo_s = pd.concat([lo_s, pd.Series([lo], index=[eff])]); hi_s = pd.concat([hi_s, pd.Series([hi], index=[eff])])
        if effr_s.index[-1] < eff:
            prev_lo = float(lo_s[lo_s.index < eff].iloc[-1]) if (lo_s.index < eff).any() else lo
            effr_s = pd.concat([effr_s, pd.Series([float(effr_s.iloc[-1]) + (lo - prev_lo)], index=[eff])])
    return lo_s, hi_s, effr_s


def zq_symbols(today: dt.date, n: int = 16) -> dict[str, str]:
    out = {}
    for k in range(n):
        y, m = today.year + (today.month - 1 + k) // 12, (today.month - 1 + k) % 12 + 1
        out[f"{y}-{m:02d}"] = f"ZQ{CODES[m - 1]}{str(y)[-2:]}.CBT"
    return out


def _probs(effr: float, lo: float, hi: float, rates: dict[str, float], asof: dt.date) -> list[dict] | None:
    """rates: {'YYYY-MM': 선물 내재 평균 실효금리(%)} → 회의별 기대 금리·확률."""
    meets = [dt.date.fromisoformat(d) for d in FOMC if dt.date.fromisoformat(d) >= asof]
    if not meets:
        return None
    mkeys = {f"{d.year}-{d.month:02d}" for d in meets}
    start = effr
    res, dist = [], {0: 1.0}           # dist: 현재 목표범위 대비 누적 변화(25bp 단위) → 확률
    for d in meets:
        mk = f"{d.year}-{d.month:02d}"
        ny, nm = (d.year + (d.month == 12), d.month % 12 + 1)
        nk = f"{ny}-{nm:02d}"
        N = calendar.monthrange(d.year, d.month)[1]
        frac = d.day / N                                   # 결정일까지(당일 포함)는 이전 금리
        if mk not in rates:
            break
        if nk in rates and nk not in mkeys:                # 다음 달에 회의가 없으면 다음 달 선물 = 회의 후 금리
            end = rates[nk]
        else:
            end = (rates[mk] - frac * start) / (1 - frac) if frac < 0.999 else rates.get(nk, rates[mk])
        delta = (end - start) * 100                        # bp
        steps = delta / 25
        base = int(steps) if steps >= 0 else -int(-steps)
        fr = steps - base
        move = {base: 1 - abs(fr)}
        if abs(fr) > 1e-9:
            move[base + (1 if fr > 0 else -1)] = abs(fr)
        nd = {}
        for a, pa in dist.items():
            for b, pb in move.items():
                nd[a + b] = nd.get(a + b, 0) + pa * pb
        dist = {k: v for k, v in nd.items() if v > 1e-4}
        tot = sum(dist.values())
        dist = {k: v / tot for k, v in dist.items()}
        cut = sum(p for b, p in move.items() if b < 0); hike = sum(p for b, p in move.items() if b > 0)
        res.append({"date": d.isoformat(), "start": round(start, 4), "end": round(end, 4), "deltaBp": round(delta, 1),
                    "pCut": round(cut * 100, 1), "pHold": round((1 - cut - hike) * 100, 1), "pHike": round(hike * 100, 1),
                    "moveProbs": {str(b * 25): round(p * 100, 1) for b, p in sorted(move.items())},
                    "ranges": [{"lo": round(lo + k * 0.25, 2), "hi": round(hi + k * 0.25, 2), "p": round(p * 100, 1)} for k, p in sorted(dist.items())],
                    "cumBp": round((end - effr) * 100, 1)})
        start = end
    return res


def fed_watch(prices: dict, fred: dict, today: dt.date | None = None) -> dict | None:
    today = today or dt.date.today()
    syms = zq_symbols(today)
    closes = {}
    for mk, s in syms.items():
        d = prices.get(s)
        if d is not None and not d.empty:
            closes[mk] = d["Close"].astype(float)
    if len(closes) < 3:
        return None
    effr_s, lo_s, hi_s = fred.get("EFFR"), fred.get("DFEDTARL"), fred.get("DFEDTARU")
    if effr_s is None or lo_s is None or hi_s is None:
        return None
    n_effr = len(effr_s)
    lo_s, hi_s, effr_s = _apply_decisions(lo_s.sort_index(), hi_s.sort_index(), effr_s.sort_index(), today)
    effr_est = len(effr_s) > n_effr          # 실효금리를 FRED 대신 결정폭으로 추정했는지
    last = max(c.index[-1] for c in closes.values())
    out = {"asOf": str(last.date()), "effr": round(float(effr_s.iloc[-1]), 2), "effrAsOf": str(effr_s.index[-1].date()),
           "lo": round(float(lo_s.iloc[-1]), 2), "hi": round(float(hi_s.iloc[-1]), 2),
           "futures": [{"month": mk, "sym": syms[mk], "px": round(float(c.iloc[-1]), 4), "rate": round(100 - float(c.iloc[-1]), 4)} for mk, c in sorted(closes.items())],
           "meetings": FOMC, "snap": {}, "effrEst": effr_est}
    for tag, back in (("now", 0), ("d1", 1), ("w1", 5), ("m1", 21)):
        rates, ref = {}, None
        for mk, c in closes.items():
            c2 = c[c.index <= last]
            if len(c2) > back:
                rates[mk] = 100 - float(c2.iloc[-1 - back]); ref = c2.index[-1 - back]
        if not rates or ref is None:
            continue
        e = effr_s[effr_s.index <= ref]; l_ = lo_s[lo_s.index <= ref]; h_ = hi_s[hi_s.index <= ref]
        e = e if len(e) else effr_s.iloc[:1]; l_ = l_ if len(l_) else lo_s.iloc[:1]; h_ = h_ if len(h_) else hi_s.iloc[:1]
        p = _probs(float(e.iloc[-1]), float(l_.iloc[-1]), float(h_.iloc[-1]), rates, ref.date())
        if p:
            out["snap"][tag] = {"date": str(ref.date()), "lo": float(l_.iloc[-1]), "hi": float(h_.iloc[-1]), "effr": float(e.iloc[-1]), "meetings": p}
    return out if out["snap"].get("now") else None
