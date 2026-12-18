"""00-14 밸류에이션·장기 기대수익 — Shiller CAPE · 초과 CAPE 수익률 · CAPE로 본 향후 10년 실질수익 · 현재 선행 P/E.

근거
- Campbell·Shiller(1998)·Shiller: 10년 평균 실질이익으로 나눈 P/E(CAPE)는 단기 예측력은 약하지만 10년 이상 장기 수익률과 강한 (−) 관계.
- Goyal·Welch(2008, RFS): 밸류에이션 지표는 단기(1년 이하) 예측에서 표본 외 성과가 과거 평균보다 못함.
데이터: Robert Shiller ie_data.xls (shillerdata.com, 월별 1871~) · 선행·후행 P/E는 사이트 유니버스 S&P 500 종목 합산 · FRED DFII10(10년 TIPS)
"""
from __future__ import annotations

import io
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

HDR = {"User-Agent": "Mozilla/5.0 (AlphaMining research dashboard)"}


def _r(v, k=2):
    return None if v is None or not np.isfinite(v) else round(float(v), k)


def load_shiller(cache: Path) -> pd.DataFrame:
    if not (cache.exists() and time.time() - cache.stat().st_mtime < 3 * 86400):
        h = requests.get("https://shillerdata.com/", headers=HDR, timeout=60).text
        links = [l for l in re.findall(r'href="([^"]+\.xls[^"]*)"', h) if "ie_data" in l.lower()]
        if not links:
            raise RuntimeError("shillerdata.com에서 ie_data.xls 링크를 찾지 못함")
        u = ("https:" + links[0]) if links[0].startswith("//") else links[0]
        r = requests.get(u, headers=HDR, timeout=120)
        r.raise_for_status()
        cache.parent.mkdir(parents=True, exist_ok=True); cache.write_bytes(r.content)
    df = pd.read_excel(io.BytesIO(cache.read_bytes()), sheet_name="Data", header=None, skiprows=8)
    df = df.rename(columns={0: "date", 1: "P", 2: "D", 3: "E", 4: "CPI", 6: "GS10", 12: "CAPE"})
    df = df[pd.to_numeric(df.date, errors="coerce").notna()].copy()
    df["date"] = pd.to_numeric(df.date)
    y = df.date.astype(int); m = ((df.date - y) * 100).round().astype(int).replace(0, 10)
    df.index = pd.to_datetime(dict(year=y, month=m, day=1)) + pd.offsets.MonthEnd(0)
    for c in ("P", "D", "E", "CPI", "GS10", "CAPE"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df[["P", "D", "E", "CPI", "GS10", "CAPE"]]


def valuation(sh: pd.DataFrame, members: list[dict], tips: pd.Series | None) -> dict | None:
    cape = sh.CAPE.dropna()
    cape = cape[cape > 0]
    rp = sh.P * sh.CPI.iloc[-1] / sh.CPI; rd = sh.D * sh.CPI.iloc[-1] / sh.CPI
    tri = ((rp + rd.ffill() / 12) / rp.shift(1)).fillna(1).cumprod()
    f10 = (tri.shift(-120) / tri) ** 0.1 - 1
    j = pd.concat([np.log(cape).rename("lc"), f10.rename("f"), cape.rename("c")], axis=1).dropna()
    b = np.polyfit(j.lc, j.f, 1); res = j.f - (b[0] * j.lc + b[1]); sd = float(res.std())
    now_c = float(cape.iloc[-1]); imp = float(b[0] * np.log(now_c) + b[1])
    # 표본 외(1931~): 그 시점에 결과가 확정된(10년 전까지) 데이터로만 추정
    em, eh = [], []
    for i in range(len(j)):
        d = j.index[i]
        if d < pd.Timestamp("1931-01-01"):
            continue
        tr = j[j.index <= d - pd.DateOffset(months=120)]
        bb = np.polyfit(tr.lc, tr.f, 1)
        em.append((j.f.iloc[i] - (bb[0] * j.lc.iloc[i] + bb[1])) ** 2); eh.append((j.f.iloc[i] - tr.f.mean()) ** 2)
    # 비슷한 CAPE(±10%)였던 달의 실제 10년 실질수익
    near = j[(j.c >= now_c * 0.9) & (j.c <= now_c * 1.1)]
    # 초과 CAPE 수익률 = 1/CAPE − (10년 금리 − 과거 10년 연평균 물가상승률)
    infl10 = (sh.CPI / sh.CPI.shift(120)) ** 0.1 - 1
    ecy = (1 / cape * 100 - (sh.GS10 - infl10 * 100)).dropna()
    qs = pd.qcut(j.c, 5, labels=False)
    quint = [{"lo": _r(j.c[qs == k].min(), 1), "hi": _r(j.c[qs == k].max(), 1), "f10": _r(j.f[qs == k].mean() * 100, 1), "min": _r(j.f[qs == k].min() * 100, 1), "max": _r(j.f[qs == k].max() * 100, 1)} for k in range(5)]
    out = {"asOf": str(cape.index[-1].date())[:7], "eAsOf": str(sh.E.last_valid_index().date())[:7],
           "cape": {"now": _r(now_c, 1), "pct": _r((cape <= now_c).mean() * 100, 0), "pct1990": _r((cape[cape.index >= "1990"] <= now_c).mean() * 100, 0),
                    "median": _r(cape.median(), 1), "max": _r(cape.max(), 1), "maxDate": str(cape.idxmax().date())[:7], "since": str(cape.index[0].date())[:4]},
           "ecy": {"now": _r(ecy.iloc[-1], 2), "pct": _r((ecy <= ecy.iloc[-1]).mean() * 100, 0), "median": _r(ecy.median(), 2)},
           "model": {"b": [_r(b[0], 4), _r(b[1], 4)], "r2": _r((1 - res.var() / j.f.var()) * 100, 1), "sd": _r(sd * 100, 1), "implied": _r(imp * 100, 1),
                     "lo": _r((imp - sd) * 100, 1), "hi": _r((imp + sd) * 100, 1), "oos": _r((1 - sum(em) / sum(eh)) * 100, 1), "n": int(len(j)),
                     "lastOutcome": str(j.index[-1].date())[:7], "nearN": int(len(near)), "nearMean": _r(near.f.mean() * 100, 1) if len(near) else None,
                     "nearMin": _r(near.f.min() * 100, 1) if len(near) else None, "nearMax": _r(near.f.max() * 100, 1) if len(near) else None},
           "quint": quint,
           "hist": {"d": [str(d.date())[:7] for d in cape.index], "cape": [_r(v, 1) for v in cape], "ecy": [_r(v, 2) for v in ecy.reindex(cape.index)]},
           "scatter": [[_r(r.c, 1), _r(r.f * 100, 1), str(i.date())[:4]] for i, r in j.iloc[::3].iterrows()]}
    # 사이트 유니버스 기준 S&P 500 선행·후행 P/E (시가총액 합 ÷ 이익 합)
    members = [m for m in members if m.get("ticker") not in ("GOOG", "FOX", "NWS")]   # 같은 회사의 두 번째 주식 종류(시가총액 중복) 제외
    fw = [(m["mktCap"], m["mktCap"] / m["fwdPe"]) for m in members if m.get("mktCap") and m.get("fwdPe") and m["fwdPe"] > 0]
    tt = [(m["mktCap"], m["mktCap"] / m["peTTM"]) for m in members if m.get("mktCap") and m.get("peTTM") and m["peTTM"] > 0]
    if fw:
        fpe = sum(a for a, _ in fw) / sum(e for _, e in fw)
        out["pe"] = {"fwd": _r(fpe, 1), "ttm": _r(sum(a for a, _ in tt) / sum(e for _, e in tt), 1) if tt else None, "nFwd": len(fw), "nTtm": len(tt), "of": len(members)}
        if tips is not None and len(tips.dropna()):
            tv = float(tips.dropna().iloc[-1])
            out["pe"].update({"tips": _r(tv, 2), "tipsAsOf": str(tips.dropna().index[-1].date()), "erp": _r(100 / fpe - tv, 2), "ey": _r(100 / fpe, 2)})
    return out
