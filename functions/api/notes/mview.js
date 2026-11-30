// 07-0 [최근 Market View 요약 및 심리]
// Market Review 일별 노트의 [View] 항목만 모아 1W·1M·3M 요약과 심리 지수(0 Risk-Off ~ 100 Risk-On)를 만든다.
// GET: 저장된 결과(+새 View가 생겼는지 stale 표시) · POST: 다시 계산(편집 권한)
import { json, needDb, needEditor, stripText } from '../../../functions-lib/notes.js';
import { gemini } from '../../../functions-lib/gemini.js';

const DAY = 86400000;
const WIN = { '1W': 7, '1M': 30, '3M': 91 };

async function collectViews(db) {
  const { results: all } = await db.prepare('SELECT id, parent_id, title FROM nodes WHERE deleted_at IS NULL').all();
  const root = all.find(n => !n.parent_id && /^market\s*review$/i.test(String(n.title || '').trim())) || all.find(n => /^market\s*review$/i.test(String(n.title || '').trim()));
  if (!root) return { views: [], root: null };
  const kids = new Map(); all.forEach(n => { if (!kids.has(n.parent_id)) kids.set(n.parent_id, []); kids.get(n.parent_id).push(n); });
  const yearNow = new Date().getUTCFullYear();
  const ids = []; const walk = (id, d) => (kids.get(id) || []).forEach(n => {
    if (d === 0) { const y = +String(n.title).match(/(19|20)\d{2}/)?.[0]; if (y && y < yearNow - 1) return; }   // 최근 2개 연도만
    ids.push(n.id); walk(n.id, d + 1); });
  walk(root.id, 0);
  const byDate = new Map();
  for (let i = 0; i < ids.length; i += 40) {
    const chunk = ids.slice(i, i + 40);
    const { results } = await db.prepare(`SELECT id, html FROM nodes WHERE id IN (${chunk.map(() => '?').join(',')})`).bind(...chunk).all();
    for (const r of results) {
      const t = '\n' + stripText(r.html);
      const parts = t.split(/\n\s*Market Review\s*[-–]\s*(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일[^\n]*/);
      for (let k = 1; k + 3 < parts.length + 1; k += 4) {
        const date = `${parts[k]}-${String(parts[k + 1]).padStart(2, '0')}-${String(parts[k + 2]).padStart(2, '0')}`;
        const m = String(parts[k + 3] || '').match(/\[\s*View\s*\]\s*([\s\S]*?)(?=\n\s*\[[^\]\n]{1,30}\]\s*\n|$)/i);
        const v = m ? m[1].replace(/\n{2,}/g, '\n').trim() : '';
        if (v.length >= 4 && (!byDate.has(date) || v.length > byDate.get(date).text.length)) byDate.set(date, { date, title: v.split('\n')[0].slice(0, 80), text: v.slice(0, 1800), page: r.id });
      }
    }
  }
  const views = [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
  if (!views.length) return { views: [], root };
  const last = Date.parse(views[views.length - 1].date);
  return { views: views.filter(v => Date.parse(v.date) > last - WIN['3M'] * DAY), root };
}
function sig(views) { let h = 2166136261; for (const v of views) for (const c of v.date + v.text) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; } return views.length + ':' + h.toString(36); }

// Gemini를 못 쓸 때의 단순 키워드 점수(대체용)
const POS = ['랠리', '반등', '안도', '개선', '회복', '강세', '낙관', '긍정', 'risk-on', '리스크 온', '상승 기대', '완화', 'dovish', '비둘기', '매수', '저점', '해소', '호조', '서프라이즈', '기대감'];
const NEG = ['극악', '공포', '패닉', '폭락', '급락', '악화', '우려', '불안', '충격', '리스크 오프', 'risk-off', 'hawkish', '매파', '긴축', '악재', '경계', '신중', '침체', 'sell-off', '하락', '부담', '불확실'];
function lexScore(t) { const s = t.toLowerCase(); let p = 0, n = 0; POS.forEach(w => { p += s.split(w.toLowerCase()).length - 1; }); NEG.forEach(w => { n += s.split(w.toLowerCase()).length - 1; });
  return Math.round(50 + 50 * (p - n) / Math.max(4, p + n)); }

function aggregate(views, days) {
  const last = Date.parse(views[views.length - 1].date);
  const out = {};
  for (const [k, n] of Object.entries(WIN)) {
    const ds = days.filter(d => Date.parse(d.date) > last - n * DAY && Number.isFinite(d.score));
    const avg = ds.length ? Math.round(ds.reduce((a, d) => a + d.score, 0) / ds.length) : null;
    out[k] = { n: ds.length, from: ds[0]?.date || null, to: ds[ds.length - 1]?.date || null, score: avg };
  }
  return out;
}

async function build(env, views) {
  const items = views.map(v => `### ${v.date}\n${v.text}`).join('\n\n');
  const lastD = views[views.length - 1].date;
  const prompt = `당신은 미국 주식 시장 심리를 정리하는 애널리스트 보조입니다. 아래는 한 투자 리서처가 매 거래일 직접 쓴 Daily Market Review의 [View] 항목입니다(휴장일·휴가 등으로 빠진 날은 원래 없음). 첫 줄은 그날의 제목입니다.

규칙:
- 오직 아래 글에 있는 내용만 사용하세요. 외부 정보, 새 숫자, 추측을 넣지 마세요.
- 한국어로, 리서처가 쓴 표현과 판단을 최대한 살려 간결하게 쓰세요.
- 날짜별 심리 점수 score는 0~100 정수입니다. 100 = 강한 Risk-On(낙관·위험선호·매수 의지), 50 = 중립·관망, 0 = 강한 Risk-Off(공포·패닉·위험회피). 그날 글의 키워드, 말투(단정/신중/비관), 방향 판단을 근거로 매기세요. 시장이 올랐다는 사실보다 글쓴이의 시각(앞으로의 위험선호)을 우선합니다.
- 기간은 마지막 날짜 ${lastD} 기준: 1W = 최근 7일, 1M = 최근 30일, 3M = 최근 91일.

JSON 하나만 출력:
{
 "days":[{"date":"YYYY-MM-DD","score":정수,"keywords":["핵심 키워드 1~3개"],"why":"점수 근거 한 줄(25자 안팎)"}],   // 아래 모든 날짜
 "periods":{
   "1W":{"headline":"한 줄 요약","points":["핵심 관점 2~4개"],"keywords":["반복 키워드 3~6개"],"tone":"말투·심리 변화 한 줄"},
   "1M":{...같은 형식...},
   "3M":{...같은 형식...}
 },
 "note":"근거가 부족하거나 해석이 갈리는 부분(없으면 빈 문자열)"
}

[View 노트]
${items}`;
  if (!env.GEMINI_API_KEY) throw new Error('no_key');
  const { model, data } = await gemini(env.GEMINI_API_KEY, prompt);
  const map = new Map((data?.days || []).map(d => [String(d.date), d]));
  const days = views.map(v => { const d = map.get(v.date) || {}; const sc = Number(d.score);
    return { date: v.date, title: v.title, page: v.page, score: Number.isFinite(sc) ? Math.max(0, Math.min(100, Math.round(sc))) : lexScore(v.text), ai: Number.isFinite(sc),
      keywords: Array.isArray(d.keywords) ? d.keywords.slice(0, 3).map(String) : [], why: String(d.why || '').slice(0, 80) }; });
  const agg = aggregate(views, days);
  const periods = {};
  for (const k of Object.keys(WIN)) { const p = data?.periods?.[k] || {};
    periods[k] = { ...agg[k], headline: String(p.headline || ''), points: (p.points || []).slice(0, 5).map(String), keywords: (p.keywords || []).slice(0, 6).map(String), tone: String(p.tone || '') }; }
  return { model, days, periods, note: String(data?.note || '') };
}

export async function onRequestGet({ env }) {
  const e = needDb(env); if (e) return e;
  const db = env.NOTES_DB;
  const { views } = await collectViews(db);
  const row = await db.prepare("SELECT v FROM meta WHERE k = 'mview'").first();
  const cache = row ? JSON.parse(row.v) : null;
  const s = sig(views);
  return json({ ok: true, result: cache, viewDays: views.length, lastView: views[views.length - 1]?.date || null, stale: !cache || cache.sig !== s });
}

export async function onRequestPost({ env, data }) {
  const e = needDb(env) || needEditor(data); if (e) return e;
  const db = env.NOTES_DB;
  const { views } = await collectViews(db);
  if (!views.length) return json({ error: 'no_view', message: 'Market Review에서 [View] 항목을 찾지 못했습니다' }, 400);
  let res;
  try { res = await build(env, views); }
  catch (ex) {   // Gemini 실패 → 키워드 점수만이라도
    const days = views.map(v => ({ date: v.date, title: v.title, page: v.page, score: lexScore(v.text), ai: false, keywords: [], why: '' }));
    const agg = aggregate(views, days); const periods = {};
    for (const k of Object.keys(WIN)) periods[k] = { ...agg[k], headline: '', points: [], keywords: [], tone: '' };
    res = { model: null, days, periods, note: 'AI 요약 실패(' + String(ex.message || ex).slice(0, 80) + ') — 키워드 기반 점수만 표시', fallback: true };
  }
  const out = { ...res, sig: sig(views), generatedAt: new Date().toISOString(), lastView: views[views.length - 1].date };
  await db.prepare("INSERT INTO meta (k, v) VALUES ('mview', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v").bind(JSON.stringify(out)).run();
  return json({ ok: true, result: out, stale: false });
}
