"""00-13 신용 심리 — 초과 채권 프리미엄(EBP)·GZ 스프레드·연준 침체확률 · 시카고 연준 NFCI · 회사채 OAS.

근거
- Gilchrist·Zakrajšek(2012, AER): 회사채 스프레드 중 예상 부도위험으로 설명되지 않는 부분(EBP)이 신용시장 위험선호를 보여주고,
  1980년대 중반 이후 신용 스프레드의 경기 예측력은 대부분 EBP에서 나온다. 연준이 매달 EBP와 12개월 침체확률을 공개(FEDS Notes).
- 시카고 연준 NFCI: 105개 금융지표로 만든 주간 금융여건 지수(0 = 평균, + = 평균보다 긴축).
"""
from __future__ import annotations

import io

import numpy as np
import pandas as pd
import requests

EBP_URL = "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"


def _r(v, k=3):
    return None if v is None or not np.isfinite(v) else round(float(v), k)


def load_ebp(ua: dict) -> pd.DataFrame:
    t = requests.get(EBP_URL, headers=ua, timeout=60).text
    e = pd.read_csv(io.StringIO(t))
    e["date"] = pd.to_datetime(e["date"])
    return e.set_index("date").sort_index()


def _auc(s, y):
    s, y = np.asarray(s), np.asarray(y).astype(bool)
    p, n = s[y], s[~y]
    if not len(p) or not len(n):
        return None
    r = pd.Series(np.concatenate([p, n])).rank().values
    return _r((r[:len(p)].sum() - len(p) * (len(p) + 1) / 2) / (len(p) * len(n)), 3)


def _test(x: pd.Series, dd3: pd.Series, f12: pd.Series) -> dict:
    x = x.copy(); x.index = x.index.to_period("M").to_timestamp("M"); x = x.groupby(level=0).last()
    j = pd.concat([x.rename("x"), dd3.rename("dd"), f12.rename("f")], axis=1)
    jd = j.dropna(subset=["x", "dd"]); jf = j.dropna(subset=["x", "f"])
    qd = pd.qcut(jd.x, 5, labels=False, duplicates="drop")
    cuts = [_r(jd.x[qd == k].max(), 3) for k in range(5)]
    now = float(x.iloc[-1])
    bucket = next((k + 1 for k, c in enumerate(cuts) if c is not None and now <= c), 5)
    return {"from": str(jd.index[0].date()), "n": int(len(jd)), "auc": _auc(jd.x, jd.dd <= -0.10), "base": _r((jd.dd <= -0.10).mean() * 100, 1),
            "q": [{"lo": _r(jd.x[qd == k].min(), 2), "hi": _r(jd.x[qd == k].max(), 2), "dd": _r((jd.dd[qd == k] <= -0.10).mean() * 100, 1),
                   "f12": _r(jf.f[pd.qcut(jf.x, 5, labels=False, duplicates="drop") == k].mean() * 100, 1)} for k in range(5)],
            "bucket": bucket, "pct": _r((x <= now).mean() * 100, 0)}


def credit_sentiment(ebp: pd.DataFrame | None, fr: dict, spx: pd.Series) -> dict | None:
    spm = spx.resample("ME").last()
    idx = spm.index[:-3]
    dd3 = pd.Series({d: spx[(spx.index > d) & (spx.index <= d + pd.DateOffset(months=3))].min() / spx[spx.index <= d].iloc[-1] - 1 for d in idx})
    f12 = spm.shift(-12) / spm - 1
    out = {"tests": {}}
    if ebp is not None and len(ebp):
        e = ebp.dropna(subset=["ebp"])
        last = e.iloc[-1]
        out["ebp"] = {"asOf": str(e.index[-1].date())[:7], "ebp": _r(last["ebp"]), "gz": _r(last["gz_spread"]), "prob": _r(last["est_prob"] * 100, 1),
                      "chg3m": _r(last["ebp"] - e["ebp"].iloc[-4]) if len(e) > 4 else None, "chg1m": _r(last["ebp"] - e["ebp"].iloc[-2]) if len(e) > 2 else None,
                      "probChg3m": _r((last["est_prob"] - e["est_prob"].iloc[-4]) * 100, 1) if len(e) > 4 else None,
                      "pct": _r((e["ebp"] <= last["ebp"]).mean() * 100, 0), "gzPct": _r((e["gz_spread"] <= last["gz_spread"]).mean() * 100, 0),
                      "probMax": _r(e["est_prob"].max() * 100, 0)}
        out["histEbp"] = {"d": [str(d.date())[:7] for d in e.index], "ebp": [_r(v) for v in e["ebp"]], "gz": [_r(v) for v in e["gz_spread"]], "prob": [_r(v * 100, 1) for v in e["est_prob"]]}
        out["tests"]["ebp"] = _test(e["ebp"], dd3, f12)
        out["tests"]["gz"] = _test(e["gz_spread"], dd3, f12)
    nf = fr.get("NFCI")
    if nf is not None and len(nf):
        w = nf.dropna()
        out["nfci"] = {"asOf": str(w.index[-1].date()), "now": _r(w.iloc[-1]), "chg4w": _r(w.iloc[-1] - w.iloc[-5]) if len(w) > 5 else None, "pct": _r((w <= w.iloc[-1]).mean() * 100, 0),
                       "sub": {k: _r(fr[s].dropna().iloc[-1]) for k, s in (("anfci", "ANFCI"), ("risk", "NFCIRISK"), ("credit", "NFCICREDIT"), ("leverage", "NFCILEVERAGE")) if fr.get(s) is not None and len(fr[s].dropna())}}
        out["histNfci"] = {"d": [str(d.date()) for d in w.index], "v": [_r(v) for v in w], "anfci": [_r(v) for v in fr["ANFCI"].reindex(w.index)] if fr.get("ANFCI") is not None else None}
        out["tests"]["nfci"] = _test(w, dd3, f12)
    hy, ig = fr.get("BAMLH0A0HYM2"), fr.get("BAMLC0A0CM")
    if hy is not None and len(hy):
        hy = hy.dropna(); ig = ig.dropna().reindex(hy.index) if ig is not None else None
        out["oas"] = {"asOf": str(hy.index[-1].date()), "hy": _r(hy.iloc[-1], 2), "ig": _r(ig.iloc[-1], 2) if ig is not None else None,
                      "hyChg1m": _r(hy.iloc[-1] - hy.iloc[-22], 2) if len(hy) > 22 else None, "hyMin": _r(hy.min(), 2), "hyMax": _r(hy.max(), 2), "since": str(hy.index[0].date())}
        out["histOas"] = {"d": [str(d.date()) for d in hy.index], "hy": [_r(v, 2) for v in hy], "ig": [_r(v, 2) for v in ig] if ig is not None else None}
    rec = fr.get("USREC")
    if rec is not None and len(rec):
        out["usrec"] = {str(d.date())[:7]: int(v) for d, v in rec.dropna().items() if v >= 1}
    return out if len(out) > 1 else None
