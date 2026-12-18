"""00-12 미리보기 출력 (임시)."""
import datetime as dt, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import epsrev
m = json.loads(Path("research/sp500_meta.json").read_text())
t = [x.strip() for x in Path("research/sp500.txt").read_text().split() if x.strip()]
o = epsrev.eps_revisions(t, m["caps"], m["sec"], Path("/tmp/eh.json"), dt.date(2026, 12, 17))
Path("research/out/epsrev.json").write_text(json.dumps(o, ensure_ascii=False))
print(json.dumps({k: v for k, v in o.items() if k != "hist"}, ensure_ascii=False)[:3000])
