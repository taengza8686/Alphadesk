"""지역 연은 공식 연설 목록 구조 확인 (임시)."""
import os, re, requests, html
s = requests.Session(); s.headers.update({"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research dashboard"})
def items(u):
    x = s.get(u, timeout=25).text
    its = re.findall(r"<item>(.*?)</item>", x, re.S)
    out = []
    for it in its[:6]:
        g = lambda tag: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.findall(rf"<{tag}[^>]*>(.*?)</{tag}>", it, re.S) or [""])[0])).strip()[:90]
        out.append((g("pubDate")[:16], g("title")[:70], g("link")[-70:], (g("dc:creator") or g("author"))[:30]))
    return len(its), out
for u in ["https://www.bostonfed.org/feeds/rss_speeches.xml", "https://www.dallasfed.org/rss/speeches.xml", "https://www.frbsf.org/news-and-media/speeches/?feed=rss2"]:
    try:
        n, o = items(u); print("RSS", u, n); [print("   ", r) for r in o]
    except Exception as e: print("RSS", u, "ERR", e)
pages = {"Cleveland": "https://www.clevelandfed.org/collections/speeches", "Atlanta": "https://www.atlantafed.org/news/speeches",
         "St. Louis": "https://www.stlouisfed.org/from-the-president/remarks", "Minneapolis": "https://www.minneapolisfed.org/speeches",
         "Kansas City": "https://www.kansascityfed.org/speeches/", "Chicago": "https://www.chicagofed.org/", "Philadelphia": "https://www.philadelphiafed.org/the-economy/speeches"}
for b, u in pages.items():
    try:
        h = s.get(u, timeout=25).text
        hs = [x for x in dict.fromkeys(re.findall(r'href="([^"#]+)"', h)) if re.search(r"speech|remark", x, re.I)]
        print("PAGE", b, len(hs), hs[:8], flush=True)
        dates = re.findall(r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 20\d\d", h)[:4]
        print("     dates", dates, "| api", re.findall(r'["\'](/api/[^"\']{0,80})', h)[:3])
    except Exception as e: print("PAGE", b, "ERR", e)
