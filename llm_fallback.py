"""Gemini가 과부하·한도로 실패했을 때 쓰는 대체 AI (OpenAI 호환 API).

순서: Groq(GROQ_API_KEY) → Cloudflare Workers AI(CF_AI_TOKEN + CLOUDFLARE_ACCOUNT_ID, 선택).
키가 없는 단계는 건너뛴다. 인증 오류·한도(429)가 이어지면 그 빌드 동안 꺼진다.
(GitHub Models는 2026-07-30 서비스 종료로 제외)
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

_ACC = (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or "").strip()
PROVIDERS = [
    {"name": "Groq", "env": "GROQ_API_KEY", "url": "https://api.groq.com/openai/v1/chat/completions",
     "catalog": "https://api.groq.com/openai/v1/models",
     "prefer": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "qwen/qwen3-32b", "llama-3.1-8b-instant"]},
    {"name": "Workers AI", "env": "CF_AI_TOKEN", "url": f"https://api.cloudflare.com/client/v4/accounts/{_ACC}/ai/v1/chat/completions",
     "catalog": None, "prefer": ["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/openai/gpt-oss-120b"]},
]


def _extract_json(txt: str):
    txt = txt.strip()
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt)
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
    try:
        return json.loads(txt)
    except Exception:  # noqa: BLE001
        m = re.search(r"(\[.*\]|\{.*\})", txt, re.S)
        return json.loads(m.group(1)) if m else None


class Fallback:
    def __init__(self):
        self.p = []
        for p in PROVIDERS:
            key = (os.environ.get(p["env"]) or "").strip()
            if key:
                self.p.append({**p, "key": key, "models": None, "dead": False, "fails": 0, "calls": 0, "ok": 0})
        self.used: dict[str, int] = {}

    @property
    def available(self) -> bool:
        return any(not p["dead"] for p in self.p)

    def _models(self, p) -> list[str]:
        if p["models"] is None:
            ids = []
            if not p["catalog"]:
                p["models"] = p["prefer"][:2]
                return p["models"]
            try:
                r = requests.get(p["catalog"], headers={"Authorization": f"Bearer {p['key']}"}, timeout=20)
                j = r.json()
                rows = j.get("data", j) if isinstance(j, dict) else j
                ids = [str(m.get("id")) for m in rows if isinstance(m, dict) and m.get("id")]
            except Exception:  # noqa: BLE001
                pass
            low = {i.lower(): i for i in ids}
            p["models"] = [low[m.lower()] for m in p["prefer"] if m.lower() in low] or p["prefer"][:2]
        return p["models"]

    def ask_json(self, prompt: str, timeout: float = 60, deadline: float | None = None):
        """JSON(배열·객체)을 돌려받는다. 모든 단계가 실패하면 None."""
        for p in self.p:
            if p["dead"]:
                continue
            for model in self._models(p):
                if deadline and time.time() > deadline:
                    return None
                try:
                    r = requests.post(p["url"], timeout=(10, timeout), headers={"Authorization": f"Bearer {p['key']}", "Content-Type": "application/json"},
                                      json={"model": model, "temperature": 0.1, "messages": [
                                          {"role": "system", "content": "Reply with valid JSON only, no commentary."},
                                          {"role": "user", "content": prompt}]})
                    p["calls"] += 1
                    if r.status_code == 429:
                        p["fails"] += 1
                        if p["fails"] >= 3:
                            p["dead"] = True
                        break           # 한도: 이 제공자 다음 모델 대신 다음 제공자로
                    if r.status_code in (401, 403):
                        p["dead"] = True
                        break
                    if r.status_code >= 400:
                        continue        # 모델 없음 등: 다음 모델
                    out = _extract_json(r.json()["choices"][0]["message"]["content"])
                    if out is not None:
                        p["ok"] += 1
                        self.used[f"{p['name']}:{model}"] = self.used.get(f"{p['name']}:{model}", 0) + 1
                        return out
                except Exception:  # noqa: BLE001
                    p["fails"] += 1
                    if p["fails"] >= 5:
                        p["dead"] = True
                    break
        return None

    def summary(self) -> str:
        if not self.p:
            return "대체 AI 없음"
        return " · ".join(f"{p['name']} 성공 {p['ok']}/{p['calls']}{' (한도 도달)' if p['dead'] else ''}" for p in self.p)
