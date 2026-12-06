"""히트맵 1D 수치 점검 — 배포된 summary.json의 값과 Yahoo 일봉을 비교 (일회성)."""
import json, sys, requests
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_data import download_prices, returns_block, last_closed_session  # noqa: E402
T = ["NVDA", "AVGO", "AMD", "MSFT", "ORCL", "AAPL"]
out = {"lastClosed": str(last_closed_session())}
for url in ["https://taengza8686.github.io/Alphadesk/data/summary.json"]:
    try:
        r = requests.get(url, timeout=60); d = r.json()
        st = {s["ticker"]: s for s in d.get("stocks", [])}
        out["deployed"] = {"status": r.status_code, "generated": d.get("generatedAt") or d.get("asOf") or d.get("updated"),
                           "keys": list(d.keys())[:40],
                           "rows": {t: {k: st.get(t, {}).get(k) for k in ("price", "r1D", "r1W", "asOf", "lastDate", "mktCap")} for t in T}}
        out["deployed"]["sample"] = {k: v for k, v in st.get("NVDA", {}).items() if not isinstance(v, (list, dict))}
    except Exception as ex:  # noqa: BLE001
        out["deployedErr"] = str(ex)[:300]
px = download_prices(T, 1)
for t, df in px.items():
    out.setdefault("yahoo", {})[t] = {"last3": [[str(i.date()), round(float(c), 2)] for i, c in df["Close"].tail(3).items()], "r1D": returns_block(df["Close"])["r1D"]}
s = json.dumps(out, ensure_ascii=False, default=str)
for i in range(0, len(s), 3500):
    print(f"::notice title=HeatProbe {i // 3500}::" + s[i:i + 3500])
Path("research/out").mkdir(parents=True, exist_ok=True)
Path("research/out/heat_probe.json").write_text(s)
