#!/usr/bin/env python3
"""
AlphaDesk 데이터 파이프라인 (Russell 1000 · GitHub Pages용)
=========================================================
매일 1회 실행되어 site/data/ 아래에 정적 JSON을 만듭니다. 홈페이지(site/index.html)는 이 파일만 읽습니다.

  유니버스   : iShares IWB(Russell 1000 추종 ETF) 보유종목 CSV
  재무제표   : SEC EDGAR companyfacts.zip (XBRL, 공식·무료)
  공시 목록  : SEC EDGAR submissions
  주가(EOD)  : Yahoo Finance 일괄 다운로드 (실패 시 FMP_API_KEY 있으면 백업)
  Fwd P/E 등 : Yahoo 부가정보 (7일 캐시, 하루 조회 한도 내에서 순차 갱신)
  R2000 등락 : iShares IWM 보유종목 + Yahoo 종가
  뉴스       : FINNHUB_API_KEY가 있을 때만

산출물: site/data/summary.json(스크리너·지수), site/data/hist/{티커}.json(일봉), site/data/fin/{티커}.json(재무·공시)

테스트:  python build_data.py --max 30 --no-movers
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import math
import os
import sys
import time
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache"
KST = dt.timezone(dt.timedelta(hours=9))

WARNINGS: list[str] = []


def warn(msg: str) -> None:
    WARNINGS.append(msg)
    print(f"  [경고] {msg}", file=sys.stderr)


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------
class SecClient:
    """SEC 규정: User-Agent에 이름+이메일 필수, 초당 10회 이하."""

    def __init__(self, user_agent: str):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self._last = 0.0

    def get_json(self, url: str, cache_name: str | None = None, max_age_h: float = 12):
        if cache_name:
            p = CACHE / cache_name
            if p.exists() and (time.time() - p.stat().st_mtime) < max_age_h * 3600:
                return json.loads(p.read_text())
        wait = 0.12 - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):
            r = self.s.get(url, timeout=30)
            self._last = time.time()
            if r.status_code == 200:
                data = r.json()
                if cache_name:
                    (CACHE / cache_name).parent.mkdir(parents=True, exist_ok=True)
                    (CACHE / cache_name).write_text(json.dumps(data))
                return data
            if r.status_code in (429, 503):
                time.sleep(2 * (attempt + 1))
                continue
            r.raise_for_status()
        r.raise_for_status()


def _d(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


# ---------------------------------------------------------------------------
# SEC: companyfacts → 분기 재무제표
# ---------------------------------------------------------------------------
FORMS_OK = {"10-Q", "10-K", "10-Q/A", "10-K/A", "10-KT", "10-QT"}

# key: (태그 우선순위 목록, 단위, 'dur'|'inst', 병합방식)
#  병합방식 'first' = 우선순위 높은 태그 값, 'max' = 같은 기간 여러 태그 중 최댓값(매출처럼 부분합 태그가 섞일 때)
CONCEPTS = {
    "revenue": (["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                 "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenuesNetOfInterestExpense"], "USD", "dur", "max"),
    "costOfRevenue": (["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"], "USD", "dur", "first"),
    "grossProfit": (["GrossProfit"], "USD", "dur", "first"),
    "opIncome": (["OperatingIncomeLoss"], "USD", "dur", "first"),
    # 영업비용(매출원가 제외: 판관비·연구개발비 등). 태그가 없으면 매출총이익 − 영업이익으로 계산
    "opExpense": (["OperatingExpenses"], "USD", "dur", "first"),
    "netIncome": (["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"], "USD", "dur", "first"),
    "epsDiluted": (["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"], "USD/shares", "dur", "first"),
    "dilutedShares": (["WeightedAverageNumberOfDilutedSharesOutstanding"], "shares", "dur", "first"),
    "dna": (["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
             "DepreciationAndAmortization", "Depreciation"], "USD", "dur", "first"),
    "ocf": (["NetCashProvidedByUsedInOperatingActivities",
             "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"], "USD", "dur", "first"),
    "capex": (["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"], "USD", "dur", "first"),
    "buyback": (["PaymentsForRepurchaseOfCommonStock"], "USD", "dur", "first"),
    "dividends": (["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"], "USD", "dur", "first"),
    # --- 재무상태표(시점) ---
    "cash": (["CashAndCashEquivalentsAtCarryingValue",
              "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash"], "USD", "inst", "first"),
    "stInvest": (["ShortTermInvestments", "MarketableSecuritiesCurrent",
                  "AvailableForSaleSecuritiesDebtSecuritiesCurrent", "AvailableForSaleSecuritiesCurrent",
                  "DebtSecuritiesCurrent"], "USD", "inst", "first"),
    "receivables": (["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"], "USD", "inst", "first"),
    "inventory": (["InventoryNet"], "USD", "inst", "first"),
    "totalAssets": (["Assets"], "USD", "inst", "first"),
    "totalLiabilities": (["Liabilities"], "USD", "inst", "first"),
    "liabAndEquity": (["LiabilitiesAndStockholdersEquity"], "USD", "inst", "first"),
    "equity": (["StockholdersEquity"], "USD", "inst", "first"),
    "equityInclNci": (["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"], "USD", "inst", "first"),
    "ltDebtTotal": (["LongTermDebt"], "USD", "inst", "first"),
    "ltDebtNoncurrent": (["LongTermDebtNoncurrent"], "USD", "inst", "first"),
    "ltDebtCurrent": (["LongTermDebtCurrent"], "USD", "inst", "first"),
    "stBorrowings": (["ShortTermBorrowings"], "USD", "inst", "first"),
    "commercialPaper": (["CommercialPaper"], "USD", "inst", "first"),
}


def collect_facts(us_gaap: dict, tags: list[str], unit: str, kind: str, merge: str):
    """태그 목록에서 사실(fact)을 모아 기간별 1개 값으로 정리.

    - 같은 기간이 여러 공시에 반복 등장하면 가장 최근 제출본(정정 반영)을 사용
    - 반환: dur → {(start,end): val}, inst → {end: val}
    """
    out: dict = {}
    prio: dict = {}
    for p, tag in enumerate(tags):
        entries = us_gaap.get(tag, {}).get("units", {}).get(unit)
        if not entries:
            continue
        best: dict = {}
        for e in entries:
            if e.get("form") not in FORMS_OK:
                continue
            try:
                end = _d(e["end"])
                key = (_d(e["start"]), end) if kind == "dur" else end
            except (KeyError, ValueError):
                continue
            if kind == "dur" and "start" not in e:
                continue
            prev = best.get(key)
            if prev is None or e.get("filed", "") > prev.get("filed", ""):
                best[key] = e
        for key, e in best.items():
            v = float(e["val"])
            if key not in out:
                out[key], prio[key] = v, p
            elif merge == "max":
                out[key] = max(out[key], v)
            # merge == 'first': 이미 더 높은 우선순위 태그 값이 있으면 유지
    return out


def quarterize(facts: dict):
    """기간(duration) 사실 → 분기값 {end: (val, derived, start)}.

    1) 3개월(80~100일) 기간 값은 그대로 사용
    2) 누적(YTD) 값 차분: 같은 회계연도 시작일의 6M−3M, 9M−6M, 12M−9M → 2·3·4분기
       (현금흐름표는 10-Q에 누적값만 나오므로 이 단계가 필수)
    3) 그래도 4분기가 없으면 연간 − (1~3분기 합)
    """
    q: dict = {}

    def has_near(e: dt.date) -> bool:
        return any(abs((e - k).days) <= 7 for k in q)

    for (s, e), v in facts.items():
        if 80 <= (e - s).days + 1 <= 100:
            q[e] = (v, False, s)

    by_start = defaultdict(list)
    for (s, e), v in facts.items():
        d = (e - s).days + 1
        if 80 <= d <= 380:
            by_start[s].append((e, v))
    for s, lst in by_start.items():
        lst.sort()
        for (e0, v0), (e1, v1) in zip(lst, lst[1:]):
            if 80 <= (e1 - e0).days <= 100 and not has_near(e1):
                q[e1] = (v1 - v0, True, e0 + dt.timedelta(days=1))

    for (s, e), v in facts.items():
        if 350 <= (e - s).days + 1 <= 380 and not has_near(e):
            inside = [(k, val) for k, (val, _, st) in q.items() if s - dt.timedelta(days=7) <= st and k < e - dt.timedelta(days=30)]
            if len(inside) == 3:
                q[e] = (v - sum(val for _, val in inside), True, max(k for k, _ in inside) + dt.timedelta(days=1))
    return q


def lookup_near(d: dict, end: dt.date, tol: int = 7):
    if end in d:
        return d[end]
    for k, v in d.items():
        if abs((k - end).days) <= tol:
            return v
    return None


def fiscal_label(end: dt.date, fy_end_mmdd: str | None) -> str:
    """분기 종료일 + 회계연도 말(MMDD) → 'FY26 Q3'.

    주의: companyfacts의 fy/fp 필드는 '그 숫자가 실린 공시'의 회계연도라서
    비교기간(전년 동기) 값에도 최신 공시 연도가 붙습니다. 그래서 종료일로 직접 계산합니다.
    52/53주 회계연도(예: NVDA 1월 마지막 일요일)를 위해 ±10일 여유를 둡니다.
    """
    if not fy_end_mmdd or len(fy_end_mmdd) != 4:
        fy_end_mmdd = "1231"
    mm, dd = int(fy_end_mmdd[:2]), int(fy_end_mmdd[2:])
    dd = min(dd, 28) if mm == 2 else dd
    cand = dt.date(end.year, mm, dd)
    fy_year = end.year if end <= cand + dt.timedelta(days=10) else end.year + 1
    fy_end = dt.date(fy_year, mm, dd)
    months_before = round((fy_end - end).days / 30.44)
    qn = 4 - round(months_before / 3)
    qn = min(4, max(1, qn))
    return f"FY{str(fy_year)[-2:]} Q{qn}"


IS_ROWS = [
    ("revenue", "매출액 (Revenue)", True),
    ("grossProfit", "매출총이익 (Gross Profit)", False),
    ("grossMargin", "매출총이익률 (Gross Margin %)", False),
    ("opExpense", "영업비용 (Operating Expenses)", False),
    ("opIncome", "영업이익 (Operating Income)", True),
    ("opMargin", "영업이익률 (Operating Margin %)", False),
    ("netIncome", "순이익 (Net Income)", False),
    ("epsDiluted", "희석 주당순이익 (Diluted EPS $)", False),
]
BS_ROWS = [
    ("cash", "기말 현금 및 현금성자산 (Cash & Equivalents)", False),
    ("cashAndSti", "현금 및 단기투자자산", True),
    ("receivables", "매출채권 (Accounts Receivable)", False),
    ("inventory", "재고자산 (Inventories)", False),
    ("totalAssets", "총자산 (Total Assets)", True),
    ("totalLiabilities", "총부채 (Total Liabilities)", False),
    ("totalDebt", "총차입금 (Total Debt)", False),
    ("netDebt", "순차입금 (Net Debt · 음수 = 순현금)", False),
    ("equity", "자기자본 (Stockholders' Equity)", True),
]
CF_ROWS = [
    ("ocf", "영업활동현금흐름 (OCF)", True),
    ("capex", "자본적지출 (CAPEX)", False),
    ("fcf", "잉여현금흐름 (FCF = OCF − CAPEX)", True),
    ("fcfMargin", "FCF 마진율 (%)", False),
    ("buyback", "자사주 매입 (Buybacks)", False),
    ("dividends", "배당금 지급 (Dividends)", False),
]


def build_financials(facts_json: dict, fy_end: str | None, n_quarters: int) -> dict | None:
    us_gaap = facts_json.get("facts", {}).get("us-gaap", {})
    if not us_gaap:
        return None
    raw = {k: collect_facts(us_gaap, *spec) for k, spec in CONCEPTS.items()}
    qd = {k: quarterize(v) for k, v in raw.items() if CONCEPTS[k][2] == "dur"}
    inst = {k: v for k, v in raw.items() if CONCEPTS[k][2] == "inst"}

    anchor = qd.get("revenue") or qd.get("netIncome") or {}
    if not anchor:
        anchor = qd.get("netIncome", {})
    if not anchor:
        return None
    ends = sorted(anchor.keys())[-n_quarters:]

    def dur(key, e):
        v = lookup_near(qd.get(key, {}), e)
        return (v[0], v[1]) if v else (None, False)

    def ins(key, e):
        return lookup_near(inst.get(key, {}), e)

    cols = []
    for e in ends:
        row: dict = {}
        der: dict = {}
        for k in ("revenue", "costOfRevenue", "grossProfit", "opExpense", "opIncome", "netIncome", "epsDiluted",
                  "dilutedShares", "dna", "ocf", "capex", "buyback", "dividends"):
            row[k], der[k] = dur(k, e)
        if row["grossProfit"] is None and row["revenue"] is not None and row["costOfRevenue"] is not None:
            row["grossProfit"] = row["revenue"] - row["costOfRevenue"]
            der["grossProfit"] = der["revenue"] or der["costOfRevenue"]
        if row["grossProfit"] is not None and row["opIncome"] is not None:
            calc = row["grossProfit"] - row["opIncome"]
            # 태그가 없거나, 회사가 OperatingExpenses에 매출원가까지 넣어 공시해 '매출총이익 − 영업이익'과 크게 다르면 계산값 사용
            if row["opExpense"] is None or (row["revenue"] and abs(row["opExpense"] - calc) > abs(row["revenue"]) * 0.05):
                row["opExpense"], der["opExpense"] = calc, True
        rev = row["revenue"]
        row["grossMargin"] = (row["grossProfit"] / rev * 100) if (rev and row["grossProfit"] is not None) else None
        row["opMargin"] = (row["opIncome"] / rev * 100) if (rev and row["opIncome"] is not None) else None
        der["grossMargin"], der["opMargin"] = der["grossProfit"], der["opIncome"]
        if row["ocf"] is not None and row["capex"] is not None:
            row["fcf"] = row["ocf"] - row["capex"]
            der["fcf"] = der["ocf"] or der["capex"]
        else:
            row["fcf"], der["fcf"] = None, False
        row["fcfMargin"] = (row["fcf"] / rev * 100) if (rev and row["fcf"] is not None) else None
        der["fcfMargin"] = der["fcf"]
        # 현금흐름 유출 항목은 음수로 표시
        for k in ("capex", "buyback", "dividends"):
            if row[k] is not None:
                row[k] = -abs(row[k])

        cash, sti = ins("cash", e), ins("stInvest", e)
        row["cash"] = cash
        row["cashAndSti"] = None if cash is None else cash + (sti or 0)
        row["receivables"] = ins("receivables", e)
        row["inventory"] = ins("inventory", e)
        row["totalAssets"] = ins("totalAssets", e)
        row["equity"] = ins("equity", e)
        liab = ins("totalLiabilities", e)
        if liab is None:
            le, eq_all = ins("liabAndEquity", e), ins("equityInclNci", e) or row["equity"]
            if le is not None and eq_all is not None:
                liab = le - eq_all
        row["totalLiabilities"] = liab
        lt = ins("ltDebtTotal", e)
        if lt is None:
            nc, cur = ins("ltDebtNoncurrent", e), ins("ltDebtCurrent", e)
            lt = None if (nc is None and cur is None) else (nc or 0) + (cur or 0)
        stb, cp = ins("stBorrowings", e), ins("commercialPaper", e)
        row["totalDebt"] = None if (lt is None and stb is None and cp is None) else (lt or 0) + (stb or 0) + (cp or 0)
        row["netDebt"] = None if (row["totalDebt"] is None or row["cashAndSti"] is None) else row["totalDebt"] - row["cashAndSti"]
        for k in ("cash", "cashAndSti", "receivables", "inventory", "totalAssets", "equity", "totalLiabilities", "totalDebt", "netDebt"):
            der[k] = False
        cols.append((e, row, der))

    def pack(rows):
        out = []
        for key, label, hl in rows:
            vals = [c[1].get(key) for c in cols]
            if all(v is None for v in vals):
                continue
            out.append({
                "key": key, "item": label, "highlight": hl,
                "isPct": key.endswith("Margin"), "isEps": key == "epsDiluted",
                "vals": [None if v is None else round(v, 4 if key == "epsDiluted" else 2) for v in vals],
                "derived": [bool(c[2].get(key)) for c in cols],
            })
        return out

    # TTM: 연속된 최근 4개 분기 합
    def ttm(key):
        series = qd.get(key, {})
        ks = sorted(series.keys())
        if len(ks) < 4:
            return None
        last4 = ks[-4:]
        if any(not (80 <= (b - a).days <= 100) for a, b in zip(last4, last4[1:])):
            return None
        if (ends[-1] - last4[-1]).days > 7:   # 최신 분기와 일치해야 함
            return None
        return float(sum(series[k][0] for k in last4))

    last = cols[-1][1]
    ttm_vals = {k: ttm(k) for k in ("revenue", "opIncome", "netIncome", "epsDiluted", "ocf", "capex", "dna")}
    if ttm_vals["ocf"] is not None and ttm_vals["capex"] is not None:
        ttm_vals["fcf"] = ttm_vals["ocf"] - abs(ttm_vals["capex"])
    else:
        ttm_vals["fcf"] = None

    # 발행주식수(표지 dei) — 다중 클래스 회사는 비어 있을 수 있음
    shares = None
    dei = facts_json.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if dei:
        latest_end = max(x["end"] for x in dei)
        same = [x for x in dei if x["end"] == latest_end]
        shares = float(max(same, key=lambda x: x.get("filed", ""))["val"])

    return {
        "fyEnd": fy_end,
        "quarters": [{"label": fiscal_label(e, fy_end), "end": e.isoformat()} for e, _, _ in cols],
        "IS": pack(IS_ROWS), "BS": pack(BS_ROWS), "CF": pack(CF_ROWS),
        "ttm": ttm_vals,
        "latest": {"cashAndSti": last.get("cashAndSti"), "totalDebt": last.get("totalDebt"),
                   "equity": last.get("equity"), "dilutedShares": last.get("dilutedShares")},
        "sharesOutstanding": shares,
    }


def recent_filings(sub: dict, cik: str, n: int = 12) -> list:
    r = sub.get("filings", {}).get("recent", {})
    out = []
    for i, form in enumerate(r.get("form", [])):
        if form not in ("10-K", "10-Q", "8-K", "10-K/A", "10-Q/A"):
            continue
        items = (r.get("items") or [""] * (i + 1))[i] or ""
        accn = r["accessionNumber"][i]
        doc = r["primaryDocument"][i]
        out.append({
            "form": form,
            "filed": r["filingDate"][i],
            "period": (r.get("reportDate") or [""] * (i + 1))[i],
            "items": items,
            "isEarnings": form == "8-K" and "2.02" in items,
            "desc": (r.get("primaryDocDescription") or [""] * (i + 1))[i],
            "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accn.replace('-', '')}/{doc}",
        })
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------------------
# 가격 데이터
# ---------------------------------------------------------------------------
def yahoo_symbol(t: str) -> str:
    return t.replace(".", "-").upper()


def last_closed_session() -> dt.date:
    """마지막으로 장이 끝난 미국 거래일(뉴욕 시간 기준). 장중·야간(24시간 거래) 미완성 봉을 버리는 기준."""
    from zoneinfo import ZoneInfo
    ny = dt.datetime.now(ZoneInfo("America/New_York"))
    d = ny.date()
    if ny.weekday() < 5 and (ny.hour, ny.minute) >= (16, 20) and d.isoformat() not in _nyse_hol():
        return d
    d -= dt.timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in _nyse_hol():
        d -= dt.timedelta(days=1)
    return d


def _nyse_hol() -> set:
    """미국 증시 휴장일(flowcal.NYSE_HOL). 2026-12-25 크리스마스를 거래일로 잘못 봐서 주말 내내 '기준일 미달'로 배포가 막힌 일 방지."""
    try:
        from flowcal import NYSE_HOL
        return NYSE_HOL
    except Exception:  # noqa: BLE001
        return set()


def download_prices(symbols: list[str], years: int, equity: bool = True) -> dict[str, pd.DataFrame]:
    """yfinance 일괄 다운로드. Close는 분할만 반영된 실제 종가(TradingView 기본 차트와 동일 기준).

    equity=True(주식·ETF·지수): 아직 끝나지 않은 거래일의 봉은 버린다. 미국 장 마감 뒤 야간(24시간) 거래가 시작되면
    Yahoo가 '다음 날짜' 봉을 만들어서, 그 봉이 섞이면 전일 수익률·상하위 종목 계산이 틀어지기 때문.
    """
    import yfinance as yf
    cutoff = pd.Timestamp(last_closed_session()) if equity else None

    out: dict[str, pd.DataFrame] = {}
    for attempt in range(3):
        todo = [s for s in symbols if s not in out]
        if not todo:
            break
        try:
            df = yf.download(todo, period=f"{years}y", interval="1d", auto_adjust=False,
                             group_by="ticker", threads=True, progress=False, timeout=30)
        except Exception as ex:  # noqa: BLE001
            warn(f"Yahoo 다운로드 오류(시도 {attempt + 1}): {ex}")
            time.sleep(5 * (attempt + 1))
            continue
        for s in todo:
            try:
                sub = df[s] if isinstance(df.columns, pd.MultiIndex) else df
                sub = sub[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
                if len(sub) > 5:
                    sub.index = pd.to_datetime(sub.index).tz_localize(None)
                    if cutoff is not None:
                        sub = sub[sub.index.normalize() <= cutoff]
                    out[s] = sub
            except (KeyError, TypeError):
                pass
        if len(out) < len(symbols):
            time.sleep(3)
    # 마지막 거래일 봉의 종가가 null로 와서 dropna로 하루가 빠지는 경우(2026-12-16 빌드: 섹터 ETF 12개가 12-15 대신 12-14)
    # → 소규모 요청은 여기서 바로 Yahoo 정규장 마감가로 보정. 대규모(유니버스) 요청은 호출한 쪽에서 따로 처리.
    if cutoff is not None:
        st = [s for s, d in out.items() if len(d) and d.index[-1].normalize() < cutoff]
        if st and len(st) <= 60:
            n = fill_missing_close(out, st, cutoff)
            if n:
                print(f"   마지막 거래일 종가(null) 보정 {n}/{len(st)}: {', '.join(st[:8])}{' …' if len(st) > 8 else ''}")
    return out


def fill_missing_close(prices: dict[str, pd.DataFrame], syms: list[str], want: pd.Timestamp) -> int:
    """Yahoo 일봉의 마지막 거래일 Close가 비어(null) 있을 때 보정 — 같은 날 시가·고가·저가·거래량은 있고
    종가만 null인 경우가 있음(2026-12-11 빌드: 1,004종목). 차트 API meta.regularMarketPrice(정규장 마감가, 마감 시각 확인)로 채운다."""
    from concurrent.futures import ThreadPoolExecutor
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    hdr = {"User-Agent": "Mozilla/5.0 (AlphaDesk personal dashboard)"}

    def one(s):
        try:
            r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s}", params={"range": "5d", "interval": "1d"}, headers=hdr, timeout=20)
            j = r.json()["chart"]["result"][0]
            m, q = j["meta"], j["indicators"]["quote"][0]
            px, t = m.get("regularMarketPrice"), m.get("regularMarketTime")
            if px is None or t is None:
                return None
            tt = dt.datetime.fromtimestamp(t, ny)
            if tt.date() != want.date() or (tt.hour, tt.minute) < (16, 0):
                return None
            for i, ts in enumerate(j.get("timestamp") or []):
                if dt.datetime.fromtimestamp(ts, ny).date() == want.date():
                    v = lambda k: q.get(k, [None] * (i + 1))[i]  # noqa: E731
                    return s, {"Open": v("open") or px, "High": v("high") or px, "Low": v("low") or px, "Close": float(px), "Volume": v("volume") or 0}
            return s, {"Open": px, "High": px, "Low": px, "Close": float(px), "Volume": 0}
        except Exception:  # noqa: BLE001
            return None

    n = 0
    with ThreadPoolExecutor(8) as ex:
        for res in ex.map(one, syms):
            if not res:
                continue
            s, row = res
            df = prices.get(s)
            if df is None or not len(df) or df.index[-1].normalize() >= want:
                continue
            add = pd.DataFrame([row], index=[want]).astype({"Close": float})
            prices[s] = pd.concat([df, add[[c for c in df.columns if c in add.columns]]])
            n += 1
    return n


def patch_price_holes(prices: dict[str, pd.DataFrame], path: Path, keep: int = 40) -> int:
    """Yahoo가 가끔 중간 거래일 종가를 null로 줘서(dropna로) 그 날이 통째로 빠지는 문제 보정.
    2026-12-23 빌드: 전 종목의 12-22 봉이 빠짐(그때 Yahoo 12-22 종가가 일시적으로 null) → 1D·누적 수익률이 이틀치로 계산됨.
    지난 빌드의 최근 {keep}거래일 봉을 저장해 두고, 이번 데이터 범위 안에서 빠진 날짜만 지난 값으로 되살린다(새 값이 있으면 새 값 우선)."""
    old = {}
    try:
        old = json.loads(path.read_text()) if path.exists() else {}
    except Exception:  # noqa: BLE001
        old = {}
    n = 0
    for s, df in prices.items():
        rows = old.get(s)
        if df is None or not len(df) or not rows:
            continue
        have = set(df.index.normalize())
        lo, hi = df.index[-1].normalize() - pd.Timedelta(days=70), df.index[-1].normalize()
        add = {pd.Timestamp(d): v for d, v in rows.items() if lo <= pd.Timestamp(d) < hi and pd.Timestamp(d) not in have and v[3] is not None}
        if add:
            a = pd.DataFrame([dict(zip(["Open", "High", "Low", "Close", "Volume"], v)) for v in add.values()], index=list(add))
            prices[s] = pd.concat([df, a[[c for c in df.columns if c in a.columns]]]).sort_index()
            n += 1
    tail = {}
    for s, df in prices.items():
        if df is None or not len(df):
            continue
        t = df.tail(keep)
        tail[s] = {d.strftime("%Y-%m-%d"): [None if pd.isna(r.get(k)) else round(float(r.get(k)), 4) for k in ("Open", "High", "Low", "Close", "Volume")] for d, r in t.iterrows()}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(tail, separators=(",", ":")))
    except Exception:  # noqa: BLE001
        pass
    return n


def intraday_paths(tick2y: dict[str, str], prices: dict[str, pd.DataFrame], step: int = 15) -> dict | None:
    """마지막으로 끝난 거래일의 장중 흐름(정규장 09:30~16:00 ET, 15분봉) — 전일 종가 대비 누적 수익률(%).
    02 스크리너 '테마별 요약'의 전일 장중 미니 차트용. 점 27개 = 시가 + 15분봉 종가 26개."""
    import yfinance as yf
    sess = last_closed_session()
    nslot = int(390 / step)
    out, ys = {}, list(dict.fromkeys(tick2y.values()))
    bars = {}
    for i in range(0, len(ys), 200):
        chunk = ys[i:i + 200]
        for attempt in range(2):
            try:
                df = yf.download(chunk, period="5d", interval=f"{step}m", prepost=False, auto_adjust=False,
                                 group_by="ticker", threads=True, progress=False, timeout=30)
                break
            except Exception as ex:  # noqa: BLE001
                df = None
                warn(f"장중 15분봉 오류(시도 {attempt + 1}): {str(ex)[:80]}")
                time.sleep(4)
        if df is None or not len(df):
            continue
        for y in chunk:
            try:
                sub = df[y] if isinstance(df.columns, pd.MultiIndex) else df
                sub = sub[["Open", "Close"]].dropna(subset=["Close"])
                idx = pd.to_datetime(sub.index)
                idx = idx.tz_convert("America/New_York") if idx.tz is not None else idx.tz_localize("UTC").tz_convert("America/New_York")
                sub.index = idx
                sub = sub[sub.index.date == sess]
                if len(sub):
                    bars[y] = sub
            except (KeyError, TypeError, AttributeError):
                pass
    for t, y in tick2y.items():
        b, d = bars.get(y), prices.get(y)
        if b is None or d is None or not len(d):
            continue
        prev = d[d.index.normalize() < pd.Timestamp(sess)]["Close"]
        if not len(prev):
            continue
        pc = float(prev.iloc[-1])
        if not pc:
            continue
        path = [None] * (nslot + 1)
        first = b.iloc[0]
        path[0] = round((float(first["Open"]) / pc - 1) * 100, 2)
        for ts, row in b.iterrows():
            k = int(((ts.hour * 60 + ts.minute) - 570) // step)   # 09:30 = 570분
            if 0 <= k < nslot:
                path[k + 1] = round((float(row["Close"]) / pc - 1) * 100, 2)
        for k in range(1, nslot + 1):   # 빈 봉은 직전 값으로
            if path[k] is None:
                path[k] = path[k - 1]
        if sum(v is not None for v in path) >= nslot // 2:
            out[t] = path
    if not out:
        warn("장중 흐름: 받은 15분봉 없음")
        return None
    print(f"   장중 흐름 {len(out)}/{len(tick2y)}종목 ({sess})")
    return {"date": sess.isoformat(), "step": step, "start": "09:30", "tz": "America/New_York", "paths": out}


def fmp_prices(symbol: str, years: int, key: str) -> pd.DataFrame | None:
    """백업: Financial Modeling Prep EOD (FMP_API_KEY 필요, 무료 250회/일)."""
    start = (dt.date.today() - dt.timedelta(days=365 * years)).isoformat()
    try:
        r = requests.get("https://financialmodelingprep.com/stable/historical-price-eod/full",
                         params={"symbol": symbol, "from": start, "apikey": key}, timeout=30)
        rows = r.json()
        if isinstance(rows, dict):
            rows = rows.get("historical", [])
        if not rows:
            return None
        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date").sort_index()
        df = df.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"})
        return df[["Open", "High", "Low", "Close", "Volume"]]
    except Exception as ex:  # noqa: BLE001
        warn(f"FMP {symbol} 실패: {ex}")
        return None


def price_on_or_before(close: pd.Series, when: pd.Timestamp):
    s = close.loc[:when]
    return None if s.empty else float(s.iloc[-1])


PERIODS = {
    "r1W": pd.DateOffset(weeks=1), "r1M": pd.DateOffset(months=1), "r3M": pd.DateOffset(months=3),
    "r6M": pd.DateOffset(months=6), "r1Y": pd.DateOffset(years=1), "r3Y": pd.DateOffset(years=3),
}


def period_start(last: pd.Timestamp, key: str) -> pd.Timestamp:
    if key == "rYTD":
        return pd.Timestamp(last.year - 1, 12, 31)
    return last - PERIODS[key]


def returns_block(close: pd.Series) -> dict:
    last_d = close.index[-1]
    last = float(close.iloc[-1])
    out = {"r1D": (last / float(close.iloc[-2]) - 1) * 100 if len(close) > 1 else None}
    first_d = close.index[0]
    for k in list(PERIODS) + ["rYTD"]:
        st = period_start(last_d, k)
        if st < first_d - pd.Timedelta(days=5):   # 상장 전 구간은 계산 안 함
            out[k] = None
            continue
        p0 = price_on_or_before(close, st)
        out[k] = None if not p0 else (last / p0 - 1) * 100
    return {k: (None if v is None else round(v, 2)) for k, v in out.items()}


def vol_block(close: pd.Series) -> dict:
    lr = np.log(close).diff().dropna()
    out = {}
    for k in list(PERIODS) + ["rYTD"]:
        st = period_start(close.index[-1], k)
        seg = lr.loc[st:]
        out[k] = round(float(seg.std() * math.sqrt(252) * 100), 1) if len(seg) >= 15 else None
    out.pop("r1W", None)
    return out


def beta_vs(close: pd.Series, bench: pd.Series, years: int = 1):
    st = close.index[-1] - pd.DateOffset(years=years)
    a = close.pct_change().loc[st:]
    b = bench.pct_change().loc[st:]
    j = pd.concat([a, b], axis=1, join="inner").dropna()
    if len(j) < 120:
        return None
    var = j.iloc[:, 1].var()
    return round(float(j.iloc[:, 0].cov(j.iloc[:, 1]) / var), 2) if var else None


def history_pack(df: pd.DataFrame) -> dict:
    r = lambda s: [None if pd.isna(x) else round(float(x), 4) for x in s]  # noqa: E731
    return {
        "d": [d.strftime("%Y-%m-%d") for d in df.index],
        "o": r(df["Open"]), "h": r(df["High"]), "l": r(df["Low"]), "c": r(df["Close"]),
        "v": [None if pd.isna(x) else int(x) for x in df["Volume"]],
    }


# ---------------------------------------------------------------------------
# Yahoo 부가정보 (시가총액, Fwd P/E, 회사 설명 등)
# ---------------------------------------------------------------------------
EXCH_TV = {"NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ", "NASDAQ": "NASDAQ",
           "NYQ": "NYSE", "NYSE": "NYSE", "ASE": "AMEX", "PCX": "AMEX", "BTS": "BATS"}

YAHOO_TO_GICS = {
    "Technology": "Information Technology", "Communication Services": "Communication Services",
    "Consumer Cyclical": "Consumer Discretionary", "Consumer Defensive": "Consumer Staples",
    "Healthcare": "Health Care", "Financial Services": "Financials", "Industrials": "Industrials",
    "Energy": "Energy", "Utilities": "Utilities", "Basic Materials": "Materials", "Real Estate": "Real Estate",
}


def yahoo_info(sym: str) -> dict:
    import yfinance as yf

    for attempt in range(2):
        try:
            info = yf.Ticker(sym).get_info() or {}
            return info
        except Exception as ex:  # noqa: BLE001
            if attempt == 1:
                warn(f"Yahoo info {sym} 실패: {ex}")
            time.sleep(2)
    return {}


# ---------------------------------------------------------------------------
# iShares ETF 보유종목 (Russell 1000 = IWB, Russell 2000 = IWM)
# ---------------------------------------------------------------------------
ISHARES = {
    "IWB": "https://www.ishares.com/us/products/239707/ishares-russell-1000-etf/1467271812596.ajax?fileType=csv&fileName=IWB_holdings&dataType=fund",
    "IWM": "https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/1467271812596.ajax?fileType=csv&fileName=IWM_holdings&dataType=fund",
}


def ishares_holdings(fund: str) -> list[dict]:
    """iShares 보유종목 CSV → [{ticker, name, sector, weight}] (주식만). 실패 시 지난 성공본 캐시 사용."""
    cache = CACHE / f"holdings_{fund}.json"
    try:
        r = requests.get(ISHARES[fund], timeout=60, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        lines = r.content.decode("utf-8-sig", errors="replace").splitlines()
        hdr = next(i for i, l in enumerate(lines) if l.startswith("Ticker,"))
        h = pd.read_csv(io.StringIO("\n".join(lines[hdr:])), on_bad_lines="skip")
        if "Asset Class" in h.columns:
            h = h[h["Asset Class"] == "Equity"]
        h = h[h["Ticker"].astype(str).str.match(r"^[A-Z][A-Z0-9.\-]{0,6}$")]
        wcol = next((c for c in h.columns if c.startswith("Weight")), None)
        rows = [{"ticker": str(t).strip(), "name": str(n).strip().title(),
                 "sector": str(s).strip() if "Sector" in h.columns else "",
                 "weight": float(str(w).replace(",", "")) if wcol and str(w) not in ("nan", "-") else None}
                for t, n, s, w in zip(h["Ticker"], h["Name"], h["Sector"] if "Sector" in h.columns else [""] * len(h),
                                      h[wcol] if wcol else [None] * len(h))]
        if len(rows) < 100:
            raise ValueError(f"보유종목 수 이상({len(rows)})")
        CACHE.mkdir(exist_ok=True)
        cache.write_text(json.dumps(rows))
        return rows
    except Exception as ex:  # noqa: BLE001
        if cache.exists():
            warn(f"{fund} 보유종목 CSV 실패 → 지난 성공본 사용: {ex}")
            return json.loads(cache.read_text())
        warn(f"{fund} 보유종목 CSV 실패: {ex}")
        return []


def map_ticker(t: str, sec_map: dict) -> str:
    """iShares 표기(BRKB, BFB) → SEC/Yahoo 표기(BRK-B, BF-B)."""
    t = t.upper().replace(".", "-").replace(" ", "")
    if t in sec_map:
        return t
    if len(t) >= 3 and t[-1] in "ABCK" and f"{t[:-1]}-{t[-1]}" in sec_map:
        return f"{t[:-1]}-{t[-1]}"
    return t


def r2000_movers(n: int = 10) -> dict | None:
    import yfinance as yf

    hold = ishares_holdings("IWM")
    if not hold:
        return None
    meta = {yahoo_symbol(h["ticker"]): h for h in hold}
    syms = list(meta)
    rows = []
    for i in range(0, len(syms), 250):
        chunk = syms[i:i + 250]
        try:
            df = yf.download(chunk, period="7d", interval="1d", auto_adjust=False,
                             group_by="ticker", threads=True, progress=False, timeout=30)
        except Exception as ex:  # noqa: BLE001
            warn(f"R2000 시세 묶음 실패: {ex}")
            continue
        for s in chunk:
            try:
                sub = df[s][["Close", "Volume"]].dropna()
                if len(sub) < 2:
                    continue
                c0, c1 = float(sub["Close"].iloc[-2]), float(sub["Close"].iloc[-1])
                rows.append({"ticker": s, "date": sub.index[-1].strftime("%Y-%m-%d"), "price": round(c1, 2),
                             "r1D": round((c1 / c0 - 1) * 100, 2), "volume": int(sub["Volume"].iloc[-1]),
                             "name": meta[s]["name"], "sector": meta[s]["sector"]})
            except (KeyError, IndexError, ZeroDivisionError, ValueError):
                continue
        time.sleep(1.5)
    if not rows:
        return None
    latest = max(r["date"] for r in rows)
    rows = [r for r in rows if r["date"] == latest and r["price"] >= 1]
    rows.sort(key=lambda r: r["r1D"], reverse=True)
    return {"asOf": latest, "universeCount": len(rows), "gainers": rows[:n], "losers": rows[-n:][::-1],
            "source": "iShares IWM 보유종목 + Yahoo Finance 종가"}


# ---------------------------------------------------------------------------
# Yahoo 스크리너 기반 유니버스 (iShares CSV가 막힐 때의 기본 경로)
# ---------------------------------------------------------------------------
US_EXCH = ["NMS", "NGM", "NCM", "NYQ", "ASE"]
US_STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR".split())


def yahoo_screen(query, sort_field: str, asc: bool, total: int) -> list[dict]:
    import yfinance as yf

    out = []
    for off in range(0, total, 250):
        for attempt in range(3):
            try:
                r = yf.screen(query, offset=off, size=min(250, total - off), sortField=sort_field, sortAsc=asc)
                break
            except Exception as ex:  # noqa: BLE001
                if attempt == 2:
                    warn(f"Yahoo 스크리너 실패: {ex}")
                    return out
                time.sleep(5)
        qs = r.get("quotes", [])
        out += qs
        if len(qs) < 250:
            break
        time.sleep(1)
    return out


def universe_candidates(n_candidates: int = 1600) -> list[dict]:
    """미국 거래소 상장 보통주 시가총액 상위 후보. 실패 시 지난 성공본 캐시."""
    from yfinance import EquityQuery as EQ

    cache = CACHE / "universe_candidates.json"
    q = EQ("and", [EQ("eq", ["region", "us"]), EQ("is-in", ["exchange", *US_EXCH]), EQ("gte", ["intradaymarketcap", 5e8])])
    qs = yahoo_screen(q, "intradaymarketcap", False, n_candidates)
    rows = [{"ticker": x["symbol"].upper(), "name": x.get("longName") or x.get("shortName") or x["symbol"],
             "marketCap": x.get("marketCap"), "sector": YAHOO_TO_GICS.get(x.get("sector") or "", "")}
            for x in qs if x.get("quoteType", "EQUITY") == "EQUITY" and x.get("symbol")]
    if len(rows) >= 500:
        CACHE.mkdir(exist_ok=True)
        cache.write_text(json.dumps(rows))
        return rows
    if cache.exists():
        warn("Yahoo 스크리너 결과 부족 → 지난 성공본 유니버스 사용")
        return json.loads(cache.read_text())
    return rows


def is_us_company(sub: dict) -> bool:
    biz = ((sub.get("addresses") or {}).get("business") or {}).get("stateOrCountry") or ""
    forms = set((sub.get("filings") or {}).get("recent", {}).get("form", [])[:300])
    if forms & {"20-F", "40-F", "6-K"} and not forms & {"10-K", "10-Q"}:
        return False
    return biz in US_STATES


def sic_sector(sic: str | None, desc: str | None) -> str:
    try:
        c = int(sic or 0)
    except ValueError:
        c = 0
    d = (desc or "").lower()
    if c in (2833, 2834, 2835, 2836) or 3841 <= c <= 3851 or 8000 <= c <= 8099 or c == 6324:
        return "Health Care"
    if c in (3570, 3571, 3572, 3575, 3576, 3577, 3578, 3579, 3661, 3663, 3669, 3670, 3672, 3674, 3677, 3678, 3679, 3825, 3826, 7370, 7371, 7372, 7373, 7374, 7379):
        return "Information Technology"
    if c in (4812, 4813, 4822, 4841, 4899, 7812, 7819, 2711, 2721, 7370) or "broadcast" in d:
        return "Communication Services"
    if 1300 <= c <= 1399 or c in (2911, 4610, 4922, 4923, 5171, 5172, 2990):
        return "Energy"
    if 4900 <= c <= 4991:
        return "Utilities"
    if c == 6798 or 6500 <= c <= 6553:
        return "Real Estate"
    if 6000 <= c <= 6799:
        return "Financials"
    if c in (2000, 2011, 2013, 2015, 2020, 2024, 2030, 2033, 2040, 2050, 2060, 2070, 2080, 2082, 2086, 2090, 2092, 2100, 2111, 2840, 2842, 2844, 5140, 5141, 5411, 5412, 5331, 5399, 5912):
        return "Consumer Staples"
    if 1000 <= c <= 1499 or 2600 <= c <= 2699 or 2800 <= c <= 2829 or 2851 <= c <= 2899 or 3200 <= c <= 3399:
        return "Materials"
    if 5000 <= c <= 5999 or 7000 <= c <= 7299 or c in (3711, 3713, 3714, 3716, 3751, 2300, 2320, 2330, 3021, 3942, 3944, 3949, 2510, 2520, 3630, 3651, 7900, 7990, 8200):
        return "Consumer Discretionary"
    if 3400 <= c <= 3999 or 1500 <= c <= 1799 or 4000 <= c <= 4799 or 7300 <= c <= 7389 or 8700 <= c <= 8748:
        return "Industrials"
    return "기타"


def small_cap_movers(n: int = 10) -> dict | None:
    """미국 소형주(시총 3억~100억 달러) 전일 등락 상·하위 — Russell 2000 근사."""
    from yfinance import EquityQuery as EQ

    q = EQ("and", [EQ("eq", ["region", "us"]), EQ("is-in", ["exchange", *US_EXCH]),
                   EQ("btwn", ["intradaymarketcap", 3e8, 1e10]), EQ("gte", ["intradayprice", 2]),
                   EQ("gte", ["avgdailyvol3m", 200000])])
    conv = lambda x: {"ticker": x["symbol"], "name": x.get("shortName") or x.get("longName") or x["symbol"],  # noqa: E731
                      "price": x.get("regularMarketPrice"), "r1D": round(x.get("regularMarketChangePercent") or 0, 2),
                      "volume": x.get("regularMarketVolume"), "sector": x.get("sector") or ""}
    up = [conv(x) for x in yahoo_screen(q, "percentchange", False, n)]
    dn = [conv(x) for x in yahoo_screen(q, "percentchange", True, n)]
    if not up and not dn:
        return None
    return {"asOf": dt.date.today().isoformat(), "universeCount": None, "gainers": up, "losers": dn,
            "source": "Yahoo 스크리너: 미국 상장 시총 3억~100억 달러·주가 2달러↑·일평균 거래량 20만주↑ (Russell 2000 근사)"}


# ---------------------------------------------------------------------------
# SEC 대량 데이터: companyfacts.zip (하루 1회 일괄) → 실패 시 종목별 API
# ---------------------------------------------------------------------------
BULK_FACTS = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"


def open_bulk_facts(sec: "SecClient"):
    import zipfile

    p = CACHE / "companyfacts.zip"
    try:
        if not p.exists() or time.time() - p.stat().st_mtime > 20 * 3600:
            print("   SEC companyfacts.zip 다운로드 (약 1~2GB, 수 분)")
            CACHE.mkdir(exist_ok=True)
            tmp = p.with_suffix(".part")
            with sec.s.get(BULK_FACTS, stream=True, timeout=600) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            tmp.replace(p)
        return zipfile.ZipFile(p)
    except Exception as ex:  # noqa: BLE001
        warn(f"SEC 대량 파일 실패 → 종목별 조회로 전환: {ex}")
        return None


def company_facts(sec: "SecClient", z, cik: str) -> dict | None:
    if z is not None:
        try:
            return json.loads(z.read(f"CIK{cik}.json"))
        except KeyError:
            return None
        except Exception:  # noqa: BLE001
            pass
    return sec.get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", None)


# ---------------------------------------------------------------------------
# Yahoo 부가정보 캐시 (Fwd P/E·설명·시총) — 하루 호출 수 제한
# ---------------------------------------------------------------------------
def cached_yahoo_info(sym: str, budget: list, max_age_days: float = 7) -> dict:
    d = CACHE / "yinfo"
    p = d / f"{sym}.json"
    if p.exists():
        old = json.loads(p.read_text())
        if time.time() - old.get("_ts", 0) < max_age_days * 86400 or budget[0] <= 0:
            return old
    if budget[0] <= 0:
        return {}
    budget[0] -= 1
    info = yahoo_info(sym)
    time.sleep(0.35)
    keep = {k: info.get(k) for k in ("longName", "exchange", "marketCap", "forwardPE", "longBusinessSummary",
                                       "industry", "sector", "website", "firstTradeDateMilliseconds", "firstTradeDateEpochUtc")}
    if any(v is not None for v in keep.values()):
        keep["_ts"] = time.time()
        d.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(keep))
        return keep
    budget[1] += 1
    return json.loads(p.read_text()) if p.exists() else {}


def download_prices_chunked(symbols: list[str], years: int, chunk: int = 150) -> dict:
    out = {}
    for i in range(0, len(symbols), chunk):
        part = symbols[i:i + chunk]
        got = download_prices(part, years)
        out.update(got)
        print(f"   가격 {min(i + chunk, len(symbols))}/{len(symbols)} (성공 {len(out)})")
        time.sleep(2)
    return out


# ---------------------------------------------------------------------------
# Finnhub 뉴스 (선택)
# ---------------------------------------------------------------------------
def finnhub_get(path: str, key: str, **params):
    try:
        r = requests.get(f"https://finnhub.io/api/v1/{path}", params={**params, "token": key}, timeout=20)
        if r.status_code == 429:
            time.sleep(2)
            r = requests.get(f"https://finnhub.io/api/v1/{path}", params={**params, "token": key}, timeout=20)
        return r.json() if r.ok else None
    except Exception:  # noqa: BLE001
        return None


def earnings_calendar(key: str, back: int = 28, ahead: int = 100) -> dict | None:
    """Finnhub 실적 캘린더(무료) — 1주씩 나눠 받아 중복 제거. 07 Earnings Calendar 화면에서 07 기업만 골라 씀."""
    today = dt.date.today()
    st, en = today - dt.timedelta(days=back), today + dt.timedelta(days=ahead)
    rows, d, fails = {}, st, 0
    while d <= en:
        e = min(d + dt.timedelta(days=6), en)
        j = finnhub_get("calendar/earnings", key, **{"from": d.isoformat(), "to": e.isoformat()})
        if j is None:
            fails += 1
        for r in (j or {}).get("earningsCalendar") or []:
            sym = str(r.get("symbol") or "").upper()
            if not sym or not re.fullmatch(r"[A-Z][A-Z0-9\-]{0,6}(\.[A-Z])?", sym):   # 해외 거래소(예: 7203.T) 제외
                continue
            num = lambda v: None if v is None else round(float(v), 4)
            rows[(sym, r.get("date"))] = {"s": sym, "d": r.get("date"), "h": (r.get("hour") or "").lower(), "y": r.get("year"), "q": r.get("quarter"),
                                         "eE": num(r.get("epsEstimate")), "eA": num(r.get("epsActual")),
                                         "rE": num(r.get("revenueEstimate")), "rA": num(r.get("revenueActual"))}
        d = e + dt.timedelta(days=1)
        time.sleep(0.3)
    if not rows:
        warn(f"실적 캘린더: Finnhub에서 받은 일정 없음 (실패 {fails}회)")
        return None
    print(f"   실적 일정 {len(rows)}건 ({st} ~ {en})" + (f" · 실패 {fails}주" if fails else ""))
    return {"generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "from": st.isoformat(), "to": en.isoformat(),
            "source": "Finnhub earnings calendar", "rows": sorted(rows.values(), key=lambda x: (x["d"] or "", x["s"]))}


def news_item(n: dict) -> dict:
    return {"headline": n.get("headline"), "source": n.get("source"), "url": n.get("url"),
            "summary": (n.get("summary") or "")[:300],
            "time": dt.datetime.fromtimestamp(n.get("datetime", 0), dt.timezone.utc).isoformat()}


def company_news(sym: str, key: str, days: int = 4, n: int = 5) -> list:
    to = dt.date.today()
    rows = finnhub_get("company-news", key, symbol=sym, **{"from": (to - dt.timedelta(days=days)).isoformat(), "to": to.isoformat()})
    time.sleep(1.05)   # 무료 60회/분
    if not isinstance(rows, list):
        return []
    rows.sort(key=lambda x: x.get("datetime", 0), reverse=True)
    return [news_item(x) for x in rows[:n]]


# ---------------------------------------------------------------------------
# S&P 500 구성종목 전일 등락 상·하위
# ---------------------------------------------------------------------------
SP500_WIKI = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"


def sp500_constituents() -> list[dict]:
    """Wikipedia 'List of S&P 500 companies' 표 → [{ticker, name, sector}] (7일 캐시)."""
    p = CACHE / "sp500.json"
    if p.exists() and time.time() - p.stat().st_mtime < 7 * 86400:
        cached = json.loads(p.read_text())
        if cached and "sub" in cached[0]:
            return cached
    try:
        r = requests.get(SP500_WIKI, timeout=30, headers={"User-Agent": "AlphaDesk/1.0 (personal dashboard)"})
        r.raise_for_status()
        tb = pd.read_html(io.StringIO(r.text), attrs={"id": "constituents"})[0]
        rows = [{"ticker": str(x["Symbol"]).strip().upper(), "name": str(x["Security"]).strip(),
                 "sector": str(x.get("GICS Sector") or "").strip(),
                 "sub": str(x.get("GICS Sub-Industry") or "").strip()} for _, x in tb.iterrows()]
        if len(rows) >= 480:
            CACHE.mkdir(exist_ok=True)
            p.write_text(json.dumps(rows))
            return rows
        warn(f"S&P 500 목록 행 수 이상({len(rows)})")
    except Exception as ex:  # noqa: BLE001
        warn(f"S&P 500 구성종목(Wikipedia) 조회 실패: {ex}")
    return json.loads(p.read_text()) if p.exists() else []


NDX_WIKI = "https://en.wikipedia.org/wiki/Nasdaq-100"


_NDX_MEMO: list | None = None
NDX_NAME_HINT: dict = {}   # 유니버스 티커→회사명(N-PORT 회사명 매칭용)
SEC_MAIN = None   # 메인에서 접속에 성공한 SEC 클라이언트(Nasdaq-100 구성종목 조회에 재사용)
_NAME_STOP = {"inc", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "n", "v", "nv", "sa", "se", "ag", "holdings", "holding",
              "group", "the", "class", "a", "b", "c", "common", "stock", "ordinary", "shares", "adr", "sponsored", "incorporated",
              "international", "intl", "technologies", "technology", "uk", "de", "md", "new"}


def _norm_name(x: str) -> str:
    x = re.sub(r"\(.*?\)", "", str(x).lower().replace("&", " and "))
    x = re.sub(r"\s*/\s*[a-z]{2,3}\s*/?\s*$", "", x.strip())
    return " ".join(w for w in re.sub(r"[^a-z0-9 ]", " ", x).split() if w not in _NAME_STOP)


def ndx100_from_sec_nport(stock_names: dict | None = None) -> tuple[list[str], str] | None:
    """Nasdaq-100 추종 ETF Invesco QQQM의 SEC N-PORT(보유종목 공시)에서 구성종목 추출.
    N-PORT에는 티커가 없어 회사명 → 티커로 맞춤: ① 유니버스 종목명 ② SEC company_tickers.json 회사명.
    분기 말 기준·공개 약 60일 지연(구성종목은 매년 12월 정기 변경 외에는 거의 안 바뀜)."""
    sec = SEC_MAIN
    if sec is None:
        return None
    mf = sec.get_json("https://www.sec.gov/files/company_tickers_mf.json", "etf/company_tickers_mf.json", 24 * 7)
    f = mf["fields"]
    q = next((dict(zip(f, r)) for r in mf["data"] if dict(zip(f, r)).get("symbol") == "QQQM"), None)
    if not q:
        return None
    cik, sid = int(q["cik"]), q["seriesId"]
    sub = sec.get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", f"sub/{cik}.json", 20)
    rc = sub["filings"]["recent"]
    idx = [i for i, fm in enumerate(rc["form"]) if fm in ("NPORT-P", "NPORT-P/A")]
    seen_p = CACHE / "ndx_nport_seen.json"
    seen = json.loads(seen_p.read_text()) if seen_p.exists() else {}   # accession → 시리즈 ID (다른 펀드 공시는 다시 안 받음)
    doc, rep_date = None, None
    for i in idx[:60]:
        acc = rc["accessionNumber"][i].replace("-", "")
        if seen.get(acc) not in (None, sid):
            continue
        time.sleep(0.12)
        r = sec.s.get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/primary_doc.xml", timeout=120)
        if r.status_code != 200:
            continue
        m = re.search(r"<seriesId>(S\d+)</seriesId>", r.text[:30000])
        seen[acc] = m.group(1) if m else (sid if sid in r.text[:30000] else "?")
        if seen[acc] == sid:
            doc, rep_date = r.text, rc["reportDate"][i]
            break
    CACHE.mkdir(exist_ok=True)
    seen_p.write_text(json.dumps(seen))
    if not doc:
        return None
    names = []
    for blk in re.findall(r"<invstOrSec>(.*?)</invstOrSec>", doc, re.S):
        if (re.search(r"<assetCat>(.*?)</assetCat>", blk) or [None, ""])[1] != "EC":
            continue
        nm = (re.search(r"<name>(.*?)</name>", blk, re.S) or [None, ""])[1]
        tt = (re.search(r"<title>(.*?)</title>", blk, re.S) or [None, ""])[1]
        names.append((nm, tt))
    # 회사명 → 티커 사전
    lut: dict[str, list[str]] = {}
    for t, nm in (stock_names or {}).items():
        lut.setdefault(_norm_name(nm), []).append(t)
    try:
        for v in sec.get_json("https://www.sec.gov/files/company_tickers.json", "company_tickers.json", 24).values():
            lut.setdefault(_norm_name(v["title"]), []).append(str(v["ticker"]).upper())
    except Exception:  # noqa: BLE001
        pass
    out, miss = [], []
    for nm, tt in names:
        c = lut.get(_norm_name(nm)) or []
        c = list(dict.fromkeys(c))
        if not c:
            miss.append(nm)
            continue
        if len(c) > 1 and re.search(r"class\s*c|non-?voting", tt or "", re.I):   # 예: Alphabet Class C → GOOG
            pick = next((x for x in c if x == "GOOG"), c[-1])
        elif len(c) > 1 and re.search(r"class\s*a", tt or "", re.I):
            pick = next((x for x in c if x == "GOOGL"), c[0])
        else:
            pick = c[0]
        if pick in out and len(c) > 1:
            pick = next((x for x in c if x not in out), pick)
        out.append(pick)
    if miss:
        print(f"    N-PORT 회사명 매칭 실패 {len(miss)}개: {', '.join(miss[:8])}")
    return sorted(set(out)), f"SEC N-PORT QQQM {rep_date} 기준"


def ndx100_constituents() -> list[str]:
    global _NDX_MEMO
    if _NDX_MEMO is not None:   # 한 번의 빌드 안에서는 한 번만 조회(실패 시 같은 대기를 반복하지 않음)
        return _NDX_MEMO
    _NDX_MEMO = _ndx100_fetch(NDX_NAME_HINT)
    return _NDX_MEMO


def _ndx100_fetch(stock_names: dict | None = None) -> list[str]:
    """Nasdaq-100 구성종목 티커 (7일 캐시).
    순서: ① Invesco QQQ 보유종목 CSV(운용사 공식 다운로드) ② Nasdaq 공식 목록 API ③ Wikipedia 표.
    (2026-12 현재 Wikipedia 'Nasdaq-100' 문서에 구성종목 표가 없어 ①·②를 먼저 씀)"""
    p = CACHE / "ndx100.json"
    if p.exists() and time.time() - p.stat().st_mtime < 7 * 86400:
        return json.loads(p.read_text())
    seen = []

    def ok(rows, src):
        rows = sorted({re.sub(r"[^A-Z.\-]", "", str(x).strip().upper()) for x in rows} - {""})
        if 95 <= len(rows) <= 110:
            CACHE.mkdir(exist_ok=True)
            p.write_text(json.dumps(rows))
            print(f"    Nasdaq-100 구성종목 {len(rows)}개 ({src})")
            return rows
        seen.append(f"{src} {len(rows)}개")
        return None

    try:   # ⓪ SEC N-PORT (QQQM 보유종목 공시) — 공식·안정적
        res = ndx100_from_sec_nport(stock_names)
        if res:
            got = ok(res[0], res[1])
            if got:
                return got
        else:
            seen.append("SEC N-PORT 없음")
    except Exception as ex:  # noqa: BLE001
        seen.append(f"SEC N-PORT 오류 {str(ex)[:80]}")
    ua = {"User-Agent": "Mozilla/5.0 (AlphaDesk personal dashboard)", "Accept": "*/*"}
    try:   # ① Invesco QQQ 보유종목
        r = requests.get("https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0",
                         params={"audienceType": "Investor", "action": "download", "ticker": "QQQ"}, headers=ua, timeout=40)
        if r.status_code == 200 and "," in r.text[:500]:
            tb = pd.read_csv(io.StringIO(r.text))
            col = next((c for c in tb.columns if str(c).strip().lower() in ("holding ticker", "ticker", "symbol")), None)
            if col is not None:
                cls = next((c for c in tb.columns if "class" in str(c).lower() or "asset" in str(c).lower()), None)
                if cls is not None:
                    tb = tb[~tb[cls].astype(str).str.contains("cash|money|future", case=False, na=False)]
                got = ok(tb[col].dropna().tolist(), "Invesco QQQ")
                if got:
                    return got
            else:
                seen.append(f"Invesco 열 {list(map(str, tb.columns))[:6]}")
        else:
            seen.append(f"Invesco HTTP {r.status_code}")
    except Exception as ex:  # noqa: BLE001
        seen.append(f"Invesco 오류 {str(ex)[:80]}")
    for att in range(2):   # ② Nasdaq 공식 목록 — 응답이 느린 날이 있어 최대 2번
        try:
            r = requests.get("https://api.nasdaq.com/api/quote/list-type/nasdaq100", headers={**ua, "Accept": "application/json"}, timeout=45)
            if r.status_code == 200:
                rows = [x.get("symbol") for x in (((r.json() or {}).get("data") or {}).get("data") or {}).get("rows") or []]
                got = ok(rows, "Nasdaq API")
                if got:
                    return got
                break
            seen.append(f"Nasdaq API HTTP {r.status_code}")
        except Exception as ex:  # noqa: BLE001
            seen.append(f"Nasdaq API 오류({att + 1}) {str(ex)[:60]}")
        time.sleep(5 * (att + 1))
    try:   # ③ Wikipedia
        r = requests.get(NDX_WIKI, timeout=30, headers={"User-Agent": "AlphaDesk/1.0 (personal dashboard)"})
        for tb in pd.read_html(io.StringIO(r.text)) if r.status_code == 200 else []:
            if isinstance(tb.columns, pd.MultiIndex):
                tb.columns = [" ".join(str(x) for x in c if "Unnamed" not in str(x)) for c in tb.columns]
            col = next((c for c in tb.columns if re.sub(r"\[.*?\]", "", str(c)).strip().lower() in ("ticker", "symbol", "ticker symbol")), None)
            if col is not None and 90 <= len(tb) <= 115:
                got = ok(tb[col].tolist(), "Wikipedia")
                if got:
                    return got
        seen.append(f"Wikipedia 표 없음(HTTP {r.status_code})")
    except Exception as ex:  # noqa: BLE001
        seen.append(f"Wikipedia 오류 {str(ex)[:80]}")
    if p.exists():   # 모든 출처 실패 → 마지막으로 성공한 목록 사용(연 1회 12월 정기 변경 외에는 거의 안 바뀜)
        warn("Nasdaq-100 구성종목 갱신 실패 → 직전 목록 사용: " + " | ".join(seen)[:300])
        return json.loads(p.read_text())
    warn("Nasdaq-100 구성종목을 찾지 못함: " + " | ".join(seen)[:500])
    return []


def sp500_movers(prices: dict, n: int = 20) -> dict | None:
    cons = sp500_constituents()
    if not cons:
        return None
    need = [yahoo_symbol(c["ticker"]) for c in cons if yahoo_symbol(c["ticker"]) not in prices]
    extra = download_prices(need, 1) if need else {}
    last_dates = [df.index[-1] for df in prices.values() if df is not None and len(df)]
    # 기준일 = 가장 많은 종목의 마지막 거래일 (일부 종목에만 있는 이상한 날짜 봉에 끌려가지 않도록)
    ref = pd.Series(last_dates).mode().max() if last_dates else None
    rows = []
    for c in cons:
        ys = yahoo_symbol(c["ticker"])
        df = prices.get(ys)
        if df is None:
            df = extra.get(ys)
        if df is None or len(df) < 2:
            continue
        cl = df["Close"].dropna()
        if ref is not None and cl.index[-1] != ref:
            continue                       # 기준일 종가가 없는 종목(거래정지 등) 제외
        r1 = (float(cl.iloc[-1]) / float(cl.iloc[-2]) - 1) * 100
        rows.append({"ticker": c["ticker"], "name": c["name"], "sector": c["sector"], "price": round(float(cl.iloc[-1]), 2),
                     "r1D": round(r1, 2), "volume": int(df["Volume"].iloc[-1]) if not pd.isna(df["Volume"].iloc[-1]) else None})
    if not rows:
        return None
    rows.sort(key=lambda x: x["r1D"], reverse=True)
    r1 = np.array([x["r1D"] for x in rows])
    edges = list(range(-10, 11))
    hist = [int(((r1 >= a) & (r1 < b)).sum()) for a, b in zip(edges[:-1], edges[1:])]
    breadth = {"adv": int((r1 > 0).sum()), "dec": int((r1 < 0).sum()), "unch": int((r1 == 0).sum()),
               "median": round(float(np.median(r1)), 2), "below": int((r1 < -10).sum()), "above": int((r1 >= 10).sum()),
               "edges": edges, "hist": hist}
    return {"asOf": ref.strftime("%Y-%m-%d") if ref is not None else None, "universeCount": len(rows), "breadth": breadth,
            "gainers": rows[:n], "losers": rows[::-1][:n],
            "source": "S&P 500 구성종목(Wikipedia 목록) · Yahoo Finance 전 거래일 종가 등락률"}


# ---------------------------------------------------------------------------
# 뉴스 한국어 번역 (Gemini 키가 있으면 Gemini, 없으면 MyMemory 무료)
# ---------------------------------------------------------------------------
class KoTranslator:
    def __init__(self, contact_email: str | None, gemini_key: str | None):
        self.p = CACHE / "tr_ko.json"
        self.cache = json.loads(self.p.read_text()) if self.p.exists() else {}
        self.email, self.gkey = contact_email, gemini_key
        self.provider = None
        self.mm_fail = 0
        self.chars = 0
        self.used_models: set[str] = set()
        self.fail_batches = 0
        self.last_err = ""
        self.deadline = time.time() + float(os.environ.get("TRANSLATE_BUDGET", "900"))   # 번역 전체 시간 상한(초) — 넘으면 남은 건 다음 빌드에
        self.skipped = 0
        from llm_fallback import Fallback
        self.fb = Fallback()          # Gemini 실패 시 Groq → Workers AI(키 있을 때)
        self.g_fail_run = 0           # Gemini 연속 실패 묶음 수(2번 이어지면 이번 빌드는 대체 AI로 바로)
        self.fb_n = 0

    def save(self):
        if len(self.cache) > 6000:   # 오래된 항목 정리
            self.cache = dict(list(self.cache.items())[-4000:])
        CACHE.mkdir(exist_ok=True)
        self.p.write_text(json.dumps(self.cache, ensure_ascii=False))

    def _models(self) -> list[str]:
        """시도할 Gemini 모델 순서. 503(일시 과부하)이 나면 다음 모델로 넘어간다."""
        if getattr(self, "_mlist", None) is not None:
            return self._mlist
        want = [os.environ.get("GEMINI_MODEL") or "", "gemini-flash-lite-latest", "gemini-flash-latest"]
        try:   # 실제로 쓸 수 있는 flash 계열 모델을 목록에서 보충(이름이 바뀌어도 동작하도록)
            r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": self.gkey, "pageSize": 200}, timeout=20)
            names = [m["name"].split("/", 1)[-1] for m in (r.json().get("models") or [])
                     if "generateContent" in (m.get("supportedGenerationMethods") or [])]
            extra = sorted([n for n in names if "flash" in n and not any(x in n for x in ("image", "tts", "audio", "live", "thinking", "exp"))], reverse=True)
            want += [n for n in extra if "lite" in n][:2] + [n for n in extra if "lite" not in n][:1]
        except Exception:  # noqa: BLE001
            pass
        self._mlist = [m for i, m in enumerate(want) if m and m not in want[:i]]
        return self._mlist

    def _gemini(self, texts: list[str]) -> list[str] | None:
        prompt = ("다음 영어 금융·경제 뉴스 문장들을 자연스러운 한국어로 번역하세요. 기업명·티커·고유명사는 원문 표기를 유지하고, "
                  "숫자와 단위는 정확히 옮기세요. 입력과 같은 순서·같은 개수의 JSON 문자열 배열만 출력하세요.\n"
                  + json.dumps(texts, ensure_ascii=False))
        last = ""
        for model in self._models():
            for attempt in range(3):
                if time.time() > self.deadline:
                    break
                try:
                    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                      params={"key": self.gkey}, timeout=(10, 60),
                                      json={"contents": [{"parts": [{"text": prompt}]}],
                                            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}})
                    if r.status_code in (429, 500, 502, 503, 504):   # 일시 과부하·한도: 잠시 기다렸다 다시
                        last = f"{model} {r.status_code}"
                        try:
                            wait = float(r.headers.get("Retry-After") or 0)
                        except ValueError:
                            wait = 0
                        time.sleep(min(30, max(wait, (3, 8, 15)[attempt])))
                        continue
                    if r.status_code >= 400:                          # 모델 없음·권한 등: 다음 모델로
                        last = f"{model} {r.status_code}"
                        break
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    out = json.loads(txt)
                    if isinstance(out, list) and len(out) == len(texts):
                        self.used_models.add(model)
                        return [str(x) for x in out]
                    last = f"{model} 응답 개수 불일치"
                    break
                except Exception as ex:  # noqa: BLE001
                    last = f"{model} {str(ex)[:80]}"
                    time.sleep((3, 8, 15)[attempt])
        self.fail_batches += 1
        self.last_err = last
        return None

    def _mymemory(self, text: str) -> str | None:
        if self.mm_fail >= 3:
            return None
        params = {"q": text[:480], "langpair": "en|ko"}
        if self.email:
            params["de"] = self.email
        try:
            r = requests.get("https://api.mymemory.translated.net/get", params=params, timeout=20)
            j = r.json()
            out = (j.get("responseData") or {}).get("translatedText")
            if j.get("responseStatus") in (200, "200") and out and "MYMEMORY WARNING" not in out.upper():
                self.chars += len(text)
                return out
            self.mm_fail += 1
            if self.mm_fail == 3:
                warn(f"MyMemory 번역 중단(한도·오류): {str(j.get('responseDetails') or '')[:120]}")
        except Exception:  # noqa: BLE001
            self.mm_fail += 1
        time.sleep(0.25)
        return None

    def translate(self, texts: list[str]) -> dict:
        todo = list(dict.fromkeys(t for t in texts if t and t not in self.cache))
        if todo and (self.gkey or self.fb.available):
            nb = 0
            for i in range(0, len(todo), 40):
                part = todo[i:i + 40]
                if time.time() > self.deadline:
                    self.skipped += len(part); continue
                nb += 1
                got = self._gemini(part) if self.gkey and self.g_fail_run < 2 else None
                self.g_fail_run = 0 if got else self.g_fail_run + 1
                if got:
                    self.cache.update(dict(zip(part, got)))
                    self.provider = "Gemini"
                    time.sleep(3)
                    continue
                if self.fb.available:
                    out = self.fb.ask_json("다음 영어 금융·경제 뉴스 문장들을 자연스러운 한국어로 번역하세요. 기업명·티커·고유명사는 원문 표기를 유지하고, "
                                           "숫자와 단위는 정확히 옮기세요. 입력과 같은 순서·같은 개수의 JSON 문자열 배열만 출력하세요.\n"
                                           + json.dumps(part, ensure_ascii=False), deadline=self.deadline)
                    if isinstance(out, dict):   # {"translations": [...]} 형태로 오는 모델 대비
                        out = next((v for v in out.values() if isinstance(v, list)), None)
                    if isinstance(out, list) and len(out) == len(part):
                        self.cache.update(dict(zip(part, [str(x) for x in out])))
                        self.fb_n += len(part)
                        self.provider = self.provider or "대체 AI"
            if self.fail_batches:   # 경고는 묶음마다가 아니라 한 번만
                warn(f"Gemini 일시 과부하로 번역 {self.fail_batches}/{nb}묶음을 MyMemory로 대체 (재시도·대체 모델까지 실패: {self.last_err})")
            todo = [t for t in todo if t not in self.cache]
        for t in todo:
            if time.time() > self.deadline:
                self.skipped += 1; continue
            ko = self._mymemory(t)
            if ko:
                self.cache[t] = ko
                self.provider = self.provider or "MyMemory"
        return {t: self.cache.get(t) for t in texts if t}


# ---------------------------------------------------------------------------
# 공포·탐욕 지수 (CNN Fear & Greed 방법론을 공개 데이터로 재현한 근사치)
# ---------------------------------------------------------------------------
FG_BANDS = [(25, "극단적 공포"), (45, "공포"), (56, "중립"), (76, "탐욕"), (101, "극단적 탐욕")]


def fg_label(v: float) -> str:
    return next(lbl for hi, lbl in FG_BANDS if v < hi)


def fear_greed(prices: dict, uni_syms: list[str], calib: dict | None = None) -> dict | None:
    try:
        ext = download_prices(["^VIX", "HYG", "IEF"], 3)
        spx = prices.get("^GSPC")
        if spx is None or any(k not in ext for k in ("^VIX", "HYG", "IEF")):
            warn("공포·탐욕 지수: 필요한 시계열(^GSPC/^VIX/HYG/IEF) 부족")
            return None
        s = spx["Close"]
        idx = s.index[s.index >= s.index[-1] - pd.DateOffset(years=3)]
        s = s.loc[idx]
        vix = ext["^VIX"]["Close"].reindex(idx).ffill()
        hyg = ext["HYG"]["Close"].reindex(idx).ffill()
        ief = ext["IEF"]["Close"].reindex(idx).ffill()
        closes = pd.DataFrame({y: prices[y]["Close"] for y in uni_syms if y in prices}).reindex(idx)
        hi52 = closes.rolling(252, min_periods=200).max()
        lo52 = closes.rolling(252, min_periods=200).min()
        valid = hi52.notna().sum(axis=1).replace(0, np.nan)
        ma50 = closes.rolling(50, min_periods=45).mean()
        comp = {
            "momentum": ("주가 모멘텀", "S&P 500이 125일 이동평균을 얼마나 웃도는지", s / s.rolling(125).mean() - 1, True),
            "strength": ("주가 강도", "52주 신고가 종목 비율 − 신저가 종목 비율 (Russell 1000 유니버스)",
                         ((closes >= hi52 * 0.999).sum(axis=1) - (closes <= lo52 * 1.001).sum(axis=1)) / valid, True),
            "breadth": ("시장 폭", "50일 이동평균 위에 있는 종목 비율 (Russell 1000 유니버스)",
                        (closes > ma50).sum(axis=1) / ma50.notna().sum(axis=1).replace(0, np.nan), True),
            "volatility": ("변동성 (VIX)", "VIX가 50일 평균보다 낮을수록 탐욕", vix / vix.rolling(50).mean() - 1, False),
            "safehaven": ("안전자산 수요", "최근 20일 주식(S&P 500) 수익률 − 국채(IEF) 수익률", s.pct_change(20) - ief.pct_change(20), True),
            "junk": ("정크본드 수요", "최근 20일 하이일드(HYG) 수익률 − 국채(IEF) 수익률", hyg.pct_change(20) - ief.pct_change(20), True),
        }
        scores = {}
        for k, (_, _, ser, up) in comp.items():
            ser = ser.astype(float)
            pr = ser.rolling(252, min_periods=120).apply(lambda w: (w[:-1] < w[-1]).mean() * 100 if len(w) > 1 else np.nan, raw=True)
            scores[k] = pr if up else 100 - pr
        sc = pd.DataFrame(scores).dropna(how="all")
        raw_total = sc.mean(axis=1, skipna=True).dropna()
        ca, cb = (calib or {}).get("a", 0.0), (calib or {}).get("b", 1.0)
        total = (ca + cb * raw_total).clip(0, 100)
        total = total[total.index >= total.index[-1] - pd.DateOffset(years=1)]
        if total.empty:
            return None
        last = total.index[-1]

        def ago(days):
            t = total[total.index <= last - pd.Timedelta(days=days)]
            return round(float(t.iloc[-1]), 1) if len(t) else None
        now = round(float(total.iloc[-1]), 1)
        raw_now = round(float(raw_total.loc[last]), 1)
        ma200 = closes.rolling(200, min_periods=180).mean()
        lr = closes.iloc[-1]
        snap = {"vix": round(float(vix.iloc[-1]), 2), "vixChg": round(float(vix.iloc[-1] - vix.iloc[-2]), 2),
                "vixMa50": round(float(vix.rolling(50).mean().iloc[-1]), 2),
                "above50": round(float((lr > ma50.iloc[-1]).sum() / max(1, ma50.iloc[-1].notna().sum()) * 100), 1),
                "above200": round(float((lr > ma200.iloc[-1]).sum() / max(1, ma200.iloc[-1].notna().sum()) * 100), 1),
                "newHigh": int((lr >= hi52.iloc[-1] * 0.999).sum()), "newLow": int((lr <= lo52.iloc[-1] * 1.001).sum()),
                "n": int(lr.notna().sum()),
                "spxVsMa125": round(float((s.iloc[-1] / s.rolling(125).mean().iloc[-1] - 1) * 100), 2)}
        comps = []
        for k, (name, desc, ser, up) in comp.items():
            v = sc[k].dropna()
            raw = ser.dropna()
            comps.append({"key": k, "name": name, "desc": desc, "score": round(float(v.iloc[-1]), 1) if len(v) else None,
                          "label": fg_label(float(v.iloc[-1])) if len(v) else None,
                          "value": round(float(raw.iloc[-1]) * 100, 2) if len(raw) else None})
        return {"asOf": last.strftime("%Y-%m-%d"), "score": now, "label": fg_label(now), "rawScore": raw_now, "snapshot": snap,
                "calibration": {"a": ca, "b": cb, "note": (calib or {}).get("note")} if calib else None,
                "prev": {"1D": ago(1), "1W": ago(7), "1M": ago(30), "1Y": ago(365)},
                "components": comps,
                "history": {"d": [d.strftime("%Y-%m-%d") for d in total.index], "v": [round(float(x), 1) for x in total]},
                "method": "CNN Fear & Greed의 7개 지표 중 6개를 공개 데이터(Yahoo·자체 유니버스)로 재현 · 각 지표의 최근 1년 백분위(0~100) 평균 · 풋/콜 비율은 무료 데이터가 없어 제외"}
    except Exception as ex:  # noqa: BLE001
        warn(f"공포·탐욕 지수 계산 실패: {ex}")
        return None


# ---------------------------------------------------------------------------
# Macro Market (원자재·금리·변동성·환율·가상자산)
# ---------------------------------------------------------------------------
MACRO = [
    # key, 이름, 그룹, 소스, 심볼, 단위, 종류(price=등락률 % / yield=변화 bp), 소수점
    ("WTI", "WTI 원유", "에너지·원자재", "yahoo", "CL=F", "$/bbl", "price", 2),
    ("BRENT", "브렌트 원유", "에너지·원자재", "yahoo", "BZ=F", "$/bbl", "price", 2),
    ("NG", "천연가스 (Henry Hub)", "에너지·원자재", "yahoo", "NG=F", "$/MMBtu", "price", 3),
    ("COPPER", "구리", "에너지·원자재", "yahoo", "HG=F", "$/lb", "price", 3),
    ("IRON", "철광석 (62% CFR 중국)", "에너지·원자재", "yahoo", "TIO=F", "$/t", "price", 2),
    ("GOLD", "금", "귀금속", "yahoo", "GC=F", "$/oz", "price", 1),
    ("SILVER", "은", "귀금속", "yahoo", "SI=F", "$/oz", "price", 2),
    ("VIX", "VIX 변동성 지수", "금리·변동성", "yahoo", "^VIX", "pt", "price", 2),
    ("UST2Y", "미국 2년물 국채금리", "금리·변동성", "fred", "DGS2", "%", "yield", 2),
    ("UST10Y", "미국 10년물 국채금리", "금리·변동성", "fred", "DGS10", "%", "yield", 2),
    ("UST30Y", "미국 30년물 국채금리", "금리·변동성", "fred", "DGS30", "%", "yield", 2),
    ("SPR2S10S", "미국 2-10년 금리차 (10Y−2Y)", "금리·변동성", "calc", "UST10Y-UST2Y", "bp", "spread", 0),
    ("BEI5Y", "5년 기대인플레 (Breakeven)", "금리·변동성", "fred", "T5YIE", "%", "yield", 2),
    ("TIPS10Y", "미국 10년 실질금리 (TIPS)", "금리·변동성", "fred", "DFII10", "%", "yield", 2),
    ("BEI10Y", "10년 기대인플레 (Breakeven)", "금리·변동성", "fred", "T10YIE", "%", "yield", 2),
    ("HYOAS", "하이일드 스프레드 (ICE BofA US HY OAS)", "금리·변동성", "fred", "BAMLH0A0HYM2", "bp", "spread", 0),
    ("SOFR", "SOFR (담보부 익일물 금리)", "단기자금", "fred", "SOFR", "%", "yield", 2),
    ("IORB", "IORB (지준부리 금리)", "단기자금", "fred", "IORB", "%", "yield", 2),
    ("SOFRIORB", "SOFR − IORB 스프레드", "단기자금", "calc", "SOFR-IORB", "bp", "spread", 0),
    ("FEDBS", "연준 총자산 (대차대조표)", "연준 유동성", "fred", "WALCL", "$B", "amount", 0),
    ("RESERVES", "지급준비금 (은행 지준)", "연준 유동성", "fred", "WRESBAL", "$B", "amount", 0),
    ("RRP", "역레포 잔고 (ON RRP)", "연준 유동성", "fred", "RRPONTSYD", "$B", "amount", 0),
    ("TGA", "TGA 잔고 (재무부 일반계정, 주평균)", "연준 유동성", "fred", "WTREGEN", "$B", "amount", 0),
    ("NETLIQ", "넷 유동성 (연준 자산 − TGA − 역레포)", "연준 유동성", "netliq", "WALCL-WTREGEN-RRPONTSYD", "$B", "amount", 0),
    ("MMFRET", "리테일 MMF 잔고 (주간)", "MMF 대기자금", "fred", "WRMFNS", "$B", "amount", 0),
    ("MMFTOT", "MMF 총자산 (분기, Z.1)", "MMF 대기자금", "fred", "MMMFFAQ027S", "$B", "amount", 0),
    ("USDEBT", "미국 연방정부 총부채 (Debt to the Penny)", "재정", "treas", "tot_pub_debt_out_amt", "$B", "amount", 0),
    ("USDEBTPUB", "민간 보유 국가부채 (Debt Held by the Public)", "재정", "treas", "debt_held_public_amt", "$B", "amount", 0),
    ("DXY", "달러인덱스 (DXY)", "통화", "yahoo", "DX-Y.NYB", "pt", "price", 2),
    ("EURUSD", "유로 (EUR/USD)", "통화", "yahoo", "EURUSD=X", "$", "price", 4),
    ("USDJPY", "엔달러 (USD/JPY)", "통화", "yahoo", "JPY=X", "¥", "price", 2),
    ("USDKRW", "원달러 (USD/KRW)", "통화", "yahoo", "KRW=X", "₩", "price", 1),
    ("BTC", "비트코인 (BTC/USD)", "가상자산", "yahoo", "BTC-USD", "$", "price", 0),
]
FRED_FALLBACK = {"DGS10": "^TNX", "DGS2": "2YY=F", "DGS30": "^TYX"}
MACRO_SCALE = {"TGA": 0.001, "FEDBS": 0.001, "MMFTOT": 0.001}   # FRED WTREGEN·WALCL 단위 = 백만 달러 → 십억 달러($B) · WRESBAL은 원래 $B


TSY_COL = {"DGS2": "2 Yr", "DGS10": "10 Yr", "DGS3MO": "3 Mo", "DGS30": "30 Yr"}


def _treasury_yields(ids: list[str]) -> dict[str, pd.Series]:
    """미국 재무부 Daily Treasury Par Yield Curve Rates (공식·당일 저녁 게시)."""
    out, frames = {}, []
    y_now = dt.date.today().year
    for y in range(y_now - 5, y_now + 1):
        try:
            u = (f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all"
                 f"?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")
            r = requests.get(u, timeout=(15, 60), headers={"User-Agent": "AlphaDesk/1.0 (personal dashboard)"})
            r.raise_for_status()
            frames.append(pd.read_csv(io.StringIO(r.text)))
        except Exception as ex:  # noqa: BLE001
            warn(f"미국 재무부 금리 CSV {y} 실패: {str(ex)[:80]}")
    if frames:
        df = pd.concat(frames)
        df["Date"] = pd.to_datetime(df["Date"])
        df = df.set_index("Date").sort_index()
        for i in ids:
            c = TSY_COL.get(i)
            if c and c in df.columns:
                v = pd.to_numeric(df[c], errors="coerce").dropna()
                v = v[~v.index.duplicated(keep="last")]
                if len(v):
                    v.attrs["src"] = "미국 재무부 Daily Par Yield"
                    out[i] = v
    return out


def _fred_api(ids: list[str], years: int = 5) -> dict[str, pd.Series]:
    out = {}
    fkey = (os.environ.get("FRED_API_KEY") or "").strip()
    if not fkey:
        return out
    start = (dt.date.today() - dt.timedelta(days=365 * years + 30)).isoformat()
    for i in ids:
        try:
            # FRED API는 가끔 500(서버 오류)을 내므로 최대 3번 재시도(2·5초 간격). 4xx(잘못된 요청)는 바로 실패
            for k in range(3):
                try:
                    r = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=(10, 60),
                                     params={"series_id": i, "api_key": fkey, "file_type": "json", "observation_start": start})
                    if r.status_code >= 500 and k < 2:
                        time.sleep((2, 5)[k]); continue
                    r.raise_for_status()
                    break
                except requests.exceptions.RequestException as ex2:
                    if k == 2 or (getattr(ex2, "response", None) is not None and ex2.response.status_code < 500):
                        raise
                    time.sleep((2, 5)[k])
            obs = r.json().get("observations", [])
            v = pd.Series({pd.Timestamp(o["date"]): pd.to_numeric(o["value"], errors="coerce") for o in obs}).dropna().sort_index()
            if len(v):
                v.attrs["src"] = f"FRED {i}"
                out[i] = v
        except Exception as ex:  # noqa: BLE001
            warn(f"FRED API {i} 실패: {str(ex)[:80]}")
    return out


def _fred_csv(ids: list[str]) -> dict[str, pd.Series]:
    out = {}
    try:   # GitHub Actions에서는 대부분 차단됨 → 1회만 짧게
        r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": ",".join(ids)}, timeout=(10, 25),
                         headers={"User-Agent": "AlphaDesk/1.0 (personal dashboard)"})
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        dcol = df.columns[0]
        df[dcol] = pd.to_datetime(df[dcol])
        df = df.set_index(dcol)
        for i in ids:
            if i in df.columns:
                v = pd.to_numeric(df[i], errors="coerce").dropna()
                if len(v):
                    v.attrs["src"] = f"FRED {i}"
                    out[i] = v
    except Exception as ex:  # noqa: BLE001
        print(f"   FRED CSV 응답 없음 ({str(ex)[:60]})")
    return out


def fred_series(ids: list[str]) -> dict[str, pd.Series]:
    """국채금리(DGS*): 재무부 공식 → FRED API → FRED CSV · 그 외(FRED 전용): FRED API → FRED CSV."""
    tsy = [i for i in ids if i in TSY_COL]
    out = _treasury_yields(tsy) if tsy else {}
    rest = [i for i in ids if i not in out]
    if rest:
        out.update(_fred_api(rest))
    rest = [i for i in ids if i not in out]
    if rest:
        out.update(_fred_csv(rest))
    print("   금리·스프레드 출처: " + ", ".join(f"{k}={v.attrs.get('src', '?')}" for k, v in out.items()))
    return out


def diff_block(level: pd.Series, mult: float = 100) -> dict:
    """금리처럼 수준 변화가 의미 있는 지표: 기간 변화(bp, mult=100) · 금액 지표는 mult=1(같은 단위 증감)."""
    last_d, last = level.index[-1], float(level.iloc[-1])
    out = {"r1D": (last - float(level.iloc[-2])) * mult if len(level) > 1 else None}
    for k in list(PERIODS) + ["rYTD"]:
        st = period_start(last_d, k)
        if st < level.index[0] - pd.Timedelta(days=5):
            out[k] = None
            continue
        p0 = price_on_or_before(level, st)
        out[k] = None if p0 is None else (last - p0) * mult
    return {k: (None if v is None else round(v, 1)) for k, v in out.items()}


LONG_YEARS = 31   # 01-5 차트 긴 이력(10·20·30년) — 5년 이전은 주간(금요일 마지막 값)으로 줄여 저장


def _weekly_hist(ser: pd.Series, dec: int) -> dict:
    w = ser.resample("W-FRI").last().dropna()
    w = w[w.index >= pd.Timestamp.today() - pd.DateOffset(years=LONG_YEARS)]
    return {"d": [d.strftime("%Y-%m-%d") for d in w.index], "c": [round(float(x), max(dec, 2) + 1) for x in w]}


def _debt_to_penny() -> dict[str, pd.Series]:
    """미 재무부 Fiscal Data 'Debt to the Penny'(매 영업일, 1993년~) — 총부채·민간 보유분, 달러 → 10억$."""
    out = {}
    try:
        u = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny"
             "?fields=record_date,tot_pub_debt_out_amt,debt_held_public_amt&filter=record_date:gte:1993-01-01"
             "&sort=record_date&page[size]=10000")
        r = requests.get(u, timeout=(15, 90), headers={"User-Agent": "AlphaDesk/1.0 (personal dashboard)"})
        r.raise_for_status()
        df = pd.DataFrame(r.json().get("data") or [])
        if len(df):
            df["record_date"] = pd.to_datetime(df["record_date"])
            df = df.set_index("record_date").sort_index()
            for c in ("tot_pub_debt_out_amt", "debt_held_public_amt"):
                v = (pd.to_numeric(df[c], errors="coerce") / 1e9).dropna()
                v = v[~v.index.duplicated(keep="last")]
                if len(v):
                    v.attrs["src"] = "미 재무부 Debt to the Penny"
                    out[c] = v
    except Exception as ex:  # noqa: BLE001
        warn(f"Debt to the Penny 실패: {str(ex)[:80]}")
    return out


def macro_block(years: int = 5) -> dict | None:
    ysyms = [m[4] for m in MACRO if m[3] == "yahoo"]
    fids = list(dict.fromkeys([m[4] for m in MACRO if m[3] == "fred"] + ["WTREGEN", "GFDEBTN"]))   # WTREGEN(TGA): 넷 유동성 계산용 · GFDEBTN: 국가부채 대체
    dtp = _debt_to_penny() if any(m[3] == "treas" for m in MACRO) else {}
    px = download_prices(ysyms + list(FRED_FALLBACK.values()), LONG_YEARS, equity=False)   # 선물·환율은 24시간 거래라 그대로
    fr = fred_series(fids)
    frL = _fred_api(fids, LONG_YEARS)        # 긴 이력(최근 구간은 공식 출처 fr 우선, 그 이전만 FRED로 이어 붙임)
    cut = pd.Timestamp.today() - pd.DateOffset(years=years)
    items, calc_src = [], {}
    for key, name, grp, src, sym, unit, kind, dec in MACRO:
        ser, used_src = None, None
        if src == "calc":
            a_, b_ = sym.split("-")
            sa, sb = calc_src.get(a_), calc_src.get(b_)
            if sa is not None and sb is not None:
                j_ = pd.concat([sa, sb], axis=1, join="inner").dropna()
                ser, used_src = (j_.iloc[:, 0] - j_.iloc[:, 1]), ("10Y − 2Y (같은 출처 금리로 계산)" if key == "SPR2S10S" else f"FRED {a_} − {b_} (같은 날짜끼리 차감)")
        elif src == "treas":
            ser = dtp.get(sym)
            if ser is not None and len(ser):
                used_src = "미 재무부 Fiscal Data Debt to the Penny (영업일)"
            elif sym == "tot_pub_debt_out_amt":
                g_ = frL.get("GFDEBTN")
                if g_ is not None and len(g_):
                    ser, used_src = g_ * 0.001, "FRED GFDEBTN (분기, 대체)"
        elif src == "netliq":
            a_, t_, r_ = calc_src.get("FEDBS"), fr.get("WTREGEN"), calc_src.get("RRP")
            lt = frL.get("WTREGEN")
            if t_ is not None and len(t_) and lt is not None and len(lt) and lt.index[0] < t_.index[0]:
                t_ = pd.concat([lt[lt.index < t_.index[0]], t_])
            elif (t_ is None or not len(t_)) and lt is not None:
                t_ = lt
            if a_ is not None and t_ is not None and len(a_) and len(t_):
                t_ = t_[~t_.index.duplicated(keep="last")].sort_index() * 0.001          # 백만$ → 10억$
                idx = a_.index                                                            # H.4.1 수요일 기준
                tg = t_.reindex(t_.index.union(idx)).ffill().reindex(idx)
                rp = (r_.reindex(r_.index.union(idx)).ffill().reindex(idx).fillna(0.0) if r_ is not None else 0.0)   # 2013년 이전 역레포 = 0
                ser = (a_ - tg - rp).dropna()
                used_src = "FRED WALCL − WTREGEN − RRPONTSYD (수요일 기준, 역레포는 해당일 값)"
        elif src == "fred":
            ser = fr.get(sym)
            used_src = getattr(ser, "attrs", {}).get("src") or f"FRED {sym}"
            lg = frL.get(sym)
            if ser is not None and len(ser) and lg is not None and len(lg) and lg.index[0] < ser.index[0]:
                ser = pd.concat([lg[lg.index < ser.index[0]], ser])
            elif (ser is None or not len(ser)) and lg is not None and len(lg):
                ser, used_src = lg, f"FRED {sym}"
            if (ser is None or len(ser) < 30) and FRED_FALLBACK.get(sym):
                fb = px.get(FRED_FALLBACK[sym])
                if fb is not None and len(fb):
                    ser, used_src = fb["Close"].dropna(), f"Yahoo {FRED_FALLBACK[sym]} (FRED 대체)"
        else:
            df = px.get(sym)
            if df is not None and len(df):
                ser, used_src = df["Close"].dropna(), f"Yahoo {sym}"
        if ser is None or len(ser) < 5:
            if key == "HYOAS" and not os.environ.get("FRED_API_KEY"):
                used_src = "FRED API 키 필요 (GitHub 비밀값 FRED_API_KEY)"
            else:
                warn(f"Macro 지표 데이터 없음: {name} ({sym})")
            items.append({"key": key, "name": name, "group": grp, "unit": unit, "kind": kind, "dec": dec, "source": used_src or sym, "last": None})
            continue
        ser = ser[~ser.index.duplicated(keep="last")].sort_index()
        if key in MACRO_SCALE:
            ser = ser * MACRO_SCALE[key]
        calc_src[key] = ser                       # 계산 지표(금리차 등)도 긴 이력으로
        full = ser
        ser = ser[ser.index >= cut]
        chg = diff_block(ser) if kind in ("yield", "spread") else diff_block(ser, 1) if kind == "amount" else returns_block(ser)
        if key in ("TGA", "FEDBS", "RESERVES", "NETLIQ"):
            chg["r1D"] = None   # 주간 자료(수요일 기준 주평균) → 1D 없음, 1W = 직전 주 대비
        if key == "MMFRET":
            chg["r1D"] = None   # 주간(월요일 끝나는 주 평균)
        if key == "MMFTOT":
            for k in ("r1D", "r1W", "r1M"):
                chg[k] = None   # 분기 말 잔고 → 3M = 직전 분기 대비
        items.append({"key": key, "name": name, "group": grp, "unit": unit, "kind": kind, "dec": dec, "source": used_src,
                      "asOf": ser.index[-1].strftime("%Y-%m-%d"), "last": round(float(ser.iloc[-1]), max(dec, 2)), "chg": chg,
                      "hist": {"d": [d.strftime("%Y-%m-%d") for d in ser.index], "c": [round(float(x), max(dec, 2) + 1) for x in ser]},
                      **({"histL": _weekly_hist(full, dec)} if full.index[0] < cut - pd.Timedelta(days=180) else {})})
    ok = sum(1 for x in items if x.get("last") is not None)
    print(f"   Macro 지표 {ok}/{len(items)}개")
    return {"generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "items": items}


# ---------------------------------------------------------------------------
# 최적 포트폴리오 탐색 (사후적 백테스트 · 15~40종목)
# ---------------------------------------------------------------------------
OPT_WINDOWS = [("1W", "최근 1주", 5), ("1M", "최근 1개월", 21), ("3M", "최근 3개월", 63), ("6M", "최근 6개월", 126)]


def _select_portfolio(C: pd.DataFrame, V: pd.DataFrame, end: int, L: int, sectors: dict, nmin=15, nmax=40, wmin=0.02, wmax=0.10, firm: dict | None = None):
    """C, V: 종가·거래량(행=날짜) · end: 마지막 행 위치(포함) · L: 보유 거래일 수.
    선정: 유동성 필터 → 위험조정 수익률 + 거래량 확인 점수 → 섹터 40% 한도 → N=15..40 중 기간 Sharpe 최대."""
    win = C.iloc[end - L:end + 1]
    if len(win) < L + 1:
        return None
    vol_win = C.iloc[max(0, end - max(L, 21)):end + 1].pct_change().iloc[1:]
    ok = win.notna().all() & vol_win.notna().all()
    dv = (C.iloc[end - L:end + 1] * V.iloc[end - L:end + 1]).mean()
    ok &= (dv >= 2e7) & (win.iloc[-1] >= 5)
    cols = ok[ok].index
    if len(cols) < nmin:
        return None
    ret = win[cols].iloc[-1] / win[cols].iloc[0] - 1
    vol = vol_win[cols].std() * np.sqrt(252)
    vprev = V[cols].iloc[max(0, end - L - 60):end - L].mean()
    vnow = V[cols].iloc[end - L + 1:end + 1].mean()
    vratio = (vnow / vprev).replace([np.inf, -np.inf], np.nan).fillna(1).clip(0.2, 5)
    rv = ret / vol.replace(0, np.nan)
    z = lambda x: (x - x.mean()) / (x.std() or 1)  # noqa: E731
    score = (z(rv) + 0.25 * z(np.log(vratio))).where(ret > 0)
    cand = score.dropna().sort_values(ascending=False)
    picked, cnt, firms = [], defaultdict(int), set()
    for t in cand.index:
        fk = (firm or {}).get(t, t)
        if fk in firms:                                         # 같은 회사의 다른 주식 종류(예: BRK-A/BRK-B) 중복 방지
            continue
        sec = sectors.get(t, "기타")
        if cnt[sec] + 1 > 0.4 * nmax and len(picked) < nmax:   # 섹터 집중 한도(최대 40%)
            continue
        picked.append(t)
        firms.add(fk)
        cnt[sec] += 1
        if len(picked) >= nmax:
            break
    if len(picked) < nmin:
        return None
    daily = win[picked].pct_change().iloc[1:]
    best = None
    for n in range(nmin, min(nmax, len(picked)) + 1, 5):
        names = picked[:n]
        w = (score[names].clip(lower=0.01) / vol[names]).astype(float)
        w = w / w.sum()
        for _ in range(20):
            w = w.clip(wmin, wmax)
            w = w / w.sum()
        path = (1 + daily[names]).cumprod() @ w          # 매수 후 보유
        pr = path.pct_change().fillna(path.iloc[0] - 1)
        tot = float(path.iloc[-1] - 1)
        pvol = float(pr.std() * np.sqrt(252)) if len(pr) > 2 else float((vol[names] * w).sum())
        sharpe = (tot * 252 / L) / pvol if pvol > 0 else None
        if best is None or (sharpe or -9) > (best["sharpe"] or -9):
            best = {"n": n, "names": names, "w": w, "ret": tot, "vol": pvol, "sharpe": sharpe,
                    "path": [1.0] + [float(x) for x in path]}
    best.update({"rets": ret, "vols": vol, "vratio": vratio, "start": win.index[0], "end": win.index[-1]})
    return best


def optimal_portfolios(prices: dict, stocks: list, bench: pd.Series) -> dict | None:
    try:
        syms = {yahoo_symbol(s_["ticker"]): s_ for s_ in stocks}
        C = pd.DataFrame({y: prices[y]["Close"] for y in syms if y in prices})
        V = pd.DataFrame({y: prices[y]["Volume"] for y in syms if y in prices})
        C = C.iloc[-400:]
        V = V.reindex(C.index).iloc[-400:]
        b = bench.reindex(C.index).ffill()
        sectors = {y: s_.get("gicsSector") or "기타" for y, s_ in syms.items()}
        firm = {y: s_.get("cik") or s_.get("name") or y for y, s_ in syms.items()}
        E = len(C) - 1
        out = {}
        for key, label, L in OPT_WINDOWS:
            r = _select_portfolio(C, V, E, L, sectors, firm=firm)
            if not r:
                continue
            bpath = (b.iloc[E - L:E + 1] / b.iloc[E - L]).tolist()
            dd = np.array(r["path"])
            mdd = float((dd / np.maximum.accumulate(dd) - 1).min())
            hold = [{"ticker": syms[t]["ticker"], "name": syms[t].get("name"), "sector": sectors.get(t),
                     "weight": round(float(r["w"][t]) * 100, 2), "ret": round(float(r["rets"][t]) * 100, 2),
                     "vol": round(float(r["vols"][t]) * 100, 1), "volRatio": round(float(r["vratio"][t]), 2)}
                    for t in r["names"]]
            hold.sort(key=lambda x: -x["weight"])
            # 사후 검증: 직전 동일 기간으로 같은 방법을 적용해 고른 뒤, 이후 L일 보유
            oos = None
            r0 = _select_portfolio(C, V, E - L, L, sectors, firm=firm)
            if r0:
                fwd = C.iloc[E - L:E + 1][r0["names"]]
                fwd = fwd.ffill()
                fr = float(((fwd.iloc[-1] / fwd.iloc[0]) @ r0["w"]) - 1)
                oos = {"formStart": r0["start"].strftime("%Y-%m-%d"), "formEnd": r0["end"].strftime("%Y-%m-%d"),
                       "holdEnd": C.index[E].strftime("%Y-%m-%d"), "n": r0["n"], "inSampleRet": round(r0["ret"] * 100, 2),
                       "ret": round(fr * 100, 2), "benchRet": round((b.iloc[E] / b.iloc[E - L] - 1) * 100, 2),
                       "tickers": [syms[t]["ticker"] for t in r0["names"]]}
            out[key] = {"label": label, "days": L, "start": r["start"].strftime("%Y-%m-%d"), "end": r["end"].strftime("%Y-%m-%d"),
                        "n": r["n"], "ret": round(r["ret"] * 100, 2), "vol": round(r["vol"] * 100, 1),
                        "sharpe": round(r["sharpe"], 2) if r["sharpe"] is not None else None, "mdd": round(mdd * 100, 2),
                        "benchRet": round((bpath[-1] - 1) * 100, 2),
                        "curve": {"d": [d.strftime("%Y-%m-%d") for d in C.index[E - L:E + 1]],
                                  "p": [round(x * 100, 2) for x in r["path"]], "b": [round(x * 100, 2) for x in bpath]},
                        "holdings": hold, "oos": oos}
        return {"windows": out, "benchmark": "S&P 500",
                "method": "유동성 필터(기간 평균 거래대금 2천만 달러 이상·주가 5달러 이상) → 점수 = 위험조정 수익률(기간 수익률÷연율 변동성) 표준점수 + 0.25×거래량 증가율(직전 60일 대비) 표준점수, 수익률 양(+) 종목만 → GICS 섹터당 최대 40% → 상위 N종목(N=15·20·…·40)을 점수÷변동성 비례 비중(종목당 2~10%)으로 매수 후 보유 → 기간 Sharpe가 가장 높은 N 선택"}
    except Exception as ex:  # noqa: BLE001
        warn(f"최적 포트폴리오 계산 실패: {ex}")
        return None


# ---------------------------------------------------------------------------
# 시장 요약 브리핑 (Gemini · 수집 데이터에만 근거)
# ---------------------------------------------------------------------------
def _theme_returns(stocks: list) -> dict:
    """site/themes.csv의 대분류별 시가총액 가중 수익률 (1D·1W·1M·YTD)."""
    import csv
    p = ROOT / "site" / "themes.csv"
    if not p.exists():
        return {}
    grp = {r["ticker"].upper(): r["group"] for r in csv.DictReader(open(p, encoding="utf-8-sig"))}
    acc = defaultdict(lambda: defaultdict(float))
    for s_ in stocks:
        g, mc = grp.get(s_["ticker"]), s_.get("mktCap")
        if not g or not mc:
            continue
        for k in ("r1D", "r1W", "r1M", "rYTD"):
            v = s_.get(k)
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                acc[g][k] += mc * v
                acc[g][k + "_w"] += mc
    return {g: {k: round(a[k] / a[k + "_w"], 2) for k in ("r1D", "r1W", "r1M", "rYTD") if a.get(k + "_w")} for g, a in acc.items()}


def market_brief(gkey: str | None, benchmarks: dict, sectors: list, movers: dict | None, news: list, fg: dict | None,
                 stocks: list | None = None, big_news: list | None = None) -> dict | None:
    if not gkey:
        return None
    r2 = lambda v: None if v is None else round(v, 2)  # noqa: E731
    pick = lambda d, ks: {k: r2(d.get(k)) for k in ks}  # noqa: E731
    mv = movers or {}
    facts = {
        "기준일": (mv.get("asOf") or ""),
        "지수": {v.get("name"): {**pick(v, ("r1D", "r1W", "r1M", "rYTD", "r1Y")), "종가": v.get("level")} for v in benchmarks.values() if v.get("level")},
        "섹터ETF": {x["name"]: pick(x, ("r1D", "r1W", "r1M", "rYTD")) for x in sectors},
        "투자테마_대분류_시총가중": _theme_returns(stocks or []),
        "S&P500_시장폭": mv.get("breadth", {}) and {k: mv["breadth"].get(k) for k in ("adv", "dec", "unch", "median")},
        "S&P500_상승상위10": [{"티커": x["ticker"], "기업": x.get("name"), "섹터": x.get("sector"), "1D": x["r1D"], "뉴스": (x.get("news") or {}).get("headline")} for x in mv.get("gainers", [])],
        "S&P500_하락상위10": [{"티커": x["ticker"], "기업": x.get("name"), "섹터": x.get("sector"), "1D": x["r1D"], "뉴스": (x.get("news") or {}).get("headline")} for x in mv.get("losers", [])],
        "공포탐욕": fg and {"점수": fg.get("score"), "구간": fg.get("label"), "1주전": (fg.get("prev") or {}).get("1W"), "1개월전": (fg.get("prev") or {}).get("1M"),
                         "구성지표": {c["name"]: c.get("score") for c in fg.get("components", [])}, **(fg.get("snapshot") or {})},
        "시장뉴스": [{"제목": n.get("headline"), "요약": (n.get("summary") or "")[:220], "출처": n.get("source")} for n in news[:30]],
        "시총상위기업_최근뉴스": big_news or [],
    }
    prompt = ("당신은 국내 증권사 리서치센터의 미국 증시 시황 담당 애널리스트입니다. 아래 JSON 데이터에 있는 사실만 사용해 "
              "미국 증시 전일 시황 리포트를 한국어로 작성하세요.\n규칙:\n"
              "1) 수치는 데이터에 있는 값만 그대로 쓰고(소수 둘째 자리까지), 계산이 필요하면 단순 비교만 하세요.\n"
              "2) 데이터에 없는 수치·사건·전망·목표가는 절대 만들지 마세요.\n"
              "3) 등락의 원인은 뉴스 제목·요약에 근거가 있을 때만 쓰고 '~로 보도됨', '~가 영향을 준 것으로 보임'처럼 단정하지 마세요. 근거가 없으면 원인을 쓰지 마세요.\n"
              "4) 개별 종목은 티커를 괄호로 표기하세요. 투자 권유 표현은 쓰지 마세요.\n"
              "출력은 JSON 객체 하나:\n"
              "{\"headline\": 핵심 한 줄(45자 이내), \"summary\": 전체 흐름 요약 2~3문장(250자 이내),"
              " \"sections\": [{\"title\": 소제목, \"bullets\": [문장 2~4개, 각 120자 이내]}],"
              " \"watch\": [데이터상 주목할 점 2~3개, 각 100자 이내]}\n"
              "sections는 다음 5개를 이 순서로: '지수·시장 폭', '섹터·테마', '급등·급락 종목', '주요 뉴스·이슈', '심리·변동성'.\n데이터:\n"
              + json.dumps(facts, ensure_ascii=False, default=str))
    models = [os.environ.get("GEMINI_BRIEF_MODEL", "gemini-flash-latest"), os.environ.get("GEMINI_MODEL", "gemini-flash-lite-latest")]
    errs = []
    for model, attempt in [(m, a) for m in dict.fromkeys(models) for a in range(2)]:
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              params={"key": gkey}, timeout=(20, 420 if model == models[0] else 180),
                              json={"contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}})
            if r.status_code in (429, 500, 502, 503, 504):   # 일시 과부하: 잠시 뒤 같은 모델 한 번 더 → 다음 모델
                errs.append(f"{model} {r.status_code}")
                time.sleep(12 if attempt == 0 else 4)
                continue
            r.raise_for_status()
            j = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            if isinstance(j, dict) and j.get("headline"):
                secs = [{"title": str(x.get("title", "")), "bullets": [str(b) for b in (x.get("bullets") or [])][:5]}
                        for x in (j.get("sections") or []) if isinstance(x, dict)][:6]
                return {"headline": str(j["headline"]), "summary": str(j.get("summary") or ""), "sections": secs,
                        "watch": [str(x) for x in (j.get("watch") or [])][:3],
                        "bullets": [b for x in secs[:1] for b in x["bullets"]][:4], "model": f"Gemini ({model})",
                        "inputs": {"시장뉴스": len(facts["시장뉴스"]), "기업뉴스": len(facts["시총상위기업_최근뉴스"]),
                                   "섹터": len(facts["섹터ETF"]), "테마": len(facts["투자테마_대분류_시총가중"]),
                                   "종목": len(facts["S&P500_상승상위10"]) + len(facts["S&P500_하락상위10"])}}
        except Exception as ex:  # noqa: BLE001
            errs.append(f"{model} {str(ex)[:80]}")
    warn(f"시장 요약(Gemini) 실패 → 자동 요약으로 대체: {' / '.join(errs[-3:])}")
    return None


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------
def clean(o):
    """NaN/inf → None (JSON 표준 준수)."""
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else o
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    return o


def fkey(t: str) -> str:
    return "".join(ch if ch.isalnum() or ch == "-" else "_" for ch in t.upper())


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(obj), ensure_ascii=False, separators=(",", ":")))


def stock_record(t, u, df, info, fin, sub, cik, prices, bench_cfg):
    rec = {"ticker": t, "name": info.get("longName") or u.get("name") or sub.get("name") or t,
           "cik": cik, "sic": sub.get("sicDescription"),
           "gicsSector": u.get("sector") or YAHOO_TO_GICS.get(info.get("sector") or "", info.get("sector") or "기타"),
           "industry": info.get("industry"), "indexWeight": u.get("weight"),
           "exchange": EXCH_TV.get(info.get("exchange") or "", ((sub.get("exchanges") or [None])[0] or "").upper()),
           "description": info.get("longBusinessSummary"), "website": info.get("website")}
    if rec["exchange"] in ("NASDAQ", "NYSE", "AMEX"):
        rec["tvSymbol"] = f"{rec['exchange']}:{t.replace('-', '.')}"
    else:
        rec["tvSymbol"] = t.replace("-", ".")
    ftd = info.get("firstTradeDateMilliseconds") or (info.get("firstTradeDateEpochUtc") or 0) * 1000
    rec["firstTradeDate"] = dt.datetime.fromtimestamp(ftd / 1000, dt.timezone.utc).strftime("%Y-%m-%d") if ftd else None
    rec["hasFin"] = bool(fin)
    if df is None:
        return rec
    c = df["Close"]
    price = float(c.iloc[-1])
    rec.update({"price": round(price, 2), "priceAsOf": c.index[-1].strftime("%Y-%m-%d"), **returns_block(c),
                "volume": int(df["Volume"].iloc[-1]) if not pd.isna(df["Volume"].iloc[-1]) else None})
    hi = df["High"].loc[c.index[-1] - pd.DateOffset(years=1):].max()
    rec["high52"] = round(float(hi), 2) if not pd.isna(hi) else None
    rec["pctFromHigh"] = round((price / float(hi) - 1) * 100, 2) if rec["high52"] else None
    rec["vol"] = vol_block(c)
    rec["beta"] = {k: beta_vs(c, prices[b["yahoo"]]["Close"]) for k, b in bench_cfg.items() if b["yahoo"] in prices}
    mc, src = info.get("marketCap"), "Yahoo"
    if not mc and fin and fin.get("sharesOutstanding"):
        mc, src = fin["sharesOutstanding"] * price, "SEC 발행주식수 × 종가"
    if not mc and fin and fin["latest"].get("dilutedShares"):
        mc, src = fin["latest"]["dilutedShares"] * price, "SEC 희석주식수 × 종가(근사)"
    rec["mktCap"], rec["mktCapSource"] = (float(mc), src) if mc else (None, None)
    ttm = (fin or {}).get("ttm", {})
    lat = (fin or {}).get("latest", {})
    eps = ttm.get("epsDiluted")
    rec["epsTTM"] = round(eps, 2) if eps is not None else None
    rec["peTTM"] = round(price / eps, 1) if eps and eps > 0 else None
    fpe = info.get("forwardPE")
    rec["fwdPe"] = round(float(fpe), 1) if isinstance(fpe, (int, float)) and fpe > 0 else None
    rec["evEbitda"] = None
    if rec["mktCap"] and ttm.get("opIncome") is not None and ttm.get("dna") is not None:
        ebitda = ttm["opIncome"] + ttm["dna"]
        ev = rec["mktCap"] + (lat.get("totalDebt") or 0) - (lat.get("cashAndSti") or 0)
        rec["evEbitda"] = round(ev / ebitda, 1) if ebitda > 0 else None
    rec["pb"] = round(rec["mktCap"] / lat["equity"], 1) if rec["mktCap"] and lat.get("equity") and lat["equity"] > 0 else None
    rec["psTTM"] = round(rec["mktCap"] / ttm["revenue"], 1) if rec["mktCap"] and ttm.get("revenue") else None
    return rec


def user_extra_universe(key: str = "universe:extra") -> list[dict]:
    """사이트에서 추가한 종목 (Cloudflare KV). 'universe:extra' = Russell 1000 밖 종목, 'universe:etf' = 02-3 ETF 유니버스 추가분."""
    tok = (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip()
    acc = (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or "").strip()
    if not tok or not acc:
        print("   추가 종목: Cloudflare 키 없음 → 건너뜀")
        return []
    try:
        h = {"Authorization": "Bearer " + tok}
        base = f"https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces"
        ns = None
        for page in range(1, 6):
            res = requests.get(base, headers=h, params={"per_page": 100, "page": page}, timeout=30).json().get("result") or []
            ns = next((n["id"] for n in res if n.get("title") == "alphadesk-pf"), None)
            if ns or len(res) < 100:
                break
        if not ns:
            warn("추가 종목: KV(alphadesk-pf)를 찾지 못함")
            return []
        r = requests.get(f"{base}/{ns}/values/{key.replace(':', '%3A')}", headers=h, timeout=30)
        if r.status_code == 404:
            return []
        r.raise_for_status()
        items = (r.json() or {}).get("items") or []
        return [i for i in items if isinstance(i, dict) and i.get("ticker")]
    except Exception as ex:  # noqa: BLE001
        warn(f"추가 종목 목록 읽기 실패: {str(ex)[:100]}")
        return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config.json"))
    ap.add_argument("--out-dir", default=str(ROOT / "site" / "data"))
    ap.add_argument("--tickers", help="쉼표 구분 티커(테스트용) — 지정 시 유니버스 대신 사용")
    ap.add_argument("--max", type=int, default=0, help="지수 비중 상위 N종목만(테스트용)")
    ap.add_argument("--info-budget", type=int, default=250, help="하루 Yahoo 부가정보 신규 조회 한도")
    ap.add_argument("--no-movers", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text())
    ua = " ".join((os.environ.get("SEC_USER_AGENT") or cfg.get("sec_user_agent", "")).split())
    if not ua or "your-email" in ua:
        sys.exit("SEC_USER_AGENT(이름 이메일)를 설정해 주세요 (SEC 접속 규정).")
    fh_key = "".join((os.environ.get("FINNHUB_API_KEY") or "").split()) or None
    print(f"   Finnhub 뉴스 키: {'설정됨' if fh_key else '없음'}")
    fmp_key = os.environ.get("FMP_API_KEY")
    years = int(cfg.get("history_years", 5))
    nq = int(cfg.get("quarters_to_keep", 12))
    out = Path(args.out_dir)
    import re as _re
    emails = _re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", ua)
    print(f"   SEC_USER_AGENT 형식 점검: 단어 {len(ua.split())}개, 이메일 포함={'예' if emails else '아니오'}, "
          f"도메인={emails[0].split('@')[1] if emails else '-'}, 비ASCII 문자={'있음' if any(ord(ch) > 127 for ch in ua) else '없음'}")
    variants = [ua]
    if emails:
        variants += [f"AlphaDesk Research {emails[0]}", f"Research {emails[0]}"]
    sec = None
    print("① SEC 티커→CIK 매핑")
    for vi, v in enumerate(variants):
        if any(ord(ch) > 127 for ch in v):
            continue
        cand = SecClient(v)
        try:
            tmap_raw = cand.get_json("https://www.sec.gov/files/company_tickers.json", "company_tickers.json", 24)
            sec = cand
            globals()["SEC_MAIN"] = cand
            print(f"   SEC 접속 성공 (형식 {vi + 1}번)")
            break
        except requests.HTTPError as ex:
            body = ex.response.text[:160].replace("\n", " ") if ex.response is not None else ""
            print(f"   SEC 접속 실패 (형식 {vi + 1}번): {ex.response.status_code if ex.response is not None else ''} {body}")
    if sec is None:
        sys.exit("SEC 접속이 모두 거부되었습니다. SEC_USER_AGENT를 '영문이름 이메일' 형식으로 확인해 주세요.")
    sec_map = {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in tmap_raw.values()}

    print("② 유니버스 구성")
    overrides = {u["ticker"].upper(): u for u in cfg.get("universe", [])}
    if args.tickers:
        uni = [{"ticker": t.strip().upper(), "name": t.strip().upper(), "sector": (overrides.get(t.strip().upper()) or {}).get("sector", "")}
               for t in args.tickers.split(",") if t.strip()]
        source = "지정 종목"
    elif cfg.get("universe_source") in ("IWB", "YAHOO_TOP"):
        hold = ishares_holdings("IWB") if cfg.get("universe_source") == "IWB" else []
        if hold:
            uni = [{**h, "ticker": map_ticker(h["ticker"], sec_map)} for h in hold]
            source = "Russell 1000 (iShares IWB 보유종목)"
        else:
            cands = universe_candidates()
            uni = [{**c, "ticker": map_ticker(c["ticker"], sec_map), "weight": c.get("marketCap")} for c in cands]
            uni = [u for u in uni if u["ticker"] in sec_map]
            source = "Russell 1000 근사 (미국 상장·미국 기업 시가총액 상위 1,000)"
            if not uni:
                uni = [{"ticker": u["ticker"], "sector": u.get("sector", "")} for u in cfg.get("universe", [])]
                source = "config 유니버스 (스크리너 실패)"
    else:
        uni = [{"ticker": u["ticker"], "sector": u.get("sector", "")} for u in cfg.get("universe", [])]
        source = "config 유니버스"
    seen, uni2 = set(), []
    for u in sorted(uni, key=lambda x: -(x.get("weight") or 0)):
        if u["ticker"] not in seen:
            seen.add(u["ticker"])
            uni2.append(u)
    target = args.max or int(cfg.get("universe_size", 1000))
    for u in uni2:
        if u["ticker"] in overrides and overrides[u["ticker"]].get("sector"):
            u["sector"] = overrides[u["ticker"]]["sector"]
    screen_mode = source.startswith("Russell 1000 근사")
    if screen_mode:
        print("   SEC 등록 정보로 외국 기업 제외 중")
        kept = []
        for u in uni2:
            if len(kept) >= target:
                break
            cik = sec_map.get(u["ticker"])
            try:
                sub = sec.get_json(f"https://data.sec.gov/submissions/CIK{cik}.json", f"sub/{cik}.json", 20)
            except Exception:  # noqa: BLE001
                continue
            if is_us_company(sub):
                if not u.get("sector"):
                    u["sector"] = sic_sector(sub.get("sic"), sub.get("sicDescription"))
                kept.append(u)
        uni = kept
    else:
        uni = uni2[:target] if (args.max or source.startswith("Russell 1000 (")) else uni2
    print(f"   {source}: {len(uni)}종목")
    if not args.tickers:
        have = {u["ticker"] for u in uni}
        extra = []
        for it in user_extra_universe():
            t = str(it["ticker"]).upper()
            if t in have:
                continue
            have.add(t)
            extra.append({"ticker": t, "name": it.get("name") or t, "sector": (overrides.get(t) or {}).get("sector", ""),
                          "userAdded": True, "userTheme": it.get("theme") or "", "userGroup": it.get("group") or ""})
        if extra:
            uni = uni + extra
            print(f"   + 사용자 추가 종목 {len(extra)}개: {', '.join(e['ticker'] for e in extra[:40])}")

    print("③ 가격 (Yahoo 일괄)")
    bench_cfg = cfg["benchmarks"]
    ysyms = [yahoo_symbol(u["ticker"]) for u in uni] + [b["yahoo"] for b in bench_cfg.values()]
    prices = download_prices_chunked(ysyms, years)
    # 기준일 보정: Yahoo 일괄 다운로드가 가끔 마지막 거래일 봉을 빼고 줌(2026-12-05 빌드: 1,002종목이 하루 전 날짜에서 끊김).
    # 마감 기준일보다 마지막 날짜가 이른 종목은 잠시 뒤 작은 묶음으로 다시 받는다.
    want = pd.Timestamp(last_closed_session())
    stale = lambda: [s for s, df in prices.items() if df is not None and len(df) and df.index[-1].normalize() < want]  # noqa: E731
    for attempt in range(3):
        st_ = stale()
        if len(st_) <= max(10, len(prices) * 0.02):
            break
        print(f"   기준일 미달 {len(st_)}종목 → 다시 받기 ({attempt + 1}/3)")
        time.sleep(30 * (attempt + 1))
        for i in range(0, len(st_), 50):
            got = download_prices(st_[i:i + 50], years)
            for k, df in got.items():
                if df.index[-1] >= prices[k].index[-1]:
                    prices[k] = df
            time.sleep(1)
    st_ = stale()
    if st_:
        n_fill = fill_missing_close(prices, st_, want)
        print(f"   마지막 거래일 종가(null) 보정: {n_fill}/{len(st_)}종목 (Yahoo 정규장 마감가)")
        st_ = stale()
    if len(st_) > max(10, len(prices) * 0.05):
        # 대부분 종목이 하루 전 데이터면 배포하지 않는다(기존 사이트 데이터 유지 → 다음 예약 실행이 다시 시도)
        raise SystemExit(f"❌ 가격 기준일 미달 {len(st_)}/{len(prices)}종목 (기준 {want.date()}) — Yahoo 데이터 지연으로 배포 중단")
    missing = [s for s in ysyms if s not in prices]
    if missing and fmp_key:
        for s in missing[:60]:
            df = fmp_prices(s, years, fmp_key)
            if df is not None and len(df) > 5:
                prices[s] = df
    miss2 = [s for s in ysyms if s not in prices]
    if miss2:
        warn(f"가격 데이터 없음 {len(miss2)}종목: {', '.join(miss2[:30])}{' …' if len(miss2) > 30 else ''}")
    n_hole = patch_price_holes(prices, CACHE / "px_tail.json")
    if n_hole:
        print(f"   중간 거래일 결측(Yahoo 종가 null) 보정: {n_hole}종목 — 지난 빌드 값으로 복원")

    benchmarks = {}
    for key, b in bench_cfg.items():
        df = prices.get(b["yahoo"])
        if df is None:
            benchmarks[key] = {"name": b["name"], "tv": b["tv"], "level": None}
            continue
        c = df["Close"]
        benchmarks[key] = {"name": b["name"], "tv": b["tv"], "yahoo": b["yahoo"], "level": round(float(c.iloc[-1]), 2),
                           "asOf": c.index[-1].strftime("%Y-%m-%d"), **returns_block(c),
                           "history": {"d": [d.strftime("%Y-%m-%d") for d in c.index], "c": [round(float(x), 2) for x in c]}}

    # 진단: 기준일 맞는지 (지수 마지막 날짜 vs 종목 마지막 날짜 분포)
    try:
        lds = pd.Series([df.index[-1].strftime("%Y-%m-%d") for k, df in prices.items() if df is not None and len(df)]).value_counts()
        print(f"   기준일 점검: 마감 기준 {last_closed_session()} · 지수 " + ", ".join(f"{k} {v.get('asOf')}" for k, v in benchmarks.items())
              + " · 종목 마지막 날짜 " + ", ".join(f"{d} {n}개" for d, n in lds.head(4).items()))
    except Exception as ex:  # noqa: BLE001
        print(f"   기준일 점검 실패: {ex}")
    print("④ SEC 재무·공시 + Yahoo 부가정보")
    z = open_bulk_facts(sec) if len(uni) > 40 else None
    budget = [args.info_budget, 0]
    stocks = []
    for i, u in enumerate(uni, 1):
        t = u["ticker"]
        ys = yahoo_symbol(t)
        if i % 50 == 0 or i == len(uni):
            print(f"   {i}/{len(uni)}")
        info = cached_yahoo_info(ys, budget) if budget[1] < 25 else cached_yahoo_info(ys, [0, 0])
        if budget[1] == 25:
            warn("Yahoo 부가정보 조회가 연속 실패해 오늘은 중단(다음 실행 때 이어서 수집)")
            budget[1] += 1
        cik = sec_map.get(t)
        fin, sub, filings = None, {}, []
        if cik:
            try:
                sub = sec.get_json(f"https://data.sec.gov/submissions/CIK{cik}.json", f"sub/{cik}.json", 20)
                facts = company_facts(sec, z, cik)
                if facts:
                    fin = build_financials(facts, sub.get("fiscalYearEnd"), nq)
                    del facts
                filings = recent_filings(sub, cik)
            except Exception as ex:  # noqa: BLE001
                warn(f"{t} SEC 실패: {ex}")
        if fin:
            fin["cik"] = cik
        rec = stock_record(t, u, prices.get(ys), info, fin, sub, cik, prices, bench_cfg)
        rec["file"] = fkey(t)
        if u.get("userAdded"):
            rec.update({"userAdded": True, "userTheme": u.get("userTheme") or None, "userGroup": u.get("userGroup") or None})
        stocks.append(rec)
        df = prices.get(ys)
        if df is not None:
            dump(out / "hist" / f"{rec['file']}.json", history_pack(df))
        cn = company_news(t, fh_key, days=4 if i <= 100 else 10) if fh_key else []
        dump(out / "fin" / f"{rec['file']}.json", {"financials": fin, "filings": filings, "news": cn})

    movers = None
    if cfg.get("r2000_movers", True) and not args.no_movers:
        print("⑤ S&P 500 등락 상·하위")
        movers = sp500_movers(prices)
        if movers and fh_key:
            for row in movers["gainers"] + movers["losers"]:
                nn = company_news(row["ticker"], fh_key, days=3, n=1)
                row["news"] = nn[0] if nn else None

    market_news, market_news_all = [], []
    if fh_key:
        rows = finnhub_get("news", fh_key, category="general") or []
        if not rows:
            warn("Finnhub 시장 뉴스가 비어 있습니다(키 오류·호출 한도 가능성)")
        market_news_all = [news_item(x) for x in rows[:30]] if isinstance(rows, list) else []
        market_news = market_news_all[:12]

    print("⑤-2 섹터 ETF 수익률")
    sectors = []
    sec_cfg = cfg.get("sector_etfs", [])
    if sec_cfg:
        sp = download_prices([x["etf"] for x in sec_cfg] + ["SPY"], years)
        for x in sec_cfg + [{"key": "SPY", "name": "S&P 500 (SPY)", "etf": "SPY"}]:
            df = sp.get(x["etf"])
            if df is None or len(df) < 2:
                warn(f"섹터 ETF 가격 없음: {x['etf']}")
                continue
            c_ = df["Close"]
            sectors.append({**x, "asOf": c_.index[-1].strftime("%Y-%m-%d"), "price": round(float(c_.iloc[-1]), 2), **returns_block(c_)})
        print(f"   {len(sectors)}개")

    print("⑥ 공포·탐욕 지수")
    fg = fear_greed(prices, [yahoo_symbol(s_["ticker"]) for s_ in stocks if not s_.get("userAdded")], cfg.get("fear_greed_calibration"))
    if fg:
        print(f"   {fg['asOf']}: {fg['score']} ({fg['label']})")

    print("⑥-0 Risk Regime (위험 체감도 + 하방 위험 확률)")
    regime = None
    try:
        import regime as _rg
        rpx = download_prices(_rg.SYMBOLS, 20)
        lpx = download_prices(_rg.RISK_SYMBOLS, 30)
        regime = _rg.risk_regime(rpx, _fred_api(["BAA10Y"], 30).get("BAA10Y"), lpx, _rg.fetch_ebp())
        if regime:
            rk = (regime.get("risk") or {}).get("targets", {})
            print(f"   {regime['asOf']}: {regime['score']} ({regime['phase']}) · "
                  + ", ".join(f"{k} {x.get('p', x.get('vol'))} (AUC {(x.get('val') or {}).get('auc')}, skill {(x.get('val') or {}).get('skill')})" for k, x in rk.items()))
            if os.environ.get("GITHUB_ACTIONS"):   # 결과 요약을 실행 기록(공개 주석)에 남김 — 원본 데이터는 남기지 않음
                print("::notice title=RiskRegime::" + json.dumps({"asOf": regime["asOf"], "score": regime["score"], "phase": regime["phase"],
                      "risk": {k: {"now": x.get("p", x.get("vol")), "base": x.get("base"), **{kk: (x.get("val") or {}).get(kk) for kk in ("n", "auc", "skill", "r2")}} for k, x in rk.items()},
                      "dataFrom": regime["dataFrom"], "riskFrom": (regime.get("risk") or {}).get("dataFrom")}, ensure_ascii=False, default=str))
            miss = [k for k, d in regime["dataFrom"].items() if d is None]
            if miss:
                warn(f"Risk Regime: 데이터 없는 지표 {', '.join(miss)} (나머지로 계산)")
    except Exception as ex:  # noqa: BLE001
        warn(f"Risk Regime 계산 실패: {str(ex)[:120]}")

    print("⑥-0t 매매 시그널 (추세·변동성 모델)")
    timing = None
    try:
        import timing as _tm
        tpx = download_prices(["^SP500TR", "^IRX"], 3)
        tpx.update({k: v for k, v in (rpx or {}).items() if k in ("^GSPC", "^VIX")} if regime is not None else download_prices(["^GSPC", "^VIX"], 3))
        timing = _tm.timing_signals(tpx, _fred_api(["BAA10Y"]).get("BAA10Y"))
        if timing:
            print(f"   {timing['asOf']}: {timing['label']} · 추세 {timing['nOn']}/3 · 권장 비중 {round((timing['exposure'] or 0) * 100)}%")
            print("::notice title=Timing::" + json.dumps({k: timing[k] for k in ("asOf", "label", "nOn", "volScale", "exposure", "comps", "events")}, ensure_ascii=False, default=str))
    except Exception as ex:  # noqa: BLE001
        warn(f"매매 시그널 계산 실패: {ex}")

    print("⑥-0y ADR (S&P 500 · Nasdaq-100 상승·하락 비율)")
    adr = None
    try:
        import adr as _adr
        try:
            NDX_NAME_HINT.update({x["ticker"]: x.get("name") or "" for x in stocks})
        except Exception:  # noqa: BLE001
            pass
        mem = {"spx": [yahoo_symbol(c["ticker"]) for c in (sp500_constituents() or [])], "ndx": [yahoo_symbol(t) for t in ndx100_constituents()]}
        need = sorted({t for v in mem.values() for t in v} - set(prices))
        extra = download_prices(need, years) if need else {}
        allp = {**prices, **extra}
        ipx = download_prices(["^GSPC", "^NDX"], years)
        _w = pd.Timestamp(last_closed_session())
        for _d in (extra, ipx):
            _st = [k for k, v in _d.items() if len(v) and v.index[-1].normalize() < _w]
            if _st:
                fill_missing_close(_d, _st, _w)
        allp = {**prices, **extra}
        adr = {"spx": _adr.adr_series(allp, mem["spx"], ipx.get("^GSPC")) if mem["spx"] else None,
               "ndx": _adr.adr_series(allp, mem["ndx"], ipx.get("^NDX")) if mem["ndx"] else None}
        for k, v in adr.items():
            if v:
                print(f"   {k}: {v['asOf']} 20일 ADR {v['now']['a20']}% (5년 백분위 {v['now']['a20Pct']}) · 오늘 상승 {v['now']['adv']} / 하락 {v['now']['dec']} · 평균 3M {v['avg']['m3']['a20']} 6M {v['avg']['m6']['a20']} 1Y {v['avg']['y1']['a20']} · 종목 {v['used']}/{v['members']}")
            else:
                warn(f"ADR {k} 계산 실패(구성종목 가격 부족)")
    except Exception as ex:  # noqa: BLE001
        warn(f"ADR 계산 실패: {str(ex)[:150]}")

    print("⑥-0v 분산 위험 프리미엄 · 점프 모델 레짐 · 공매도 잔고 · 경기침체 확률")
    vrp = jumpr = shortint = recession = None
    lpx = {}
    try:
        lpx = download_prices(["^GSPC", "^VIX", "^SP500TR", "^IRX"], 39)
    except Exception as ex:  # noqa: BLE001
        warn(f"장기 지수 데이터 실패: {str(ex)[:120]}")
    try:
        import vrp as _vrp
        vrp = _vrp.vrp_model(lpx)
        if vrp:
            print(f"   VRP {vrp['asOf']}: {vrp['vrp']} (VIX² {vrp['iv']} − 실현 {vrp['rv']}) · 백분위 {vrp['pct']} · {vrp['bucket']}분위 · 상관 {vrp['stats']} · 표본외 {vrp['oos']} · 2009~ {vrp['post2009']} · {vrp['since']}~")
    except Exception as ex:  # noqa: BLE001
        warn(f"VRP 계산 실패: {str(ex)[:150]}")
    try:
        import jumpmodel as _jm
        jumpr = _jm.jump_regime(lpx)
        if jumpr:
            print(f"   점프 모델 {jumpr['asOf']}: {jumpr['label']} {jumpr['runDays']}일째 · λ={jumpr['lambda']} {jumpr['lambdaScores']} · 표본외({jumpr['oosFrom']}~) 모델 {jumpr['perf']['model']} vs 보유 {jumpr['perf']['buyhold']} · 전환 {jumpr['nSwitchesOOS']}회 · 약세 비중 {jumpr['bearShareOOS']}%")
    except Exception as ex:  # noqa: BLE001
        warn(f"점프 모델 계산 실패: {str(ex)[:150]}")
    try:
        import shortint as _si
        sp_syms = [c["ticker"] for c in (sp500_constituents() or [])]
        by_t = {s_["ticker"]: s_ for s_ in stocks}
        shares = {t: (by_t[t]["mktCap"] / by_t[t]["price"]) for t in sp_syms if t in by_t and by_t[t].get("mktCap") and by_t[t].get("price")}
        caps = {t: by_t[t]["mktCap"] for t in shares}
        names = {t: by_t[t].get("name", "") for t in shares}
        si_hist = _si.load_history(CACHE / "si", sorted(shares), print)
        spx_c = lpx.get("^GSPC")
        shortint = _si.short_interest(si_hist, shares, caps, spx_c["Close"] if spx_c is not None and len(spx_c) else None, names)
        if shortint:
            print(f"   공매도 {shortint['asOf']}: 동일가중 {shortint['ew']}% · 시총가중 {shortint['cw']}% · DTC {shortint['dtc']}일 · z {shortint['z']} · 백분위 {shortint['pct']} · {shortint['nStocks']}종목 · {shortint['since']}~ {shortint['nDates']}회 · 이후수익 {shortint['fwd']}")
        else:
            warn("공매도 잔고: 계산할 데이터가 없습니다(FINRA 조회 결과 없음)")
    except Exception as ex:  # noqa: BLE001
        warn(f"공매도 잔고 계산 실패: {str(ex)[:150]}")
    try:
        import recession as _rc
        recession = _rc.recession_model(_fred_api(["GS10", "TB3MS", "USREC", "SAHMREALTIME", "DGS10", "DTB3"], 70))
        if recession:
            print(f"   침체확률 {recession['asOf']}{'(월중)' if recession['partial'] else ''}: 금리차 {recession['spread']} → 뉴욕연준식 {recession['pNY']}% ({recession['target']}) · 재추정 {recession['pRe']}% {recession['coefRe']} · AUC {recession['aucNY']}/표본외 {recession['aucOOS']} · 30% 신호 {recession['hit30']}/{recession['nSig30']} · 삼 {recession['sahm']} ({recession['sahmAsOf']})")
            try:
                ny = recession["hist"]
                if "2026-10" in ny["d"]:
                    print(f"   검증: 2026-10 금리차 {ny['spread'][ny['d'].index('2026-10')]} (뉴욕연준 공개 0.98128)")
            except Exception:  # noqa: BLE001
                pass
    except Exception as ex:  # noqa: BLE001
        warn(f"경기침체 확률 계산 실패: {str(ex)[:150]}")

    print("⑥-0z Market Gamma (SPX+SPY · QQQ 옵션 딜러 감마 추정)")
    gamma = None
    try:
        import gex as _gex
        gamma = _gex.market_gamma(warn, CACHE / "gex_hist.json")
        for k in ("spx", "ndx"):
            g = gamma.get(k)
            if g:
                print(f"   {k}: 순감마 {g['net']:+.2f}$bn/1% (콜 {g['callG']:+.2f} · 풋 {g['putG']:+.2f}) · 전환 {g['flip']} ({g['flipPct']}%) · 콜벽 {g['callWall']} · 풋벽 {g['putWall']} · 만기별 {g['byDte']} · "
                      + ", ".join(f"{l['sym']} {l['expiries']}만기 {l['contracts']}계약 OI {l['oi']:,} 순 {l['net']:+.2f}" for l in g["legs"]) + f" · 추이 {len(g.get('hist', {}).get('d', []))}일")
            else:
                warn(f"감마 {k} 계산 실패")
    except Exception as ex:  # noqa: BLE001
        warn(f"감마 계산 실패: {str(ex)[:150]}")

    print("⑥-0x Projected CTA Flows (추세추종 포지션·트리거 모델)")
    cta = None
    try:
        import cta as _cta
        cpx = download_prices(_cta.SYMBOLS, 6, equity=False)
        cot = None
        try:
            import cot as _cot
            cot = _cot.cot_positions({**cpx, **({"^VIX": lpx["^VIX"]} if "^VIX" in lpx else {})}, 10, warn)
            if cot:
                print("   CFTC COT: " + ", ".join(f"{m['key']} 레버리지 펀드 {m['lev']:+,}계약({m['levUsd']}억$×10)" for m in cot["markets"]) + f" · 기준 {cot['asOf']} · {cot['src']}")
        except Exception as ex:  # noqa: BLE001
            warn(f"CFTC COT 실패: {str(ex)[:120]}")
        cta = _cta.cta_flows(cpx, cot)
        if cta:
            t_ = cta["total"]; a_ = cta["agg"]
            print(f"   {cta['asOf']}: 글로벌 주식 노출 {t_['global']}억$×10 (미국 {t_['us']}) · 5년 백분위 {t_['pctile5y']} · 1개월 하락(−2σ) {a_['m1']['dn2']['global']}")
            sp = next((x for x in cta["assets"] if x["sym"] == "^GSPC"), None)
            print("::notice title=CTA::" + json.dumps({"asOf": cta["asOf"], "total": t_, "m1": a_["m1"], "w1": a_["w1"],
                  "spx": sp and {k: sp[k] for k in ("px", "S", "notional", "pivots", "dist")}, "n": len(cta["assets"]), "cross": len(cta["cross"]),
                  "cot": cot and [{k: m.get(k) for k in ("key", "asOf", "lev", "levUsd", "levChg", "pct", "am", "corrLvl", "corrChg", "modelNow")} for m in cot["markets"]]}, ensure_ascii=False, default=str))
    except Exception as ex:  # noqa: BLE001
        warn(f"CTA 플로우 계산 실패: {ex}")

    print("⑥-0c 전일 장중 흐름 (02 테마별 요약 미니 차트)")
    try:
        t2y = {s_["ticker"]: yahoo_symbol(s_["ticker"]) for s_ in stocks}
        t2y["^SPX"] = "^GSPC"
        intr = intraday_paths(t2y, prices)
        if intr:
            dump(out / "intraday.json", intr)
    except Exception as ex:  # noqa: BLE001
        warn(f"장중 흐름 수집 실패: {str(ex)[:120]}")

    print("⑥-0d 테마 로테이션 (02 하위 화면)")
    try:
        import rotation as _rot
        rot = _rot.theme_rotation(prices, stocks, yahoo_symbol, ROOT / "site" / "themes.csv")
        if rot:
            dump(out / "rotation.json", rot)
    except Exception as ex:  # noqa: BLE001
        warn(f"테마 로테이션 계산 실패: {str(ex)[:120]}")
    try:
        import rotation as _rot
        _spx = download_prices([e for e, _, _ in _rot.SECTORS] + ["^GSPC"], 3)
        srot = _rot.sector_rotation(_spx, sp500_constituents() or [], {s_["ticker"]: s_ for s_ in stocks}, prices, yahoo_symbol)
        if srot:
            dump(out / "rotation_sector.json", srot)
            print("   섹터: " + " · ".join(f"{t['theme']} n={t['n']} 50일선위 {t['breadth']}%" for t in srot["themes"][:11]))
        else:
            warn("섹터 로테이션: 섹터 ETF 가격 부족")
    except Exception as ex:  # noqa: BLE001
        warn(f"섹터 로테이션 계산 실패: {str(ex)[:120]}")

    print("⑥-0e ETF Monitoring (02-3)")
    etf_res = None
    try:
        import etf as _etf
        _eu = json.loads((ROOT / "etf_universe.json").read_text())["etfs"]
        _have = {u["t"] for u in _eu}
        _ue = []
        for it in user_extra_universe("universe:etf"):   # 사이드바 '+ 신규 ETF 유니버스 추가'로 넣은 ETF
            t_ = str(it["ticker"]).upper()
            if t_ in _have:
                continue
            _have.add(t_)
            _ue.append({"t": t_, "cat": it.get("cat") or "사용자 추가", "sub": it.get("sub") or "미분류", "tag": it.get("tag") or "",
                        **({"mkt": it["mkt"]} if it.get("mkt") else {}), "userAdded": True})
        if _ue:
            print(f"   사용자 추가 ETF {len(_ue)}개: {', '.join(u['t'] for u in _ue[:20])}")
        _eu = _eu + _ue
        etf_res = _etf.build(_eu, download_prices, out, CACHE, warn, dump, sec)
        if etf_res:
            dump(out / "etf.json", etf_res)
    except Exception as ex:  # noqa: BLE001
        warn(f"ETF Monitoring 계산 실패: {str(ex)[:160]}")

    print("⑥-0b 실적 캘린더 (07 Earnings Calendar)")
    if fh_key:
        try:
            ec = earnings_calendar(fh_key)
            if ec:
                dump(out / "earnings.json", ec)
        except Exception as ex:  # noqa: BLE001
            warn(f"실적 캘린더 수집 실패: {str(ex)[:120]}")
    else:
        warn("실적 캘린더: FINNHUB_API_KEY 없음")

    print("⑥-0f 수급 캘린더 · 평균 상관관계")
    flowc = avgc = None
    try:
        import flowcal as _fc
        import fedwatch as _fw
        _fomc = sorted(set(json.loads((ROOT / "fomc_dates.json").read_text())["dates"]) | set(_fw.FOMC))
        fpx = download_prices(__import__("avgcorr").SECT, 28)
        import yfinance as _yf
        _bd = _yf.download("VBMFX", start="1987-01-01", auto_adjust=True, progress=False)["Close"].squeeze().dropna()   # 분배금 재투자(총수익) 기준
        _bd.index = _bd.index.tz_localize(None) if getattr(_bd.index, "tz", None) else _bd.index
        rel, miss = {}, 0
        for c in (sp500_constituents() or []):
            t = c["ticker"].upper()
            cik = sec_map.get(t) or sec_map.get(t.replace(".", "-"))
            if not cik:
                miss += 1; continue
            try:
                sub = sec.get_json(f"https://data.sec.gov/submissions/CIK{cik}.json", f"sub/{cik}.json", 20)
                rc = sub["filings"]["recent"]
                rel[t] = sorted({rc["filingDate"][i] for i, f in enumerate(rc["form"]) if f in ("8-K", "8-K/A") and "2.02" in (rc.get("items", [""] * len(rc["form"]))[i] or "")})
            except Exception:  # noqa: BLE001
                miss += 1
        upc = {}
        for r_ in ((locals().get("ec") or {}).get("rows") or []):
            if r_.get("d"):
                upc.setdefault(r_["s"].replace("-", "."), []).append(r_["d"])
        g_, t_ = lpx.get("^GSPC"), lpx.get("^SP500TR")
        flowc = _fc.flow_calendar(g_["Close"], t_["Close"], _bd, rel, upc, _fomc, warn)
        if flowc:
            rb_, bo_ = flowc.get("rebal") or {}, flowc.get("blackout") or {}
            print(f"   리밸런싱 {rb_.get('asOf')}: 월간 주식 {rb_.get('eqM')}% vs 채권 {rb_.get('bdM')}% → 추정 {rb_.get('flowM')}억$×10 · 분기 {rb_.get('flowQ')} · 검증 {rb_.get('stats', {}).get('all')}")
            print(f"   블랙아웃 {bo_.get('now')}% (정점 {bo_.get('peak')}% {bo_.get('peakDate')} · 50% 해제 {bo_.get('release50')}) · 기업 {bo_.get('nCos')} (공시 없음 {miss}) · 일정 확인 {bo_.get('nUpcoming')} · 관계 {bo_.get('rel')}")
            print(f"   월말효과 {flowc['tom']['early']} / {flowc['tom']['recent']} · FOMC {flowc['fomc']['early']} / {flowc['fomc']['recent']} · 다음 FOMC {flowc.get('nextFomc')}")
    except Exception as ex:  # noqa: BLE001
        warn(f"수급 캘린더 계산 실패: {str(ex)[:160]}")
    try:
        import avgcorr as _ac
        src_ = locals().get("allp") or prices
        memc = {}
        for c in (sp500_constituents() or []):
            y_ = yahoo_symbol(c["ticker"])
            if y_ in src_ and len(src_[y_]):
                memc[y_] = src_[y_]["Close"]
        avgc = _ac.avg_correlation({k: v["Close"] for k, v in fpx.items()}, lpx["^SP500TR"]["Close"], lpx["^IRX"]["Close"], memc)
        if avgc:
            print(f"   평균 상관 {avgc['asOf']}: 섹터 {avgc['sec']} · 종목 {avgc.get('stk')} · 검증 corr {avgc['test']['corr']} 표본외 {avgc['test']['oos2008']}/{avgc['test']['oos2012']} · 5분위 {[q['fx'] for q in avgc['test']['quint']]}")
    except Exception as ex:  # noqa: BLE001
        warn(f"평균 상관관계 계산 실패: {str(ex)[:160]}")

    print("⑥-0g 이익 추정치 수정 비율 (S&P 500)")
    epsr = None
    try:
        import epsrev as _er
        by_t2 = {s_["ticker"]: s_ for s_ in stocks}
        spm = sp500_constituents() or []
        sp_t = [c["ticker"] for c in spm]
        epsr = _er.eps_revisions(sp_t, {t: by_t2[t]["mktCap"] for t in sp_t if t in by_t2 and by_t2[t].get("mktCap")},
                                 {c["ticker"]: c.get("sector") or "" for c in spm}, CACHE / "epsrev_hist.json", last_closed_session(), warn)
        if epsr:
            p1 = epsr["per"]["+1y"]; p0 = epsr["per"]["0y"]
            print(f"   {epsr['asOf']}: {epsr['nFirms']}/{epsr['of']}개 · 내년 EPS 수정비율 30일 {p1['b30']}% (상향 {p1['up30']}/하향 {p1['dn30']}) · 시총가중 30일 {p1['cw30']}% 90일 {p1['cw90']}% · 올해 {p0['b30']}% · 이력 {epsr['histDays']}일")
    except Exception as ex:  # noqa: BLE001
        warn(f"이익 추정치 수정 비율 계산 실패: {str(ex)[:160]}")

    print("⑥-0h 신용 심리(EBP·NFCI) · 밸류에이션(CAPE)")
    credit = valu = None
    try:
        import credit as _cr
        gpx = download_prices(["^GSPC"], 57).get("^GSPC")
        try:
            _ebp = _cr.load_ebp({"User-Agent": sec.s.headers.get("User-Agent", "AlphaMining research")})
        except Exception as ex:  # noqa: BLE001
            _ebp = None; warn(f"EBP(연준) 받기 실패: {str(ex)[:120]}")
        _fr = _fred_api(["NFCI", "ANFCI", "NFCIRISK", "NFCICREDIT", "NFCILEVERAGE", "BAMLH0A0HYM2", "BAMLC0A0CM", "USREC", "DFII10"], 60)
        credit = _cr.credit_sentiment(_ebp, _fr, gpx["Close"])
        if credit:
            print(f"   EBP {credit.get('ebp')} · NFCI {credit.get('nfci', {}).get('now')} ({credit.get('nfci', {}).get('asOf')}) · OAS {credit.get('oas', {}).get('hy')}/{credit.get('oas', {}).get('ig')} · 검증 " + ", ".join(f"{k} AUC {v['auc']} 기준 {v['base']}% 5분위 낙폭 {[q['dd'] for q in v['q']]}" for k, v in credit["tests"].items()))
    except Exception as ex:  # noqa: BLE001
        warn(f"신용 심리 계산 실패: {str(ex)[:160]}")
    try:
        import valuation as _va
        _sh = _va.load_shiller(CACHE / "shiller_ie.xls")
        by_t3 = {s_["ticker"]: s_ for s_ in stocks}
        _mem = [by_t3[c["ticker"]] for c in (sp500_constituents() or []) if c["ticker"] in by_t3]
        valu = _va.valuation(_sh, _mem, (locals().get("_fr") or {}).get("DFII10"))
        if valu:
            print(f"   CAPE {valu['cape']} · ECY {valu['ecy']} · 10년 실질 기대 {valu['model']} · P/E {valu.get('pe')}")
    except Exception as ex:  # noqa: BLE001
        warn(f"밸류에이션 계산 실패: {str(ex)[:160]}")

    print("⑥-0i 연준 위원 스탠스 (Fed Speak)", flush=True)
    fedspeak = None
    try:
        if os.environ.get("FEDSPEAK_ENABLE", "1") != "1":
            raise RuntimeError("일시 중지(빌드 지연 원인 점검 중)")
        import fedspeak as _fs
        import threading as _th
        _res, _dg = {}, _fred_api(["DGS2"], 3).get("DGS2")

        def _run_fs():
            try:
                _res["v"] = _fs.fed_speak(CACHE / "fedspeak.json", (os.environ.get("GEMINI_API_KEY") or "").strip() or None,
                                          os.environ.get("SEC_USER_AGENT") or "AlphaMining research dashboard", _dg, last_closed_session(), warn)
            except Exception as ex_:  # noqa: BLE001
                _res["e"] = ex_
        _t = _th.Thread(target=_run_fs, daemon=True); _t.start(); _t.join(900)   # 최대 15분 — 넘으면 이번 빌드는 건너뜀
        if _t.is_alive():
            warn("연준 위원 스탠스: 15분 안에 끝나지 않아 이번 빌드에서는 건너뜀")
        elif "e" in _res:
            raise _res["e"]
        fedspeak = _res.get("v")
        if fedspeak:
            print(f"   {fedspeak['asOf']}: 위원 {len(fedspeak['cards'])}명 · 지수 {fedspeak['sum']} · 수집 {fedspeak['counts']} · Gemini {fedspeak['gem']}")
    except Exception as ex:  # noqa: BLE001
        warn(f"연준 위원 스탠스 계산 실패: {str(ex)[:160]}")

    print("⑥-1 Macro Market")
    try:
        mac = macro_block(5)
        if mac:
            dump(out / "macro.json", mac)
            print("::notice title=MacroMarket::" + json.dumps({x["key"]: [x.get("asOf"), x.get("last"), x.get("source")] for x in mac["items"] if x["key"] in ("SOFR", "IORB", "SOFRIORB") or x.get("last") is None}, ensure_ascii=False))
    except Exception as ex:  # noqa: BLE001
        warn(f"Macro Market 수집 실패: {ex}")

    print("⑥-1b Macro Indices (미국 경제지표)")
    try:
        import macro_ind as _mi
        mi = _mi.macro_indices(warn)
        if mi:
            dump(out / "macro_indices.json", mi)
            _flat = [x for g in mi["groups"] for it in g["items"] for x in [it] + it.get("children", [])]
            print("::notice title=MacroIndices::" + json.dumps({"ok": sum(1 for x in _flat if x.get("last") is not None), "total": len(_flat),
                  "missing": [f'{x["src"]}:{x["sid"]}' for x in _flat if x.get("last") is None], "eia": mi.get("eiaSource"),
                  "latest": {x["key"]: [x.get("asOf"), x.get("last")] for x in _flat if x["key"] in ("CPI", "SUPER_CPI", "SUPER_PPI", "CRUDE", "NATGAS", "M2", "TGA")}}, ensure_ascii=False))
    except Exception as ex:  # noqa: BLE001
        warn(f"Macro Indices 수집 실패: {ex}")

    print("⑥-1e EPS 추정치 기록 (07-2 기업 · Yahoo 컨센서스 → D1)")
    try:
        import estimates as _est
        er = _est.run(last_closed_session(), warn)
        if er and os.environ.get("GITHUB_ACTIONS"):
            print("::notice title=EstHist::" + json.dumps(er, ensure_ascii=False, default=str))
    except Exception as ex:  # noqa: BLE001
        warn(f"EPS 추정치 기록 실패: {str(ex)[:150]}")
    print("⑥-1d 기준금리 선물 (FOMC 회의별 확률)")
    try:
        import fedwatch as _fw
        zs = _fw.zq_symbols(dt.date.today())
        zpx = download_prices(list(zs.values()), 1, equity=False)
        _ff = _fred_api(["EFFR", "DFEDTARL", "DFEDTARU"])
        # 목표범위 상·하단 중 하나만 받았으면 25bp 폭으로 나머지를 채움(2008-12 이후 범위 폭은 항상 25bp)
        if "DFEDTARU" in _ff and "DFEDTARL" not in _ff:
            _ff["DFEDTARL"] = _ff["DFEDTARU"] - 0.25; warn("기준금리 선물: DFEDTARL 대신 상단 − 0.25%p 사용")
        if "DFEDTARL" in _ff and "DFEDTARU" not in _ff:
            _ff["DFEDTARU"] = _ff["DFEDTARL"] + 0.25; warn("기준금리 선물: DFEDTARU 대신 하단 + 0.25%p 사용")
        fw = _fw.fed_watch(zpx, _ff)
        fw_cache = CACHE / "fedwatch_last.json"
        if fw:
            dump(out / "fedwatch.json", fw)
            fw_cache.parent.mkdir(parents=True, exist_ok=True); fw_cache.write_text(json.dumps(fw, ensure_ascii=False, default=str))
            nx = fw["snap"]["now"]["meetings"][0]
            print("::notice title=FedWatch::" + json.dumps({"asOf": fw["asOf"], "range": [fw["lo"], fw["hi"]], "effr": fw["effr"], "nFut": len(fw["futures"]),
                  "next": {k: nx[k] for k in ("date", "pCut", "pHold", "pHike", "end")}, "snaps": list(fw["snap"])}, ensure_ascii=False))
        else:
            warn("기준금리 선물: 계산 불가(선물 시세 또는 FRED 금리 없음)")
            if fw_cache.exists():   # 화면이 비지 않도록 직전 성공본을 '이전 데이터' 표시와 함께 사용
                prev = json.loads(fw_cache.read_text()); prev["stale"] = True
                dump(out / "fedwatch.json", prev); warn(f"기준금리 선물: 직전 데이터({prev.get('asOf')}) 사용")
    except Exception as ex:  # noqa: BLE001
        warn(f"기준금리 선물 계산 실패: {ex}")

    print("⑥-1c 대만 월매출")
    try:
        import twrev as _tw
        tw = _tw.taiwan_revenue(warn)
        if tw:
            dump(out / "twrev.json", tw)
            print("::notice title=TaiwanRevenue::" + json.dumps({"latest": tw.get("latest"), "mopsBlocked": tw.get("mopsBlocked"),
                  "n": sum(1 for c in tw["companies"] if c["hist"]), "months": max((len(c["hist"]) for c in tw["companies"]), default=0)}, ensure_ascii=False))
    except Exception as ex:  # noqa: BLE001
        warn(f"대만 월매출 수집 실패: {ex}")

    print("⑥-2 최적 포트폴리오")
    opt = optimal_portfolios(prices, [s_ for s_ in stocks if not s_.get("userAdded")], prices["^GSPC"]["Close"]) if "^GSPC" in prices else None
    if opt:
        print("   " + ", ".join(f"{k}: {v['n']}종목 {v['ret']}%" for k, v in opt["windows"].items()))

    print("⑦ 뉴스 한국어 번역")
    import re as _re
    em = _re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", ua or "")
    tr = KoTranslator(em.group(0) if em else None, (os.environ.get("GEMINI_API_KEY") or "").strip() or None)
    mover_news = [r_["news"] for r_ in ((movers or {}).get("gainers", []) + (movers or {}).get("losers", [])) if r_.get("news")]
    texts = [n_["headline"] for n_ in market_news + mover_news] + [n_["summary"] for n_ in market_news if n_.get("summary")]
    ko = tr.translate(texts)
    for n_ in market_news + mover_news:
        n_["headlineKo"] = ko.get(n_["headline"])
        if n_.get("summary"):
            n_["summaryKo"] = ko.get(n_["summary"])
    comp_files = [out / "fin" / f"{s_['file']}.json" for s_ in stocks[:int(cfg.get("news_translate_top", 80))]]
    comp_files = [fp for fp in comp_files if fp.exists()]
    if tr.gkey:   # Gemini 키가 있으면 전 종목 번역
        comp_files = [fp for fp in (out / "fin" / f"{s_['file']}.json" for s_ in stocks) if fp.exists()]
    cn_texts = []
    for fp in comp_files:
        try:
            cn_texts += [n_["headline"] for n_ in json.loads(fp.read_text()).get("news", [])]
        except Exception:  # noqa: BLE001
            pass
    if cn_texts:
        ko2 = tr.translate(cn_texts)
        for fp in comp_files:
            try:
                d_ = json.loads(fp.read_text())
                if d_.get("news"):
                    for n_ in d_["news"]:
                        n_["headlineKo"] = ko2.get(n_["headline"])
                    dump(fp, d_)
            except Exception:  # noqa: BLE001
                pass
    if etf_res:   # ETF 설명 한국어(번역 결과는 캐시돼 처음 한 번만 호출)
        try:
            ko3 = tr.translate([x["summary"] for x in etf_res["items"] if x.get("summary")])
            for x in etf_res["items"]:
                if x.get("summary"):
                    x["summaryKo"] = ko3.get(x["summary"])
            dump(out / "etf.json", etf_res)
        except Exception as ex:  # noqa: BLE001
            warn(f"ETF 설명 번역 실패: {str(ex)[:120]}")
    tr.save()
    big_news = []
    for s_ in stocks[:15]:
        fp = out / "fin" / f"{s_['file']}.json"
        try:
            nn = json.loads(fp.read_text()).get("news") or []
            if nn:
                big_news.append({"티커": s_["ticker"], "1D": s_.get("r1D"), "뉴스": [n_["headline"] for n_ in nn[:2]]})
        except Exception:  # noqa: BLE001
            pass
    brief = market_brief(tr.gkey, benchmarks, sectors, movers, market_news_all or market_news, fg, stocks, big_news)
    n_ok = sum(1 for n_ in market_news + mover_news if n_.get("headlineKo"))
    print(f"   번역: {tr.provider or '없음'} · 대체 AI {tr.fb_n}건({tr.fb.summary()}) · 시간 초과로 미룬 {tr.skipped}건 · 메인 헤드라인 {n_ok}/{len(market_news) + len(mover_news)} · MyMemory {tr.chars}자")

    now = dt.datetime.now(dt.timezone.utc)
    dump(out / "summary.json", {
        "meta": {
            "generatedAt": now.isoformat(), "generatedAtKST": now.astimezone(KST).strftime("%Y-%m-%d %H:%M KST"),
            "priceAsOf": max((s.get("priceAsOf") or "" for s in stocks), default=None),
            "universe": source, "universeSize": len(stocks),
            "etfTickers": [x["t"] for x in (etf_res or {}).get("items", []) if x.get("px") is not None],
            "sources": {"prices": "Yahoo Finance 일별 종가(분할 반영·배당 미반영)", "financials": "SEC EDGAR XBRL (GAAP)",
                        "universe": source, "fwdPe": "Yahoo 컨센서스", "news": "Finnhub" if fh_key else None,
                        "movers": movers["source"] if movers else None,
                        "translation": tr.provider, "fearGreed": "AlphaMining 자체 계산(CNN 방법론 근사)" if fg else None},
            "warnings": WARNINGS[:200],
        },
        "defaultPortfolio": cfg.get("default_portfolio", []),
        "benchmarks": benchmarks, "stocks": stocks, "movers": movers,
        "news": {"market": market_news}, "fearGreed": fg,
        "sp500Members": [[c["ticker"], c.get("sector") or "", c.get("sub") or ""] for c in (sp500_constituents() or [])], "sectors": sectors, "optimal": opt, "brief": brief, "riskRegime": regime, "timing": timing, "cta": cta, "adr": adr, "gamma": gamma, "vrp": vrp, "jumpRegime": jumpr, "shortInt": shortint, "recession": recession, "flowCal": flowc, "avgCorr": avgc, "epsRev": epsr, "credit": credit, "valuation": valu, "fedSpeak": fedspeak, "ndx100Members": ndx100_constituents(),
    })
    print(f"완료 → {out} ({len(stocks)}종목, 경고 {len(WARNINGS)}건)")


if __name__ == "__main__":
    main()
