"""파일 하나를 태헌님 Google Drive 'AlphaMining 보관/<경로>'에 올린다 (Apps Script 웹 앱 경유 · 무료).
사용: python tools/gdrive_upload.py <파일> <드라이브 하위 경로 예: site/2026/12>
환경변수: GDRIVE_WEBAPP_URL, GDRIVE_SECRET (GitHub Secret)
"""
import os
import sys
import time

import requests


def main(path, sub):
    url = (os.environ.get("GDRIVE_WEBAPP_URL") or "").strip()
    sec = (os.environ.get("GDRIVE_SECRET") or "").strip()
    if not url or not sec:
        print("Google Drive 설정 없음(GDRIVE_WEBAPP_URL · GDRIVE_SECRET) → 건너뜀")
        return 0
    size = os.path.getsize(path)
    name = os.path.basename(path)
    for att in range(3):
        try:
            r = requests.post(url, json={"secret": sec, "name": name, "size": size, "path": sub}, timeout=90)   # 302 → GET 자동 처리
            j = r.json()
        except Exception as ex:  # noqa: BLE001
            print(f"  업로드 세션 요청 실패({att + 1}/3): {str(ex)[:150]}")
            time.sleep(10)
            continue
        if not j.get("upload"):
            print(f"  업로드 세션 거부: {j}")
            return 1
        try:
            with open(path, "rb") as fh:
                up = requests.put(j["upload"], data=fh, headers={"Content-Length": str(size)}, timeout=1800)
            if up.status_code in (200, 201):
                info = up.json()
                print(f"  Google Drive 저장 완료: AlphaMining 보관/{sub}/{name} ({size / 1e6:.1f}MB, id {info.get('id', '')[:8]}…)")
                return 0
            print(f"  업로드 실패 HTTP {up.status_code}: {up.text[:200]}")
        except Exception as ex:  # noqa: BLE001
            print(f"  업로드 중 오류({att + 1}/3): {str(ex)[:150]}")
        time.sleep(15)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
