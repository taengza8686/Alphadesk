// AlphaMining 데이터 빌드 시작 알림이 (Cloudflare Cron Trigger)
// GitHub 예약 실행이 몇 시간씩 밀리는 일이 있어, Cloudflare가 정해진 시각에 GitHub 빌드를 직접 시작시킨다.
// 같은 날 이미 성공한 빌드가 있으면 GitHub 쪽 guard가 알아서 건너뛴다(inputs.auto = "1").
const URL = 'https://api.github.com/repos/taengza8686/Alphadesk/actions/workflows/deploy.yml/dispatches';

async function kick(env) {
  if (!env.GH_DISPATCH_TOKEN) return new Response('GH_DISPATCH_TOKEN 없음', { status: 500 });
  const r = await fetch(URL, {
    method: 'POST',
    headers: { Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'alphamining-cron' },
    body: JSON.stringify({ ref: 'main', inputs: { auto: '1' } }),
  });
  console.log('dispatch', r.status, r.status === 204 ? '' : (await r.text()).slice(0, 200));
  return r;
}

export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(kick(env)); },
  async fetch() { return new Response('alphamining-cron', { status: 200 }); },
};
