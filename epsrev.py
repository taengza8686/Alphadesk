"""00-12 이익 추정치 수정 비율 (Earnings Revision Breadth) — S&P 500 애널리스트 EPS 상향·하향 집계.

- 데이터: Yahoo Finance(yfinance) epsRevisions(최근 7·30일 상향/하향 애널리스트 수) · epsTrend(현재·7·30·60·90일 전 컨센서스 EPS)
  기간 0q(이번 분기) · +1q(다음 분기) · 0y(올해 회계연도) · +1y(내년 회계연도).
- 수정 비율(breadth) = (상향 − 하향) ÷ (상향 + 하향) — Citi Earnings Revision Index와 같은 계산 방식.
- 근거: Howe·Unlu·Yan(2009, JAR) 시장 전체로 합친 애널리스트 의견 변화가 시장 초과수익·다음 분기 이익 성장을 예측.
  주의: Kothari·Lewellen·Warner(2006, JFE) 시장 전체 이익 뉴스와 주가는 같은 분기에 (−) 관계.
- 과거 이력은 무료로 받을 수 없어 매일 스냅숏을 빌드 캐시에 쌓는다(처음에는 7·30·60·90일 전 컨센서스로 EPS 변화만 복원).
"""
from __future__ import annotations

import datetime as dt
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

PERIODS = ["0q", "+1q", "0y", "+1y"]
PLAB = {"0q": "이번 분기", "+1q": "다음 분기", "0y": "올해", "+1y": "내년"}


def _num(v):
    try:
        v = float(v)
        return v if np.isfinite(v) else None
    except Exception:  # noqa: BLE001
        return None


def _r(v, k=1):
    return None if v is None or not np.isfinite(v) else round(float(v), k)


def fetch(tickers: list[str], warn=print) -> dict:
    import yfinance as yf

    def one(t):
        for _ in range(2):
            try:
                tk = yf.Ticker(t.replace(".", "-"))
                rv, tr = tk.eps_revisions, tk.eps_trend
                if rv is None or tr is None or not len(rv):
                    return t, None
                return t, {"rv": {r["period"]: r for r in rv.reset_index().to_dict("records")}, "tr": {r["period"]: r for r in tr.reset_index().to_dict("records")}}
            except Exception:  # noqa: BLE001
                time.sleep(1.5)
        return t, None
    with ThreadPoolExecutor(6) as ex:
        res = dict(ex.map(one, tickers))
    return {t: v for t, v in res.items() if v}


def table(raw: dict) -> pd.DataFrame:
    rows = []
    for t, v in raw.items():
        for p in PERIODS:
            a, b = v["rv"].get(p, {}), v["tr"].get(p, {})
            rows.append({"t": t, "p": p, "up7": _num(a.get("upLast7days")), "up30": _num(a.get("upLast30days")),
                         "dn7": _num(a.get("downLast7Days", a.get("downLast7days"))), "dn30": _num(a.get("downLast30days")),
                         "cur": _num(b.get("current")), "d7": _num(b.get("7daysAgo")), "d30": _num(b.get("30daysAgo")), "d60": _num(b.get("60daysAgo")), "d90": _num(b.get("90daysAgo"))})
    return pd.DataFrame(rows)


def _chg(g: pd.DataFrame, k: str, w: pd.Series) -> tuple:
    c = ((g.cur - g[k]) / g[k].abs()).replace([np.inf, -np.inf], np.nan)
    c = c[(g[k].abs() > 0.05)].clip(-0.5, 0.5).dropna()
    ww = w.reindex(g.loc[c.index, "t"].values).fillna(0).values
    cw = float((c.values * ww).sum() / ww.sum() * 100) if ww.sum() > 0 else np.nan
    return cw, float(c.median() * 100) if len(c) else np.nan


def summarize(df: pd.DataFrame, caps: dict, sectors: dict) -> dict:
    w = pd.Series(caps, dtype=float)
    per = {}
    for p in PERIODS:
        g = df[df.p == p].reset_index(drop=True)
        u, d, u7, d7 = g.up30.sum(), g.dn30.sum(), g.up7.sum(), g.dn7.sum()
        ent = {"label": PLAB[p], "n": int(g.cur.notna().sum()), "up30": int(u), "dn30": int(d), "up7": int(u7), "dn7": int(d7),
               "b30": _r((u - d) / (u + d) * 100) if u + d else None, "b7": _r((u7 - d7) / (u7 + d7) * 100) if u7 + d7 else None,
               "firmsUp": int(((g.up30.fillna(0) - g.dn30.fillna(0)) > 0).sum()), "firmsDn": int(((g.up30.fillna(0) - g.dn30.fillna(0)) < 0).sum())}
        for k in ("d7", "d30", "d60", "d90"):
            cw, md = _chg(g, k, w)
            ent["cw" + k[1:]] = _r(cw, 2); ent["md" + k[1:]] = _r(md, 2)
        per[p] = ent
    # 섹터별(내년 EPS, 30일)
    g = df[df.p == "+1y"].copy(); g["sec"] = g.t.map(sectors).fillna("기타")
    sec = []
    for s, x in g.groupby("sec"):
        u, d = x.up30.sum(), x.dn30.sum()
        cw, _ = _chg(x.reset_index(drop=True), "d30", w)
        cw90, _ = _chg(x.reset_index(drop=True), "d90", w)
        sec.append({"sec": s, "n": int(len(x)), "b30": _r((u - d) / (u + d) * 100) if u + d else None, "cw30": _r(cw, 2), "cw90": _r(cw90, 2)})
    sec.sort(key=lambda z: -(z["b30"] if z["b30"] is not None else -999))
    # 종목별 30일 수정폭 상·하위 (내년 EPS)
    g = g[(g.d30.abs() > 0.5) & g.cur.notna() & (g.cur * g.d30 > 0)].copy()   # EPS가 너무 작거나 부호가 바뀐 종목은 변화율이 무의미해 제외
    g["chg"] = (g.cur - g.d30) / g.d30.abs() * 100
    g["net"] = g.up30.fillna(0) - g.dn30.fillna(0)
    big = g[g.t.map(lambda t: caps.get(t, 0)).rank(ascending=False) <= 250]
    rec = lambda x: [{"t": r.t, "chg": _r(r.chg, 1), "up": int(r.up30 or 0), "dn": int(r.dn30 or 0), "sec": sectors.get(r.t, "")} for r in x.itertuples()]
    return {"per": per, "sec": sec, "topUp": rec(big.nlargest(12, "chg")), "topDn": rec(big.nsmallest(12, "chg"))}


def eps_revisions(tickers: list[str], caps: dict, sectors: dict, hist_path: Path, day: dt.date, warn=print) -> dict | None:
    raw = fetch(tickers, warn)
    if len(raw) < 100:
        warn(f"이익 추정치: Yahoo 응답 {len(raw)}개뿐 → 건너뜀")
        return None
    df = table(raw)
    out = summarize(df, caps, sectors)
    out.update({"asOf": day.isoformat(), "nFirms": len(raw), "of": len(tickers)})
    # 일별 이력(빌드 캐시)
    H = json.loads(hist_path.read_text()) if hist_path.exists() else []
    H = [h for h in H if h.get("d") != day.isoformat()]
    snap = {"d": day.isoformat()}
    for p in PERIODS:
        e = out["per"][p]; snap[p] = [e["b30"], e["b7"], e["cw30"], e["md30"]]
    H.append(snap); H.sort(key=lambda h: h["d"]); H = H[-3000:]
    hist_path.parent.mkdir(parents=True, exist_ok=True); hist_path.write_text(json.dumps(H))
    out["hist"] = H
    out["histDays"] = len(H)
    return out
