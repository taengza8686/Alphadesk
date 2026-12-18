"""Fed speak 시간 점검 (결과는 비공개 아티팩트)."""
import datetime as dt, os, sys, time, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fedspeak
Path("research/art").mkdir(parents=True, exist_ok=True)
t = time.time()
o = fedspeak.fed_speak(Path("research/art/c.json"), os.environ.get("GEMINI_API_KEY"), os.environ.get("SEC_USER_AGENT") or "AlphaMining research", None, dt.date(2026, 12, 18), print)
print("총", round(time.time() - t), "초", json.dumps({"sum": o["sum"], "counts": o["counts"], "gem": o["gem"], "n": len(o["cards"])}, ensure_ascii=False), flush=True)
