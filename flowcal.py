"""00-10 수급 캘린더 — 연기금 리밸런싱 추정 · 자사주 매입 블랙아웃 비율 · 월말 효과 · FOMC.

근거
- Harvey·Mazzoleni·Melone(2025, NBER w33554): 고정 비중 리밸런싱(연기금·TDF 약 20조$)이 예측 가능한 시장 압력을 만든다.
  주식이 비중 초과면 주식 매도 → 다음 날 수익률 −17bp.
- Etula·Rinne·Suominen·Vaittinen(2020, RFS) "Dash for Cash": 월말 현금 수요로 월말 직전 매도·월초 반등.
- McConnell·Xu(2008, FAJ): 월말 마지막 거래일~다음 달 3거래일(4일)에 수익이 몰림.
- Lucca·Moench(2015, JF): FOMC 발표 전 24시간 상승 / Kurov·Wolfe·Gilbert(2021, FRL): 2015년 이후 사라짐.
- 자사주 블랙아웃: 실적 발표 약 5주 전부터 발표 이틀 뒤까지 매입 중단이 관행(Goldman Sachs 데스크 설명).
  실적 발표일 = SEC 8-K Item 2.02(Results of Operations) 공시일, 앞으로의 날짜 = Finnhub 실적 캘린더 → 없으면 1년 전 같은 분기 +364일.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

AUM_BN = 20000          # 고정 비중 리밸런싱 자산(연기금·TDF) — Harvey 외(2025) 추정 약 20조 달러
W_EQ = 0.60             # 60/40 가정
BLACK_PRE, BLACK_POST = 35, 2   # 발표 35일 전 ~ 발표 2일 뒤
# NYSE 휴장일(공지 기준) — 앞으로의 거래일 계산용
NYSE_HOL = {"2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
            "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
            "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19", "2028-07-04", "2028-09-04", "2028-11-23", "2028-12-25"}


def future_sessions(after: pd.Timestamp, n: int) -> list[pd.Timestamp]:
    out, d = [], after
    while len(out) < n:
        d += pd.Timedelta(days=1)
        if d.weekday() < 5 and d.strftime("%Y-%m-%d") not in NYSE_HOL:
            out.append(d)
    return out


def _r(v, k=2):
    return None if v is None or not np.isfinite(v) else round(float(v), k)


def _terc(x: pd.Series, y: pd.Series) -> dict:
    q = pd.qcut(x, 3, labels=False)
    return {"n": int(len(x)), "corr": _r(x.corr(y), 3), "lo": _r(y[q == 0].mean() * 100, 3), "mid": _r(y[q == 1].mean() * 100, 3), "hi": _r(y[q == 2].mean() * 100, 3),
            "hiCut": _r(x[q == 2].min() * 100, 2), "loCut": _r(x[q == 0].max() * 100, 2)}


def rebalance(eq: pd.Series, bd: pd.Series) -> dict:
    df = pd.concat([eq.rename("e"), bd.rename("b")], axis=1).dropna()
    df = df[df.index >= "1989-01-01"]
    g = df.groupby(df.index.to_period("M"))
    months = list(g.groups.keys())
    rows = []
    for i in range(1, len(months)):
        cur, prev = g.get_group(months[i]), g.get_group(months[i - 1])
        e0, b0 = prev["e"].iloc[-1], prev["b"].iloc[-1]
        sigE = (cur["e"].iloc[-1] / e0 - 1) - (cur["b"].iloc[-1] / b0 - 1)
        row = {"m": str(months[i]), "sigE": sigE, "eq": cur["e"].iloc[-1] / e0 - 1, "bd": cur["b"].iloc[-1] / b0 - 1, "q": months[i].month % 3 == 0, "full": i < len(months) - 1}
        if len(cur) >= 10 and i < len(months) - 1:
            t5 = cur.iloc[-6]
            row["sig5"] = (t5["e"] / e0 - 1) - (t5["b"] / b0 - 1)
            row["last5"] = cur["e"].iloc[-1] / t5["e"] - 1
        rows.append(row)
    rb = pd.DataFrame(rows)
    done = rb[rb.full & rb.sig5.notna()]
    stats = {"all": _terc(done.sig5, done.last5), "since2010": _terc(done[done.m >= "2010"].sig5, done[done.m >= "2010"].last5),
             "qEnd": _terc(done[done.q].sig5, done[done.q].last5), "since": done.m.iloc[0]}
    # 지금 진행 중인 달(또는 막 끝난 달)
    last = df.index[-1]
    pm = df[df.index.to_period("M") < last.to_period("M")]
    e0, b0 = pm["e"].iloc[-1], pm["b"].iloc[-1]
    eq_m, bd_m = df["e"].iloc[-1] / e0 - 1, df["b"].iloc[-1] / b0 - 1
    pq = df[df.index.to_period("Q") < last.to_period("Q")]
    eq_q, bd_q = df["e"].iloc[-1] / pq["e"].iloc[-1] - 1, df["b"].iloc[-1] / pq["b"].iloc[-1] - 1

    def drift(re_, rb_):
        w = W_EQ * (1 + re_) / (W_EQ * (1 + re_) + (1 - W_EQ) * (1 + rb_))
        return w - W_EQ
    dm, dq = drift(eq_m, bd_m), drift(eq_q, bd_q)
    hist = rb.tail(48)
    return {"asOf": str(last.date()), "eqM": _r(eq_m * 100), "bdM": _r(bd_m * 100), "sigM": _r((eq_m - bd_m) * 100), "driftM": _r(dm * 100, 2), "flowM": _r(-dm * AUM_BN, 0),
            "eqQ": _r(eq_q * 100), "bdQ": _r(bd_q * 100), "sigQ": _r((eq_q - bd_q) * 100), "driftQ": _r(dq * 100, 2), "flowQ": _r(-dq * AUM_BN, 0),
            "aum": AUM_BN, "w": W_EQ, "stats": stats,
            "hist": {"m": hist.m.tolist(), "sig": [_r(v * 100) for v in hist.sigE], "last5": [None if pd.isna(v) else _r(v * 100) for v in hist.get("last5", pd.Series([np.nan] * len(hist)))],
                     "q": hist.q.tolist()}}


def blackout(rel: dict[str, list[str]], upcoming: dict[str, list[str]], spx: pd.Series, start="2019-01-01", ahead=60) -> dict | None:
    today = spx.index[-1]
    rels = {}
    for t, v in rel.items():
        a = sorted(pd.to_datetime(v))
        if len(a) < 4:
            continue
        cand = {x for x in pd.to_datetime(upcoming.get(t, [])) if x > a[-1] + pd.Timedelta(days=20)}
        # 앞으로 4분기 추정치: 1년 전 같은 분기 +364일 (Finnhub 일정이 있으면 그 날짜 우선)
        est = sorted({x + pd.Timedelta(days=364) for x in a[-4:]} | {x + pd.Timedelta(days=728) for x in a[-4:]})
        est = [x for x in est if x > a[-1] + pd.Timedelta(days=20)]
        fut = sorted(cand)
        for x in est:
            if not any(abs((x - y).days) < 45 for y in fut):
                fut.append(x)
        rels[t] = (np.array(a, dtype="datetime64[ns]"), np.array(sorted(fut), dtype="datetime64[ns]"), bool(cand))
    if not rels:
        return None
    days = [d for d in spx.index if d >= pd.Timestamp(start)] + future_sessions(today, ahead)
    pre, post = np.timedelta64(BLACK_PRE, "D"), np.timedelta64(BLACK_POST, "D")
    D = np.array(days, dtype="datetime64[ns]")
    tot = np.zeros(len(D)); blk = np.zeros(len(D))
    for a, fut, _ in rels.values():
        allr = np.sort(np.concatenate([a, fut]))
        idx = np.searchsorted(allr, D - post)
        ok = (D >= a[0]) & (idx < len(allr))
        nx = allr[np.minimum(idx, len(allr) - 1)]
        tot += ok; blk += ok & (D >= nx - pre)
    share = np.where(tot > 0, blk / np.maximum(tot, 1) * 100, np.nan)
    s = pd.Series(share, index=days)
    hist = s[s.index <= today]; fut = s[s.index > today]
    cur = float(hist.iloc[-1])
    # 다음 정점과 해제 시점
    pk = fut.idxmax() if len(fut) else None
    rel50 = None
    if pk is not None:
        after = fut[fut.index > pk]
        below = after[after < 50]
        rel50 = str(below.index[0].date()) if len(below) else None
    up50 = None
    if cur < 50 and len(fut):
        ab = fut[fut >= 50]
        up50 = str(ab.index[0].date()) if len(ab) else None
    # 블랙아웃 비율과 다음 주 S&P 500 (주간)
    w = hist.resample("W-FRI").mean(); r = spx.pct_change()
    sw = spx.resample("W-FRI").last(); f1 = sw.shift(-1) / sw - 1
    vol = r.rolling(5).std().resample("W-FRI").last().shift(-1) * np.sqrt(252) * 100
    j = pd.concat([w.rename("b"), f1.rename("f"), vol.rename("v")], axis=1).dropna()
    rel_ = {"n": int(len(j)), "hiRet": _r(j.f[j.b >= 60].mean() * 100, 2), "loRet": _r(j.f[j.b < 30].mean() * 100, 2),
            "hiVol": _r(j.v[j.b >= 60].mean(), 1), "loVol": _r(j.v[j.b < 30].mean(), 1), "nHi": int((j.b >= 60).sum()), "nLo": int((j.b < 30).sum())}
    return {"asOf": str(today.date()), "now": _r(cur, 1), "chg1w": _r(cur - float(hist.iloc[-6]), 1) if len(hist) > 6 else None,
            "peak": _r(float(fut.max()), 1) if len(fut) else None, "peakDate": str(pk.date()) if pk is not None else None, "release50": rel50, "enter50": up50,
            "nCos": len(rels), "nUpcoming": sum(1 for v in rels.values() if v[2]), "pre": BLACK_PRE, "post": BLACK_POST, "rel": rel_,
            "hist": {"d": [str(x.date()) for x in s.index], "v": [_r(v, 1) for v in s.values], "nHist": int(len(hist))}}


def tom_fomc(spx: pd.Series, fomc: list[str]) -> dict:
    r = spx.pct_change().dropna()
    r = r[r.index >= "1990-01-01"]
    ym = r.index.to_period("M")
    pe = r.groupby(ym).cumcount(ascending=False); ps = r.groupby(ym).cumcount()
    last_m = r.index[-1].to_period("M")
    tom = ((pe == 0) & (ym != last_m)) | (ps <= 2)   # 진행 중인 달의 '마지막 날'은 아직 모름

    def st(a, b, m):
        k = (r.index >= a) & (r.index <= b)
        x, t = r[k], m[k]
        return {"in": _r(x[t].mean() * 100, 3), "out": _r(x[~t].mean() * 100, 3), "hitIn": _r((x[t] > 0).mean() * 100, 1), "hitOut": _r((x[~t] > 0).mean() * 100, 1), "n": int(t.sum())}
    prof = []
    for k in range(-6, 6):
        msk = ((pe == (-k - 1)) & (ym != last_m)) if k < 0 else (ps == k)
        prof.append({"k": k, "all": _r(r[msk].mean() * 100, 3), "recent": _r(r[msk & (r.index >= "2015")].mean() * 100, 3)})
    fd = pd.to_datetime([d for d in fomc if d <= str(r.index[-1].date())])
    isf = pd.Series(r.index.isin(fd), index=r.index)
    return {"tom": {"early": st("1990-01-01", "2014-12-31", tom), "recent": st("2015-01-01", "2100-01-01", tom), "profile": prof},
            "fomc": {"early": st("1994-09-01", "2015-12-31", isf), "recent": st("2016-01-01", "2100-01-01", isf)}}


def calendar(spx: pd.Series, bo: dict | None, fomc: list[str], n=30) -> list[dict]:
    today = spx.index[-1]
    days = future_sessions(today, n + 30)
    allx = list(spx.index[-3:]) + days
    bmap = dict(zip(bo["hist"]["d"], bo["hist"]["v"])) if bo else {}
    fset = set(fomc)
    out = []
    for i, d in enumerate(allx[3:3 + n], start=3):
        prv, nxt = allx[i - 1], allx[i + 1] if i + 1 < len(allx) else d + pd.Timedelta(days=3)
        is_last = nxt.month != d.month
        # 월초 1~3번째 거래일
        first_k = 0
        j = i
        while j > 0 and allx[j - 1].month == d.month:
            first_k += 1; j -= 1
        tags = []
        if is_last:
            tags.append("월말")
            if d.month % 3 == 0:
                tags.append("분기말")
        if first_k <= 2 and allx[i - first_k - 1].month != d.month:
            tags.append(f"월초{first_k + 1}")
        # 월말 직전 5거래일(리밸런싱 선매매 구간)
        k_end = 0
        j = i
        while j + 1 < len(allx) and allx[j + 1].month == d.month:
            k_end += 1; j += 1
        if 1 <= k_end <= 5 and not is_last:
            tags.append(f"T-{k_end}")
        ds = d.strftime("%Y-%m-%d")
        if ds in fset:
            tags.append("FOMC")
        out.append({"d": ds, "dow": int(d.weekday()), "bo": bmap.get(ds), "tags": tags})
    return out


def flow_calendar(spx: pd.Series, eqtr: pd.Series, bond: pd.Series, rel: dict, upcoming: dict, fomc: list[str], warn=print) -> dict | None:
    out = {"asOf": str(spx.index[-1].date())}
    try:
        out["rebal"] = rebalance(eqtr, bond)
    except Exception as ex:  # noqa: BLE001
        warn(f"수급 캘린더: 리밸런싱 계산 실패 {str(ex)[:120]}")
    try:
        out["blackout"] = blackout(rel, upcoming, spx) if rel else None
    except Exception as ex:  # noqa: BLE001
        warn(f"수급 캘린더: 블랙아웃 계산 실패 {str(ex)[:120]}")
    out.update(tom_fomc(spx, fomc))
    nxt = [d for d in fomc if d > out["asOf"]]
    out["nextFomc"] = nxt[0] if nxt else None
    out["cal"] = calendar(spx, out.get("blackout"), fomc)
    return out
