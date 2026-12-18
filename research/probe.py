"""COT 확장 미리보기 (임시)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import yfinance as yf
import cot
px = {}
for s in ["^GSPC", "^NDX", "^RUT", "ZN=F", "^VIX"]:
    px[s] = yf.download(s, start="2015-01-01", auto_adjust=False, progress=False)
    px[s].columns = [c[0] if isinstance(c, tuple) else c for c in px[s].columns]
o = cot.cot_positions(px, 10)
Path("research/out/cot.json").write_text(json.dumps(o, ensure_ascii=False))
print(json.dumps([{k: v for k, v in m.items() if k != "hist"} for m in o["markets"]], ensure_ascii=False))
