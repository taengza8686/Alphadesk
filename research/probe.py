import sys, datetime as dt, numpy as np, pandas as pd, tempfile, pathlib
sys.path.insert(0, '.')
import gex
out = gex.market_gamma(print, pathlib.Path(tempfile.mkdtemp()) / "h.json")
for k in ("spx", "ndx"):
    g = out[k]
    print(f"== {k}: 순감마 {g['net']:+.2f} (콜 {g['callG']:+.2f} · 풋 {g['putG']:+.2f}) 전환 {g['flip']} ({g['flipPct']}%) 콜벽 {g['callWall']} 풋벽 {g['putWall']} 만기별 {g['byDte']} legs {g['legs']}")
    b = g['bars']['all']; top = sorted(range(len(b['k'])), key=lambda i: -abs(b['c'][i] + b['p'][i]))[:8]
    print("   큰 행사가:", [(b['k'][i], round(b['c'][i], 2), round(b['p'][i], 2)) for i in top])
    pr = g['profile']; print("   곡선(−10/−5/0/+5/+10%):", [pr['y'][i] for i in (0, 10, 20, 30, 40)])
