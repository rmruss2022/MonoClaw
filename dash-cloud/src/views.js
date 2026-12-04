export const esc = (s) =>
  String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

const CSS = `
:root{
  --ink:#141720; --muted:#6b7280; --line:#e6e4ef; --bg:#f7f6fb;
  --g1:#0284c7; --g2:#06b6d4; --g3:#10b981;
  --acc:#0e7490; --chip:#d8f3f8; --soft:#f8fdfe;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);line-height:1.6;
  font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  -webkit-font-smoothing:antialiased}
a{color:inherit}
.wrap{max-width:860px;margin:0 auto;padding:0 20px}
header.top{display:flex;align-items:center;justify-content:space-between;padding:20px 0 14px}
.brand{font-size:20px;font-weight:800;letter-spacing:-.02em}
.brand i{font-style:normal;background:linear-gradient(90deg,var(--g1),var(--g3));
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
.navlink{font-size:13.5px;color:var(--muted);text-decoration:none;margin-left:14px;font-weight:600}
.navlink:hover{color:var(--acc)}
.card{background:#fff;border-radius:18px;padding:22px;margin-bottom:16px;
  border:1px solid var(--line);box-shadow:0 1px 2px rgba(20,23,30,.04),0 14px 36px -18px rgba(2,132,199,.35)}
.eyebrow{font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;
  background:linear-gradient(90deg,var(--g1),var(--g3));-webkit-background-clip:text;
  background-clip:text;-webkit-text-fill-color:transparent}
h1{font-size:28px;margin:4px 0 10px;letter-spacing:-.02em}
h2{font-size:20px;margin:2px 0 10px}
p.lede{color:var(--muted);margin:0 0 16px}
label{display:block;font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;
  color:var(--muted);margin:12px 0 5px}
input,select,textarea{width:100%;border:1px solid var(--line);border-radius:12px;padding:11px 13px;
  font-size:15px;background:var(--soft);color:var(--ink);outline:none;font-family:inherit}
input:focus,select:focus{border-color:var(--g2);box-shadow:0 0 0 3px rgba(6,182,212,.18)}
.btn{display:inline-block;border:none;border-radius:12px;padding:11px 20px;font-size:14.5px;
  font-weight:700;color:#fff;cursor:pointer;text-decoration:none;
  background:linear-gradient(135deg,var(--g1),var(--g2),var(--g3));
  box-shadow:0 8px 18px -8px rgba(2,132,199,.55)}
.btn:hover{filter:brightness(1.07)}
.btn.ghost{background:none;color:var(--acc);border:1px solid var(--line);box-shadow:none}
.row{display:flex;gap:10px;flex-wrap:wrap}
.row>*{flex:1;min-width:150px}
.err{background:#fee2e2;color:#991b1b;border-radius:10px;padding:9px 12px;font-size:14px;margin:10px 0}
.ok{background:#d1fae5;color:#065f46;border-radius:10px;padding:9px 12px;font-size:14px;margin:10px 0}
.group{border:1px solid var(--line);border-radius:14px;background:var(--soft);padding:13px;margin-bottom:10px}
.group h3{margin:0 0 8px;font-size:15px;display:flex;justify-content:space-between;align-items:baseline}
.count{font-size:11px;font-weight:800;color:var(--acc);background:var(--chip);border-radius:20px;padding:3px 9px}
ul.items{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}
li.item{display:flex;gap:9px;align-items:flex-start;font-size:14px}
li.item form{display:inline}
.box{width:19px;height:19px;flex:0 0 auto;margin-top:2px;border:2px solid #cbd5e1;border-radius:7px;
  background:none;cursor:pointer;padding:0}
.box:hover{border-color:var(--g2)}
.meta{display:block;font-size:11px;color:var(--muted);font-weight:600;margin-top:2px}
.muted{color:var(--muted);font-size:13.5px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.chip{background:var(--chip);color:var(--acc);border-radius:20px;padding:4px 10px;font-size:12px;font-weight:700}
.sharebox{display:flex;gap:8px;align-items:center;background:var(--soft);border:1px solid var(--line);
  border-radius:12px;padding:10px 12px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12.5px;
  word-break:break-all}
footer{color:var(--muted);font-size:12.5px;text-align:center;padding:30px 0 50px}
@media(max-width:560px){.row{flex-direction:column}h1{font-size:24px}}
`;

export function layout({ title, body, user, showNav = true }) {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>${esc(title)}</title><style>${CSS}</style></head><body>
<div class="wrap">
<header class="top">
  <a href="/" style="text-decoration:none"><span class="brand">Da<i>sh</i></span></a>
  ${
    showNav
      ? user
        ? `<nav><a class="navlink" href="/app">Todos</a><a class="navlink" href="/shares">Sharing</a>
           <a class="navlink" href="/logout">Sign out</a></nav>`
        : `<nav><a class="navlink" href="/login">Sign in</a><a class="navlink" href="/signup">Create account</a></nav>`
      : ""
  }
</header>
${body}
<footer>Dash &middot; shared todos by project and person</footer>
</div></body></html>`;
}

export const landing = (user) =>
  layout({
    title: "Dash — shared todos by project and person",
    user,
    body: `<div class="card">
  <div class="eyebrow">Dash</div>
  <h1>Work owed to or from a person, tagged by project.</h1>
  <p class="lede">Keep your own projects and todos, then share a read-only page with
  one person so they can see exactly what you have for them — without an account,
  and without seeing anything else.</p>
  <div class="row" style="margin-top:6px">
    <a class="btn" href="/signup">Create an account</a>
    <a class="btn ghost" href="/login">Sign in</a>
  </div>
</div>
<div class="card">
  <h2>How sharing works</h2>
  <ul class="muted" style="padding-left:18px;margin:6px 0">
    <li>You pick which projects a share includes — everything else stays private.</li>
    <li>They get a link. No login needed to read it.</li>
    <li>The page invites them to start their own Dash, with their own projects.</li>
    <li>You can revoke any link at any time, and see whether it was opened.</li>
  </ul>
</div>`,
  });

export const authPage = ({ mode, error, email }) =>
  layout({
    title: mode === "signup" ? "Create your Dash account" : "Sign in to Dash",
    body: `<div class="card">
  <div class="eyebrow">${mode === "signup" ? "Get started" : "Welcome back"}</div>
  <h1>${mode === "signup" ? "Create your account" : "Sign in"}</h1>
  ${error ? `<div class="err">${esc(error)}</div>` : ""}
  <form method="post" action="/${mode}">
    ${mode === "signup" ? `<label>Your name</label><input name="name" autocomplete="name" placeholder="Matthew">` : ""}
    <label>Email</label>
    <input name="email" type="email" required autocomplete="email" value="${esc(email || "")}">
    <label>Password</label>
    <input name="password" type="password" required minlength="8"
           autocomplete="${mode === "signup" ? "new-password" : "current-password"}">
    ${mode === "signup" ? `<p class="muted" style="margin:8px 0 0">At least 8 characters.</p>` : ""}
    <div style="margin-top:16px"><button class="btn" type="submit">
      ${mode === "signup" ? "Create account" : "Sign in"}</button></div>
  </form>
  <p class="muted" style="margin-top:14px">
    ${
      mode === "signup"
        ? `Already have one? <a href="/login">Sign in</a>.`
        : `No account yet? <a href="/signup">Create one</a>.`
    }
  </p>
</div>`,
  });

function todoItem(t, { interactive }) {
  const meta = [t.project_name, ...(t.people || []).map((p) => "@" + p), t.bucket]
    .filter(Boolean)
    .map(esc)
    .join(" &middot; ");
  const box = interactive
    ? `<form method="post" action="/todo/${t.id}/toggle"><button class="box" title="Mark done"></button></form>`
    : `<span class="box" aria-hidden="true"></span>`;
  return `<li class="item">${box}<span>${esc(t.text)}<span class="meta">${meta}</span></span></li>`;
}

export function groupBlocks(groups, interactive) {
  if (!groups.length) return `<p class="muted">Nothing open yet.</p>`;
  return groups
    .map(
      (g) => `<div class="group"><h3><span>${esc(g.key)}</span>
      <span class="count">${g.items.length}</span></h3>
      <ul class="items">${g.items.map((t) => todoItem(t, { interactive })).join("")}</ul></div>`,
    )
    .join("");
}

export const sharePage = ({ owner, title, groups, viewUrl }) =>
  layout({
    title: title || `${owner}'s shared todos`,
    showNav: false,
    body: `<div class="card">
  <div class="eyebrow">Shared with you</div>
  <h1>${esc(title || `What ${owner} has for you`)}</h1>
  <p class="lede">A read-only view from ${esc(owner)}'s Dash. Only the projects
  ${esc(owner)} selected are shown.</p>
  ${groupBlocks(groups, false)}
</div>
<div class="card">
  <div class="eyebrow">Your turn</div>
  <h2>Start your own Dash</h2>
  <p class="lede">Track what you owe and what you are waiting on, by project and by
  person — then share a page like this one.</p>
  <a class="btn" href="/signup">Create a free account</a>
</div>
<p class="muted" style="text-align:center">This link was shared directly with you.
Anyone holding it can read this page: ${esc(viewUrl)}</p>`,
  });
