"""00-11 평균 상관관계·분산 — 종목(섹터)들이 얼마나 한 방향으로 움직이는가.

근거
- Pollet·Wilson(2010, JFE): 종목 간 일별 수익률의 평균 상관관계가 다음 분기 시장 초과수익을 (+)로 예측.
  상관관계를 고정한 채 개별 종목 분산이 커지는 것은 미래 수익률과 (−) 관계.
- 시장 분산 ≈ 평균 상관관계 × 평균 종목 분산 (동일가중 근사).
- 긴 검증(1999~): SPDR 섹터 ETF 9개(XLB·XLE·XLF·XLI·XLK·XLP·XLU·XLV·XLY) — 생존 편향이 없음.
- 현재 수준: S&P 500 현재 구성종목(최근 5년) — 현재 구성종목만 써서 생존 편향이 있음.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SECT = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
WIN = 63


def _r(v, k=3):
    return None if v is None or not np.isfinite(v) else round(float(v), k)


def avg_corr_matrix(x: np.ndarray) -> float:
    """열마다 표준화한 뒤 평균의 분산으로 평균 쌍별 상관 계산: Var(Σz)=N+N(N−1)ρ̄."""
    x = x[:, ~np.isnan(x).any(axis=0)]
    n = x.shape[1]
    if n < 3:
        return np.nan
    sd = x.std(axis=0, ddof=1)
    x = x[:, sd > 0]; sd = sd[sd > 0]; n = x.shape[1]
    z = (x - x.mean(axis=0)) / sd
    v = z.sum(axis=1).var(ddof=1)
    return (v / n - 1) / (n - 1)


def rolling(R: pd.DataFrame, step=5, win=WIN):
    A = R.values
    out = []
    for i in range(win, len(R) + 1, step):
        w = A[i - win:i]
        ok = ~np.isnan(w).any(axis=0)
        w = w[:, ok]
        if w.shape[1] < 3:
            continue
        ac = avg_corr_matrix(w)
        av = float((w.var(axis=0, ddof=1) * 252).mean())          # 평균 종목 분산(연율)
        mv = float(w.mean(axis=1).var(ddof=1) * 252)             # 동일가중 지수 분산
        out.append((R.index[i - 1], ac, av, mv, w.shape[1]))
    if out and out[-1][0] != R.index[-1]:
        pass
    return pd.DataFrame(out, columns=["d", "ac", "av", "mv", "n"]).set_index("d")


def avg_correlation(sect: dict, tr: pd.Series, irx: pd.Series, members: dict) -> dict | None:
    S = pd.concat([sect[s].rename(s) for s in SECT if s in sect], axis=1).dropna()
    if S.shape[1] < 6:
        return None
    SR = S.pct_change().dropna()
    roll = rolling(SR)
    # 마지막 날 포함 보장
    last = rolling(SR.iloc[-WIN:], step=WIN)
    roll = pd.concat([roll[roll.index < SR.index[-1]], last])
    # 분기(비중첩) 검증: 분기 안 일별 수익률로 평균 상관 → 다음 분기 S&P 500 총수익 − 3개월 국채
    qs = SR.groupby(SR.index.to_period("Q"))
    keys = list(qs.groups.keys())
    rows = []
    for i, k in enumerate(keys[:-1]):
        x = qs.get_group(k)
        if len(x) < 40:
            continue
        nx = qs.get_group(keys[i + 1])
        if len(nx) < 40 and i + 1 == len(keys) - 1:
            continue
        e0 = tr[tr.index <= x.index[-1]].iloc[-1]; e1 = tr[tr.index <= nx.index[-1]].iloc[-1]
        rf = irx[irx.index <= x.index[-1]].iloc[-1] / 100 / 4
        rows.append({"q": str(k), "ac": avg_corr_matrix(x.values), "av": float((x.var() * 252).mean()), "fx": e1 / e0 - 1 - rf})
    qd = pd.DataFrame(rows)
    qq = pd.qcut(qd.ac, 5, labels=False)
    quint = [{"lo": _r(qd.ac[qq == k].min(), 2), "hi": _r(qd.ac[qq == k].max(), 2), "n": int((qq == k).sum()), "fx": _r(qd.fx[qq == k].mean() * 100, 2),
              "hit": _r((qd.fx[qq == k] > 0).mean() * 100, 0)} for k in range(5)]

    def oos(start):
        em, eh = [], []
        for i in range(len(qd)):
            if qd.q.iloc[i] < start or i < 20:
                continue
            t = qd.iloc[:i]
            b = np.polyfit(t.ac, t.fx, 1)
            em.append((qd.fx.iloc[i] - (b[0] * qd.ac.iloc[i] + b[1])) ** 2); eh.append((qd.fx.iloc[i] - t.fx.mean()) ** 2)
        return _r((1 - sum(em) / sum(eh)) * 100, 1) if eh else None
    post = qd[qd.q >= "2010Q1"]
    # 진행 중인 분기
    curq = SR.index[-1].to_period("Q")
    xq = SR[SR.index.to_period("Q") == curq]
    qtd = avg_corr_matrix(xq.values) if len(xq) >= 15 else None
    now_ac = float(roll.ac.iloc[-1])
    bucket = next((k + 1 for k in range(5) if quint[k]["hi"] is not None and now_ac <= quint[k]["hi"]), 5)
    out = {"asOf": str(SR.index[-1].date()), "since": str(SR.index[0].date()),
           "sec": {"now": _r(now_ac), "pct": _r((roll.ac <= now_ac).mean() * 100, 0), "median": _r(roll.ac.median()), "chg1m": _r(now_ac - roll.ac.iloc[-5], 3) if len(roll) > 5 else None,
                   "qtd": _r(qtd), "bucket": bucket, "avgVol": _r(np.sqrt(roll.av.iloc[-1]) * 100, 1), "mktVol": _r(np.sqrt(roll.mv.iloc[-1]) * 100, 1)},
           "test": {"n": int(len(qd)), "since": qd.q.iloc[0], "corr": _r(qd.ac.corr(qd.fx)), "corrPost2010": _r(post.ac.corr(post.fx)), "corrAv": _r(qd.av.corr(qd.fx)),
                    "quint": quint, "oos2008": oos("2008Q1"), "oos2012": oos("2012Q1"), "recent": qd.tail(6).assign(ac=lambda z: z.ac.round(3), fx=lambda z: (z.fx * 100).round(2))[["q", "ac", "fx"]].to_dict("records")},
           "histSec": {"d": [str(d.date()) for d in roll.index], "ac": [_r(v) for v in roll.ac]}}
    # S&P 500 구성종목
    if members:
        M = pd.concat([v.rename(k) for k, v in members.items() if v is not None and len(v) > WIN], axis=1)
        M = M[M.index >= M.index[-1] - pd.DateOffset(years=5, days=-10)]
        MR = M.pct_change().iloc[1:]
        MR = MR.where(np.isfinite(MR)).clip(-0.5, 0.5)   # 분할 미반영 등 데이터 오류로 보이는 ±50% 넘는 하루 변동은 잘라냄
        rs = rolling(MR, step=3)
        lastw = rolling(MR.iloc[-WIN:], step=WIN)
        rs = pd.concat([rs[rs.index < MR.index[-1]], lastw])
        if len(rs):
            ac = float(rs.ac.iloc[-1])
            r21 = avg_corr_matrix(MR.iloc[-21:].values)
            out["stk"] = {"now": _r(ac), "ac21": _r(r21), "pct": _r((rs.ac <= ac).mean() * 100, 0), "median": _r(rs.ac.median()), "n": int(rs.n.iloc[-1]),
                          "avgVol": _r(np.sqrt(rs.av.iloc[-1]) * 100, 1), "mktVol": _r(np.sqrt(rs.mv.iloc[-1]) * 100, 1), "since": str(rs.index[0].date()),
                          "avgVolPct": _r((rs.av <= rs.av.iloc[-1]).mean() * 100, 0)}
            out["histStk"] = {"d": [str(d.date()) for d in rs.index], "ac": [_r(v) for v in rs.ac], "avgVol": [_r(np.sqrt(v) * 100, 1) for v in rs.av],
                              "mktVol": [_r(np.sqrt(v) * 100, 1) for v in rs.mv]}
    return out
