#!/usr/bin/env node
// Station Digital Brain — ingest.
// Walk a folder, chunk every text doc, write a portable JSON index.
//
// Usage: node src/ingest.mjs <folder> [<folder> ...] [--out data/brain.json]

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { walk, chunkText, readDoc } from './lib/chunk.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_OUT = path.join(__dirname, '..', 'data', 'brain.json');

function parseArgs(argv) {
  const roots = [];
  let out = DEFAULT_OUT;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--out') { out = argv[++i]; continue; }
    roots.push(path.resolve(argv[i]));
  }
  return { roots, out };
}

function main() {
  const { roots, out } = parseArgs(process.argv.slice(2));
  if (!roots.length) {
    console.error('Usage: node src/ingest.mjs <folder> [<folder> ...] [--out file]');
    process.exit(1);
  }

  const chunks = [];
  let fileCount = 0;
  const startedAt = Date.now();

  for (const root of roots) {
    if (!fs.existsSync(root)) {
      console.error(`! skip (not found): ${root}`);
      continue;
    }
    const files = walk(root);
    for (const file of files) {
      const text = readDoc(file);
      if (!text || !text.trim()) continue;
      fileCount++;
      const rel = path.relative(root, file) || path.basename(file);
      const project = path.basename(root); // the actual project, e.g. favorly / open-home
      const parts = chunkText(text);
      parts.forEach((t, idx) => {
        chunks.push({
          id: `${chunks.length}`,
          file,
          source: rel,
          project,
          chunk: idx,
          text: t,
        });
      });
    }
  }

  fs.mkdirSync(path.dirname(out), { recursive: true });
  const index = {
    version: 1,
    createdAt: new Date().toISOString(),
    roots,
    stats: { files: fileCount, chunks: chunks.length },
    chunks,
  };
  fs.writeFileSync(out, JSON.stringify(index));

  const ms = Date.now() - startedAt;
  console.log(
    `✓ indexed ${fileCount} files → ${chunks.length} chunks ` +
    `across ${roots.length} root(s) in ${ms}ms\n  → ${out}`,
  );
}

main();
