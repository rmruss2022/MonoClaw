#!/usr/bin/env node
// Station — Persona Engine.
// Runs an expert rubric (personas/*.json) against a project in the Digital Brain and
// returns STRUCTURED, grounded, cited critique — the way a real expert would review it.
//
// This is Station's differentiator made executable: the rubric encodes HOW an expert
// reviews (workflow + evaluation dimensions + what good/bad looks like); the brain
// supplies the real artifacts; the user's Claude CLI does the reasoning; output is
// structured findings tied to sources.
//
// Usage:
//   node src/persona.mjs <project> --persona pm|engineer|designer [--index data/brain.json]
//   node src/persona.mjs --list

import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { loadIndex } from './search.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PERSONA_DIR = path.join(__dirname, '..', '..', 'personas');
const DEFAULT_INDEX = path.join(__dirname, '..', 'data', 'brain.json');

// Prefer the files that actually describe a project when assembling review context.
const DOC_PRIORITY = /(readme|spec|brand|product|roadmap|concept|architect|plan|business|pitch|vision|design)/i;
const CONTEXT_BUDGET_CHARS = 16000;

export function listPersonas() {
  if (!fs.existsSync(PERSONA_DIR)) return [];
  return fs.readdirSync(PERSONA_DIR)
    .filter((f) => f.endsWith('.json') && !f.includes('.template.'))
    .map((f) => {
      try {
        const p = JSON.parse(fs.readFileSync(path.join(PERSONA_DIR, f), 'utf8'));
        return { id: p.id, role: p.role, emoji: p.emoji || '•' };
      } catch { return null; }
    })
    .filter(Boolean);
}

export function loadPersona(id) {
  const file = path.join(PERSONA_DIR, `${id}.json`);
  if (!fs.existsSync(file)) {
    const avail = listPersonas().map((p) => p.id).join(', ');
    throw new Error(`Unknown persona "${id}". Available: ${avail}`);
  }
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

// Assemble a diverse, informative slice of a project for whole-project review:
// one chunk per source file (coverage), priority docs first, capped by a char budget.
export function gatherProjectContext(index, project, { budget = CONTEXT_BUDGET_CHARS } = {}) {
  const data = typeof index === 'string' ? loadIndex(index) : index;
  const inProject = data.chunks.filter((c) => c.project === project);
  if (!inProject.length) {
    const projects = [...new Set(data.chunks.map((c) => c.project))];
    throw new Error(`No chunks for project "${project}". Indexed: ${projects.join(', ')}`);
  }

  // Rank: priority-doc first chunks win; then first chunks of other files; then the rest.
  const score = (c) =>
    (DOC_PRIORITY.test(c.source) ? 1000 : 0) + (c.chunk === 0 ? 100 : 0) - c.chunk;

  // One chunk per file first (coverage across the project), ordered by score.
  const byFile = new Map();
  for (const c of inProject.sort((a, b) => score(b) - score(a))) {
    if (!byFile.has(c.source)) byFile.set(c.source, c);
  }
  const ordered = [...byFile.values()];

  const picked = [];
  let used = 0;
  for (const c of ordered) {
    if (used + c.text.length > budget && picked.length >= 6) break;
    picked.push(c);
    used += c.text.length;
  }
  return picked;
}

export function buildReviewPrompt(persona, project, chunks) {
  const context = chunks.map((c, i) =>
    `[${i + 1}] ${c.source}\n${c.text}`).join('\n\n---\n\n');

  const dims = persona.dimensions.map((d) =>
    `- ${d.key} (weight ${d.weight}): ${d.prompt}\n    good: ${d.good}\n    bad: ${d.bad}`,
  ).join('\n');

  const outputs = Object.entries(persona.outputs)
    .map(([k, v]) => `  "${k}": ${JSON.stringify(v)}`).join(',\n');

  return [
    `You are ${persona.role}. ${persona.background}`,
    `Your core lens: ${persona.lens}`,
    ``,
    `You are reviewing the project "${project}". Work through it the way you actually would:`,
    persona.workflow.map((s, i) => `${i + 1}. ${s}`).join('\n'),
    ``,
    `Evaluate these dimensions (1-5, where 5 is excellent):`,
    dims,
    ``,
    `RULES:`,
    `- Use ONLY the numbered context below (the project's real artifacts). Cite as [n].`,
    `- Be specific and opinionated — react like a real expert with lived experience, not a neutral summarizer.`,
    `- If something important is missing from the context, say so rather than inventing it.`,
    ``,
    `=== PROJECT CONTEXT ===`,
    context,
    ``,
    `=== OUTPUT ===`,
    `Respond with ONLY a single JSON object (no prose before or after), shaped exactly:`,
    `{`,
    outputs,
    `}`,
    `For "strengths"/"weaknesses"/"new_ideas" use arrays of short strings (include [n] citations).`,
    `For "scores" use an object mapping each dimension key to {"score": <1-5>, "why": "<one line>"}.`,
  ].join('\n');
}

// Pull the first balanced JSON object out of a model response (handles code fences / stray prose).
export function extractJSON(text) {
  if (!text) return null;
  let s = text.replace(/```json\s*|\s*```/g, '');
  const start = s.indexOf('{');
  if (start === -1) return null;
  let depth = 0, inStr = false, esc = false;
  for (let i = start; i < s.length; i++) {
    const ch = s[i];
    if (inStr) {
      if (esc) esc = false;
      else if (ch === '\\') esc = true;
      else if (ch === '"') inStr = false;
    } else if (ch === '"') inStr = true;
    else if (ch === '{') depth++;
    else if (ch === '}') { depth--; if (depth === 0) {
      try { return JSON.parse(s.slice(start, i + 1)); } catch { return null; }
    } }
  }
  return null;
}

function runClaude(prompt) {
  const res = spawnSync('claude', ['-p', prompt], { encoding: 'utf8', maxBuffer: 50 * 1024 * 1024 });
  if (res.error) {
    return { ok: false, err: res.error.code === 'ENOENT'
      ? 'Claude CLI not found on PATH. Install it and run `claude login`.' : String(res.error) };
  }
  if (res.status !== 0) return { ok: false, err: res.stderr || `claude exited ${res.status}` };
  return { ok: true, out: res.stdout.trim() };
}

export function reviewProject({ project, personaId, index = DEFAULT_INDEX, runner = runClaude }) {
  const persona = loadPersona(personaId);
  const chunks = gatherProjectContext(index, project);
  const sources = chunks.map((c, i) => ({ n: i + 1, source: c.source, project: c.project }));
  const prompt = buildReviewPrompt(persona, project, chunks);
  const r = runner(prompt);
  if (!r.ok) return { ok: false, err: r.err, persona: persona.role, project, sources };
  const findings = extractJSON(r.out);
  if (!findings) return { ok: false, err: 'Could not parse structured findings from model output.', raw: r.out, persona: persona.role, project, sources };
  return { ok: true, persona: persona.role, emoji: persona.emoji, project, findings, sources };
}

// ─── CLI ─────────────────────────────────────────────────────────────────────
function printReport(r) {
  if (!r.ok) { console.error(`\n✗ ${r.err}\n`); if (r.raw) console.error(r.raw.slice(0, 600)); process.exit(2); }
  const f = r.findings;
  const line = '─'.repeat(64);
  console.log(`\n${r.emoji || ''} ${r.persona} reviewing: ${r.project}\n${line}`);
  if (f.verdict) console.log(`\n${f.verdict}`);
  const list = (title, arr) => {
    if (!arr || !arr.length) return;
    console.log(`\n${title}`);
    (Array.isArray(arr) ? arr : [arr]).forEach((x) => console.log(`  • ${x}`));
  };
  list('STRENGTHS', f.strengths);
  list('WEAKNESSES', f.weaknesses);
  if (f.highest_leverage_change) console.log(`\nHIGHEST-LEVERAGE CHANGE\n  → ${f.highest_leverage_change}`);
  list('NEW IDEAS', f.new_ideas);
  if (f.scores && typeof f.scores === 'object') {
    console.log('\nSCORES');
    for (const [k, v] of Object.entries(f.scores)) {
      const sc = v && typeof v === 'object' ? v.score : v;
      const why = v && typeof v === 'object' ? ` — ${v.why}` : '';
      console.log(`  ${String(k).padEnd(18)} ${sc}/5${why}`);
    }
  }
  console.log(`\n${line}\ngrounded in: ${r.sources.map((s) => s.source).join(', ')}\n`);
}

function main() {
  const argv = process.argv.slice(2);
  if (argv.includes('--list')) {
    console.log('Personas:'); listPersonas().forEach((p) => console.log(`  ${p.emoji} ${p.id} — ${p.role}`));
    return;
  }
  let persona = 'pm', index = DEFAULT_INDEX; const rest = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--persona') { persona = argv[++i]; continue; }
    if (argv[i] === '--index') { index = argv[++i]; continue; }
    rest.push(argv[i]);
  }
  const project = rest.join(' ').trim();
  if (!project) { console.error('Usage: node src/persona.mjs <project> --persona pm|engineer|designer [--list]'); process.exit(1); }
  printReport(reviewProject({ project, personaId: persona, index }));
}

if (import.meta.url === `file://${process.argv[1]}`) main();
