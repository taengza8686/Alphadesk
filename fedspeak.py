"""01-9 연준 위원 스탠스 (Fed Speak) — 위원별 매파·비둘기파 점수와 Fed Tone Index.

데이터
- 위원 명단: 연준 FOMC 페이지(federalreserve.gov/monetarypolicy/fomc.htm)의 위원·교대위원 → 매일 자동 갱신.
  명단에 안 나오는 지역 연은 총재(투표·교대 순번이 아닌 은행)는 FALLBACK 표 + 뉴스 헤드라인의 "OO Fed President 이름" 표기로 갱신.
- 발언: ① 연준 이사회 연설(연도별 연설 목록 페이지, 전문) ② 뉴욕 연은·리치먼드 연은 연설 ③ 구글 뉴스 헤드라인(위원별 검색)
- FOMC 성명서의 반대표(소수의견) 기록
판정: Gemini가 문장(헤드라인·연설 발췌)을 −2(강한 비둘기)~+2(강한 매)로 채점. 통화정책과 무관하면 제외.
근거: Shah·Paturi·Chava(2023, ACL) 매·비둘기 분류 과제, JPMorgan Hawk-Dove Score(2023), Bloomberg Economics Fed 심리지수(헤드라인 기반),
      Hansen·Kazinnik(2023) GPT 기반 Fedspeak 판정.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
import re
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests

FED = "https://www.federalreserve.gov"
BANKS = ["Boston", "New York", "Philadelphia", "Cleveland", "Richmond", "Atlanta", "Chicago", "St. Louis", "Minneapolis", "Kansas City", "Dallas", "San Francisco"]
FALLBACK = {"Boston": "Susan M. Collins", "St. Louis": "Alberto G. Musalem", "Kansas City": "Jeffrey R. Schmid",
            "New York": "John C. Williams", "Philadelphia": "Anna Paulson", "Cleveland": "Beth M. Hammack", "Richmond": "Thomas I. Barkin",
            "Atlanta": "Cheryl Venable", "Chicago": "Austan D. Goolsbee", "Minneapolis": "Neel Kashkari", "Dallas": "Lorie K. Logan", "San Francisco": "Mary C. Daly"}
HALF = 21          # 최근 스탠스 가중 반감기(일)
RECENT = 60        # 최근 스탠스 기간(일)
PRIOR = 365        # 기존 성향 기간(일)
W_SPEECH = 2.0     # 연설 전문은 헤드라인보다 2배 가중


def _r(v, k=2):
    return None if v is None or not np.isfinite(v) else round(float(v), k)


class Gem:
    def __init__(self, key: str | None, warn=print, budget=480):
        self.key, self.warn, self.calls, self.fail = (key or "").strip(), warn, 0, 0
        self.deadline = time.time() + budget
        from llm_fallback import Fallback
        self.fb = Fallback(); self.g_run = 0; self.fb_n = 0

    def ask(self, prompt: str, timeout=180):
        if time.time() > self.deadline:
            return None
        out = self._gemini(prompt, timeout) if self.key and self.g_run < 2 else None
        self.g_run = 0 if out is not None else self.g_run + 1
        if out is None and self.fb.available:
            out = self.fb.ask_json(prompt, deadline=self.deadline)
            if out is not None:
                self.fb_n += 1
        return out

    def _gemini(self, prompt: str, timeout=180):
        if not self.key:
            return None
        for model in [os.environ.get("GEMINI_MODEL") or "gemini-flash-lite-latest", "gemini-flash-latest"]:
            for attempt in range(3):
                if time.time() > self.deadline:
                    return None
                try:
                    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", params={"key": self.key}, timeout=(10, min(timeout, 75)),
                                      json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}})
                    self.calls += 1
                    if r.status_code in (429, 500, 502, 503, 504):
                        time.sleep((5, 15, 30)[attempt]); continue
                    if r.status_code >= 400:
                        break
                    return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                except Exception:  # noqa: BLE001
                    time.sleep(5)
        self.fail += 1
        return None


RULE = ("Score the monetary-policy stance of the named Federal Reserve official as expressed in each text. Scale: -2 strongly dovish (wants rate cuts / "
        "more easing soon), -1 leaning dovish, 0 neutral/balanced, +1 leaning hawkish, +2 strongly hawkish (wants hikes / tighter for longer). "
        "Judge the official's own view only (not other people's, not Trump's demands). Use null if the text says nothing about the official's view on rates, "
        "inflation or policy (e.g. bank regulation, payments, politics, personal news). "
        "Also use null when the named official is not the person whose current view the text reports. ")
OWN_RULE = ("Set \"own\": true only when the headline reports something the named official personally said, wrote or voted "
            "(speech, interview, testimony, statement, essay, vote, dissent). Set \"own\": false for commentary, analysis, profiles or opinion pieces "
            "ABOUT the official, guesses about what the official thinks or will do, reports of what other people said about them, and claims about "
            "anonymous dot-plot entries. When own is false the score must be null. ")
SCORE_V = 3   # 채점 규칙 버전 — 올리면 기존 헤드라인도 차례로 다시 채점 (v3: 본인 발언 여부 판정 추가)
OLD_RULE = ("Each item has the article's publication date. Set \"old\": true when the headline is about remarks, decisions or events clearly from well before "
            "that date (more than about 3 weeks earlier) — e.g. a look-back, history, anniversary, 'In December 2018 ...', or an old quote resurfaced — "
            "otherwise false. Old items must get score null. ")


# ---------------------------------------------------------------- 데이터 검증 (출처·같은 발언 묶기·발언일)
# 1차 보도·주요 매체만 점수에 씀. 요약·재게시 사이트(크립토 뉴스, 집계 사이트 등)는 며칠 늦게 같은 발언을 다시 올려
# 발언 날짜가 밀리고 같은 발언이 여러 번 세어지므로 뺀다.
PRIMARY_SRC = re.compile(
    r"^(reuters|bloomberg(\.com)?|bloomberg (law|tax|government|news)|bnn bloomberg|wsj|the wall street journal|wall street journal|"
    r"cnbc|financial times|ft|associated press|ap news|the associated press|marketwatch|barron'?s|axios|(the )?new york times|"
    r"(the )?washington post|politico|fox business|cnn|cnn business|abc news|cbs news|nbc news|npr|yahoo finance|investing\.com|"
    r"fxstreet|investinglive|forexlive|mni|market news international|morningstar|dow jones( newswires)?|nasdaq|kitco|business insider|"
    r"(the )?economist|fortune|the hill|tradingview|seeking alpha|(the )?economic times|livemint|mint|hindustan times|marketscreener|rttnews|"
    r"benzinga|(the )?globe and mail|financial post|nikkei asia|(the )?straits times|south china morning post|al jazeera|"
    r"federal reserve.*|.*federal reserve bank.*|.* fed)$", re.I)
PRIMARY_DOM = re.compile(r"(^|\.)(reuters|bloomberg|wsj|cnbc|ft|apnews|marketwatch|barrons|axios|nytimes|washingtonpost|politico|foxbusiness|cnn|"
                         r"abcnews\.go|cbsnews|nbcnews|npr|finance\.yahoo|investing|fxstreet|investinglive|mni-news|morningstar|nasdaq|kitco|"
                         r"businessinsider|economist|fortune|thehill|tradingview|seekingalpha|economictimes\.indiatimes|livemint|hindustantimes|marketscreener|"
                         r"rttnews|benzinga|theglobeandmail|financialpost|asia\.nikkei|straitstimes|scmp|aljazeera|"
                         r"federalreserve|newyorkfed|richmondfed|[a-z]+fed)\.(com|org|gov|co\.uk|net)$", re.I)


def primary(x: dict) -> bool:
    if x.get("k") == "s":
        return True
    dom = re.sub(r"^https?://([^/]+).*$", r"\1", x.get("ud") or "").lower()
    if dom and PRIMARY_DOM.search(dom):
        return True
    return bool(PRIMARY_SRC.match((x.get("src") or "").strip()))


_STOP = set("""a an the to of in on for and or but is are was were be been being will would may might could should can has have had do does did
this that these those it its as at by from with about into over after before than then so if his her he she they them their we our you i
says said say saying tells told telling sees see seeing fed feds federal reserve fomc central bank president governor chair chairman vice
official officials policymaker policymakers new york u.s us america american mr ms dr just also still now""".split())
_SYN = {"raise": "hike", "raising": "hike", "raised": "hike", "increase": "hike", "increases": "hike", "hikes": "hike", "hiking": "hike",
        "tightening": "tighten", "tighter": "tighten", "rates": "rate", "cuts": "cut", "cutting": "cut", "easing": "ease", "inflationary": "inflation"}


def _norm(t: str, who: str, year: int) -> list[str]:
    t = (t or "").lower().replace("’", "'")
    t = re.sub(r"\bnext year\b", str(year + 1), t); t = re.sub(r"\bthis year\b", str(year), t)
    t = re.sub(r"'s\b", "", t)
    names = {p.lower().strip(".") for p in (who or "").split()}
    out = []
    for w in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?%?", t):
        if w in _STOP or w in names or len(w) < 2:
            continue
        w = _SYN.get(w, w)
        if len(w) > 6 and w.endswith("ing"):
            w = w[:-3]
        elif len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def _same(a: set, b: set) -> bool:
    i, m = len(a & b), min(len(a), len(b))
    return m > 0 and ((i >= 3 and i / m >= 0.6) or (i >= 2 and m <= 3 and i / m >= 0.67))


def _tri(seq: list[str]) -> set:
    return {" ".join(seq[k:k + 3]) for k in range(len(seq) - 2)}


def _gn_id(u: str) -> str | None:
    m = re.match(r"https?://news\.google\.com/(?:rss/)?(?:articles|read)/([^?/]+)", u or "")
    return m.group(1) if m else None


_GCTX = [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1], "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0]


def gn_resolve(s: requests.Session, todo: list[dict], deadline: float, warn=print) -> int:
    """구글 뉴스 주소를 원래 기사 주소로 바꾼다(기사 주소의 날짜·원문 링크를 쓰려고). 실패해도 그대로 둔다."""
    got, fail = 0, 0
    for i in range(0, len(todo), 10):
        if time.time() > deadline or fail >= 6:
            break
        batch = []
        for x in todo[i:i + 10]:
            aid = _gn_id(x.get("u"))
            if not aid:
                x["ud"] = ""; continue
            try:
                h = s.get(f"https://news.google.com/rss/articles/{aid}?hl=en-US&gl=US&ceid=US:en", timeout=(8, 15), allow_redirects=False).text
                sg = re.search(r'data-n-a-sg="([^"]+)"', h); ts = re.search(r'data-n-a-ts="([^"]+)"', h)
                if sg and ts:
                    batch.append((x, aid, ts.group(1), sg.group(1)))
                    if ts.group(1).isdigit():
                        x["gts"] = dt.datetime.fromtimestamp(int(ts.group(1)), dt.timezone.utc).date().isoformat()
                else:
                    fail += 1
            except Exception:  # noqa: BLE001
                fail += 1
            time.sleep(0.4)
        if not batch:
            continue
        env = [["Fbv4je", json.dumps(["garturlreq", _GCTX, aid, int(ts) if ts.isdigit() else ts, sg], separators=(",", ":")), None, str(k)]
               for k, (_, aid, ts, sg) in enumerate(batch)]
        try:
            r = s.post("https://news.google.com/_/DotsSplashUi/data/batchexecute", timeout=(8, 25),
                       headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
                       data="f.req=" + quote(json.dumps([env], separators=(",", ":"))))
            body = r.text.split("\n\n", 1)[-1].lstrip()
            if body.startswith(")]}'"):
                body = body.split("\n", 1)[1]
            for row in json.loads(body):
                if isinstance(row, list) and len(row) >= 3 and row[1] == "Fbv4je" and isinstance(row[2], str):
                    pl = json.loads(row[2])
                    rid = next((c for c in reversed(row[3:]) if c is not None), None)
                    if isinstance(pl, list) and pl and pl[0] == "garturlres" and rid is not None and int(rid) < len(batch):
                        batch[int(rid)][0]["ud"] = pl[1]; got += 1
        except Exception as ex:  # noqa: BLE001
            fail += 1
            warn(f"Fed speak 원문 주소 변환 실패: {str(ex)[:80]}")
    return got


_BLOCKED = re.compile(r"(wsj|bloomberg|reuters|ft|barrons|nytimes|washingtonpost|economist)\.com", re.I)


def url_date(u: str) -> str | None:
    m = re.search(r"/(20\d\d)[/-](0[1-9]|1[0-2])[/-]([0-2]\d|3[01])(?:[/\-_]|$)", u or "") or re.search(r"[/-](20\d\d)(0[1-9]|1[0-2])([0-2]\d|3[01])(?:[/\-_.]|$)", u or "")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def page_date(s: requests.Session, u: str) -> str | None:
    if not u or _BLOCKED.search(u):
        return None
    try:
        r = s.get(u, timeout=(6, 10), headers={"User-Agent": s.headers.get("User-Agent", "AlphaMining research dashboard")})
        h = r.text[:400000]
    except Exception:  # noqa: BLE001
        return None
    for pat in (r'property="article:published_time"\s+content="(20\d\d-\d\d-\d\d)', r'content="(20\d\d-\d\d-\d\d)[^"]*"\s+property="article:published_time"',
                r'"datePublished"\s*:\s*"(20\d\d-\d\d-\d\d)', r'itemprop="datePublished"[^>]*content="(20\d\d-\d\d-\d\d)', r'name="(?:pubdate|publish-date|parsely-pub-date)"\s+content="(20\d\d-\d\d-\d\d)'):
        m = re.search(pat, h)
        if m:
            return m.group(1)
    return None


def fix_dates(s: requests.Session, items: dict, today: dt.date, deadline: float, warn=print) -> dict:
    """최근 90일 주요 매체 헤드라인의 실제 발행일 확인: 구글 뉴스 날짜(재수집·수정 시각일 수 있음) 대신 기사 주소·본문의 발행일."""
    lo = (today - dt.timedelta(days=90)).isoformat()
    todo = sorted([x for x in items.values() if x.get("k") == "h" and x["d"] >= lo and "ud" not in x and primary(x)], key=lambda x: x["d"], reverse=True)[:120]
    st = {"decoded": gn_resolve(s, todo, deadline, warn) if todo else 0, "url": 0, "page": 0}
    pg = 0
    for x in items.values():
        if x.get("k") != "h" or x["d"] < lo or x.get("dchk"):
            continue
        if not x.get("ud"):
            continue
        x.setdefault("pub", x["d"])
        d0 = url_date(x["ud"]); how = "url"
        if not d0 and pg < 40 and time.time() < deadline:
            d0 = page_date(s, x["ud"]); how = "page"; pg += 1
        x["dchk"] = 1
        if d0 and (pd.Timestamp(x["pub"]) - pd.Timedelta(days=120)).date().isoformat() <= d0 < x["pub"]:
            x["d"] = d0; x["dfix"] = how; st[how] += 1
    return st


def events(items: list[dict], today: dt.date) -> tuple[list[dict], dict]:
    """같은 위원의 같은 발언을 하나로 묶고(최초 보도일), 연설 전문과 같은 내용의 헤드라인은 연설 날짜로 붙인다.
    반환: 점수 계산용 사건 목록(대표 1건씩), 검증 통계."""
    st = {"rp": 0, "old": 0, "nown": 0, "linked": 0, "merged": 0, "redated": 0}
    by = {}
    for x in items:
        by.setdefault(x.get("who"), []).append(x)
    out = []
    for who, xs in by.items():
        sp = []
        for x in xs:
            if x["k"] == "s":
                e = dict(x); e["n"] = 1; e["srcs"] = ["연설 전문"]; e["sq"] = x.get("sq") or ""
                sp.append(e)
        heads = []
        for x in xs:
            if x["k"] != "h":
                continue
            if not primary(x):
                st["rp"] += 1; continue
            if x.get("old"):
                st["old"] += 1; continue
            if x.get("nown"):
                st["nown"] += 1; continue
            y = int((x.get("pub") or x["d"])[:4])
            seq = _norm(x.get("t"), who, y)
            heads.append({**x, "_tk": set(seq), "_tri": _tri(seq)})
        heads.sort(key=lambda z: z["d"])
        # ① 연설 전문 연결: 연설 뒤 0~12일 안의 헤드라인이 연설 문장과 겹치면(3단어 구절 1개 이상 + 단어 60% 이상) 그 연설로 본다
        rest = []
        for h in heads:
            hit = None
            if len(h["_tk"]) >= 3:
                for e in sp:
                    if not e["sq"]:
                        continue
                    gap = (pd.Timestamp(h["d"]) - pd.Timestamp(e["d"])).days
                    if 0 <= gap <= 12:
                        sseq = e["sq"].split(); sset = set(sseq)
                        if len(h["_tk"] & sset) / len(h["_tk"]) >= 0.6 and h["_tri"] & _tri(sseq):
                            hit = e; break
            if hit:
                hit["n"] += 1; hit["srcs"].append(h.get("src") or "뉴스"); st["linked"] += 1
                if h["d"] != hit["d"]:
                    st["redated"] += 1
            else:
                rest.append(h)
        # ② 같은 발언 묶기: 10일 안의 비슷한 헤드라인 → 최초 보도일 1건
        cl = []
        for h in rest:
            tgt = next((c for c in cl if (pd.Timestamp(h["d"]) - pd.Timestamp(c["d0"])).days <= 10 and any(_same(h["_tk"], m["_tk"]) for m in c["m"])), None)
            if tgt:
                tgt["m"].append(h)
            else:
                cl.append({"d0": h["d"], "m": [h]})
        for c in cl:
            m = c["m"]; rep = m[0]
            sc = [z["s"] for z in m if z.get("s") is not None]
            e = {k: v for k, v in rep.items() if not k.startswith("_")}
            e["s"] = float(np.mean(sc)) if sc else None
            if rep.get("s") is None and sc:          # 대표 기사가 채점 전이면 채점된 기사의 근거를 씀
                r2 = next(z for z in m if z.get("s") is not None); e["why"] = r2.get("why"); e["t"] = r2.get("t"); e["u"] = r2.get("u"); e["ud"] = r2.get("ud"); e["src"] = r2.get("src")
            e["n"] = len(m); e["srcs"] = list(dict.fromkeys(z.get("src") or "뉴스" for z in m))[:5]
            e["pubs"] = sorted({z.get("pub") or z["d"] for z in m})
            if len(m) > 1:
                st["merged"] += len(m) - 1
                if any((z.get("pub") or z["d"]) > rep["d"] for z in m):
                    st["redated"] += sum(1 for z in m if (z.get("pub") or z["d"]) > rep["d"])
            if rep.get("dfix"):
                st["redated"] += 1
            out.append(e)
        out += [{k: v for k, v in e.items() if k != "sq"} for e in sp]
    return out, st


# ---------------------------------------------------------------- 위원 명단
def _get(s: requests.Session, u: str, t=25):
    r = s.get(u, timeout=(10, t)); r.raise_for_status(); return r.text


def members(s: requests.Session, warn=print) -> list[dict]:
    h = _get(s, FED + "/monetarypolicy/fomc.htm")
    i = h.find("Committee Members")
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", h[i:i + 8000]))
    txt = re.sub(r"\|\s*\|", "|", re.sub(r"\|\s*\|", "|", txt))
    alt_i = txt.find("Alternate Members"); end_i = txt.find("Rotation")
    out, seen = [], set()
    for m in re.finditer(r"\|([A-Z][^|,]{3,60}?)\s*\|\s*,\s*([^|]+?)\s*(?=\|)", txt):
        if end_i > 0 and m.start() > end_i:
            break
        name, role = html.unescape(m.group(1)).strip(), html.unescape(m.group(2)).strip()
        if "First Vice President" in role:
            continue
        voter = m.start() < alt_i if alt_i > 0 else True
        board = role.startswith("Board of Governors")
        bank = None if board else role.replace("Interim President,", "").split(",")[0].strip()
        title = "의장" if re.search(r"Chair(man)?$", role) and board else ("부의장(뉴욕 연은 총재)" if "Vice Chair" in role else ("이사" if board else "총재"))
        if "Interim" in role:
            title = "임시 총재"
        out.append({"name": name, "board": board, "bank": bank, "voter": voter, "title": title}); seen.add(bank or name)
    if len(out) < 9:
        raise RuntimeError(f"FOMC 위원 목록 읽기 실패({len(out)}명)")
    # 이사 중 목록에 없는 사람(투표권 없는 이사는 없지만 안전장치)
    for b in BANKS:
        if b not in seen:
            out.append({"name": FALLBACK[b], "board": False, "bank": b, "voter": False, "title": "총재", "fallback": True})
    return out


def refresh_fallback(heads: list[str], mem: list[dict]):
    """헤드라인의 'Boston Fed President Susan Collins' 같은 표기로 명단 밖 총재 이름 확인."""
    for m in mem:
        if not m.get("fallback"):
            continue
        b = m["bank"]
        pat = re.compile(re.escape(b) + r" Fed(?:eral Reserve)?(?: Bank)? (?:President|chief)(?: and CEO)? ([A-Z][a-z]+(?: [A-Z]\.)? [A-Z][a-zA-Z\-']+)")
        cnt = {}
        for t in heads:
            for nm in pat.findall(t):
                cnt[nm] = cnt.get(nm, 0) + 1
        if cnt:
            best = max(cnt, key=cnt.get)
            if best.split()[-1] != m["name"].split()[-1] and cnt[best] >= 3:
                m["name"], m["nameSrc"] = best, "뉴스 표기"


def last(n):
    return n.split()[-1]


AMBIG = {"Cook", "Logan", "Barr", "Collins", "Daly", "Williams", "Paulson", "Jefferson", "Schmid"}


def match(head: str, m: dict) -> bool:
    ln = last(m["name"])
    if ln not in head:
        return False
    full = m["name"].split()[0] + " " + ln
    cues = [full, f"Fed's {ln}", f"Fed’s {ln}", f"Governor {ln}", f"Chair {ln}", f"President {ln}", f"chair {ln}", f"governor {ln}"]
    if m.get("bank"):
        cues += [f"{m['bank']} Fed's {ln}", f"{m['bank']} Fed’s {ln}", f"{m['bank']} Fed {ln}"]
    if any(c in head for c in cues):
        return True
    if ln in AMBIG:
        return False
    return re.search(r"\bFed\b|Federal Reserve|FOMC", head) is not None


# ---------------------------------------------------------------- 수집
def gnews(s: requests.Session, m: dict, after: str | None = None, before: str | None = None, days=30) -> list[dict]:
    q = f'"{last(m["name"])}" (Fed OR "Federal Reserve")'
    q += f" after:{after} before:{before}" if after else f" when:{days}d"
    x = _get(s, "https://news.google.com/rss/search?q=" + quote(q) + "&hl=en-US&gl=US&ceid=US:en")
    out = []
    for it in re.findall(r"<item>(.*?)</item>", x, re.S):
        t = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.findall(r"<title>(.*?)</title>", it, re.S) or [""])[0])).strip()
        lk = (re.findall(r"<link>(.*?)</link>", it, re.S) or [""])[0].strip()
        pd_ = (re.findall(r"<pubDate>(.*?)</pubDate>", it) or [""])[0]
        src = html.unescape((re.findall(r"<source[^>]*>(.*?)</source>", it) or [""])[0])
        try:
            d = parsedate_to_datetime(pd_).date().isoformat()
        except Exception:  # noqa: BLE001
            continue
        head = re.sub(r"\s+-\s+[^-]+$", "", t)
        if after and not (after <= d < before):
            continue                                   # 기간 지정 검색인데 기간 밖 기사(구글 뉴스가 가끔 섞어 줌)
        if match(head, m):
            out.append({"id": hashlib.md5((m["name"] + head).encode()).hexdigest()[:12], "who": m["name"], "d": d, "pub": d, "t": head[:220], "src": src[:40], "u": lk, "k": "h"})
    return out


def board_speeches(s: requests.Session, years) -> list[dict]:
    out = []
    for y in years:
        try:
            h = _get(s, f"{FED}/newsevents/{y}-speeches.htm")
        except Exception:  # noqa: BLE001
            continue
        for path, who, ymd in re.findall(r'href="(/newsevents/speech/([a-z]+)(\d{8})[a-z]\.htm)"', h):
            i = h.find(path); seg = re.sub(r"<[^>]+>", " ", h[i:i + 600]); title = re.sub(r"\s+", " ", seg).strip()[:160]
            out.append({"slug": who, "d": f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}", "u": FED + path, "title": html.unescape(title), "k": "s"})
    return out


def ny_speeches(s: requests.Session) -> list[dict]:
    h = _get(s, "https://www.newyorkfed.org/newsevents/speeches")
    out = []
    for p in sorted(set(re.findall(r'href="(/newsevents/speeches/20\d\d/([a-z]{3})(\d{6}))"', h))):
        out.append({"slug3": p[1], "d": f"20{p[2][:2]}-{p[2][2:4]}-{p[2][4:]}", "u": "https://www.newyorkfed.org" + p[0], "k": "s"})
    return out


def richmond_speeches(s: requests.Session) -> list[dict]:
    x = _get(s, "https://www.richmondfed.org/press_room/speeches?cc_view=rss")
    out = []
    for it in re.findall(r"<item>(.*?)</item>", x, re.S)[:80]:
        t = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.findall(r"<title>(.*?)</title>", it, re.S) or [""])[0])).strip()
        lk = (re.findall(r"<link>(.*?)</link>", it, re.S) or [""])[0].strip()
        try:
            d = parsedate_to_datetime((re.findall(r"<pubDate>(.*?)</pubDate>", it) or [""])[0]).date().isoformat()
        except Exception:  # noqa: BLE001
            continue
        out.append({"d": d, "u": lk if lk.startswith("http") else "https://www.richmondfed.org" + lk, "title": t, "k": "s"})
    return out


# ---- 지역 연은 공식 연설 목록 (2026-12 추가: 보스턴·클리블랜드·캔자스시티·댈러스) — 날짜는 각 연은이 직접 낸 값
_MON = "January|February|March|April|May|June|July|August|September|October|November|December"


def _page_meta(s: requests.Session, u: str, who: str) -> dict:
    """연설 페이지 본문 앞부분에서 날짜(Month D, YYYY)를 읽고, 총재 성(姓)이 나오는지 확인."""
    h = _get(s, u, 30)
    for mk in ("<main", "<article", 'id="content"'):
        i = h.find(mk)
        if i > 0:
            h = h[i:]; break
    txt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", h[:60000], flags=re.S)))
    m = re.search(rf"({_MON})\s+(\d{{1,2}}),\s+(20\d\d)", txt[:8000])
    d = dt.datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%B %d %Y").date().isoformat() if m else None
    return {"d": d, "ok": last(who).lower() in txt[:8000].lower()}


def _meta_list(s, links: list[tuple[str, str]], who: str, meta: dict, max_new: int, warn=print) -> list[dict]:
    """(주소, 제목) 목록 → 페이지에서 날짜·연설자 확인(한 번 확인한 주소는 캐시). 한 번에 새 페이지 max_new개까지."""
    out, new = [], 0
    for u, t in links:
        if u not in meta:
            if new >= max_new:
                continue
            try:
                meta[u] = _page_meta(s, u, who); new += 1; time.sleep(0.4)
            except Exception as ex:  # noqa: BLE001
                warn(f"Fed speak 연설 페이지 확인 실패: {str(ex)[:60]}"); new += 1; continue
        m = meta[u]
        if m.get("d") and m.get("ok"):
            out.append({"d": m["d"], "u": u, "title": t, "k": "s"})
    return out


def boston_speeches(s, who: str, meta: dict, warn=print) -> list[dict]:
    h = _get(s, "https://www.bostonfed.org/news-and-events/speeches.aspx")
    links = []
    for path, t in re.findall(r'href="(/news-and-events/speeches/20\d\d/[a-z0-9-]+\.aspx)"[^>]*title="([^"]*)"', h):
        if int(path.split("/")[3]) >= dt.date.today().year - 1:
            links.append(("https://www.bostonfed.org" + path, html.unescape(t)))
    return _meta_list(s, list(dict.fromkeys(links)), who, meta, 6, warn)


def kc_speeches(s, who: str, meta: dict, warn=print) -> list[dict]:
    h = _get(s, "https://www.kansascityfed.org/speeches/")
    links = [("https://www.kansascityfed.org" + p, html.unescape(t).strip()) for p, t in
             re.findall(r'href="(/speeches/(?!speakers-bureau)[a-z0-9-]+/)"[^>]*>([^<]{5,200})<', h)]
    return _meta_list(s, list(dict.fromkeys(links))[:25], who, meta, 6, warn)


def cleveland_speeches(s, who: str) -> list[dict]:
    h = _get(s, "https://www.clevelandfed.org/collections/speeches")
    out = []
    for path, ymd in dict.fromkeys(re.findall(r'href="(/collections/speeches/20\d\d/sp-(\d{8})-[a-z0-9-]+)"', h)):
        i = h.find(path); seg = html.unescape(re.sub(r"<[^>]+>", " | ", h[i:i + 500]))
        if last(who).lower() in seg.lower():
            mt = re.search(re.escape(path) + r'"[^>]*>\s*([^<]{3,200})<', h)
            t = re.sub(r"\s+", " ", html.unescape(mt.group(1))).strip() if mt else ""
            out.append({"d": f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}", "u": "https://www.clevelandfed.org" + path, "title": t or "연설", "k": "s"})
    return out


def dallas_speeches(s, who: str) -> list[dict]:
    x = _get(s, "https://www.dallasfed.org/rss/speeches.xml")
    out = []
    for it in re.findall(r"<item>(.*?)</item>", x, re.S)[:100]:
        lk = (re.findall(r"<link>(.*?)</link>", it, re.S) or [""])[0].strip()
        if f"/speeches/{last(who).lower()}/" not in lk.lower():
            continue                                   # 총재 본인 연설만(부총재 등 제외)
        t = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.findall(r"<title>(.*?)</title>", it, re.S) or [""])[0])).strip()
        try:
            d = parsedate_to_datetime((re.findall(r"<pubDate>(.*?)</pubDate>", it) or [""])[0]).date().isoformat()
        except Exception:  # noqa: BLE001
            continue
        out.append({"d": d, "u": lk, "title": t, "k": "s"})
    return out


def speech_text(s: requests.Session, u: str) -> str:
    h = _get(s, u, 30)
    for mk in ('id="article"', 'class="ts-article-text"', "<main", "<article"):
        i = h.find(mk)
        if i > 0:
            h = h[i:]; break
    txt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", h, flags=re.S)))
    paras = re.split(r"(?<=[.!?])\s+", txt)
    key = [p for p in paras if re.search(r"polic|inflation|rate|labor|employment|tariff|price|econom|neutral|restrictive|easing|tighten", p, re.I)]
    return " ".join(key)[:9000]


def dissents(s: requests.Session, since: str) -> list[dict]:
    h = _get(s, FED + "/monetarypolicy/fomccalendars.htm")
    links = sorted(set(re.findall(r'href="(/newsevents/pressreleases/monetary(\d{8})a\.htm)"', h)))
    out = []
    for path, ymd in links:
        d = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
        if d < since:
            continue
        try:
            x = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", _get(s, FED + path)))
        except Exception:  # noqa: BLE001
            continue
        m = re.search(r"Voting against (?:the|this) action (?:was|were) (.+?)(?:Implementation Note|For media inquiries|Last Update|$)", x)
        if not m:
            out.append({"d": d, "u": FED + path, "dis": []}); continue
        seg = m.group(1)
        dis = []
        NM = r"[A-Z][a-z]+(?: [A-Z]\.)?(?: [A-Z][a-z'\-]+)+"
        parts = re.split(r",? (?:and )?(?=" + NM + r", who )", seg)
        for part in parts:
            mm = re.match(r"(" + NM + r"), who (?:would have )?preferred (?:to )?(.+?)(?:\.\s|\.$|$)", part.strip())
            if not mm:
                continue
            nm, why = mm.group(1), mm.group(2).rstrip(" ,;")
            dirn = "인하 선호(비둘기)" if re.search(r"lower|reduce|cut", why) else "인상 선호(매)" if re.search(r"raise|increase|hike", why) else "동결 선호"
            dis.append({"name": nm, "pref": why[:120], "dir": dirn, "sign": -1 if "인하" in dirn else 1 if "인상" in dirn else 0})
        out.append({"d": d, "u": FED + path, "dis": dis})
    return out


# ---------------------------------------------------------------- 채점
def _past_year(x: dict) -> bool:
    """헤드라인에 기사 날짜보다 앞선 연도만 나오면(예: 'In December 2018 ...') 지난 일을 다룬 기사로 본다."""
    try:
        y = int(x["d"][:4])
    except Exception:  # noqa: BLE001
        return False
    ys = [int(v) for v in re.findall(r"\b(19[5-9]\d|20\d\d)\b", x.get("t") or "")]
    return bool(ys) and max(ys) < y


def score_heads(g: Gem, items: list[dict], cap_calls: int, stop_at: float | None = None) -> int:
    for x in items:                                    # 규칙으로 걸러지는 옛 기사는 AI 없이 바로 제외
        if x.get("k") == "h" and not x.get("old") and _past_year(x):
            x.update({"s": None, "old": True, "why": "지난 일을 다룬 기사", "v": SCORE_V})
    items = [x for x in items if primary(x)]           # 재게시·요약 사이트는 점수에 안 쓰므로 채점도 안 함
    todo = sorted([x for x in items if "s" not in x], key=lambda x: x["d"], reverse=True) + \
        sorted([x for x in items if "s" in x and x.get("k") == "h" and x.get("v", 1) < SCORE_V and not x.get("old")], key=lambda x: x["d"], reverse=True)
    done = 0
    for i in range(0, len(todo), 40):
        if done >= cap_calls or (stop_at and time.time() > stop_at):
            break
        chunk = todo[i:i + 40]
        payload = [{"i": k, "official": x["who"], "date": x.get("pub") or x["d"], "text": x["t"]} for k, x in enumerate(chunk)]
        out = g.ask(RULE + OLD_RULE + OWN_RULE + "Each text is a news headline. Return a JSON array of {\"i\": index, \"own\": true/false, \"score\": -2..2 or null, "
                    "\"old\": true/false, \"why\": 한국어 15자 이내 근거}.\n" + json.dumps(payload, ensure_ascii=False))
        done += 1
        if isinstance(out, dict):
            out = next((v for v in out.values() if isinstance(v, list)), None)
        if not isinstance(out, list):
            continue
        for o in out:
            try:
                x = chunk[int(o["i"])]
                sc = o.get("score")
                old = bool(o.get("old")); own = o.get("own") is not False
                x["s"] = None if (sc is None or old or not own) else max(-2.0, min(2.0, float(sc)))
                x["why"] = "지난 일을 다룬 기사" if old else ("본인 발언 아님(논평·추측)" if not own else str(o.get("why") or "")[:40])
                x["v"] = SCORE_V
                if old:
                    x["old"] = True
                else:
                    x.pop("old", None)
                if not own:
                    x["nown"] = True
                else:
                    x.pop("nown", None)
            except Exception:  # noqa: BLE001
                pass
    return done


def score_speech(g: Gem, who: str, text: str) -> dict | None:
    if len(text) < 300:
        return {"s": None, "why": "정책 관련 내용 없음"}
    out = g.ask(RULE + f"The text is policy-related excerpts from a speech by {who}. Return JSON {{\"score\": -2..2 or null, \"why\": 한국어 40자 이내 근거, "
                "\"quote\": the single most stance-revealing sentence from the text, at most 25 words}.\nTEXT: " + text, timeout=240)
    if not isinstance(out, dict):
        return None
    sc = out.get("score")
    return {"s": None if sc is None else max(-2.0, min(2.0, float(sc))), "why": str(out.get("why") or "")[:80], "q": " ".join(str(out.get("quote") or "").split()[:25])}


# ---------------------------------------------------------------- 지수
def day_scores(items: list[dict]) -> pd.DataFrame:
    rows = [(x["who"], x["d"], x["s"], W_SPEECH if x["k"] == "s" else 1.0) for x in items if x.get("s") is not None and x.get("who")]
    if not rows:
        return pd.DataFrame(columns=["who", "d", "s", "w"])
    df = pd.DataFrame(rows, columns=["who", "d", "s", "w"])
    df["sw"] = df.s * df.w
    g = df.groupby(["who", "d"]).agg(sw=("sw", "sum"), w=("w", "sum")).reset_index()
    g["s"] = g.sw / g.w; g["w"] = np.minimum(g.w, 3.0)    # 하루 같은 발언 기사 여러 건은 최대 3건 가중
    g["d"] = pd.to_datetime(g.d)
    return g[["who", "d", "s", "w"]]


def stance_at(ds: pd.DataFrame, who: str, t: pd.Timestamp) -> tuple:
    x = ds[(ds.who == who) & (ds.d <= t) & (ds.d > t - pd.Timedelta(days=RECENT))]
    if not len(x):
        return None, 0
    age = (t - x.d).dt.days.values
    w = x.w.values * 0.5 ** (age / HALF)
    return float((x.s.values * w).sum() / w.sum()), int(len(x))


def build(mem: list[dict], ev: list[dict], items: list[dict], diss: list[dict], dgs2: pd.Series | None, today: dt.date) -> dict:
    ds = day_scores(ev)
    T = pd.Timestamp(today)
    names = [m["name"] for m in mem]
    cards = []
    for m in mem:
        nm = m["name"]
        now, n = stance_at(ds, nm, T)
        prev, _ = stance_at(ds, nm, T - pd.Timedelta(days=30))
        px = ds[(ds.who == nm) & (ds.d <= T - pd.Timedelta(days=RECENT)) & (ds.d > T - pd.Timedelta(days=PRIOR))]
        prior = float((px.s * px.w).sum() / px.w.sum()) if len(px) else None
        mine = sorted([x for x in ev if x.get("who") == nm and x.get("s") is not None], key=lambda x: x["d"], reverse=True)
        dl = [{"d": d["d"], "dir": d2["dir"], "pref": d2["pref"]} for d in diss for d2 in d["dis"] if last(d2["name"]) == last(nm)]
        last_any = max([x["d"] for x in ev if x.get("who") == nm] or [None], key=lambda z: z or "")
        cards.append({**{k: m.get(k) for k in ("name", "board", "bank", "voter", "title", "nameSrc")}, "now": _r(now), "n": n, "chg30": _r(now - prev) if now is not None and prev is not None else None,
                      "prior": _r(prior), "priorN": int(len(px)), "dissents": dl[-6:], "lastSeen": last_any,
                      "recent": [{"d": x["d"], "s": _r(x["s"]), "t": x.get("t") or x.get("title") or "", "q": x.get("q"), "why": x.get("why"), "u": x.get("ud") or x.get("u"), "src": x.get("src"), "k": x["k"],
                                  "n": x.get("n", 1), "srcs": x.get("srcs"), "pub": (x.get("pubs") or [None])[-1] if x["k"] == "h" else None, "fix": x.get("dfix")} for x in mine[:8]]})
    # Fed Tone Index: 매일 각 위원의 최근 스탠스를 평균(-2~2) × 50 → -100~+100
    days = pd.bdate_range(T - pd.Timedelta(days=540), T)
    vot = {m["name"] for m in mem if m["voter"]}
    chair = next((m["name"] for m in mem if m["title"] == "의장"), None)
    allv, votv, chv, nv = [], [], [], []
    for t in days:
        st = {nm: stance_at(ds, nm, t)[0] for nm in names}
        a = [v for v in st.values() if v is not None]; b = [v for k, v in st.items() if v is not None and k in vot]
        allv.append(_r(np.mean(a) * 50, 1) if len(a) >= 5 else None); votv.append(_r(np.mean(b) * 50, 1) if len(b) >= 4 else None)
        chv.append(_r(st.get(chair) * 50, 1) if chair and st.get(chair) is not None else None); nv.append(len(a))
    idx = {"d": [str(d.date()) for d in days], "all": allv, "voters": votv, "chair": chv, "n": nv}
    if dgs2 is not None and len(dgs2):
        idx["dgs2"] = [_r(v, 2) for v in dgs2.reindex(days, method="ffill").values]
    def last_val(a):
        v = [x for x in a if x is not None]
        return v[-1] if v else None
    def ago(a, k):
        v = a[:-k] if len(a) > k else []
        v = [x for x in v if x is not None]
        return v[-1] if v else None
    summ = {"all": last_val(allv), "voters": last_val(votv), "chair": last_val(chv), "all1m": ago(allv, 21), "voters1m": ago(votv, 21),
            "hawks": sum(1 for c in cards if c["now"] is not None and c["now"] >= 0.5), "doves": sum(1 for c in cards if c["now"] is not None and c["now"] <= -0.5),
            "toHawk": sum(1 for c in cards if (c["chg30"] or 0) >= 0.3), "toDove": sum(1 for c in cards if (c["chg30"] or 0) <= -0.3)}
    return {"asOf": today.isoformat(), "cards": cards, "index": idx, "sum": summ, "dissents": diss[-12:],
            "counts": {"heads": sum(1 for x in items if x["k"] == "h"), "speeches": sum(1 for x in items if x["k"] == "s"), "scored": sum(1 for x in items if x.get("s") is not None), "old": sum(1 for x in items if x.get("old")),
                       "events": sum(1 for x in ev if x.get("s") is not None),
                       "since": min([x["d"] for x in items] or [today.isoformat()])}}


def fed_speak(cache: Path, gkey: str | None, ua: str, dgs2: pd.Series | None, today: dt.date, warn=print, cap_calls=60, budget=600, bf_per_run=2) -> dict | None:
    s = requests.Session(); s.headers["User-Agent"] = ua
    t0 = time.time()
    lap = lambda m: print(f"   [Fed speak {time.time() - t0:5.0f}s] {m}", flush=True)
    C = json.loads(cache.read_text()) if cache.exists() else {"items": {}, "speech": {}, "backfill": {}}
    items: dict = C["items"]
    mem = members(s, warn)
    # 1) 헤드라인: 최근 30일 + 과거 12개월을 한 번에 2개월씩 채움
    heads_all = []
    for m in mem:
        try:
            for x in gnews(s, m, days=30):
                heads_all.append(x["t"]); items.setdefault(x["id"], x)
            time.sleep(1.5)
        except Exception as ex:  # noqa: BLE001
            warn(f"Fed speak 뉴스({m['name']}) 실패: {str(ex)[:80]}")
    refresh_fallback(heads_all, mem); lap(f"최근 헤드라인 {len(heads_all)}건")
    bf = C.setdefault("backfill", {})
    stop_bf = False
    for m in mem:
        done = set(bf.get(m["name"], []))
        months = [(today.replace(day=1) - pd.DateOffset(months=k)).strftime("%Y-%m") for k in range(1, 13)]
        for ym in [x for x in months if x not in done][:bf_per_run]:
            a = pd.Timestamp(ym + "-01"); b = a + pd.DateOffset(months=1)
            try:
                for x in gnews(s, m, a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d")):
                    items.setdefault(x["id"], x)
                done.add(ym); time.sleep(1.5)
            except Exception:  # noqa: BLE001
                stop_bf = True
                break
        bf[m["name"]] = sorted(done)
        if stop_bf:
            break
    lap("과거 헤드라인 채우기 끝")
    # 1-2) 실제 발행일 확인(구글 뉴스 날짜는 재수집·수정 시각일 수 있음)
    try:
        dst = fix_dates(s, items, today, time.time() + 150, warn)
    except Exception as ex:  # noqa: BLE001
        dst = {"decoded": 0, "url": 0, "page": 0}; warn(f"Fed speak 발행일 확인 실패: {str(ex)[:80]}")
    lap(f"발행일 확인 {dst}")
    g = Gem(gkey, warn, max(300, min(budget, 760 - (time.time() - t0))))
    # 3) 헤드라인 채점
    hl = [v for v in items.values() if v["k"] == "h"]       # 채점 전 + 예전 기준으로 채점된 기사(재채점) 모두 넘김 — 고르는 건 score_heads
    hcalls = score_heads(g, hl, cap_calls, t0 + 560)          # 연설·반대표 읽을 시간을 남김(전체 15분 제한)
    lap(f"헤드라인 채점 {hcalls}회")
    # 2) 연설 전문
    sp = []
    try:
        bs = board_speeches(s, range(today.year - 1, today.year + 1))
        slug = {last(m["name"]).lower(): m["name"] for m in mem if m["board"]}
        sp += [{**x, "who": slug[x["slug"]]} for x in bs if x["slug"] in slug]
    except Exception as ex:  # noqa: BLE001
        warn(f"Fed speak 이사회 연설 목록 실패: {str(ex)[:80]}")
    try:
        ny = next((m["name"] for m in mem if m.get("bank") == "New York"), None)
        sp += [{**x, "who": ny} for x in ny_speeches(s) if ny and x["slug3"] == last(ny)[:3].lower()]
    except Exception as ex:  # noqa: BLE001
        warn(f"Fed speak 뉴욕 연은 연설 실패: {str(ex)[:80]}")
    try:
        rc = next((m["name"] for m in mem if m.get("bank") == "Richmond"), None)
        sp += [{**x, "who": rc} for x in richmond_speeches(s) if rc]
    except Exception as ex:  # noqa: BLE001
        warn(f"Fed speak 리치먼드 연은 연설 실패: {str(ex)[:80]}")
    meta = C.setdefault("spmeta", {})
    for bank, fn in (("Boston", lambda w: boston_speeches(s, w, meta, warn)), ("Kansas City", lambda w: kc_speeches(s, w, meta, warn)),
                     ("Cleveland", lambda w: cleveland_speeches(s, w)), ("Dallas", lambda w: dallas_speeches(s, w))):
        try:
            w = next((m["name"] for m in mem if m.get("bank") == bank), None)
            if w:
                got = fn(w); sp += [{**x, "who": w} for x in got]
                lap(f"{bank} 연은 연설 {len(got)}건")
        except Exception as ex:  # noqa: BLE001
            warn(f"Fed speak {bank} 연은 연설 목록 실패: {str(ex)[:80]}")
    cutoff = (today - dt.timedelta(days=PRIOR + 30)).isoformat()
    sp = sorted([x for x in sp if x["d"] >= cutoff], key=lambda x: x["d"], reverse=True)
    sp_calls = 0
    for x in sp:
        sid = hashlib.md5(x["u"].encode()).hexdigest()[:12]
        if sid in items:
            continue
        if sp_calls >= 10:
            break
        if time.time() - t0 > 700:
            break
        try:
            txt = speech_text(s, x["u"]); time.sleep(0.3)
        except Exception:  # noqa: BLE001
            sp_fail = locals().get("sp_fail", 0) + 1
            if sp_fail >= 5:
                break
            continue
        res = score_speech(g, x["who"], txt) if g.key else None
        sp_calls += 1
        if res is None:
            continue
        items[sid] = {"id": sid, "who": x["who"], "d": x["d"], "t": x.get("title") or "연설", "u": x["u"], "src": "연설 전문", "k": "s", **res,
                      "sq": " ".join(_norm(txt, x["who"], int(x["d"][:4])))[:15000]}
    lap(f"연설 채점 {sp_calls}건")
    sq_n = 0
    lo60 = (today - dt.timedelta(days=60)).isoformat()
    for v in sorted([v for v in items.values() if v["k"] == "s" and v["d"] >= lo60 and not v.get("sq") and v.get("u")], key=lambda v: v["d"], reverse=True)[:8]:
        if time.time() - t0 > 760:
            break
        try:
            v["sq"] = " ".join(_norm(speech_text(s, v["u"]), v["who"], int(v["d"][:4])))[:15000]; sq_n += 1; time.sleep(0.3)
        except Exception:  # noqa: BLE001
            v["sq"] = ""
    lap(f"연설 단어열 보충 {sq_n}건")
    # 4) 반대표
    try:
        diss = dissents(s, (today - dt.timedelta(days=730)).isoformat())
    except Exception as ex:  # noqa: BLE001
        warn(f"Fed speak FOMC 반대표 읽기 실패: {str(ex)[:80]}"); diss = C.get("diss", [])
    C["diss"] = diss
    keep = (today - dt.timedelta(days=PRIOR + 200)).isoformat()
    C["items"] = {k: v for k, v in items.items() if v["d"] >= keep}
    cache.parent.mkdir(parents=True, exist_ok=True); cache.write_text(json.dumps(C, ensure_ascii=False))
    lap("반대표·저장 끝")
    cur = {m["name"] for m in mem}
    mine_all = [v for v in C["items"].values() if v.get("who") in cur]
    ev, ast = events(mine_all, today)
    ast.update({"decoded": dst.get("decoded", 0), "urlDate": dst.get("url", 0), "pageDate": dst.get("page", 0),
                "checked": sum(1 for v in mine_all if v.get("dchk")), "fixed": sum(1 for v in mine_all if v.get("dfix"))})
    out = build(mem, ev, mine_all, diss, dgs2, today)
    out["audit"] = ast
    out["gem"] = {"calls": g.calls, "fail": g.fail, "fallback": g.fb_n, "fbInfo": g.fb.summary(), "pending": sum(1 for v in C["items"].values() if v["k"] == "h" and "s" not in v and primary(v)),
                  "rescore": sum(1 for v in C["items"].values() if v["k"] == "h" and "s" in v and v.get("v", 1) < SCORE_V and primary(v) and not v.get("old")),
                  "backfillDone": sum(1 for v in C["backfill"].values() if len(v) >= 12), "of": len(mem)}
    return out
