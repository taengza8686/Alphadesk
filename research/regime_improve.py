"""Risk Regime 예측력 개선 후보 검증 (논문 기반 변수 추가 · 예측 대상 변경).

예측 대상(S&P 500, 다음 날부터):
  dd1m  : 향후 21거래일 중 종가가 오늘 대비 −5% 이하로 떨어진 적 있음
  dd3m  : 향후 63거래일 중 −10% 이하
  vol1m : 향후 21거래일 실현변동성(연환산, 로그) — 연속값
  up1m  : 21거래일 뒤 수익 > 0 (방향)
후보 변수
  vix, rv(HAR: 1·5·22일 실현변동성, Corsi 2009), vrp(VIX²/12 − 21일 실현분산, Bollerslev·Tauchen·Zhou 2009),
  turb(섹터 9개 수익률의 마할라노비스 거리 20일 평균, Kritzman·Li 2010),
  ar(흡수비율: 섹터 9개 공분산의 상위 2개 고유값 비중의 15일−1년 변화, Kritzman·Li·Page·Rigobon 2011),
  nfci(시카고 연준 금융여건지수, Adrian·Boyarchenko·Giannone 2019), credit(Baa−10년 스프레드 수준·3개월 변화),
  trend(S&P 500 ÷ 200일선 − 1), regime(현재 AlphaMining 점수)
검증: 2008년부터 매년 1월 1일 기준 그 10일 전까지 데이터로 학습(walk-forward) → 그 해 예측. AUC·Brier skill(대비: 학습기간 평균 발생률).
"""
import json, math, os, sys
from pathlib import Path
import numpy as np, pandas as pd, requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_data import download_prices  # noqa: E402
import regime as rg  # noqa: E402

SECT = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
r4 = lambda x: None if x is None or (isinstance(x, (float, np.floating)) and not np.isfinite(x)) else round(float(x), 4)


def fred(sid):
    r = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=60,
                     params={"series_id": sid, "api_key": os.environ.get("FRED_API_KEY", "").strip(), "file_type": "json", "observation_start": "1990-01-01"})
    return pd.Series({pd.Timestamp(o["date"]): pd.to_numeric(o["value"], errors="coerce") for o in r.json().get("observations", [])}).dropna().sort_index()


def auc(y, p):
    y = np.asarray(y); p = np.asarray(p); pos = p[y == 1]; neg = p[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    r = pd.Series(np.r_[pos, neg]).rank().values
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def zfit(X):
    m, s = np.nanmean(X, 0), np.nanstd(X, 0); s[s == 0] = 1
    return m, s


def walk(df, feats, target, kind="logit", start=2008, l2=1.0):
    """연도별 walk-forward. kind=logit(이진) / ols(연속). 반환: 예측 시리즈."""
    out = pd.Series(np.nan, index=df.index)
    for yr in range(start, df.index[-1].year + 1):
        cut = pd.Timestamp(f"{yr}-01-01") - pd.Timedelta(days=10)
        tr = df[(df.index <= cut)].dropna(subset=feats + [target])
        te = df[(df.index >= f"{yr}-01-01") & (df.index < f"{yr + 1}-01-01")].dropna(subset=feats)
        if len(tr) < 500 or not len(te):
            continue
        m, s = zfit(tr[feats].values)
        Xtr = np.c_[np.ones(len(tr)), (tr[feats].values - m) / s]; Xte = np.c_[np.ones(len(te)), (te[feats].values - m) / s]
        y = tr[target].values
        if kind == "logit":
            w = rg._fit_logit(Xtr, y, l2=l2); out.loc[te.index] = rg._pred(Xte, w)
        else:
            w = np.linalg.solve(Xtr.T @ Xtr + l2 * np.eye(Xtr.shape[1]), Xtr.T @ y); out.loc[te.index] = Xte @ w
    return out


def evaluate(df, pred, target, kind, start="2008-01-01"):
    d = pd.DataFrame({"p": pred, "y": df[target]}).loc[start:].dropna()
    if len(d) < 200:
        return None
    if kind == "logit":
        base = []
        for t in d.index:   # 기준: 그 해 학습기간 평균 발생률
            pass
        clim = pd.Series(np.nan, index=d.index)
        for yr in sorted(set(d.index.year)):
            cut = pd.Timestamp(f"{yr}-01-01") - pd.Timedelta(days=10)
            clim[d.index.year == yr] = df[target].loc[:cut].mean()
        bs = ((d.p - d.y) ** 2).mean(); bs0 = ((clim - d.y) ** 2).mean()
        return {"n": len(d), "auc": r4(auc(d.y, d.p)), "skill": r4((1 - bs / bs0) * 100), "rate": r4(d.y.mean() * 100)}
    sse = ((d.p - d.y) ** 2).sum()
    clim = pd.Series(np.nan, index=d.index)
    for yr in sorted(set(d.index.year)):
        cut = pd.Timestamp(f"{yr}-01-01") - pd.Timedelta(days=10)
        clim[d.index.year == yr] = df[target].loc[:cut].mean()
    sst = ((clim - d.y) ** 2).sum()
    return {"n": len(d), "r2oos": r4((1 - sse / sst) * 100), "corr": r4(d.p.corr(d.y))}


def main():
    px = download_prices(["^GSPC", "^VIX"] + SECT, 30)
    spx = px["^GSPC"]["Close"]; idx = spx.index
    vix = px["^VIX"]["Close"].reindex(idx).ffill(limit=3)
    lr = np.log(spx / spx.shift(1))
    df = pd.DataFrame(index=idx)
    rv = lambda n: np.sqrt((lr ** 2).rolling(n).mean() * 252) * 100  # noqa: E731
    df["vix"] = np.log(vix)
    df["rv1"], df["rv5"], df["rv22"] = np.log(np.abs(lr) * math.sqrt(252) * 100 + 1), np.log(rv(5)), np.log(rv(22))
    df["vrp"] = vix ** 2 / 12 - (lr ** 2).rolling(21).sum() * 1e4
    sec = pd.DataFrame({s: np.log(px[s]["Close"] / px[s]["Close"].shift(1)) for s in SECT}).reindex(idx)
    turb, arr = pd.Series(np.nan, index=idx), pd.Series(np.nan, index=idx)
    vals = sec.values
    for i in range(252, len(idx)):
        w = vals[i - 252:i]
        if np.isnan(w).any() or np.isnan(vals[i]).any():
            continue
        mu = w.mean(0); C = np.cov(w.T)
        try:
            dv = vals[i] - mu; turb.iloc[i] = float(dv @ np.linalg.solve(C, dv))
        except Exception:  # noqa: BLE001
            pass
        ev = np.linalg.eigvalsh(C); arr.iloc[i] = float(ev[-2:].sum() / ev.sum())
    df["turb"] = np.log(turb.rolling(20).mean())
    df["ar"] = (arr.rolling(15).mean() - arr.rolling(252).mean()) / arr.rolling(252).std()
    nfci = fred("NFCI").reindex(idx, method="ffill")
    df["nfci"] = nfci.shift(5)                       # 주간 발표 시차(다음 주 수요일) 반영
    baa = fred("BAA10Y").reindex(idx).ffill(limit=5)
    df["credit"] = baa; df["credit3m"] = baa - baa.shift(63)
    df["trend"] = spx / spx.rolling(200).mean() - 1
    try:
        rpx = download_prices(rg.SYMBOLS, 20); raw, _ = rg.build_raw(rpx); _, bk, tot = rg.scores(raw)
        df["regime"] = tot.reindex(idx)
    except Exception as ex:  # noqa: BLE001
        print("regime 실패", ex)
    p = spx.values; n = len(p)
    mn21 = pd.Series([p[i + 1:i + 22].min() / p[i] - 1 if i + 21 < n else np.nan for i in range(n)], index=idx)
    mn63 = pd.Series([p[i + 1:i + 64].min() / p[i] - 1 if i + 63 < n else np.nan for i in range(n)], index=idx)
    df["dd1m"] = (mn21 <= -0.05).astype(float).where(mn21.notna())
    df["dd3m"] = (mn63 <= -0.10).astype(float).where(mn63.notna())
    df["vol1m"] = np.log(np.sqrt((lr ** 2).rolling(21).mean().shift(-21) * 252) * 100)
    df["up1m"] = ((spx.shift(-21) / spx - 1) > 0).astype(float).where(spx.shift(-21).notna())
    df = df.loc["1999-06-01":]
    models = {
        "VIX만": ["vix"],
        "HAR 실현변동성": ["rv1", "rv5", "rv22"],
        "VIX+HAR (기준선)": ["vix", "rv1", "rv5", "rv22"],
        "+VRP": ["vix", "rv1", "rv5", "rv22", "vrp"],
        "+난기류·흡수비율": ["vix", "rv1", "rv5", "rv22", "turb", "ar"],
        "+금융여건·신용": ["vix", "rv1", "rv5", "rv22", "nfci", "credit", "credit3m"],
        "+추세": ["vix", "rv1", "rv5", "rv22", "trend"],
        "전체": ["vix", "rv1", "rv5", "rv22", "vrp", "turb", "ar", "nfci", "credit", "credit3m", "trend"],
    }
    out = {"from": str(df.index[0].date()), "to": str(df.index[-1].date()), "targets": {}}
    for tgt, kind in [("dd1m", "logit"), ("dd3m", "logit"), ("up1m", "logit"), ("vol1m", "ols")]:
        res = {}
        for nm, f in models.items():
            pr = walk(df, f, tgt, kind)
            res[nm] = evaluate(df, pr, tgt, kind)
        # 조합 예측(Rapach·Strauss·Zhou 2010): 변수 하나짜리 모델 예측의 단순 평균
        singles = ["vix", "rv22", "vrp", "turb", "ar", "nfci", "credit", "credit3m", "trend"]
        comb = pd.concat([walk(df, [v], tgt, kind) for v in singles], axis=1).mean(axis=1)
        res["단일변수 예측 평균(조합)"] = evaluate(df, comb, tgt, kind)
        # 현재 Risk Regime 점수(2011~ 비교, 학습 없이 순위만)
        if "regime" in df and kind == "logit":
            d = df.loc["2011-01-01":, ["regime", tgt]].dropna()
            res["현재 Risk Regime 점수(원값, 2011~)"] = {"n": len(d), "auc": r4(auc(d[tgt], -d["regime"]) if tgt != "up1m" else auc(d[tgt], d["regime"])), "skill": None}
            for nm in ["VIX+HAR (기준선)", "전체"]:
                res[nm + " (2011~)"] = evaluate(df, walk(df, models[nm], tgt, kind), tgt, kind, start="2011-01-01")
        # 단일 변수 원값 AUC (부호 자동)
        if kind == "logit":
            uni = {}
            for v in singles + ["regime"]:
                if v not in df:
                    continue
                d = df.loc["2008-01-01":, [v, tgt]].dropna(); a = auc(d[tgt], d[v])
                uni[v] = r4(max(a, 1 - a)) if a is not None else None
            res["_단일변수 AUC"] = uni
        out["targets"][tgt] = res
        print(f"::notice title=Improve {tgt}::" + json.dumps(res, ensure_ascii=False)[:3800])
    Path("research/out").mkdir(parents=True, exist_ok=True)
    Path("research/out/regime_improve.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
