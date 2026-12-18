"""00-10·00-11 실제 데이터 출력 미리보기 (임시)."""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests
import yfinance as yf

import avgcorr
import flowcal

OUT = Path("research/out")


def px(syms, start):
    df = yf.download(syms, start=start, auto_adjust=False, progress=False, group_by="ticker", threads=True)
    return {s: df[s]["Close"].dropna() for s in syms if s in df.columns.get_level_values(0) and len(df[s]["Close"].dropna())}


L = px(["^GSPC", "^SP500TR", "^IRX"] + avgcorr.SECT, "1985-01-01")
L["VBMFX"] = yf.download("VBMFX", start="1987-01-01", auto_adjust=True, progress=False)["Close"].squeeze().dropna()
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research taengza8686@users.noreply.github.com"}
tick = [t.strip() for t in Path("research/sp500.txt").read_text().split() if t.strip()]
m = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA, timeout=30).json()
cikmap = {v["ticker"].upper(): int(v["cik_str"]) for v in m.values()}
rel = {}
for t in tick:
    cik = cikmap.get(t) or cikmap.get(t.replace(".", "-"))
    if not cik:
        continue
    try:
        time.sleep(0.11)
        j = requests.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=UA, timeout=30).json()
        rc = j["filings"]["recent"]
        rel[t] = sorted({rc["filingDate"][i] for i, f in enumerate(rc["form"]) if f in ("8-K", "8-K/A") and "2.02" in (rc["items"][i] or "")})
    except Exception:
        pass
import fedwatch
fomc = sorted(set(json.loads(Path("fomc_dates.json").read_text())["dates"]) | set(fedwatch.FOMC))
fc = flowcal.flow_calendar(L["^GSPC"], L["^SP500TR"], L["VBMFX"], rel, {}, fomc)
(OUT / "flowcal.json").write_text(json.dumps(fc, ensure_ascii=False, default=str))
ys = [t.replace(".", "-") for t in tick]
mem = px(ys, "2021-09-01")
ac = avgcorr.avg_correlation({s: L[s] for s in avgcorr.SECT}, L["^SP500TR"], L["^IRX"], mem)
(OUT / "avgcorr.json").write_text(json.dumps(ac, ensure_ascii=False, default=str))
print(json.dumps({k: v for k, v in fc.items() if k != "cal"}, default=str)[:1500])
print(json.dumps({k: v for k, v in ac.items() if not k.startswith("hist")}, default=str)[:1500])
