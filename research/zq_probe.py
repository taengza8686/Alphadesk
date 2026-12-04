"""Yahoo에서 30일 연방기금 선물(ZQ) 월물 시세를 받을 수 있는지 점검."""
import json, datetime as dt
import yfinance as yf
codes = "FGHJKMNQUVXZ"
today = dt.date.today()
syms = []
for k in range(0, 14):
    y, m = today.year + (today.month - 1 + k) // 12, (today.month - 1 + k) % 12 + 1
    syms.append(f"ZQ{codes[m-1]}{str(y)[-2:]}.CBT")
syms += ["ZQ=F"]
out = {}
for s in syms:
    try:
        h = yf.Ticker(s).history(period="10d")
        out[s] = None if h.empty else [str(h.index[-1].date()), round(float(h["Close"].iloc[-1]), 4), len(h)]
    except Exception as e:
        out[s] = "ERR " + str(e)[:60]
print("::notice title=ZQ probe::" + json.dumps(out))
