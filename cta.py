"""00 Market Analysis › Projected CTA Flows — 추세추종(CTA) 자금의 포지션·트리거 레벨·시나리오별 예상 매매를 공개 방법론으로 근사.

모델 (공개 문헌·증권사 설명을 따른 단순 복제 — 실제 CTA 포지션 데이터가 아님)
- 신호: 자산마다 단기 20일 · 중기 120일 · 장기 250일 이동평균 대비 위치.
    z_h = ln(P / SMA_h) / (σ_d·√h),  s_h = tanh(z_h / 0.5) ∈ (−1, 1),  S = (s20 + s120 + s250) / 3
  (SG Trend Indicator의 20/120일, AQR Hurst·Ooi·Pedersen의 1·3·12개월 혼합, CFA 2026의 20/125/500일 분해를 참고)
- 크기: 변동성 타깃.  노출(10억$) = AUM × 분산배수 × 주식 위험비중 × 자산 비중 × (목표변동성 / 자산 60일 변동성) × S
- 트리거(피벗) 레벨: 내일 종가가 이 값을 넘거나 밑돌면 해당 기간 신호의 부호가 바뀜 = 최근 (h−1)일 종가 평균
- 시나리오: 앞으로 1주(5일)·1개월(21일) 동안 가격이 보합 / ±1σ / ±2σ로 일정하게 움직인다고 보고 매일 신호·변동성을
  다시 계산 → 기간 말 노출 − 현재 노출 = 예상 매매
- 가격 충격 곡선: 내일 하루에 −10%~+10% 움직이면 노출이 어떻게 바뀌는지(트리거 근처에서 급변)
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

H = (20, 120, 250)
EQUITY = [  # 심볼, 이름, 지역, 주식 위험비중 안의 비중
    ("^GSPC", "S&P 500", "미국", 0.30), ("^NDX", "Nasdaq 100", "미국", 0.15), ("^RUT", "Russell 2000", "미국", 0.05),
    ("^STOXX50E", "Euro Stoxx 50", "유럽", 0.15), ("^GDAXI", "DAX", "유럽", 0.05), ("^FTSE", "FTSE 100", "유럽", 0.05),
    ("^N225", "Nikkei 225", "아시아", 0.15), ("^KS11", "KOSPI", "아시아", 0.05), ("^HSI", "Hang Seng", "아시아", 0.05),
]
CROSS = [("ZN=F", "미 10년 국채 선물"), ("GC=F", "금"), ("CL=F", "WTI 원유"), ("DX-Y.NYB", "달러 인덱스")]
SYMBOLS = [s for s, *_ in EQUITY] + [s for s, _ in CROSS]
# 가정 (화면·Methodology에 그대로 공개)
AUM = 300.0          # 추세추종 CTA 운용자산(10억$) — BarclayHedge 관리선물 AUM 3,400~4,250억$ 중 추세추종 비중을 보수적으로 가정
DIVERS = 2.5         # 자산군 분산에 따른 레버리지 배수
EQ_RISK = 0.30       # 포트폴리오 위험 중 주식 비중
TGT_VOL = 0.10       # 포트폴리오 목표 변동성(연)
VOL_WIN = 60
VOL_FLOOR = 0.08


def _close(px: dict, s: str) -> pd.Series | None:
    df = px.get(s)
    if df is None or not len(df) or "Close" not in df:
        return None
    c = pd.to_numeric(df["Close"].squeeze(), errors="coerce").dropna()
    c.index = pd.to_datetime(c.index).tz_localize(None) if getattr(c.index, "tz", None) else pd.to_datetime(c.index)
    c = c[c > 0]
    return c if len(c) > max(H) + VOL_WIN else None


def _signal_series(c: pd.Series) -> pd.DataFrame:
    lr = np.log(c / c.shift(1))
    sd = lr.rolling(VOL_WIN).std()
    out = pd.DataFrame(index=c.index)
    for h in H:
        z = np.log(c / c.rolling(h).mean()) / (sd * math.sqrt(h))
        out[f"s{h}"] = np.tanh(z / 0.5)
    out["S"] = out[[f"s{h}" for h in H]].mean(axis=1)
    out["vol"] = (sd * math.sqrt(252)).clip(lower=VOL_FLOOR)
    return out


def _notional(S: float, vol: float, w: float) -> float:
    return AUM * DIVERS * EQ_RISK * w * (TGT_VOL / vol) * S


def _state_after(c: pd.Series, path: list[float]) -> tuple[float, float, dict]:
    """가격 경로를 이어 붙인 뒤 마지막 날의 신호·변동성."""
    if path:
        idx = pd.bdate_range(c.index[-1] + pd.Timedelta(days=1), periods=len(path))
        c = pd.concat([c, pd.Series(path, index=idx)])
    tail = c.iloc[-(max(H) + VOL_WIN + 5):]
    lr = np.log(tail / tail.shift(1))
    sd = float(lr.iloc[-VOL_WIN:].std())
    vol = max(VOL_FLOOR, sd * math.sqrt(252))
    s = {}
    for h in H:
        z = math.log(tail.iloc[-1] / tail.iloc[-h:].mean()) / (sd * math.sqrt(h)) if sd > 0 else 0.0
        s[h] = math.tanh(z / 0.5)
    return sum(s.values()) / len(H), vol, s


def _scenarios(c: pd.Series, w: float, n_now: float, vol_now: float) -> dict:
    out = {}
    for lab, n in (("w1", 5), ("m1", 21)):
        sig = vol_now * math.sqrt(n / 252)
        row = {"sigma": round(sig * 100, 2)}
        for name, k in (("flat", 0.0), ("up1", 1.0), ("dn1", -1.0), ("up2", 2.0), ("dn2", -2.0)):
            end = c.iloc[-1] * math.exp(k * sig)
            path = list(c.iloc[-1] * np.exp(np.linspace(0, k * sig, n + 1)[1:]))
            S, vol, _ = _state_after(c, path)
            row[name] = round(_notional(S, vol, w) - n_now, 2)
            row[name + "Px"] = round(end, 2)
        out[lab] = row
    return out


# ─────────────────────────────────────────────────────────────────────────────
# 노무라식(근사) 5개 기간 모델 — McElligott(Nomura QIS) 공개 발언만으로 재구성. 노무라 공식 모델이 아님.
#   · 기간 5개: 2주·1·3·6·12개월 (10·21·63·126·252거래일)
#   · 기간별 신호는 ±1(롱/숏) — "+100% Max Long → +65%", "100% → −23%(1년 창 62% 반전)" 같은 공개 숫자가
#     '가중치 × 이진 신호'의 합과 맞음 (1 − 2×0.62 ≈ −0.23)
#   · 기간별 비중은 고정이 아니라 매일 바뀜(공개 사례: 3개월 57.8%, 1년 ~62%). 방법은 비공개라
#     각 기간 신호 전략의 최근 1년 샤프(음수는 0) + 바닥값 0.1 에 비례하도록 근사
#   · 크기는 기본 모델과 같은 역변동성(변동성 타깃)
NOM_H = (10, 21, 63, 126, 252)
NOM_LAB = {10: "2주", 21: "1개월", 63: "3개월", 126: "6개월", 252: "12개월"}
NOM_SR_WIN, NOM_FLOOR = 252, 0.1


def _nom_series(c: pd.Series) -> pd.DataFrame:
    """일별 기간 신호(±1)·비중·합산 신호 이력."""
    lr = np.log(c / c.shift(1))
    out = pd.DataFrame(index=c.index)
    raw = {}
    for h in NOM_H:
        sig = np.sign(c / c.shift(h) - 1).replace(0, 1.0)
        out[f"g{h}"] = sig
        strat = sig.shift(1) * lr                                   # 전일 신호로 오늘 수익
        sr = strat.rolling(NOM_SR_WIN).mean() / strat.rolling(NOM_SR_WIN).std() * math.sqrt(252)
        raw[h] = sr.clip(lower=0).fillna(0) + NOM_FLOOR
    tot = sum(raw.values())
    for h in NOM_H:
        out[f"w{h}"] = raw[h] / tot
    out["S"] = sum(out[f"w{h}"] * out[f"g{h}"] for h in NOM_H)
    out["vol"] = (lr.rolling(VOL_WIN).std() * math.sqrt(252)).clip(lower=VOL_FLOOR)
    return out


def _nom_state(c: pd.Series, path: list[float], wts: dict) -> tuple[float, float, dict]:
    """경로를 이어 붙였을 때 마지막 날 신호(비중은 지금 값 고정)·변동성."""
    if path:
        idx = pd.bdate_range(c.index[-1] + pd.Timedelta(days=1), periods=len(path))
        c = pd.concat([c, pd.Series(path, index=idx)])
    tail = c.iloc[-(max(NOM_H) + VOL_WIN + 5):]
    sd = float(np.log(tail / tail.shift(1)).iloc[-VOL_WIN:].std())
    vol = max(VOL_FLOOR, sd * math.sqrt(252))
    g = {h: (1.0 if tail.iloc[-1] >= tail.iloc[-1 - h] else -1.0) for h in NOM_H}
    return sum(wts[h] * g[h] for h in NOM_H), vol, g


def _nom_asset(c: pd.Series, w: float) -> tuple[dict, pd.Series, pd.DataFrame]:
    ns = _nom_series(c)
    last = float(c.iloc[-1])
    wts = {h: float(ns[f"w{h}"].iloc[-1]) for h in NOM_H}
    S, vol, g = _nom_state(c, [], wts)
    n_now = _notional(S, vol, w)
    # 트리거: 내일 종가가 h거래일 전 종가(= 내일 기준 h일 수익률의 분모)를 넘거나 밑돌면 그 기간 신호가 바뀜
    trig = {str(h): round(float(c.iloc[-h]), 2) for h in NOM_H}
    flows = {}
    for lab, n in (("w1", 5), ("m1", 21)):
        sg = vol * math.sqrt(n / 252)
        row = {}
        for name, k in (("flat", 0.0), ("up1", 1.0), ("dn1", -1.0), ("up2", 2.0), ("dn2", -2.0)):
            pth = list(last * np.exp(np.linspace(0, k * sg, n + 1)[1:]))
            S2, v2, _ = _nom_state(c, pth, wts)
            row[name] = round(_notional(S2, v2, w) - n_now, 2)
        flows[lab] = row
    curve = []
    for pct in range(-10, 11):
        S2, v2, _ = _nom_state(c, [last * (1 + pct / 100)], wts)
        curve.append([pct, round(_notional(S2, v2, w), 2)])
    hist_n = (AUM * DIVERS * EQ_RISK * w * (TGT_VOL / ns["vol"]) * ns["S"]).dropna()
    big = max(wts, key=wts.get)
    out = {"S": round(S, 3), "pct": round(S * 100), "notional": round(n_now, 2), "max": round(_notional(1.0, vol, w), 2),
           "w": {str(h): round(wts[h], 3) for h in NOM_H}, "g": {str(h): int(g[h]) for h in NOM_H},
           "trig": trig, "dist": {k: round((last / v - 1) * 100, 2) for k, v in trig.items()},
           "top": {"h": str(big), "w": round(wts[big], 3)}, "flows": flows, "curve": curve,
           "chg1w": round(float(n_now - hist_n.iloc[-6]), 2) if len(hist_n) > 6 else None}
    return out, hist_n, ns


def cta_flows(px: dict, cot: dict | None = None) -> dict | None:
    rows, cross, hist_parts, spx_hist = [], [], {}, None
    nom_parts, nom_hist = {}, None
    for sym, name, region, w in EQUITY:
        c = _close(px, sym)
        if c is None:
            continue
        sg = _signal_series(c)
        S, vol, s = _state_after(c, [])
        n_now = _notional(S, vol, w)
        last = float(c.iloc[-1])
        piv = {f"p{h}": round(float(c.iloc[-(h - 1):].mean()), 2) for h in H}
        curve = []
        for pct in range(-10, 11):
            S2, v2, _ = _state_after(c, [last * (1 + pct / 100)])
            curve.append([pct, round(_notional(S2, v2, w), 2)])
        full = _notional(1.0, vol, w)
        rows.append({"sym": sym, "name": name, "region": region, "w": w, "asOf": str(c.index[-1].date()), "px": round(last, 2),
                     "chg1d": round((last / float(c.iloc[-2]) - 1) * 100, 2), "vol": round(vol * 100, 1),
                     "sig": {str(h): round(s[h], 3) for h in H}, "S": round(S, 3), "notional": round(n_now, 2), "max": round(full, 2),
                     "pivots": piv, "dist": {k: round((last / v - 1) * 100, 2) for k, v in piv.items()},
                     "flows": _scenarios(c, w, n_now, vol), "curve": curve})
        n_hist = (AUM * DIVERS * EQ_RISK * w * (TGT_VOL / sg["vol"]) * sg["S"]).dropna()
        hist_parts[sym] = n_hist
        r = rows[-1]
        # 속도별(단·중·장) 모델 포지션 — BofA식: 여러 속도가 같은 방향일수록 매매 충격이 큼
        r["spd"] = {str(h): round(_notional(s[h], vol, w), 2) for h in H}
        r["agree"] = int(max(sum(1 for h in H if s[h] > 0.15), sum(1 for h in H if s[h] < -0.15)))
        # 실현 흐름(모델 노출 변화) — GS 'Realized Flows'
        r["real"] = {"w1": round(float(n_now - n_hist.iloc[-6]), 2) if len(n_hist) > 6 else None,
                     "m1": round(float(n_now - n_hist.iloc[-22]), 2) if len(n_hist) > 22 else None}
        # 최근 1년 포지션 범위 — GS 'Simulated Historical Net Length' 박스
        y1 = n_hist.iloc[-252:]
        r["box1y"] = {k: round(float(v), 2) for k, v in zip(("min", "q25", "med", "q75", "max"), np.percentile(y1, [0, 25, 50, 75, 100]))}
        r["pct1y"] = round(float((y1 <= n_now).mean() * 100), 0)
        # 보합 1주 예상 흐름 분해(신호 변화 vs 변동성 변화) — UBS 방식
        Sf, vf, _ = _state_after(c, [last] * 5)
        r["flatDecomp"] = {"sig": round(_notional(Sf, vol, w) - n_now, 2), "vol": round(_notional(Sf, vf, w) - _notional(Sf, vol, w), 2)}
        # 판정 — UBS '모멘텀 동행(go with)' vs '역행(contrarian)'
        f1 = r["flows"]["w1"]["flat"]
        thr = 0.05 * abs(r["max"])
        r["view"] = ("중립" if abs(n_now) < thr and abs(f1) < thr * 0.5 else
                     "추세 강화" if np.sign(f1) == np.sign(n_now) and abs(f1) >= thr * 0.2 else
                     "되돌림" if np.sign(f1) != np.sign(n_now) and abs(f1) >= thr * 0.2 else "유지")
        # 5거래일 예상 경로 — BofA식: 과거 5일 누적 수익률(당시 변동성으로 표준화)의 2.5/50/97.5% 경로 × 현재 변동성
        lr = np.log(c / c.shift(1)).dropna()
        zd = (lr / lr.rolling(VOL_WIN).std().shift(1)).dropna().iloc[-2520:]
        sd_now = vol / math.sqrt(252)
        paths = np.array([zd.iloc[i:i + 5].cumsum().values for i in range(0, len(zd) - 5)])
        cone = {}
        for nm, q in (("bear", 2.5), ("mid", 50), ("bull", 97.5)):
            cone[nm] = [round(last * math.exp(float(np.percentile(paths[:, k], q)) * sd_now), 2) for k in range(5)]
        r["cone"] = cone
        lo5, hi5 = min(cone["bear"]), max(cone["bull"])
        r["inReach"] = [k for k, v in r["pivots"].items() if lo5 <= v <= hi5]
        nk = min(r["dist"], key=lambda k: abs(r["dist"][k]))
        r["nearest"] = {"k": nk, "px": r["pivots"][nk], "dist": r["dist"][nk]}
        try:
            r["nom"], nh, ns = _nom_asset(c, w)
            nom_parts[sym] = nh
        except Exception as ex:  # noqa: BLE001
            print(f"   ⚠ 노무라식 모델 실패 {sym}: {str(ex)[:80]}")
            ns = None
        if sym == "^GSPC" and ns is not None:
            nn = ns.dropna().iloc[-504:]
            nom_hist = {"d": [d.strftime("%Y-%m-%d") for d in nn.index], "S": [round(float(x), 3) for x in nn["S"]],
                        "base": [round(float(x), 3) for x in sg["S"].reindex(nn.index)],
                        **{f"w{h}": [round(float(x), 3) for x in nn[f"w{h}"]] for h in NOM_H},
                        "n": [round(float(x), 2) for x in nom_parts[sym].reindex(nn.index)]}
        if sym == "^GSPC":
            hh = sg.dropna().iloc[-504:]
            spd = {h: AUM * DIVERS * EQ_RISK * w * (TGT_VOL / sg["vol"]) * sg[f"s{h}"] for h in H}
            spx_hist = {"d": [d.strftime("%Y-%m-%d") for d in hh.index], "S": [round(float(x), 3) for x in hh["S"]],
                        **{f"n{h}": [round(float(x), 2) for x in spd[h].reindex(hh.index)] for h in H},
                        "n": [round(float(x), 2) for x in n_hist.reindex(hh.index)], "px": [round(float(x), 2) for x in c.reindex(hh.index)],
                        **{f"p{h}": [round(float(x), 2) for x in c.rolling(h - 1).mean().shift(0).reindex(hh.index)] for h in H}}
    if not rows:
        return None
    for sym, name in CROSS:
        c = _close(px, sym)
        if c is None:
            continue
        S, vol, s = _state_after(c, [])
        last = float(c.iloc[-1])
        piv = {f"p{h}": round(float(c.iloc[-(h - 1):].mean()), 4 if last < 20 else 2) for h in H}
        cross.append({"sym": sym, "name": name, "asOf": str(c.index[-1].date()), "px": round(last, 4 if last < 20 else 2),
                      "sig": {str(h): round(s[h], 3) for h in H}, "S": round(S, 3), "vol": round(vol * 100, 1),
                      "pivots": piv, "dist": {k: round((last / v - 1) * 100, 2) for k, v in piv.items()}})
    # 합계·이력
    G = pd.concat(hist_parts, axis=1).ffill(limit=3)
    gsum = G.sum(axis=1, min_count=max(1, len(hist_parts) - 2)).dropna()
    us = G[[s for s in G.columns if s in ("^GSPC", "^NDX", "^RUT")]].sum(axis=1).dropna()
    tot = {"global": round(sum(r["notional"] for r in rows), 1), "us": round(sum(r["notional"] for r in rows if r["region"] == "미국"), 1),
           "globalMax": round(sum(r["max"] for r in rows), 1)}
    g5 = gsum.iloc[-1260:]
    tot["pctile5y"] = round(float((g5 <= g5.iloc[-1]).mean() * 100), 0) if len(g5) > 200 else None
    tot["chg1w"] = round(float(gsum.iloc[-1] - gsum.iloc[-6]), 1) if len(gsum) > 6 else None
    tot["chg1m"] = round(float(gsum.iloc[-1] - gsum.iloc[-22]), 1) if len(gsum) > 22 else None
    tot["usChg1w"] = round(float(us.iloc[-1] - us.iloc[-6]), 1) if len(us) > 6 else None
    agg = {}
    for lab in ("w1", "m1"):
        agg[lab] = {k: {"global": round(sum(r["flows"][lab][k] for r in rows), 1),
                        "us": round(sum(r["flows"][lab][k] for r in rows if r["region"] == "미국"), 1)} for k in ("flat", "up1", "dn1", "up2", "dn2")}
    # CFTC 레버리지 펀드 순포지션과 모델 노출 비교(주 단위, 최근 2년)
    if cot:
        msym = {"ES": "^GSPC", "NQ": "^NDX", "RTY": "^RUT"}
        for m in cot.get("markets", []):
            sym = msym.get(m["key"])
            if sym not in hist_parts:
                continue
            dd = pd.to_datetime(m["hist"]["d"])
            mod = hist_parts[sym].reindex(hist_parts[sym].index.union(dd)).ffill().reindex(dd)
            m["hist"]["model"] = [None if pd.isna(x) else round(float(x), 1) for x in mod]
            # 계약 수 기준(달러 환산하면 가격 상승이 숏 금액을 키워 기계적 음(-)의 상관이 생김)
            lv = pd.Series(m["hist"]["lev"], index=dd, dtype=float)
            am = pd.Series(m["hist"].get("am") or [None] * len(dd), index=dd, dtype=float)
            j = pd.DataFrame({"m": mod, "l": lv, "a": am}).dropna(subset=["m", "l"]).iloc[-104:]
            if len(j) > 30:
                m["corrLvl"] = round(float(j["m"].corr(j["l"])), 2)
                m["corrChg"] = round(float(j["m"].diff().corr(j["l"].diff())), 2)
                if j["a"].notna().sum() > 30:
                    m["corrAmChg"] = round(float(j["m"].diff().corr(j["a"].diff())), 2)
                m["corrN"] = int(len(j))
            m["modelNow"] = round(float(hist_parts[sym].iloc[-1]), 1)
    nom_tot = None
    if nom_parts:
        NG = pd.concat(nom_parts, axis=1).ffill(limit=3).sum(axis=1, min_count=max(1, len(nom_parts) - 2)).dropna()
        nr = [r for r in rows if "nom" in r]
        nom_tot = {"global": round(sum(r["nom"]["notional"] for r in nr), 1), "us": round(sum(r["nom"]["notional"] for r in nr if r["region"] == "미국"), 1),
                   "globalMax": round(sum(r["nom"]["max"] for r in nr), 1),
                   "chg1w": round(float(NG.iloc[-1] - NG.iloc[-6]), 1) if len(NG) > 6 else None,
                   "w1": {k: round(sum(r["nom"]["flows"]["w1"][k] for r in nr), 1) for k in ("flat", "up1", "dn1", "up2", "dn2")},
                   "m1": {k: round(sum(r["nom"]["flows"]["m1"][k] for r in nr), 1) for k in ("flat", "up1", "dn1", "up2", "dn2")},
                   "hist": {"d": [d.strftime("%Y-%m-%d") for d in NG.iloc[-504:].index], "n": [round(float(x), 1) for x in NG.iloc[-504:]]},
                   "horizons": list(NOM_H), "labels": {str(h): v for h, v in NOM_LAB.items()}, "srWin": NOM_SR_WIN, "floor": NOM_FLOOR, "spx": nom_hist}
    gh = gsum.iloc[-504:]
    return {"nom": nom_tot, "asOf": max(r["asOf"] for r in rows), "assets": rows, "cross": cross, "total": tot, "agg": agg,
            "hist": {"spx": spx_hist,
                     "global": {"d": [d.strftime("%Y-%m-%d") for d in gh.index], "n": [round(float(x), 1) for x in gh],
                                "us": [round(float(x), 1) for x in us.reindex(gh.index)]}},
            "cot": cot, "assume": {"aum": AUM, "divers": DIVERS, "eqRisk": EQ_RISK, "tgtVol": TGT_VOL, "volWin": VOL_WIN, "horizons": list(H)}}
