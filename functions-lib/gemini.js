// Gemini 호출 (JSON 응답) — 무료 키, 429/5xx 재시도 + 모델 대체
export async function gemini(key, prompt) {
  const models = ['gemini-flash-latest', 'gemini-flash-lite-latest'];
  let last = '';
  for (const model of models) {
    for (let a = 0; a < 3; a++) {
      const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(key)}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ contents: [{ parts: [{ text: prompt }] }], generationConfig: { responseMimeType: 'application/json', temperature: 0.2 } }),
      });
      if ([429, 500, 502, 503, 504].includes(r.status)) { last = `${model} ${r.status}`; await new Promise(res => setTimeout(res, [3000, 8000, 15000][a])); continue; }
      if (!r.ok) { last = `${model} ${r.status}`; break; }
      const j = await r.json();
      const txt = j?.candidates?.[0]?.content?.parts?.[0]?.text || '';
      try { return { model, data: JSON.parse(txt) }; } catch (e) { last = `${model} 응답 형식 오류`; break; }
    }
  }
  throw new Error('Gemini 응답 실패: ' + last);
}
