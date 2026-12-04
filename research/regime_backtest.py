"""Risk Regime 점수 → S&P 500 향후 수익률 백테스트 (1M·3M·6M·1Y·3Y).

점수는 regime.py와 동일(각 지표의 과거 3년 롤링 백분위 → 미래 정보 없음).
S&P 500 = ^GSPC 가격지수(배당 제외).
결과: research/out/regime_backtest.json + 빌드 로그 notice
"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import regime as rg  # noqa: E402
from build_data import download_prices  # noqa: E402

H = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252, "3Y": 756}
BINS = [(0, 20, "0–20 (강한 Risk-Off)"), (20, 40, "20–40"), (40, 60, "40–60 (중립)"), (60, 80, "60–80"), (80, 101, "80–100 (강한 Risk-On)")]
r4 = lambda x: None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), 4)


def spearman(a, b):
    if len(a) < 5:
        return None
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


def main():
    px = download_prices(rg.SYMBOLS, 20)
    raw, spx = rg.build_raw(px)
    _, bk, total = rg.scores(raw)
    df = pd.DataFrame({"s": total, "p": spx}).dropna()
    chg5 = df["s"] - df["s"].shift(5)
    df["phase"] = [rg.phase_of(a, b) if np.isfinite(b) else None for a, b in zip(df["s"], chg5.fillna(np.nan))]
    p = df["p"].values
    out = {"from": str(df.index[0].date()), "to": str(df.index[-1].date()), "nDays": len(df), "horizons": {}}
    for name, h in H.items():
        fwd = pd.Series(np.r_[p[h:] / p[:-h] - 1, [np.nan] * h], index=df.index) * 100
        mdd = pd.Series([(p[i + 1:i + h + 1].min() / p[i] - 1) * 100 if i + h < len(p) else np.nan for i in range(len(p))], index=df.index)
        d = pd.DataFrame({"s": df["s"], "f": fwd, "m": mdd, "ph": df["phase"]}).dropna(subset=["f"])
        n = len(d)
        rho = spearman(d["s"], d["f"])
        # 겹치지 않는 표본(h일 간격)으로 상관과 t값 — 겹치는 표본은 유의성이 과장되므로
        rs, ns = [], []
        for off in range(0, h, max(1, h // 10)):
            sub = d.iloc[off::h]
            if len(sub) >= 5:
                rs.append(spearman(sub["s"], sub["f"])); ns.append(len(sub))
        rho_ni = float(np.mean(rs)) if rs else None
        n_ind = int(np.mean(ns)) if ns else 0
        t_ni = rho_ni * math.sqrt((n_ind - 2) / max(1e-9, 1 - rho_ni ** 2)) if rho_ni is not None and n_ind > 2 else None
        bins = []
        for lo, hi, lab in BINS:
            x = d[(d["s"] >= lo) & (d["s"] < hi)]
            bins.append({"bin": lab, "n": len(x), "share": r4(len(x) / n * 100), "mean": r4(x["f"].mean()) if len(x) else None,
                         "median": r4(x["f"].median()) if len(x) else None, "hit": r4((x["f"] > 0).mean() * 100) if len(x) else None,
                         "mdd": r4(x["m"].mean()) if len(x) else None, "worst": r4(x["f"].min()) if len(x) else None})
        phases = []
        for ph in ["Risk-On 강화", "Risk-On 약화", "Risk-Off 완화", "Risk-Off 심화"]:
            x = d[d["ph"] == ph]
            phases.append({"phase": ph, "n": len(x), "mean": r4(x["f"].mean()) if len(x) else None, "hit": r4((x["f"] > 0).mean() * 100) if len(x) else None,
                           "mdd": r4(x["m"].mean()) if len(x) else None})
        on, off = d[d["s"] >= 50], d[d["s"] < 50]
        # 방향 적중: 점수 ≥50이면 '상승', <50이면 '하락' 예측
        acc = ((d["s"] >= 50) == (d["f"] > 0)).mean() * 100
        out["horizons"][name] = {"h": h, "n": n, "nIndep": n_ind, "rho": r4(rho), "rhoIndep": r4(rho_ni), "tIndep": r4(t_ni),
                                 "base": {"mean": r4(d["f"].mean()), "hit": r4((d["f"] > 0).mean() * 100), "mdd": r4(d["m"].mean())},
                                 "on": {"n": len(on), "mean": r4(on["f"].mean()), "hit": r4((on["f"] > 0).mean() * 100), "mdd": r4(on["m"].mean())},
                                 "off": {"n": len(off), "mean": r4(off["f"].mean()), "hit": r4((off["f"] > 0).mean() * 100), "mdd": r4(off["m"].mean())},
                                 "dirAcc": r4(acc), "bins": bins, "phases": phases}
    # 단순 전략: 점수 ≥50(또는 20일 평균 ≥50)일 때 다음 날부터 S&P 500 보유, 아니면 현금(0%)
    r = df["p"].pct_change().fillna(0)
    def stats(ret):
        eq = (1 + ret).cumprod(); yrs = len(ret) / 252
        cagr = eq.iloc[-1] ** (1 / yrs) - 1; vol = ret.std() * math.sqrt(252)
        return {"cagr": r4(cagr * 100), "vol": r4(vol * 100), "sharpe": r4(cagr / vol if vol else None), "mdd": r4((eq / eq.cummax() - 1).min() * 100), "final": r4(eq.iloc[-1])}
    strat = {"buyhold": stats(r)}
    for k, sig in {"on50": df["s"] >= 50, "on50_ma20": df["s"].rolling(20).mean() >= 50, "contrarian_off50": df["s"] < 50}.items():
        pos = sig.astype(float).shift(1).fillna(0)
        s = stats(pos * r); s["inMkt"] = r4(pos.mean() * 100); s["switchesPerYr"] = r4(pos.diff().abs().sum() / (len(pos) / 252)); strat[k] = s
    out["strategy"] = strat
    Path("research/out").mkdir(parents=True, exist_ok=True)
    Path("research/out/regime_backtest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for k, v in out["horizons"].items():
        print(f"::notice title=Backtest {k}::" + json.dumps({x: v[x] for x in ("n", "nIndep", "rho", "rhoIndep", "tIndep", "base", "on", "off", "dirAcc")}, ensure_ascii=False))
    print("::notice title=Backtest strategy::" + json.dumps(strat, ensure_ascii=False))


if __name__ == "__main__":
    main()
