"""Groq 연결 시험 (임시)."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from llm_fallback import Fallback
fb = Fallback()
print("제공자:", [p["name"] for p in fb.p], flush=True)
for p in fb.p:
    print(p["name"], "모델:", fb._models(p), flush=True)
heads = ["Fed's Hammack Sees a Few More Rate Hikes in 2027", "Nvidia shares fall 3% as chip export rules tighten", "Treasury yields climb after strong jobs data"]
t = time.time()
out = fb.ask_json("다음 영어 금융·경제 뉴스 문장들을 자연스러운 한국어로 번역하세요. 같은 순서·같은 개수의 JSON 문자열 배열만 출력하세요.\n" + json.dumps(heads))
print("번역", round(time.time() - t, 1), "초:", json.dumps(out, ensure_ascii=False), flush=True)
t = time.time()
out = fb.ask_json('Score each headline about a Fed official for monetary-policy stance from -2 (very dovish) to +2 (very hawkish). Return JSON array of numbers.\n' + json.dumps(["Waller says rate cuts are appropriate as labor market cools", "Hammack warns inflation remains too high, sees more hikes"]))
print("채점", round(time.time() - t, 1), "초:", json.dumps(out), flush=True)
print(fb.summary(), json.dumps(fb.used), flush=True)
