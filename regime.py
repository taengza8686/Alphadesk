"""00 Market Spectrum › Risk Regime — 교차자산 단기 지표로 Risk-On/Off 국면 점수(0~100)와 향후 1주 확률.

원칙
- 모든 지표는 '그날까지의 최근 3년(756거래일)' 안에서의 백분위로 바꾼다 → 미래 정보가 섞이지 않음.
- 지표 방향은 '높을수록 Risk-On'이 되도록 부호를 맞춘다.
- 5개 묶음(변동성·신용·금리/달러·교차자산 위험선호·시장 내부) 평균 → 총점.
- 1주 확률: 로지스틱 회귀(매년 재학습, 워크포워드) + 유사 국면 통계. 검증 성적은 학습에 쓰지 않은 기간만으로 계산.
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd

WIN, MINP = 756, 252          # 백분위 창(약 3년), 최소 1년
H = 5                         # 예측 시계: 5거래일
DD = -0.02                    # 하방 위험 기준: 5거래일 안에 종가가 -2% 이상 하락

SYMBOLS = ["^GSPC", "SPY", "RSP", "^VIX", "^VIX3M", "^VVIX", "HYG", "IEF", "DX-Y.NYB", "^FVX",
           "HG=F", "GC=F", "SPHB", "SPLV", "XLY", "XLP", "IWM"]

BUCKETS = [
    ("vol", "변동성", "옵션 시장이 보는 불안"),
    ("credit", "신용", "회사채(하이일드) 쪽 위험 회피"),
    ("rates", "금리·달러", "금리 급변·달러 강세 = 긴축 압력"),
    ("cross", "위험선호", "투자자가 실제로 사는 자산"),
    ("internal", "시장 내부", "상승의 폭과 추세"),
]

# key, 묶음, 이름, 설명, 부호(+1: 높을수록 Risk-On), 표시 단위
IND = [
    ("vix", "vol", "VIX 수준", "S&P 500 30일 내재변동성", -1, "pt"),
    ("vixts", "vol", "VIX / VIX3M", "1 넘으면 단기 불안 > 3개월 불안(역전)", -1, "x"),
    ("vvix", "vol", "VVIX", "VIX의 변동성(헤지 수요)", -1, "pt"),
    ("hyg20", "credit", "HYG/IEF 20일 변화", "하이일드 대비 국채 상대 성과", 1, "%"),
    ("hygma", "credit", "HYG/IEF 100일선 괴리", "신용 추세", 1, "%"),
    ("dxy20", "rates", "달러 인덱스 20일 변화", "달러 강세 = 위험회피", -1, "%"),
    ("rate20", "rates", "5년물 금리 20일 변동폭", "금리 급변(방향 무관) = 스트레스", -1, "bp"),
    ("cugold", "cross", "구리/금 20일 변화", "경기 기대 vs 안전자산", 1, "%"),
    ("beta", "cross", "고베타/저변동(SPHB/SPLV) 20일", "공격적 주식 선호", 1, "%"),
    ("discr", "cross", "경기소비재/필수소비재 20일", "경기민감 vs 방어", 1, "%"),
    ("small", "cross", "소형/대형(IWM/SPY) 20일", "소형주 위험선호", 1, "%"),
    ("ma50", "internal", "S&P 500 50일선 괴리", "추세", 1, "%"),
    ("breadth", "internal", "동일가중/시총가중(RSP/SPY) 20일", "상승이 넓게 퍼졌는지", 1, "%"),
    ("rvol", "internal", "S&P 500 20일 실현변동성", "실제 흔들림", -1, "%"),
]


def _close(px: dict, s: str) -> pd.Series | None:
    df = px.get(s)
    if df is None or not len(df):
        return None
    c = df["Close"] if isinstance(df, pd.DataFrame) else df
    c = pd.to_numeric(c, errors="coerce").dropna()
    c = c[~c.index.duplicated(keep="last")].sort_index()
    return c if len(c) > 60 else None


def build_raw(px: dict) -> tuple[pd.DataFrame, pd.Series]:
    spx = _close(px, "^GSPC")
    if spx is None:
        spx = _close(px, "SPY")
    idx = spx.index
    g = {s: (lambda c: None if c is None else c.reindex(idx).ffill(limit=5))(_close(px, s)) for s in SYMBOLS}
    lr = lambda a, b, n: np.log((g[a] / g[b]) / (g[a] / g[b]).shift(n)) * 100 if g.get(a) is not None and g.get(b) is not None else None
    raw = {}
    if g["^VIX"] is not None:
        raw["vix"] = g["^VIX"]
        if g["^VIX3M"] is not None:
            raw["vixts"] = g["^VIX"] / g["^VIX3M"]
    if g["^VVIX"] is not None:
        raw["vvix"] = g["^VVIX"]
    if g["HYG"] is not None and g["IEF"] is not None:
        r = g["HYG"] / g["IEF"]
        raw["hyg20"] = np.log(r / r.shift(20)) * 100
        raw["hygma"] = (r / r.rolling(100, min_periods=60).mean() - 1) * 100
    if g["DX-Y.NYB"] is not None:
        raw["dxy20"] = np.log(g["DX-Y.NYB"] / g["DX-Y.NYB"].shift(20)) * 100
    if g["^FVX"] is not None:
        raw["rate20"] = (g["^FVX"] - g["^FVX"].shift(20)).abs() * 100
    for k, a, b in [("cugold", "HG=F", "GC=F"), ("beta", "SPHB", "SPLV"), ("discr", "XLY", "XLP"), ("small", "IWM", "SPY"), ("breadth", "RSP", "SPY")]:
        v = lr(a, b, 20)
        if v is not None:
            raw[k] = v
    raw["ma50"] = (spx / spx.rolling(50, min_periods=40).mean() - 1) * 100
    raw["rvol"] = np.log(spx / spx.shift(1)).rolling(20, min_periods=15).std() * math.sqrt(252) * 100
    return pd.DataFrame(raw, index=idx), spx


def scores(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """지표 백분위(0~1, 높을수록 Risk-On) → 묶음 점수 → 총점(0~100)."""
    pct = pd.DataFrame(index=raw.index)
    for k, b, *_rest in IND:
        if k not in raw:
            continue
        sign = next(i[4] for i in IND if i[0] == k)
        p = raw[k].rolling(WIN, min_periods=MINP).rank(pct=True)
        pct[k] = p if sign > 0 else 1 - p + 1.0 / WIN
    pct = pct.clip(0, 1)
    bk = pd.DataFrame(index=raw.index)
    for b, *_ in BUCKETS:
        cols = [i[0] for i in IND if i[1] == b and i[0] in pct]
        if cols:
            bk[b] = pct[cols].mean(axis=1, skipna=True).where(pct[cols].notna().sum(axis=1) >= max(1, len(cols) // 2))
    total = bk.mean(axis=1, skipna=True).where(bk.notna().sum(axis=1) >= 3) * 100
    return pct, bk, total


def phase_of(level: float | None, chg: float | None) -> str | None:
    if level is None or chg is None or not np.isfinite(level) or not np.isfinite(chg):
        return None
    if level >= 50:
        return "Risk-On 강화" if chg >= 0 else "Risk-On 약화"
    return "Risk-Off 완화" if chg >= 0 else "Risk-Off 심화"


# ---------------------------------------------------------------- 1주 확률
def _fit_logit(X: np.ndarray, y: np.ndarray, l2: float = 1.0, it: int = 60) -> np.ndarray:
    """L2 로지스틱 회귀 (IRLS). X에 상수항 포함."""
    w = np.zeros(X.shape[1])
    R = np.eye(X.shape[1]) * l2
    R[0, 0] = 0
    for _ in range(it):
        z = np.clip(X @ w, -30, 30)
        p = 1 / (1 + np.exp(-z))
        W = p * (1 - p) + 1e-9
        g = X.T @ (y - p) - R @ w
        Hm = (X * W[:, None]).T @ X + R
        try:
            step = np.linalg.solve(Hm, g)
        except np.linalg.LinAlgError:
            break
        w += step
        if np.max(np.abs(step)) < 1e-7:
            break
    return w


def _pred(X, w):
    return 1 / (1 + np.exp(-np.clip(X @ w, -30, 30)))


def _auc(y, p):
    y = np.asarray(y); p = np.asarray(p)
    pos, neg = p[y == 1], p[y == 0]
    if not len(pos) or not len(neg):
        return None
    r = pd.Series(np.concatenate([pos, neg])).rank().values
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def forecast(bk: pd.DataFrame, total: pd.Series, spx: pd.Series, test_from: str = "2012-01-01") -> dict:
    df = bk.copy()
    df["total"] = total / 100
    df["chg5"] = (total - total.shift(5)) / 100
    feats = list(df.columns)
    c = spx.reindex(df.index)
    fwd = c.shift(-H) / c - 1
    fmin = pd.concat([c.shift(-k) for k in range(1, H + 1)], axis=1).min(axis=1) / c - 1
    side = (total >= 50).astype(float).where(total.notna())
    targets = {
        "up": (fwd > 0).astype(float).where(fwd.notna()),
        "dd": (fmin <= DD).astype(float).where(fmin.notna() & (c.shift(-H).notna())),
        "flip": (side.shift(-H) != side).astype(float).where(side.notna() & side.shift(-H).notna()),
    }
    D = df.dropna()
    out = {"features": feats, "horizon": H, "ddThreshold": DD}
    if len(D) < 600:
        return out
    Xall = np.column_stack([np.ones(len(D)), D[feats].values])
    dates = D.index
    years = sorted({d.year for d in dates if d >= pd.Timestamp(test_from)})
    val, now = {}, {}
    for tk, y in targets.items():
        yv = y.reindex(dates)
        oos_p, oos_y, oos_base = [], [], []
        calib = []
        for yr in years:
            te = (dates.year == yr) & yv.notna().values
            tr_end = pd.Timestamp(f"{yr}-01-01") - pd.Timedelta(days=10)   # 학습 데이터의 목표값이 시험 기간과 겹치지 않게
            trn = (dates <= tr_end) & yv.notna().values
            if trn.sum() < 500 or te.sum() == 0:
                continue
            w = _fit_logit(Xall[trn], yv.values[trn])
            p = _pred(Xall[te], w)
            oos_p += list(p); oos_y += list(yv.values[te]); oos_base += [float(yv.values[trn].mean())] * int(te.sum())
        if len(oos_y) > 200:
            P, Y, B = np.array(oos_p), np.array(oos_y), np.array(oos_base)
            brier, bbase = float(np.mean((P - Y) ** 2)), float(np.mean((B - Y) ** 2))
            qs = np.quantile(P, [0, .2, .4, .6, .8, 1])
            for i in range(5):
                m = (P >= qs[i]) & (P <= qs[i + 1] if i == 4 else P < qs[i + 1])
                if m.sum():
                    calib.append({"pred": round(float(P[m].mean()) * 100, 1), "actual": round(float(Y[m].mean()) * 100, 1), "n": int(m.sum())})
            hit = float(np.mean((P >= 0.5) == (Y == 1)))
            hit_base = float(np.mean((B >= 0.5) == (Y == 1)))
            val[tk] = {"n": len(Y), "from": str(dates[(dates.year == years[0])][0].date()) if years else None,
                       "brier": round(brier, 4), "brierBase": round(bbase, 4), "skill": round((1 - brier / bbase) * 100, 1) if bbase else None,
                       "auc": None if _auc(Y, P) is None else round(_auc(Y, P), 3), "hit": round(hit * 100, 1), "hitBase": round(hit_base * 100, 1),
                       "rate": round(float(Y.mean()) * 100, 1), "calib": calib}
        # 오늘 예측: 최근 5거래일(목표값 미확정)을 뺀 전체로 학습
        ok = yv.notna().values
        if ok.sum() > 500:
            w = _fit_logit(Xall[ok], yv.values[ok])
            now[tk] = {"p": round(float(_pred(Xall[-1:], w)[0]) * 100, 1), "base": round(float(yv.values[ok].mean()) * 100, 1),
                       "coef": {f: round(float(v), 3) for f, v in zip(["const"] + feats, w)}}
    # 유사 국면: 지금과 묶음 점수·5일 변화가 가장 비슷했던 과거 150일(최근 20거래일 제외)
    k = 150
    Z = D[feats].values
    cur = Z[-1]
    past = np.arange(len(D)) < len(D) - 20
    d2 = np.sqrt(((Z[past] - cur) ** 2).sum(axis=1))
    order = np.argsort(d2)[:k]
    pdates = dates[past][order]
    fr = fwd.reindex(pdates).dropna()
    fm = fmin.reindex(pdates).dropna()
    analog = None
    if len(fr) > 30:
        analog = {"n": int(len(fr)), "up": round(float((fr > 0).mean()) * 100, 1), "avg": round(float(fr.mean()) * 100, 2), "med": round(float(fr.median()) * 100, 2),
                  "dd": round(float((fm <= DD).mean()) * 100, 1), "years": sorted({int(d.year) for d in pdates})[-12:],
                  "examples": [str(d.date()) for d in sorted(pdates)[-5:]]}
    out.update({"validation": val, "now": now, "analog": analog, "testFrom": test_from})
    return out


def risk_regime(px: dict) -> dict | None:
    raw, spx = build_raw(px)
    pct, bk, total = scores(raw)
    tv = total.dropna()
    if len(tv) < 30:
        return None
    last = tv.index[-1]
    i = total.index.get_loc(last)
    sc = float(total.iloc[i])
    ch5 = float(total.iloc[i] - total.iloc[i - 5]) if i >= 5 and np.isfinite(total.iloc[i - 5]) else None
    ch20 = float(total.iloc[i] - total.iloc[i - 20]) if i >= 20 and np.isfinite(total.iloc[i - 20]) else None
    bks = []
    for b, name, desc in BUCKETS:
        items = []
        for k, bb, nm, ds, sign, unit in IND:
            if bb != b or k not in pct:
                continue
            p, r = pct[k], raw[k]
            pv = p.iloc[i]
            items.append({"key": k, "name": nm, "desc": ds, "unit": unit, "sign": sign,
                          "value": None if not np.isfinite(r.iloc[i]) else round(float(r.iloc[i]), 3),
                          "pct": None if not np.isfinite(pv) else round(float(pv) * 100, 1),
                          "chg5": None if i < 5 or not np.isfinite(pv) or not np.isfinite(p.iloc[i - 5]) else round(float(pv - p.iloc[i - 5]) * 100, 1)})
        bv = bk[b].iloc[i] if b in bk else np.nan
        b5 = bk[b].iloc[i - 5] if b in bk and i >= 5 else np.nan
        bks.append({"key": b, "name": name, "desc": desc, "score": None if not np.isfinite(bv) else round(float(bv) * 100, 1),
                    "chg5": None if not (np.isfinite(bv) and np.isfinite(b5)) else round(float(bv - b5) * 100, 1), "items": items})
    movers = sorted([dict(it, bucket=b["name"]) for b in bks for it in b["items"] if it["chg5"] is not None], key=lambda x: -abs(x["chg5"]))[:4]
    # 국면 이력(최근 2년) + 국면별 평균 이후 1주 수익률(전체 기간)
    hist = total.dropna()
    h2 = hist[hist.index >= last - pd.Timedelta(days=730)]
    spx2 = spx.reindex(h2.index)
    ph = pd.Series([phase_of(v, v - total.iloc[total.index.get_loc(d) - 5] if total.index.get_loc(d) >= 5 else np.nan) for d, v in hist.items()], index=hist.index)
    fwd = spx.shift(-H) / spx - 1
    pstat = []
    for nm in ["Risk-On 강화", "Risk-On 약화", "Risk-Off 완화", "Risk-Off 심화"]:
        f = fwd.reindex(ph[ph == nm].index).dropna()
        if len(f):
            pstat.append({"phase": nm, "days": int(len(f)), "share": round(len(f) / max(1, ph.notna().sum()) * 100, 1),
                          "avg": round(float(f.mean()) * 100, 2), "up": round(float((f > 0).mean()) * 100, 1)})
    fc = forecast(bk, total, spx)
    srcs = {s: (str(_close(px, s).index[0].date()) if _close(px, s) is not None else None) for s in SYMBOLS}
    return {"asOf": str(last.date()), "score": round(sc, 1), "chg5": None if ch5 is None else round(ch5, 1), "chg20": None if ch20 is None else round(ch20, 1),
            "phase": phase_of(sc, ch5), "buckets": bks, "movers": movers,
            "history": {"d": [str(d.date()) for d in h2.index], "score": [round(float(v), 1) for v in h2.values],
                        "spx": [None if not np.isfinite(v) else round(float(v), 2) for v in spx2.values]},
            "phaseStats": pstat, "historyFrom": str(hist.index[0].date()), "forecast": fc, "dataFrom": srcs,
            "method": "지표별 최근 3년 백분위(그날까지 데이터만) → 5개 묶음 평균 → 0~100. 국면 = 점수(50 기준) × 5거래일 방향."}
