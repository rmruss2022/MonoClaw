// Minimal BM25 retrieval over the chunk index. Pure Node, no deps.
// Good enough for a grounded, cited v0; swap for embeddings in Phase 2.

const STOP = new Set((
  'the a an and or but if then else of to in on at for with without by from up down ' +
  'is are was were be been being do does did this that these those it its as i you he ' +
  'she we they them his her their our your my me not no yes can will would should could ' +
  'have has had about into over under than too very just so what which who whom'
).split(/\s+/));

export function tokenize(text) {
  return (text.toLowerCase().match(/[a-z0-9][a-z0-9_-]{1,}/g) || [])
    .filter((t) => !STOP.has(t) && t.length <= 32);
}

// Build BM25 stats from an array of { id, text, ... } chunks.
export function buildBM25(chunks) {
  const docs = chunks.map((c) => tokenize(c.text));
  const df = new Map();
  for (const toks of docs) {
    for (const t of new Set(toks)) df.set(t, (df.get(t) || 0) + 1);
  }
  const avgdl = docs.reduce((s, d) => s + d.length, 0) / (docs.length || 1);
  const tf = docs.map((toks) => {
    const m = new Map();
    for (const t of toks) m.set(t, (m.get(t) || 0) + 1);
    return m;
  });
  return { df, avgdl, tf, lens: docs.map((d) => d.length), N: docs.length };
}

export function searchBM25(stats, chunks, query, topK = 8) {
  const { df, avgdl, tf, lens, N } = stats;
  const k1 = 1.5, b = 0.75;
  const qTokens = [...new Set(tokenize(query))];
  const scored = [];
  for (let i = 0; i < N; i++) {
    let score = 0;
    for (const t of qTokens) {
      const n = df.get(t);
      if (!n) continue;
      const f = tf[i].get(t) || 0;
      if (!f) continue;
      const idf = Math.log(1 + (N - n + 0.5) / (n + 0.5));
      const denom = f + k1 * (1 - b + (b * lens[i]) / avgdl);
      score += idf * ((f * (k1 + 1)) / denom);
    }
    if (score > 0) scored.push({ i, score });
  }
  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, topK).map(({ i, score }) => ({ ...chunks[i], score }));
}
