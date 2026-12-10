"""00-6 ADR(상승·하락 비율) — S&P 500 · Nasdaq-100 구성종목 일간 등락 종목 수로 계산.

- 일간 ADR = 상승 종목 수 ÷ 하락 종목 수 (보합 제외)
- 20일 ADR(%) = 최근 20거래일 상승 종목 수 합 ÷ 하락 종목 수 합 × 100  (국내에서 흔히 쓰는 '등락비율')
- 구성종목은 현재 기준(과거 편출입 미반영 → 생존 편향 있음)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

WIN = 20
AVG = {"m3": 63, "m6": 126, "y1": 252}


def _close(df):
    if df is None or not len(df):
        return None
    c = df["Close"] if "Close" in df else df.iloc[:, 0]
    return c[~c.index.duplicated(keep="last")]


def adr_series(prices: dict, tickers: list[str], idx_px=None) -> dict | None:
    cl = {t: _close(prices.get(t)) for t in tickers}
    cl = {t: c for t, c in cl.items() if c is not None and len(c) > 30}
    if len(cl) < max(20, len(tickers) * 0.6):
        return None
    px = pd.DataFrame(cl).sort_index()
    px = px[px.index.dayofweek < 5]
    r = px.pct_change(fill_method=None)
    have = px.notna() & px.shift(1).notna()
    adv = ((r > 0) & have).sum(axis=1)
    dec = ((r < 0) & have).sum(axis=1)
    unch = ((r == 0) & have).sum(axis=1)
    n = have.sum(axis=1)
    ok = n >= len(cl) * 0.8                       # 대부분 종목 가격이 있는 날만(휴장·데이터 결손일 제외)
    adv, dec, unch, n = adv[ok], dec[ok], unch[ok], n[ok]
    daily = adv / dec.replace(0, np.nan)
    a20 = adv.rolling(WIN).sum() / dec.rolling(WIN).sum().replace(0, np.nan) * 100
    d = pd.DataFrame({"adv": adv, "dec": dec, "unch": unch, "n": n, "daily": daily, "a20": a20}).dropna(subset=["a20"])
    if len(d) < 30:
        return None
    avg = {k: {"a20": round(float(d["a20"].iloc[-w:].mean()), 1), "daily": round(float(d["daily"].iloc[-w:].mean()), 2)} for k, w in AVG.items()}
    hist_a20 = d["a20"]
    pct = lambda v: round(float((hist_a20 <= v).mean() * 100), 0)  # noqa: E731
    last = d.iloc[-1]
    out = {
        "asOf": d.index[-1].strftime("%Y-%m-%d"), "members": len(tickers), "used": len(cl),
        "now": {"adv": int(last["adv"]), "dec": int(last["dec"]), "unch": int(last["unch"]), "daily": round(float(last["daily"]), 2) if np.isfinite(last["daily"]) else None,
                "a20": round(float(last["a20"]), 1), "a20Pct": pct(float(last["a20"]))},
        "avg": avg,
        "band": {"p10": round(float(hist_a20.quantile(0.10)), 1), "p90": round(float(hist_a20.quantile(0.90)), 1), "years": round(len(d) / 252, 1)},
        "hist": {"d": [x.strftime("%Y-%m-%d") for x in d.index], "a20": [round(float(x), 1) for x in d["a20"]],
                 "daily": [round(float(x), 2) if np.isfinite(x) else None for x in d["daily"]],
                 "adv": [int(x) for x in d["adv"]], "dec": [int(x) for x in d["dec"]]},
    }
    ic = _close(idx_px)
    if ic is not None:
        out["hist"]["px"] = [round(float(v), 2) if np.isfinite(v) else None for v in ic.reindex(d.index).ffill().values]
    return out
