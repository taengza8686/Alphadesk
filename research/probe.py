import requests, json, time
H = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "AlphaDesk/1.0"}
m = requests.get("https://api.finra.org/metadata/group/otcMarket/name/consolidatedShortInterest", headers=H, timeout=30)
print("metadata", m.status_code, m.text[:1500])
for body in [{"limit": 5, "sortFields": ["-settlementDate"]},
             {"limit": 5, "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": "AAPL"}], "sortFields": ["-settlementDate"]}]:
    r = requests.post("https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest", headers=H, json=body, timeout=60)
    print("\nPOST", r.status_code, dict((k, v) for k, v in r.headers.items() if k.lower().startswith(("record", "x-", "content-range"))), r.text[:1500])
# 한 결산일 전체 건수·속도
r = requests.post("https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest", headers=H, timeout=120,
                  json={"limit": 5000, "compareFilters": [{"compareType": "EQUAL", "fieldName": "settlementDate", "fieldValue": "2026-11-13"}]})
print("\none date", r.status_code, len(r.content), r.headers.get("Record-Total"), r.text[:300])
# 가장 오래된 날짜
r = requests.post("https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest", headers=H, timeout=60,
                  json={"limit": 3, "compareFilters": [{"compareType": "EQUAL", "fieldName": "symbolCode", "fieldValue": "AAPL"}], "sortFields": ["settlementDate"]})
print("\noldest AAPL", r.status_code, r.text[:800])
