"""01-8 경기침체 확률 (장단기 금리차 프로빗 · 뉴욕연준 방식) + 삼의 법칙.

① 뉴욕연준 공식 모델(Estrella·Trubin): P(12개월 뒤 침체) = Φ(α + β · 금리차)
   α = −0.5333, β = −0.6330 (1959.01–2009.12 추정, 뉴욕연준 공개값)
   금리차 = 10년 국채(월평균) − 3개월 국채(월평균, 할인율 → 채권등가수익률 환산)
② 재추정: 같은 형태의 프로빗을 1959년~(결과가 확정된 최근 시점)까지 다시 추정 + 표본 외(1990년~) 확장 창 예측 정확도(AUC).
③ 삼의 법칙(Sahm rule, 실시간): 실업률 3개월 평균이 직전 12개월 최저치보다 0.5%p 이상 오르면 침체 시작 신호(FRED SAHMREALTIME).
데이터: FRED — GS10, TB3MS, USREC(NBER 침체 월), SAHMREALTIME, UNRATE, 최근 월은 DGS10·DTB3 일간으로 보충.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

ALPHA, BETA = -0.5333, -0.6330


def _phi(x):
    """표준정규 누적분포(Abramowitz–Stegun 26.2.17, 오차 < 7.5e-8)."""
    x = np.asarray(x, float)
    t = 1.0 / (1.0 + 0.2316419 * np.abs(x))
    poly = t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))))
    p = 1.0 - np.exp(-0.5 * x * x) / math.sqrt(2 * math.pi) * poly
    return np.where(x >= 0, p, 1.0 - p)


def bey(d):
    """3개월 국채 할인율(%) → 채권등가수익률(%)."""
    d = np.asarray(d, float) / 100
    return 100 * 365 * d / (360 - 91 * d)


def _probit(X, y, iters=50):
    """프로빗 최대우도(뉴턴법). X에는 상수항 포함."""
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        z = X @ b
        p = np.clip(_phi(z), 1e-9, 1 - 1e-9)
        dens = np.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
        lam = np.where(y == 1, dens / p, -dens / (1 - p))
        g = X.T @ lam
        w = lam * (lam + z)
        Hm = -(X * w[:, None]).T @ X
        step = np.linalg.solve(Hm, g)
        b = b - step
        if np.abs(step).max() < 1e-8:
            break
    return b


def _auc(score, y):
    s, y = np.asarray(score), np.asarray(y)
    pos, neg = s[y == 1], s[y == 0]
    if not len(pos) or not len(neg):
        return None
    order = np.argsort(np.concatenate([pos, neg]))
    ranks = np.empty(len(order))
    ranks[order] = np.arange(1, len(order) + 1)
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def recession_model(fr: dict) -> dict | None:
    gs10, tb3, rec = fr.get("GS10"), fr.get("TB3MS"), fr.get("USREC")
    if gs10 is None or tb3 is None or rec is None:
        return None
    m = lambda s: s.resample("MS").mean()  # noqa: E731
    g, t = m(gs10), m(tb3)
    # 최근 월이 월간 시계열에 아직 없으면 일간(DGS10·DTB3)으로 보충(이번 달은 '월중 평균'으로 표시)
    partial = None
    d10, d3 = fr.get("DGS10"), fr.get("DTB3")
    if d10 is not None and d3 is not None and len(d10) and len(d3):
        dg, dt3 = m(d10), m(d3)
        for mo in dg.index:
            if mo > g.index[-1] and mo in dt3.index:
                g.loc[mo], t.loc[mo] = dg.loc[mo], dt3.loc[mo]
                partial = mo
        g, t = g.sort_index(), t.sort_index()
    spread = (g - pd.Series(bey(t.values), index=t.index)).dropna()
    spread = spread[spread.index >= "1959-01-01"]
    p_ny = pd.Series(_phi(ALPHA + BETA * spread.values), index=spread.index)

    # 침체 '시작' 12개월 뒤 여부 대신 뉴욕연준처럼 '12개월 뒤 그 달이 침체인가'(USREC_{t+12})
    r = rec.resample("MS").max().reindex(spread.index)
    y12 = r.shift(-12)
    ok = y12.notna()
    X = np.column_stack([np.ones(ok.sum()), spread[ok].values])
    b_all = _probit(X, y12[ok].values.astype(int))
    p_re = pd.Series(_phi(b_all[0] + b_all[1] * spread.values), index=spread.index)
    # 표본 외(1990~): 매달 그때 '결과가 확정된' 관측(12개월 전까지)만으로 추정
    oos_p, oos_y = [], []
    idx = spread.index
    for i in range(len(idx)):
        if idx[i] < pd.Timestamp("1990-01-01") or not np.isfinite(y12.iloc[i]):
            continue
        tr_end = i - 12
        tr = ok.iloc[:tr_end + 1]
        if tr.sum() < 240:
            continue
        Xt = np.column_stack([np.ones(tr.sum()), spread.iloc[:tr_end + 1][tr].values])
        bb = _probit(Xt, y12.iloc[:tr_end + 1][tr].values.astype(int))
        oos_p.append(float(_phi(bb[0] + bb[1] * spread.iloc[i])))
        oos_y.append(int(y12.iloc[i]))
    auc_oos = _auc(oos_p, oos_y)
    auc_ny = _auc(p_ny[ok].values, y12[ok].values.astype(int))

    # 과거 신호 점검: 뉴욕연준 확률이 30%를 처음 넘은 달 → 18개월 안에 침체 시작했나
    start = (r == 1) & (r.shift(1) == 0)
    starts = list(r.index[start.fillna(False)])
    sig, hits = [], 0
    above = p_ny >= 0.30
    first = above & ~above.shift(1, fill_value=False)
    last_sig = None
    for d0 in p_ny.index[first]:
        if last_sig is not None and (d0 - last_sig).days < 365 * 2:
            continue
        last_sig = d0
        nxt = next((s for s in starts if s >= d0), None)
        lead = (nxt.year - d0.year) * 12 + nxt.month - d0.month if nxt is not None else None
        ok_ = lead is not None and lead <= 18
        hits += ok_
        sig.append({"d": d0.strftime("%Y-%m"), "rec": nxt.strftime("%Y-%m") if nxt is not None else None, "lead": lead, "hit": bool(ok_)})

    sahm = fr.get("SAHMREALTIME")
    sahm_m = sahm.resample("MS").last().dropna() if sahm is not None else None
    last = spread.index[-1]
    fut = (last + pd.DateOffset(months=12)).strftime("%Y-%m")
    rec_m = r.dropna()
    return {
        "asOf": last.strftime("%Y-%m"), "partial": partial.strftime("%Y-%m") if partial is not None and partial == last else None,
        "spread": round(float(spread.iloc[-1]), 3), "spreadPrev": round(float(spread.iloc[-2]), 3),
        "pNY": round(float(p_ny.iloc[-1]) * 100, 2), "pNYPrev": round(float(p_ny.iloc[-2]) * 100, 2), "target": fut,
        "pRe": round(float(p_re.iloc[-1]) * 100, 2), "coefRe": [round(float(b_all[0]), 4), round(float(b_all[1]), 4)], "reSample": f"{spread.index[0].strftime('%Y-%m')}~{spread[ok].index[-1].strftime('%Y-%m')}",
        "aucNY": round(auc_ny, 3) if auc_ny else None, "aucOOS": round(auc_oos, 3) if auc_oos else None, "nOOS": len(oos_p),
        "signals": sig, "hit30": hits, "nSig30": len(sig),
        "sahm": round(float(sahm_m.iloc[-1]), 2) if sahm_m is not None and len(sahm_m) else None,
        "sahmAsOf": sahm_m.index[-1].strftime("%Y-%m") if sahm_m is not None and len(sahm_m) else None,
        "sahmMax12": round(float(sahm_m.iloc[-12:].max()), 2) if sahm_m is not None and len(sahm_m) >= 12 else None,
        "inRecession": bool(rec_m.iloc[-1] == 1) if len(rec_m) else None, "usrecAsOf": rec_m.index[-1].strftime("%Y-%m") if len(rec_m) else None,
        "hist": {"d": [x.strftime("%Y-%m") for x in spread.index], "spread": [round(float(v), 3) for v in spread], "p": [round(float(v) * 100, 2) for v in p_ny],
                 "pRe": [round(float(v) * 100, 2) for v in p_re], "rec": [None if not np.isfinite(v) else int(v) for v in r],
                 "sahm": [None if sahm_m is None or x not in sahm_m.index else round(float(sahm_m.loc[x]), 2) for x in spread.index]},
    }
