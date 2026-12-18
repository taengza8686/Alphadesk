import json, os, re, requests, time
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaDesk research@example.com"}
mf = requests.get("https://www.sec.gov/files/company_tickers_mf.json", headers=UA, timeout=60).json()
f = mf["fields"]; m = {dict(zip(f, r))["symbol"]: dict(zip(f, r)) for r in mf["data"]}
for t in ["QQQM", "QQQ"]:
    print(t, m.get(t))
d = m["QQQM"]; cik = int(d["cik"])
sub = requests.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=UA, timeout=60).json()
rc = sub["filings"]["recent"]
np_ = [(rc["accessionNumber"][i], rc["filingDate"][i], rc["reportDate"][i], rc["primaryDocument"][i]) for i, fm in enumerate(rc["form"]) if fm == "NPORT-P"]
print("NPORT-P filings:", len(np_), np_[:6])
found = None
for acc, fd, rd, doc in np_[:40]:
    a = acc.replace("-", "")
    x = requests.get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{a}/primary_doc.xml", headers=UA, timeout=120).text
    time.sleep(0.2)
    if d["seriesId"] in x[:20000]:
        found = (acc, fd, rd, x); break
print("found series filing:", found[:3] if found else None)
if found:
    x = found[3]
    secs = re.findall(r"<invstOrSec>(.*?)</invstOrSec>", x, re.S)
    print("holdings:", len(secs))
    rows = []
    for s in secs:
        g = lambda tag: (re.search(rf"<{tag}>(.*?)</{tag}>", s, re.S) or [None, None])[1]
        tk = re.search(r'<ticker value="([^"]+)"', s)
        rows.append({"name": g("name"), "cusip": g("cusip"), "ticker": tk.group(1) if tk else None, "pct": g("pctVal"), "cat": g("assetCat")})
    print("with ticker:", sum(1 for r in rows if r["ticker"]), "EC:", sum(1 for r in rows if r["cat"] == "EC"))
    for r in rows[:8]: print(r)
    print("no ticker:", [(r["name"], r["cusip"]) for r in rows if not r["ticker"]][:15])
    json.dump(rows, open("research/out/qqqm_nport.json", "w"), indent=0)
