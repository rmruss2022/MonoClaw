#!/usr/bin/env node
// Station — local web server. The visible surface over the Digital Brain.
// Serves a single-page UI and a tiny API (projects / search / ask) over the
// same zero-dependency brain. Pure Node, no deps.
//
// Usage: node src/server.mjs [--port 4576] [--index data/brain.json]
// Then open http://localhost:4576

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { loadIndex, retrieveBlended, splitSubjects } from './search.mjs';
import { PERSONAS, buildPrompt } from './ask.mjs';
import { listPersonas, loadPersona, gatherProjectContext, buildReviewPrompt, extractJSON } from './persona.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_INDEX = path.join(__dirname, '..', 'data', 'brain.json');

function parseArgs(argv) {
  let port = 4576, index = DEFAULT_INDEX;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--port') { port = parseInt(argv[++i], 10) || port; continue; }
    if (argv[i] === '--index') { index = argv[++i]; continue; }
  }
  return { port, index };
}

const { port, index: INDEX_FILE } = parseArgs(process.argv.slice(2));

// Load the index once at boot; keep it hot in memory.
let INDEX;
try {
  INDEX = loadIndex(INDEX_FILE);
} catch (e) {
  console.error(`\n✗ ${e.message}\n`);
  process.exit(1);
}

function projectSummary() {
  const counts = {};
  for (const c of INDEX.chunks) counts[c.project] = (counts[c.project] || 0) + 1;
  const projects = Object.entries(counts)
    .map(([name, chunks]) => ({ name, chunks }))
    .sort((a, b) => b.chunks - a.chunks);
  return { projects, stats: INDEX.stats, roots: INDEX.roots, createdAt: INDEX.createdAt };
}

// Async Claude CLI call (don't block the event loop like spawnSync would).
function askClaude(prompt) {
  return new Promise((resolve) => {
    let out = '', err = '';
    let child;
    try {
      child = spawn('claude', ['-p', prompt], { stdio: ['ignore', 'pipe', 'pipe'] });
    } catch (e) {
      return resolve({ ok: false, err: String(e) });
    }
    child.on('error', (e) =>
      resolve({ ok: false, err: e.code === 'ENOENT'
        ? 'Claude CLI not found on PATH. Install it and run `claude login`.'
        : String(e) }));
    child.stdout.on('data', (d) => { out += d; });
    child.stderr.on('data', (d) => { err += d; });
    child.on('close', (code) =>
      code === 0
        ? resolve({ ok: true, out: out.trim() })
        : resolve({ ok: false, err: err.trim() || `claude exited ${code}` }));
  });
}

const json = (res, code, body) => {
  res.writeHead(code, { 'content-type': 'application/json' });
  res.end(JSON.stringify(body));
};

function readBody(req) {
  return new Promise((resolve) => {
    let b = '';
    req.on('data', (d) => { b += d; if (b.length > 1e6) req.destroy(); });
    req.on('end', () => { try { resolve(JSON.parse(b || '{}')); } catch { resolve({}); } });
  });
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://localhost:${port}`);

  try {
    if (req.method === 'GET' && url.pathname === '/') {
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
      return res.end(PAGE);
    }

    if (req.method === 'GET' && url.pathname === '/api/projects') {
      return json(res, 200, projectSummary());
    }

    if (req.method === 'GET' && url.pathname === '/api/search') {
      const q = (url.searchParams.get('q') || '').trim();
      const k = parseInt(url.searchParams.get('k'), 10) || 8;
      if (!q) return json(res, 400, { error: 'missing q' });
      const hits = retrieveBlended(q, { index: INDEX, k });
      return json(res, 200, {
        subjects: splitSubjects(q),
        hits: hits.map((h) => ({
          score: +h.score.toFixed(2),
          source: h.source,
          project: h.project,
          chunk: h.chunk,
          preview: h.text.replace(/\s+/g, ' ').slice(0, 280),
        })),
      });
    }

    if (req.method === 'POST' && url.pathname === '/api/ask') {
      const { query, persona = 'default', k = 8 } = await readBody(req);
      if (!query || !query.trim()) return json(res, 400, { error: 'missing query' });
      const hits = retrieveBlended(query.trim(), { index: INDEX, k });
      const sources = hits.map((h) => ({ source: h.source, project: h.project, score: +h.score.toFixed(2) }));
      if (!hits.length) return json(res, 200, { answer: null, sources, error: 'Nothing in your brain matched that.' });
      const personaText = PERSONAS[persona] || PERSONAS.default;
      const r = await askClaude(buildPrompt(query.trim(), hits, personaText));
      return json(res, 200, r.ok
        ? { answer: r.out, sources, subjects: splitSubjects(query.trim()) }
        : { answer: null, sources, error: r.err });
    }

    if (req.method === 'GET' && url.pathname === '/api/personas') {
      return json(res, 200, { personas: listPersonas() });
    }

    // Persona Engine: a full expert review of a project, structured + grounded + cited.
    if (req.method === 'POST' && url.pathname === '/api/review') {
      const { project, persona = 'pm' } = await readBody(req);
      if (!project) return json(res, 400, { error: 'missing project' });
      let personaObj, chunks;
      try {
        personaObj = loadPersona(persona);
        chunks = gatherProjectContext(INDEX, project);
      } catch (e) {
        return json(res, 400, { error: String(e.message || e) });
      }
      const sources = chunks.map((c, i) => ({ n: i + 1, source: c.source, project: c.project }));
      const r = await askClaude(buildReviewPrompt(personaObj, project, chunks));
      if (!r.ok) return json(res, 200, { ok: false, error: r.err, persona: personaObj.role, sources });
      const findings = extractJSON(r.out);
      if (!findings) return json(res, 200, { ok: false, error: 'Could not parse structured findings.', persona: personaObj.role, sources });
      return json(res, 200, { ok: true, persona: personaObj.role, emoji: personaObj.emoji, project, findings, sources });
    }

    res.writeHead(404, { 'content-type': 'text/plain' });
    res.end('not found');
  } catch (e) {
    json(res, 500, { error: String(e && e.message || e) });
  }
});

server.listen(port, () => {
  const s = projectSummary();
  console.log(`\n🚂 Station is on the board → http://localhost:${port}`);
  console.log(`   brain: ${s.stats.chunks} chunks across ${s.projects.length} projects (${s.projects.map((p) => p.name).join(', ')})`);
  console.log(`   index: ${INDEX_FILE}\n`);
});

// ─── UI (single self-contained page, on-brand) ──────────────────────────────
const PAGE = `<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Station</title>
<style>
  :root{
    --rail:#0E6E52; --rail-d:#0A5440; --amber:#F2A516; --ink:#121619;
    --fog:#F4F6F5; --steel:#8A979E; --card:#ffffff; --line:#E3E8E6;
  }
  *{box-sizing:border-box}
  body{margin:0;font:15px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
    color:var(--ink);background:var(--fog);display:flex;min-height:100vh}
  a{color:var(--rail)}
  /* sidebar */
  aside{width:250px;background:var(--ink);color:var(--fog);padding:22px 18px;flex-shrink:0;
    display:flex;flex-direction:column;gap:18px}
  .brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:20px;letter-spacing:.3px}
  .brand .dot{width:30px;height:30px;border-radius:8px;background:var(--rail);
    display:grid;place-items:center;font-size:18px}
  .tag{color:var(--steel);font-size:12px;margin-top:-10px}
  .seclabel{color:var(--steel);text-transform:uppercase;font-size:11px;letter-spacing:.8px;margin-bottom:6px}
  .proj{display:flex;justify-content:space-between;padding:6px 8px;border-radius:7px;font-size:13px;cursor:default}
  .proj:hover{background:#1e252a}
  .proj b{color:var(--amber);font-weight:600}
  .proj .n{color:var(--steel)}
  /* main */
  main{flex:1;padding:28px 34px;max-width:900px;width:100%}
  h1{font-size:15px;color:var(--steel);font-weight:600;margin:0 0 16px;text-transform:uppercase;letter-spacing:.6px}
  .bar{display:flex;gap:10px;margin-bottom:14px}
  input[type=text]{flex:1;padding:13px 15px;border:1px solid var(--line);border-radius:10px;font-size:15px;background:var(--card)}
  input[type=text]:focus{outline:none;border-color:var(--rail);box-shadow:0 0 0 3px rgba(14,110,82,.12)}
  select,button{font:inherit;border-radius:10px;border:1px solid var(--line);background:var(--card);padding:0 14px;cursor:pointer}
  button.go{background:var(--rail);color:#fff;border-color:var(--rail);font-weight:600;padding:0 20px}
  button.go:hover{background:var(--rail-d)}
  .modes{display:flex;gap:6px;margin-bottom:18px;flex-wrap:wrap}
  .mode{font-size:13px;padding:5px 12px;border-radius:20px;border:1px solid var(--line);background:var(--card);cursor:pointer;color:var(--steel)}
  .mode.on{background:var(--rail);color:#fff;border-color:var(--rail)}
  .subjects{font-size:12px;color:var(--rail);margin-bottom:10px}
  .ans{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--amber);
    border-radius:12px;padding:20px 22px;margin-bottom:16px;white-space:pre-wrap}
  .hit{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 15px;margin-bottom:10px}
  .hit .meta{display:flex;justify-content:space-between;font-size:12px;margin-bottom:5px}
  .hit .src{font-weight:600}
  .hit .proj{color:#fff;background:var(--rail);border-radius:5px;padding:1px 7px;font-size:11px}
  .hit .score{color:var(--steel)}
  .hit .prev{color:#444;font-size:13px}
  .muted{color:var(--steel)}
  .spin{display:inline-block;animation:p 1s linear infinite}@keyframes p{to{transform:rotate(360deg)}}
  .err{color:#b4442f;background:#fdecea;border:1px solid #f5c6ba;border-radius:10px;padding:12px 15px;margin-bottom:14px}
  .ritem{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:9px 12px;margin-bottom:7px;font-size:14px}
  .score-row{display:flex;align-items:baseline;gap:10px;padding:5px 2px;border-bottom:1px solid var(--line)}
  .score-row .sk{width:150px;color:var(--ink);font-weight:600;text-transform:capitalize}
  .score-row .sv{color:var(--rail);width:40px}
  .score-row .sw{color:var(--steel);font-size:13px;flex:1}
</style></head><body>
<aside>
  <div>
    <div class="brand"><span class="dot">🚂</span> Station</div>
    <div class="tag">Every project, on the board.</div>
  </div>
  <div>
    <div class="seclabel">Your brain</div>
    <div id="stats" class="muted" style="font-size:12px">loading…</div>
  </div>
  <div style="flex:1">
    <div class="seclabel">Projects</div>
    <div id="projects"></div>
  </div>
  <div class="muted" style="font-size:11px">grounded · cited · your Claude</div>
</aside>
<main>
  <h1>Ask your work</h1>
  <div class="bar">
    <input id="q" type="text" placeholder="e.g. what's weak about favorly's onboarding vs openhome?" autofocus>
    <button class="go" id="go">Ask</button>
  </div>
  <div class="modes" id="modes">
    <span class="mode on" data-p="default">Answer</span>
    <span class="mode" data-p="pm">PM critique</span>
    <span class="mode" data-p="engineer">Engineer</span>
    <span class="mode" data-p="reviewer">First-time user</span>
    <span class="mode" data-p="__search">Search only</span>
  </div>
  <div id="out"></div>

  <h1 style="margin-top:38px">🚉 Board review — an expert walks your project</h1>
  <div class="bar">
    <select id="rproj" style="flex:1"></select>
    <select id="rpersona" style="flex:1"></select>
    <button class="go" id="rgo">Run review</button>
  </div>
  <div id="rout" class="muted" style="font-size:13px">Pick a project and an expert; they'll review it grounded in your own docs.</div>
</main>
<script>
let persona='default';
const $=s=>document.querySelector(s), out=$('#out');
document.querySelectorAll('.mode').forEach(m=>m.onclick=()=>{
  document.querySelectorAll('.mode').forEach(x=>x.classList.remove('on'));
  m.classList.add('on'); persona=m.dataset.p;
});
async function loadProjects(){
  const d=await (await fetch('/api/projects')).json();
  projectList=d.projects||[];
  $('#stats').innerHTML=d.stats.chunks+' chunks · '+d.stats.files+' files';
  $('#projects').innerHTML=d.projects.map(p=>
    '<div class="proj"><b>'+p.name+'</b><span class="n">'+p.chunks+'</span></div>').join('');
}
function hitHTML(h){return '<div class="hit"><div class="meta"><span class="src">'+h.source+
  '</span><span><span class="proj">'+h.project+'</span> <span class="score">'+h.score+'</span></span></div>'+
  '<div class="prev">'+h.preview.replace(/</g,'&lt;')+'…</div></div>';}
function subjHTML(s){return s&&s.length>=2?'<div class="subjects">⚖ blended across: '+s.join(' · ')+'</div>':'';}
async function run(){
  const q=$('#q').value.trim(); if(!q)return;
  out.innerHTML='<div class="muted"><span class="spin">🚂</span> on the rails…</div>';
  try{
    if(persona==='__search'){
      const d=await (await fetch('/api/search?q='+encodeURIComponent(q))).json();
      if(d.error){out.innerHTML='<div class="err">'+d.error+'</div>';return;}
      out.innerHTML=subjHTML(d.subjects)+d.hits.map(hitHTML).join('');
    }else{
      const d=await (await fetch('/api/ask',{method:'POST',headers:{'content-type':'application/json'},
        body:JSON.stringify({query:q,persona})})).json();
      let html=subjHTML(d.subjects);
      if(d.answer)html+='<div class="ans">'+d.answer.replace(/</g,'&lt;')+'</div>';
      if(d.error)html+='<div class="err">'+d.error+'</div>';
      if(d.sources&&d.sources.length)html+='<div class="seclabel" style="color:var(--steel);margin:4px 0 8px">grounded in</div>'+
        d.sources.map(s=>'<div class="hit"><div class="meta"><span class="src">'+s.source+
        '</span><span class="proj">'+s.project+'</span></div></div>').join('');
      out.innerHTML=html;
    }
  }catch(e){out.innerHTML='<div class="err">'+e+'</div>';}
}
$('#go').onclick=run; $('#q').addEventListener('keydown',e=>{if(e.key==='Enter')run();});

// ── Board review (Persona Engine) ──
let projectList=[];
async function loadPersonas(){
  const d=await (await fetch('/api/personas')).json();
  $('#rpersona').innerHTML=(d.personas||[]).map(p=>
    '<option value="'+p.id+'">'+p.emoji+' '+p.role+'</option>').join('');
}
function fillReviewProjects(){
  $('#rproj').innerHTML=projectList.map(p=>'<option value="'+p.name+'">'+p.name+'</option>').join('');
}
function esc(s){return String(s==null?'':s).replace(/</g,'&lt;');}
function arrHTML(title,arr){
  if(!arr||!arr.length)return '';
  return '<div class="seclabel" style="margin:14px 0 6px">'+title+'</div>'+
    (Array.isArray(arr)?arr:[arr]).map(x=>'<div class="ritem">• '+esc(x)+'</div>').join('');
}
function scoresHTML(sc){
  if(!sc||typeof sc!=='object')return '';
  const rows=Object.entries(sc).map(([k,v])=>{
    const s=(v&&typeof v==='object')?v.score:v, why=(v&&typeof v==='object')?v.why:'';
    return '<div class="score-row"><span class="sk">'+esc(k)+'</span>'+
      '<b class="sv">'+esc(s)+'/5</b><span class="sw">'+esc(why)+'</span></div>';
  }).join('');
  return '<div class="seclabel" style="margin:14px 0 6px">SCORES</div>'+rows;
}
async function runReview(){
  const project=$('#rproj').value, persona=$('#rpersona').value;
  if(!project)return;
  $('#rout').innerHTML='<div class="muted"><span class="spin">🚉</span> '+persona+' is walking '+project+'…</div>';
  try{
    const d=await (await fetch('/api/review',{method:'POST',headers:{'content-type':'application/json'},
      body:JSON.stringify({project,persona})})).json();
    if(!d.ok){$('#rout').innerHTML='<div class="err">'+esc(d.error||'review failed')+'</div>';return;}
    const f=d.findings;
    let h='<div class="ans"><b>'+(d.emoji||'')+' '+esc(d.persona)+'</b> · '+esc(d.project)+
      (f.verdict?'<div style="margin-top:8px">'+esc(f.verdict)+'</div>':'')+'</div>';
    h+=arrHTML('STRENGTHS',f.strengths);
    h+=arrHTML('WEAKNESSES',f.weaknesses);
    if(f.highest_leverage_change)h+='<div class="seclabel" style="margin:14px 0 6px">HIGHEST-LEVERAGE CHANGE</div>'+
      '<div class="ritem" style="border-left:3px solid var(--amber);padding-left:10px">→ '+esc(f.highest_leverage_change)+'</div>';
    h+=arrHTML('NEW IDEAS',f.new_ideas);
    h+=scoresHTML(f.scores);
    if(d.sources&&d.sources.length)h+='<div class="muted" style="font-size:12px;margin-top:14px">grounded in '+
      d.sources.length+' sources: '+esc(d.sources.map(s=>s.source).join(', '))+'</div>';
    $('#rout').innerHTML=h;
  }catch(e){$('#rout').innerHTML='<div class="err">'+esc(e)+'</div>';}
}
$('#rgo').onclick=runReview;

(async()=>{ await loadProjects(); await loadPersonas(); fillReviewProjects(); })();
</script>
</body></html>`;
