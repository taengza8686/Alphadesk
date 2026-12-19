"""Groq 모델·한도 확인 (임시)."""
import json, os, requests
k = os.environ["GROQ_API_KEY"].strip(); H = {"Authorization": f"Bearer {k}"}
ids = [m["id"] for m in requests.get("https://api.groq.com/openai/v1/models", headers=H, timeout=20).json()["data"]]
print("모델", sorted(ids), flush=True)
for m in ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.1-8b-instant", "llama-3.3-70b-versatile", "meta-llama/llama-4-scout-17b-16e-instruct", "qwen/qwen3-32b"]:
    if m not in ids: continue
    r = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=H, timeout=60, json={"model": m, "messages": [{"role": "user", "content": "Reply JSON {\"a\":1}"}]})
    print("한도", m, r.status_code, {h: r.headers.get(h) for h in ["x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "retry-after"]}, r.text[:120] if r.status_code != 200 else "", flush=True)
