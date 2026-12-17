import json, os, re, requests, time
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT", "research probe")}
mf = requests.get("https://www.sec.gov/files/company_tickers_mf.json", headers=UA, timeout=60).json()
f = mf["fields"]; rows = [dict(zip(f, r)) for r in mf["data"]]
T = [x.strip() for x in open("research/etf_list.txt") if x.strip()]
by = {}
for r in rows:
    by.setdefault(r["symbol"].upper(), r)
print("mapped", sum(t in by for t in T), "/", len(T), "missing:", [t for t in T if t not in by])
out = {"map": {t: by.get(t) for t in T}}
for t in ["IVV", "ARKK", "SMOG", "PKB", "NERD", "XLK", "DFAE", "SMH"]:
    r = by.get(t)
    if not r: continue
    cik = r["cik"]
    sub = requests.get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json", headers=UA, timeout=60).json()
    rc = sub["filings"]["recent"]
    idx = [i for i, fm in enumerate(rc["form"]) if fm == "N-CEN"]
    print(t, r, "N-CEN count", len(idx))
    if not idx: continue
    i = idx[0]; acc = rc["accessionNumber"][i].replace("-", "")
    url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/primary_doc.xml"
    x = requests.get(url, headers=UA, timeout=60).text
    time.sleep(0.3)
    pos = x.find(r["seriesId"])
    print("  ", url, "len", len(x), "seriesPos", pos)
    seg = x[max(0, pos - 200): pos + 3500] if pos >= 0 else x[:2000]
    tags = sorted(set(re.findall(r"<(\w+:?\w*)[ >]", seg)))
    print("   tags:", tags[:120])
    for m in re.finditer(r"<(\w*[Ii]ndex\w*)[^>]*>([^<]{0,200})<", seg): print("   ", m.group(1), "=", m.group(2))
    out[t] = seg
json.dump(out, open("research/out/ncen_probe.json", "w"), indent=1)
