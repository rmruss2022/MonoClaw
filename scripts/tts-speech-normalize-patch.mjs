#!/usr/bin/env node
// tts-speech-normalize-patch.mjs
// Makes OpenClaw's TTS read text aloud naturally by expanding symbols/units to words.
//
// OpenClaw already strips markdown (* # ` - bullets) before speaking via
// stripMarkdown(...,{mode:'speech'}) -> cleanSpeechText. What it does NOT do is
// turn symbols into spoken words, so edge-tts reads "50%", "25°C", "A & B", "x -> y"
// literally/weirdly. This patch injects an expandSpeechSymbols() pass into the single
// chokepoint function normalizeSpeechText() so EVERY spoken path benefits.
//
// IDEMPOTENT + UPDATE-SAFE: safe to re-run; detects an already-patched file and skips.
// OpenClaw updates overwrite dist/, so re-run this after `openclaw` updates
// (or wire it into a post-update hook). Nothing is deleted; a .bak is kept per patch.
//
// Usage:
//   node /root/MonoClaw/scripts/tts-speech-normalize-patch.mjs            # apply
//   node /root/MonoClaw/scripts/tts-speech-normalize-patch.mjs --revert   # restore .bak
//   node /root/MonoClaw/scripts/tts-speech-normalize-patch.mjs --check    # status only

import { readFileSync, writeFileSync, existsSync, copyFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

const DIST = '/usr/lib/node_modules/openclaw/dist';
const MARK = '/*__ORA_TTS_SPEECH_NORMALIZE__*/';

// The injected normalizer, kept as a single-line IIFE-defined function so it slots
// cleanly into the minified dist. Ordered + guarded to avoid mangling
// versions (4.3), contractions (it's), times (9:30), ranges (9-5), emails (a@b.com).
const INJECT = MARK + 'function __oraExpandSpeech(s){if(!s)return s;' +
  'return s' +
  // units first (number-adjacent), before bare-symbol rules
  '.replace(/(\\d)\\s?°\\s?C\\b/g,"$1 degrees Celsius")' +
  '.replace(/(\\d)\\s?°\\s?F\\b/g,"$1 degrees Fahrenheit")' +
  '.replace(/°\\s?C\\b/g," degrees Celsius")' +
  '.replace(/°\\s?F\\b/g," degrees Fahrenheit")' +
  '.replace(/°/g," degrees ")' +
  '.replace(/(\\d)\\s?%/g,"$1 percent")' +
  '.replace(/%/g," percent ")' +
  // arrows / "to"
  '.replace(/\\s?(?:->|=>|→|⇒|➔|➜)\\s?/g," to ")' +
  // currency when adjacent to a number
  '.replace(/\\$(\\d[\\d,]*(?:\\.\\d+)?)/g,"$1 dollars ").replace(/€(\\d[\\d,]*(?:\\.\\d+)?)/g,"$1 euros ").replace(/£(\\d[\\d,]*(?:\\.\\d+)?)/g,"$1 pounds ")' +
  // ampersand -> and (avoid &amp; entities, which markdown-strip already resolves)
  '.replace(/\\s?&\\s?/g," and ")' +
  // @ -> at, but NOT inside an email (letters/digits on both sides)
  '.replace(/([^\\w])@([^\\w])/g,"$1 at $2")' +
  '.replace(/^@/," at ")' +
  // ~ about ; + plus ; = equals  (number/space adjacency guards)
  '.replace(/~\\s?(?=\\d)/g,"about ").replace(/~/g," about ").replace(/\\b(about)\\s+about\\b/gi,"$1")' +
  '.replace(/\\s\\+\\s/g," plus ").replace(/(\\d)\\s?\\+\\s?(\\d)/g,"$1 plus $2")' +
  '.replace(/\\s=\\s/g," equals ")' +
  // math multiply (spaced * or ×) -> times; do not touch other asterisks (markdown already gone)
  '.replace(/(\\d)\\s?[×x]\\s?(\\d)/g,"$1 times $2")' +
  '.replace(/\\s×\\s/g," times ")' +
  // numeric range a-b or a–b -> "a to b" (only clear numeric ranges)
  '.replace(/(\\d)\\s?[–—-]\\s?(\\d)/g,"$1 to $2")' +
  // degrees symbol leftovers / collapse whitespace introduced above
  '.replace(/[ \\t]{2,}/g," ").trim();}';

function findTarget() {
  const files = readdirSync(DIST).filter(f => /^tts-.*\.mjs$/.test(f));
  for (const f of files) {
    const p = join(DIST, f);
    const src = readFileSync(p, 'utf8');
    if (src.includes('function normalizeSpeechText(e){')) return { p, src, f };
  }
  return null;
}

const mode = process.argv.includes('--revert') ? 'revert'
  : process.argv.includes('--check') ? 'check' : 'apply';

const t = findTarget();
if (!t) { console.error('FAIL: could not locate normalizeSpeechText in dist/tts-*.mjs'); process.exit(2); }
const { p, src, f } = t;
const patched = src.includes(MARK);

if (mode === 'check') {
  console.log(`target: ${f}`);
  console.log(`patched: ${patched ? 'YES' : 'no'}`);
  process.exit(0);
}

if (mode === 'revert') {
  const bak = p + '.ora-bak';
  if (existsSync(bak)) { copyFileSync(bak, p); console.log(`reverted ${f} from ${bak}`); process.exit(0); }
  console.error('FAIL: no .ora-bak to revert'); process.exit(2);
}

// apply
if (patched) { console.log(`already patched: ${f} (no-op)`); process.exit(0); }

const orig = 'function normalizeSpeechText(e){const t=e.trim();if(!t)return``;return stripMarkdown(t,{linkStyle:`label`,mode:`speech`}).trim()}';
if (!src.includes(orig)) {
  console.error('FAIL: normalizeSpeechText body differs from expected; refusing to patch blindly.');
  console.error('The function exists but its exact text changed (OpenClaw update?). Re-run the investigation.');
  process.exit(3);
}

const replacement = INJECT +
  'function normalizeSpeechText(e){const t=e.trim();if(!t)return``;return __oraExpandSpeech(stripMarkdown(t,{linkStyle:`label`,mode:`speech`}).trim())}';

const bak = p + '.ora-bak';
copyFileSync(p, bak);
writeFileSync(p, src.replace(orig, replacement), 'utf8');
console.log(`patched ${f}`);
console.log(`backup  ${bak}`);
