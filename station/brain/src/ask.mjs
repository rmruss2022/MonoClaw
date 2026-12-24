#!/usr/bin/env node
// Station Digital Brain — ask.
// Retrieve the most relevant chunks from YOUR indexed work, then ground your
// authenticated Claude CLI on them to produce a cited answer.
//
// This is the whole Station premise in one script: your brain + your Claude.
//
// Usage: node src/ask.mjs "what's the positioning for favorly vs openhome?"
//        [--k 8] [--index data/brain.json] [--persona pm|engineer|reviewer]

import { spawnSync } from 'node:child_process';
import { retrieve } from './search.mjs';

export const PERSONAS = {
  default:
    'You are Station, a sharp assistant with full context on the user\'s projects. ' +
    'Answer directly and concretely.',
  pm:
    'You are a senior product manager reviewing the user\'s work. Be opinionated: ' +
    'call out what\'s strong, what\'s weak, and the single highest-leverage change. ' +
    'Ground every claim in the provided context.',
  engineer:
    'You are a staff engineer. Assess architecture, risk, and feasibility. Be specific ' +
    'about trade-offs and what you\'d change. Ground every claim in the provided context.',
  reviewer:
    'You are a discerning first-time user with good taste in software. React honestly to ' +
    'what you see — what delights you, what confuses you, what you\'d drop. Be concrete.',
};

function parseArgs(argv) {
  let k = 8, index, persona = 'default';
  const q = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--k') { k = parseInt(argv[++i], 10) || 8; continue; }
    if (argv[i] === '--index') { index = argv[++i]; continue; }
    if (argv[i] === '--persona') { persona = argv[++i] || 'default'; continue; }
    q.push(argv[i]);
  }
  return { query: q.join(' ').trim(), k, index, persona };
}

export function buildPrompt(query, hits, personaText) {
  const context = hits.map((h, i) =>
    `[${i + 1}] source: ${h.source} (project: ${h.project})\n${h.text}`,
  ).join('\n\n---\n\n');

  return (
    `${personaText}\n\n` +
    `Use ONLY the context below (the user's own indexed work) to answer. ` +
    `Cite sources inline as [n] matching the blocks. If the context is insufficient, ` +
    `say what's missing rather than inventing.\n\n` +
    `=== CONTEXT ===\n${context}\n\n` +
    `=== QUESTION ===\n${query}\n`
  );
}

function runClaude(prompt) {
  // Shell out to the user's authenticated Claude CLI (-p = one-shot print).
  const res = spawnSync('claude', ['-p', prompt], {
    encoding: 'utf8',
    maxBuffer: 50 * 1024 * 1024,
  });
  if (res.error) {
    if (res.error.code === 'ENOENT') {
      return { ok: false, err: 'Claude CLI not found on PATH. Install + `claude login`.' };
    }
    return { ok: false, err: String(res.error) };
  }
  if (res.status !== 0) {
    return { ok: false, err: res.stderr || `claude exited ${res.status}` };
  }
  return { ok: true, out: res.stdout.trim() };
}

function main() {
  const { query, k, index, persona } = parseArgs(process.argv.slice(2));
  if (!query) {
    console.error('Usage: node src/ask.mjs "question" [--persona pm|engineer|reviewer]');
    process.exit(1);
  }
  const personaText = PERSONAS[persona] || PERSONAS.default;
  const hits = retrieve(query, { index, k });

  if (!hits.length) {
    console.log('Nothing in your brain matched that. Have you ingested the right folder?');
    return;
  }

  const prompt = buildPrompt(query, hits, personaText);
  const r = runClaude(prompt);

  if (!r.ok) {
    // Graceful fallback: still show the grounded sources even without the LLM.
    console.error(`\n⚠ ${r.err}\n`);
    console.log('Top sources from your brain (LLM unavailable):\n');
    hits.slice(0, 5).forEach((h, i) =>
      console.log(`[${i + 1}] ${h.source} (${h.project})\n    ${h.text.slice(0, 200).replace(/\s+/g, ' ')}…\n`));
    process.exit(2);
  }

  console.log(r.out);
  console.log('\n— grounded in: ' + hits.slice(0, 5).map((h) => h.source).join(', '));
}

if (import.meta.url === `file://${process.argv[1]}`) main();
