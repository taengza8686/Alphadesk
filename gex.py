"""00-7 Market Gamma — 옵션 미결제약정(OI) 기반 딜러 감마 노출(GEX) 추정.

방식(SqueezeMetrics 2017 'naive' 가정): 딜러는 고객이 판 콜을 사고(+), 고객이 산 풋을 판(−) 상태라고 가정.
  GEX(계약) = 부호 × 감마 × OI × 100 × S² × 0.01   → 기초자산이 1% 움직일 때 딜러가 헤지로 사고팔 금액($)
- S&P 500 = ^SPX 옵션 + SPY 옵션 합산(SPY 행사가는 SPX/SPY 비율로 지수 수준 환산)
- Nasdaq-100 = QQQ 옵션(^NDX 옵션은 Yahoo의 OI가 너무 적어 제외), 행사가는 NDX/QQQ 비율로 환산
- 감마는 Black-Scholes. Yahoo의 IV는 장 마감 후 깨지는 경우가 많아(0.00001 등) 옵션 가격(호가 중간값 → 없으면 마지막 체결가)으로 IV를 다시 구하고,
  그래도 안 되면 같은 만기의 정상 IV를 행사가로 보간.
한계: OI는 전일 기준(장중 미반영)·딜러 포지션 방향은 가정·0DTE 장중 흐름 미반영.
"""
from __future__ import annotations

import datetime as dt
import math
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

NY = ZoneInfo("America/New_York")
R = 0.041           # 무위험금리(연) — 연방기금 4.00–4.25% 근처
DIV = {"^SPX": 0.012, "SPY": 0.012, "QQQ": 0.006}
MAX_DAYS = 400      # 이 기간 안의 만기만 사용
SQ2PI = math.sqrt(2 * math.pi)


def _ncdf(x):
    """표준정규 누적분포(Abramowitz–Stegun 26.2.17, 오차 < 7.5e-8) — scipy 없이 벡터 계산."""
    x = np.asarray(x, float)
    t = 1.0 / (1.0 + 0.2316419 * np.abs(x))
    poly = t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))))
    p = 1.0 - np.exp(-0.5 * x * x) / SQ2PI * poly
    return np.where(x >= 0, p, 1.0 - p)


def _bs_price(S, K, T, sig, q, call):
    sq = sig * np.sqrt(T)
    d1 = (np.log(S / K) + (R - q + 0.5 * sig * sig) * T) / sq
    d2 = d1 - sq
    if call:
        return S * np.exp(-q * T) * _ncdf(d1) - K * np.exp(-R * T) * _ncdf(d2)
    return K * np.exp(-R * T) * _ncdf(-d2) - S * np.exp(-q * T) * _ncdf(-d1)


def _gamma(S, K, T, sig, q):
    sq = sig * np.sqrt(T)
    d1 = (np.log(S / K) + (R - q + 0.5 * sig * sig) * T) / sq
    return np.exp(-q * T) * np.exp(-0.5 * d1 * d1) / SQ2PI / (S * sq)


def _implied_vol(px, S, K, T, q, call):
    """벡터 이분법(40회). 가격이 내재가치 이하·상한 초과면 NaN."""
    px, K = np.asarray(px, float), np.asarray(K, float)
    lo, hi = np.full(px.shape, 0.01), np.full(px.shape, 4.0)
    plo, phi = _bs_price(S, K, T, lo, q, call), _bs_price(S, K, T, hi, q, call)
    ok = (px > plo) & (px < phi) & np.isfinite(px)
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        pm = _bs_price(S, K, T, mid, q, call)
        up = pm < px
        lo, hi = np.where(up, mid, lo), np.where(up, hi, mid)
    iv = 0.5 * (lo + hi)
    return np.where(ok, iv, np.nan)


def _chain(sym: str, now: dt.datetime, log):
    """심볼의 옵션 체인 → DataFrame[K, T, oi, iv, call, exp] + 현재가."""
    import yfinance as yf
    tk = yf.Ticker(sym)
    hist = tk.history(period="5d")
    S = float(hist["Close"].dropna().iloc[-1])
    q = DIV.get(sym, 0.0)
    rows = []
    exps = list(tk.options or [])
    for e in exps:
        expiry = dt.datetime.combine(dt.date.fromisoformat(e), dt.time(16, 0), NY)
        T = (expiry - now).total_seconds() / (365.25 * 86400)
        if T <= 0.5 / 365.25 or T * 365.25 > MAX_DAYS:      # 이미 끝났거나 마감 시점에 만기가 반나절도 안 남은 것 제외
            continue
        T = max(T, 1 / (365.25 * 24))       # 만기 직전 감마 폭주 방지(최소 1시간)
        ch = None
        for att in range(3):
            try:
                ch = tk.option_chain(e)
                break
            except Exception:  # noqa: BLE001
                time.sleep(1 + att)
        if ch is None:
            log(f"감마: {sym} {e} 체인 실패")
            continue
        for call, df in ((True, ch.calls), (False, ch.puts)):
            if df is None or not len(df):
                continue
            d = df[["strike", "openInterest", "bid", "ask", "lastPrice", "impliedVolatility"]].copy()
            d["oi"] = d["openInterest"].fillna(0).astype(float)
            d = d[(d["oi"] > 0) & (d["strike"] > S * 0.5) & (d["strike"] < S * 1.6)]
            if not len(d):
                continue
            mid = np.where((d["bid"] > 0) & (d["ask"] > 0), (d["bid"] + d["ask"]) / 2, d["lastPrice"])
            iv = _implied_vol(mid, S, d["strike"].values, T, q, call)
            yiv = d["impliedVolatility"].values
            iv = np.where(np.isfinite(iv), iv, np.where((yiv > 0.03) & (yiv < 3), yiv, np.nan))
            rows.append(pd.DataFrame({"K": d["strike"].values, "T": T, "oi": d["oi"].values, "iv": iv, "call": call, "exp": e}))
    if not rows:
        return None, S
    df = pd.concat(rows, ignore_index=True)
    # 만기별 IV 곡선: 외가격(OTM) 옵션(콜 K≥S, 풋 K≤S)의 IV만 써서 행사가 순으로 정렬 → 이동중앙값으로 매끈하게 →
    # 같은 행사가의 콜·풋에 같은 IV 적용(풋-콜 패리티). 내가격 옵션은 체결이 드물고 마지막 체결가가 오래돼 IV가 크게 틀어짐.
    out = []
    for e, g in df.groupby("exp"):
        otm = g[((g["call"]) & (g["K"] >= S)) | ((~g["call"]) & (g["K"] <= S))].dropna(subset=["iv"])
        otm = otm[(otm["iv"] > 0.04) & (otm["iv"] < 2.0)].sort_values("K")
        if len(otm) < 3:
            continue
        sm = otm.groupby("K")["iv"].median()
        sm = sm.rolling(5, center=True, min_periods=1).median()
        g = g.copy()
        g["iv"] = np.interp(g["K"], sm.index.values, sm.values)
        out.append(g)
    df = pd.concat(out, ignore_index=True) if out else None
    return df, S


def _gex(df: pd.DataFrame, S: float, q: float, scale: float):
    """계약별 GEX($, 1%당). scale = 지수/기초자산 비율(행사가를 지수 수준으로)."""
    g = _gamma(S, df["K"].values, df["T"].values, df["iv"].values, q)
    sign = np.where(df["call"].values, 1.0, -1.0)
    return sign * g * df["oi"].values * 100 * S * S * 0.01


def _profile(parts, spot_idx: float, grid: np.ndarray):
    """지수가 grid(비율)로 움직였다고 가정할 때 순GEX($bn). 각 기초자산은 같은 비율로 움직인다고 봄. IV·만기는 고정."""
    tot = np.zeros(len(grid))
    for df, S, q, _ in parts:
        K, T, iv, oi = df["K"].values, df["T"].values, df["iv"].values, df["oi"].values
        sign = np.where(df["call"].values, 1.0, -1.0)
        for i, m in enumerate(grid):
            s = S * m
            tot[i] += float(np.sum(sign * _gamma(s, K, T, iv, q) * oi * 100 * s * s * 0.01))
    return tot / 1e9


def index_gamma(name: str, idx_sym: str, legs: list[str], step: float, log, now: dt.datetime | None = None):
    import yfinance as yf
    now = now or dt.datetime.now(NY)
    spot = float(yf.Ticker(idx_sym).history(period="5d")["Close"].dropna().iloc[-1])
    parts, info = [], []
    for sym in legs:
        df, S = _chain(sym, now, log)
        if df is None or not len(df):
            log(f"감마: {sym} 옵션 데이터 없음")
            continue
        q = DIV.get(sym, 0.0)
        scale = spot / S
        df["G"] = _gex(df, S, q, scale)
        df["Kx"] = df["K"] * scale
        df["dte"] = df["T"] * 365.25
        parts.append((df, S, q, scale))
        info.append({"sym": sym, "px": round(S, 2), "contracts": int(len(df)), "oi": int(df["oi"].sum()),
                     "net": round(float(df["G"].sum()) / 1e9, 2), "expiries": int(df["exp"].nunique())})
    if not parts:
        return None
    allc = pd.concat([p[0] for p in parts], ignore_index=True)
    net = float(allc["G"].sum()) / 1e9

    def bars(sel):
        d = allc[sel & (allc["Kx"].between(spot * 0.9, spot * 1.1))]
        b = (d["Kx"] / step).round() * step
        c = d[d["call"]].groupby(b[d["call"]])["G"].sum() / 1e9
        p = d[~d["call"]].groupby(b[~d["call"]])["G"].sum() / 1e9
        ks = sorted(set(c.index) | set(p.index))
        return {"k": [round(float(k), 2) for k in ks], "c": [round(float(c.get(k, 0)), 4) for k in ks], "p": [round(float(p.get(k, 0)), 4) for k in ks]}

    b_all = bars(allc["dte"] >= 0)
    b_30 = bars(allc["dte"] <= 30)
    b_0 = bars(allc["dte"] <= 1.5)
    # 벽(Unusual Whales 등과 같은 정의): 콜 벽 = 현재가 위에서 콜 GEX 최대 행사가,
    # 풋 벽 = 현재가 아래에서 풋 GEX(음수) 절대값 최대 행사가. 위치와 무관한 최대 집중 행사가는 따로.
    K_, C_, P_ = (np.array(b_all[x], dtype=float) for x in ("k", "c", "p"))
    up, dn = K_ > spot, K_ < spot
    cw = float(K_[up][int(np.argmax(C_[up]))]) if up.any() else None
    pw = float(K_[dn][int(np.argmin(P_[dn]))]) if dn.any() else None
    top = None
    if len(K_):
        tot = np.abs(C_) + np.abs(P_)
        i = int(np.argmax(tot))
        tk = float(K_[i])
        rows = allc[((allc["Kx"] / step).round() * step == tk)]
        by = rows.groupby("exp")["G"].apply(lambda g: float(np.abs(g).sum()))
        top = {"k": tk, "pct": round((tk / spot - 1) * 100, 2), "share": round(float(tot[i] / tot.sum() * 100), 1),
               "c": round(float(C_[i]), 2), "p": round(float(P_[i]), 2),
               "exp": str(by.idxmax()) if len(by) else None, "expShare": round(float(by.max() / by.sum() * 100), 1) if len(by) and by.sum() > 0 else None}
    grid = np.round(np.arange(0.90, 1.1001, 0.005), 4)
    prof = _profile(parts, spot, grid)
    flip = None
    sgn = np.sign(prof)
    cross = [i for i in range(len(grid) - 1) if sgn[i] != sgn[i + 1] and sgn[i] != 0]
    if cross:
        i = min(cross, key=lambda j: abs(grid[j] - 1))
        x0, x1, y0, y1 = grid[i], grid[i + 1], prof[i], prof[i + 1]
        flip = round(float(spot * (x0 - y0 * (x1 - x0) / (y1 - y0))), 1)
    # 만기 구간별 비중
    near = lambda lo, hi: float(allc[(allc["dte"] > lo) & (allc["dte"] <= hi)]["G"].sum()) / 1e9  # noqa: E731
    return {
        "name": name, "spot": round(spot, 2), "net": round(net, 2),
        "callG": round(float(allc[allc["call"]]["G"].sum()) / 1e9, 2), "putG": round(float(allc[~allc["call"]]["G"].sum()) / 1e9, 2),
        "flip": flip, "flipPct": round((flip / spot - 1) * 100, 2) if flip else None,
        "callWall": cw, "putWall": pw, "topStrike": top,
        "callWallPct": round((cw / spot - 1) * 100, 2) if cw else None, "putWallPct": round((pw / spot - 1) * 100, 2) if pw else None,
        "byDte": {"d1": round(near(-1, 1.5), 2), "d7": round(near(1.5, 7), 2), "d30": round(near(7, 30), 2), "rest": round(near(30, 1e9), 2)},
        "bars": {"all": b_all, "m1": b_30, "d0": b_0}, "step": step,
        "profile": {"x": [round(float(spot * m), 1) for m in grid], "y": [round(float(v), 3) for v in prof]},
        "legs": info,
    }


def _last_close(now: dt.datetime) -> dt.datetime:
    """마지막으로 끝난 정규장 마감 시각(16:00 ET). OI·호가가 그 시점 기준이라 IV·감마도 그 시점으로 계산."""
    try:
        from flowcal import NYSE_HOL as _hol
    except Exception:  # noqa: BLE001
        _hol = set()
    d = now.date() if (now.hour, now.minute) >= (16, 0) and now.weekday() < 5 and now.date().isoformat() not in _hol else now.date() - dt.timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in _hol:
        d -= dt.timedelta(days=1)
    return dt.datetime.combine(d, dt.time(16, 0), NY)


def market_gamma(log, hist_path):
    import json
    now = _last_close(dt.datetime.now(NY))
    out = {"asOf": None, "spx": None, "ndx": None}
    for key, name, idx, legs, step in (("spx", "S&P 500", "^GSPC", ["^SPX", "SPY"], 25.0), ("ndx", "Nasdaq-100", "^NDX", ["QQQ"], 100.0)):
        try:
            out[key] = index_gamma(name, idx, legs, step, log, now)
        except Exception as ex:  # noqa: BLE001
            log(f"감마 {name} 실패: {str(ex)[:150]}")
    out["asOf"] = now.date().isoformat()     # 마지막 정규장 마감일
    # 일별 추이(빌드 캐시에 누적)
    hist = {}
    try:
        hist = json.loads(hist_path.read_text()) if hist_path.exists() else {}
    except Exception:  # noqa: BLE001
        hist = {}
    for key in ("spx", "ndx"):
        o = out[key]
        if not o:
            continue
        h = hist.setdefault(key, {})
        h[out["asOf"]] = {"net": o["net"], "flip": o["flip"], "spot": o["spot"]}
        keep = sorted(h)[-750:]
        hist[key] = {k: h[k] for k in keep}
        o["hist"] = {"d": keep, "net": [hist[key][k]["net"] for k in keep], "flip": [hist[key][k]["flip"] for k in keep], "spot": [hist[key][k]["spot"] for k in keep]}
    hist_path.parent.mkdir(exist_ok=True)
    hist_path.write_text(json.dumps(hist))
    return out
