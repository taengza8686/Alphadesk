"""감마 벽 점검: ^SPX/SPY 7000 부근 행사가의 만기별 미결제약정·IV·GEX 기여."""
import datetime as dt, sys
sys.path.insert(0, ".")
import numpy as np, pandas as pd
import gex
NY = gex.NY
now = dt.datetime.now(NY)
for sym in ["^SPX", "SPY"]:
    df, S = gex._chain(sym, now, print)
    df["G"] = gex._gex(df, S, gex.DIV.get(sym, 0.0), 1.0) / 1e9
    print(f"\n=== {sym} S={S:.2f} rows={len(df)}")
    k0 = 7000 if sym == "^SPX" else 700
    near = df[(df["K"] >= k0 * 0.97) & (df["K"] <= k0 * 1.05)]
    t = near.groupby(["K", "call"]).agg(oi=("oi", "sum"), G=("G", "sum")).reset_index()
    t["absG"] = t["G"].abs()
    print("행사가별 OI·GEX 상위(콜/풋):")
    print(t.sort_values("absG", ascending=False).head(14).to_string(index=False))
    x = df[df["K"] == k0]
    print(f"\n{k0} 만기별:")
    print(x.groupby(["exp", "call"]).agg(oi=("oi", "sum"), iv=("iv", "mean"), G=("G", "sum")).reset_index().sort_values("exp").to_string(index=False))
    print("\nOI 상위 행사가(전 만기 합, 콜/풋):")
    o = df.groupby(["K", "call"])["oi"].sum().reset_index()
    print(o[o["call"]].nlargest(6, "oi").to_string(index=False)); print(o[~o["call"]].nlargest(6, "oi").to_string(index=False))
    dup = df.groupby(["exp", "K", "call"]).size()
    print("같은 만기·행사가·종류 중복 행 수:", int((dup > 1).sum()))
