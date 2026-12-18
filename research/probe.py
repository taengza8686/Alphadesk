"""00-10 수급 캘린더 · 00-11 평균 상관관계 사전 검증 (임시 스크립트)."""
import datetime as dt
import json
import os
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import yfinance as yf

OUT = Path("research/out"); OUT.mkdir(parents=True, exist_ok=True)
R = {}


def px(syms, start="1985-01-01"):
    df = yf.download(syms, start=start, auto_adjust=True, progress=False, group_by="ticker", threads=True)
    out = {}
    for s in syms:
        try:
            c = df[s]["Close"].dropna()
            if len(c):
                out[s] = c
        except Exception:
            pass
    return out


SECT = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
P = px(["^GSPC", "^SP500TR", "VBMFX", "^COR3M", "^COR1M", "^VIX", "^IRX", "AGG"] + SECT)
R["avail"] = {k: [str(v.index[0].date()), str(v.index[-1].date()), len(v)] for k, v in P.items()}
spx = P["^GSPC"]; r = spx.pct_change().dropna()

# ---------------- 월말 효과
ym = r.index.to_period("M")
pos_from_end = r.groupby(ym).cumcount(ascending=False)   # 0 = 마지막 거래일
pos_from_start = r.groupby(ym).cumcount()                 # 0 = 첫 거래일
tom = (pos_from_end == 0) | (pos_from_start <= 2)
def tomstats(a, b):
    m = (r.index >= a) & (r.index <= b)
    x, t = r[m], tom[m]
    return {"tom": round(x[t].mean() * 100, 3), "other": round(x[~t].mean() * 100, 3), "nTom": int(t.sum()),
            "tomHit": round((x[t] > 0).mean() * 100, 1), "otherHit": round((x[~t] > 0).mean() * 100, 1),
            "shareOfReturn": round(x[t].sum() / x.sum() * 100, 1) if x.sum() else None}
R["tom"] = {"1990-2014": tomstats("1990-01-01", "2014-12-31"), "2015-": tomstats("2015-01-01", "2030-01-01"), "1990-": tomstats("1990-01-01", "2030-01-01")}
# 날짜별(T-5..T+5) 평균
prof = {}
for k in range(-6, 6):
    msk = (pos_from_end == (-k - 1)) if k < 0 else (pos_from_start == k)
    prof[k] = [round(r[msk & (r.index >= "1990")].mean() * 100, 3), round(r[msk & (r.index >= "2015")].mean() * 100, 3)]
R["tomProfile"] = prof

# ---------------- FOMC 일정 (연준 공식 페이지)
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research taengza8686@users.noreply.github.com"}
MON = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1)}
fomc = set(); errs = []
for y in range(1994, 2021):
    try:
        h = requests.get(f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm", headers=UA, timeout=30).text
        for m in re.finditer(r"([A-Z][a-z]+)\s+(\d{1,2})(?:\s*-\s*(?:([A-Z][a-z]+)\s+)?(\d{1,2}))?\s+Meeting\s*-\s*(\d{4})", h):
            m1, d1, m2, d2, yy = m.groups()
            mm = MON.get(m2 or m1); dd = int(d2 or d1)
            if mm and int(yy) == y:
                fomc.add(dt.date(y, mm, dd).isoformat())
        time.sleep(0.3)
    except Exception as e:
        errs.append(f"{y}:{e}")
try:
    h = requests.get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", headers=UA, timeout=30).text
    for blk in re.split(r'<div class="panel panel-default">', h):
        ym_ = re.search(r"(\d{4}) FOMC Meetings", blk)
        if not ym_:
            continue
        y = int(ym_.group(1))
        for m in re.finditer(r'fomc-meeting__month[^>]*>\s*<strong>([A-Za-z/]+)</strong>.*?fomc-meeting__date[^>]*>\s*([\d\-]+)(\*?)', blk, re.S):
            mon, days, star = m.groups()
            mon = mon.split("/")[-1]
            mm = {k[:3]: v for k, v in MON.items()}.get(mon[:3]); dd = int(days.split("-")[-1])
            if mm:
                fomc.add(dt.date(y, mm, dd).isoformat())
except Exception as e:
    errs.append(f"cal:{e}")
fomc = sorted(fomc)
R["fomc"] = {"n": len(fomc), "byYear": {str(y): [d for d in fomc if d.startswith(str(y))] for y in range(1994, 2028)}, "errs": errs[:5]}
fd = pd.to_datetime([d for d in fomc if d <= str(r.index[-1].date())])
isF = r.index.isin(fd)
def fstats(a, b):
    m = (r.index >= a) & (r.index <= b)
    x, f = r[m], isF[m]
    return {"fomcDay": round(x[f].mean() * 100, 3), "other": round(x[~f].mean() * 100, 3), "n": int(f.sum()), "hit": round((x[f] > 0).mean() * 100, 1)}
R["fomcStats"] = {"1994-2015": fstats("1994-09-01", "2015-12-31"), "2016-": fstats("2016-01-01", "2030-01-01")}

# ---------------- 연기금 리밸런싱 (60/40 이탈)
eq, bd = P.get("^SP500TR"), P.get("VBMFX")
rows = []
if eq is not None and bd is not None:
    df = pd.concat([eq.rename("e"), bd.rename("b")], axis=1).dropna()
    df = df[df.index >= "1989-01-01"]
    g = df.groupby(df.index.to_period("M"))
    months = list(g.groups.keys())
    for i in range(1, len(months) - 1):
        cur = g.get_group(months[i]); prev = g.get_group(months[i - 1]); nxt = g.get_group(months[i + 1])
        if len(cur) < 10:
            continue
        e0, b0 = prev["e"].iloc[-1], prev["b"].iloc[-1]
        t5 = cur.iloc[-6]
        sig5 = (t5["e"] / e0 - 1) - (t5["b"] / b0 - 1)
        sigE = (cur["e"].iloc[-1] / e0 - 1) - (cur["b"].iloc[-1] / b0 - 1)
        rows.append({"m": str(months[i]), "sig5": sig5, "sigE": sigE, "q": months[i].month % 3 == 0,
                     "last5": cur["e"].iloc[-1] / t5["e"] - 1, "next1": nxt["e"].iloc[0] / cur["e"].iloc[-1] - 1,
                     "next3": nxt["e"].iloc[min(2, len(nxt) - 1)] / cur["e"].iloc[-1] - 1})
    rb = pd.DataFrame(rows)
    def rbstat(d, s, y):
        q = pd.qcut(d[s], 3, labels=False)
        return {"corr": round(d[s].corr(d[y]), 3), "n": len(d), "lowT": round(d[y][q == 0].mean() * 100, 3), "midT": round(d[y][q == 1].mean() * 100, 3), "highT": round(d[y][q == 2].mean() * 100, 3)}
    R["rebal"] = {}
    for per, d in [("all", rb), ("2010-", rb[rb.m >= "2010"]), ("qEnd", rb[rb.q]), ("qEnd2010-", rb[rb.q & (rb.m >= "2010")])]:
        R["rebal"][per] = {"sig5→last5": rbstat(d, "sig5", "last5"), "sigE→next1": rbstat(d, "sigE", "next1"), "sigE→next3": rbstat(d, "sigE", "next3")}
    R["rebalRecent"] = rb.tail(6).round(4).to_dict("records")

# ---------------- 평균 상관관계 (섹터 ETF 9개)
S = pd.concat([P[s].rename(s) for s in SECT if s in P], axis=1).dropna()
SR = S.pct_change().dropna()
def avgcorr(x):
    c = x.corr().values; n = c.shape[0]
    return (c.sum() - n) / (n * (n - 1))
def avgvar(x):
    return float((x.var() * 252).mean())
tr = P["^SP500TR"]; irx = P["^IRX"]
# 분기(비중첩)
qs = SR.groupby(SR.index.to_period("Q"))
qrows = []
qk = list(qs.groups.keys())
for i, k in enumerate(qk[:-1]):
    x = qs.get_group(k)
    if len(x) < 40:
        continue
    e0 = tr[tr.index <= x.index[-1]].iloc[-1]
    nx = qs.get_group(qk[i + 1]).index[-1]
    e1 = tr[tr.index <= nx].iloc[-1]
    rf = irx[irx.index <= x.index[-1]].iloc[-1] / 100 / 4
    mv = float(SR.loc[x.index].mean(axis=1).var() * 252)
    qrows.append({"q": str(k), "ac": avgcorr(x), "av": avgvar(x), "mv": mv, "fx": e1 / e0 - 1 - rf})
qd = pd.DataFrame(qrows)
def oos(d, xcol, ycol, start):
    errs_m, errs_h = [], []
    for i in range(len(d)):
        if d.q.iloc[i] < start:
            continue
        tr_ = d.iloc[:i]
        if len(tr_) < 20:
            continue
        b = np.polyfit(tr_[xcol], tr_[ycol], 1)
        pm = b[0] * d[xcol].iloc[i] + b[1]; ph = tr_[ycol].mean()
        errs_m.append((d[ycol].iloc[i] - pm) ** 2); errs_h.append((d[ycol].iloc[i] - ph) ** 2)
    return round((1 - sum(errs_m) / sum(errs_h)) * 100, 2) if errs_h else None
qd["acx"] = qd.ac
quint = pd.qcut(qd.ac, 5, labels=False)
R["corrQ"] = {"n": len(qd), "since": qd.q.iloc[0], "corr_ac": round(qd.ac.corr(qd.fx), 3), "corr_av": round(qd.av.corr(qd.fx), 3), "corr_mv": round(qd.mv.corr(qd.fx), 3),
              "quint": [round(qd.fx[quint == k].mean() * 100, 2) for k in range(5)], "quintRange": [[round(qd.ac[quint == k].min(), 2), round(qd.ac[quint == k].max(), 2)] for k in range(5)],
              "oos2008": oos(qd, "ac", "fx", "2008Q1"), "oos2012": oos(qd, "ac", "fx", "2012Q1"),
              "post2010corr": round(qd[qd.q >= "2010Q1"].ac.corr(qd[qd.q >= "2010Q1"].fx), 3),
              "now": qd.tail(4).round(4).to_dict("records")}
# 다변량: ac + av
try:
    X = np.column_stack([np.ones(len(qd)), qd.ac, qd.av]); b = np.linalg.lstsq(X, qd.fx, rcond=None)[0]
    R["corrQ"]["multi_b"] = [round(v, 4) for v in b]
except Exception:
    pass
# 일별 63일 이동
roll = [(SR.index[i], avgcorr(SR.iloc[i - 63:i])) for i in range(63, len(SR), 5)]
ac63 = pd.Series([v for _, v in roll], index=[d for d, _ in roll])
R["ac63"] = {"last": round(ac63.iloc[-1], 3), "pct": round((ac63 <= ac63.iloc[-1]).mean() * 100, 1), "median": round(ac63.median(), 3), "min": round(ac63.min(), 3), "max": round(ac63.max(), 3)}
if "^COR3M" in P:
    c3 = P["^COR3M"]; j = pd.concat([ac63.rename("a"), c3.rename("c")], axis=1).dropna()
    R["cor3m"] = {"since": str(c3.index[0].date()), "last": round(float(c3.iloc[-1]), 2), "corrWithRealized": round(j.a.corr(j.c), 3) if len(j) > 20 else None}
    # COR3M 월말 → 3개월 뒤 수익
    cm = c3.resample("ME").last(); tm = tr.resample("ME").last(); f3 = tm.shift(-3) / tm - 1
    jj = pd.concat([cm.rename("c"), f3.rename("f")], axis=1).dropna()
    if len(jj) > 24:
        qq = pd.qcut(jj.c, 5, labels=False)
        R["cor3m"]["fwd3"] = {"n": len(jj), "corr": round(jj.c.corr(jj.f), 3), "quint": [round(jj.f[qq == k].mean() * 100, 2) for k in range(5)]}

# ---------------- 자사주 블랙아웃 (SEC 8-K Item 2.02 = 실적 발표일)
tick = [t.strip() for t in Path("research/sp500.txt").read_text().split() if t.strip()]
try:
    m = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA, timeout=30).json()
    cikmap = {v["ticker"].upper(): int(v["cik_str"]) for v in m.values()}
except Exception as e:
    cikmap = {}; R["secErr"] = str(e)
rel = {}
miss = []
for t in tick:
    cik = cikmap.get(t.replace(".", "-")) or cikmap.get(t)
    if not cik:
        miss.append(t); continue
    try:
        time.sleep(0.11)
        j = requests.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=UA, timeout=30).json()
        rc = j["filings"]["recent"]
        ds = sorted({rc["filingDate"][i] for i, f in enumerate(rc["form"]) if f in ("8-K", "8-K/A") and "2.02" in (rc["items"][i] or "")})
        rel[t] = ds
    except Exception:
        miss.append(t)
R["blackout"] = {"nFound": sum(1 for v in rel.values() if v), "missing": len(miss), "earliestMedian": sorted(v[0] for v in rel.values() if v)[len(rel) // 2] if rel else None}
days = pd.bdate_range("2023-01-02", dt.date.today())
def share(rule):
    out = []
    rels = {t: pd.to_datetime(v) for t, v in rel.items() if len(v) >= 4}
    for d in days:
        n = b = 0
        for t, v in rels.items():
            if d < v[0] or d > v[-1] + pd.Timedelta(days=100):
                continue
            n += 1
            nxt = v[v >= d - pd.Timedelta(days=2)]
            if not len(nxt):
                continue   # 다음 발표일 미상
            e = nxt[0]
            if rule == "A":
                inb = (d >= e - pd.Timedelta(days=35)) and (d <= e + pd.Timedelta(days=2))
            else:
                qe = (e - pd.Timedelta(days=15)).to_period("Q").start_time - pd.Timedelta(days=1)   # 발표 직전 분기 말
                inb = (d >= qe - pd.Timedelta(days=14)) and (d <= e + pd.Timedelta(days=2))
            b += inb
        out.append((d, b / n * 100 if n else np.nan, n))
    return pd.DataFrame(out, columns=["d", "s", "n"]).set_index("d")
anchors = ["2024-03-11", "2024-04-11", "2025-04-25", "2026-01-15", "2026-02-06", "2026-04-14", "2026-04-28", "2026-05-15"]
for rule in ("A", "B"):
    sh = share(rule)
    R["blackout"][rule] = {a: [round(float(sh.s.asof(pd.Timestamp(a))), 1), int(sh.n.asof(pd.Timestamp(a)))] for a in anchors}
    R["blackout"][rule + "_last"] = [str(sh.index[-1].date()), round(float(sh.s.iloc[-1]), 1)]
    # 블랙아웃 비율과 S&P 500 (주간) 관계
    w = sh.s.resample("W-FRI").mean(); sw = spx.resample("W-FRI").last(); f1 = sw.shift(-1) / sw - 1
    vol = r.rolling(5).std().resample("W-FRI").last().shift(-1)
    jj = pd.concat([w.rename("b"), f1.rename("f"), vol.rename("v")], axis=1).dropna()
    R["blackout"][rule + "_rel"] = {"n": len(jj), "corrRet": round(jj.b.corr(jj.f), 3), "corrNextVol": round(jj.b.corr(jj.v), 3),
                                     "hiRet": round(jj.f[jj.b >= 60].mean() * 100, 3), "loRet": round(jj.f[jj.b < 30].mean() * 100, 3),
                                     "hiVol": round(jj.v[jj.b >= 60].mean() * 100 * 15.87, 2), "loVol": round(jj.v[jj.b < 30].mean() * 100 * 15.87, 2)}
(OUT / "probe.json").write_text(json.dumps(R, indent=1, default=str, ensure_ascii=False))
print(json.dumps(R, default=str, ensure_ascii=False)[:3000])
