"""07-2 기업 분석 기업의 Yahoo 컨센서스(EPS·매출)를 매일 D1(est_hist)에 쌓는다 → 07-2 'EPS 추정치' 차트.

- 기간은 Yahoo 'earningsTrend'의 0q(이번 분기)·+1q(다음 분기)·0y(올해)·+1y(내년). 상대 이름이 아니라
  **회계기간 종료일(endDate)** 로 저장해 분기가 넘어가도 같은 기간의 추이가 이어지게 한다.
- 하루 기준일 = 직전 미국 장 마감일. 같은 날 여러 번 빌드하면 덮어씀.
- 어떤 (티커, 기간)이 처음 보이면 Yahoo가 주는 7·30·60·90일 전 EPS로 과거 점 4개를 채움(src='trend').
- 데이터는 공개 저장소가 아닌 Cloudflare D1(노트 저장소)에만 저장.
"""
from __future__ import annotations

import datetime as dt
import math
import os
import re
import time

import requests

TICK_RE = re.compile(r"\((?=[A-Z0-9.\-]*[A-Z])([A-Z0-9][A-Z0-9.\-]{0,9})(?:\s+(?:US|UN|UW|UQ|LN|JP|KS|HK))?\)\s*$")
SCHEMA = """CREATE TABLE IF NOT EXISTS est_hist (
  ticker TEXT NOT NULL, pend TEXT NOT NULL, d TEXT NOT NULL, label TEXT,
  eps REAL, eps_lo REAL, eps_hi REAL, eps_n INTEGER, rev REAL, rev_lo REAL, rev_hi REAL, rev_n INTEGER,
  up7 INTEGER, up30 INTEGER, dn7 INTEGER, dn30 INTEGER, src TEXT,
  PRIMARY KEY (ticker, pend, d))"""


class D1:
    def __init__(self, tok: str, acc: str):
        self.h = {"Authorization": "Bearer " + tok, "Content-Type": "application/json"}
        self.base = f"https://api.cloudflare.com/client/v4/accounts/{acc}/d1/database"
        r = requests.get(self.base, headers=self.h, params={"name": "alphadesk-notes"}, timeout=30).json()
        db = next((x for x in (r.get("result") or []) if x.get("name") == "alphadesk-notes"), None)
        if not db:
            raise RuntimeError("D1 alphadesk-notes 없음(또는 토큰에 D1 권한 없음)")
        self.url = f"{self.base}/{db['uuid']}/query"

    def q(self, sql: str, params: list | None = None) -> list[dict]:
        for a in range(3):
            r = requests.post(self.url, headers=self.h, json={"sql": sql, "params": params or []}, timeout=60)
            if r.status_code in (429, 500, 502, 503) and a < 2:
                time.sleep(2 + 3 * a); continue
            j = r.json()
            if not j.get("success"):
                raise RuntimeError(str(j.get("errors"))[:200])
            res = j.get("result") or []
            return (res[0].get("results") if res else []) or []
        return []


def _num(x):
    if isinstance(x, dict):
        x = x.get("raw")
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return repr(round(float(v), 6)) if isinstance(v, float) else str(int(v))
    s = str(v)
    if not re.fullmatch(r"[A-Za-z0-9.\-+_:]{1,20}", s):
        raise ValueError("unsafe literal")
    return "'" + s + "'"


def company_tickers(db: D1) -> list[str]:
    rows = db.q("SELECT title FROM nodes WHERE deleted_at IS NULL AND title LIKE '%(%)%'")
    out = []
    for r in rows:
        m = TICK_RE.search((r.get("title") or "").strip())
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def fetch_trend(t: str) -> list[dict]:
    import yfinance as yf
    tk = yf.Ticker(t.replace(".", "-"))
    try:
        mod = tk._analysis._fetch_earnings_trend()          # quoteSummary earningsTrend (endDate 포함)
    except Exception:  # noqa: BLE001
        return []
    return [x for x in (mod or {}).get("trend", []) if x.get("period") in ("0q", "+1q", "0y", "+1y") and x.get("endDate")]


def run(session_day: dt.date, warn=print) -> dict | None:
    tok = (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip()
    acc = (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or "").strip()
    if not tok or not acc:
        print("   EPS 추정치 기록: Cloudflare 키 없음 → 건너뜀")
        return None
    try:
        db = D1(tok, acc)
        db.q(SCHEMA)
        tickers = company_tickers(db)
    except Exception as ex:  # noqa: BLE001
        warn(f"EPS 추정치 기록: D1 연결 실패 — {str(ex)[:120]}")
        return None
    seen = {(r["ticker"], r["pend"]) for r in db.q("SELECT DISTINCT ticker, pend FROM est_hist")}
    day = session_day.isoformat()
    rows, ok, empty = [], 0, []
    for t in tickers:
        tr = fetch_trend(t)
        if not tr:
            empty.append(t); continue
        ok += 1
        for x in tr:
            pend = ("Y:" if x["period"].endswith("y") else "Q:") + str(x["endDate"])[:10]   # 분기·연도 종료일이 같을 수 있어 구분
            ee, re_, et, ev = x.get("earningsEstimate") or {}, x.get("revenueEstimate") or {}, x.get("epsTrend") or {}, x.get("epsRevisions") or {}
            eps = _num(ee.get("avg")) if _num(ee.get("avg")) is not None else _num(et.get("current"))
            rows.append((t, pend, day, x["period"], eps, _num(ee.get("low")), _num(ee.get("high")), _num(ee.get("numberOfAnalysts")),
                         _num(re_.get("avg")), _num(re_.get("low")), _num(re_.get("high")), _num(re_.get("numberOfAnalysts")),
                         _num(ev.get("upLast7days")), _num(ev.get("upLast30days")), _num(ev.get("downLast7Days") or ev.get("downLast7days")),
                         _num(ev.get("downLast30days") or ev.get("downLast30Days")), "snap", False))
            if (t, pend) not in seen:   # 처음 보는 기간: 7·30·60·90일 전 값으로 과거 점 채우기
                for k, n in (("7daysAgo", 7), ("30daysAgo", 30), ("60daysAgo", 60), ("90daysAgo", 90)):
                    v = _num(et.get(k))
                    if v is not None:
                        rows.append((t, pend, (session_day - dt.timedelta(days=n)).isoformat(), x["period"], v,
                                     None, None, None, None, None, None, None, None, None, None, None, "trend", True))
        time.sleep(0.3)
    cols = "ticker, pend, d, label, eps, eps_lo, eps_hi, eps_n, rev, rev_lo, rev_hi, rev_n, up7, up30, dn7, dn30, src"
    for ignore in (False, True):
        part = [r for r in rows if r[-1] == ignore]
        for i in range(0, len(part), 150):
            vals = ",".join("(" + ",".join(_lit(v) for v in r[:-1]) + ")" for r in part[i:i + 150])
            try:
                db.q(f"INSERT OR {'IGNORE' if ignore else 'REPLACE'} INTO est_hist ({cols}) VALUES {vals}")
            except Exception as ex:  # noqa: BLE001
                warn(f"EPS 추정치 기록 저장 실패: {str(ex)[:120]}")
    n = db.q("SELECT COUNT(*) AS n, COUNT(DISTINCT d) AS days FROM est_hist")
    out = {"companies": len(tickers), "ok": ok, "empty": empty[:30], "rows": len(rows), "total": n[0] if n else None, "day": day}
    print(f"   EPS 추정치 기록: 07-2 기업 {len(tickers)}개 중 {ok}개 · {len(rows)}행 저장 · 누적 {out['total']}")
    return out
