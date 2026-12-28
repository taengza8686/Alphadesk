"""지역 연은 공식 연설 목록·RSS 접근 확인 (임시) — 상태·링크 수·RSS 주소만 출력."""
import os, re, requests
s = requests.Session(); s.headers.update({"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research dashboard"})
C = {
 "Boston": ["https://www.bostonfed.org/news-and-events/speeches.aspx", "https://www.bostonfed.org/feeds/speeches.xml"],
 "Philadelphia": ["https://www.philadelphiafed.org/the-economy/speeches"],
 "Cleveland": ["https://www.clevelandfed.org/collections/speeches", "https://www.clevelandfed.org/rss/speeches"],
 "Atlanta": ["https://www.atlantafed.org/news/speeches", "https://www.atlantafed.org/rss/speeches"],
 "Chicago": ["https://www.chicagofed.org/utilities/about-us/speeches", "https://www.chicagofed.org/about-us/president/speeches"],
 "St. Louis": ["https://www.stlouisfed.org/from-the-president/remarks", "https://www.stlouisfed.org/rss/page%20resources/publications/from-the-president"],
 "Minneapolis": ["https://www.minneapolisfed.org/speeches", "https://www.minneapolisfed.org/rss/speeches"],
 "Kansas City": ["https://www.kansascityfed.org/speeches/", "https://www.kansascityfed.org/rss/speeches/"],
 "Dallas": ["https://www.dallasfed.org/news/speeches", "https://www.dallasfed.org/rss/speeches.xml"],
 "San Francisco": ["https://www.frbsf.org/news-and-media/speeches/", "https://www.frbsf.org/feed/?post_type=speeches"],
}
for bank, us in C.items():
    for u in us:
        try:
            r = s.get(u, timeout=25, allow_redirects=True)
            h = r.text
            rss = re.findall(r'<link[^>]+type="application/(?:rss|atom)\+xml"[^>]*href="([^"]+)"', h)[:3]
            items = len(re.findall(r"<item>|<entry>", h))
            sp = sorted(set(re.findall(r'href="([^"]*(?:speech|remarks)[^"]*20\d\d[^"]*)"', h, re.I)))[:3]
            print(bank, "|", u, "|", r.status_code, r.headers.get("content-type", "")[:30], len(h), "| items", items, "| rss", rss, "| sample", sp, flush=True)
        except Exception as e:
            print(bank, "|", u, "| ERR", str(e)[:80], flush=True)
