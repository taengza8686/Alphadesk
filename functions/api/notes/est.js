// 07-2 EPS 추정치 차트용: 한 기업의 일별 컨센서스 기록 (로그인 사용자)
import { json, needDb } from '../../../functions-lib/notes.js';

export async function onRequestGet({ request, env }) {
  const e = needDb(env); if (e) return e;
  const t = (new URL(request.url).searchParams.get('t') || '').toUpperCase().trim();
  if (!/^[A-Z0-9.\-]{1,10}$/.test(t)) return json({ error: 'bad_ticker' }, 400);
  try {
    const rs = await env.NOTES_DB.prepare('SELECT pend, d, label, eps, eps_lo, eps_hi, eps_n, rev, rev_n, up7, up30, dn7, dn30, src FROM est_hist WHERE ticker = ? ORDER BY pend, d').bind(t).all();
    return json({ ticker: t, rows: rs.results || [] });
  } catch (err) {
    return json({ ticker: t, rows: [], note: 'no_table' });   // 첫 빌드 전
  }
}
