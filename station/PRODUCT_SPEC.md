# Station — Product Spec (v0)

## One-liner
Station is your workstation for everything you're building — a managed OpenClaw workspace
that indexes all your projects into a Digital Brain and runs persona agents that give you
real, grounded feedback like a teammate would.

## Who it's for
People running multiple projects with (or without) collaborators: founders, builders,
indie devs, small teams. Anyone who wants an AI that *actually knows their stuff* and can
reason about it — not a blank-slate chatbot they re-brief every time.

## The three pillars

### 1. Digital Brain (the moat)
A retrieval-first index of the user's world:
- **Identity** — who you are, what you do, how you work, your taste/preferences.
- **Projects** — code, specs, docs, roadmaps, audits.
- **Ideas & writing** — notes, product descriptions, branding, marketing.
- **Links back to source** — every answer cites the file/doc/URL it came from.
- **Connectors** — local filesystem now; Google Drive / Asana / Jira / Notion next.

Design principle: *ground everything, invent nothing.* If the brain doesn't know, it says
so and names what's missing (already demonstrated in `brain/`).

### 2. Persona Engine (the intelligence)
Agents that reason like specific roles and give opinionated, artifact-grounded critique:
- **PM** — positioning, activation, highest-leverage change.
- **Engineer** — architecture, risk, feasibility, trade-offs.
- **Reviewer / first-time user** — honest taste-driven reactions to real UI/screens.

What makes the feedback feel human (not AGI hand-waving):
1. **Real artifacts in** — feed it the actual screenshot/UI/doc (multimodal), not a summary.
2. **Explicit rubrics** — each persona carries a checklist of "what good looks like."
3. **Your taste, retrieved** — critique anchored to *your* stated preferences and past calls.
4. **Self-initiated loops** — cron-driven "walk the project, flag changes, offer one strong
   opinion," so it feels like it thinks on its own.

### 3. Clients (the surface)
- **Web first** — works on Windows + Mac immediately; fastest to ship.
- **RN desktop / macOS** — native workstation feel, deeper filesystem access, later.
- **Managed runtime** — each user gets an OpenClaw working for them in the cloud; power
  users can also point Station at their own machine/server.

## Connection model
Station does **not** reimplement machine access. It rides OpenClaw:
- Filesystem → OpenClaw node/file tools.
- "Your Claude CLI, authenticated on your computer" → OpenClaw already runs it; Station's
  `brain/ask.mjs` shells out to the user's `claude` CLI as the reasoning engine.
- Agents / scheduling → OpenClaw agents + cron.

## Non-goals (v0)
- Not a kanban/ticketing replacement (we *link into* Asana/Jira, not rebuild them).
- Not a general chatbot — value is being grounded in *your* world.
- No multi-tenant billing/managed-cloud infra yet (single-user, local-first first).

## Success signal for the MVP
A user points Station at their projects folder and, within minutes, can ask "what's weak
about my onboarding?" or "how should I position X vs Y?" and get a specific, cited,
teammate-quality answer about *their own work*.
