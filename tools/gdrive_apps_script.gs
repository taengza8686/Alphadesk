// AlphaMining → Google Drive 보관용 Apps Script (태헌님 구글 계정에서 실행 · 무료)
// 하는 일: GitHub 작업이 비밀값과 함께 요청하면, 내 드라이브 'AlphaMining 보관' 폴더 아래에 날짜 폴더를 만들고
//          대용량 업로드 주소(재개 가능 업로드 세션)를 돌려준다. 실제 파일은 GitHub가 그 주소로 직접 올림.
// 처음 한 번: 편집기에서 setup 실행 → 실행 로그에 나온 비밀값을 GitHub Secret GDRIVE_SECRET 에 넣기
const ROOT_NAME = 'AlphaMining 보관';

function setup() {
  const p = PropertiesService.getScriptProperties();
  let s = p.getProperty('SECRET');
  if (!s) { s = Utilities.getUuid() + Utilities.getUuid().slice(0, 8); p.setProperty('SECRET', s); }
  folderPath_('');   // 보관 폴더 만들기 + 드라이브 권한 승인
  Logger.log('GDRIVE_SECRET = ' + s);
}

function doPost(e) {
  try {
    const q = JSON.parse(e.postData.contents || '{}');
    if (!q.secret || q.secret !== PropertiesService.getScriptProperties().getProperty('SECRET')) return out_({ error: 'forbidden' });
    const name = String(q.name || '').replace(/[\\/]/g, '_').slice(0, 120);
    const size = Number(q.size);
    if (!name || !(size > 0)) return out_({ error: 'bad_request' });
    const f = folderPath_(String(q.path || ''));
    if (q.action === 'list') return out_({ files: listNames_(f) });
    const meta = { name: name, parents: [f.getId()], mimeType: q.mime || 'application/gzip' };
    const r = UrlFetchApp.fetch('https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,name,size', {
      method: 'post', contentType: 'application/json; charset=UTF-8', payload: JSON.stringify(meta), muteHttpExceptions: true,
      headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), 'X-Upload-Content-Type': meta.mimeType, 'X-Upload-Content-Length': String(size) }
    });
    const h = r.getHeaders(), loc = h.Location || h.location;
    if (!loc) return out_({ error: 'session_failed', status: r.getResponseCode(), body: r.getContentText().slice(0, 300) });
    return out_({ upload: loc, folder: f.getName() });
  } catch (err) {
    return out_({ error: String(err).slice(0, 300) });
  }
}

function folderPath_(path) {
  let f = child_(DriveApp.getRootFolder(), ROOT_NAME);
  path.split('/').filter(String).forEach(function (n) { f = child_(f, n.slice(0, 60)); });
  return f;
}
function child_(parent, name) { const it = parent.getFoldersByName(name); return it.hasNext() ? it.next() : parent.createFolder(name); }
function listNames_(f) { const out = [], it = f.getFiles(); while (it.hasNext() && out.length < 200) out.push(it.next().getName()); return out; }
function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
// 드라이브 권한(파일 쓰기)·외부 요청 권한이 필요하다는 표시용 — 실행되지 않음
function scopes_() { DriveApp.getRootFolder(); UrlFetchApp.fetch('https://www.google.com'); }
