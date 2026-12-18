"""CFTC Commitments of Traders — Traders in Financial Futures(TFF, 선물만) 레버리지 펀드·자산운용사 순포지션.

- 출처: CFTC Public Reporting(Socrata) 데이터셋 gpe5-46if (TFF Futures Only). 실패 시 연도별 zip(fut_fin_txt_YYYY.zip).
- 화요일 기준 포지션, 금요일 오후 3:30(미 동부) 공개 → 3일 지연.
- 금액 = 순계약 × 승수 × 그날 지수(채권은 가격×1000).
"""
from __future__ import annotations

import datetime as dt
import io
import zipfile

import pandas as pd
import requests

MARKETS = [  # key, 이름, CFTC 코드 후보(통합 우선), 승수, 가격 심볼
    ("ES", "S&P 500 (E-mini+Micro 통합)", ["13874+", "13874A"], 50, "^GSPC"),
    ("NQ", "Nasdaq-100 (E-mini+Micro 통합)", ["20974+", "209742"], 20, "^NDX"),
    ("RTY", "Russell 2000 E-mini", ["239742"], 50, "^RUT"),
    ("ZN", "미 10년 국채 선물", ["043602"], 1000, "ZN=F"),
    ("VX", "VIX 선물 (Cboe)", ["1170E1"], 1000, "^VIX"),
]
SOCRATA = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
UA = {"User-Agent": "AlphaMining research (contact: taengza8686@users.noreply.github.com)"}


def _socrata(codes: list[str], since: str) -> pd.DataFrame:
    q = ",".join(f"'{c}'" for c in codes)
    params = {"$where": f"cftc_contract_market_code in({q}) AND report_date_as_yyyy_mm_dd >= '{since}'",
              "$select": "report_date_as_yyyy_mm_dd,cftc_contract_market_code,market_and_exchange_names,open_interest_all,"
                         "lev_money_positions_long,lev_money_positions_short,asset_mgr_positions_long,asset_mgr_positions_short",
              "$limit": 50000, "$order": "report_date_as_yyyy_mm_dd"}
    r = requests.get(SOCRATA, params=params, headers=UA, timeout=60)
    r.raise_for_status()
    df = pd.DataFrame(r.json())
    if not len(df):
        return df
    df = df.rename(columns={"report_date_as_yyyy_mm_dd": "date", "cftc_contract_market_code": "code"})
    return df


def _zip_years(years: list[int]) -> pd.DataFrame:
    parts = []
    for y in years:
        r = requests.get(f"https://www.cftc.gov/files/dea/history/fut_fin_txt_{y}.zip", headers=UA, timeout=120)
        if r.status_code != 200:
            continue
        z = zipfile.ZipFile(io.BytesIO(r.content))
        d = pd.read_csv(z.open(z.namelist()[0]), low_memory=False)
        d.columns = [c.strip() for c in d.columns]
        m = {"Report_Date_as_YYYY-MM-DD": "date", "CFTC_Contract_Market_Code": "code", "Market_and_Exchange_Names": "market_and_exchange_names",
             "Open_Interest_All": "open_interest_all", "Lev_Money_Positions_Long_All": "lev_money_positions_long",
             "Lev_Money_Positions_Short_All": "lev_money_positions_short", "Asset_Mgr_Positions_Long_All": "asset_mgr_positions_long",
             "Asset_Mgr_Positions_Short_All": "asset_mgr_positions_short"}
        parts.append(d.rename(columns=m)[[v for v in m.values() if v in d.rename(columns=m).columns]])
    return pd.concat(parts) if parts else pd.DataFrame()


def cot_positions(px: dict, years: int = 3, warn=print) -> dict | None:
    since = (dt.date.today() - dt.timedelta(days=365 * years + 14)).isoformat()
    allc = [c for _, _, cs, _, _ in MARKETS for c in cs]
    src = "CFTC Public Reporting (TFF, 선물만)"
    try:
        raw = _socrata(allc, since)
    except Exception as ex:  # noqa: BLE001
        warn(f"COT Socrata 실패 → 연도별 파일로: {str(ex)[:100]}")
        raw = pd.DataFrame()
    if not len(raw):
        try:
            raw = _zip_years(list(range(dt.date.today().year - years, dt.date.today().year + 1)))
            src = "CFTC 연도별 TFF 파일"
        except Exception as ex:  # noqa: BLE001
            warn(f"COT 연도별 파일 실패: {str(ex)[:100]}")
            return None
    if not len(raw):
        return None
    raw["date"] = pd.to_datetime(raw["date"].astype(str).str[:10])
    raw["code"] = raw["code"].astype(str).str.strip()
    raw = raw[raw["date"] >= pd.Timestamp(since)]
    for c in ("open_interest_all", "lev_money_positions_long", "lev_money_positions_short", "asset_mgr_positions_long", "asset_mgr_positions_short"):
        raw[c] = pd.to_numeric(raw[c], errors="coerce")
    out = []
    for key, name, codes, mult, psym in MARKETS:
        code = next((c for c in codes if (raw["code"] == c).sum() >= 20), None)
        if not code:
            continue
        d = raw[raw["code"] == code].drop_duplicates("date").set_index("date").sort_index()
        # 통합 코드(E-mini+Micro)는 집계 기준이 바뀐 시점 이전 값이 작게 잡혀 있어, 미결제약정이 최근 1년 중앙값의 30%도 안 되는 앞부분은 버림
        oi_ = d["open_interest_all"]; ok_ = oi_ >= 0.3 * oi_[oi_.index >= oi_.index[-1] - pd.DateOffset(years=1)].median()
        if ok_.any():
            d = d[d.index >= ok_[ok_].index[0]]
            bad = (~ok_[d.index]).to_numpy().nonzero()[0]
            if len(bad):
                d = d.iloc[bad[-1] + 1:]
        # 통합 코드 이력이 짧으면 그 이전은 E-mini 단독 코드로 이어 붙임(마이크로 비중이 작아 수준 차이 작음)
        if code.endswith("+") and len(codes) > 1 and (d.index[-1] - d.index[0]).days < 365 * (years - 1):
            alt = raw[raw["code"] == codes[1]].drop_duplicates("date").set_index("date").sort_index()
            alt = alt[alt.index < d.index[0]]
            if len(alt):
                d = pd.concat([alt, d])
        lev = d["lev_money_positions_long"] - d["lev_money_positions_short"]
        am = d["asset_mgr_positions_long"] - d["asset_mgr_positions_short"]
        p = px.get(psym)
        price = None
        if p is not None and len(p):
            c = pd.to_numeric(p["Close"].squeeze(), errors="coerce").dropna()
            c.index = pd.to_datetime(c.index).tz_localize(None) if getattr(c.index, "tz", None) else pd.to_datetime(c.index)
            price = c.reindex(c.index.union(d.index)).ffill().reindex(d.index)
        usd = (lambda s: s * mult * price / 1e9) if price is not None else (lambda s: s * float("nan"))
        lev_usd, am_usd = usd(lev), usd(am)
        pct = float((lev[lev.index >= lev.index[-1] - pd.DateOffset(years=3)] <= lev.iloc[-1]).mean() * 100)
        pctL = float((lev <= lev.iloc[-1]).mean() * 100)
        amPct = float((am[am.index >= am.index[-1] - pd.DateOffset(years=3)] <= am.iloc[-1]).mean() * 100)
        amPctL = float((am <= am.iloc[-1]).mean() * 100)
        oi = d["open_interest_all"]
        out.append({"key": key, "name": name, "code": code, "asOf": str(d.index[-1].date()), "oi": int(d["open_interest_all"].iloc[-1]),
                    "lev": int(lev.iloc[-1]), "levChg": int(lev.iloc[-1] - lev.iloc[-2]) if len(lev) > 1 else None,
                    "levUsd": round(float(lev_usd.iloc[-1]), 1) if pd.notna(lev_usd.iloc[-1]) else None,
                    "levUsdChg": round(float(lev_usd.iloc[-1] - lev_usd.iloc[-2]), 1) if len(lev) > 1 and pd.notna(lev_usd.iloc[-2]) else None,
                    "am": int(am.iloc[-1]), "amUsd": round(float(am_usd.iloc[-1]), 1) if pd.notna(am_usd.iloc[-1]) else None,
                    "pct": round(pct), "pctL": round(pctL), "amPct": round(amPct), "amPctL": round(amPctL), "yrs": round((d.index[-1] - d.index[0]).days / 365.25, 1),
                    "amChg": int(am.iloc[-1] - am.iloc[-2]) if len(am) > 1 else None, "lev4w": int(lev.iloc[-1] - lev.iloc[-5]) if len(lev) > 5 else None,
                    "am4w": int(am.iloc[-1] - am.iloc[-5]) if len(am) > 5 else None, "amPctOI": round(float(am.iloc[-1] / oi.iloc[-1] * 100), 1),
                    "levPctOI": round(float(lev.iloc[-1] / d["open_interest_all"].iloc[-1] * 100), 1),
                    "hist": {"d": [x.strftime("%Y-%m-%d") for x in d.index], "lev": [int(x) for x in lev], "am": [int(x) for x in am],
                             "levUsd": [None if pd.isna(x) else round(float(x), 1) for x in lev_usd],
                             "amUsd": [None if pd.isna(x) else round(float(x), 1) for x in am_usd]}})
    if not out:
        return None
    return {"src": src, "asOf": max(m["asOf"] for m in out), "markets": out}
