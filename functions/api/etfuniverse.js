// 02-3 ETF Monitoring 사용자 추가 ETF — Cloudflare KV 키: universe:etf
// GET: 목록(로그인 사용자) · POST {ticker, cat?, sub?, tag?}: 추가(편집 권한) · DELETE ?ticker=: 제외(편집 권한)
// 기본 194개는 저장소의 etf_universe.json, 여기에는 사이트에서 추가한 ETF만 저장. 다음 자동 갱신 때 10년 가격·정보를 수집.
import { json } from '../../functions-lib/auth.js';

const KEY = 'universe:etf';
const MAX = 200;
const RE_T = /^[A-Z][A-Z0-9]{0,5}$/;
const CATS = ['지역', '국가', '섹터', '산업', '테마'];
const clip = (s, n) => String(s ?? '').replace(/[\u0000-\u001f<>]/g, ' ').trim().slice(0, n);

async function load(env) { return (await env.PF_KV.get(KEY, 'json')) || { items: [] }; }

async function lookup(t) {
  // Yahoo 일봉 차트로 미국 상장 ETF인지 확인
  try {
    const r = await fetch(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(t)}?range=5d&interval=1d`,
      { headers: { 'User-Agent': 'Mozilla/5.0 AlphaDesk' } });
    if (r.status === 404) return { ok: false, reason: 'not_found' };
    if (!r.ok) return { ok: null };
    const m = (await r.json())?.chart?.result?.[0]?.meta;
    if (!m) return { ok: false, reason: 'not_found' };
    const us = ['NMS', 'NGM', 'NCM', 'NYQ', 'ASE', 'PCX', 'BATS', 'NAS', 'NYS', 'BTS'].includes(m.exchangeName) || /^(NasdaqGS|NasdaqGM|NasdaqCM|NYSE|NYSEArca|NYSE American|Cboe)/.test(m.fullExchangeName || '');
    if (!us) return { ok: false, reason: 'not_us', exchange: m.fullExchangeName || m.exchangeName };
    return { ok: true, name: m.longName || m.shortName || t, exchange: m.fullExchangeName || m.exchangeName, type: m.instrumentType };
  } catch (e) { return { ok: null }; }
}

export async function onRequest({ request, env, data }) {
  const u = data.user;
  if (!u) return json({ error: 'login_required' }, 401);
  if (!env.PF_KV) return json({ error: 'not_configured' }, 503);
  const m = request.method;
  if (m === 'GET') return json(await load(env));
  if (u.role !== 'admin') return json({ error: 'forbidden', message: '편집 권한이 있는 계정만 ETF 유니버스를 바꿀 수 있습니다' }, 403);

  if (m === 'POST') {
    let b; try { b = await request.json(); } catch (e) { return json({ error: 'bad_json' }, 400); }
    const t = String(b?.ticker || '').trim().toUpperCase().replace(/\s+US\s+EQUITY$/i, '').trim();
    if (!RE_T.test(t)) return json({ error: 'bad_ticker', message: '티커 형식이 올바르지 않습니다 (예: SMH, ARKK)' }, 400);
    const doc = await load(env);
    if (doc.items.some(x => x.ticker === t)) return json({ error: 'exists', message: `${t}는 이미 추가돼 있습니다` }, 409);
    if (doc.items.length >= MAX) return json({ error: 'full', message: `최대 ${MAX}개까지 추가할 수 있습니다` }, 400);
    const chk = await lookup(t);
    if (chk.ok === false) return json({ error: chk.reason, message: chk.reason === 'not_us' ? `${t}: 미국 거래소 상장 ETF가 아닙니다 (${chk.exchange || '?'})` : `${t}: Yahoo Finance에서 찾을 수 없는 티커입니다` }, 400);
    if (chk.type && chk.type !== 'ETF') return json({ error: 'not_etf', message: `${t}: ETF가 아닙니다 (${chk.type === 'EQUITY' ? '주식' : chk.type}) — 주식은 '+ 신규 유니버스 종목 추가'를 쓰세요` }, 400);
    const cat = CATS.includes(b?.cat) ? b.cat : '사용자 추가';
    const item = { ticker: t, name: clip(chk.name || t, 120), exchange: clip(chk.exchange, 40), cat, sub: clip(b?.sub, 40) || '미분류', tag: clip(b?.tag, 60),
      addedAt: new Date().toISOString(), addedBy: u.id, verified: chk.ok === true };
    doc.items.push(item);
    doc.items.sort((a, b2) => a.ticker.localeCompare(b2.ticker));
    doc.updatedAt = item.addedAt;
    await env.PF_KV.put(KEY, JSON.stringify(doc));
    return json({ ok: true, item, ...doc });
  }

  if (m === 'DELETE') {
    const t = (new URL(request.url).searchParams.get('ticker') || '').toUpperCase();
    const doc = await load(env);
    const n = doc.items.length;
    doc.items = doc.items.filter(x => x.ticker !== t);
    if (doc.items.length === n) return json({ error: 'not_found' }, 404);
    doc.updatedAt = new Date().toISOString();
    await env.PF_KV.put(KEY, JSON.stringify(doc));
    return json({ ok: true, ...doc });
  }
  return json({ error: 'method_not_allowed' }, 405);
}
