# 임시: ICI 주간 MMF 자산 xls 구조 확인용 (확인 후 삭제)
import json, io, urllib.request, os
import pandas as pd
out = {}
H = {"User-Agent": "Mozilla/5.0 (AlphaMining research)"}
for name in ["mm_summary_data_2025.xls", "mm_summary_data_2026.xls", "mm_summary_data.xls"]:
    url = "https://www.ici.org/" + name
    try:
        b = urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30).read()
        r = {"bytes": len(b), "head": b[:8].hex()}
        try:
            xs = pd.read_excel(io.BytesIO(b), sheet_name=None, header=None)
            r["sheets"] = {k: {"shape": list(v.shape), "rows": v.head(40).astype(str).values.tolist()} for k, v in xs.items()}
        except Exception as e:
            r["parse"] = str(e)[:300]
            r["text"] = b[:1500].decode("latin1")
        out[name] = r
    except Exception as e:
        out[name] = {"err": str(e)[:200]}
os.makedirs("research/out", exist_ok=True)
json.dump(out, open("research/out/probe.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: {kk: (vv if kk != "sheets" else list(vv)) for kk, vv in v.items() if kk != "text"} for k, v in out.items()}, default=str)[:2000])
