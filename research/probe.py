"""예약 실행기와 같은 방식으로 빌드 시작 요청 시험 (임시, 키 값은 출력하지 않음)."""
import os, requests
tok = os.environ.get("DISPATCH_TOKEN", "").strip()
print("키 있음", bool(tok), flush=True)
r = requests.post("https://api.github.com/repos/taengza8686/Alphadesk/actions/workflows/deploy.yml/dispatches", timeout=30,
                  headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "alphamining-cron"},
                  json={"ref": "main", "inputs": {"auto": "1"}})
print("dispatch", r.status_code, r.text[:200], flush=True)
