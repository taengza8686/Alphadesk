"""Groq 묶음 크기 시험 (임시)."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from llm_fallback import Fallback
import fedspeak
fb = Fallback()
base = ["{w} says inflation still too high, more hikes may be needed", "{w} sees room for rate cuts as labor market cools", "{w} speaks on bank capital rules", "{w}: policy is in a good place, no rush"]
names = ["Waller", "Hammack", "Logan", "Barr", "Goolsbee", "Musalem"]
payload = [{"i": k, "official": names[k % 6], "text": base[k % 4].format(w=names[k % 6])} for k in range(30)]
for n in range(3):
    t = time.time()
    out = fb.ask_json(fedspeak.RULE + "Each text is a news headline. Return a JSON array of {\"i\": index, \"score\": -2..2 or null, \"why\": 한국어 15자 이내 근거}.\n" + json.dumps(payload, ensure_ascii=False), deadline=time.time() + 200)
    ok = isinstance(out, list) and len(out) == 30
    print("채점", n, round(time.time() - t, 1), "초", ok, json.dumps(out[:4] if isinstance(out, list) else out, ensure_ascii=False)[:300], flush=True)
heads = [f"{names[k%6]} comments move Treasury yields as investors weigh {k} data points" for k in range(40)]
t = time.time()
out = fb.ask_json("다음 영어 금융·경제 뉴스 문장들을 자연스러운 한국어로 번역하세요. 같은 순서·같은 개수의 JSON 문자열 배열만 출력하세요.\n" + json.dumps(heads), deadline=time.time() + 200)
print("번역 40건", round(time.time() - t, 1), "초", isinstance(out, list) and len(out), flush=True)
print(fb.summary(), flush=True)
