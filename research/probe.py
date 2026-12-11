# 감마(GEX) 화면 구현 가능성 점검: Yahoo 옵션 체인에 OI·IV가 충분히 있는지
import time, math, datetime as dt
import yfinance as yf
for sym in ["^SPX", "^NDX", "SPY", "QQQ"]:
    t0 = time.time()
    try:
        tk = yf.Ticker(sym); exps = tk.options
        print(f"\n== {sym}: 만기 {len(exps)}개 · 앞 5개 {list(exps[:5])} · 마지막 {exps[-1] if exps else '-'}")
        spot = tk.history(period="5d")["Close"].iloc[-1]; print(f"   현재가 {spot:.2f}")
        tot = dict(n=0, oi=0, oi_nz=0, iv_ok=0, near=0)
        for e in exps[:12]:
            ch = tk.option_chain(e)
            for side, df in (("C", ch.calls), ("P", ch.puts)):
                tot["n"] += len(df); tot["oi"] += int(df["openInterest"].fillna(0).sum())
                tot["oi_nz"] += int((df["openInterest"].fillna(0) > 0).sum())
                tot["iv_ok"] += int(((df["impliedVolatility"] > 0.01) & (df["impliedVolatility"] < 3)).sum())
                tot["near"] += int(((df["strike"] - spot).abs() / spot < 0.1).sum())
            if e == exps[0]:
                c = ch.calls.iloc[(ch.calls["strike"] - spot).abs().argsort()[:3]]
                print("   첫 만기 ATM 콜 샘플:\n" + c[["contractSymbol", "strike", "lastTradeDate", "openInterest", "impliedVolatility", "volume"]].to_string())
        print(f"   앞 12개 만기: 계약 {tot['n']} · OI>0 {tot['oi_nz']} · OI 합계 {tot['oi']:,} · IV 정상 {tot['iv_ok']} · 현재가 ±10% {tot['near']} · {time.time()-t0:.1f}초")
    except Exception as ex:
        print(f"== {sym}: 오류 {ex}")
