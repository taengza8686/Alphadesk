"""대체 AI(GitHub Models·Groq) 연결 시험 (임시)."""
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
out = fb.ask_json("다음 영어 금융 뉴스 문장들을 한국어로 번역하세요. 같은 순서·같은 개수의 JSON 문자열 배열만 출력.\n" + json.dumps(heads))
print("번역", round(time.time() - t, 1), "초:", json.dumps(out, ensure_ascii=False), flush=True)
print(fb.summary(), json.dumps(fb.used), flush=True)
import os, requests
for m in ["openai/gpt-4.1-mini", "openai/gpt-4o-mini"]:
    r = requests.post("https://models.github.ai/inference/chat/completions", headers={"Authorization": f"Bearer {os.environ.get('GITHUB_TOKEN','')}", "Content-Type": "application/json"},
                      json={"model": m, "messages": [{"role": "user", "content": "Say OK in JSON {\"a\":\"ok\"}"}]}, timeout=60)
    print("직접", m, r.status_code, r.text[:300], flush=True)
