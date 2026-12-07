"""00 Market Analysis › Risk Regime

v2 (2026-12)
- 예측 대상: 방향(1주 상승·국면 전환)은 검증상 예측력이 없어 제거하고, 예측 가능한 '하방 위험'으로 교체.
    dd1m  = 향후 21거래일 안에 S&P 500 종가가 오늘 대비 −5% 이하로 내려간 적이 있음
    dd3m  = 향후 63거래일 안에 −10% 이하
    vol1m = 향후 21거래일 실현변동성(연환산)
- 모델: 변수 하나짜리 모델 6개(실현변동성 HAR · VIX · 200일선 괴리 · Baa 스프레드 3개월 변화 · 금융 난기류 · EBP(2026-12 추가))의
  예측을 단순 평균(예측 결합, Rapach·Strauss·Zhou 2010). 매년 1월, 목표값이 그 해와 겹치지 않는 과거 데이터로만 재학습.
- 기존 14개 지표 0~100 점수·4단계 국면은 '현재 위험 체감도'로 유지(백분위는 그날까지의 최근 3년 기준).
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


def risk_regime(px: dict, baa: pd.Series | None = None, longpx: dict | None = None, ebp: pd.DataFrame | None = None) -> dict | None:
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
    mn21 = spx[::-1].rolling(21).min()[::-1].shift(-1) / spx - 1
    pstat = []
    for nm in ["Risk-On 강화", "Risk-On 약화", "Risk-Off 완화", "Risk-Off 심화"]:
        f = mn21.reindex(ph[ph == nm].index).dropna()
        if len(f):
            pstat.append({"phase": nm, "days": int(len(f)), "share": round(len(f) / max(1, ph.notna().sum()) * 100, 1),
                          "dd1m": round(float((f <= -0.05).mean()) * 100, 1), "mdd": round(float(f.clip(upper=0).mean()) * 100, 2)})
    try:
        risk = risk_forecast(longpx or px, baa, ebp)
    except Exception as ex:  # noqa: BLE001
        print("   하방 위험 모델 실패:", str(ex)[:150])
        risk = None
    srcs = {s: (str(_close(px, s).index[0].date()) if _close(px, s) is not None else None) for s in SYMBOLS}
    return {"asOf": str(last.date()), "score": round(sc, 1), "chg5": None if ch5 is None else round(ch5, 1), "chg20": None if ch20 is None else round(ch20, 1),
            "phase": phase_of(sc, ch5), "buckets": bks, "movers": movers,
            "history": {"d": [str(d.date()) for d in h2.index], "score": [round(float(v), 1) for v in h2.values],
                        "spx": [None if not np.isfinite(v) else round(float(v), 2) for v in spx2.values]},
            "phaseStats": pstat, "historyFrom": str(hist.index[0].date()), "risk": risk, "dataFrom": srcs, "version": 2,
            "method": "위험 체감도: 지표별 최근 3년 백분위(그날까지 데이터만) → 5개 묶음 평균 → 0~100. 국면 = 점수(50 기준) × 5거래일 방향."}


# ================================================================ v2 하방 위험 모델
SECT = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
RISK_SYMBOLS = ["^GSPC", "^VIX"] + SECT
TEST_START = 2008
# key, 이름, 입력 변수, 근거
RISK_MODELS = [
    ("har", "실현변동성 (HAR)", ["rv1", "rv5", "rv22"], "Corsi(2009) — 1·5·22일 실현변동성"),
    ("vix", "VIX", ["vix"], "옵션 시장 내재변동성"),
    ("trend", "200일선 괴리", ["trend"], "S&P 500 ÷ 200일 이동평균 − 1"),
    ("credit3m", "신용 스프레드 3개월 변화", ["credit3m"], "Baa 회사채 − 10년 국채(FRED BAA10Y)"),
    ("turb", "금융 난기류", ["turb"], "Kritzman·Li(2010) — 섹터 9개 수익률의 마할라노비스 거리"),
    ("ebp", "초과채권프리미엄 (EBP)", ["ebp"], "Gilchrist·Zakrajšek(2012) — 연준 FEDS Notes 월별 CSV"),
]
EBP_URL = "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"


def fetch_ebp() -> pd.DataFrame | None:
    """연준 EBP(월별). 연구 산출물이라 예고 없이 지연·수정될 수 있음."""
    import io, requests
    try:
        r = requests.get(EBP_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0 (AlphaMining)"})
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df["date"] = pd.to_datetime(df["date"])
        return df.set_index("date")[["ebp", "gz_spread"] + (["est_prob"] if "est_prob" in df else [])].astype(float)
    except Exception as ex:  # noqa: BLE001
        print("   EBP 수신 실패:", str(ex)[:120])
        return None
RISK_TARGETS = [  # key, 시계(거래일), 기준, 종류, 이름
    ("dd1m", 21, -0.05, "logit", "1개월 안 −5% 하락"),
    ("dd3m", 63, -0.10, "logit", "3개월 안 −10% 하락"),
    ("vol1m", 21, None, "ols", "향후 1개월 변동성"),
]


def risk_features(px: dict, baa: pd.Series | None = None, ebp: pd.DataFrame | None = None) -> pd.DataFrame:
    """예측 변수 + 목표값. 모든 변수는 그날 종가까지의 정보만 사용."""
    spx = _close(px, "^GSPC")
    if spx is None:
        raise ValueError("S&P 500 가격 없음")
    idx = spx.index
    lr = np.log(spx / spx.shift(1))
    df = pd.DataFrame(index=idx)
    df["spx"] = spx
    rv = lambda n: np.sqrt((lr ** 2).rolling(n, min_periods=n).mean() * 252) * 100  # noqa: E731
    df["rv1"] = np.log(np.abs(lr) * math.sqrt(252) * 100 + 1)
    df["rv5"], df["rv22"] = np.log(rv(5)), np.log(rv(22))
    vix = _close(px, "^VIX")
    df["vix"] = np.log(vix.reindex(idx).ffill(limit=3)) if vix is not None else np.nan
    df["trend"] = spx / spx.rolling(200, min_periods=200).mean() - 1
    if baa is not None and len(baa):
        b = pd.to_numeric(baa, errors="coerce").dropna().sort_index()
        b = b.reindex(idx.union(b.index)).ffill(limit=5).reindex(idx)
        df["credit"] = b
        df["credit3m"] = b - b.shift(63)
    else:
        df["credit"] = df["credit3m"] = np.nan
    # EBP: M월 값은 M+2월 1일부터 사용(실제로 12월 초에 10월 값까지 공개됨 → 발표 시차 반영)
    if ebp is not None and len(ebp):
        e = ebp["ebp"].dropna()
        e.index = [d + pd.offsets.MonthBegin(2) for d in e.index.to_period("M").to_timestamp()]
        df["ebp"] = e.reindex(idx.union(e.index)).ffill().reindex(idx)
        df["ebpMonth"] = pd.Series([(d - pd.offsets.MonthBegin(2)).strftime("%Y-%m") for d in e.index], index=e.index).reindex(idx.union(e.index)).ffill().reindex(idx)
    else:
        df["ebp"] = np.nan; df["ebpMonth"] = None
    secs = {s: _close(px, s) for s in SECT}
    if all(v is not None for v in secs.values()):
        sec = pd.DataFrame({s: np.log(v / v.shift(1)) for s, v in secs.items()}).reindex(idx)
        vals, turb = sec.values, np.full(len(idx), np.nan)
        for i in range(252, len(idx)):
            w = vals[i - 252:i]
            if np.isnan(w).any() or np.isnan(vals[i]).any():
                continue
            d = vals[i] - w.mean(0)
            try:
                turb[i] = float(d @ np.linalg.solve(np.cov(w.T), d))
            except np.linalg.LinAlgError:
                pass
        df["turbRaw"] = pd.Series(turb, index=idx).rolling(20, min_periods=15).mean()
        df["turb"] = np.log(df["turbRaw"])
    else:
        df["turb"] = df["turbRaw"] = np.nan
    # 목표값 (미래) — 오늘 다음 날부터
    mn21 = spx[::-1].rolling(21).min()[::-1].shift(-1) / spx - 1
    mn63 = spx[::-1].rolling(63).min()[::-1].shift(-1) / spx - 1
    df["mn21"], df["mn63"] = mn21, mn63
    df["dd1m"] = (mn21 <= -0.05).astype(float).where(mn21.notna())
    df["dd3m"] = (mn63 <= -0.10).astype(float).where(mn63.notna())
    fv = (lr ** 2)[::-1].rolling(21).mean()[::-1].shift(-1)
    df["vol1m"] = np.log(np.sqrt(fv * 252) * 100)
    return df


def _gap_cut(yr: int, h: int) -> pd.Timestamp:
    """그 해 예측에 쓸 학습 데이터의 마지막 날: 목표값(h거래일 뒤까지)이 1월 1일을 넘지 않게."""
    return pd.Timestamp(f"{yr}-01-01") - pd.tseries.offsets.BDay(h + 5)


def _walk(df: pd.DataFrame, feats: list[str], tgt: str, kind: str, h: int, start: int = TEST_START, l2: float = 1.0) -> pd.Series:
    out = pd.Series(np.nan, index=df.index)
    for yr in range(start, df.index[-1].year + 1):
        cut = _gap_cut(yr, h)
        tr = df.loc[:cut].dropna(subset=feats + [tgt])
        te = df.loc[(df.index >= f"{yr}-01-01") & (df.index < f"{yr + 1}-01-01")].dropna(subset=feats)
        if len(tr) < 500 or not len(te):
            continue
        m, s = tr[feats].mean().values, tr[feats].std().values.copy()
        s[~np.isfinite(s) | (s == 0)] = 1
        Xtr = np.c_[np.ones(len(tr)), (tr[feats].values - m) / s]
        Xte = np.c_[np.ones(len(te)), (te[feats].values - m) / s]
        y = tr[tgt].values
        if kind == "logit":
            out.loc[te.index] = _pred(Xte, _fit_logit(Xtr, y, l2=l2))
        else:
            R = l2 * np.eye(Xtr.shape[1]); R[0, 0] = 0
            out.loc[te.index] = Xte @ np.linalg.solve(Xtr.T @ Xtr + R, Xtr.T @ y)
    return out


def _clim(df: pd.DataFrame, tgt: str, h: int, index) -> pd.Series:
    """비교 기준: 그 해 학습에 쓸 수 있었던 과거 전체의 평균(발생률)."""
    c = pd.Series(np.nan, index=index)
    for yr in sorted(set(index.year)):
        c[index.year == yr] = df[tgt].loc[:_gap_cut(yr, h)].mean()
    return c


def risk_eval(df: pd.DataFrame, pred: pd.Series, tgt: str, kind: str, h: int, start=None, end=None) -> dict | None:
    d = pd.DataFrame({"p": pred, "y": df[tgt]}).dropna()
    if start:
        d = d.loc[start:]
    if end:
        d = d.loc[:end]
    if len(d) < 150:
        return None
    clim = _clim(df, tgt, h, d.index)
    r = lambda x, k=3: None if x is None or not np.isfinite(x) else round(float(x), k)  # noqa: E731
    if kind == "logit":
        bs, bs0 = float(((d.p - d.y) ** 2).mean()), float(((clim - d.y) ** 2).mean())
        P, Y = d.p.values, d.y.values
        qs = np.quantile(P, [0, .2, .4, .6, .8, 1])
        calib = []
        for i in range(5):
            m = (P >= qs[i]) & ((P <= qs[i + 1]) if i == 4 else (P < qs[i + 1]))
            if m.sum():
                calib.append({"pred": round(float(P[m].mean()) * 100, 1), "actual": round(float(Y[m].mean()) * 100, 1), "n": int(m.sum())})
        return {"n": int(len(d)), "from": str(d.index[0].date()), "to": str(d.index[-1].date()), "auc": r(_auc(Y, P)),
                "skill": r((1 - bs / bs0) * 100, 1), "rate": round(float(Y.mean()) * 100, 1), "calib": calib}
    sse, sst = float(((d.p - d.y) ** 2).sum()), float(((clim - d.y) ** 2).sum())
    return {"n": int(len(d)), "from": str(d.index[0].date()), "to": str(d.index[-1].date()),
            "r2": r((1 - sse / sst) * 100, 1), "corr": r(d.p.corr(d.y))}


def risk_predictions(df: pd.DataFrame) -> dict:
    """목표별: 단일 모델 walk-forward 예측들과 그 평균(결합)."""
    out = {}
    for tgt, h, _thr, kind, _nm in RISK_TARGETS:
        singles = {}
        for k, _n, feats, _src in RISK_MODELS:
            if df[feats].notna().all(axis=1).sum() > 600:
                singles[k] = _walk(df, feats, tgt, kind, h)
        comb = pd.concat(singles.values(), axis=1).mean(axis=1, skipna=True) if singles else pd.Series(np.nan, index=df.index)
        out[tgt] = {"comb": comb, "singles": singles}
    return out


def risk_forecast(px: dict, baa: pd.Series | None = None, ebp: pd.DataFrame | None = None) -> dict | None:
    df = risk_features(px, baa, ebp)
    P = risk_predictions(df)
    last = df.index[-1]
    out = {"asOf": str(last.date()), "targets": {}, "models": [{"key": k, "name": n, "src": s} for k, n, _f, s in RISK_MODELS],
           "testFrom": f"{TEST_START}-01-01"}
    r1 = lambda x, k=1: None if x is None or not np.isfinite(x) else round(float(x), k)  # noqa: E731
    for tgt, h, thr, kind, nm in RISK_TARGETS:
        comb = P[tgt]["comb"]
        oos = comb.dropna()
        if not len(oos):
            continue
        now = float(oos.iloc[-1])
        base = float(df[tgt].loc[:_gap_cut(last.year, h)].mean())
        models = []
        for k, n, _f, _s in RISK_MODELS:
            sp = P[tgt]["singles"].get(k)
            v = None if sp is None or not len(sp.dropna()) else float(sp.dropna().iloc[-1])
            models.append({"key": k, "name": n, "v": None if v is None else (r1(v * 100) if kind == "logit" else r1(math.exp(v)))})
        t = {"name": nm, "h": h, "kind": kind, "val": risk_eval(df, comb, tgt, kind, h), "models": models,
             "pctile": r1((oos <= now).mean() * 100)}
        if kind == "logit":
            t.update({"thr": thr, "p": r1(now * 100), "base": r1(base * 100), "ratio": r1(now / base, 2) if base else None})
        else:
            t.update({"vol": r1(math.exp(now)), "base": r1(math.exp(base)), "move1m": r1(math.exp(now) / math.sqrt(12))})
        out["targets"][tgt] = t
    # 최근 2년 이력(그 시점의 예측 = 그 해 초에 학습한 모델)
    h2 = df.index[df.index >= last - pd.Timedelta(days=730)]
    out["history"] = {"d": [str(d.date()) for d in h2], "spx": [r1(v, 2) for v in df["spx"].reindex(h2)],
                      "dd1m": [r1(v * 100) for v in P["dd1m"]["comb"].reindex(h2)],
                      "dd3m": [r1(v * 100) for v in P["dd3m"]["comb"].reindex(h2)],
                      "vol": [None if not np.isfinite(v) else r1(math.exp(v)) for v in P["vol1m"]["comb"].reindex(h2)]}
    x = df.iloc[-1]
    out["inputs"] = {"vix": r1(math.exp(x["vix"]), 2) if np.isfinite(x["vix"]) else None,
                     "rv22": r1(math.exp(x["rv22"]), 1) if np.isfinite(x["rv22"]) else None,
                     "trend": r1(x["trend"] * 100, 2), "credit": r1(x["credit"], 2), "credit3m": r1(x["credit3m"], 2),
                     "ebp": r1(x["ebp"], 2) if np.isfinite(x.get("ebp", np.nan)) else None, "ebpMonth": x.get("ebpMonth"),
                     "ebpPct": r1((df["ebp"].dropna().drop_duplicates() <= x["ebp"]).mean() * 100) if np.isfinite(x.get("ebp", np.nan)) else None,
                     "recProb": r1(float(ebp["est_prob"].dropna().iloc[-1]) * (100 if ebp["est_prob"].dropna().iloc[-1] <= 1 else 1)) if ebp is not None and "est_prob" in ebp and ebp["est_prob"].notna().any() else None,
                     "turbPct": r1((df["turbRaw"].dropna() <= x["turbRaw"]).mean() * 100) if np.isfinite(x.get("turbRaw", np.nan)) else None}
    out["dataFrom"] = {k: (str(df[f].dropna().index[0].date()) if df[f].notna().any() else None) for k, _n, f0, _s in RISK_MODELS for f in [f0[-1]]}
    return out
