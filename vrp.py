"""00-8 분산 위험 프리미엄(Variance Risk Premium, VRP).

정의(Bollerslev·Tauchen·Zhou 2009, RFS): VRP = 내재분산 − 실현분산
  내재분산 = VIX² (연율, %²) — 옵션시장이 예상하는 향후 30일 분산(위험중립)
  실현분산 = 직전 21거래일 S&P 500 일간 로그수익률 제곱합 × 252/21 × 10⁴ (연율, %²)
  → 원 논문은 5분 고빈도 수익률로 실현분산을 쟀지만 여기서는 무료로 구할 수 있는 일간 종가로 근사(효과가 약해질 수 있음).
높을수록(공포에 대한 보상이 클수록) 이후 2~4개월 수익률이 높았다는 것이 원 논문 결과.

검증(이 데이터로 다시 확인):
  - 월말마다 VRP를 보고 다음 1·3·6개월 S&P 500 총수익률과 비교(5분위 평균·적중률).
  - 표본 외: 2000년부터 매달 그때까지의 데이터로만 회귀(수익률 = a + b·VRP)를 추정해 다음 3개월을 예측 →
    과거 평균 예측 대비 오차 감소율(Campbell–Thompson 표본 외 R²).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _close(df):
    if df is None or not len(df):
        return None
    s = (df["Close"] if "Close" in df else df.iloc[:, 0]).dropna()
    s.index = pd.to_datetime(s.index).tz_localize(None) if getattr(s.index, "tz", None) else pd.to_datetime(s.index)
    return s[~s.index.duplicated()].sort_index()


def vrp_model(px: dict) -> dict | None:
    spx, vix = _close(px.get("^GSPC")), _close(px.get("^VIX"))
    tr = _close(px.get("^SP500TR"))
    if spx is None or vix is None or len(spx) < 300:
        return None
    df = pd.DataFrame({"spx": spx, "vix": vix}).dropna()
    r = np.log(df["spx"]).diff()
    df["rv"] = (r ** 2).rolling(21).sum() * (252 / 21) * 1e4          # 연율 %²
    df["iv"] = df["vix"] ** 2
    df["vrp"] = df["iv"] - df["rv"]
    df = df.dropna()
    last = df.iloc[-1]
    vrp_all = df["vrp"]
    pct = float((vrp_all < last["vrp"]).mean() * 100)

    # 월말 표본 · 다음 1/3/6개월 총수익률(없으면 가격지수)
    use_tr = tr is not None and len(tr) > 300
    lvl = tr if use_tr else df["spx"]
    lvl = lvl.reindex(df.index).ffill()
    me = df.groupby(df.index.to_period("M")).tail(1)
    me_lvl = lvl.reindex(me.index)
    fwd = {}
    for h in (1, 3, 6):
        fwd[h] = (me_lvl.shift(-h) / me_lvl - 1) * 100
    tab = pd.DataFrame({"vrp": me["vrp"], **{f"f{h}": fwd[h] for h in fwd}})

    # 5분위(전체 기간 월말 VRP 기준)
    q = tab.dropna(subset=["f3"]).copy()
    q["bin"] = pd.qcut(q["vrp"], 5, labels=False, duplicates="drop")
    buckets = []
    edges = q.groupby("bin")["vrp"].agg(["min", "max"])
    for b, g in q.groupby("bin"):
        buckets.append({"bin": int(b) + 1, "lo": round(float(edges.loc[b, "min"]), 1), "hi": round(float(edges.loc[b, "max"]), 1), "n": int(len(g)),
                        **{f"f{h}": round(float(g[f"f{h}"].mean()), 2) for h in (1, 3, 6) if g[f"f{h}"].notna().any()},
                        **{f"hit{h}": round(float((g[f"f{h}"] > 0).mean() * 100), 1) for h in (1, 3, 6) if g[f"f{h}"].notna().any()}})
    cur_bin = next((b["bin"] for b in buckets if b["lo"] <= last["vrp"] <= b["hi"]), 5 if last["vrp"] > buckets[-1]["hi"] else 1) if buckets else None

    # 전 기간 상관·회귀(월말, 겹침 있음 → 참고용)
    stats = {}
    for h in (1, 3, 6):
        d = tab[["vrp", f"f{h}"]].dropna()
        if len(d) > 36:
            c = float(np.corrcoef(d["vrp"], d[f"f{h}"])[0, 1])
            stats[f"f{h}"] = {"corr": round(c, 3), "r2": round(c * c * 100, 2), "n": int(len(d))}
    # 표본 외(2000년~, 확장 창) — 3개월 예측은 3개월 전까지 확정된 관측만 사용
    oos = {}
    y3 = tab["f3"].values.astype(float)
    x = tab["vrp"].values.astype(float)
    idx = tab.index
    for h, y in ((1, tab["f1"].values.astype(float)), (3, y3)):
        ys = np.array(y, dtype=float)
        # i 시점 학습에는 i−h 까지의 결과만: y를 h만큼 뒤로 미룬 배열을 학습용으로 사용
        start = int(np.searchsorted(idx, pd.Timestamp("2000-01-01")))
        e_m, e_r = [], []
        for i in range(start, len(ys)):
            tr_n = i - h + 1
            if tr_n < 60 or not np.isfinite(x[i]) or not np.isfinite(ys[i]):
                continue
            xs, yy = x[:tr_n], ys[:tr_n]
            ok = np.isfinite(xs) & np.isfinite(yy)
            if ok.sum() < 60:
                continue
            b, a = np.polyfit(xs[ok], yy[ok], 1)
            e_r.append((ys[i] - (a + b * x[i])) ** 2)
            e_m.append((ys[i] - yy[ok].mean()) ** 2)
        if len(e_m) >= 24:
            oos[f"f{h}"] = {"r2": round(float(1 - np.sum(e_r) / np.sum(e_m)) * 100, 2), "n": len(e_m), "from": "2000-01"}
    # 논문 이후(2009~) 5분위 상·하위 비교
    post = q[q.index >= pd.Timestamp("2009-01-01")]
    post_cmp = None
    if len(post) > 40:
        lo_, hi_ = post["vrp"].quantile(0.2), post["vrp"].quantile(0.8)
        post_cmp = {"top": round(float(post[post["vrp"] >= hi_]["f3"].mean()), 2), "bottom": round(float(post[post["vrp"] <= lo_]["f3"].mean()), 2),
                    "all": round(float(post["f3"].mean()), 2), "n": int(len(post))}

    # 차트용: 최근 2년 일간 + 그 이전 주간
    cut = df.index[-1] - pd.Timedelta(days=730)
    old = df[df.index < cut].resample("W-FRI").last().dropna()
    new = df[df.index >= cut]
    h = pd.concat([old, new])
    roll_med = vrp_all.rolling(252 * 5, min_periods=252).median()
    return {
        "asOf": df.index[-1].strftime("%Y-%m-%d"), "since": df.index[0].strftime("%Y-%m-%d"),
        "vix": round(float(last["vix"]), 2), "iv": round(float(last["iv"]), 1), "rv": round(float(last["rv"]), 1), "rvVol": round(float(np.sqrt(max(last["rv"], 0))), 2),
        "vrp": round(float(last["vrp"]), 1), "pct": round(pct, 1), "median": round(float(vrp_all.median()), 1), "median5y": round(float(roll_med.iloc[-1]), 1) if np.isfinite(roll_med.iloc[-1]) else None,
        "chg1w": round(float(last["vrp"] - df["vrp"].iloc[-6]), 1) if len(df) > 6 else None,
        "chg1m": round(float(last["vrp"] - df["vrp"].iloc[-22]), 1) if len(df) > 22 else None,
        "bucket": cur_bin, "buckets": buckets, "stats": stats, "oos": oos, "post2009": post_cmp, "retSrc": "^SP500TR" if use_tr else "^GSPC",
        "hist": {"d": [x.strftime("%Y-%m-%d") for x in h.index], "vrp": [round(float(v), 1) for v in h["vrp"]], "iv": [round(float(v), 1) for v in h["iv"]],
                 "rv": [round(float(v), 1) for v in h["rv"]], "spx": [round(float(v), 2) for v in h["spx"]]},
    }
