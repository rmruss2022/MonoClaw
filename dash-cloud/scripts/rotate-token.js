// Rotate a user's API token. Runs INSIDE the Railway network (behind
// ROTATE_TOKEN=1) because the Postgres host is private, no public proxy URL is
// exposed, and `railway ssh` needs a registered key.
//
// Rotation matters here: the first token was printed into a Telegram
// transcript during setup, so it has to be treated as disclosed.
import crypto from "node:crypto";
import { q, migrate } from "../src/db.js";

const EMAIL = (process.env.ROTATE_EMAIL || "matthew.motivate@proton.me").toLowerCase();

export async function run() {
  await migrate();
  const { rows } = await q("SELECT id, api_token FROM users WHERE email=$1", [EMAIL]);
  if (!rows[0]) {
    console.log("[rotate] no such user:", EMAIL);
    return null;
  }
  const old = rows[0].api_token || "";
  const tok = "dk_" + crypto.randomBytes(24).toString("base64url");
  await q("UPDATE users SET api_token=$1 WHERE id=$2", [tok, rows[0].id]);
  // Only the tail of the old token is logged: enough to confirm which one was
  // replaced, not enough to reconstruct it if these logs are ever shared.
  console.log("[rotate] replaced token ending ..." + old.slice(-6) + " for " + EMAIL);
  console.log("[rotate] NEW_TOKEN=" + tok);
  return tok;
}

if (process.argv[1] && process.argv[1].endsWith("rotate-token.js")) {
  await run();
  process.exit(0);
}
