import json, os, sys, time
from pathlib import Path
sys.path.insert(0, ".")
import build_data as bd
import etf
uni = json.loads(Path("etf_universe.json").read_text())["etfs"]
out, cache = Path("/tmp/etf_out"), Path(".cache")
sec = bd.SecClient(os.environ.get("SEC_USER_AGENT") or "AlphaDesk research@example.com")
t0 = time.time()
res = etf.build(uni, bd.download_prices, out, cache, bd.warn, bd.dump, sec)
print("elapsed", round(time.time() - t0), "s")
it = res["items"]
print("asOf", res["asOf"])
print("ACTIVE:", [(x["t"], x["typeSrc"]) for x in it if x["type"] == "Active"])
print("SRC:", {s: sum(1 for x in it if x["typeSrc"] == s) for s in set(x["typeSrc"] for x in it)})
print("BENCH:", [(x["t"], x["bench"]) for x in it if x.get("bench")][:60])
print("NOPX:", [x["t"] for x in it if x.get("px") is None])
for t in ["SPY", "SMH", "EWY", "ARKK", "SMOG", "PKB", "NERD", "FOTO", "LYTE", "URNM"]:
    x = next(i for i in it if i["t"] == t)
    print(t, x["type"], x["typeSrc"], x.get("bench"), x.get("fee"), x.get("aum"), x.get("asOf"), x.get("first"), x.get("r1Y"), x.get("r10Y"), (x.get("top") or [[None]])[0])
json.dump([{k: x.get(k) for k in ("t", "type", "typeSrc", "bench", "fee", "aum", "asOf", "first", "r1D", "r1Y")} for x in it], open("research/out/etf_build_check.json", "w"), ensure_ascii=False, indent=0)
