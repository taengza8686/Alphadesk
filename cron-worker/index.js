// Cloudflare Cron → GitHub Actions "Build & deploy" 실행 요청(workflow_dispatch).
// 이미 그날 데이터가 갱신됐으면 GitHub 쪽 guard 작업이 알아서 건너뜀(scheduled=true 로 보냄).
const REPO = 'taengza8686/Alphadesk', WORKFLOW = 'deploy.yml';

async function dispatch(env, why) {
  if (!env.GH_TOKEN) { console.log('GH_TOKEN 비밀값 없음'); return { ok: false, status: 0 }; }
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'alphamining-cron' },
    body: JSON.stringify({ ref: 'main', inputs: { scheduled: 'true', source: why } }),
  });
  const txt = r.status === 204 ? '' : await r.text();
  console.log(`dispatch ${why}: HTTP ${r.status} ${txt.slice(0, 200)}`);
  return { ok: r.status === 204, status: r.status };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil((async () => {
      for (let i = 0; i < 3; i++) {   // GitHub API 일시 오류면 1분 간격으로 최대 3번
        const res = await dispatch(env, `cloudflare-cron ${event.cron}`);
        if (res.ok || (res.status >= 400 && res.status < 500)) return;
        await new Promise(s => setTimeout(s, 60000));
      }
    })());
  },
};
