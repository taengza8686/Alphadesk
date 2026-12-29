"""Yahoo EPS 수정 데이터 갱신 여부 확인 (임시) — 숫자만."""
import yfinance as yf
for t in ["AAPL", "NVDA", "MSFT", "JPM", "XOM"]:
    tk = yf.Ticker(t)
    r = tk.eps_revisions; e = tk.eps_trend
    print("EPSX", t, "rev", r.loc["+1y"].to_dict() if r is not None and "+1y" in r.index else None, "| trend", e.loc["+1y"].round(4).to_dict() if e is not None and "+1y" in e.index else None, flush=True)
