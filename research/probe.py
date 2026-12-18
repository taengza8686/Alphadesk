"""01-9 연준 위원 스탠스: 데이터 출처 점검 (임시)."""
import json
import os
import re
from pathlib import Path

import requests

UA = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research taengza8686@users.noreply.github.com"}
R = {}


def get(u):
    try:
        r = requests.get(u, headers=UA, timeout=40)
        return r.status_code, r.text
    except Exception as e:
        return None, str(e)[:120]


# 1) 위원 명단 (연준 FOMC 페이지)
st, h = get("https://www.federalreserve.gov/monetarypolicy/fomc.htm")
R["fomcPage"] = {"status": st}
if st == 200:
    blk = h[h.find("Committee Members"):][:6000]
    names = re.findall(r"<li>([^<]{4,80})</li>", blk)
    R["fomcPage"]["members"] = [re.sub(r"\s+", " ", n).strip() for n in names][:30]
    R["fomcPage"]["rotation"] = re.findall(r"\b(20\d\d)\b", blk)[:10]
st, h = get("https://www.federalreserve.gov/aboutthefed/bios/board/default.htm")
R["boardPage"] = {"status": st, "names": sorted(set(re.findall(r'href="/aboutthefed/bios/board/([a-z]+)\.htm"', h)))[:20] if st == 200 else None}

# 2) 이사회 RSS (위원별)
st, h = get("https://www.federalreserve.gov/feeds/feeds.htm")
feeds = sorted(set(re.findall(r'href="(/feeds/s_t_[a-z_]+\.xml)"', h))) if st == 200 else []
R["boardFeeds"] = {}
for f in feeds:
    s2, x = get("https://www.federalreserve.gov" + f)
    items = re.findall(r"<item>.*?<title>(.*?)</title>.*?<pubDate>(.*?)</pubDate>", x, re.S) if s2 == 200 else []
    R["boardFeeds"][f] = {"status": s2, "n": len(items), "latest": [i[1][:16] + " " + re.sub(r"<!\[CDATA\[|\]\]>", "", i[0])[:60] for i in items[:2]]}
# 연설 본문 길이 시험
st, h = get("https://www.federalreserve.gov/feeds/speeches.xml")
lk = re.findall(r"<link><!\[CDATA\[(https://www.federalreserve.gov/newsevents/speech/[^\]]+)\]\]></link>", h)
if lk:
    s3, x = get(lk[0])
    body = re.sub(r"<[^>]+>", " ", x[x.find('id="article"'):]) if s3 == 200 else ""
    R["boardSpeechBody"] = {"url": lk[0], "status": s3, "words": len(body.split())}

# 3) 지역 연은 12곳 연설 페이지·RSS
BANKS = {
    "Boston": ["https://www.bostonfed.org/feeds/rss_speeches.aspx", "https://www.bostonfed.org/news-and-events/speeches.aspx"],
    "New York": ["https://www.newyorkfed.org/rss/feeds/speeches", "https://www.newyorkfed.org/newsevents/speeches"],
    "Philadelphia": ["https://www.philadelphiafed.org/search-results?searchtype=speeches"],
    "Cleveland": ["https://www.clevelandfed.org/collections/speeches"],
    "Richmond": ["https://www.richmondfed.org/press_room/speeches"],
    "Atlanta": ["https://www.atlantafed.org/news/speeches"],
    "Chicago": ["https://www.chicagofed.org/publications/speeches/speech-archive"],
    "St. Louis": ["https://www.stlouisfed.org/from-the-president/remarks"],
    "Minneapolis": ["https://www.minneapolisfed.org/speeches"],
    "Kansas City": ["https://www.kansascityfed.org/speeches/"],
    "Dallas": ["https://www.dallasfed.org/news/speeches"],
    "San Francisco": ["https://www.frbsf.org/news-and-media/speeches/"],
}
R["banks"] = {}
for b, us in BANKS.items():
    out = []
    for u in us:
        st, h = get(u)
        rss = re.findall(r'<link[^>]+type="application/(?:rss|atom)\+xml"[^>]*href="([^"]+)"', h or "") if st == 200 else []
        dates = re.findall(r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 20\d\d", h or "") if st == 200 else []
        out.append({"url": u, "status": st, "len": len(h or ""), "rss": rss[:3], "isRss": bool(st == 200 and "<rss" in (h or "")[:500]), "dates": dates[:3]})
    R["banks"][b] = out

# 4) BIS 중앙은행 연설 (연준 포함 여부)
st, h = get("https://www.bis.org/cbspeeches/index.htm?m=256")
R["bis"] = {"status": st, "len": len(h or "")}

Path("research/out/fedprobe.json").write_text(json.dumps(R, indent=1, ensure_ascii=False))
print(json.dumps(R, ensure_ascii=False)[:6000])
