#!/usr/bin/env node
// Station Digital Brain — search (retrieval only, no LLM).
// Usage: node src/search.mjs "your query" [--k 8] [--index data/brain.json]

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildBM25, searchBM25 } from './lib/bm25.mjs';
// retrieveBlended is defined below and used by main() for comparison queries.

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_INDEX = path.join(__dirname, '..', 'data', 'brain.json');

export function loadIndex(file = DEFAULT_INDEX) {
  if (!fs.existsSync(file)) {
    throw new Error(`No index at ${file}. Run: node src/ingest.mjs <folder>`);
  }
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

export function retrieve(query, { index = DEFAULT_INDEX, k = 8 } = {}) {
  const data = typeof index === 'string' ? loadIndex(index) : index;
  const stats = buildBM25(data.chunks);
  return searchBM25(stats, data.chunks, query, k);
}

// Split a comparison query ("X vs Y", "X versus Y", "X compared to Y") into subjects.
// Returns [] when there's only one subject (callers fall back to plain retrieve).
export function splitSubjects(query) {
  const parts = query
    .split(/\s+(?:vs\.?|versus|compared to|against|or)\s+/i)
    .map((s) => s.trim())
    .filter(Boolean);
  return parts.length >= 2 ? parts : [];
}

const chunkKey = (h) => `${h.source}#${h.chunk}`;

// Multi-subject blended retrieval. For "favorly vs openhome" this guarantees BOTH
// subjects are represented instead of one side dominating the ranking.
export function retrieveBlended(query, { index = DEFAULT_INDEX, k = 8 } = {}) {
  const data = typeof index === 'string' ? loadIndex(index) : index;
  const stats = buildBM25(data.chunks);
  const run = (q, n) => searchBM25(stats, data.chunks, q, n);

  const subjects = splitSubjects(query);
  if (subjects.length < 2) return run(query, k);

  // Reserve a fair share of slots per subject FIRST (these are guaranteed to appear),
  // then fill any remaining slots with whole-query relevance. Reserving before the
  // final cut is what actually prevents one side from dominating.
  const perSubject = Math.max(1, Math.floor(k / subjects.length));
  const out = [];
  const seen = new Set();
  const take = (h) => {
    const key = chunkKey(h);
    if (seen.has(key)) return;
    seen.add(key);
    out.push(h);
  };

  for (const s of subjects) {
    for (const h of run(s, perSubject)) take({ ...h, subject: s });
  }
  for (const h of run(query, k)) { if (out.length >= k) break; take(h); }

  // Present most-relevant first, but every subject's reserved hits are already in.
  return out.sort((a, b) => b.score - a.score).slice(0, k);
}

function main() {
  const argv = process.argv.slice(2);
  let k = 8, indexFile = DEFAULT_INDEX;
  const qParts = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--k') { k = parseInt(argv[++i], 10) || 8; continue; }
    if (argv[i] === '--index') { indexFile = argv[++i]; continue; }
    qParts.push(argv[i]);
  }
  const query = qParts.join(' ').trim();
  if (!query) {
    console.error('Usage: node src/search.mjs "your query" [--k 8]');
    process.exit(1);
  }
  const hits = retrieveBlended(query, { index: indexFile, k });
  if (!hits.length) { console.log('(no matches)'); return; }
  const subjects = splitSubjects(query);
  if (subjects.length >= 2) console.log(`(blended across: ${subjects.join(' | ')})`);
  for (const h of hits) {
    const preview = h.text.replace(/\s+/g, ' ').slice(0, 160);
    console.log(`\n[${h.score.toFixed(2)}] ${h.source}#${h.chunk}  (${h.project})`);
    console.log(`  ${preview}…`);
  }
}

if (import.meta.url === `file://${process.argv[1]}`) main();
