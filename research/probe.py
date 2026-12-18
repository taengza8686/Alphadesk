"""01-9 미리보기용 실행 (결과는 비공개 아티팩트로만 업로드)."""
import datetime as dt, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pandas as pd, requests
import fedspeak
KEY = os.environ.get("FRED_API_KEY", "")
j = requests.get("https://api.stlouisfed.org/fred/series/observations", params={"series_id": "DGS2", "api_key": KEY, "file_type": "json", "observation_start": "2024-06-01"}, timeout=60).json()
dgs2 = pd.Series({pd.Timestamp(o["date"]): float(o["value"]) for o in j["observations"] if o["value"] not in (".", "")}).sort_index()
Path("research/art").mkdir(parents=True, exist_ok=True)
o = fedspeak.fed_speak(Path("research/art/fedspeak_cache.json"), os.environ.get("GEMINI_API_KEY"), os.environ.get("SEC_USER_AGENT") or "AlphaMining research",
                       dgs2, dt.date(2026, 12, 18), print, cap_calls=260, budget=2700, bf_per_run=12)
Path("research/art/fedspeak.json").write_text(json.dumps(o, ensure_ascii=False))
print(json.dumps({"sum": o["sum"], "counts": o["counts"], "gem": o["gem"], "cards": [(c["name"], c["title"], c["voter"], c["now"], c["n"], c["prior"], c["priorN"], len(c["dissents"])) for c in o["cards"]]}, ensure_ascii=False))
