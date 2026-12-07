"""Risk Regime v2 재검증 — 실제 화면에 들어가는 regime.py 코드 그대로 백테스트.

비교
  신모델  : 단일변수 5개(HAR·VIX·추세·신용 3개월 변화·난기류) 예측 평균, 매년 재학습(목표값이 시험 연도와 겹치지 않게 시차)
  구모델  : 기존 14개 지표 0~100 점수 → 같은 방식의 로지스틱(walk-forward)
검증 항목
  A. 표본 외 성과(AUC, Brier skill, 변동성 R²) 2008~
  B. 같은 기간(2011~) 신·구 비교
  C. 구간별 안정성(2008–13 / 2014–19 / 2020–)
  D. 예측 확률 5분위 → 이후 1·3·6개월·1·3년 S&P 500 수익률·최대낙폭
  E. 실제 −10% 하락 사례 직전 예측 확률
  F. 활용 예: 예측 변동성으로 비중 조절, 3개월 위험 확률 상위 20%에서 비중 축소 (S&P 500 총수익·단기국채, 비용 5bp)
"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_data import download_prices, _fred_api  # noqa: E402
import regime as rg  # noqa: E402

r = lambda x, k=2: None if x is None or (isinstance(x, (float, np.floating)) and not np.isfinite(x)) else round(float(x), k)  # noqa: E731
H = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252, "3Y": 756}


def fwd_stats(spx: pd.Series, dates) -> dict:
    out = {}
    for k, h in H.items():
        f = (spx.shift(-h) / spx - 1).reindex(dates).dropna()
        mn = (spx[::-1].rolling(h).min()[::-1].shift(-1) / spx - 1).reindex(dates).dropna()
        out[k] = {"n": int(len(f)), "mean": r(f.mean() * 100), "hit": r((f > 0).mean() * 100, 1), "mdd": r(mn.clip(upper=0).mean() * 100)}
    return out


def quintiles(score: pd.Series, spx: pd.Series, label: str) -> list:
    s = score.dropna()
    q = pd.qcut(s.rank(method="first"), 5, labels=False)
    rows = []
    for i in range(5):
        d = s.index[q == i]
        rows.append({"q": i + 1, "range": f"{r(s[d].min(), 1)}~{r(s[d].max(), 1)}", "label": label, **{"stats": fwd_stats(spx, d)}})
    return rows


def perf(ret: pd.Series) -> dict:
    ret = ret.dropna(); eq = (1 + ret).cumprod(); yrs = len(ret) / 252
    return {"cagr": r((eq.iloc[-1] ** (1 / yrs) - 1) * 100), "vol": r(ret.std() * math.sqrt(252) * 100),
            "sharpe": r(ret.mean() / ret.std() * math.sqrt(252)), "mdd": r((eq / eq.cummax() - 1).min() * 100), "final": r(eq.iloc[-1])}


def main():
    lpx = download_prices(rg.RISK_SYMBOLS + ["^SP500TR", "^IRX"], 30)
    baa = _fred_api(["BAA10Y"], 30).get("BAA10Y")
    ebp = rg.fetch_ebp()
    df = rg.risk_features(lpx, baa, ebp)
    P = rg.risk_predictions(df)
    _full = rg.RISK_MODELS
    rg.RISK_MODELS = [x for x in _full if x[0] != "ebp"]      # 비교용: EBP 넣기 전(5개)
    P5 = rg.risk_predictions(df)
    rg.RISK_MODELS = _full
    spx = df["spx"]
    out = {"from": str(df.index[0].date()), "to": str(df.index[-1].date()), "dataFrom": {k: str(v.index[0].date()) for k, v in lpx.items()},
           "baaFrom": None if baa is None else str(baa.index[0].date())}

    # 구모델 점수
    rpx = download_prices(rg.SYMBOLS, 20)
    raw, _ = rg.build_raw(rpx); _, _, tot = rg.scores(raw)
    df["old"] = tot.reindex(df.index)
    out["oldFrom"] = str(df["old"].dropna().index[0].date())

    # A·B·C
    A = {}
    for tgt, h, _t, kind, nm in rg.RISK_TARGETS:
        comb = P[tgt]["comb"]
        row = {"name": nm, "신모델(결합)": rg.risk_eval(df, comb, tgt, kind, h)}
        for k, n, _f, _s in rg.RISK_MODELS:
            if k in P[tgt]["singles"]:
                row[n] = rg.risk_eval(df, P[tgt]["singles"][k], tgt, kind, h)
        multi = rg._walk(df, ["vix", "rv1", "rv5", "rv22", "trend", "credit3m", "turb"], tgt, kind, h)
        row["참고: 5개 변수 한 모델"] = rg.risk_eval(df, multi, tgt, kind, h)
        # 같은 기간 신·구 비교 (구모델은 2007년 이후 데이터 → 2011년부터 시험)
        oldp = rg._walk(df, ["old"], tgt, kind, h, start=2011)
        row["2011~ 신모델"] = rg.risk_eval(df, comb, tgt, kind, h, start="2011-01-01")
        row["2011~ 구모델(14개 지표 점수)"] = rg.risk_eval(df, oldp, tgt, kind, h, start="2011-01-01")
        row["구간"] = {lab: rg.risk_eval(df, comb, tgt, kind, h, start=a, end=b)
                     for lab, a, b in [("2008–2013", "2008-01-01", "2013-12-31"), ("2014–2019", "2014-01-01", "2019-12-31"), ("2020–", "2020-01-01", None)]}
        row["v2 이전(5개, EBP 제외)"] = rg.risk_eval(df, P5[tgt]["comb"], tgt, kind, h)
        row["구간 · EBP 제외"] = {lab: rg.risk_eval(df, P5[tgt]["comb"], tgt, kind, h, start=a, end=b)
                              for lab, a, b in [("2008–2013", "2008-01-01", "2013-12-31"), ("2014–2019", "2014-01-01", "2019-12-31"), ("2020–", "2020-01-01", None)]}
        A[tgt] = row
        print(f"::notice title=V2 {tgt}::" + json.dumps({k: ({kk: vv for kk, vv in v.items() if kk != "calib"} if isinstance(v, dict) and "n" in v else v)
                                                       for k, v in row.items() if k != "구간"}, ensure_ascii=False)[:3900])
        print(f"::notice title=V2 {tgt} 구간::" + json.dumps({k: (v and {kk: vv for kk, vv in v.items() if kk != "calib"}) for k, v in row["구간"].items()}, ensure_ascii=False))
    out["validation"] = A

    # D. 5분위
    p3 = P["dd3m"]["comb"].loc["2008-01-01":]
    D = {"신모델 3개월 위험확률": quintiles(p3, spx, "dd3m"),
         "신모델 1개월 위험확률": quintiles(P["dd1m"]["comb"].loc["2008-01-01":], spx, "dd1m"),
         "구모델 점수(낮을수록 위험)": quintiles(-df["old"].loc["2008-01-01":], spx, "old")}
    out["quintiles"] = D
    for k, v in D.items():
        print(f"::notice title=V2 분위 {k}::" + json.dumps([{"q": x["q"], **{h: [x['stats'][h]['mean'], x['stats'][h]['mdd'], x['stats'][h]['hit']] for h in H}} for x in v], ensure_ascii=False))

    # E. 실제 −10% 하락 에피소드의 시작일(직전 63일 안에 다른 시작이 없을 때) 예측 확률
    y = df["dd3m"].loc["2008-01-01":].dropna()
    starts, lastd = [], None
    for d, v in y.items():
        if v == 1 and (lastd is None or (d - lastd).days > 120):
            starts.append(d)
        if v == 1:
            lastd = d
    allp = p3.dropna()
    E = []
    for d in starts:
        if d not in allp.index:
            continue
        pv = allp[d]
        E.append({"start": str(d.date()), "p3m": r(pv * 100, 1), "pctile": r((allp <= pv).mean() * 100, 0),
                  "p1m": r(P["dd1m"]["comb"].get(d, np.nan) * 100, 1), "minAfter": r(df["mn63"][d] * 100, 1),
                  "oldScore": r(df["old"].get(d, np.nan), 1)})
    out["episodes"] = E
    print("::notice title=V2 하락 사례::" + json.dumps(E, ensure_ascii=False)[:3900])

    # F. 활용 예
    tr = lpx["^SP500TR"]["Close"].reindex(df.index).ffill(limit=3)
    rf = (lpx["^IRX"]["Close"].reindex(df.index).ffill(limit=5) / 100 / 252).fillna(0)
    ret = tr.pct_change()
    pv = np.exp(P["vol1m"]["comb"])
    w_vol = (16 / pv).clip(upper=1.0)
    thr = p3.expanding(min_periods=252).quantile(0.8).shift(1)          # 그날 이전 예측들의 상위 20% 경계(과거만)
    w_dd = pd.Series(np.where(p3 > thr, 0.5, 1.0), index=p3.index).where(thr.notna())
    F = {}
    st = "2009-03-01"
    p35 = P5["dd3m"]["comb"].loc["2008-01-01":]
    thr5 = p35.expanding(min_periods=252).quantile(0.8).shift(1)
    w_dd5 = pd.Series(np.where(p35 > thr5, 0.5, 1.0), index=p35.index).where(thr5.notna())
    for nm, w in [("매수 후 보유", pd.Series(1.0, index=df.index)), ("예측 변동성 16% 목표 비중", w_vol), ("3개월 위험 상위 20%면 50% 비중", w_dd), ("같은 규칙 · EBP 제외", w_dd5)]:
        w = w.reindex(df.index).shift(1)      # 오늘 종가로 계산 → 다음 날 적용
        rr = (w * ret + (1 - w) * rf - w.diff().abs().fillna(0) * 0.0005).loc[st:]
        F[nm] = {**perf(rr), "avgW": r(w.loc[st:].mean() * 100, 1)}
    out["strategy"] = {"from": st, "rows": F}
    print("::notice title=V2 활용::" + json.dumps(F, ensure_ascii=False))
    Path("research/out").mkdir(parents=True, exist_ok=True)
    Path("research/out/regime_v2.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
