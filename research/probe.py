import json, time, traceback
import yfinance as yf
T = [x.strip() for x in open("research/etf_list.txt") if x.strip()]
out = {}
px = yf.download(T, period="10y", interval="1d", auto_adjust=False, group_by="ticker", threads=True, progress=False)
for t in T:
    r = {}
    try:
        c = px[t]["Close"].dropna()
        r["n"], r["first"], r["last"], r["lastClose"] = len(c), str(c.index[0].date()) if len(c) else None, str(c.index[-1].date()) if len(c) else None, float(c.iloc[-1]) if len(c) else None
    except Exception as e: r["pxErr"] = str(e)[:80]
    try:
        tk = yf.Ticker(t); i = tk.info or {}
        r["info"] = {k: i.get(k) for k in ["quoteType", "longName", "shortName", "fundFamily", "totalAssets", "netAssets", "netExpenseRatio", "annualReportExpenseRatio", "fundInceptionDate", "category", "legalType", "exchange"]}
        r["summary"] = (i.get("longBusinessSummary") or "")[:600]
        try:
            fd = tk.funds_data
            th = fd.top_holdings
            r["top"] = [[str(ix), str(row.get("Name", "")), float(row.get("Holding Percent", 0))] for ix, row in th.iterrows()][:10] if th is not None else None
            r["ovw"] = fd.fund_overview
            ops = fd.fund_operations
            r["ops"] = ops.to_dict() if ops is not None else None
            r["desc"] = (fd.description or "")[:300]
        except Exception as e: r["fdErr"] = str(e)[:120]
    except Exception as e: r["infoErr"] = str(e)[:120]
    out[t] = r
    time.sleep(0.3)
json.dump(out, open("research/out/etf_probe.json", "w"), indent=1, default=str, ensure_ascii=False)
bad = [t for t, r in out.items() if not r.get("n")]
print("no price:", bad)
print("short(<2400):", [(t, r.get("first")) for t, r in out.items() if r.get("n") and r["n"] < 2400])
print("no AUM:", [t for t, r in out.items() if not (r.get("info") or {}).get("totalAssets")])
print("no fee:", [t for t, r in out.items() if not ((r.get("info") or {}).get("netExpenseRatio") or (r.get("info") or {}).get("annualReportExpenseRatio"))])
print("no top:", [t for t, r in out.items() if not r.get("top")])
print("notETF:", [(t, (r.get("info") or {}).get("quoteType")) for t, r in out.items() if (r.get("info") or {}).get("quoteType") != "ETF"])
