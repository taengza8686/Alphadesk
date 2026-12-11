// 공개 채널 미리보기 읽기 — GitHub Actions 10분 주기 호출(비밀 헤더로 검증). 다른 봇이 올린 글(웹훅 미전달) 보완
import { tgSecret } from '../../../functions-lib/telegram.js';
import { pollPublic } from '../../../functions-lib/tgpoll.js';

export async function onRequestPost({ request, env }) {
  if (!env.TELEGRAM_BOT_TOKEN || !env.NOTES_DB) return new Response('not configured', { status: 503 });
  if (request.headers.get('X-Telegram-Bot-Api-Secret-Token') !== await tgSecret(env.TELEGRAM_BOT_TOKEN)) return new Response('forbidden', { status: 403 });
  let r; try { r = await pollPublic(env, { force: true }); } catch (e) { r = { error: String(e?.message || e) }; }
  return new Response(JSON.stringify(r), { headers: { 'Content-Type': 'application/json' } });
}
