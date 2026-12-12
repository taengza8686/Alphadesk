"""02-2 테마 로테이션 — site/themes.csv의 세부 테마(동일가중 지수)로 두 가지 4사분면 좌표와 주간 꼬리를 만든다.

① 로테이션 맵 (RRG와 같은 개념의 자체 계산식 · RRG/JdK는 RRG Research의 등록상표라 이름·식을 쓰지 않음)
   RS = 테마 지수 / 벤치마크(S&P 500 또는 유니버스 동일가중)  · 주간(금요일 종가)
   추세 T = (RS / RS의 10주 지수이동평균 − 1) × 100        → 가로축: 100 + T / σT
   모멘텀 M = T − T의 4주 전 값                               → 세로축: 100 + M / σM
   σ = 전체 테마·기간을 합친 표준편차(테마끼리 같은 눈금으로 비교) · 1σ = 1포인트
② 단순 수익률 사분면
   가로축 = 테마 3개월 수익률 − 전체 테마 3개월 수익률 중앙값 (%p)
   세로축 = 1개월 수익률 − 3개월 수익률 ÷ 3 (최근 한 달이 3개월 평균 속도보다 빠른가, %p)
"""
from __future__ import annotations

import csv
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

TAIL = 13          # 보내는 주간 점 개수(화면에서 4/8/13주 선택)
EMA_W, MOM_W = 10, 4


def load_theme_map(path: Path, stocks: list) -> dict[str, dict]:
    m = {}
    if path.exists():
        for r in csv.DictReader(open(path, encoding="utf-8-sig")):
            t = (r.get("ticker") or "").upper().strip()
            if t and r.get("theme"):
                m[t] = {"group": r.get("group") or "", "theme": r["theme"].strip()}
    for s in stocks:   # 사이트에서 추가한 종목: 직접 지정한 테마
        if s.get("userAdded") and s.get("userTheme") and s["ticker"] not in m:
            m[s["ticker"]] = {"group": s.get("userGroup") or "미분류", "theme": s["userTheme"]}
    return m


def _ew_index(closes: pd.DataFrame) -> pd.Series:
    """동일가중 지수: 매일 구성종목 수익률의 평균(극단값 ±50% 제한)을 누적. 상장 전·데이터 없는 날은 빠짐."""
    r = closes.pct_change(fill_method=None).clip(-0.5, 0.5)
    avg = r.mean(axis=1, skipna=True)
    avg[r.notna().sum(axis=1) == 0] = np.nan
    return (1 + avg.fillna(0)).cumprod() * 100


def theme_rotation(prices: dict, stocks: list, ysym, themes_csv: Path, bench_sym: str = "^GSPC") -> dict | None:
    tmap = load_theme_map(themes_csv, stocks)
    if bench_sym not in prices:
        return None
    bench = prices[bench_sym]["Close"].astype(float)
    bench = bench[~bench.index.duplicated(keep="last")]
    idx = bench.index[bench.index >= bench.index[-1] - pd.DateOffset(years=2)]
    cols, meta = {}, {}
    for s in stocks:
        t = s["ticker"]
        tm = tmap.get(t)
        df = prices.get(ysym(t))
        if not tm or df is None or not len(df):
            continue
        c = df["Close"].astype(float)
        c = c[~c.index.duplicated(keep="last")].reindex(idx)
        cols[t] = c
        meta[t] = (tm, s)
    if not cols:
        return None
    C = pd.DataFrame(cols)
    members = defaultdict(list)
    for t, (tm, s) in meta.items():
        members[(tm["group"], tm["theme"])].append(t)
    ew_all = _ew_index(C)
    benches = {"spx": bench.reindex(idx).ffill(), "ew": ew_all}
    # 테마 지수
    tidx, info = {}, {}
    for (g, th), ts in members.items():
        ti = _ew_index(C[ts])
        tidx[th] = ti
        sub = [meta[t][1] for t in ts]
        last = C[ts].iloc[-1]
        ma50 = C[ts].rolling(50, min_periods=40).mean().iloc[-1]
        ok = last.notna() & ma50.notna()
        info[th] = {"theme": th, "group": g, "n": len(ts), "cap": round(sum(x.get("mktCap") or 0 for x in sub) / 1e9, 1),
                    "breadth": None if ok.sum() == 0 else round(float((last[ok] > ma50[ok]).mean() * 100), 0),
                    "top": [x["ticker"] for x in sorted(sub, key=lambda x: -(x.get("mktCap") or 0))[:4]]}
    return _rotation_core(pd.DataFrame(tidx), benches, info, "테마")


def _rotation_core(T: pd.DataFrame, benches: dict, info: dict, label: str) -> dict:
    """일별 지수 수준 T(열 = 테마/섹터)와 벤치마크들 → 주간 RRG식 좌표·수익률 사분면 좌표·꼬리."""
    wk = T.resample("W-FRI").last().dropna(how="all")
    # 마지막 주가 아직 안 끝났으면(금요일 전) 마지막 거래일 값을 그 주의 점으로 씀 — resample이 이미 그렇게 처리
    wlab = [str(d.date()) for d in wk.index[-TAIL:]]
    wlab[-1] = str(T.index[-1].date())   # 이번 주가 아직 안 끝났으면 마지막 거래일로 표시
    out = {"asOf": str(T.index[-1].date()), "weeks": wlab, "themes": [], "method": __doc__.strip().split("\n\n")[0]}
    rrg = {}
    for bk, bs in benches.items():
        bw = bs.resample("W-FRI").last().reindex(wk.index)
        RS = wk.div(bw, axis=0) * 100
        trend = (RS / RS.ewm(span=EMA_W, adjust=False, min_periods=EMA_W).mean() - 1) * 100
        mom = trend - trend.shift(MOM_W)
        sx = float(np.nanstd(trend.values)) or 1.0
        sy = float(np.nanstd(mom.values)) or 1.0
        rrg[bk] = (100 + trend / sx, 100 + mom / sy)
    # ② 단순 수익률 (주간 시점마다): 3M = 13주, 1M = 4주(약 21거래일)
    r3 = (wk / wk.shift(13) - 1) * 100
    r1 = (wk / wk.shift(4) - 1) * 100
    med3 = r3.median(axis=1)
    sx2 = r3.sub(med3, axis=0)
    sy2 = r1 - r3 / 3
    tail_ix = wk.index[-TAIL:]
    rnd = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 2)  # noqa: E731
    for th in T.columns:
        d = dict(info[th])
        for bk, (X, Y) in rrg.items():
            d["rrg_" + bk] = [[rnd(X.at[w, th]), rnd(Y.at[w, th])] for w in tail_ix]
        d["ret"] = [[rnd(sx2.at[w, th]), rnd(sy2.at[w, th])] for w in tail_ix]
        d["r1M"], d["r3M"] = rnd(r1[th].iloc[-1]), rnd(r3[th].iloc[-1])
        if any(p[0] is not None for p in d["rrg_spx"]):
            out["themes"].append(d)
    out["med3M"] = rnd(med3.iloc[-1])
    print(f"   {label} 로테이션: {len(out['themes'])}개 · 주간 {len(tail_ix)}점 · 기준 {out['asOf']}")
    return out


# GICS 1단계 11개 섹터 ↔ SPDR Select Sector ETF (S&P 500 섹터 지수를 추종)
SECTORS = [("XLK", "정보기술", "Information Technology"), ("XLC", "커뮤니케이션", "Communication Services"),
           ("XLY", "경기소비재", "Consumer Discretionary"), ("XLF", "금융", "Financials"), ("XLV", "헬스케어", "Health Care"),
           ("XLI", "산업재", "Industrials"), ("XLP", "필수소비재", "Consumer Staples"), ("XLE", "에너지", "Energy"),
           ("XLB", "소재", "Materials"), ("XLU", "유틸리티", "Utilities"), ("XLRE", "부동산", "Real Estate")]


def sector_rotation(etf_px: dict, members: list, stock_by_t: dict, prices: dict, ysym, bench_sym: str = "^GSPC") -> dict | None:
    """02-2 섹터 로테이션: 11개 섹터 ETF 종가 · 벤치마크 S&P 500 또는 11개 섹터 동일가중.
    members = S&P 500 구성종목 [{ticker, sector(GICS 영문)}] → 섹터별 종목 수·시총·50일선 위 비율·대표 종목."""
    if bench_sym not in etf_px:
        return None
    bench = etf_px[bench_sym]["Close"].astype(float)
    bench = bench[~bench.index.duplicated(keep="last")]
    idx = bench.index[bench.index >= bench.index[-1] - pd.DateOffset(years=2)]
    cols = {}
    for etf, ko, en in SECTORS:
        df = etf_px.get(etf)
        if df is None or not len(df):
            continue
        c = df["Close"].astype(float)
        cols[f"{ko} ({etf})"] = c[~c.index.duplicated(keep="last")].reindex(idx).ffill()
    if len(cols) < 8:
        return None
    T = pd.DataFrame(cols)
    benches = {"spx": bench.reindex(idx).ffill(), "ew": _ew_index(T)}
    info = {}
    for etf, ko, en in SECTORS:
        name = f"{ko} ({etf})"
        if name not in T:
            continue
        ts = [m["ticker"] for m in members if (m.get("sector") or "") == en]
        st = [stock_by_t[t] for t in ts if t in stock_by_t]
        above = []
        for t in ts:
            df = prices.get(ysym(t))
            if df is None or len(df) < 50:
                continue
            cl = df["Close"].astype(float).dropna()
            if len(cl) >= 50:
                above.append(float(cl.iloc[-1]) > float(cl.iloc[-50:].mean()))
        info[name] = {"theme": name, "group": "GICS 섹터", "sector": en, "etf": etf, "n": len(ts),
                      "cap": round(sum(x.get("mktCap") or 0 for x in st) / 1e9, 1),
                      "breadth": round(sum(above) / len(above) * 100) if above else None,
                      "top": [x["ticker"] for x in sorted(st, key=lambda x: -(x.get("mktCap") or 0))[:4]]}
    return _rotation_core(T, benches, info, "섹터")
