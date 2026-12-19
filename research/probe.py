"""Groq 키 확인 (임시)."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from llm_fallback import Fallback
print("GROQ 키 길이", len((os.environ.get("GROQ_API_KEY") or "").strip()), flush=True)
fb = Fallback()
out = fb.ask_json('다음 문장을 한국어로 번역해 JSON 문자열 배열로만 출력: ["Treasury yields climb after strong jobs data"]')
print("결과", json.dumps(out, ensure_ascii=False), fb.summary(), flush=True)
