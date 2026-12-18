"""00-13·00-14 미리보기 출력 (임시)."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pandas as pd, requests, yfinance as yf
import credit, valuation
KEY = os.environ.get("FRED_API_KEY", "")
def fred(sid):
    j = requests.get("https://api.stlouisfed.org/fred/series/observations", params={"series_id": sid, "api_key": KEY, "file_type": "json"}, timeout=60).json()
    return pd.Series({pd.Timestamp(o["date"]): float(o["value"]) for o in j.get("observations", []) if o["value"] not in (".", "")}).sort_index()
fr = {s: fred(s) for s in ["NFCI", "ANFCI", "NFCIRISK", "NFCICREDIT", "NFCILEVERAGE", "BAMLH0A0HYM2", "BAMLC0A0CM", "USREC", "DFII10"]}
spx = yf.download("^GSPC", start="1969-01-01", auto_adjust=False, progress=False)["Close"].squeeze().dropna()
ua = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research taengza8686@users.noreply.github.com"}
c = credit.credit_sentiment(credit.load_ebp(ua), fr, spx)
Path("research/out/credit.json").write_text(json.dumps(c, ensure_ascii=False))
sh = valuation.load_shiller(Path("/tmp/shiller.xls"))
v = valuation.valuation(sh, json.loads(Path("research/sp500_pe.json").read_text()), fr["DFII10"])
Path("research/out/valuation.json").write_text(json.dumps(v, ensure_ascii=False))
print(json.dumps({k: x for k, x in c.items() if not k.startswith("hist")}, ensure_ascii=False)[:2500])
print(json.dumps({k: x for k, x in v.items() if k not in ("hist", "scatter")}, ensure_ascii=False)[:2500])
