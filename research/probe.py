"""Cloudflare Workers AI 연결 시험 (임시)."""
import json, os, requests
acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID", ""); tok = os.environ.get("CLOUDFLARE_API_TOKEN", "")
print("계정·토큰 있음", bool(acc), bool(tok), flush=True)
heads = ["Fed's Hammack Sees a Few More Rate Hikes in 2027", "Nvidia shares fall 3% as chip export rules tighten"]
for m in ["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/openai/gpt-oss-120b"]:
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/v1/chat/completions", timeout=90,
                      headers={"Authorization": f"Bearer {tok}"},
                      json={"model": m, "messages": [{"role": "user", "content": "다음 영어 금융 뉴스를 한국어로 번역해 같은 개수의 JSON 문자열 배열만 출력: " + json.dumps(heads)}]})
    try:
        j = r.json(); out = j["choices"][0]["message"]["content"] if "choices" in j else json.dumps(j.get("errors"), ensure_ascii=False)
    except Exception:
        out = r.text[:200]
    print("CF", m, r.status_code, out[:300].replace("\n", " "), flush=True)
