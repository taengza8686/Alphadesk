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
    # 종목별 수정폭 상·하위 (내년 EPS, 시총 상위 250개) — 1W·1M·3M (6M은 eps_revisions에서 자체 이력으로)
    g0 = g[g.t.map(lambda t: caps.get(t, 0)).rank(ascending=False) <= 250]
    movers = {}
    for lab, k, uk, dk in (("1W", "d7", "up7", "dn7"), ("1M", "d30", "up30", "dn30"), ("3M", "d90", None, None)):
        x = g0[(g0[k].abs() > 0.5) & g0.cur.notna() & (g0.cur * g0[k] > 0)].copy()   # EPS가 너무 작거나 부호가 바뀐 종목은 변화율이 무의미해 제외
        x["chg"] = (x.cur - x[k]) / x[k].abs() * 100
        rec = lambda z: [{"t": r.t, "chg": _r(r.chg, 1), "up": (int(getattr(r, uk) or 0) if uk else None), "dn": (int(getattr(r, dk) or 0) if dk else None),
                          "sec": sectors.get(r.t, "")} for r in z.itertuples()]
        movers[lab] = {"up": rec(x.nlargest(12, "chg")), "dn": rec(x.nsmallest(12, "chg")), "n": int(len(x))}
    return {"per": per, "sec": sec, "movers": movers, "topUp": movers["1M"]["up"], "topDn": movers["1M"]["dn"]}


def _six_month(df: pd.DataFrame, caps: dict, sectors: dict, tk_path: Path, day: dt.date) -> dict:
    """6M 변화: Yahoo는 90일 전까지만 주므로, 매일 저장한 종목별 [현재, 90일 전] 값으로 계산.
    오늘의 '90일 전 값'과 약 90일 전 스냅샷의 '현재 값'이 같아야(±2%) 같은 회계연도로 보고 쓴다 → 회계연도가 넘어간 종목은 자동 제외."""
    g = df[df.p == "+1y"].set_index("t")
    T = json.loads(tk_path.read_text()) if tk_path.exists() else {}
    T[day.isoformat()] = {t: [_r(r.cur, 4), _r(r.d90, 4)] for t, r in g.iterrows() if pd.notna(r.cur) and pd.notna(r.d90)}
    keep = sorted(T)[-140:]; T = {d: T[d] for d in keep}
    tk_path.parent.mkdir(parents=True, exist_ok=True); tk_path.write_text(json.dumps(T, separators=(",", ":")))
    first = dt.date.fromisoformat(keep[0])
    cand = [d for d in keep if 85 <= (day - dt.date.fromisoformat(d)).days <= 100]
    if not cand:
        return {"up": [], "dn": [], "n": 0, "pending": True, "since": first.isoformat(), "days": (day - first).days}
    ref = min(cand, key=lambda d: abs((day - dt.date.fromisoformat(d)).days - 91)); S = T[ref]
    top = {t for t, _ in sorted(caps.items(), key=lambda kv: -kv[1])[:250]}
    rows = []
    for t in top:
        if t not in g.index or t not in S:
            continue
        cur, d90 = g.at[t, "cur"], g.at[t, "d90"]
        c_then, base = S[t]
        if any(v is None or pd.isna(v) for v in (cur, d90, c_then, base)) or abs(base) <= 0.5 or cur * base <= 0:
            continue
        if abs(c_then - d90) > 0.02 * max(abs(d90), 0.01):
            continue                                   # 회계연도가 바뀌었거나 값이 맞지 않음
        rows.append({"t": t, "chg": _r((cur - base) / abs(base) * 100, 1), "up": None, "dn": None, "sec": sectors.get(t, "")})
    rows.sort(key=lambda z: -z["chg"])
    return {"up": rows[:12], "dn": rows[::-1][:12], "n": len(rows), "ref": ref}


def eps_revisions(tickers: list[str], caps: dict, sectors: dict, hist_path: Path, day: dt.date, warn=print) -> dict | None:
    raw = fetch(tickers, warn)
    if len(raw) < 100:
        warn(f"이익 추정치: Yahoo 응답 {len(raw)}개뿐 → 건너뜀")
        return None
    df = table(raw)
    out = summarize(df, caps, sectors)
    out.update({"asOf": day.isoformat(), "nFirms": len(raw), "of": len(tickers)})
    try:
        out["movers"]["6M"] = _six_month(df, caps, sectors, hist_path.parent / "epsrev_tk.json", day)
    except Exception as ex:  # noqa: BLE001
        warn(f"이익 추정치 6M 계산 실패: {ex}")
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
