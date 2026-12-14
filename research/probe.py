"""노무라식 CTA 근사 모델 실데이터 점검."""
import sys; sys.path.insert(0, ".")
import numpy as np, pandas as pd
import build_data as B, cta
px = B.download_prices(cta.SYMBOLS, 8)
o = cta.cta_flows(px)
N = o["nom"]; print("asOf", o["asOf"], "글로벌 기본", o["total"]["global"], "노무라식", N["global"], "1주 보합", N["w1"])
for a in o["assets"]:
    n = a["nom"]; print(f"{a['name']:<14} 기본 {a['S']*100:+5.0f}% 노무라 {n['pct']:+4d}% 노출 {n['notional']:+6.1f} 비중 {n['w']} 신호 {n['g']} 트리거 {n['trig']} 거리 {n['dist']} 보합1주 {n['flows']['w1']['flat']}")
H = N["spx"]; df = pd.DataFrame({k: H[k] for k in H if k != "d"}, index=pd.to_datetime(H["d"]))
w = df[[f"w{h}" for h in cta.NOM_H]]
print("최근 2년 최대 비중 분포:", w.idxmax(axis=1).value_counts().to_dict(), "최대 비중 평균", round(w.max(axis=1).mean(), 3), "최대값", round(w.max(axis=1).max(), 3))
print("월말 비중:"); print(w.resample("ME").last().round(2).tail(14).to_string())
print("S 월말:", df["S"].resample("ME").last().round(2).tail(14).to_dict())
print("기본·노무라 신호 상관", round(df["S"].corr(df["base"]), 2), "부호 일치율", round(float((np.sign(df["S"]) == np.sign(df["base"])).mean()), 2))
