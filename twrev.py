"""08 대만 월매출 트래커 — AI·반도체 공급망 대만 상장사 월별 매출.

출처
  1) MOPS(공개정보관측소) 월별 매출 요약표: mopsov.twse.com.tw/nas/t21/{sii|otc}/t21sc03_{민국년}_{월}_0.html
     (sii = 대만증권거래소 상장, otc = 장외(TPEx) 상장, 단위 NT$ 천 원) — 과거 월 이력
  2) TWSE·TPEx OpenAPI 월매출 요약(최신 월) — MOPS가 막히면 최신 월만이라도 채움
대만 상장사는 매월 10일까지 전월 매출을 공시해야 함.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
import time
from pathlib import Path

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0 (AlphaMining personal dashboard)"}
CACHE = Path(".cache/twrev")
MONTHS = 37        # 36개월 + YoY 계산용

# (코드, 이름, 그룹, 설명)
COMPANIES = [
    ("2330", "TSMC", "파운드리·IC 설계", "파운드리 1위, AI 가속기 생산"),
    ("2454", "MediaTek", "파운드리·IC 설계", "모바일 AP·ASIC"),
    ("3661", "Alchip (세심)", "파운드리·IC 설계", "AI ASIC 설계 서비스"),
    ("3443", "GUC (창의전자)", "파운드리·IC 설계", "TSMC 계열 ASIC 설계 서비스"),
    ("5274", "ASPEED (신화)", "파운드리·IC 설계", "서버 BMC 칩"),
    ("2379", "Realtek", "파운드리·IC 설계", "네트워크·PC 칩"),
    ("2408", "Nanya Tech (남아과기)", "메모리", "DRAM"),
    ("2344", "Winbond (화방전자)", "메모리", "특수 DRAM·NOR"),
    ("2317", "Hon Hai (폭스콘)", "서버·ODM", "AI 서버·랙, 아이폰 조립"),
    ("2382", "Quanta (광달)", "서버·ODM", "AI 서버 ODM"),
    ("3231", "Wistron (위창)", "서버·ODM", "AI 서버 보드·ODM"),
    ("6669", "Wiwynn (위영)", "서버·ODM", "하이퍼스케일러 서버 ODM"),
    ("2356", "Inventec (영업달)", "서버·ODM", "서버 ODM"),
    ("2376", "Gigabyte (기가바이트)", "서버·ODM", "AI 서버·그래픽카드"),
    ("3706", "MiTAC (신통)", "서버·ODM", "서버 ODM"),
    ("2345", "Accton (지방)", "네트워킹", "데이터센터 스위치"),
    ("2308", "Delta (태달전자)", "전원·냉각", "서버 전원·액침/수랭"),
    ("2301", "Lite-On (광보과)", "전원·냉각", "서버 전원"),
    ("3017", "Asia Vital (기홍)", "전원·냉각", "서버 냉각"),
    ("3324", "Auras (쌍홍)", "전원·냉각", "서버 냉각"),
    ("2383", "Elite Material (대광전)", "PCB·기판·소재", "고속 CCL(동박적층판)"),
    ("2368", "Gold Circuit (금상덕)", "PCB·기판·소재", "서버·스위치 PCB"),
    ("3037", "Unimicron (흔흥전자)", "PCB·기판·소재", "ABF 기판"),
    ("8046", "Nan Ya PCB (남전)", "PCB·기판·소재", "ABF 기판"),
    ("3189", "Kinsus (경석)", "PCB·기판·소재", "패키지 기판"),
    ("3533", "Lotes (가택)", "커넥터·케이블", "CPU 소켓·커넥터"),
    ("3665", "Bizlink (귀소)", "커넥터·케이블", "고속 케이블"),
    ("3711", "ASE (일월광)", "후공정·테스트", "패키징·테스트 1위"),
    ("2449", "KYEC (경원전자)", "후공정·테스트", "반도체 테스트"),
]
CODES = {c[0] for c in COMPANIES}


def _num(x):
    try:
        s = str(x).replace(",", "").strip()
        return None if s in ("", "-", "nan", "None") else float(s)
    except Exception:  # noqa: BLE001
        return None


def _mops_month(mkt: str, y: int, m: int, warn) -> dict | None:
    """MOPS 월매출 요약표 한 달치 → {코드: {rev, prev, ly, cum, lycum}} (NT$ 천 원)."""
    url = f"https://mopsov.twse.com.tw/nas/t21/{mkt}/t21sc03_{y - 1911}_{m}_0.html"
    try:
        r = requests.get(url, headers=UA, timeout=(6, 15))
        if r.status_code == 404 or (r.status_code == 200 and len(r.content) < 2000):
            return {}                      # 아직 없는 달
        if r.status_code != 200:
            return None                    # 차단·오류
        html = r.content.decode("big5", errors="ignore") if b"charset=big5" in r.content[:3000].lower() or b"big5" in r.content[:3000].lower() else r.content.decode("utf-8", errors="ignore")
        out = {}
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I):
            tds = [re.sub(r"<[^>]+>|&nbsp;", "", t).strip() for t in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
            if len(tds) >= 10 and re.fullmatch(r"\d{4,6}", tds[0] or "") and tds[0] in CODES:
                out[tds[0]] = {"rev": _num(tds[2]), "prev": _num(tds[3]), "ly": _num(tds[4]), "cum": _num(tds[7]), "lycum": _num(tds[8]), "note": tds[10] if len(tds) > 10 else ""}
        return out
    except Exception as ex:  # noqa: BLE001
        warn(f"MOPS {mkt} {y}-{m:02d} 실패: {str(ex)[:60]}")
        return None


def _openapi_latest(warn) -> tuple[str | None, dict]:
    """TWSE·TPEx OpenAPI 최신 월매출 요약 → (YYYY-MM, {코드: {...}})."""
    srcs = [("https://openapi.twse.com.tw/v1/opendata/t187ap05_L", "sii"), ("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O", "otc")]
    out, ym = {}, None
    for url, _ in srcs:
        try:
            r = requests.get(url, headers=UA, timeout=(6, 15)); r.raise_for_status()
            for row in r.json():
                code = str(row.get("公司代號") or row.get("CompanyCode") or "").strip()
                if code not in CODES:
                    continue
                g = lambda *ks: next((row[k] for k in row if all(s in k for s in ks)), None)  # noqa: E731
                ymr = str(g("資料年月") or "").strip()            # 민국 연월, 예: 11410
                if re.fullmatch(r"\d{4,5}", ymr):
                    ym = f"{int(ymr[:-2]) + 1911}-{int(ymr[-2:]):02d}"
                out[code] = {"rev": _num(g("當月營收")), "prev": _num(g("上月營收")), "ly": _num(g("去年當月營收")),
                             "cum": _num(g("當月累計營收")), "lycum": _num(g("去年累計營收")), "note": str(g("備註") or "")}
        except Exception as ex:  # noqa: BLE001
            warn(f"대만 OpenAPI 월매출 실패({url.split('/')[2]}): {str(ex)[:60]}")
    return ym, out


def taiwan_revenue(warn) -> dict | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    months = []
    y, m = today.year, today.month
    for _ in range(MONTHS + 1):          # 지난달부터 거꾸로 (이번 달 매출은 다음 달 10일까지 공시)
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        months.append((y, m))
    data: dict[str, dict] = {}            # "YYYY-MM" → {코드: {...}}
    fetched = blocked = 0
    t0, BUDGET, MAXNEW = time.time(), 240, 10   # 한 번 빌드에 최대 4분·새로 받는 달 10개까지(나머지 이력은 다음 빌드들에서 이어 받음)
    for (y, m) in months:
        ym = f"{y}-{m:02d}"
        cf = CACHE / f"{ym}.json"
        recent = (today.year * 12 + today.month) - (y * 12 + m) <= 2     # 최근 2개월은 매번 다시(늦은 공시·정정 반영)
        if cf.exists() and not recent:
            try:
                data[ym] = json.loads(cf.read_text()); continue
            except Exception:  # noqa: BLE001
                pass
        if blocked >= 3 or time.time() - t0 > BUDGET or fetched >= MAXNEW:
            continue
        got = {}
        for mkt in ("sii", "otc"):
            d = _mops_month(mkt, y, m, warn)
            if d is None:
                blocked += 1
            else:
                got.update(d)
            time.sleep(0.4)
        fetched += 1
        if got:
            data[ym] = got
            if not recent and len(got) >= len(CODES) * 0.6:
                cf.write_text(json.dumps(got))
    lym, latest = _openapi_latest(warn)
    if lym and latest:
        cur = data.setdefault(lym, {})
        for k, v in latest.items():
            cur.setdefault(k, v)
    if not data:
        warn("대만 월매출: 수집된 데이터 없음 (MOPS·OpenAPI 모두 실패)")
        return None
    yms = sorted(data)
    comps = []
    for code, name, grp, desc in COMPANIES:
        ser = [(ym, data[ym].get(code)) for ym in yms]
        hist = []
        for ym, v in ser:
            if not v or v.get("rev") is None:
                continue
            y_, m_ = int(ym[:4]), int(ym[5:])
            pm = f"{y_ - (m_ == 1)}-{(m_ - 2) % 12 + 1:02d}"
            ly = f"{y_ - 1}-{m_:02d}"
            prev = (data.get(pm, {}).get(code) or {}).get("rev") or v.get("prev")
            lyv = (data.get(ly, {}).get(code) or {}).get("rev") or v.get("ly")
            hist.append({"ym": ym, "rev": v["rev"], "mom": (v["rev"] / prev - 1) * 100 if prev else None,
                         "yoy": (v["rev"] / lyv - 1) * 100 if lyv else None,
                         "cum": v.get("cum"), "cumYoy": (v["cum"] / v["lycum"] - 1) * 100 if v.get("cum") and v.get("lycum") else None, "note": v.get("note") or ""})
        for i, h in enumerate(hist):     # 3개월 합계 YoY (월별 변동 완화)
            if i >= 2:
                s3 = sum(x["rev"] for x in hist[i - 2:i + 1])
                ly3 = [next((z["rev"] for z in hist if z["ym"] == f"{int(x['ym'][:4]) - 1}{x['ym'][4:]}"), None) for x in hist[i - 2:i + 1]]
                h["yoy3m"] = (s3 / sum(ly3) - 1) * 100 if all(ly3) else None
        comps.append({"code": code, "name": name, "group": grp, "desc": desc, "hist": hist[-MONTHS:]})
    ok = sum(1 for c in comps if c["hist"])
    latest_ym = max((c["hist"][-1]["ym"] for c in comps if c["hist"]), default=None)
    print(f"   대만 월매출 {ok}/{len(comps)}개사 · 최신 {latest_ym} · 이번 실행 조회 {fetched}개월" + (" · MOPS 접속 차단 의심" if blocked >= 3 else ""))
    return {"generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "latest": latest_ym, "unit": "NT$ 천 원",
            "source": "MOPS 월별 매출 요약표 · TWSE/TPEx OpenAPI", "mopsBlocked": blocked >= 3, "companies": comps}
