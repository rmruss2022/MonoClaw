import http from "node:http";
import { q, migrate } from "./db.js";
import {
  hashPassword,
  verifyPassword,
  createSession,
  userForToken,
  destroySession,
  parseCookies,
  sessionCookie,
  clearCookie,
  newToken,
} from "./auth.js";
import { layout, esc, landing, authPage, sharePage, groupBlocks } from "./views.js";

const PORT = process.env.PORT || 3000;
const BUCKETS = ["Waiting on them", "Owe them", "Next time we talk"];

/* ------------------------------------------------------------------ utils */

const send = (res, status, body, headers = {}) => {
  res.writeHead(status, {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    ...headers,
  });
  res.end(body);
};
const redirect = (res, to, headers = {}) =>
  send(res, 303, "", { Location: to, ...headers });

async function readForm(req) {
  const chunks = [];
  let size = 0;
  for await (const c of req) {
    size += c.length;
    if (size > 64 * 1024) throw new Error("body too large");
    chunks.push(c);
  }
  return Object.fromEntries(new URLSearchParams(Buffer.concat(chunks).toString("utf8")));
}

/** Group open todos. by = "project" | "person". */
function group(todos, by) {
  const map = new Map();
  for (const t of todos) {
    const keys =
      by === "person"
        ? (t.people && t.people.length ? t.people : ["unassigned"])
        : [t.project_name || "untagged"];
    for (const k of keys) {
      if (!map.has(k)) map.set(k, []);
      map.get(k).push(t);
    }
  }
  return [...map.entries()]
    .map(([key, items]) => ({ key, items }))
    .sort((a, b) => b.items.length - a.items.length || a.key.localeCompare(b.key));
}

/* Todos this user may see: their own, PLUS any on a project they have been
   added to. The membership arm is why the app exists - the people Matthew
   works with log in and see the project they are on, rather than being sent
   off to "start their own Dash".

   Written as t.user_id = $1 OR t.project_id IN (grants) rather than by
   resolving a list of ids first: one round trip, and a grant added mid-session
   takes effect on the next page load instead of whenever a cache expires.

   DONE todos stay excluded for everyone, and the $2 project filter still
   applies on top, so a share link cannot be widened by a membership. */
const openTodos = (userId, projectIds = null) =>
  q(
    `SELECT t.*, p.name AS project_name, (t.user_id <> $1) AS shared_in
       FROM todos t LEFT JOIN projects p ON p.id = t.project_id
      WHERE t.done = false
        AND ( t.user_id = $1
              OR t.project_id IN (SELECT project_id FROM project_members WHERE user_id = $1) )
        AND ($2::bigint[] IS NULL OR cardinality($2::bigint[]) = 0
             OR t.project_id = ANY($2::bigint[]))
      ORDER BY t.created_at DESC`,
    [userId, projectIds],
  ).then((r) => r.rows);

/* Projects this user may see: owned, plus granted. Kept as one query so the
   /app project picker and the todo list can never disagree about what exists. */
const visibleProjects = (userId) =>
  q(
    `SELECT p.*, (p.user_id <> $1) AS shared_in
       FROM projects p
      WHERE p.user_id = $1
         OR p.id IN (SELECT project_id FROM project_members WHERE user_id = $1)
      ORDER BY p.name`,
    [userId],
  ).then((r) => r.rows);

/* ------------------------------------------------------------------ pages */

async function appPage(user, url) {
  const by = url.searchParams.get("by") === "person" ? "person" : "project";
  const [todos, projects, people] = await Promise.all([
    openTodos(user.id),
    visibleProjects(user.id),
    // People stay owner-scoped on purpose: a collaborator should see the work
    // on their project, not the whole roster of everyone Matthew deals with.
    q("SELECT * FROM people WHERE user_id=$1 ORDER BY name", [user.id]).then((r) => r.rows),
  ]);
  const opt = (v, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(v)}</option>`;
  const tab = (key, label) =>
    `<a class="btn ${by === key ? "" : "ghost"}" href="/app?by=${key}">${label}</a>`;

  return layout({
    title: "Dash — your todos",
    user,
    body: `<div class="card">
  <div class="eyebrow">Shared &middot; coordination</div>
  <h1>${esc(user.name || user.email)}'s todos</h1>
  <div class="row" style="margin:0 0 14px">${tab("project", "By project")}${tab("person", "By person")}</div>
  ${groupBlocks(group(todos, by), true)}
</div>

<div class="card">
  <h2>Add an item</h2>
  <form method="post" action="/todo/add">
    <label>What needs to happen?</label>
    <input name="text" required maxlength="300" placeholder="Sign off the nine-size run">
    <div class="row">
      <div><label>Project</label><select name="project_id">
        <option value="">(untagged)</option>
        ${projects.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}
      </select></div>
      <div><label>People</label><input name="people" placeholder="dana, sam" list="peoplelist">
        <datalist id="peoplelist">${people.map((p) => `<option value="${esc(p.name)}">`).join("")}</datalist>
      </div>
      <div><label>Bucket</label><select name="bucket">${BUCKETS.map((b) => opt(b, false)).join("")}</select></div>
    </div>
    <div style="margin-top:14px"><button class="btn" type="submit">Add item</button></div>
  </form>
</div>

<div class="card">
  <h2>Projects &amp; people</h2>
  <div class="row">
    <div>
      <form method="post" action="/project/add" class="row" style="gap:8px">
        <input name="name" placeholder="New project" required maxlength="40">
        <button class="btn ghost" type="submit" style="flex:0 0 auto">Add</button>
      </form>
      <div class="chips">${projects.map((p) => `<span class="chip">${esc(p.name)}</span>`).join("") || `<span class="muted">No projects yet</span>`}</div>
    </div>
    <div>
      <form method="post" action="/person/add" class="row" style="gap:8px">
        <input name="name" placeholder="New person" required maxlength="40">
        <button class="btn ghost" type="submit" style="flex:0 0 auto">Add</button>
      </form>
      <div class="chips">${people.map((p) => `<span class="chip">@${esc(p.name)}</span>`).join("") || `<span class="muted">No people yet</span>`}</div>
    </div>
  </div>
</div>`,
  });
}

async function sharesPage(user, origin, notice) {
  const [shares, projects] = await Promise.all([
    q("SELECT * FROM shares WHERE user_id=$1 AND revoked=false ORDER BY created_at DESC", [
      user.id,
    ]).then((r) => r.rows),
    q("SELECT * FROM projects WHERE user_id=$1 ORDER BY name", [user.id]).then((r) => r.rows),
  ]);
  const byId = new Map(projects.map((p) => [String(p.id), p.name]));

  const list = shares.length
    ? shares
        .map((s) => {
          const scope = s.project_ids?.length
            ? s.project_ids.map((id) => byId.get(String(id)) || "?").join(", ")
            : "all projects";
          const url = `${origin}/s/${s.token}`;
          const seen = s.view_count
            ? `opened ${s.view_count}&times;`
            : `<span class="muted">not opened yet</span>`;
          return `<div class="group">
            <h3><span>${esc(s.recipient || s.title || "Shared link")}</span><span class="count">${seen}</span></h3>
            <div class="sharebox">${esc(url)}</div>
            <div class="muted" style="margin-top:7px">Shows: ${esc(scope)}</div>
            <form method="post" action="/share/${esc(s.token)}/revoke" style="margin-top:8px">
              <button class="btn ghost" type="submit">Revoke</button></form>
          </div>`;
        })
        .join("")
    : `<p class="muted">No active share links.</p>`;

  return layout({
    title: "Dash — sharing",
    user,
    body: `<div class="card">
  <div class="eyebrow">Sharing</div>
  <h1>Share a page with one person</h1>
  ${notice ? `<div class="ok">${esc(notice)}</div>` : ""}
  <p class="lede">They see only the projects you pick, read-only, with no account needed.</p>
  <form method="post" action="/share/create">
    <label>Who is it for?</label>
    <input name="recipient" placeholder="Dana" maxlength="60">
    <label>Page title (optional)</label>
    <input name="title" placeholder="What I have for you" maxlength="80">
    <label>Projects to include &mdash; none selected means all</label>
    <select name="project_ids" multiple size="${Math.min(6, Math.max(3, projects.length))}">
      ${projects.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}
    </select>
    <div style="margin-top:14px"><button class="btn" type="submit">Create share link</button></div>
  </form>
</div>
<div class="card"><h2>Active links</h2>${list}</div>`,
  });
}

/* ----------------------------------------------------------------- routes */

async function handle(req, res) {
  const url = new URL(req.url, `http://${req.headers.host || "localhost"}`);
  const path = url.pathname.replace(/\/+$/, "") || "/";
  const method = req.method.toUpperCase();
  const proto = (req.headers["x-forwarded-proto"] || "https").split(",")[0];
  const origin = `${proto}://${req.headers.host}`;
  const cookies = parseCookies(req.headers.cookie);
  const user = await userForToken(cookies.dash_session);

  if (path === "/health") return send(res, 200, JSON.stringify({ ok: true }), {
    "Content-Type": "application/json",
  });

  // ---- machine API: this is what dash.bedrock.casa talks to, so that the
  // personal dashboard and this app share ONE source of truth instead of
  // drifting apart the way two hand-maintained stores always do.
  if (path.startsWith("/api/v1/")) return apiRoute(req, res, path, method);

  // ---- public share page (no auth, capability URL)
  if (method === "GET" && path.startsWith("/s/")) {
    const token = path.slice(3);
    const { rows } = await q(
      `SELECT s.*, u.name AS owner_name, u.email AS owner_email
         FROM shares s JOIN users u ON u.id = s.user_id
        WHERE s.token=$1 AND s.revoked=false`,
      [token],
    );
    const s = rows[0];
    if (!s) return send(res, 404, layout({ title: "Not found", body: `<div class="card">
      <h1>This link is no longer active</h1>
      <p class="lede">It may have been revoked by whoever shared it.</p>
      <a class="btn" href="/">Go to Dash</a></div>`, showNav: false }));
    await q(
      "UPDATE shares SET view_count = view_count + 1, last_seen_at = now() WHERE token=$1",
      [token],
    );
    const todos = await openTodos(s.user_id, s.project_ids || []);
    const owner = s.owner_name || s.owner_email.split("@")[0];
    return send(
      res,
      200,
      sharePage({
        owner,
        title: s.title,
        groups: group(todos, "project"),
        viewUrl: `${origin}/s/${token}`,
      }),
    );
  }

  // ---- auth
  if (path === "/signup" || path === "/login") {
    const mode = path.slice(1);
    if (method === "GET")
      return send(res, 200, user ? "" : authPage({ mode }), user ? { Location: "/app" } : {});
    const f = await readForm(req);
    const email = String(f.email || "").trim().toLowerCase();
    const password = String(f.password || "");
    if (mode === "signup") {
      if (password.length < 8)
        return send(res, 400, authPage({ mode, email, error: "Password must be at least 8 characters." }));
      const exists = await q("SELECT id, pw_hash FROM users WHERE email=$1", [email]);
      if (exists.rowCount) {
        // CLAIM: the row was pre-created so data could be imported into it, but
        // no password was ever set. Signing up with that email takes ownership,
        // which means no generated password ever has to be sent to anyone.
        if (exists.rows[0].pw_hash === "") {
          await q("UPDATE users SET pw_hash=$1, name=COALESCE(NULLIF($2,''), name) WHERE id=$3", [
            hashPassword(password),
            String(f.name || "").trim().slice(0, 60),
            exists.rows[0].id,
          ]);
          const s = await createSession(exists.rows[0].id);
          return redirect(res, "/app", { "Set-Cookie": sessionCookie(s.token, s.expires) });
        }
        return send(res, 400, authPage({ mode, email, error: "That email already has an account." }));
      }
      const { rows } = await q(
        "INSERT INTO users (email, name, pw_hash) VALUES ($1,$2,$3) RETURNING id",
        [email, String(f.name || "").trim().slice(0, 60), hashPassword(password)],
      );
      const { token, expires } = await createSession(rows[0].id);
      return redirect(res, "/app", { "Set-Cookie": sessionCookie(token, expires) });
    }
    const { rows } = await q("SELECT id, pw_hash FROM users WHERE email=$1", [email]);
    if (!rows[0] || !verifyPassword(password, rows[0].pw_hash))
      return send(res, 401, authPage({ mode, email, error: "Wrong email or password." }));
    const { token, expires } = await createSession(rows[0].id);
    return redirect(res, "/app", { "Set-Cookie": sessionCookie(token, expires) });
  }

  if (path === "/logout") {
    await destroySession(cookies.dash_session);
    return redirect(res, "/", { "Set-Cookie": clearCookie() });
  }

  if (path === "/") return user ? redirect(res, "/app") : send(res, 200, landing(user));

  // ---- everything below needs a session
  if (!user) return redirect(res, "/login");

  if (path === "/app" && method === "GET") return send(res, 200, await appPage(user, url));
  if (path === "/shares" && method === "GET")
    return send(res, 200, await sharesPage(user, origin, url.searchParams.get("created") ? "Share link created." : ""));

  if (method === "POST") {
    const f = await readForm(req);

    if (path === "/todo/add") {
      const people = String(f.people || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
        .slice(0, 5);
      await q(
        `INSERT INTO todos (user_id, project_id, text, bucket, people)
         VALUES ($1,$2,$3,$4,$5)`,
        [
          user.id,
          f.project_id ? Number(f.project_id) : null,
          String(f.text || "").slice(0, 300),
          BUCKETS.includes(f.bucket) ? f.bucket : BUCKETS[2],
          people,
        ],
      );
      // Anyone named on an item becomes a person, so the roster cannot drift
      // from reality the way a hand-maintained list does.
      for (const p of people)
        await q(
          "INSERT INTO people (user_id, name) VALUES ($1,$2) ON CONFLICT DO NOTHING",
          [user.id, p],
        );
      return redirect(res, "/app");
    }

    let m;
    if ((m = path.match(/^\/todo\/(\d+)\/toggle$/))) {
      await q(
        `UPDATE todos SET done = NOT done,
                done_at = CASE WHEN done THEN NULL ELSE now() END
          WHERE id=$1 AND user_id=$2`,
        [m[1], user.id],
      );
      return redirect(res, req.headers.referer || "/app");
    }
    if (path === "/project/add") {
      await q("INSERT INTO projects (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [
        user.id,
        String(f.name || "").trim().toLowerCase().slice(0, 40),
      ]);
      return redirect(res, "/app");
    }
    if (path === "/person/add") {
      await q("INSERT INTO people (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [
        user.id,
        String(f.name || "").trim().slice(0, 40),
      ]);
      return redirect(res, "/app");
    }
    if (path === "/share/create") {
      const ids = []
        .concat(f.project_ids || [])
        .flatMap((v) => String(v).split(","))
        .map(Number)
        .filter(Number.isFinite);
      const token = newToken(18);
      await q(
        "INSERT INTO shares (token,user_id,title,recipient,project_ids) VALUES ($1,$2,$3,$4,$5)",
        [token, user.id, String(f.title || "").slice(0, 80), String(f.recipient || "").slice(0, 60), ids],
      );
      return redirect(res, "/shares?created=1");
    }
    if ((m = path.match(/^\/share\/([A-Za-z0-9_-]+)\/revoke$/))) {
      await q("UPDATE shares SET revoked=true WHERE token=$1 AND user_id=$2", [m[1], user.id]);
      return redirect(res, "/shares");
    }
  }

  return send(res, 404, layout({ title: "Not found", user, body: `<div class="card">
    <h1>Not found</h1><a class="btn" href="/app">Back to Dash</a></div>` }));
}

/* --------------------------------------------------------------------- api */

const json = (res, status, obj) =>
  send(res, status, JSON.stringify(obj), { "Content-Type": "application/json; charset=utf-8" });

async function apiRoute(req, res, path, method) {
  const auth = String(req.headers.authorization || "");
  const token = auth.startsWith("Bearer ") ? auth.slice(7).trim() : "";
  if (!token) return json(res, 401, { error: "missing bearer token" });
  const { rows } = await q("SELECT id, email, name FROM users WHERE api_token=$1", [token]);
  const u = rows[0];
  if (!u) return json(res, 401, { error: "bad token" });

  // Returns the SAME shape portfolio/server.py's shared_state() already
  // produced, so the bedrock.casa UI needed no reshaping to switch over.
  if (path === "/api/v1/state" && method === "GET") {
    const [todos, projects, people] = await Promise.all([
      openTodos(u.id),
      q("SELECT name FROM projects WHERE user_id=$1 ORDER BY name", [u.id]).then((r) =>
        r.rows.map((x) => x.name),
      ),
      q("SELECT name FROM people WHERE user_id=$1 ORDER BY name", [u.id]).then((r) =>
        r.rows.map((x) => x.name),
      ),
    ]);
    const items = todos.map((t) => ({
      id: String(t.id),
      text: t.text,
      project: t.project_name || "untagged",
      people: t.people || [],
      bucket: t.bucket,
      done: t.done,
    }));
    const by = (keyFn) => {
      const m = {};
      for (const i of items) for (const k of keyFn(i)) (m[k] ||= []).push(i);
      return m;
    };
    const by_person = by((i) => (i.people.length ? i.people : ["unassigned"]));
    for (const p of people) by_person[p] ||= [];
    return json(res, 200, {
      items,
      projects,
      people_roster: people,
      buckets: BUCKETS,
      by_project: by((i) => [i.project]),
      by_person,
      open_count: items.length,
    });
  }

  if (path === "/api/v1/ideas" && method === "GET") {
    const { rows } = await q(
      `SELECT id, title, description, project, promoted_at,
              extract(epoch from created_at)::bigint  AS created,
              extract(epoch from updated_at)::bigint  AS updated
         FROM ideas WHERE user_id=$1 AND archived=false
        ORDER BY updated_at DESC`,
      [u.id],
    );
    return json(res, 200, {
      ideas: rows.map((r) => ({
        id: String(r.id),
        title: r.title,
        description: r.description,
        project: r.project,
        promoted: !!r.promoted_at,
        created: Number(r.created),
        updated: Number(r.updated),
      })),
    });
  }

  if (method !== "POST") return json(res, 405, { error: "method not allowed" });
  let body = {};
  try {
    const chunks = [];
    for await (const c of req) chunks.push(c);
    body = chunks.length ? JSON.parse(Buffer.concat(chunks).toString("utf8")) : {};
  } catch {
    return json(res, 400, { error: "bad json" });
  }

  if (path === "/api/v1/todo/add") {
    const people = (body.people || []).map((s) => String(s).trim()).filter(Boolean).slice(0, 5);
    const name = String(body.project || "").trim().toLowerCase();
    let pid = null;
    if (name) {
      await q("INSERT INTO projects (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [u.id, name]);
      const r = await q("SELECT id FROM projects WHERE user_id=$1 AND name=$2", [u.id, name]);
      pid = r.rows[0]?.id ?? null;
    }
    await q(
      "INSERT INTO todos (user_id,project_id,text,bucket,people) VALUES ($1,$2,$3,$4,$5)",
      [u.id, pid, String(body.text || "").slice(0, 300),
       BUCKETS.includes(body.bucket) ? body.bucket : BUCKETS[2], people],
    );
    for (const p of people)
      await q("INSERT INTO people (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [u.id, p]);
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/todo/toggle") {
    await q(
      `UPDATE todos SET done = NOT done, done_at = CASE WHEN done THEN NULL ELSE now() END
        WHERE id=$1 AND user_id=$2`,
      [Number(body.id), u.id],
    );
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/todo/delete") {
    await q("DELETE FROM todos WHERE id=$1 AND user_id=$2", [Number(body.id), u.id]);
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/project/add") {
    await q("INSERT INTO projects (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [
      u.id, String(body.name || "").trim().toLowerCase().slice(0, 40)]);
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/person/add") {
    await q("INSERT INTO people (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [
      u.id, String(body.name || "").trim().slice(0, 40)]);
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/project/delete") {
    // Todos keep existing with project_id NULL rather than vanishing with the
    // project -- losing work as a side effect of tidying a label is not a
    // trade anyone would knowingly make.
    await q("DELETE FROM projects WHERE user_id=$1 AND name=$2", [
      u.id, String(body.name || "").trim().toLowerCase()]);
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/idea/add") {
    const title = String(body.title || "").trim().slice(0, 200);
    if (!title) return json(res, 400, { error: "title required" });
    const { rows } = await q(
      "INSERT INTO ideas (user_id,title,description,project) VALUES ($1,$2,$3,$4) RETURNING id",
      [u.id, title, String(body.description || "").slice(0, 4000),
       String(body.project || "").trim().toLowerCase().slice(0, 40)],
    );
    return json(res, 200, { ok: true, id: String(rows[0].id) });
  }
  if (path === "/api/v1/idea/update") {
    // COALESCE so a caller editing only the description cannot blank the title
    // by omitting it -- a partial update should never destroy a field.
    await q(
      `UPDATE ideas SET title=COALESCE($3,title),
                        description=COALESCE($4,description),
                        project=COALESCE($5,project),
                        updated_at=now()
        WHERE id=$1 AND user_id=$2`,
      [Number(body.id), u.id,
       body.title === undefined ? null : String(body.title).slice(0, 200),
       body.description === undefined ? null : String(body.description).slice(0, 4000),
       body.project === undefined ? null : String(body.project).trim().toLowerCase().slice(0, 40)],
    );
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/idea/delete") {
    // Archive rather than DELETE: a backlog is a record of what you considered,
    // and losing that silently is worse than carrying a hidden row.
    await q("UPDATE ideas SET archived=true, updated_at=now() WHERE id=$1 AND user_id=$2",
      [Number(body.id), u.id]);
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/idea/promote") {
    const { rows } = await q("SELECT * FROM ideas WHERE id=$1 AND user_id=$2",
      [Number(body.id), u.id]);
    const idea = rows[0];
    if (!idea) return json(res, 404, { error: "no such idea" });
    let pid = null;
    const name = String(body.project || idea.project || "").trim().toLowerCase();
    if (name) {
      await q("INSERT INTO projects (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [u.id, name]);
      const r = await q("SELECT id FROM projects WHERE user_id=$1 AND name=$2", [u.id, name]);
      pid = r.rows[0]?.id ?? null;
    }
    await q(
      "INSERT INTO todos (user_id,project_id,text,bucket,people) VALUES ($1,$2,$3,$4,$5)",
      [u.id, pid, idea.title.slice(0, 300), BUCKETS[2], []],
    );
    await q("UPDATE ideas SET promoted_at=now(), updated_at=now() WHERE id=$1", [idea.id]);
    return json(res, 200, { ok: true });
  }
  if (path === "/api/v1/person/delete") {
    const name = String(body.name || "").trim();
    // Refuse while they still have open work, so the roster cannot disagree
    // with what is on screen.
    const held = await q(
      "SELECT count(*)::int AS n FROM todos WHERE user_id=$1 AND done=false AND $2 = ANY(people)",
      [u.id, name],
    );
    if (held.rows[0].n > 0)
      return json(res, 409, { error: "person still has open items", open: held.rows[0].n });
    await q("DELETE FROM people WHERE user_id=$1 AND name=$2", [u.id, name]);
    return json(res, 200, { ok: true });
  }
  return json(res, 404, { error: "no such endpoint" });
}

/* ------------------------------------------------------------------- boot */

await migrate();

// One-shot data import, run inside the Railway network where the private
// Postgres host resolves. Idempotent; turn the flag off once it has run.
if (process.env.RUN_IMPORT === "1") {
  try {
    const { run } = await import("../scripts/import-matthew.js");
    await run();
  } catch (e) {
    console.error("[import] failed:", e);
  }
}

// Same one-shot pattern for credential rotation. Turn the flag off afterwards.
if (process.env.ROTATE_TOKEN === "1") {
  try {
    const { run } = await import("../scripts/rotate-token.js");
    await run();
  } catch (e) {
    console.error("[rotate] failed:", e);
  }
}

http
  .createServer((req, res) => {
    handle(req, res).catch((err) => {
      console.error("[error]", req.method, req.url, err);
      if (!res.headersSent)
        send(res, 500, layout({ title: "Error", body: `<div class="card">
          <h1>Something went wrong</h1><p class="lede">It has been logged.</p>
          <a class="btn" href="/">Back</a></div>`, showNav: false }));
    });
  })
  .listen(PORT, () => console.log(`[dash-cloud] listening on :${PORT}`));
