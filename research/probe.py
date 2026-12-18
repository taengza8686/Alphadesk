"""2차 사전 검증: 00-12 이익 추정치 수정 비율 · 00-13 내부자 순매수 (임시)."""
import datetime as dt
import io
import json
import os
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import yfinance as yf

OUT = Path("research/out"); R = {}
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research taengza8686@users.noreply.github.com"}
tick = [t.strip() for t in Path("research/sp500.txt").read_text().split() if t.strip()]

# ---------------- A. EPS 수정 (Yahoo)
t0 = time.time()
def one(t):
    for k in range(2):
        try:
            tk = yf.Ticker(t.replace(".", "-"))
            rv, tr = tk.eps_revisions, tk.eps_trend
            if rv is None or tr is None or not len(rv):
                return t, None
            return t, {"rv": rv.reset_index().to_dict("records"), "tr": tr.reset_index().to_dict("records")}
        except Exception as e:
            time.sleep(1.5)
    return t, None
with ThreadPoolExecutor(6) as ex:
    res = dict(ex.map(one, tick))
ok = {t: v for t, v in res.items() if v}
R["eps"] = {"secs": round(time.time() - t0), "ok": len(ok), "of": len(tick), "sample": ok.get("AAPL") or next(iter(ok.values()), None)}
rows = []
for t, v in ok.items():
    rv = {r.get("period"): r for r in v["rv"]}; tr = {r.get("period"): r for r in v["tr"]}
    for p in ("0q", "+1q", "0y", "+1y"):
        a, b = rv.get(p, {}), tr.get(p, {})
        rows.append({"t": t, "p": p, "up7": a.get("upLast7days"), "up30": a.get("upLast30days"), "dn7": a.get("downLast7Days", a.get("downLast7days")), "dn30": a.get("downLast30days"),
                     "cur": b.get("current"), "d7": b.get("7daysAgo"), "d30": b.get("30daysAgo"), "d60": b.get("60daysAgo"), "d90": b.get("90daysAgo")})
df = pd.DataFrame(rows)
for c in df.columns[2:]:
    df[c] = pd.to_numeric(df[c], errors="coerce")
agg = {}
for p, g in df.groupby("p"):
    u, d = g.up30.sum(), g.dn30.sum(); u7, d7 = g.up7.sum(), g.dn7.sum()
    ch = lambda k: float(((g.cur - g[k]) / g[k].abs()).replace([np.inf, -np.inf], np.nan).clip(-1, 1).median() * 100)
    agg[p] = {"breadth30": round((u - d) / (u + d) * 100, 1) if u + d else None, "breadth7": round((u7 - d7) / (u7 + d7) * 100, 1) if u7 + d7 else None,
              "up30": int(u), "dn30": int(d), "med7": round(ch("d7"), 2), "med30": round(ch("d30"), 2), "med60": round(ch("d60"), 2), "med90": round(ch("d90"), 2),
              "shareUp30": round(float((g.cur > g.d30).mean() * 100), 1), "n": int(g.cur.notna().sum())}
R["epsAgg"] = agg

# ---------------- B. 내부자: SEC 데이터셋(2006~) S&P 500 부분집합 vs 전체 · EDGAR 일별 색인 규모
cache = Path(".cache/insider"); cache.mkdir(parents=True, exist_ok=True)
m = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA, timeout=30).json()
cikmap = {v["ticker"].upper(): int(v["cik_str"]) for v in m.values()}
spc = {cikmap.get(t) or cikmap.get(t.replace(".", "-")) for t in tick} - {None}
parts = []
for f in sorted(cache.glob("*.pkl")):
    parts.append(pd.read_pickle(f))
R["insiderCache"] = len(parts)
if parts:
    d = pd.concat(parts).drop_duplicates(["ACCESSION_NUMBER", "TRANS_CODE", "d", "v"]).dropna(subset=["d"])
    d = d[(d.d >= "2006-01-01") & (d.d <= pd.Timestamp.today())]
    d["cik"] = pd.to_numeric(d.ISSUERCIK, errors="coerce")
    d["m"] = d.d.dt.to_period("M")
    spx = yf.download("^SP500TR", start="2005-01-01", auto_adjust=False, progress=False)["Close"].squeeze()
    mt = spx.resample("ME").last(); mt.index = mt.index.to_period("M")
    def npr(x):
        cm = x.groupby(["m", "cik", "TRANS_CODE"]).size().unstack(fill_value=0)
        net = np.sign(cm.get("P", 0) - cm.get("S", 0))
        g = net.groupby(level="m")
        b, s = g.apply(lambda z: (z > 0).sum()), g.apply(lambda z: (z < 0).sum())
        return (b - s) / (b + s), b + s
    out = {}
    for name, x in [("all", d), ("sp500", d[d.cik.isin(spc)])]:
        n, cnt = npr(x)
        # 6개월 평균(잡음 줄이기)·12개월 뒤 수익
        res_ = {}
        for h in (3, 6, 12):
            f = mt.shift(-h) / mt - 1
            j = pd.concat([n.rename("n"), n.rolling(3).mean().rename("n3"), f.rename("f")], axis=1).dropna()
            j = j[j.index <= pd.Period("2026-03", "M")]
            q = pd.qcut(j.n3, 5, labels=False)
            res_[f"f{h}"] = {"n": len(j), "corr": round(j.n.corr(j.f), 3), "corr3m": round(j.n3.corr(j.f), 3), "quint3m": [round(j.f[q == k].mean() * 100, 2) for k in range(5)]}
        out[name] = {"res": res_, "avgFirms": round(float(cnt.mean())), "last": [(str(k), round(float(v), 3)) for k, v in n.tail(6).items()]}
    R["insider"] = out
# EDGAR 일별 색인: Form 4 수, S&P 500 발행사 비율
try:
    day = dt.date.today() - dt.timedelta(days=3)
    while day.weekday() >= 5:
        day -= dt.timedelta(days=1)
    q = (day.month - 1) // 3 + 1
    txt = requests.get(f"https://www.sec.gov/Archives/edgar/daily-index/{day.year}/QTR{q}/form.{day:%Y%m%d}.idx", headers=UA, timeout=30).text
    f4 = [l for l in txt.splitlines() if l.startswith("4 ") or l.startswith("4/A ")]
    ciks = [int(re.split(r"\s{2,}", l.strip())[-3]) for l in f4 if len(re.split(r"\s{2,}", l.strip())) >= 4]
    acc = {}
    for l in f4:
        p = re.split(r"\s{2,}", l.strip())
        acc.setdefault(p[-1], set()).add(int(p[-3]))
    spacc = [a for a, cs in acc.items() if cs & spc]
    R["edgarDay"] = {"day": str(day), "f4rows": len(f4), "filings": len(acc), "sp500filings": len(spacc), "sampleFile": spacc[:2]}
    # 한 건 파싱 시험
    if spacc:
        x = requests.get("https://www.sec.gov/Archives/" + spacc[0], headers=UA, timeout=30).text
        R["edgarDay"]["parse"] = {"len": len(x), "codes": re.findall(r"<transactionCode>(\w)</transactionCode>", x)[:10],
                                  "issuer": (re.findall(r"<issuerCik>(\d+)</issuerCik>", x) or [None])[0]}
except Exception as e:
    R["edgarDay"] = {"err": str(e)[:200]}
(OUT / "probe.json").write_text(json.dumps(R, indent=1, default=str, ensure_ascii=False))
print(json.dumps(R, default=str, ensure_ascii=False)[:4000])
