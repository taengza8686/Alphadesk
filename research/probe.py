import sys, os, time, json, pathlib, tempfile
sys.path.insert(0, '.')
import pandas as pd, yfinance as yf
import vrp, jumpmodel, shortint, recession
def dl(sym, start):
    d = yf.download(sym, start=start, auto_adjust=False, progress=False, threads=False)
    if isinstance(d.columns, pd.MultiIndex): d.columns = d.columns.get_level_values(0)
    return d
px = {s: dl(s, "1988-01-01") for s in ["^GSPC", "^VIX", "^SP500TR", "^IRX"]}
print({k: (len(v), str(v.index[0].date()) if len(v) else None) for k, v in px.items()})
t = time.time(); o = vrp.vrp_model(px); print("VRP", round(time.time()-t,1), json.dumps({k: o[k] for k in o if k != 'hist'}, default=str, ensure_ascii=False)[:2500])
t = time.time(); j = jumpmodel.jump_regime(px); print("JM", round(time.time()-t,1), json.dumps({k: j[k] for k in j if k not in ('hist','equity')}, default=str, ensure_ascii=False)[:2500])
import requests
def fred(i):
    r = requests.get("https://api.stlouisfed.org/fred/series/observations", params={"series_id": i, "api_key": os.environ.get("FRED_API_KEY",""), "file_type": "json", "observation_start": "1953-01-01"}, timeout=60)
    obs = r.json().get("observations", [])
    return pd.Series({pd.Timestamp(o["date"]): pd.to_numeric(o["value"], errors="coerce") for o in obs}).dropna().sort_index()
fr = {i: fred(i) for i in ["GS10","TB3MS","USREC","SAHMREALTIME","DGS10","DTB3"]}
print({k: (len(v), str(v.index[-1].date()) if len(v) else None) for k, v in fr.items()})
r = recession.recession_model(fr); h = r['hist']
print("REC", json.dumps({k: r[k] for k in r if k != 'hist'}, default=str, ensure_ascii=False)[:1800])
for m in ("2026-09", "2026-10", "2026-11"):
    if m in h['d']: i = h['d'].index(m); print("  ", m, "spread", h['spread'][i], "p", h['p'][i])
# 공매도: FINRA 날짜 탐색만 소수 종목으로
syms = ["AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","JPM","XOM","BRK.B","BRK/B","BRKB"]
td = pathlib.Path(tempfile.mkdtemp())
t = time.time(); hist = shortint.load_history(td, syms, print); print("SI dates", len(hist), round(time.time()-t,1), "s", sorted(hist)[:3], sorted(hist)[-3:])
if hist: print("  last", hist[max(hist)])
