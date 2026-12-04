"""00 Risk Regime › 매매 시그널 — 논문 기반 추세·변동성 모델 (research/timing_signals.py에서 검증한 규칙 그대로).

보유 비중 = 추세 점수 × 변동성 조절
  추세 점수 = (① 지수 > 200일선 + ② 월말 지수 > 10개월선 + ③ 12개월 총수익 > 단기국채) ÷ 3
             (Siegel 1994 · Faber 2007 · Moskowitz·Ooi·Pedersen 2012)
  변동성 조절 = min(1, 16% ÷ 지난 21일 실현변동성)  (Moreira·Muir 2017)
이벤트
  매수 알림: VIX가 최근 10일 안에 30 이상이었다가 10일 평균 아래로 내려옴(공포 정점 통과)
  위험 알림: Baa 회사채 − 10년 국채 스프레드가 3개월 새 0.75%p 이상 확대
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

SYMBOLS = ["^GSPC", "^SP500TR", "^VIX", "^IRX"]
LABELS = {3: ("매수 유지", "세 가지 추세 신호가 모두 상승 — 주식 비중 유지"), 2: ("부분 보유", "추세 신호 3개 중 2개 상승 — 비중 일부 축소"),
          1: ("방어", "추세 신호 3개 중 1개만 상승 — 비중 크게 축소"), 0: ("매도·현금", "추세 신호 모두 하락 — 현금(단기국채) 대기")}


def _c(px, s):
    d = px.get(s)
    return None if d is None or d.empty else d["Close"].astype(float)


def timing_signals(px: dict, baa: pd.Series | None = None) -> dict | None:
    spx = _c(px, "^GSPC")
    if spx is None or len(spx) < 300:
        return None
    tr = _c(px, "^SP500TR"); tr = (tr.reindex(spx.index).ffill() if tr is not None else spx)
    vix = _c(px, "^VIX"); vix = vix.reindex(spx.index).ffill(limit=3) if vix is not None else None
    irx = _c(px, "^IRX"); rf = (irx.reindex(spx.index).ffill() / 100 / 252).fillna(0) if irx is not None else pd.Series(0.0, index=spx.index)
    lr = np.log(spx / spx.shift(1))
    rv21 = np.sqrt((lr ** 2).rolling(21).sum() * 12) * 100           # 21일 실현분산 × 12 = 연환산(%) — 연구 스크립트와 동일
    sma = spx.rolling(200).mean()
    s1 = (spx > sma).astype(float)
    m = spx.resample("ME").last(); m10 = m.rolling(10).mean()
    s2 = (m > m10).astype(float).reindex(spx.index, method="ffill")
    r12 = np.log(tr / tr.shift(252)); rf12 = np.log(1 + rf).rolling(252).sum()
    s3 = (r12 > rf12).astype(float)
    trend = (s1 + s2 + s3) / 3
    vs = (16 / rv21).clip(0, 1)
    expo = trend * vs
    i = -1
    n_on = int(round(trend.iloc[i] * 3))
    lab, desc = LABELS[n_on]
    # 이벤트
    ev = {}
    if vix is not None:
        cap = (vix.shift(1).rolling(10).max() >= 30) & (vix < vix.rolling(10).mean()) & (vix.shift(1) >= vix.shift(1).rolling(10).mean())
        d = cap[cap].index
        ev["vixCap"] = {"last": str(d[-1].date()) if len(d) else None, "active": bool(len(d) and (spx.index[-1] - d[-1]).days <= 30),
                        "vix": round(float(vix.iloc[-1]), 2), "vixMax10": round(float(vix.iloc[-10:].max()), 2)}
    if baa is not None and len(baa) > 100:
        b = baa.reindex(spx.index).ffill(limit=5)
        w = (b - b.shift(63) >= 0.75)
        d = w[w & ~w.shift(1).fillna(False)].index
        ev["creditWiden"] = {"last": str(d[-1].date()) if len(d) else None, "active": bool(w.iloc[-1]),
                             "spread": round(float(b.iloc[-1]), 2), "chg3m": round(float(b.iloc[-1] - b.iloc[-64]), 2) if len(b) > 64 else None}
    # 최근 신호 전환 이력
    changes = []
    tn = (trend * 3).round()
    ch = tn[tn.diff().fillna(0) != 0]
    for t, v in ch.iloc[-12:].items():
        changes.append({"d": str(t.date()), "n": int(v), "label": LABELS[int(v)][0], "spx": round(float(spx.loc[t]), 2)})
    h = spx.index[-520:]
    hist = {"d": [str(x.date()) for x in h], "spx": [round(float(spx.loc[x]), 2) for x in h], "sma": [None if pd.isna(sma.loc[x]) else round(float(sma.loc[x]), 2) for x in h],
            "trend": [round(float(trend.loc[x]), 3) for x in h], "expo": [None if pd.isna(expo.loc[x]) else round(float(expo.loc[x]), 3) for x in h]}
    bt = None
    p = Path("research/out/timing_signals.json")
    if p.exists():
        try:
            j = json.loads(p.read_text())
            keep = ["BUYHOLD", "TREND3", "TREND3xVOL", "FABER10M", "SMA200", "TSMOM12", "VOLMGD", "VRP", "CREDIT", "REGIME50"]
            bt = {"asOf": j.get("asOf"), "start": j.get("start"), "strategies": {k: j["strategies"].get(k) for k in keep if k in j["strategies"]},
                  "events": j.get("events"), "base": j.get("base")}
        except Exception:  # noqa: BLE001
            bt = None
    f = lambda x: None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), 4)  # noqa: E731
    return {"asOf": str(spx.index[-1].date()), "label": lab, "desc": desc, "nOn": n_on, "trend": f(trend.iloc[i]), "volScale": f(vs.iloc[i]), "exposure": f(expo.iloc[i]),
            "comps": {"sma200": {"on": bool(s1.iloc[i]), "px": f(spx.iloc[i]), "ma": f(sma.iloc[i]), "gap": f((spx.iloc[i] / sma.iloc[i] - 1) * 100)},
                      "faber10m": {"on": bool(s2.iloc[i]), "monthEnd": str(m.index[-2].date()) if len(m) > 1 else None,
                                   "mPx": f(m.iloc[-2]) if spx.index[-1] < m.index[-1] else f(m.iloc[-1]), "ma10": f(m10.iloc[-2]) if spx.index[-1] < m.index[-1] else f(m10.iloc[-1])},
                      "tsmom12": {"on": bool(s3.iloc[i]), "ret12": f((math.exp(r12.iloc[i]) - 1) * 100), "rf12": f((math.exp(rf12.iloc[i]) - 1) * 100)},
                      "vol": {"rv21": f(rv21.iloc[i]), "target": 16}},
            "events": ev, "changes": changes, "hist": hist, "backtest": bt}
