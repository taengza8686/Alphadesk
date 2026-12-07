"""전환점 후보 지표 4종 — 무료 데이터 확보 가능성 + 예측력 백테스트 (월별).

후보
  ② 시장 공매도 지수(SII)   : Rapach·Ringgenberg·Zhou 공개 파일(1973~2021) + FINRA API 접근성 점검
  ④ Bull/Bear 지표(GS 방식) : Shiller CAPE · 실업률 · 근원 CPI · 10Y−3M · 성장모멘텀(ISM 대체: 필라델피아 연준 / 산업생산)
  ⑤ 초과채권프리미엄(EBP)    : 연준 FEDS Notes CSV
  ⑥ 시장 내부자 순매수        : SEC Insider Transactions Data Sets(2006~) Form 4 공개시장 매수(P)·매도(S)

평가 (모두 '그 달 말에 알 수 있었던 값'만 사용 — 발표 시차 1개월)
  - 수익률 예측: S&P 500 1·3·6·12개월 초과수익, 확장창 OLS 매월 재추정 → 표본 외 R²(과거 평균 대비, Campbell-Thompson)
  - 하락 예측: 3개월 내 −10%, 12개월 내 −20%(약세장) — 확장창 로지스틱 → AUC·Brier skill
  - 전환점 진단: 1973년 이후 −20% 약세장 고점·저점 시점의 지표 백분위
"""
import io, json, math, os, sys, time, zipfile
from pathlib import Path
import numpy as np, pandas as pd, requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_data import _fred_api  # noqa: E402
import regime as rg  # noqa: E402

UA = (os.environ.get("SEC_USER_AGENT") or "AlphaMining research taengza8686@users.noreply.github.com").strip()
OUT, AV = {}, {}
r_ = lambda x, k=2: None if x is None or not np.isfinite(x) else round(float(x), k)  # noqa: E731


def note(t, obj):
    s = json.dumps(obj, ensure_ascii=False, default=str)
    for i in range(0, len(s), 3800):
        print(f"::notice title=TP {t} {i // 3800}::" + s[i:i + 3800])


def mlast(s):
    return s.groupby(s.index.to_period("M")).last()


# ---------------------------------------------------------------- 시장 데이터
def market():
    import yfinance as yf
    g = yf.download("^GSPC", period="max", interval="1d", auto_adjust=False, progress=False)["Close"].squeeze().dropna()
    g.index = pd.to_datetime(g.index).tz_localize(None)
    sh = shiller()
    m = pd.DataFrame({"px": mlast(g)})
    m["div"] = sh["D"].reindex(m.index) / 12 if sh is not None else 0
    m["div"] = m["div"].ffill()
    tb = _fred_api(["TB3MS"], 80).get("TB3MS")
    m["rf"] = (pd.to_numeric(tb, errors="coerce").groupby(tb.index.to_period("M")).last().reindex(m.index).ffill() / 1200) if tb is not None else 0
    m["ret"] = (m.px + m["div"].fillna(0)) / m.px.shift(1) - 1
    m["ex"] = np.log1p(m.ret) - np.log1p(m.rf.shift(1).fillna(0))
    for h in (1, 3, 6, 12):
        m[f"f{h}"] = m.ex[::-1].rolling(h).sum()[::-1].shift(-1)
    # 하락 이벤트: 일별 최저가 기준
    dmin = lambda n: pd.Series({p: g.loc[p.end_time + pd.Timedelta(days=1): p.end_time + pd.DateOffset(months=n)].min() for p in m.index})  # noqa: E731
    lastd = g.groupby(g.index.to_period("M")).last()
    for n, thr, k in ((3, -0.10, "dd3"), (12, -0.20, "bear12")):
        mn = dmin(n) / lastd - 1
        full = pd.Series([p.end_time + pd.DateOffset(months=n) <= g.index[-1] for p in m.index], index=m.index)
        m[k] = (mn <= thr).astype(float).where(full)
    AV["S&P500"] = {"from": str(g.index[0].date()), "to": str(g.index[-1].date())}
    return m, g, sh


def shiller():
    for url in ["http://www.econ.yale.edu/~shiller/data/ie_data.xls", "https://img1.wsimg.com/blobby/go/e5e77e0b-59d1-44d9-ab25-4763ac982e53/downloads/ie_data.xls"]:
        try:
            raw = pd.read_excel(io.BytesIO(requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"}).content), sheet_name="Data", header=None)
            hr = raw.index[raw.iloc[:, 0].astype(str).str.strip() == "Date"][0]
            df = raw.iloc[hr + 1:].copy(); df.columns = [str(c).strip() for c in raw.iloc[hr]]
            df = df[pd.to_numeric(df["Date"], errors="coerce").notna()]
            d = pd.to_numeric(df["Date"]).values
            idx = pd.PeriodIndex([pd.Period(year=int(x), month=int(round((x - int(x)) * 100)) or 1, freq="M") for x in d])
            cape_col = [c for c in df.columns if c.upper() == "CAPE"] or [c for c in df.columns if "CAPE" in c.upper()]
            out = pd.DataFrame({"D": pd.to_numeric(df["D"], errors="coerce").values, "E": pd.to_numeric(df["E"], errors="coerce").values,
                                "CAPE": pd.to_numeric(df[cape_col[0]], errors="coerce").values}, index=idx)
            AV["Shiller CAPE"] = {"ok": True, "url": url, "from": str(out.CAPE.dropna().index[0]), "to": str(out.CAPE.dropna().index[-1])}
            return out
        except Exception as ex:  # noqa: BLE001
            AV["Shiller CAPE"] = {"ok": False, "err": str(ex)[:200], "url": url}
    return None


# ---------------------------------------------------------------- 후보 지표
def ebp():
    try:
        t = requests.get("https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv", timeout=60, headers={"User-Agent": "Mozilla/5.0"}).text
        df = pd.read_csv(io.StringIO(t)); df["date"] = pd.to_datetime(df["date"])
        s = df.set_index(df.date.dt.to_period("M"))
        AV["EBP"] = {"ok": True, "from": str(s.index[0]), "to": str(s.index[-1]), "cols": list(df.columns), "last": r_(s.ebp.iloc[-1])}
        return pd.DataFrame({"ebp": s.ebp, "gz": s.gz_spread, "ebpProb": s.est_prob if "est_prob" in s else np.nan})
    except Exception as ex:  # noqa: BLE001
        AV["EBP"] = {"ok": False, "err": str(ex)[:300]}
        return None


def sii():
    fid = "1DgFLrH8YJHiKFgYVimeiaXmZrOf7H9OQ"
    diag = []
    urls = [f"https://docs.google.com/spreadsheets/d/{fid}/export?format=xlsx", f"https://docs.google.com/spreadsheets/d/{fid}/export?format=csv",
            f"https://drive.google.com/uc?export=download&id={fid}", f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"]
    for url in urls:
        try:
            r = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"}, allow_redirects=True)
            b = r.content
            diag.append({"url": url[:90], "status": r.status_code, "ctype": r.headers.get("content-type"), "len": len(b), "head": b[:40].hex() if b[:2] == b"PK" else b[:80].decode("utf-8", "replace")})
            if b[:2] == b"PK":
                raw = pd.read_excel(io.BytesIO(b), header=None, sheet_name=None)
                raw = max(raw.values(), key=len)
            elif b"," in b[:200] and r.status_code == 200 and b"<html" not in b[:300].lower():
                raw = pd.read_csv(io.BytesIO(b), header=None)
            else:
                continue
            num = raw.apply(pd.to_numeric, errors="coerce")
            diag[-1]["shape"] = list(raw.shape); diag[-1]["top"] = raw.head(3).astype(str).values.tolist()
            dc = next((c for c in num.columns if num[c].between(197001, 203012).sum() > 100), None)
            if dc is None:   # 날짜가 엑셀 날짜형일 수 있음
                dts = raw.apply(lambda c: pd.to_datetime(c, errors="coerce"))
                dc2 = next(c for c in dts.columns if dts[c].dt.year.between(1970, 2030).sum() > 100)
                vc = next(c for c in num.columns if c != dc2 and num[c].notna().sum() > 100)
                ok = dts[dc2].notna() & num[vc].notna()
                s = pd.Series(num.loc[ok, vc].values, index=dts.loc[ok, dc2].dt.to_period("M"))
            else:
                vc = next(c for c in num.columns if c != dc and num[c].notna().sum() > 100)
                ok = num[dc].between(197001, 203012) & num[vc].notna()
                s = pd.Series(num.loc[ok, vc].values, index=pd.PeriodIndex([pd.Period(year=int(x) // 100, month=int(x) % 100, freq="M") for x in num.loc[ok, dc]]))
            s = s[~s.index.duplicated()]
            if raw.shape[1] >= 3:   # 3번째 열 = 실시간(표본 외) 추세 제거 버전
                o = pd.to_numeric(raw.iloc[1:, 2], errors="coerce").values
                OUT["_siiOOS"] = pd.Series(o[:len(s)], index=s.index) if len(o) >= len(s) else None
            AV["SII (Rapach 공개 파일)"] = {"ok": True, "url": url, "from": str(s.index[0]), "to": str(s.index[-1]), "diag": diag}
            return s
        except Exception as ex:  # noqa: BLE001
            diag.append({"url": url[:90], "err": repr(ex)[:200]})
    AV["SII (Rapach 공개 파일)"] = {"ok": False, "diag": diag}
    return None


def finra_probe():
    """FINRA Query API(인증 없이) 접근 가능 여부와 보관 기간만 점검."""
    out = {}
    for ds in ("consolidatedShortInterest", "equityShortInterestStandardized"):
        try:
            r = requests.post(f"https://api.finra.org/data/group/otcMarket/name/{ds}", timeout=60,
                              headers={"Accept": "application/json", "Content-Type": "application/json"},
                              json={"limit": 3, "fields": ["settlementDate", "symbolCode", "currentShortPositionQuantity"],
                                    "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": "AAPL"}]})
            out[ds] = {"status": r.status_code, "body": r.text[:300]}
            if r.ok:
                r2 = requests.post(f"https://api.finra.org/data/group/otcMarket/name/{ds}", timeout=60,
                                   headers={"Accept": "application/json", "Content-Type": "application/json"},
                                   json={"limit": 5000, "fields": ["settlementDate"], "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": "AAPL"}]})
                ds_ = sorted({x["settlementDate"] for x in r2.json()}) if r2.ok else []
                out[ds].update({"aaplDates": len(ds_), "first": ds_[:1], "last": ds_[-1:]})
        except Exception as ex:  # noqa: BLE001
            out[ds] = {"err": str(ex)[:200]}
    AV["FINRA 공매도 API"] = out


def insiders():
    cache = Path(".cache/insider"); cache.mkdir(parents=True, exist_ok=True)
    rows, got, miss = [], 0, []
    now = pd.Timestamp.today()
    for y in range(2006, now.year + 1):
        for q in range(1, 5):
            if pd.Timestamp(y, 3 * q, 1) > now:
                continue
            f = cache / f"{y}q{q}.pkl"
            if not f.exists():
                url = f"https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{y}q{q}_form345.zip"
                try:
                    r = requests.get(url, timeout=120, headers={"User-Agent": UA})
                    if r.status_code != 200:
                        miss.append(f"{y}q{q}:{r.status_code}"); continue
                    z = zipfile.ZipFile(io.BytesIO(r.content))
                    nm = {n.upper().split("/")[-1]: n for n in z.namelist()}
                    sub = pd.read_csv(z.open(nm["SUBMISSION.TSV"]), sep="\t", dtype=str, usecols=["ACCESSION_NUMBER", "DOCUMENT_TYPE", "ISSUERCIK"])
                    nd = pd.read_csv(z.open(nm["NONDERIV_TRANS.TSV"]), sep="\t", dtype=str, on_bad_lines="skip",
                                     usecols=["ACCESSION_NUMBER", "TRANS_DATE", "TRANS_CODE", "TRANS_SHARES", "TRANS_PRICEPERSHARE"])
                    nd = nd[nd.TRANS_CODE.isin(["P", "S"])].merge(sub[sub.DOCUMENT_TYPE.isin(["4", "4/A"])], on="ACCESSION_NUMBER")
                    nd["v"] = pd.to_numeric(nd.TRANS_SHARES, errors="coerce") * pd.to_numeric(nd.TRANS_PRICEPERSHARE, errors="coerce")
                    nd["d"] = pd.to_datetime(nd.TRANS_DATE, format="%d-%b-%Y", errors="coerce")
                    nd[["ACCESSION_NUMBER", "ISSUERCIK", "TRANS_CODE", "d", "v"]].to_pickle(f)
                    time.sleep(0.3)
                except Exception as ex:  # noqa: BLE001
                    miss.append(f"{y}q{q}:{str(ex)[:60]}"); continue
            rows.append(pd.read_pickle(f)); got += 1
    if not rows:
        AV["SEC 내부자"] = {"ok": False, "miss": miss}
        return None
    d = pd.concat(rows).drop_duplicates(["ACCESSION_NUMBER", "TRANS_CODE", "d", "v"]).dropna(subset=["d"])
    d = d[(d.d >= "2006-01-01") & (d.d <= pd.Timestamp.today())]
    d["m"] = d.d.dt.to_period("M")
    # 회사·월 단위 순매수 여부(Lakonishok-Lee 방식 근사): 그 달 매수 건수 > 매도 건수인 회사 비율
    cm = d.groupby(["m", "ISSUERCIK", "TRANS_CODE"]).size().unstack(fill_value=0)
    cm["net"] = np.sign(cm.get("P", 0) - cm.get("S", 0))
    g = cm.groupby(level="m")
    ins = pd.DataFrame({"buyFirms": g.apply(lambda x: (x.net > 0).sum()), "sellFirms": g.apply(lambda x: (x.net < 0).sum())})
    ins["npr"] = (ins.buyFirms - ins.sellFirms) / (ins.buyFirms + ins.sellFirms)
    vv = d.groupby(["m", "TRANS_CODE"]).v.sum().unstack(fill_value=0)
    ins["nvr"] = (vv.get("P", 0) - vv.get("S", 0)) / (vv.get("P", 0) + vv.get("S", 0))
    AV["SEC 내부자"] = {"ok": True, "quarters": got, "miss": miss[:10], "from": str(ins.index[0]), "to": str(ins.index[-1]),
                       "avgFirmsPerMonth": r_(float((ins.buyFirms + ins.sellFirms).mean()), 0), "lastNPR": r_(ins.npr.iloc[-2], 3)}
    return ins


def bullbear(sh):
    ids = ["UNRATE", "CPILFESL", "GS10", "TB3MS", "GACDFSA066MSFRBPHI", "INDPRO"]
    f = _fred_api(ids, 80)
    m = {k: pd.to_numeric(v, errors="coerce").groupby(v.index.to_period("M")).last() for k, v in f.items()}
    AV["FRED (Bull/Bear 구성)"] = {k: f"{v.dropna().index[0]}~{v.dropna().index[-1]}" for k, v in m.items()}
    df = pd.DataFrame({"unrate": m.get("UNRATE"), "core": m["CPILFESL"].pct_change(12) * 100 if "CPILFESL" in m else np.nan,
                       "curve": (m["GS10"] - m["TB3MS"]) if "GS10" in m and "TB3MS" in m else np.nan,
                       "philly": m.get("GACDFSA066MSFRBPHI"), "ipyoy": m["INDPRO"].pct_change(12) * 100 if "INDPRO" in m else np.nan})
    if sh is not None:
        df["cape"] = sh["CAPE"]
    return df


def exp_pct(s, minp=120):
    """그 시점까지의 과거 분포 안에서의 백분위(미래 정보 없음)."""
    v = s.values; out = np.full(len(v), np.nan)
    for i in range(len(v)):
        if np.isnan(v[i]):
            continue
        h = v[:i + 1]; h = h[~np.isnan(h)]
        if len(h) >= minp:
            out[i] = (h <= v[i]).mean() * 100
    return pd.Series(out, index=s.index)


# ---------------------------------------------------------------- 평가
def oos_r2(y, x, start):
    """확장창 OLS: t 시점 예측에 t−h 이전까지 '결과가 확정된' 자료만 사용."""
    d = pd.DataFrame({"y": y, "x": x}).dropna()
    h = int(y.name[1:]) if isinstance(y.name, str) and y.name[1:].isdigit() else 1
    pr, bm, ys = [], [], []
    for i, t in enumerate(d.index):
        if t < start:
            continue
        tr = d.iloc[:max(0, i - h + 1)]
        if len(tr) < 60:
            continue
        X = np.c_[np.ones(len(tr)), tr.x.values]
        b = np.linalg.lstsq(X, tr.y.values, rcond=None)[0]
        pr.append(b[0] + b[1] * d.x.iloc[i]); bm.append(tr.y.mean()); ys.append(d.y.iloc[i])
    if len(ys) < 36:
        return None
    pr, bm, ys = map(np.array, (pr, bm, ys))
    r2 = 1 - ((ys - pr) ** 2).sum() / ((ys - bm) ** 2).sum()
    # 부호: 전체 표본 상관(정보용)
    return {"n": len(ys), "r2": r_(r2 * 100, 2), "corrIS": r_(d.y.corr(d.x), 3)}


def nw_t(y, x, h):
    d = pd.DataFrame({"y": y, "x": x}).dropna()
    if len(d) < 60:
        return None
    X = np.c_[np.ones(len(d)), (d.x - d.x.mean()) / d.x.std()]
    b = np.linalg.lstsq(X, d.y.values, rcond=None)[0]; e = d.y.values - X @ b
    S = (X * e[:, None]).T @ (X * e[:, None])
    for L in range(1, h + 1):
        w = 1 - L / (h + 1); G = (X[L:] * e[L:, None]).T @ (X[:-L] * e[:-L, None]); S += w * (G + G.T)
    XtXi = np.linalg.inv(X.T @ X); V = XtXi @ S @ XtXi
    return {"beta1sd": r_(b[1] * 100, 2), "t": r_(b[1] / math.sqrt(V[1, 1]), 2)}


def logit_preds(y, x, start, h):
    """확장창 로지스틱 예측값(표본 외) 시계열."""
    d = pd.DataFrame({"y": y, "x": x}).dropna()
    P = pd.Series(np.nan, index=d.index); C = pd.Series(np.nan, index=d.index)
    for i, t in enumerate(d.index):
        if t < start:
            continue
        tr = d.iloc[:max(0, i - h + 1)]
        if len(tr) < 60 or tr.y.nunique() < 2:
            continue
        mu, sd = tr.x.mean(), tr.x.std() or 1
        w = rg._fit_logit(np.c_[np.ones(len(tr)), (tr.x - mu) / sd], tr.y.values, l2=1.0)
        P[t] = float(rg._pred(np.array([[1, (d.x.iloc[i] - mu) / sd]]), w)[0]); C[t] = tr.y.mean()
    return P, C


def score(P, C, y):
    d = pd.DataFrame({"p": P, "c": C, "y": y}).dropna()
    if len(d) < 36 or d.y.nunique() < 2:
        return None
    return {"n": len(d), "from": str(d.index[0]), "auc": r_(rg._auc(d.y.values, d.p.values), 3),
            "skill": r_((1 - ((d.p - d.y) ** 2).mean() / ((d.c - d.y) ** 2).mean()) * 100, 1), "rate": r_(d.y.mean() * 100, 1)}


def logit_oos(y, x, start, h):
    d = pd.DataFrame({"y": y, "x": x}).dropna()
    P, C, Y = [], [], []
    for i, t in enumerate(d.index):
        if t < start:
            continue
        tr = d.iloc[:max(0, i - h + 1)]
        if len(tr) < 60 or tr.y.nunique() < 2:
            continue
        mu, sd = tr.x.mean(), tr.x.std() or 1
        w = rg._fit_logit(np.c_[np.ones(len(tr)), (tr.x - mu) / sd], tr.y.values, l2=1.0)
        P.append(float(rg._pred(np.array([[1, (d.x.iloc[i] - mu) / sd]]), w)[0])); C.append(tr.y.mean()); Y.append(d.y.iloc[i])
    if len(Y) < 36 or len(set(Y)) < 2:
        return None
    P, C, Y = map(np.array, (P, C, Y))
    return {"n": len(Y), "auc": r_(rg._auc(Y, P), 3), "skill": r_((1 - ((P - Y) ** 2).mean() / ((C - Y) ** 2).mean()) * 100, 1), "rate": r_(Y.mean() * 100, 1)}


def bears(g):
    """일별 S&P 500에서 −20% 약세장 고점·저점(종가 기준)."""
    out, peak, pk_d, in_bear, trough, tr_d = [], g.iloc[0], g.index[0], False, None, None
    for d, v in g.items():
        if not in_bear:
            if v > peak:
                peak, pk_d = v, d
            elif v <= peak * 0.8:
                in_bear, trough, tr_d = True, v, d
        else:
            if v < trough:
                trough, tr_d = v, d
            if v >= trough * 1.2:
                out.append((pk_d, tr_d, r_((trough / peak - 1) * 100, 1))); in_bear, peak, pk_d = False, v, d
    if in_bear:
        out.append((pk_d, tr_d, r_((trough / peak - 1) * 100, 1)))
    return out


def main():
    m, g, sh = market()
    cands = {}
    e = ebp()
    if e is not None:
        cands["EBP"] = (e.ebp.shift(1), +1)             # 높을수록 위험(수익↓) 예상 → 부호 정보용
        cands["GZ 스프레드"] = (e.gz.shift(1), +1)
    s = sii()
    if s is not None:
        cands["공매도 지수 SII"] = (s.shift(1), +1)
        so = OUT.pop("_siiOOS", None)
        if so is not None and so.notna().sum() > 120:
            cands["공매도 지수 SII(실시간 추세제거)"] = (so.shift(1), +1)
        # 논문 표본 외 구간(1990~2014) 재현 점검
        rep = {}
        for nm_, xx in (("in", s), ("oos", so)):
            if xx is None:
                continue
            for h in (1, 3, 6, 12):
                y = m[f"f{h}"].rename(f"f{h}").loc[:pd.Period("2014-12", "M")]
                rep[f"{nm_} R{h}"] = oos_r2(y, xx.shift(1).reindex(y.index), pd.Period("1990-01", "M"))
        OUT["siiReplication1990_2014"] = rep
        note("SII 재현", rep)
    finra_probe()
    bb = bullbear(sh)
    comp = {}
    if bb is not None:
        b1 = bb.shift(1)    # 발표 시차
        pc = {"cape": exp_pct(b1.cape) if "cape" in b1 else None, "unrate": 100 - exp_pct(b1.unrate), "curve": 100 - exp_pct(b1.curve),
              "core": exp_pct(b1.core), "philly": exp_pct(b1.philly), "ipyoy": exp_pct(b1.ipyoy)}
        for nm, grow in (("Bull/Bear (필라델피아 연준)", "philly"), ("Bull/Bear (산업생산)", "ipyoy")):
            parts = [pc[k] for k in ("cape", "unrate", "curve", "core", grow) if pc.get(k) is not None]
            comp[nm] = pd.concat(parts, axis=1).mean(axis=1, skipna=False)
            cands[nm] = (comp[nm], +1)
        for k, lab in (("cape", "  └ CAPE"), ("unrate", "  └ 실업률(낮을수록↑)"), ("curve", "  └ 금리차(평탄할수록↑)"), ("core", "  └ 근원 CPI"), ("philly", "  └ 필라델피아 연준")):
            if pc.get(k) is not None:
                cands[lab] = (pc[k], +1)
    ins = insiders()
    if ins is not None:
        cands["내부자 순매수 비율(회사 수)"] = (ins.npr, -1)
        cands["내부자 순매수 비율(금액)"] = (ins.nvr, -1)

    res = {}
    for nm, (x, _sgn) in cands.items():
        x = x.reindex(m.index)
        st = x.dropna().index[0] + 120 if x.notna().sum() > 240 else x.dropna().index[0] + 60 if x.notna().any() else None
        if st is None:
            continue
        rr = {"from": str(x.dropna().index[0]), "oosFrom": str(st), "now": r_(x.dropna().iloc[-1], 2), "nowAsOf": str(x.dropna().index[-1])}
        for h in (1, 3, 6, 12):
            y = m[f"f{h}"].rename(f"f{h}")
            rr[f"R{h}"] = {**(oos_r2(y, x, st) or {}), **(nw_t(y, x, h) or {})}
        rr["dd3"] = logit_oos(m.dd3, x, st, 3)
        rr["bear12"] = logit_oos(m.bear12, x, st, 12)
        res[nm] = rr
        note(f"후보 {nm[:20]}", rr)
    OUT["candidates"] = res

    # 증분 검증: 기존 Risk Regime 변수(VIX·추세·실현변동성)의 '단일변수 예측 평균'에 후보를 하나 더 넣었을 때
    import yfinance as yf
    vx = yf.download("^VIX", period="max", interval="1d", auto_adjust=False, progress=False)["Close"].squeeze().dropna()
    vx.index = pd.to_datetime(vx.index).tz_localize(None)
    lr = np.log(g / g.shift(1))
    base = {"VIX": np.log(mlast(vx)).reindex(m.index),
            "추세(10개월선)": (m.px / m.px.rolling(10).mean() - 1),
            "실현변동성(1개월)": np.log(np.sqrt((lr ** 2).groupby(lr.index.to_period("M")).mean() * 252)).reindex(m.index)}
    inc = {}
    for tgt, h in (("dd3", 3), ("bear12", 12)):
        st = pd.Period("2000-01", "M")
        bp = {k: logit_preds(m[tgt], v, st, h) for k, v in base.items()}
        comb = pd.concat([p for p, _ in bp.values()], axis=1).mean(axis=1, skipna=False); C = list(bp.values())[0][1]
        row = {"기존 3변수 결합": score(comb, C, m[tgt])}
        for nm in ("EBP", "GZ 스프레드", "공매도 지수 SII", "Bull/Bear (산업생산)", "내부자 순매수 비율(회사 수)"):
            if nm not in cands:
                continue
            p2, _ = logit_preds(m[tgt], cands[nm][0].reindex(m.index), st, h)
            c4 = pd.concat([p for p, _ in bp.values()] + [p2], axis=1).mean(axis=1, skipna=False)
            both = c4.notna() & comb.notna()
            row[f"+ {nm}"] = {"with": score(c4[both], C[both], m[tgt]), "without(same months)": score(comb[both], C[both], m[tgt]), "alone": score(p2[both], C[both], m[tgt])}
        inc[tgt] = row
    OUT["incremental"] = inc
    note("증분", inc)

    # 전환점 진단: 약세장 고점(직전 월)·저점 시점의 지표 백분위(그 시점까지 분포 기준)
    B = [b for b in bears(g) if b[0].year >= 1970]
    tp = []
    for pk, tr, dd in B:
        row = {"peak": str(pk.date()), "trough": str(tr.date()), "dd": dd}
        for nm, (x, _s) in cands.items():
            if nm.startswith("  └"):
                continue
            xp = exp_pct(x.reindex(m.index).dropna(), 36)
            pp, tp_ = pk.to_period("M") - 1, tr.to_period("M") - 1
            row[nm] = [r_(xp.get(pp, np.nan), 0), r_(xp.get(tp_, np.nan), 0)]
        tp.append(row)
    OUT["bearMarkets"] = tp
    note("약세장 전환점", tp)
    OUT["availability"] = AV
    note("데이터 확보", AV)
    Path("research/out").mkdir(parents=True, exist_ok=True)
    Path("research/out/turning_points.json").write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
