"""논문 기반 S&P 500 매수·매도 타이밍 신호 검증.

후보 (모두 논문에 공개된 규칙 그대로 — 이 데이터로 파라미터를 고르지 않음):
  SMA200      : 지수 > 200일 이동평균이면 보유 (Siegel 1994 · Faber 2007의 일간판)
  FABER10M    : 월말 지수 > 10개월 이동평균이면 다음 달 보유 (Faber 2007, Journal of Wealth Management)
  TSMOM12     : 지난 12개월 총수익 > 같은 기간 단기국채 수익이면 보유 (Moskowitz·Ooi·Pedersen 2012, JFE)
  VRP         : 분산위험프리미엄 VIX²/12 − 지난 21일 실현분산 > 0 이면 보유 (Bollerslev·Tauchen·Zhou 2009, RFS)
  VOLMGD      : 보유비중 = 목표변동성(16%) ÷ 지난 21일 실현변동성, 0~1 (Moreira·Muir 2017, JF)
  CREDIT      : Baa−10년 국채 스프레드가 1년 평균보다 낮으면 보유 (신용 스프레드 — Gilchrist·Zakrajšek 2012 계열)
  REGIME50    : 현재 AlphaMining Risk Regime 점수 ≥ 50 (비교용, 2008~)
  조합        : TREND3 = (SMA200 + FABER10M + TSMOM12)/3, TREND3xVOL, MAJ4 = SMA200·TSMOM12·VRP·CREDIT 중 3개 이상
체결: 신호는 당일 종가 기준 → 다음 거래일 수익에 적용. 현금 구간은 3개월 국채(^IRX) 이자. 매매비용 편도 5bp.
수익: S&P 500 총수익지수(^SP500TR, 배당 포함).
"""
import json, math, os, sys, time
from pathlib import Path
import numpy as np, pandas as pd, requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_data import download_prices  # noqa: E402
import regime as rg  # noqa: E402

COST = 0.0005
r4 = lambda x: None if x is None or (isinstance(x, (float, np.floating)) and not np.isfinite(x)) else round(float(x), 4)


def fred(sid):
    key = os.environ.get("FRED_API_KEY", "").strip()
    r = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=60,
                     params={"series_id": sid, "api_key": key, "file_type": "json", "observation_start": "1985-01-01"})
    obs = r.json().get("observations", [])
    return pd.Series({pd.Timestamp(o["date"]): pd.to_numeric(o["value"], errors="coerce") for o in obs}).dropna().sort_index()


def perf(ret, rf, pos=None):
    ret = ret.dropna(); rf = rf.reindex(ret.index).fillna(0)
    if len(ret) < 60:
        return None
    eq = (1 + ret).cumprod(); yrs = len(ret) / 252
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    ex = ret - rf; vol = ret.std() * math.sqrt(252)
    sharpe = ex.mean() / ex.std() * math.sqrt(252) if ex.std() > 0 else None
    dd = (eq / eq.cummax() - 1).min()
    down = ex[ex < 0].std() * math.sqrt(252)
    o = {"cagr": r4(cagr * 100), "vol": r4(vol * 100), "sharpe": r4(sharpe), "sortino": r4(ex.mean() * 252 / down if down else None),
         "mdd": r4(dd * 100), "calmar": r4(cagr / -dd if dd < 0 else None), "years": r4(yrs)}
    if pos is not None:
        p = pos.reindex(ret.index)
        o["exposure"] = r4(p.mean() * 100); o["turnoverYr"] = r4(p.diff().abs().sum() / yrs)
    return o


def boot_sharpe_diff(a, b, rf, n=400, block=21, seed=7):
    """블록 부트스트랩: P(전략 샤프 ≤ 보유 샤프) — 작을수록 전략 우위가 우연일 가능성이 낮음."""
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"a": a - rf, "b": b - rf}).dropna().values
    T = len(d); nb = T // block
    sh = lambda x: x.mean() / x.std() if x.std() > 0 else 0
    obs = sh(d[:, 0]) - sh(d[:, 1]); cnt = 0
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + block) for s in rng.integers(0, T - block, nb)])
        x = d[idx]; diff = sh(x[:, 0]) - sh(x[:, 1])
        cnt += (diff - obs) >= obs     # 귀무(차이 0) 중심 이동
    return r4(cnt / n), r4(obs * math.sqrt(252))


def main():
    px = download_prices(["^GSPC", "^SP500TR", "^VIX", "^IRX"], 40)
    spx = px["^GSPC"]["Close"]; tr = px["^SP500TR"]["Close"].reindex(spx.index).ffill()
    vix = px["^VIX"]["Close"].reindex(spx.index).ffill(limit=3)
    irx = px["^IRX"]["Close"].reindex(spx.index).ffill()
    rf = (irx / 100 / 252).fillna(0)
    baa = fred("BAA10Y").reindex(spx.index).ffill(limit=5)
    start = max(tr.dropna().index[0], vix.dropna().index[0]) + pd.Timedelta(days=380)
    r = tr.pct_change()
    lr = np.log(spx / spx.shift(1))
    rv21 = (lr ** 2).rolling(21).sum() * 1e4                      # 월간 실현분산(%²)
    sig = {}
    sig["SMA200"] = (spx > spx.rolling(200).mean()).astype(float)
    m = spx.resample("ME").last(); fm = (m > m.rolling(10).mean()).astype(float)
    sig["FABER10M"] = fm.reindex(spx.index, method="ffill")   # 월말 판단 → 다음 달 내내
    rf12 = np.log(1 + rf).rolling(252).sum()
    sig["TSMOM12"] = (np.log(tr / tr.shift(252)) > rf12).astype(float)
    vrp = vix ** 2 / 12 - rv21
    sig["VRP"] = (vrp > 0).astype(float)
    sig["VOLMGD"] = (16 / (np.sqrt(rv21 * 12))).clip(0, 1)
    sig["CREDIT"] = (baa < baa.rolling(252).mean()).astype(float)
    sig["TREND3"] = (sig["SMA200"] + sig["FABER10M"] + sig["TSMOM12"]) / 3
    sig["TREND3xVOL"] = sig["TREND3"] * sig["VOLMGD"]
    sig["MAJ4"] = ((sig["SMA200"] + sig["TSMOM12"] + sig["VRP"] + sig["CREDIT"]) >= 3).astype(float)
    try:
        rpx = download_prices(rg.SYMBOLS, 20); raw, rspx = rg.build_raw(rpx); _, _, tot = rg.scores(raw)
        sig["REGIME50"] = (tot >= 50).astype(float).reindex(spx.index)
    except Exception as ex:  # noqa: BLE001
        print("regime 실패", ex)
    periods = {"full": (start, None), "1990s-2007": (start, pd.Timestamp("2007-12-31")), "2008-now": (pd.Timestamp("2008-01-01"), None),
               "2018-now": (pd.Timestamp("2018-01-01"), None)}
    pub = {"SMA200": "2007-06-01", "FABER10M": "2007-06-01", "TSMOM12": "2012-05-01", "VRP": "2009-11-01", "VOLMGD": "2017-08-01", "CREDIT": "2012-06-01"}
    out = {"asOf": str(spx.index[-1].date()), "start": str(start.date()), "strategies": {}, "events": {}}
    bh_ret = r.copy()
    for k, s in {"BUYHOLD": pd.Series(1.0, index=spx.index), **sig}.items():
        pos = s.shift(1)                                           # 다음 날 체결
        ret = pos * r + (1 - pos) * rf - pos.diff().abs().fillna(0) * COST
        res = {}
        for pn, (a, b) in periods.items():
            sl = slice(a, b)
            if k == "REGIME50" and pn in ("full", "1990s-2007"):
                continue
            rr = ret.loc[sl].dropna(); rr = rr[rr.index >= start]
            if len(rr) < 252:
                continue
            res[pn] = perf(rr, rf, pos.loc[rr.index])
            if k != "BUYHOLD":
                res[pn]["pBoot"], res[pn]["dSharpe"] = boot_sharpe_diff(rr, bh_ret.reindex(rr.index), rf.reindex(rr.index))
        if k in pub:
            rr = ret.loc[pub[k]:].dropna(); res["postPub"] = perf(rr, rf, pos.loc[rr.index]); res["postPub"]["from"] = pub[k]
            res["postPub"]["pBoot"], res["postPub"]["dSharpe"] = boot_sharpe_diff(rr, bh_ret.reindex(rr.index), rf.reindex(rr.index))
            bh = perf(bh_ret.loc[pub[k]:].dropna(), rf); res["postPub"]["bhSharpe"] = bh["sharpe"]; res["postPub"]["bhCagr"] = bh["cagr"]; res["postPub"]["bhMdd"] = bh["mdd"]
        out["strategies"][k] = res
    # 이벤트(매수·매도 신호) — 신호 다음 날부터 1M·3M·6M·12M 총수익
    fwd = {h: tr.shift(-n) / tr - 1 for h, n in {"1M": 21, "3M": 63, "6M": 126, "12M": 252}.items()}
    af = (spx > spx.rolling(200).mean()).astype(float)
    ev = {
        "SELL_SMA200_cross_down": (af.shift(1) == 1) & (af == 0) & (af.shift(1).rolling(10).sum() == 10),
        "BUY_SMA200_cross_up": (af.shift(1) == 0) & (af == 1) & (af.shift(1).rolling(10).sum() == 0),
        "BUY_VIX_capitulation": (vix.shift(1).rolling(10).max() >= 30) & (vix < vix.rolling(10).mean()) & (vix.shift(1) >= vix.shift(1).rolling(10).mean()),
        "SELL_credit_widening": (baa - baa.shift(63) >= 0.75) & ((baa.shift(1) - baa.shift(64)) < 0.75),
        "BUY_TSMOM_turn_positive": (sig["TSMOM12"] == 1) & (sig["TSMOM12"].shift(1) == 0),
        "SELL_TSMOM_turn_negative": (sig["TSMOM12"] == 0) & (sig["TSMOM12"].shift(1) == 1),
    }
    base = {h: f.loc[start:] for h, f in fwd.items()}
    out["base"] = {h: {"mean": r4(f.mean() * 100), "hit": r4((f > 0).mean() * 100)} for h, f in base.items()}
    for k, e in ev.items():
        e = e.fillna(False).loc[start:]
        d = e[e].index
        keep, last = [], None                                       # 21일 안의 중복 신호 제거
        for t in d:
            if last is None or (t - last).days > 30:
                keep.append(t); last = t
        row = {"n": len(keep), "dates": [str(t.date()) for t in keep][-12:]}
        for h, f in fwd.items():
            v = f.reindex(keep).dropna()
            row[h] = {"n": len(v), "mean": r4(v.mean() * 100), "median": r4(v.median() * 100), "hit": r4((v > 0).mean() * 100)}
        out["events"][k] = row
    cur = {k: r4(s.dropna().iloc[-1]) for k, s in sig.items() if len(s.dropna())}
    out["current"] = cur
    Path("research/out").mkdir(parents=True, exist_ok=True)
    Path("research/out/timing_signals.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for k, v in out["strategies"].items():
        print(f"::notice title=TS {k}::" + json.dumps(v, ensure_ascii=False)[:3500])
    print("::notice title=TS events::" + json.dumps({k: {h: v[h] for h in ("n", "3M", "12M")} for k, v in out["events"].items()}, ensure_ascii=False)[:3500])


if __name__ == "__main__":
    main()
