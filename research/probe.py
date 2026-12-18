"""01-9 데이터 출처 2차 점검 (임시)."""
import json, os, re, time
from pathlib import Path
from urllib.parse import quote
import requests
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "AlphaMining research taengza8686@users.noreply.github.com"}
R = {}
def get(u, t=40):
    try:
        r = requests.get(u, headers=UA, timeout=t); return r.status_code, r.text
    except Exception as e:
        return None, str(e)[:100]
st, h = get("https://www.federalreserve.gov/monetarypolicy/fomc.htm")
i = h.find("Committee Members"); R["fomcRaw"] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", h[i:i + 5000]))[:2500]
for u in ["https://www.federalreserve.gov/aboutthefed/federal-reserve-system.htm", "https://www.federalreserve.gov/aboutthefed/structure-federal-reserve-banks.htm",
          "https://www.federalreserve.gov/aboutthefed/bios/banks/default.htm", "https://www.federalreserve.gov/monetarypolicy/fomc-participants.htm"]:
    st, h = get(u); txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "|", h))
    R.setdefault("presPages", []).append([u, st, [m for m in re.findall(r"\|([A-Z][a-zA-Z\.\- ]{5,40})\|[ |]*President", txt)][:15], txt[txt.find("President"):txt.find("President") + 400] if st == 200 else ""])
for y in (2024, 2025, 2026):
    st, h = get(f"https://www.federalreserve.gov/newsevents/{y}-speeches.htm")
    links = re.findall(r'href="(/newsevents/speech/([a-z]+)(\d{8})[a-z]\.htm)"', h) if st == 200 else []
    R.setdefault("boardYear", {})[y] = {"status": st, "n": len(links), "who": sorted({l[1] for l in links})}
# 은행별: 연설 링크 패턴 찾기
BANKS = {"New York": "https://www.newyorkfed.org/newsevents/speeches", "Cleveland": "https://www.clevelandfed.org/collections/speeches",
         "Atlanta": "https://www.atlantafed.org/news/speeches", "Chicago": "https://www.chicagofed.org/publications/speeches/speech-archive",
         "St. Louis": "https://www.stlouisfed.org/from-the-president/remarks", "Minneapolis": "https://www.minneapolisfed.org/speeches",
         "Dallas": "https://www.dallasfed.org/news/speeches", "Kansas City": "https://www.kansascityfed.org/speeches/",
         "Boston": "https://www.bostonfed.org/feeds/rss_speeches.xml", "Richmond": "https://www.richmondfed.org/press_room/speeches?cc_view=rss",
         "San Francisco": "https://www.frbsf.org/news-and-media/speeches/?feed=rss2"}
for b, u in BANKS.items():
    st, h = get(u)
    hrefs = re.findall(r'href="([^"]+)"', h or "")
    sp = [x for x in hrefs if re.search(r"speech|remarks", x, re.I) and re.search(r"20(2[4-7])", x)]
    items = re.findall(r"<item>.*?<title>(.*?)</title>.*?<pubDate>(.*?)</pubDate>", h or "", re.S)
    R.setdefault("banks", {})[b] = {"status": st, "len": len(h or ""), "speechLinks": len(sp), "sample": sp[:4], "rssItems": len(items), "rssSample": [(re.sub(r"<!\[CDATA\[|\]\]>", "", a)[:70], d[:16]) for a, d in items[:3]]}
# 구글 뉴스 헤드라인
for nm in ["Waller", "Hammack", "Logan", "Kashkari", "Paulson", "Warsh", "Musalem"]:
    q = quote(f'"{nm}" Fed when:14d')
    st, h = get(f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en")
    items = re.findall(r"<item><title>(.*?)</title>.*?<pubDate>(.*?)</pubDate>", h or "", re.S)
    R.setdefault("gnews", {})[nm] = {"status": st, "n": len(items), "sample": [(t[:110], d[:16]) for t, d in items[:4]]}
    time.sleep(1)
Path("research/out/fedprobe2.json").write_text(json.dumps(R, indent=1, ensure_ascii=False))
# Gemini 채점 시험
key = (os.environ.get("GEMINI_API_KEY") or "").strip()
if key:
    heads = [x[0] for v in R["gnews"].values() for x in v["sample"]][:12]
    prompt = ("Rate each headline about a Federal Reserve official for monetary policy stance. Score -2 (strongly dovish: favors rate cuts/easing) to +2 (strongly hawkish: favors hikes/holding tight), 0 neutral; null if not about monetary policy. Return JSON array of {\"i\":index,\"score\":number|null,\"why\":short Korean reason}.\n"
              + json.dumps(list(enumerate(heads)), ensure_ascii=False))
    for model in ["gemini-flash-lite-latest", "gemini-flash-latest"]:
      try:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", params={"key": key}, timeout=240,
                          json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}})
        R.setdefault("gemini", []).append([model, r.status_code])
        if r.status_code == 200:
            R["geminiOut"] = {"heads": heads, "out": json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])}
            break
      except Exception as e:
        R.setdefault("gemini", []).append([model, str(e)[:80]])
Path("research/out/fedprobe2.json").write_text(json.dumps(R, indent=1, ensure_ascii=False))
