"""02-3 ETF Monitoring — ETF 가격(10년, 매일 누적)·보수·AUM·Passive/Active·Top10 구성종목.

가격: Yahoo Finance 일별 종가(분할 반영, 분배금 미반영). 처음 한 번 10년치를 받아 .cache/etf/px.json에 보관하고,
      이후에는 최근 1년치만 받아 겹치는 날짜는 새 값으로 덮고 새 날짜를 덧붙인다(데이터가 계속 쌓임).
      겹치는 구간에서 기존 값과 1% 넘게 어긋나면(분할 등) 그 ETF만 10년치를 다시 받는다.
정보: Yahoo quoteSummary(yfinance) — 총보수(net expense ratio), 순자산(AUM), 상장일, 운용사, 펀드 설명, Top10 보유 종목.
      하루 한 번 갱신, 실패하면 직전 값 유지.
Passive/Active: ① SEC N-CEN 보고서의 지수펀드(Index Fund) 여부 → ② 없으면 수동 지정(OVERRIDE) →
      ③ 펀드 설명에 '액티브 운용'이 있으면 Active, 추종 지수(index)가 있으면 Passive, 둘 다 없으면(벤치마크 없음) Active.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

OVERRIDE = {   # 설명 문구로 판정이 어려운 경우: 공시 기준 운용 방식
    "DFAE": "Active", "AVEM": "Active", "ARKK": "Active", "ARKG": "Active", "ARKQ": "Active",
    "MSOS": "Active", "YOLO": "Active", "LAZR": "Active", "DISK": "Active", "NASA": "Active",
    "DIA": "Passive", "SLV": "Passive",
}
BENCH = {"DIA": "Dow Jones Industrial Average", "SLV": "은 현물 가격 (LBMA Silver Price)"}
YEARS = 10


def _ser(rec: dict) -> pd.Series:
    return pd.Series(rec["c"], index=pd.to_datetime(rec["d"]), dtype=float)


def _rec(s: pd.Series) -> dict:
    s = s[~s.index.duplicated(keep="last")].sort_index().dropna()
    return {"d": [x.strftime("%Y-%m-%d") for x in s.index], "c": [round(float(v), 4) for v in s.values]}


def update_prices(tickers: list[str], download_prices, cache: Path, warn) -> dict[str, pd.Series]:
    fp = cache / "etf" / "px.json"
    old = json.loads(fp.read_text()) if fp.exists() else {}
    now = pd.Timestamp(dt.date.today())
    full = [t for t in tickers if t not in old or not old[t].get("d") or (now - pd.Timestamp(old[t]["d"][-1])).days > 200]
    inc = [t for t in tickers if t not in full]
    got: dict[str, pd.Series] = {}
    if inc:
        px = download_prices(inc, 1)
        redo = []
        for t in inc:
            df = px.get(t)
            if df is None or not len(df):
                got[t] = _ser(old[t])
                continue
            o, n = _ser(old[t]), df["Close"].astype(float)
            ov = o.index.intersection(n.index)
            if len(ov) and float(((n[ov] / o[ov]) - 1).abs().median()) > 0.01:
                redo.append(t)   # 분할 등으로 과거 가격 기준이 바뀜 → 10년치 다시
                continue
            got[t] = pd.concat([o[o.index < n.index[0]], n])
        full += redo
        if redo:
            print(f"   가격 기준 변경(분할 등) → 10년치 재수집: {', '.join(redo)}")
    if full:
        px = download_prices(full, YEARS)
        for t in full:
            df = px.get(t)
            if df is not None and len(df):
                got[t] = df["Close"].astype(float)
            elif t in old:
                got[t] = _ser(old[t])
    miss = [t for t in tickers if t not in got]
    if miss:
        warn(f"ETF 가격 없음: {', '.join(miss)}")
    (cache / "etf").mkdir(parents=True, exist_ok=True)
    keep = {**old, **{t: _rec(s) for t, s in got.items()}}
    fp.write_text(json.dumps(keep, separators=(",", ":")))
    print(f"   가격: 10년치 수집 {len(full)}개 · 증분 갱신 {len(inc) - len([t for t in full if t in inc])}개 · 누락 {len(miss)}개")
    return {t: _rec_to(s) for t, s in got.items()}


def _rec_to(s: pd.Series) -> pd.Series:
    return s[~s.index.duplicated(keep="last")].sort_index().dropna()


def _fetch_meta(t: str) -> dict | None:
    import yfinance as yf
    try:
        tk = yf.Ticker(t)
        i = tk.info or {}
        if i.get("quoteType") not in ("ETF", "MUTUALFUND"):
            return None
        m = {
            "name": i.get("longName") or i.get("shortName"), "family": i.get("fundFamily"),
            "aum": i.get("totalAssets") or i.get("netAssets"),
            "fee": i.get("netExpenseRatio") if i.get("netExpenseRatio") is not None else
                   (i.get("annualReportExpenseRatio") * 100 if i.get("annualReportExpenseRatio") is not None else None),
            "inception": dt.datetime.utcfromtimestamp(i["fundInceptionDate"]).strftime("%Y-%m-%d") if i.get("fundInceptionDate") else None,
            "category": i.get("category"), "summary": i.get("longBusinessSummary") or "",
            "yield": i.get("yield") or i.get("dividendYield"),
        }
        try:
            th = tk.funds_data.top_holdings
            if th is not None and len(th):
                m["top"] = [[str(ix), str(r.get("Name") or ""), round(float(r.get("Holding Percent") or 0) * 100, 2)] for ix, r in th.head(10).iterrows()]
        except Exception:  # noqa: BLE001
            pass
        m["ts"] = time.time()
        return m
    except Exception:  # noqa: BLE001
        return None


def update_meta(tickers: list[str], cache: Path, warn, max_age_h: float = 20) -> dict:
    fp = cache / "etf" / "meta.json"
    meta = json.loads(fp.read_text()) if fp.exists() else {}
    todo = [t for t in tickers if time.time() - (meta.get(t) or {}).get("ts", 0) > max_age_h * 3600]
    ok = 0
    if todo:
        with ThreadPoolExecutor(4) as ex:
            for t, m in zip(todo, ex.map(_fetch_meta, todo)):
                if m:
                    if not m.get("top") and (meta.get(t) or {}).get("top"):
                        m["top"], m["topStale"] = meta[t]["top"], True
                    meta[t] = m
                    ok += 1
    fail = len(todo) - ok
    if fail:
        warn(f"ETF 정보 갱신 실패 {fail}/{len(todo)}개(직전 값 유지)")
    (cache / "etf").mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps(meta, ensure_ascii=False))
    print(f"   정보: 갱신 {ok}/{len(todo)}개 (나머지는 {max_age_h:.0f}시간 이내 값 사용)")
    return meta


def ncen_index_flags(tickers: list[str], sec, cache: Path, warn) -> dict[str, bool]:
    """SEC N-CEN(연간 운용 보고서) 기준 지수펀드 여부. 시리즈별 <indexFundInfo fundType="Index Fund">가 있으면 지수 추종(Passive).
    티커→시리즈 ID는 SEC company_tickers_mf.json. UIT(SPY·DIA)·상품신탁(SLV)·최근 상장(아직 N-CEN 미제출)은 결과 없음."""
    if sec is None:
        return {}
    out: dict[str, bool] = {}
    try:
        mf = sec.get_json("https://www.sec.gov/files/company_tickers_mf.json", "etf/company_tickers_mf.json", 24 * 7)
        f = mf["fields"]
        sym = {}
        for r in mf["data"]:
            d = dict(zip(f, r))
            sym.setdefault(str(d["symbol"]).upper(), d)
        want = {t: sym[t] for t in tickers if t in sym}
        ndir = cache / "etf" / "ncen"
        ndir.mkdir(parents=True, exist_ok=True)
        for cik in sorted({d["cik"] for d in want.values()}):
            try:
                sub = sec.get_json(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json", f"sub/{cik}.json", 20)
                rc = sub["filings"]["recent"]
                idx = [i for i, fm in enumerate(rc["form"]) if fm in ("N-CEN", "N-CEN/A")]
                if not idx:
                    continue
                acc = rc["accessionNumber"][idx[0]].replace("-", "")
                fp = ndir / f"{acc}.json"
                if fp.exists():
                    flags = json.loads(fp.read_text())
                else:
                    time.sleep(0.15)
                    r = sec.s.get(f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/primary_doc.xml", timeout=120)
                    r.raise_for_status()
                    flags = {}
                    for blk in re.findall(r"<managementInvestmentQuestion>(.*?)</managementInvestmentQuestion>", r.text, re.S):
                        m = re.search(r"<mgmtInvSeriesId>(S\d+)</mgmtInvSeriesId>", blk)
                        if m:
                            flags[m.group(1)] = bool(re.search(r'<indexFundInfo[^>]*fundType="Index Fund"', blk))
                    fp.write_text(json.dumps(flags))
                for t, d in want.items():
                    if d["cik"] == cik and d.get("seriesId") in flags:
                        out[t] = flags[d["seriesId"]]
            except Exception as ex:  # noqa: BLE001
                warn(f"N-CEN 조회 실패 CIK {cik}: {str(ex)[:80]}")
        print(f"   N-CEN 지수펀드 판정: {len(out)}/{len(tickers)}개 (지수 추종 {sum(out.values())} · 비지수 {len(out) - sum(out.values())})")
    except Exception as ex:  # noqa: BLE001
        warn(f"N-CEN 판정 실패(펀드 설명으로 대체): {str(ex)[:100]}")
    return out


_IDX = re.compile(r"((?:[A-Z0-9][\w&®™.'’\-]*\s){1,12}Index)(?:SM|®|™)?")


def classify(t: str, summary: str, ncen: bool | None = None) -> tuple[str, str | None, str]:
    s = summary or ""
    bench = None
    for m in _IDX.finditer(s):
        cand = m.group(1).strip()
        if cand.split()[0] in ("The", "This", "Each", "Such", "Underlying", "An", "A") or len(cand.split()) < 2:
            cand = " ".join(cand.split()[1:])
        if len(cand.split()) >= 2 and not cand.lower().startswith(("underlying", "index")):
            bench = cand
            break
    src = "펀드 설명"
    if ncen is not None:
        typ, src = ("Passive" if ncen else "Active"), "SEC N-CEN"
    elif t in OVERRIDE:
        typ, src = OVERRIDE[t], "수동 지정"
    elif re.search(r"not\s+actively[\s-]+managed", s, re.I):
        typ = "Passive"
    elif re.search(r"actively[\s-]+managed", s, re.I):
        typ = "Active"
    elif re.search(r"\bindex\b", s, re.I):
        typ = "Passive"
    else:
        typ = "Active"
    bench = BENCH.get(t, bench)
    if typ == "Active":
        bench = None
    return typ, bench, src


def _ret(s: pd.Series, off) -> float | None:
    last_d = s.index[-1]
    st = pd.Timestamp(last_d.year - 1, 12, 31) if off == "YTD" else last_d - off
    if st < s.index[0] - pd.Timedelta(days=5):
        return None
    p0 = s[s.index <= st]
    if not len(p0):
        return None
    return round((float(s.iloc[-1]) / float(p0.iloc[-1]) - 1) * 100, 2)


def build(universe: list[dict], download_prices, out: Path, cache: Path, warn, dump, sec=None) -> dict | None:
    tickers = [u["t"] for u in universe]
    px = update_prices(tickers, download_prices, cache, warn)
    meta = update_meta(tickers, cache, warn)
    ncen = ncen_index_flags(tickers, sec, cache, warn)
    (out / "etf").mkdir(parents=True, exist_ok=True)
    items = []
    offs = {"r1W": pd.DateOffset(weeks=1), "r1M": pd.DateOffset(months=1), "r3M": pd.DateOffset(months=3),
            "r6M": pd.DateOffset(months=6), "rYTD": "YTD", "r1Y": pd.DateOffset(years=1), "r3Y": pd.DateOffset(years=3),
            "r5Y": pd.DateOffset(years=5), "r10Y": pd.DateOffset(years=10)}
    asof = None
    for u in universe:
        t = u["t"]
        s = px.get(t)
        m = meta.get(t) or {}
        typ, bench, tsrc = classify(t, m.get("summary", ""), ncen.get(t))
        it = {**u, "name": m.get("name"), "family": m.get("family"), "aum": m.get("aum"), "fee": m.get("fee"),
              "inception": m.get("inception"), "ycat": m.get("category"), "type": typ, "typeSrc": tsrc, "bench": bench,
              "top": m.get("top"), "topStale": m.get("topStale"), "summary": m.get("summary"), "yield": m.get("yield")}
        if s is not None and len(s) > 1:
            last = float(s.iloc[-1])
            y1 = s[s.index > s.index[-1] - pd.DateOffset(years=1)]
            it.update({"px": round(last, 2), "asOf": s.index[-1].strftime("%Y-%m-%d"), "first": s.index[0].strftime("%Y-%m-%d"),
                       "r1D": round((last / float(s.iloc[-2]) - 1) * 100, 2),
                       **{k: _ret(s, v) for k, v in offs.items()},
                       "hi52": round(float(y1.max()), 2), "dd52": round((last / float(y1.max()) - 1) * 100, 2),
                       "vol1Y": round(float(y1.pct_change().std() * (252 ** 0.5) * 100), 1) if len(y1) > 20 else None})
            asof = max(asof or "", it["asOf"])
            dump(out / "etf" / f"{t}.json", {"t": t, **_rec(s)})
        items.append(it)
    n_px = sum(1 for x in items if x.get("px") is not None)
    print(f"   {n_px}/{len(items)}개 가격 · Passive {sum(x['type'] == 'Passive' for x in items)} / Active {sum(x['type'] == 'Active' for x in items)}"
          f" · 보수 {sum(x['fee'] is not None for x in items)} · AUM {sum(x['aum'] is not None for x in items)} · Top10 {sum(bool(x['top']) for x in items)}")
    return {"asOf": asof, "generatedAt": dt.datetime.utcnow().isoformat() + "Z", "items": items,
            "source": "가격: Yahoo Finance 일별 종가(분할 반영·분배금 미반영) · 보수·AUM·Top10·설명: Yahoo Finance 펀드 정보"}
