import crypto from "node:crypto";
import { q } from "./db.js";

const SCRYPT = { N: 16384, r: 8, p: 1, keylen: 64 };
const SESSION_DAYS = 30;

// scrypt rather than a bcrypt dependency: it is in the Node standard library,
// so there is no native build step to break a Railway deploy.
export function hashPassword(password) {
  const salt = crypto.randomBytes(16).toString("hex");
  const key = crypto.scryptSync(password, salt, SCRYPT.keylen, SCRYPT).toString("hex");
  return `scrypt$${SCRYPT.N}$${SCRYPT.r}$${SCRYPT.p}$${salt}$${key}`;
}

export function verifyPassword(password, stored) {
  try {
    const [scheme, N, r, p, salt, key] = String(stored).split("$");
    if (scheme !== "scrypt") return false;
    const want = Buffer.from(key, "hex");
    const got = crypto.scryptSync(password, salt, want.length, {
      N: Number(N),
      r: Number(r),
      p: Number(p),
    });
    // timingSafeEqual throws on length mismatch, hence the guard.
    return want.length === got.length && crypto.timingSafeEqual(want, got);
  } catch {
    return false;
  }
}

export const newToken = (bytes = 24) => crypto.randomBytes(bytes).toString("base64url");

export async function createSession(userId) {
  const token = newToken(32);
  const expires = new Date(Date.now() + SESSION_DAYS * 86400_000);
  await q("INSERT INTO sessions (token, user_id, expires_at) VALUES ($1,$2,$3)", [
    token,
    userId,
    expires,
  ]);
  return { token, expires };
}

export async function userForToken(token) {
  if (!token) return null;
  const { rows } = await q(
    `SELECT u.id, u.email, u.name
       FROM sessions s JOIN users u ON u.id = s.user_id
      WHERE s.token = $1 AND s.expires_at > now()`,
    [token],
  );
  return rows[0] || null;
}

export const destroySession = (token) =>
  token ? q("DELETE FROM sessions WHERE token = $1", [token]) : Promise.resolve();

export function parseCookies(header) {
  const out = {};
  for (const part of String(header || "").split(";")) {
    const i = part.indexOf("=");
    if (i < 0) continue;
    out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}

export function sessionCookie(token, expires) {
  // SameSite=Lax so a shared link opened from a message still carries the
  // session on the follow-up navigation, while blocking cross-site POSTs.
  return [
    `dash_session=${token}`,
    "Path=/",
    "HttpOnly",
    "SameSite=Lax",
    "Secure",
    `Expires=${expires.toUTCString()}`,
  ].join("; ");
}

export const clearCookie = () =>
  "dash_session=; Path=/; HttpOnly; SameSite=Lax; Secure; Max-Age=0";
