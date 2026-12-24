# Station — Deliverables & Acceptance Criteria

Honest status. ✅ = built **and verified**, 🟡 = partial, ⬜ = planned.
"Verified" means I ran it against real data and checked the output, not that it compiles.

---

## The thesis (your words, made concrete)
Real intelligence about your work comes from **mirroring how real experts actually
review things** — their workflow, their lens, what they like/dislike from lived
experience — then running that against *your real artifacts*. Station encodes each
expert as a **rubric** (workflow + evaluation dimensions + what good/bad looks like),
grounds it in the **Digital Brain**, and reasons with **your Claude**. The long-term moat
is seeding those rubrics from genuinely recorded experts across many fields.

---

## SHORT-TERM (this build) — fully working, not scaffolding

### D1 — Digital Brain ✅
- **AC1** Ingest a folder tree → text index, excluding noise (node_modules, lockfiles,
  minified, maps). **✅ verified:** 294 files → 2,230 clean chunks in ~70ms.
- **AC2** Retrieval returns relevant, cited chunks. **✅ verified:** top hits are the
  correct spec/brand docs with BM25 scores + source paths.
- **AC3** "X vs Y" queries represent both sides. **✅ verified:** `retrieveBlended`
  reserves per-subject slots.
- **AC4** Never invents when context is thin. **✅ verified:** ask-loop said what was
  missing and cited only what it had.

### D2 — Grounded Q&A over your work ✅
- **AC1** CLI `ask` returns a cited answer via your Claude CLI. **✅ verified.**
- **AC2** Graceful fallback (shows sources) if the CLI is unavailable. **✅ built.**

### D3 — Persona Engine (the differentiator) ✅
- **AC1** Experts defined as editable rubric files (PM, Engineer, Designer) + a
  domain-expert template for any field. **✅ built** (`station/personas/*.json`).
- **AC2** `review <project> --persona X` produces STRUCTURED, grounded, cited findings:
  verdict, strengths, weaknesses, highest-leverage change, new ideas, per-dimension
  scores. **✅ verified:** PM review of Favorly caught identity drift, dual codebases,
  cold-start gap, and gave a YC-grade launch recommendation — every claim cited `[n]`.
- **AC3** Multiple experts give distinct, role-true reviews. **✅ verified:** Engineer
  review surfaced "two systems, docs describe one," data-safety and change-cost risks —
  different lens, same project.

### D4 — Visible web workspace ✅
- **AC1** Local web app (Windows + Mac via browser) over the brain. **✅ verified:**
  boots on :4576.
- **AC2** Projects sidebar, search, grounded ask with persona modes. **✅ verified.**
- **AC3** "Board review" panel: pick project + expert → rendered structured review.
  **✅ verified:** `/api/personas` + `/api/review` live; UI renders verdict/scores/ideas.
- **AC4** On-brand (rail-green/amber, train). **✅ built.**

---

## NEAR-TERM (next build) — designed, not yet built
- 🟡 **Taste profile**: capture + retrieve the user's stated preferences/past calls so
  personas anchor to *your* taste (your "what resonates with me" point). AC: a review
  references at least one stored preference.
- ⬜ **Multimodal artifacts**: feed real screenshots/UI to the designer/first-time-user
  personas (your "I see this onboarding UI — do I like it?" point). AC: a review reacts
  to an actual image, not just text.
- ⬜ **Self-initiated loops**: cron walks a project on a schedule → flags what changed →
  posts one strong opinion. AC: an unsolicited, grounded note appears daily.
- ⬜ **Hybrid retrieval** (BM25 + embeddings) for fuzzy/semantic matches.
- ⬜ **PDF/docx/image (OCR) ingest** + incremental re-index (watch mode).

---

## LONG-TERM (the moat + the managed product)
- ⬜ **Expert corpus**: seed rubrics from *real* recorded experts across fields
  (cyclist, nurse, trader, growth lead…). The engine is ready; this is a data-collection
  effort — the actual moat. AC: ≥10 domain personas sourced from real expert input.
- ⬜ **Connectors**: Google Drive, Asana, Jira, Notion → same chunk schema, links back.
  Action items / deadlines / deliverables tracked across collaborators.
- ⬜ **Managed runtime**: an OpenClaw working for each user in the cloud; BYO
  machine/server option. Auth, multi-tenant workspaces, billing.
- ⬜ **RN desktop / macOS client** over the same APIs.

---

## How to run everything built so far
```bash
cd station/brain
node src/ingest.mjs /path/to/projectA /path/to/projectB   # build the brain
node src/ask.mjs "question" --persona pm                   # grounded cited answer
node src/persona.mjs <project> --persona engineer          # full expert review
npm run serve                                              # web app → :4576
```
