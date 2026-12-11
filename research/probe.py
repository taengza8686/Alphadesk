import sys, datetime as dt, numpy as np, pandas as pd
sys.path.insert(0, '.')
import gex
now = dt.datetime.now(gex.NY)
pd.set_option('display.width', 250)
for sym in ["^SPX", "SPY"]:
    df, S = gex._chain(sym, now, print)
    q = gex.DIV[sym]
    df["G"] = gex._gex(df, S, q, 1) / 1e9
    df["dte"] = (df["T"] * 365.25).round(1)
    print(f"\n== {sym} S={S:.2f} rows={len(df)} net={df.G.sum():.2f}bn  call={df[df.call].G.sum():.2f} put={df[~df.call].G.sum():.2f}")
    print("IV 분포:", df["iv"].describe().round(3).to_dict())
    print("IV<0.08 비중(OI가중):", round(df.loc[df.iv < 0.08, 'oi'].sum() / df.oi.sum(), 3))
    print(df.reindex(df.G.abs().sort_values(ascending=False).index).head(20)[["exp", "dte", "K", "call", "oi", "iv", "G"]].to_string())
    g = df.groupby("exp").agg(oi=("oi", "sum"), G=("G", "sum"), ivmed=("iv", "median")).round(3)
    print(g.head(15).to_string())
    # Yahoo 원래 IV로만 계산했을 때와 비교
    import yfinance as yf
