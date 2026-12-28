"""새 연은 연설 수집 함수 실제 시험 (임시)."""
import os, sys, requests
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fedspeak as f
s = requests.Session(); s.headers["User-Agent"] = os.environ.get("SEC_USER_AGENT") or "AlphaMining research dashboard"
meta = {}
for nm, fn in [("Boston", lambda: f.boston_speeches(s, "Susan M. Collins", meta)), ("KC", lambda: f.kc_speeches(s, "Jeffrey R. Schmid", meta)),
               ("Cleveland", lambda: f.cleveland_speeches(s, "Beth M. Hammack")), ("Dallas", lambda: f.dallas_speeches(s, "Lorie K. Logan"))]:
    try:
        r = fn(); print(nm, len(r), [(x["d"], x["title"][:45]) for x in r[:5]], flush=True)
    except Exception as e:
        print(nm, "ERR", e, flush=True)
print("meta", len(meta), sum(1 for v in meta.values() if v.get("d")), sum(1 for v in meta.values() if v.get("ok")))
for u, v in list(meta.items())[:12]: print("  ", u[-55:], v)
