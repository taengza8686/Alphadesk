"""10년(40분기) 재무 시계열 점검: NVDA·AAPL·MSFT·JPM·KO."""
import sys, os, json; sys.path.insert(0, ".")
import build_data as B
ua = os.environ.get("SEC_USER_AGENT", "")
import re
em = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", ua)
sec = B.SecClient(f"AlphaDesk Research {em[0]}" if em else ua)
tm = sec.get_json("https://www.sec.gov/files/company_tickers.json", "company_tickers.json", 24)
cik = {v["ticker"]: str(v["cik_str"]).zfill(10) for v in tm.values()}
for t in ["NVDA", "AAPL", "MSFT", "JPM", "KO", "AMZN"]:
    facts = B.company_facts(sec, None, cik[t])
    sub = sec.get_json(f"https://data.sec.gov/submissions/CIK{cik[t]}.json", None)
    f = B.build_financials(facts, sub.get("fiscalYearEnd"), 40)
    q = f["quarters"]; print(f"\n{t}: {len(q)}분기 {q[0]['label']}({q[0]['end']}) ~ {q[-1]['label']}({q[-1]['end']}) · 크기 {len(json.dumps(f))//1024}KB")
    for st in ("IS", "BS", "CF"):
        for r in f[st]:
            nn = sum(v is not None for v in r["vals"]); nd = sum(r["derived"])
            print(f"   {st} {r['key']:<14} 값 {nn}/{len(q)} 계산값 {nd}  처음 {next((v for v in r['vals'] if v is not None), None)}  최근 {r['vals'][-1]}")
