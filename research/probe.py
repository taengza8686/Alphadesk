"""Yahoo 12/22 일봉 결측 확인 (임시)."""
import yfinance as yf, requests
for s in ["AAPL", "NVDA", "SPY"]:
    d = yf.download(s, period="1mo", interval="1d", auto_adjust=False, progress=False)
    print(s, d.tail(4)[["Open", "Close", "Volume"]].round(2).to_string().replace("\n", " | "), flush=True)
r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/AAPL", params={"range": "1mo", "interval": "1d"}, headers={"User-Agent": "Mozilla/5.0 (AlphaDesk personal dashboard)"}, timeout=20).json()
j = r["chart"]["result"][0]; import datetime as dt
print("chart", [(dt.datetime.utcfromtimestamp(t).strftime("%m-%d"), c) for t, c in zip(j["timestamp"][-4:], j["indicators"]["quote"][0]["close"][-4:])], flush=True)
