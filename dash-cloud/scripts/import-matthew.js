// One-off, idempotent import of the existing bedrock.casa shared-todos store
// into dash-cloud, under Matthew's own email.
//
// The account is created UNCLAIMED (pw_hash = ''), so no password is generated
// for him and none has to be sent anywhere. Signing up at /signup with this
// email takes ownership of the row and everything imported here.
//
// Railway's Postgres is only reachable on the private network here (no public
// proxy URL is exposed and `railway ssh` needs a registered key), so this is
// exported and invoked from the server at boot behind RUN_IMPORT=1, which runs
// INSIDE the Railway network. It is idempotent, so leaving the flag on briefly
// is harmless.
import crypto from "node:crypto";
import { q, migrate } from "../src/db.js";

const EMAIL = "matthew.motivate@proton.me";
const NAME = "Matthew";

const PROJECTS = [
  "realized", "openhome", "blog", "atelier", "capital-one", "ripping",
  "recilia", "coupe", "favorly", "verse", "personal", "atelier-belt",
];
const PEOPLE = ["Iino", "dana", "matthew", "Mili", "Josh"];
const ITEMS = [
  { text: "Add the verse.bedrock.casa tunnel ingress", project: "verse",        people: ["matthew"], bucket: "Owe them",          done: true },
  { text: "Sign off the nine-size run",                project: "atelier-belt", people: ["dana"],    bucket: "Waiting on them",  done: true },
  { text: "Update tools and simplify app",             project: "recilia",      people: ["Iino"],    bucket: "Owe them",          done: false },
  { text: "Mili define plan",                          project: "realized",     people: ["Mili"],    bucket: "Waiting on them",  done: false },
  { text: "Josh send realized version",                project: "realized",     people: ["Josh"],    bucket: "Waiting on them",  done: false },
];

export async function run() {
await migrate();

// users.email is stored lowercase everywhere else, so match that.
let { rows } = await q("SELECT id, pw_hash, api_token FROM users WHERE email=$1", [EMAIL]);
let user = rows[0];
if (!user) {
  ({ rows } = await q(
    "INSERT INTO users (email, name, pw_hash) VALUES ($1,$2,'') RETURNING id, pw_hash, api_token",
    [EMAIL, NAME],
  ));
  user = rows[0];
  console.log("created UNCLAIMED account for", EMAIL);
} else {
  console.log("account already exists for", EMAIL, user.pw_hash === "" ? "(unclaimed)" : "(claimed)");
}

if (!user.api_token) {
  const tok = "dk_" + crypto.randomBytes(24).toString("base64url");
  await q("UPDATE users SET api_token=$1 WHERE id=$2", [tok, user.id]);
  user.api_token = tok;
  console.log("issued new API token");
}

for (const name of PROJECTS)
  await q("INSERT INTO projects (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [user.id, name]);
for (const name of PEOPLE)
  await q("INSERT INTO people (user_id,name) VALUES ($1,$2) ON CONFLICT DO NOTHING", [user.id, name]);

let added = 0;
for (const it of ITEMS) {
  // Idempotent on (user, text): re-running must not duplicate the list.
  const dup = await q("SELECT 1 FROM todos WHERE user_id=$1 AND text=$2", [user.id, it.text]);
  if (dup.rowCount) continue;
  const p = await q("SELECT id FROM projects WHERE user_id=$1 AND name=$2", [user.id, it.project]);
  await q(
    `INSERT INTO todos (user_id, project_id, text, bucket, people, done, done_at)
     VALUES ($1,$2,$3,$4,$5,$6, CASE WHEN $6 THEN now() ELSE NULL END)`,
    [user.id, p.rows[0]?.id ?? null, it.text, it.bucket, it.people, it.done],
  );
  added++;
}

const counts = await q(
  `SELECT (SELECT count(*) FROM projects WHERE user_id=$1) AS projects,
          (SELECT count(*) FROM people   WHERE user_id=$1) AS people,
          (SELECT count(*) FROM todos    WHERE user_id=$1) AS todos,
          (SELECT count(*) FROM todos    WHERE user_id=$1 AND done=false) AS open`,
  [user.id],
);
console.log("[import] imported new todos:", added);
console.log("[import] totals:", JSON.stringify(counts.rows[0]));
console.log("[import] API_TOKEN=" + user.api_token);
return user.api_token;
}

// Direct execution (local, with a reachable DATABASE_URL) still works.
if (process.argv[1] && process.argv[1].endsWith("import-matthew.js")) {
  await run();
  process.exit(0);
}
