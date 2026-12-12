"""00-9 시장 전체 공매도 잔고 (Aggregate Short Interest).

근거: Rapach·Ringgenberg·Zhou (2016, JFE) "Short interest and aggregate stock returns" —
  종목별 공매도 잔고 ÷ 상장주식수(SIR)를 동일가중 평균 → 로그 → 선형 추세 제거 → 표준화한 지수(SII)가
  높을수록 이후 시장 수익률이 낮았다(1973–2014, 월간).
여기서는:
  - 데이터: FINRA Consolidated Short Interest(거래소 상장 + OTC, 월 2회 결산일 기준, 무료·인증 불필요 Query API).
    FINRA가 거래소 상장 종목까지 통합 공개한 시점 이후만 있어 이력이 짧다(약 2022년 중반~).
  - 대상: 사이트 유니버스(Russell 1000 근사) 중 S&P 500 구성종목. 상장주식수는 현재 값(시가총액 ÷ 주가)으로 근사.
  - 지수: SIR 동일가중 평균(%) · 시총가중 평균 · 합계 공매도 ÷ 합계 일평균거래량(Days to cover).
    이력이 짧아 논문식 '선형 추세 제거'는 하지 않고, 이 기간 안에서의 백분위·z점수로 위치를 보여준다.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import time

import numpy as np
import pandas as pd
import requests

API = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
H = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "AlphaDesk/1.0 (personal dashboard)"}


def _post(body, timeout=90):
    for att in range(3):
        try:
            r = requests.post(API, headers=H, json=body, timeout=timeout)
            if r.status_code == 200:
                return r.json() if r.text.strip() else []
            if r.status_code in (400, 404):
                return None
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2 + 3 * att)
    return None


def _candidates(start: dt.date, end: dt.date):
    """FINRA 결산일 후보: 매달 15일 무렵(그 전 영업일까지)·말일 무렵(그 전 영업일까지)."""
    y, m = start.year, start.month
    while dt.date(y, m, 1) <= end:
        last = calendar.monthrange(y, m)[1]
        for anchor in (15, last):
            c = []
            d = dt.date(y, m, anchor)
            while len(c) < 4:
                if d.weekday() < 5:
                    c.append(d)
                d -= dt.timedelta(days=1)
            yield [x for x in c if x <= end]
        m += 1
        if m > 12:
            y, m = y + 1, 1


def _fetch_date(d: dt.date, symbols: list[str]):
    """한 결산일의 지정 종목 공매도 잔고 → {sym: (short, adv)}. 데이터 없는 날이면 None."""
    probe = _post({"limit": 1, "compareFilters": [{"compareType": "EQUAL", "fieldName": "settlementDate", "fieldValue": d.isoformat()}]}, 60)
    if not probe:
        return None
    out = {}
    for i in range(0, len(symbols), 900):
        part = symbols[i:i + 900]
        rows = _post({"limit": 5000, "fields": ["symbolCode", "currentShortPositionQuantity", "averageDailyVolumeQuantity"],
                      "compareFilters": [{"compareType": "EQUAL", "fieldName": "settlementDate", "fieldValue": d.isoformat()}],
                      "domainFilters": [{"fieldName": "symbolCode", "values": part}]})
        if rows is None:   # 종목 필터가 안 되면 그 날짜 전체를 페이지로 받아 거름
            want, off = set(symbols), 0
            while True:
                rr = _post({"limit": 5000, "offset": off, "fields": ["symbolCode", "currentShortPositionQuantity", "averageDailyVolumeQuantity"],
                            "compareFilters": [{"compareType": "EQUAL", "fieldName": "settlementDate", "fieldValue": d.isoformat()}]}, 120)
                if not rr:
                    break
                for x in rr:
                    if x.get("symbolCode") in want:
                        out[x["symbolCode"]] = (x.get("currentShortPositionQuantity"), x.get("averageDailyVolumeQuantity"))
                off += len(rr)
                if len(rr) < 5000:
                    break
            return out
        for x in rows:
            out[x.get("symbolCode")] = (x.get("currentShortPositionQuantity"), x.get("averageDailyVolumeQuantity"))
    return out


def load_history(cache_dir, symbols: list[str], log, start=dt.date(2021, 6, 1)):
    """결산일별 캐시(과거 날짜는 바뀌지 않음) + 새 날짜만 받기. 반환 {date_iso: {sym: [short, adv]}}"""
    cache_dir.mkdir(exist_ok=True, parents=True)
    qmap = {x.replace(".", "").replace("-", "").replace("/", ""): x for x in symbols}   # FINRA 표기: BRK.B → BRKB
    qsyms = sorted(qmap)
    idx_p = cache_dir / "_dates.json"
    meta = json.loads(idx_p.read_text()) if idx_p.exists() else {"dates": [], "missing": [], "symbols": 0}
    found = set(meta["dates"])
    miss = set(meta.get("missing", []))
    today = dt.date.today()
    calls = 0
    for cands in _candidates(start, today):
        if any(c.isoformat() in found for c in cands):
            continue
        # 최근 3주 안의 후보는 아직 공개 전일 수 있어 '없음'으로 기억하지 않음
        for c in cands:
            ci = c.isoformat()
            if ci in miss:
                continue
            data = _fetch_date(c, qsyms)
            calls += 1
            if data:
                data = {qmap.get(k, k): v for k, v in data.items()}
                (cache_dir / f"{ci}.json").write_text(json.dumps(data))
                found.add(ci)
                break
            if (today - c).days > 21:
                miss.add(ci)
    # 유니버스가 바뀌어 새 종목이 생겼으면 최근 결산일은 다시 받음(오래된 날짜는 그대로)
    meta = {"dates": sorted(found), "missing": sorted(miss), "symbols": len(symbols)}
    idx_p.write_text(json.dumps(meta))
    hist = {}
    for d in sorted(found):
        p = cache_dir / f"{d}.json"
        if p.exists():
            hist[d] = json.loads(p.read_text())
    log(f"   공매도 결산일 {len(hist)}개 (이번에 FINRA 조회 {calls}회){' · 첫 날짜 ' + min(hist) if hist else ''}")
    return hist


def short_interest(hist: dict, shares: dict, caps: dict, spx: pd.Series | None, names: dict | None = None):
    if not hist:
        return None
    rows = []
    for d, data in sorted(hist.items()):
        sir, w, ss, adv = [], [], 0.0, 0.0
        for sym, (sh, av) in data.items():
            n = shares.get(sym)
            if not sh or not n or n <= 0:
                continue
            x = sh / n * 100
            if not (0 <= x < 80):
                continue
            sir.append(x)
            w.append(caps.get(sym) or 0)
            ss += sh
            adv += av or 0
        if len(sir) < 100:
            continue
        sir, w = np.array(sir), np.array(w)
        rows.append({"d": d, "ew": float(sir.mean()), "cw": float((sir * w).sum() / w.sum()) if w.sum() > 0 else None,
                     "med": float(np.median(sir)), "dtc": float(ss / adv) if adv > 0 else None, "n": int(len(sir))})
    if not rows:
        return None
    df = pd.DataFrame(rows).set_index("d")
    df.index = pd.to_datetime(df.index)
    ew = df["ew"]
    z = (ew.iloc[-1] - ew.mean()) / (ew.std() or 1)
    pct = float((ew < ew.iloc[-1]).mean() * 100)
    # 이후 S&P 500 수익률(결산일 다음 공개일 기준이 아니라 결산일 종가 기준 — 공개는 약 8영업일 뒤라는 점 유의)
    fwd = {}
    if spx is not None and len(spx):
        s = spx.sort_index()
        for h_days, key in ((21, "f1"), (63, "f3")):
            vals = []
            for d0 in df.index:
                i0 = s.index.searchsorted(d0 + pd.Timedelta(days=12))   # 공개 지연(약 8영업일) 반영해 공개일 무렵부터 측정
                if i0 + h_days < len(s):
                    vals.append(float(s.iloc[i0 + h_days] / s.iloc[i0] - 1) * 100)
                else:
                    vals.append(np.nan)
            df[key] = vals
        for key in ("f1", "f3"):
            d_ = df[["ew", key]].dropna()
            if len(d_) >= 20:
                c = float(np.corrcoef(d_["ew"], d_[key])[0, 1])
                hi = d_[d_["ew"] >= d_["ew"].median()][key].mean()
                lo = d_[d_["ew"] < d_["ew"].median()][key].mean()
                fwd[key] = {"corr": round(c, 3), "n": int(len(d_)), "high": round(float(hi), 2), "low": round(float(lo), 2)}
    # 최신 결산일 종목 순위
    last_d = max(hist)
    prev_d = sorted(hist)[-2] if len(hist) > 1 else None
    top, chg = [], []
    for sym, (sh, av) in hist[last_d].items():
        n = shares.get(sym)
        if not sh or not n:
            continue
        x = sh / n * 100
        if x >= 80:
            continue
        p = None
        if prev_d and sym in hist[prev_d] and hist[prev_d][sym][0]:
            p = hist[prev_d][sym][0] / n * 100
        top.append({"t": sym, "name": (names or {}).get(sym, ""), "sir": round(x, 2), "dtc": round(sh / av, 1) if av else None, "chg": round(x - p, 2) if p is not None else None})
    top.sort(key=lambda r: -r["sir"])
    chg = sorted([r for r in top if r["chg"] is not None], key=lambda r: -abs(r["chg"]))[:15]
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else None
    yago = df[df.index <= df.index[-1] - pd.Timedelta(days=360)]
    return {
        "asOf": last_d, "since": df.index[0].strftime("%Y-%m-%d"), "nDates": int(len(df)), "nStocks": int(last["n"]),
        "ew": round(float(last["ew"]), 3), "cw": round(float(last["cw"]), 3) if last["cw"] is not None else None, "dtc": round(float(last["dtc"]), 2) if last["dtc"] else None,
        "chgPrev": round(float(last["ew"] - prev["ew"]), 3) if prev is not None else None,
        "chg1y": round(float(last["ew"] - yago["ew"].iloc[-1]), 3) if len(yago) else None,
        "z": round(float(z), 2), "pct": round(pct, 1), "fwd": fwd,
        "hist": {"d": [x.strftime("%Y-%m-%d") for x in df.index], "ew": [round(float(v), 3) for v in df["ew"]],
                 "cw": [None if v is None or not np.isfinite(v) else round(float(v), 3) for v in df["cw"]],
                 "dtc": [None if v is None or not np.isfinite(v) else round(float(v), 2) for v in df["dtc"]]},
        "top": top[:20], "movers": chg,
    }
