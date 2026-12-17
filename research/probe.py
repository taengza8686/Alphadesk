import os, re, requests
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT", "research probe")}
for cik, acc, sid in [(1137360, "000141036826128395", "S000034411"), (1579982, "000094040026039198", "S000042977")]:
    x = requests.get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/primary_doc.xml", headers=UA, timeout=90).text
    tags = sorted(set(t for t in re.findall(r"<([\w:]+)[ >]", x) if re.search(r"ndex|etf|Etf|ETF|seriesId|SeriesId|Series", t)))
    print(cik, "tags:", tags)
    pos = [m.start() for m in re.finditer(sid, x)]
    print("positions", pos[:10])
    for p in pos[1:4]:
        seg = x[p - 300:p + 2500]
        print("----", re.sub(r"\s+", " ", seg)[:2400])
