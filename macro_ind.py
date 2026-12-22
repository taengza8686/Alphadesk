"""01-6 Macro Indices — 미국 경제지표 (FRED 공식 시계열 + EIA 주간 재고).

지표마다 최신값·전기 대비(MoM/QoQ/WoW)·전년 대비(YoY)를 계산하고, 하위항목(children)을 함께 내보낸다.
kind
  idx    : 수준값, 변화 = % (전기 대비 %, 전년 대비 %)
  gdp    : 실질 GDP 수준, 전기 대비 = 연율 % ((1+q)^4−1), 전년 대비 %
  jobs   : 고용자 수(천 명), 전기 대비 = 증감(천 명), 전년 대비 %
  rate   : 이미 % 단위인 비율(실업률·저축률·가동률 등), 변화 = %p
  pts    : 지수 포인트(심리지수 등), 변화 = 포인트 차이
  amount : 금액 잔고(TGA 등), 변화 = 같은 단위 증감
  stock  : 재고(원유·가스), 전기 대비 = 증감, 전년 대비 = %
"""
from __future__ import annotations

import datetime as dt
import io
import os
import time

import pandas as pd
import requests

# key, 이름, FRED/EIA 시리즈, 주기(M/Q/W), kind, 단위, 소수점, 배율, 하위항목[(key, 이름, 시리즈, kind, 단위, 소수점, 배율)]
C = lambda *a: a  # noqa: E731
INDICATORS = [
    ("성장", [
        ("GDP", "실질 GDP", "GDPC1", "Q", "gdp", "$B (2017년 연쇄)", 0, 1, [
            C("GDP_N", "명목 GDP", "GDP", "idx", "$B", 0, 1),
            C("GDP_C_PCE", "기여도: 개인소비", "DPCERY2Q224SBEA", "rate", "%p", 2, 1),
            C("GDP_C_INV", "기여도: 민간투자", "A006RY2Q224SBEA", "rate", "%p", 2, 1),
            C("GDP_C_GOV", "기여도: 정부지출", "A822RY2Q224SBEA", "rate", "%p", 2, 1),
            C("GDP_C_NX", "기여도: 순수출", "A019RY2Q224SBEA", "rate", "%p", 2, 1),
            C("GDP_PCE", "실질 개인소비", "PCECC96", "gdp", "$B", 0, 1),
            C("GDP_INV", "실질 민간투자", "GPDIC1", "gdp", "$B", 0, 1),
            C("GDP_GOV", "실질 정부지출", "GCEC1", "gdp", "$B", 0, 1),
            C("GDP_EX", "실질 수출", "EXPGSC1", "gdp", "$B", 0, 1),
            C("GDP_IM", "실질 수입", "IMPGSC1", "gdp", "$B", 0, 1),
            C("GDP_DEF", "GDP 디플레이터", "GDPDEF", "gdp", "지수", 2, 1),
        ]),
        ("INDPRO", "산업생산 (Industrial Production)", "INDPRO", "M", "idx", "지수(2017=100)", 2, 1, [
            C("IP_MAN", "제조업", "IPMAN", "idx", "지수", 2, 1),
            C("IP_MINE", "광업", "IPMINE", "idx", "지수", 2, 1),
            C("IP_UTIL", "유틸리티", "IPUTIL", "idx", "지수", 2, 1),
            C("TCU", "설비가동률 (전체)", "TCU", "rate", "%", 1, 1),
            C("MCUMFN", "설비가동률 (제조업)", "MCUMFN", "rate", "%", 1, 1),
        ]),
    ]),
    ("소비·소득", [
        ("RSAFS", "소매판매 (Retail Sales)", "RSAFS", "M", "idx", "$B", 1, 0.001, [
            C("RS_XAUTO", "자동차·부품 제외", "RSFSXMV", "idx", "$B", 1, 0.001),
            C("RS_XFS", "소매업 (외식 제외)", "RSXFS", "idx", "$B", 1, 0.001),
            C("RS_NONSTORE", "무점포(온라인 등)", "RSNSR", "idx", "$B", 1, 0.001),
            C("RS_FOOD", "음식점·주점", "RSFSDP", "idx", "$B", 1, 0.001),
            C("RS_GAS", "주유소", "RSGASS", "idx", "$B", 1, 0.001),
        ]),
        ("PCE", "개인소비지출 (PCE, 명목)", "PCE", "M", "idx", "$B (연율)", 1, 1, [
            C("PCE_REAL", "실질 개인소비지출", "PCEC96", "idx", "$B", 1, 1),
            C("PCE_DUR", "내구재", "PCEDG", "idx", "$B", 1, 1),
            C("PCE_NDUR", "비내구재", "PCEND", "idx", "$B", 1, 1),
            C("PCE_SVC", "서비스", "PCES", "idx", "$B", 1, 1),
        ]),
        ("PI", "개인소득 (Personal Income)", "PI", "M", "idx", "$B (연율)", 1, 1, [
            C("PI_WAGE", "임금·급여", "A576RC1", "idx", "$B", 1, 1),
            C("DSPI", "가처분소득 (명목)", "DSPI", "idx", "$B", 1, 1),
            C("DSPIC96", "가처분소득 (실질)", "DSPIC96", "idx", "$B", 1, 1),
            C("PSAVERT", "개인저축률", "PSAVERT", "rate", "%", 1, 1),
        ]),
        ("UMCSENT", "미시간대 소비자심리지수", "UMCSENT", "M", "pts", "지수(1966Q1=100)", 1, 1, [
            C("MICH", "1년 기대인플레이션 (미시간대)", "MICH", "rate", "%", 1, 1),
        ]),
    ]),
    ("물가", [
        ("PCEPI", "PCE 물가지수", "PCEPI", "M", "idx", "지수(2017=100)", 3, 1, [
            C("PCE_GOODS_P", "상품 물가", "DGDSRG3M086SBEA", "idx", "지수", 3, 1),
            C("PCE_SVC_P", "서비스 물가", "DSERRG3M086SBEA", "idx", "지수", 3, 1),
        ]),
        ("CORE_PCE", "근원 PCE (Core PCE, 식품·에너지 제외)", "PCEPILFE", "M", "idx", "지수(2017=100)", 3, 1, []),
        ("SUPER_PCE", "슈퍼코어 PCE (에너지·주거 제외 서비스)", "IA001260M", "M", "idx", "지수(2017=100)", 3, 1, []),
        ("CPI", "소비자물가지수 (CPI)", "CPIAUCSL", "M", "idx", "지수(1982-84=100)", 3, 1, [
            C("CPI_FOOD", "식품", "CPIUFDSL", "idx", "지수", 3, 1),
            C("CPI_ENERGY", "에너지", "CPIENGSL", "idx", "지수", 3, 1),
            C("CPI_SHELTER", "주거비", "CUSR0000SAH1", "idx", "지수", 3, 1),
            C("CPI_CGOODS", "근원 상품", "CUSR0000SACL1E", "idx", "지수", 3, 1),
            C("CPI_CSVC", "근원 서비스 (에너지 제외 서비스)", "CUSR0000SASLE", "idx", "지수", 3, 1),
        ]),
        ("CORE_CPI", "근원 CPI (Core CPI, 식품·에너지 제외)", "CPILFESL", "M", "idx", "지수(1982-84=100)", 3, 1, []),
        ("SUPER_CPI", "슈퍼코어 CPI 근사 (주거 임대료 제외 서비스)", "CUSR0000SASL2RS", "M", "idx", "지수(1982-84=100)", 3, 1, []),
        ("PPI", "생산자물가지수 (PPI 최종수요)", "PPIFIS", "M", "idx", "지수(2009.11=100)", 3, 1, [
            C("PPI_GOODS", "최종수요 상품", "PPIFDG", "idx", "지수", 3, 1),
            C("PPI_SVC", "최종수요 서비스", "PPIDSS", "idx", "지수", 3, 1),
        ]),
        ("CORE_PPI", "근원 PPI (Core PPI, 식품·에너지 제외)", "PPIFES", "M", "idx", "지수(2010.4=100)", 3, 1, []),
        ("SUPER_PPI", "슈퍼코어 PPI (식품·에너지·무역서비스 제외)", "WPSFD49116", "M", "idx", "지수(2013.8=100)", 3, 1, []),
    ]),
    ("고용", [
        ("NFP", "비농업 고용 (NFP)", "PAYEMS", "M", "jobs", "천 명", 0, 1, [
            C("NFP_PRIV", "민간 고용", "USPRIV", "jobs", "천 명", 0, 1),
            C("NFP_MAN", "제조업 고용", "MANEMP", "jobs", "천 명", 0, 1),
            C("NFP_GOV", "정부 고용", "USGOVT", "jobs", "천 명", 0, 1),
            C("UNRATE", "실업률", "UNRATE", "rate", "%", 1, 1),
            C("U6RATE", "U-6 실업률 (광의)", "U6RATE", "rate", "%", 1, 1),
            C("CIVPART", "경제활동참가율", "CIVPART", "rate", "%", 1, 1),
            C("AHE", "시간당 평균임금 (민간)", "CES0500000003", "idx", "$", 2, 1),
            C("AWH", "주당 평균 근로시간 (민간)", "AWHAETP", "pts", "시간", 1, 1),
        ]),
        ("ADP", "ADP 민간 고용", "ADPMNUSNERSA", "M", "jobs", "천 명", 0, 0.001, []),
        # ADP 주간: FRED 주간 고용 수준(ADPWNUSNERSA)으로 NER Pulse와 같은 방식(최근 4주 주간 증감의 평균)을 계산
        ("ADPW", "ADP 주간 고용 (4주 평균 주간 증감, NER Pulse 방식)", "ADPWNUSNERSA|pulse", "W", "amount", "천 명/주", 1, 0.001, [
            C("ADPW_LVL", "ADP 주간 민간 고용 수준", "ADPWNUSNERSA", "jobs", "천 명", 0, 0.001),
        ]),
        ("ICSA", "신규 실업수당 청구 (주간)", "ICSA", "W", "jobs", "천 건", 0, 0.001, [
            C("IC4WSA", "신규 청구 4주 평균", "IC4WSA", "jobs", "천 건", 0, 0.001),
            C("CCSA", "계속 청구", "CCSA", "jobs", "천 건", 0, 0.001),
        ]),
    ]),
    ("주택", [
        ("HSN1F", "신규주택판매 (New Home Sales)", "HSN1F", "M", "idx", "천 채 (연율)", 0, 1, [
            C("MSPNHSUS", "신규주택 중간가격", "MSPNHSUS", "idx", "$", 0, 1),
            C("MSACSR", "신규주택 재고 (개월분)", "MSACSR", "pts", "개월", 1, 1),
        ]),
        ("EXHOSLUSM495S", "기존주택판매 (Existing Home Sales)", "EXHOSLUSM495S", "M", "idx", "천 채 (연율)", 0, 0.001, [
            C("HOSMEDUSM052N", "기존주택 중간가격", "HOSMEDUSM052N", "idx", "$", 0, 1),
        ]),
    ]),
    ("유동성", [
        ("M2", "M2 통화량", "M2SL", "M", "idx", "$B", 1, 1, []),
        ("TGA", "TGA 잔고 (재무부 일반계정, 주평균)", "WTREGEN", "W", "amount", "$B", 1, 0.001, []),
    ]),
    ("에너지 재고 (EIA 주간)", [
        ("CRUDE", "상업용 원유 재고 (SPR 제외)", "EIA:WCESTUS1", "W", "stock", "백만 배럴", 1, 0.001, [
            C("CUSHING", "쿠싱(오클라호마) 원유 재고", "EIA:W_EPC0_SAX_YCUOK_MBBL", "stock", "백만 배럴", 1, 0.001),
            C("SPR", "전략비축유 (SPR)", "EIA:WCSSTUS1", "stock", "백만 배럴", 1, 0.001),
            C("GASOLINE", "휘발유 재고", "EIA:WGTSTUS1", "stock", "백만 배럴", 1, 0.001),
            C("DISTILLATE", "정제유(디젤·난방유) 재고", "EIA:WDISTUS1", "stock", "백만 배럴", 1, 0.001),
        ]),
        ("NATGAS", "천연가스 저장량 (하위 48개주)", "EIA:NW2_EPG0_SWO_R48_BCF", "W", "stock", "Bcf", 0, 1, []),
    ]),
]

YEARS = 31   # 01-6 차트 최대 30년
UA = {"User-Agent": "AlphaMining/1.0 (personal dashboard)"}


def _fred(sid: str, key: str, warn) -> pd.Series | None:
    start = (dt.date.today() - dt.timedelta(days=365 * YEARS)).isoformat()
    for att in range(3):
        try:
            r = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=(10, 60),
                             params={"series_id": sid, "api_key": key, "file_type": "json", "observation_start": start})
            if r.status_code == 429:
                time.sleep(5 * (att + 1)); continue
            r.raise_for_status()
            obs = r.json().get("observations", [])
            s = pd.Series({pd.Timestamp(o["date"]): pd.to_numeric(o["value"], errors="coerce") for o in obs}).dropna().sort_index()
            return s if len(s) else None
        except Exception as ex:  # noqa: BLE001
            if att == 2:
                warn(f"FRED {sid} 실패: {str(ex)[:80]}")
            time.sleep(1.5)
    return None


def _eia(sid: str, warn) -> pd.Series | None:
    """EIA 주간 시계열: EIA_API_KEY가 있으면 API v2, 없으면 EIA 공개 과거자료 XLS(dnav hist_xls)."""
    key = (os.environ.get("EIA_API_KEY") or "").strip()
    start = (dt.date.today() - dt.timedelta(days=365 * YEARS)).isoformat()
    if key:
        try:
            r = requests.get(f"https://api.eia.gov/v2/seriesid/PET.{sid}.W" if not sid.startswith("NW2") else f"https://api.eia.gov/v2/seriesid/NG.{sid}.W",
                             params={"api_key": key, "start": start, "length": 5000}, timeout=(10, 60))
            r.raise_for_status()
            rows = r.json().get("response", {}).get("data", [])
            s = pd.Series({pd.Timestamp(x["period"]): pd.to_numeric(x.get("value"), errors="coerce") for x in rows}).dropna().sort_index()
            if len(s):
                return s
        except Exception as ex:  # noqa: BLE001
            warn(f"EIA API {sid} 실패: {str(ex)[:80]} → 공개 XLS 시도")
    area = "ng" if sid.startswith("NW2") else "pet"
    try:
        r = requests.get(f"https://www.eia.gov/dnav/{area}/hist_xls/{sid}w.xls", timeout=(10, 60), headers=UA)
        r.raise_for_status()
        df = pd.read_excel(io.BytesIO(r.content), sheet_name="Data 1", skiprows=2)
        df = df.iloc[:, :2].dropna()
        s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values, index=pd.to_datetime(df.iloc[:, 0])).dropna().sort_index()
        return s[s.index >= pd.Timestamp(start)] if len(s) else None
    except Exception as ex:  # noqa: BLE001
        warn(f"EIA {sid} 실패: {str(ex)[:80]}")
    return None


def _ago(s: pd.Series, i: int, freq: str, years: int = 1):
    """i번째 관측치의 1년 전 값(날짜 기준, 주간은 ±3일 허용)."""
    d = s.index[i] - pd.DateOffset(years=years)
    if freq == "W":
        j = s.index.get_indexer([d], method="nearest")[0]
        return s.iloc[j] if j >= 0 and abs((s.index[j] - d).days) <= 3 else None
    return s.get(d)


def _chg(kind: str, freq: str, s: pd.Series, i: int):
    """(전기 대비, 전년 대비) — i번째 관측치 기준."""
    if i < 1:
        return None, None
    v, p = float(s.iloc[i]), float(s.iloc[i - 1])
    y = _ago(s, i, freq)
    y = None if y is None or pd.isna(y) else float(y)
    if kind in ("rate", "pts"):
        return v - p, (None if y is None else v - y)
    if kind == "amount":
        return v - p, (None if y is None else v - y)
    if kind in ("jobs", "stock"):
        return v - p, (None if not y else (v / y - 1) * 100)
    if kind == "gdp":
        return ((v / p) ** 4 - 1) * 100 if p else None, (None if not y else (v / y - 1) * 100)
    return ((v / p - 1) * 100) if p else None, (None if not y else (v / y - 1) * 100)


def _pack(key, name, sid, freq, kind, unit, dec, scale, warn, cache, fkey):
    sid, _, tf = sid.partition("|")   # "|pulse" = 4주 평균 주간 증감으로 변환
    src = sid.split(":", 1)[1] if sid.startswith("EIA:") else sid
    if sid not in cache:
        cache[sid] = _eia(src, warn) if sid.startswith("EIA:") else (_fred(sid, fkey, warn) if fkey else None)
        time.sleep(0.25)   # FRED 호출 한도(분당 120회) 여유
    s = cache[sid]
    if tf == "pulse" and s is not None:
        s = s[~s.index.duplicated(keep="last")]
        s = ((s - s.shift(4)) / 4).dropna()
    base = {"key": key, "name": name, "sid": src, "src": "EIA" if sid.startswith("EIA:") else "FRED", "freq": freq, "kind": kind, "unit": unit, "dec": dec}
    if s is None or len(s) < 2:
        return dict(base, last=None)
    s = s[~s.index.duplicated(keep="last")] * scale
    n = len(s)
    c1, cy = _chg(kind, freq, s, n - 1)
    p1, py = _chg(kind, freq, s, n - 2)
    hist_c1, hist_cy = [], []
    for i in range(n):
        a, b = _chg(kind, freq, s, i)
        hist_c1.append(None if a is None else round(a, 4)); hist_cy.append(None if b is None else round(b, 4))
    extra = {}
    if freq == "W" and n >= 4:
        extra["avg4"] = round(float(s.iloc[-4:].mean()), dec + 1)
    r = lambda x: None if x is None or pd.isna(x) else round(float(x), 4)  # noqa: E731
    return dict(base, asOf=s.index[-1].strftime("%Y-%m-%d"), last=round(float(s.iloc[-1]), dec + 2), prev=round(float(s.iloc[-2]), dec + 2),
                chg=r(c1), yoy=r(cy), prevChg=r(p1), prevYoy=r(py), **extra,
                hist={"d": [d.strftime("%Y-%m-%d") for d in s.index], "v": [round(float(x), dec + 3) for x in s], "c1": hist_c1, "cy": hist_cy})


def macro_indices(warn) -> dict | None:
    fkey = (os.environ.get("FRED_API_KEY") or "").strip()
    if not fkey:
        warn("Macro Indices: FRED_API_KEY 없음 → FRED 지표 생략")
    cache, groups, ok, tot = {}, [], 0, 0
    for gname, items in INDICATORS:
        out = []
        for key, name, sid, freq, kind, unit, dec, scale, kids in items:
            it = _pack(key, name, sid, freq, kind, unit, dec, scale, warn, cache, fkey)
            it["children"] = [_pack(k, n, s, freq, kd, u, d, sc, warn, cache, fkey) for k, n, s, kd, u, d, sc in kids]
            for x in [it] + it["children"]:
                tot += 1; ok += x.get("last") is not None
            out.append(it)
        groups.append({"name": gname, "items": out})
    print(f"   Macro Indices {ok}/{tot}개 시계열")
    cal = release_calendar(fkey, warn)
    print(f"   경제지표 발표 일정 {len(cal)}건")
    return {"generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "groups": groups, "calendar": cal,
            "eiaSource": "EIA API v2" if os.environ.get("EIA_API_KEY") else "EIA 공개 과거자료(XLS)"}


# 발표 일정: FRED release dates(날짜) + 통상 발표 시각(미 동부, 기관 공지 관행). 미시간대는 FRED 게시가 1개월 늦어 제외.
REL_TIME = {"GDP": ("08:30", "GDP (BEA)"), "PCE": ("08:30", "개인소득·지출·PCE 물가 (BEA)"), "CPI": ("08:30", "CPI (BLS)"), "PPI": ("08:30", "PPI (BLS)"),
            "NFP": ("08:30", "고용보고서 NFP·실업률 (BLS)"), "ICSA": ("08:30", "신규 실업수당 청구 (노동부)"), "RSAFS": ("08:30", "소매판매 (Census)"),
            "ADP": ("08:15", "ADP 민간 고용"), "INDPRO": ("09:15", "산업생산·가동률 (Fed)"), "HSN1F": ("10:00", "신규주택판매 (Census)"),
            "EXHOSLUSM495S": ("10:00", "기존주택판매 (NAR)")}


def release_calendar(fkey: str, warn) -> list:
    if not fkey:
        return []
    sid_of = {it[0]: it[2] for _, items in INDICATORS for it in items}
    start = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    out, seen = [], {}
    for key, (tm, label) in REL_TIME.items():
        sid = sid_of.get(key)
        if not sid:
            continue
        try:
            r = requests.get("https://api.stlouisfed.org/fred/series/release", timeout=(10, 30),
                             params={"series_id": sid, "api_key": fkey, "file_type": "json"})
            rel = (r.json().get("releases") or [{}])[0]
            rid = rel.get("id")
            if not rid:
                continue
            if rid not in seen:
                r2 = requests.get("https://api.stlouisfed.org/fred/release/dates", timeout=(10, 30),
                                  params={"release_id": rid, "api_key": fkey, "file_type": "json", "realtime_start": start, "realtime_end": "9999-12-31",
                                          "include_release_dates_with_no_data": "true", "sort_order": "asc", "limit": 60})
                seen[rid] = [d["date"] for d in r2.json().get("release_dates", [])]
            for d in seen[rid]:
                if d <= (dt.date.today() + dt.timedelta(days=45)).isoformat():
                    out.append({"date": d, "et": tm, "key": key, "name": label, "release": rel.get("name"), "src": "FRED release dates"})
            time.sleep(0.25)
        except Exception as ex:  # noqa: BLE001
            warn(f"발표일정 {key} 실패: {str(ex)[:60]}")
    d0 = dt.date.today() - dt.timedelta(days=7)          # EIA 주간 재고(정례: 수 10:30 원유, 목 10:30 천연가스)
    for i in range(53):
        d = d0 + dt.timedelta(days=i)
        if d.weekday() == 2:
            out.append({"date": d.isoformat(), "et": "10:30", "key": "CRUDE", "name": "EIA 주간 원유 재고", "src": "정례 일정(휴일엔 하루 늦어질 수 있음)"})
        if d.weekday() == 3:
            out.append({"date": d.isoformat(), "et": "10:30", "key": "NATGAS", "name": "EIA 주간 천연가스 저장량", "src": "정례 일정(휴일엔 바뀔 수 있음)"})
    # 같은 날 같은 발표(예: PCE 묶음) 중복 제거
    uniq = {(x["date"], x["name"]): x for x in out}
    return sorted(uniq.values(), key=lambda x: (x["date"], x["et"]))
