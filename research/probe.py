"""Cloudflare 토큰 권한 확인 (임시, 값은 출력하지 않음)."""
import os, requests
acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(); tok = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
H = {"Authorization": f"Bearer {tok}"}
r = requests.get("https://api.cloudflare.com/client/v4/user/tokens/verify", headers=H, timeout=30); print("verify", r.status_code, r.json().get("success"))
for u in [f"/accounts/{acc}/workers/scripts", f"/accounts/{acc}/workers/subdomain", f"/accounts/{acc}/pages/projects"]:
    r = requests.get("https://api.cloudflare.com/client/v4" + u, headers=H, timeout=30)
    j = r.json(); print(u.split(acc)[-1], r.status_code, j.get("success"), [e.get("message") for e in j.get("errors", [])][:2], len(j.get("result") or []) if isinstance(j.get("result"), list) else type(j.get("result")).__name__, flush=True)
