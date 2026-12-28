"""지역 연은 공식 연설 목록 구조 확인 3 (임시)."""
import os, re, requests, html
s = requests.Session(); s.headers.update({"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research dashboard"})
def near(h, pat, n=6, w=260):
    out = []
    for m in list(re.finditer(pat, h))[:n]:
        seg = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", h[m.start():m.start() + w]))
        out.append(seg[:w])
    return out
h = s.get("https://www.bostonfed.org/news-and-events/speeches.aspx", timeout=25).text
print("BOS", near(h, r'href="/news-and-events/speeches/202[56]/', 5))
h = s.get("https://www.kansascityfed.org/speeches/", timeout=25).text
print("KC", near(h, r'href="/speeches/[a-z0-9-]+/"', 5, 400))
h = s.get("https://www.atlantafed.org/en/news-and-events/speeches", timeout=25).text
print("ATL", len(h), near(h, r'href="[^"]*speeches/20\d\d[^"]*"', 5, 300))
x = s.get("https://www.frbsf.org/feed/?post_type=speeches", timeout=25).text
print("SF", [(re.findall(r"<title>(.*?)</title>", it)[0][:60], re.findall(r"<link>(.*?)</link>", it)[0][-60:], (re.findall(r"<pubDate>(.*?)</pubDate>", it) or [""])[0][:16]) for it in re.findall(r"<item>(.*?)</item>", x, re.S)[:5]])
h = s.get("https://www.clevelandfed.org/collections/speeches", timeout=25).text
print("CLE", near(h, r'sp-20\d{6}', 3, 200), re.findall(r'"(https?://[^"]*(?:json|api|search)[^"]*)"', h)[:5])
for u in ["https://fraser.stlouisfed.org/series/statements-speeches-presidents-federal-reserve-bank-cleveland-3764", "https://fraser.stlouisfed.org/api/"]:
    try:
        r = s.get(u, timeout=25); print("FRASER", u, r.status_code, len(r.text))
    except Exception as e: print("FRASER", u, "ERR", e)
