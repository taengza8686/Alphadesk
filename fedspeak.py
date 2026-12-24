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
SCORE_V = 2   # 채점 규칙 버전 — 올리면 기존 헤드라인도 차례로 다시 채점
OLD_RULE = ("Each item has the article's publication date. Set \"old\": true when the headline is about remarks, decisions or events clearly from well before "
            "that date (more than about 3 weeks earlier) — e.g. a look-back, history, anniversary, 'In December 2018 ...', or an old quote resurfaced — "
            "otherwise false. Old items must get score null. ")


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
            out.append({"id": hashlib.md5((m["name"] + head).encode()).hexdigest()[:12], "who": m["name"], "d": d, "t": head[:220], "src": src[:40], "u": lk, "k": "h"})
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
        for nm, why in re.findall(r"([A-Z][a-z]+(?: [A-Z]\.)?(?: [A-Z][a-z]+)+), who (?:preferred|would have preferred) to ([^.;]+)", seg):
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


def score_heads(g: Gem, items: list[dict], cap_calls: int) -> int:
    for x in items:                                    # 규칙으로 걸러지는 옛 기사는 AI 없이 바로 제외
        if x.get("k") == "h" and x.get("v", 1) < SCORE_V and _past_year(x):
            x.update({"s": None, "old": True, "why": "지난 일을 다룬 기사", "v": SCORE_V})
    todo = [x for x in items if "s" not in x] + [x for x in items if "s" in x and x.get("k") == "h" and x.get("v", 1) < SCORE_V]
    done = 0
    for i in range(0, len(todo), 30):
        if done >= cap_calls:
            break
        chunk = todo[i:i + 30]
        payload = [{"i": k, "official": x["who"], "date": x["d"], "text": x["t"]} for k, x in enumerate(chunk)]
        out = g.ask(RULE + OLD_RULE + "Each text is a news headline. Return a JSON array of {\"i\": index, \"score\": -2..2 or null, \"old\": true/false, "
                    "\"why\": 한국어 15자 이내 근거}.\n" + json.dumps(payload, ensure_ascii=False))
        done += 1
        if isinstance(out, dict):
            out = next((v for v in out.values() if isinstance(v, list)), None)
        if not isinstance(out, list):
            continue
        for o in out:
            try:
                x = chunk[int(o["i"])]
                sc = o.get("score")
                old = bool(o.get("old"))
                x["s"] = None if (sc is None or old) else max(-2.0, min(2.0, float(sc)))
                x["why"] = "지난 일을 다룬 기사" if old else str(o.get("why") or "")[:40]
                x["v"] = SCORE_V
                if old:
                    x["old"] = True
                else:
                    x.pop("old", None)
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


def build(mem: list[dict], items: list[dict], diss: list[dict], dgs2: pd.Series | None, today: dt.date) -> dict:
    ds = day_scores(items)
    T = pd.Timestamp(today)
    names = [m["name"] for m in mem]
    cards = []
    for m in mem:
        nm = m["name"]
        now, n = stance_at(ds, nm, T)
        prev, _ = stance_at(ds, nm, T - pd.Timedelta(days=30))
        px = ds[(ds.who == nm) & (ds.d <= T - pd.Timedelta(days=RECENT)) & (ds.d > T - pd.Timedelta(days=PRIOR))]
        prior = float((px.s * px.w).sum() / px.w.sum()) if len(px) else None
        mine = sorted([x for x in items if x.get("who") == nm and x.get("s") is not None], key=lambda x: x["d"], reverse=True)
        dl = [{"d": d["d"], "dir": d2["dir"], "pref": d2["pref"]} for d in diss for d2 in d["dis"] if last(d2["name"]) == last(nm)]
        last_any = max([x["d"] for x in items if x.get("who") == nm] or [None], key=lambda z: z or "")
        cards.append({**{k: m.get(k) for k in ("name", "board", "bank", "voter", "title", "nameSrc")}, "now": _r(now), "n": n, "chg30": _r(now - prev) if now is not None and prev is not None else None,
                      "prior": _r(prior), "priorN": int(len(px)), "dissents": dl[-6:], "lastSeen": last_any,
                      "recent": [{"d": x["d"], "s": x["s"], "t": x.get("t") or x.get("title") or "", "q": x.get("q"), "why": x.get("why"), "u": x.get("u"), "src": x.get("src"), "k": x["k"]} for x in mine[:8]]})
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
                       "since": min([x["d"] for x in items] or [today.isoformat()])}}


def fed_speak(cache: Path, gkey: str | None, ua: str, dgs2: pd.Series | None, today: dt.date, warn=print, cap_calls=60, budget=600, bf_per_run=1) -> dict | None:
    s = requests.Session(); s.headers["User-Agent"] = ua
    t0 = time.time()
    lap = lambda m: print(f"   [Fed speak {time.time() - t0:5.0f}s] {m}", flush=True)
    C = json.loads(cache.read_text()) if cache.exists() else {"items": {}, "speech": {}, "backfill": {}}
    items: dict = C["items"]
    mem = members(s, warn)
    g = Gem(gkey, warn, budget)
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
    # 3) 헤드라인 채점
    hl = [v for v in items.values() if v["k"] == "h" and "s" not in v]
    hl.sort(key=lambda v: v["d"], reverse=True)
    hcalls = score_heads(g, hl, cap_calls)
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
    cutoff = (today - dt.timedelta(days=PRIOR + 30)).isoformat()
    sp = sorted([x for x in sp if x["d"] >= cutoff], key=lambda x: x["d"], reverse=True)
    sp_calls = 0
    for x in sp:
        sid = hashlib.md5(x["u"].encode()).hexdigest()[:12]
        if sid in items:
            continue
        if sp_calls >= 6:
            break
        if time.time() - t0 > 420:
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
        items[sid] = {"id": sid, "who": x["who"], "d": x["d"], "t": x.get("title") or "연설", "u": x["u"], "src": "연설 전문", "k": "s", **res}
    lap(f"연설 채점 {sp_calls}건")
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
    out = build(mem, [v for v in C["items"].values() if v.get("who") in cur], diss, dgs2, today)
    out["gem"] = {"calls": g.calls, "fail": g.fail, "fallback": g.fb_n, "fbInfo": g.fb.summary(), "pending": sum(1 for v in C["items"].values() if v["k"] == "h" and "s" not in v),
                  "rescore": sum(1 for v in C["items"].values() if v["k"] == "h" and "s" in v and v.get("v", 1) < SCORE_V),
                  "backfillDone": sum(1 for v in C["backfill"].values() if len(v) >= 12), "of": len(mem)}
    return out
