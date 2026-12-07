// 텔레그램 웹훅 — 봇이 관리자로 있는 채널에 글이 올라오거나 수정되면 텔레그램이 여기로 보냄 (로그인 예외, 비밀 헤더로 검증)
import { tgSecret, fromBot, fileItem } from '../../../functions-lib/telegram.js';

const ok = () => new Response('ok');
export async function onRequestPost({ request, env }) {
  if (!env.TELEGRAM_BOT_TOKEN || !env.NOTES_DB) return new Response('not configured', { status: 503 });
  if (request.headers.get('X-Telegram-Bot-Api-Secret-Token') !== await tgSecret(env.TELEGRAM_BOT_TOKEN)) return new Response('forbidden', { status: 403 });
  let u = null; try { u = await request.json(); } catch (e) { return ok(); }
  const p = u?.channel_post || u?.edited_channel_post;
  if (!p || !p.chat) return ok();
  if (env.TELEGRAM_CHANNEL_ID && String(p.chat.id) !== String(env.TELEGRAM_CHANNEL_ID).trim()) return ok();
  try { await fileItem(env.NOTES_DB, fromBot(p), !!u.edited_channel_post); }
  catch (e) { console.log('telegram file error', String(e && e.message || e)); }   // 200을 돌려줘야 텔레그램이 같은 글을 반복 전송하지 않음
  return ok();
}
export const onRequestGet = () => new Response('telegram webhook', { status: 200 });
