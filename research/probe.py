"""3차 사전 검증: 신용 심리(EBP·NFCI·HY OAS) · 밸류에이션(CAPE) (임시)."""
import io
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import yfinance as yf

OUT = Path("research/out"); R = {}
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research taengza8686@users.noreply.github.com"}
KEY = os.environ.get("FRED_API_KEY", "")


def fred(sid):
    j = requests.get("https://api.stlouisfed.org/fred/series/observations", params={"series_id": sid, "api_key": KEY, "file_type": "json"}, timeout=60).json()
    s = pd.Series({pd.Timestamp(o["date"]): float(o["value"]) for o in j.get("observations", []) if o["value"] not in (".", "")})
    return s.sort_index()


spx = yf.download("^GSPC", start="1950-01-01", auto_adjust=False, progress=False)["Close"].squeeze().dropna()
spm = spx.resample("ME").last()
# 앞으로 3개월 안 최대 낙폭(월말 기준 → 일별 저점)
dd3 = pd.Series({d: (spx[(spx.index > d) & (spx.index <= d + pd.DateOffset(months=3))].min() / spx[spx.index <= d].iloc[-1] - 1) for d in spm.index[:-3]})
f12 = spm.shift(-12) / spm - 1; f3 = spm.shift(-3) / spm - 1


def auc(score, y):
    s, y = np.asarray(score), np.asarray(y).astype(bool)
    pos, neg = s[y], s[~y]
    if not len(pos) or not len(neg):
        return None
    r = pd.Series(np.concatenate([pos, neg])).rank().values
    return round(float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))), 3)


def test(x: pd.Series, name, start=None):
    x = x.copy(); x.index = x.index.to_period("M").to_timestamp("M")
    x = x.groupby(level=0).last()
    j = pd.concat([x.rename("x"), dd3.rename("dd"), f12.rename("f12"), f3.rename("f3")], axis=1)
    if start:
        j = j[j.index >= start]
    jd = j.dropna(subset=["x", "dd"])
    q = pd.qcut(j.dropna(subset=["x", "f12"]).x, 5, labels=False)
    jf = j.dropna(subset=["x", "f12"])
    R[name] = {"from": str(j.x.dropna().index[0].date()), "n": int(len(jd)), "now": round(float(x.iloc[-1]), 3), "nowAsOf": str(x.index[-1].date()),
               "pct": round(float((x <= x.iloc[-1]).mean() * 100), 1),
               "aucDD10": auc(jd.x, jd.dd <= -0.10), "aucDD5": auc(jd.x, jd.dd <= -0.05), "rateDD10": round(float((jd.dd <= -0.10).mean() * 100), 1),
               "quintF12": [round(float(jf.f12[q == k].mean() * 100), 2) for k in range(5)], "quintDD10": [round(float((jd.dd[pd.qcut(jd.x, 5, labels=False) == k] <= -0.10).mean() * 100), 1) for k in range(5)],
               "corrF12": round(float(jf.x.corr(jf.f12)), 3)}


try:
    t = requests.get("https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv", headers=UA, timeout=60).text
    e = pd.read_csv(io.StringIO(t)); e["date"] = pd.to_datetime(e["date"]); e = e.set_index("date")
    R["ebpCols"] = list(e.columns); R["ebpLast"] = e.tail(3).round(3).reset_index().astype(str).values.tolist()
    test(e["ebp"], "EBP"); test(e["gz_spread"], "GZ"); test(e["est_prob"], "EBP_prob")
except Exception as ex:
    R["ebpErr"] = str(ex)[:200]
for sid in ("NFCI", "ANFCI", "BAMLH0A0HYM2", "BAMLC0A0CM", "NFCICREDIT", "NFCIRISK", "NFCILEVERAGE"):
    try:
        s = fred(sid)
        test(s, sid)
        R[sid]["lastDaily"] = [str(s.index[-1].date()), float(s.iloc[-1])]
    except Exception as ex:
        R[sid + "Err"] = str(ex)[:150]

# ---------------- Shiller 데이터
try:
    h = requests.get("https://shillerdata.com/", headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
    links = sorted(set(re.findall(r'href="([^"]+\.xlsx?[^"]*)"', h.text)))
    R["shillerLinks"] = links[:20]; R["shillerStatus"] = h.status_code
    cand = [l for l in links if "ie_data" in l.lower()] or links
    for l in cand[:3]:
        u = ("https:" + l) if l.startswith("//") else l if l.startswith("http") else "https://shillerdata.com" + ("" if l.startswith("/") else "/") + l
        r = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=120)
        R.setdefault("shillerTry", []).append([u, r.status_code, len(r.content), r.headers.get("content-type")])
        if r.status_code == 200 and len(r.content) > 100000:
            df = pd.read_excel(io.BytesIO(r.content), sheet_name="Data", header=None, skiprows=8)
            R["shillerHead"] = df.iloc[:2, :24].astype(str).values.tolist(); R["shillerTail"] = df.dropna(subset=[0]).tail(4).iloc[:, :24].astype(str).values.tolist()
            df = df.rename(columns={0: "date", 1: "P", 2: "D", 3: "E", 4: "CPI", 6: "GS10", 7: "RP", 9: "RE"})
            df = df[pd.to_numeric(df.date, errors="coerce").notna()]
            df["date"] = pd.to_numeric(df.date)
            y = df.date.astype(int); m = ((df.date - y) * 100).round().astype(int).replace(0, 10)
            df.index = pd.to_datetime(dict(year=y, month=m, day=1)) + pd.offsets.MonthEnd(0)
            for c in ("P", "D", "E", "CPI", "GS10"):
                df[c] = pd.to_numeric(df[c], errors="coerce")
            rp = df.P * df.CPI.iloc[-1] / df.CPI; re_ = df.E * df.CPI.iloc[-1] / df.CPI; rd = df.D * df.CPI.iloc[-1] / df.CPI
            cape = rp / re_.rolling(120).mean()
            R["cape"] = {"lastE": str(df.E.last_valid_index().date()), "lastP": str(df.P.last_valid_index().date()), "capeLast": [str(cape.last_valid_index().date()), round(float(cape.dropna().iloc[-1]), 2)]}
            # 10년 실질 총수익(배당 재투자) vs log CAPE
            tri = (rp + rd / 12).div(rp.shift(1)).fillna(1).cumprod()
            f10 = (tri.shift(-120) / tri) ** (1 / 10) - 1
            j = pd.concat([np.log(cape).rename("lc"), f10.rename("f")], axis=1).dropna()
            b = np.polyfit(j.lc, j.f, 1); res = j.f - (b[0] * j.lc + b[1])
            R["cape"]["reg"] = {"n": len(j), "b": [round(v, 4) for v in b], "r2": round(float(1 - res.var() / j.f.var()), 3), "resSd": round(float(res.std()), 4),
                                "implied": round(float(b[0] * np.log(cape.dropna().iloc[-1]) + b[1]) * 100, 2), "lastOutcome": str(j.index[-1].date())}
            # 표본 외 (1920~ 확장창, 10년 겹침 고려 120개월 전까지 데이터로 추정)
            em, eh = [], []
            for i in range(len(j)):
                d = j.index[i]
                if d < pd.Timestamp("1931-01-01"):
                    continue
                tr = j[j.index <= d - pd.DateOffset(months=120)]
                bb = np.polyfit(tr.lc, tr.f, 1)
                em.append((j.f.iloc[i] - (bb[0] * j.lc.iloc[i] + bb[1])) ** 2); eh.append((j.f.iloc[i] - tr.f.mean()) ** 2)
            R["cape"]["oos"] = round((1 - sum(em) / sum(eh)) * 100, 1)
            break
except Exception as ex:
    R["shillerErr"] = str(ex)[:300]
(OUT / "probe.json").write_text(json.dumps(R, indent=1, default=str, ensure_ascii=False))
print(json.dumps(R, default=str, ensure_ascii=False)[:5000])
