import os, sys, json
sys.path.insert(0, ".")
import build_data as bd
bd.SEC_MAIN = bd.SecClient(os.environ.get("SEC_USER_AGENT") or "AlphaDesk research@example.com")
res = bd.ndx100_from_sec_nport({})
print("RESULT", res[1] if res else None, len(res[0]) if res else 0)
print("TICKERS", res[0] if res else None)
