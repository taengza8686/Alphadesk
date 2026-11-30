// Gemini 호출 (JSON 응답) — 무료 키 기준: 분당 한도(429)는 잠깐 기다렸다 재시도, 하루 한도 초과는 바로 다음 모델로
export class GeminiError extends Error { constructor(msg, code) { super(msg); this.code = code; } }
export async function gemini(key, prompt) {
  const models = ['gemini-flash-latest', 'gemini-flash-lite-latest', 'gemini-2.5-flash-lite'];
  let last = '', daily = 0, tried = 0;
  for (const model of models) {
    for (let a = 0; a < 3; a++) {
      const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(key)}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ contents: [{ parts: [{ text: prompt }] }], generationConfig: { responseMimeType: 'application/json', temperature: 0.2 } }),
      });
      if (r.status === 404) break;                       // 이 키에서 못 쓰는 모델
      tried++;
      if (r.status === 429) {
        const t = await r.text().catch(() => '');
        if (/PerDay|per day|RequestsPerDay|daily/i.test(t)) { daily++; last = `${model} 하루 한도 초과`; break; }
        last = `${model} 분당 한도 초과`; await new Promise(res => setTimeout(res, [5000, 15000, 30000][a])); continue;
      }
      if ([500, 502, 503, 504].includes(r.status)) { last = `${model} 서버 혼잡(${r.status})`; await new Promise(res => setTimeout(res, [3000, 8000, 15000][a])); continue; }
      if (r.status === 400 || r.status === 403) { const t = await r.text().catch(() => '');
        throw new GeminiError(/API key|API_KEY/i.test(t) ? 'Gemini API 키가 잘못됐거나 만료됐습니다' : `Gemini 요청 거절(${r.status})`, 'key'); }
      if (!r.ok) { last = `${model} ${r.status}`; break; }
      const j = await r.json();
      const txt = j?.candidates?.[0]?.content?.parts?.[0]?.text || '';
      try { return { model, data: JSON.parse(txt) }; } catch (e) { last = `${model} 응답 형식 오류`; break; }
    }
  }
  if (daily && daily === tried) throw new GeminiError('Gemini 무료 하루 사용량을 다 썼습니다(한국 시간 오후 5시에 초기화)', 'daily');
  throw new GeminiError('Gemini 응답 실패: ' + last, 'fail');
}
