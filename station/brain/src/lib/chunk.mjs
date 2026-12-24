// Text extraction + chunking for the Digital Brain.
// Pure Node, no deps. Handles text-ish files; flags binaries for later connectors.

import fs from 'node:fs';
import path from 'node:path';

// File types we can read as text today. PDFs/docx/images are Phase-2 (connectors/OCR).
const TEXT_EXT = new Set([
  '.md', '.markdown', '.txt', '.mdx', '.rst',
  '.json', '.jsonc', '.yaml', '.yml', '.toml',
  '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx',
  '.py', '.rb', '.go', '.rs', '.java', '.c', '.h', '.cpp',
  '.html', '.css', '.sh', '.env.example', '.sql', '.csv',
]);

// Directories we never descend into.
const SKIP_DIRS = new Set([
  'node_modules', '.git', '.expo', 'dist', 'build', '.next',
  'ios', 'android', '.cache', 'coverage', '.turbo', 'vendor',
  '__pycache__', '.venv', 'venv', '.DS_Store',
]);

const MAX_FILE_BYTES = 2_000_000; // skip huge files for v0

// Noise files: lockfiles, minified bundles, sourcemaps. Pure generated content —
// indexing them (esp. package-lock.json) floods the index and dilutes retrieval.
const SKIP_FILES = new Set([
  'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'npm-shrinkwrap.json',
  'composer.lock', 'cargo.lock', 'gemfile.lock', 'poetry.lock', 'bun.lockb',
]);
const SKIP_FILE_RE = /\.(min\.(js|css)|map|lock)$/i;

export function isNoiseFile(p) {
  const base = path.basename(p).toLowerCase();
  return SKIP_FILES.has(base) || SKIP_FILE_RE.test(base);
}

export function isTextFile(p) {
  const base = path.basename(p).toLowerCase();
  const ext = path.extname(base);
  return TEXT_EXT.has(ext);
}

export function walk(root, out = []) {
  let entries;
  try {
    entries = fs.readdirSync(root, { withFileTypes: true });
  } catch {
    return out;
  }
  for (const e of entries) {
    if (e.name.startsWith('.') && e.name !== '.env.example') continue;
    const full = path.join(root, e.name);
    if (e.isDirectory()) {
      if (SKIP_DIRS.has(e.name)) continue;
      walk(full, out);
    } else if (e.isFile()) {
      if (!isTextFile(full) || isNoiseFile(full)) continue;
      let stat;
      try { stat = fs.statSync(full); } catch { continue; }
      if (stat.size > MAX_FILE_BYTES || stat.size === 0) continue;
      out.push(full);
    }
  }
  return out;
}

// Split a document into overlapping chunks by paragraph, capped by char budget.
export function chunkText(text, { maxChars = 1200, overlap = 150 } = {}) {
  const paras = text.split(/\n{2,}/).map((s) => s.trim()).filter(Boolean);
  const chunks = [];
  let buf = '';
  for (const p of paras) {
    if ((buf + '\n\n' + p).length > maxChars && buf) {
      chunks.push(buf);
      // carry a little overlap for context continuity
      buf = buf.slice(Math.max(0, buf.length - overlap)) + '\n\n' + p;
    } else {
      buf = buf ? buf + '\n\n' + p : p;
    }
  }
  if (buf.trim()) chunks.push(buf);
  // hard-split any monster chunk (e.g. minified file / giant table)
  const final = [];
  for (const c of chunks) {
    if (c.length <= maxChars * 1.5) { final.push(c); continue; }
    for (let i = 0; i < c.length; i += maxChars) final.push(c.slice(i, i + maxChars));
  }
  return final;
}

export function readDoc(file) {
  try {
    return fs.readFileSync(file, 'utf8');
  } catch {
    return null;
  }
}
