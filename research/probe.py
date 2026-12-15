import json, os, re, requests
UA = os.environ.get("SEC_USER_AGENT", "research probe")
CIK = {"NVDA": 1045810, "AAPL": 320193, "MSFT": 789019, "GOOGL": 1652044, "AMZN": 1018724, "META": 1326801}
pat = re.compile(r"(Marketable|ShortTermInvest|AvailableForSale.*Current|CashCashEquivalents|CashAndCashEquivalents|DebtSecurities.*Current)", re.I)
out = {}
for t, c in CIK.items():
    j = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c:010d}.json", headers={"User-Agent": UA}, timeout=60).json()
    res = {}
    for tag, v in j["facts"].get("us-gaap", {}).items():
        if not pat.search(tag): continue
        u = v["units"].get("USD") or []
        inst = [x for x in u if "start" not in x]
        if not inst: continue
        last = max(inst, key=lambda x: (x["end"], x.get("filed", "")))
        res[tag] = {"lastEnd": last["end"], "val": last["val"], "n": len(inst)}
    out[t] = dict(sorted(res.items(), key=lambda kv: kv[1]["lastEnd"], reverse=True))
    print(t)
    for k, v in out[t].items(): print("  ", v["lastEnd"], f'{v["val"]/1e9:10.2f}', v["n"], k)
json.dump(out, open("research/out/probe.json", "w"), indent=1)
