"""00-3-2 통계적 점프 모델(Statistical Jump Model) 레짐 판별.

근거: Nystrup·Lindström·Madsen (2020) "Learning hidden Markov models with persistent states by penalizing jumps";
      Shu·Yu·Mulvey (2024) "Downside risk reduction using regime-switching signals: a statistical jump model approach".
모델: 특성 벡터 x_t를 K=2개 군집(강세/약세)에 배정하되, 군집이 바뀔 때마다 벌점 λ를 준다.
      목적함수 = Σ‖x_t − θ_{s_t}‖² + λ · (s_t ≠ s_{t−1}의 횟수)  →  λ=0이면 k-평균, λ가 클수록 국면이 덜 바뀜.
      추정: 중심(θ) 갱신 ↔ 동적계획법(비터비식)으로 최적 국면열 갱신을 반복(초기값 여러 번, 가장 낮은 목적함수 채택).
특성(Shu 외 2024와 같은 구성, S&P 500 일간 초과수익률만 사용):
      반감기 5·21·63일 지수가중 평균수익률, 지수가중 하방편차(로그), 지수가중 소르티노 비율 → 9개, 학습 구간 기준 표준화.
실시간 판단(미래 정보 없음): 학습된 중심으로 '그날까지의 데이터만' 써서 동적계획법을 앞으로만 진행했을 때의 마지막 국면.
λ 선택: 1990–2004년 데이터만으로 후보(10·25·50·100·200) 중 0/1 전략 샤프비율이 가장 높은 값을 고르고 이후 고정.
표본 외 검증: 2005년부터 매년 1월에 그 전까지의 데이터로 다시 학습 → 그해 실시간 국면으로 운용
      (강세 = S&P 500 총수익지수 보유, 약세 = 3개월 국채, 신호는 다음 거래일부터 적용, 매매비용 편도 0.05%).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HL = (5, 21, 63)
LAMBDAS = (10.0, 25.0, 50.0, 100.0, 200.0)
COST = 0.0005


def _close(df):
    if df is None or not len(df):
        return None
    s = (df["Close"] if "Close" in df else df.iloc[:, 0]).dropna()
    s.index = pd.to_datetime(s.index)
    return s[~s.index.duplicated()].sort_index()


def features(ex: pd.Series) -> pd.DataFrame:
    out = {}
    for h in HL:
        a = 1 - 0.5 ** (1 / h)
        m = ex.ewm(alpha=a, adjust=False).mean()
        dd = np.sqrt((np.minimum(ex, 0) ** 2).ewm(alpha=a, adjust=False).mean())
        out[f"ret{h}"] = m
        out[f"dd{h}"] = np.log(dd + 1e-8)
        out[f"sor{h}"] = m / (dd + 1e-8)
    return pd.DataFrame(out).iloc[max(HL):]


def _dp(X, th, lam):
    """최적 국면열(전체 구간, 뒤로 추적)."""
    T, K = len(X), len(th)
    L = ((X[:, None, :] - th[None, :, :]) ** 2).sum(-1)
    V = L[0].copy()
    back = np.zeros((T, K), dtype=np.int8)
    pen = lam * (1 - np.eye(K))
    for t in range(1, T):
        c = V[:, None] + pen                    # c[i, j] = i에서 j로
        back[t] = c.argmin(0)
        V = c.min(0) + L[t]
    s = np.empty(T, dtype=np.int8)
    s[-1] = V.argmin()
    for t in range(T - 1, 0, -1):
        s[t - 1] = back[t, s[t]]
    return s, float(V.min())


def _online(X, th, lam):
    """실시간 국면: 각 t에서 그때까지의 동적계획 값이 가장 작은 국면(앞으로만 진행)."""
    T, K = len(X), len(th)
    L = ((X[:, None, :] - th[None, :, :]) ** 2).sum(-1)
    V = L[0].copy()
    s = np.empty(T, dtype=np.int8)
    s[0] = V.argmin()
    margin = np.empty(T)
    margin[0] = abs(V[0] - V[1]) if K == 2 else 0
    pen = lam * (1 - np.eye(K))
    for t in range(1, T):
        V = (V[:, None] + pen).min(0) + L[t]
        V -= V.min()                             # 수치 안정
        s[t] = V.argmin()
        margin[t] = np.sort(V)[1] - np.sort(V)[0]
    return s, margin


def fit(X, lam, K=2, n_init=6, iters=25, seed=0):
    rng = np.random.default_rng(seed)
    best = None
    for k in range(n_init):
        idx = rng.choice(len(X), K, replace=False)
        th = X[idx].copy()
        prev = None
        for _ in range(iters):
            s, obj = _dp(X, th, lam)
            for j in range(K):
                if (s == j).any():
                    th[j] = X[s == j].mean(0)
            if prev is not None and np.array_equal(prev, s):
                break
            prev = s
        if best is None or obj < best[1]:
            best = (th.copy(), obj, s.copy())
    return best


def _order(th, cols):
    """강세 = 21일 평균수익률 특성이 더 큰 군집 → 0번, 약세 → 1번."""
    j = cols.index("ret21")
    return np.argsort(-th[:, j])


def _perf(r, d=252):
    r = pd.Series(r).dropna()
    if len(r) < 50:
        return None
    eq = (1 + r).cumprod()
    yrs = len(r) / d
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    vol = r.std() * np.sqrt(d)
    mdd = (eq / eq.cummax() - 1).min()
    return {"cagr": round(cagr * 100, 2), "vol": round(vol * 100, 2), "sharpe": round(float(r.mean() / r.std() * np.sqrt(d)), 2) if r.std() > 0 else None, "mdd": round(mdd * 100, 1)}


def jump_regime(px: dict) -> dict | None:
    tr, irx, spx = _close(px.get("^SP500TR")), _close(px.get("^IRX")), _close(px.get("^GSPC"))
    if tr is None or len(tr) < 3000:
        return None
    rf_d = ((irx.reindex(tr.index).ffill().fillna(2.0) / 100) / 252) if irx is not None else pd.Series(0.02 / 252, index=tr.index)
    r = tr.pct_change()
    ex = (r - rf_d).dropna()
    F = features(ex).dropna()
    cols = list(F.columns)
    years = sorted(set(F.index.year))

    def train(end_ts, lam):
        Xtr = F[F.index < end_ts]
        mu, sd = Xtr.mean(), Xtr.std().replace(0, 1)
        th, obj, s = fit(((Xtr - mu) / sd).values, lam)
        o = _order(th, cols)
        return th[o], mu, sd

    def run_online(th, mu, sd, lam, sl):
        Xs = ((F.loc[sl] - mu) / sd).values
        s, m = _online(Xs, th, lam)
        return pd.Series(s, index=F.loc[sl].index), pd.Series(m, index=F.loc[sl].index)

    def strat(states, idx):
        pos = (states.reindex(idx).shift(1) == 0).astype(float)    # 다음 날부터 적용
        rr = r.reindex(idx).fillna(0)
        rf = rf_d.reindex(idx).fillna(0)
        trade = pos.diff().abs().fillna(0)
        return pos * rr + (1 - pos) * rf - trade * COST, pos

    # ① λ 선택: 1990–2004 학습 구간 안에서(2000년까지 학습 → 2001–2004 검증)
    val_start, val_end = pd.Timestamp("2001-01-01"), pd.Timestamp("2005-01-01")
    lam_scores = {}
    for lam in LAMBDAS:
        th, mu, sd = train(val_start, lam)
        st, _ = run_online(th, mu, sd, lam, slice(F.index[0], val_end - pd.Timedelta(days=1)))
        idx = st[(st.index >= val_start)].index
        sr, _ = strat(st, idx)
        p = _perf(sr)
        lam_scores[lam] = p["sharpe"] if p and p["sharpe"] is not None else -9
    lam = max(lam_scores, key=lam_scores.get)

    # ② 표본 외: 2005년부터 매년 다시 학습
    oos_states, oos_margin = [], []
    for y in [y for y in years if y >= 2005]:
        th, mu, sd = train(pd.Timestamp(f"{y}-01-01"), lam)
        st, mg = run_online(th, mu, sd, lam, slice(F.index[0], pd.Timestamp(f"{y}-12-31")))
        oos_states.append(st[st.index.year == y])
        oos_margin.append(mg[mg.index.year == y])
        last_fit = (th, mu, sd)
    S = pd.concat(oos_states)
    M = pd.concat(oos_margin)
    idx = S.index
    sr, pos = strat(S, idx)
    bh = r.reindex(idx).fillna(0)
    perf = {"model": _perf(sr), "buyhold": _perf(bh)}
    post = idx >= pd.Timestamp("2020-01-01")
    perf_recent = {"model": _perf(sr[post]), "buyhold": _perf(bh[post])}

    # ③ 전체 기간 국면(차트용, 최신 학습 중심으로 '실시간' 방식 재계산) + 국면별 통계
    th, mu, sd = last_fit
    S_all, M_all = run_online(th, mu, sd, lam, slice(F.index[0], F.index[-1]))
    S_all.loc[S.index] = S        # 2005년 이후는 실제 표본 외 국면으로
    cur = int(S_all.iloc[-1])
    run_len = int(S_all[::-1].ne(cur).cumsum().eq(0).sum())
    stats = []
    for k, name in ((0, "강세"), (1, "약세")):
        m = S_all == k
        rr = r.reindex(S_all.index)[m]
        stats.append({"k": k, "name": name, "share": round(float(m.mean() * 100), 1),
                      "annRet": round(float(rr.mean() * 252 * 100), 1), "annVol": round(float(rr.std() * np.sqrt(252) * 100), 1),
                      "avgDays": round(float(m.sum() / max(1, ((S_all == k) & (S_all.shift(1) != k)).sum())), 0)})
    switches = S_all[S_all != S_all.shift(1)].iloc[1:]
    last_sw = [{"d": d.strftime("%Y-%m-%d"), "to": "강세" if v == 0 else "약세"} for d, v in switches.iloc[-12:].items()]
    cent = {c: [round(float(th[0][i]), 2), round(float(th[1][i]), 2)] for i, c in enumerate(cols)}
    xnow = ((F.iloc[-1] - mu) / sd)
    # 차트: 2년 일간 + 이전 주간
    base = spx.reindex(S_all.index).ffill() if spx is not None else tr.reindex(S_all.index)
    dfc = pd.DataFrame({"px": base, "s": S_all.astype(int)})
    cut = dfc.index[-1] - pd.Timedelta(days=730)
    old = dfc[dfc.index < cut].resample("W-FRI").agg({"px": "last", "s": lambda x: int(round(x.mean())) if len(x) else 0}).dropna()
    h = pd.concat([old, dfc[dfc.index >= cut]])
    eq_m = (1 + sr).cumprod()
    eq_b = (1 + bh).cumprod()
    eqw = pd.DataFrame({"m": eq_m, "b": eq_b}).resample("W-FRI").last().dropna()
    return {
        "asOf": S_all.index[-1].strftime("%Y-%m-%d"), "since": F.index[0].strftime("%Y-%m-%d"), "lambda": lam, "lambdaScores": {str(k): v for k, v in lam_scores.items()},
        "state": cur, "label": "강세(위험 선호)" if cur == 0 else "약세(위험 회피)", "runDays": run_len,
        "margin": round(float(M_all.iloc[-1]), 2), "marginPct": round(float((M_all < M_all.iloc[-1]).mean() * 100), 1),
        "exposure": 1.0 if cur == 0 else 0.0, "stats": stats, "switches": last_sw, "nSwitchesOOS": int((S != S.shift(1)).sum() - 1),
        "perf": perf, "perfRecent": perf_recent, "oosFrom": idx[0].strftime("%Y-%m-%d"), "bearShareOOS": round(float((S == 1).mean() * 100), 1),
        "features": {c: {"now": round(float(xnow[c]), 2), "bull": cent[c][0], "bear": cent[c][1]} for c in cols},
        "hist": {"d": [x.strftime("%Y-%m-%d") for x in h.index], "px": [round(float(v), 2) for v in h["px"]], "s": [int(v) for v in h["s"]]},
        "equity": {"d": [x.strftime("%Y-%m-%d") for x in eqw.index], "m": [round(float(v), 4) for v in eqw["m"]], "b": [round(float(v), 4) for v in eqw["b"]]},
    }
