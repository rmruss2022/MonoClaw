/**
 * open-home hub — access gate.
 *
 * Zero-dependency password gate so the hub isn't wide-open when exposed over a
 * public tunnel. Disabled automatically when no password is configured, so a
 * fresh local checkout still runs with no friction.
 *
 * Config (via env / systemd EnvironmentFile):
 *   OPEN_HOME_PASSWORD      required to enable the gate
 *   OPEN_HOME_AUTH_SECRET   HMAC key for signing the session cookie (keep stable
 *                           across restarts so sign-ins survive a reboot)
 *   OPEN_HOME_ALLOW_IPS     optional comma-separated allowlist of client IPs
 *                           (matched against Cloudflare's CF-Connecting-IP);
 *                           empty = allow any IP that knows the password.
 *                           An entry may end in "*" to match a prefix, e.g.
 *                           "68.237.*" for an ISP range or "2600:1700:abcd:*"
 *                           for an IPv6 /64. Without that, a single ISP lease
 *                           renewal locks the owner out of his own house with
 *                           a 403 and no way back in - which is exactly what
 *                           happened, and the 403 said nothing about which
 *                           address was refused.
 */
import { createHmac, timingSafeEqual, randomBytes } from "node:crypto";
import type { IncomingMessage } from "node:http";

const PASSWORD = process.env.OPEN_HOME_PASSWORD ?? "";
// Fall back to an ephemeral secret if none is set — the gate still works, but
// cookies won't survive a restart (everyone re-logs in). Set the env for stability.
const SECRET = process.env.OPEN_HOME_AUTH_SECRET || randomBytes(32).toString("hex");
const ALLOW_IPS = (process.env.OPEN_HOME_ALLOW_IPS ?? "")
  .split(",").map((s) => s.trim()).filter(Boolean);
// Shared with the openhome-cloud control-plane. When set, this hub also accepts
// cloud-issued "home tokens" — so a user who signed in to the cloud app is routed
// here and authenticated without ever typing this hub's local passphrase. The
// cloud signs {aid,hid,exp}; we verify the signature locally (cloud stays out of
// the data path). Optionally pin OPEN_HOME_HOME_ID so only *this* home's grants pass.
const HOME_TOKEN_SECRET = process.env.HOME_TOKEN_SECRET ?? "";
const HOME_ID = process.env.OPEN_HOME_HOME_ID ?? "";

const COOKIE = "oh_auth";
const MAX_AGE = 30 * 24 * 3600; // 30 days

export function enabled(): boolean { return PASSWORD.length > 0; }

/**
 * Validate a control-plane home token: base64url(JSON{aid,hid,exp}) + "." + HMAC.
 * Mirrors openhome-cloud/src/auth.ts so the two stay in lockstep.
 */
export function validHomeToken(tok?: string): boolean {
  if (!tok || !HOME_TOKEN_SECRET) return false;
  const dot = tok.lastIndexOf(".");
  if (dot < 0) return false;
  const payload = tok.slice(0, dot);
  const mac = tok.slice(dot + 1);
  const expected = createHmac("sha256", HOME_TOKEN_SECRET).update(payload).digest("base64url");
  const a = Buffer.from(mac), b = Buffer.from(expected);
  if (a.length !== b.length || !timingSafeEqual(a, b)) return false;
  try {
    const body = JSON.parse(Buffer.from(payload, "base64url").toString());
    if (typeof body.exp !== "number" || body.exp < Math.floor(Date.now() / 1000)) return false;
    if (HOME_ID && body.hid !== HOME_ID) return false;
    return true;
  } catch { return false; }
}

function sign(payload: string): string {
  return createHmac("sha256", SECRET).update(payload).digest("base64url");
}

export function makeToken(): string {
  const exp = Math.floor(Date.now() / 1000) + MAX_AGE;
  const payload = `v1.${exp}`;
  return `${payload}.${sign(payload)}`;
}

export function validToken(tok?: string): boolean {
  if (!tok) return false;
  const parts = tok.split(".");
  if (parts.length !== 3) return false;
  const payload = `${parts[0]}.${parts[1]}`;
  const expected = sign(payload);
  const got = Buffer.from(parts[2]);
  const exp = Buffer.from(expected);
  if (got.length !== exp.length) return false;
  if (!timingSafeEqual(got, exp)) return false;
  return Number(parts[1]) > Math.floor(Date.now() / 1000);
}

export function checkPassword(given: string): boolean {
  if (!PASSWORD) return false;
  const a = Buffer.from(given);
  const b = Buffer.from(PASSWORD);
  if (a.length !== b.length) return false;
  return timingSafeEqual(a, b);
}

export function parseCookies(header?: string): Record<string, string> {
  const out: Record<string, string> = {};
  if (!header) return out;
  for (const part of header.split(";")) {
    const i = part.indexOf("=");
    if (i < 0) continue;
    out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}

export function cookieName(): string { return COOKIE; }

export function setCookieHeader(token: string): string {
  return `${COOKIE}=${token}; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=${MAX_AGE}`;
}

export function clearCookieHeader(): string {
  return `${COOKIE}=; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=0`;
}

/** Real client IP as seen through the Cloudflare tunnel, else the socket peer. */
export function clientIp(req: IncomingMessage): string {
  const cf = req.headers["cf-connecting-ip"];
  if (typeof cf === "string" && cf) return cf;
  const xff = req.headers["x-forwarded-for"];
  if (typeof xff === "string" && xff) return xff.split(",")[0].trim();
  return req.socket.remoteAddress ?? "";
}

/**
 * Parse an address into bytes, or null if it isn't one.
 *
 * IPv4-mapped IPv6 ("::ffff:192.168.0.5") comes back as the 4-byte IPv4 it
 * really is, because that is how it arrives from a dual-stack socket and
 * nobody writing an allow-list thinks of it as a v6 address.
 */
function ipBytes(ip: string): Uint8Array | null {
  const s = ip.trim().replace(/^\[|\]$/g, "").split("%")[0];
  const mapped = /^::ffff:(\d{1,3}(?:\.\d{1,3}){3})$/i.exec(s);
  const v4 = mapped ? mapped[1] : s;
  if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(v4)) {
    const parts = v4.split(".").map(Number);
    if (parts.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return null;
    return Uint8Array.from(parts);
  }
  if (!s.includes(":")) return null;
  const halves = s.split("::");
  if (halves.length > 2) return null;
  const expand = (part: string) => (part ? part.split(":") : []);
  const head = expand(halves[0]);
  const tail = halves.length === 2 ? expand(halves[1]) : [];
  const groups =
    halves.length === 2
      ? [...head, ...Array(8 - head.length - tail.length).fill("0"), ...tail]
      : head;
  if (groups.length !== 8) return null;
  const out = new Uint8Array(16);
  for (let i = 0; i < 8; i++) {
    if (!/^[0-9a-f]{1,4}$/i.test(groups[i])) return null;
    const n = parseInt(groups[i], 16);
    out[i * 2] = n >> 8;
    out[i * 2 + 1] = n & 0xff;
  }
  return out;
}

/** Does this address fall inside "network/bits"? */
function inCidr(ip: string, entry: string): boolean {
  const slash = entry.lastIndexOf("/");
  const bits = Number(entry.slice(slash + 1));
  const net = ipBytes(entry.slice(0, slash));
  const addr = ipBytes(ip);
  if (!net || !addr) return false;
  // Comparing a v4 address against a v6 range (or the reverse) is not a
  // near miss, it is a category error. Refuse rather than guess.
  if (net.length !== addr.length) return false;
  if (!Number.isInteger(bits) || bits < 0 || bits > net.length * 8) return false;
  const whole = bits >> 3;
  for (let i = 0; i < whole; i++) if (net[i] !== addr[i]) return false;
  const rem = bits & 7;
  if (rem === 0) return true;
  const mask = 0xff << (8 - rem);
  return (net[whole] & mask) === (addr[whole] & mask);
}

/** CIDR range, exact match, or prefix match for an entry ending in "*". */
function ipAllowed(ip: string): boolean {
  for (const entry of ALLOW_IPS) {
    if (entry.includes("/")) {
      if (inCidr(ip, entry)) return true;
    } else if (entry.endsWith("*")) {
      if (ip.startsWith(entry.slice(0, -1))) return true;
    } else if (entry === ip) return true;
  }
  return false;
}

// Log each refused address once. A silent 403 is indistinguishable from a
// broken tunnel from the outside, and the owner cannot tell you what to add
// to the allowlist if nothing ever says what was refused.
const refused = new Set<string>();

/**
 * True when an optional IP allowlist is set, this request isn't on it, AND
 * the request has not already proved who it is.
 *
 * The allow-list guards the hub's ANONYMOUS surface: pairing, the login form,
 * anything reachable without credentials. It was never meant to decide whether
 * an already-signed-in owner may reach their own home, but that is what it did
 * - on a VPN, on cellular, on hotel WiFi, the app was refused before anything
 * looked at its token.
 *
 * A session or home token is an HMAC-SHA256 signature over an expiry and this
 * home's id, compared in constant time. That is stronger evidence than a source
 * address, which is shared, reassigned without warning, and in a VPN's case
 * belongs to thousands of unrelated people. So a proven caller comes in from
 * anywhere, and an unproven one still has to be on an approved network.
 */
export function ipBlocked(req: IncomingMessage): boolean {
  if (ALLOW_IPS.length === 0) return false;
  const ip = clientIp(req);
  if (ipAllowed(ip)) return false;
  if (cookieAuthed(req) || ssoHandoff(req)) {
    if (!admitted.has(ip)) {
      admitted.add(ip);
      // UA carries the iOS app name and BUILD NUMBER. Logged once per IP
      // because "which build is actually on the phone" decided a whole
      // afternoon of HealthKit debugging and nothing else reports it.
      const ua = String(req.headers["user-agent"] || "").slice(0, 120);
      console.log(`[auth] admitted ${ip} off-allowlist on a valid token ua="${ua}"`);
    }
    return false;
  }
  if (!refused.has(ip)) {
    refused.add(ip);
    console.log(`[auth] refused ${ip} — not in OPEN_HOME_ALLOW_IPS`);
  }
  return true;
}

// Logged once per address, for the same reason refusals are: when something
// reaches the hub from an unexpected network you want a record of it, and
// "a valid token arrived from an address I do not recognise" is exactly the
// line worth being able to find later.
const admitted = new Set<string>();

/**
 * A valid home token arriving as ?token= on /sso — and ONLY on /sso.
 *
 * A browser arriving from a strange network has no cookie yet, so it cannot
 * prove anything the way the app does, and the login page it needs is itself
 * behind this gate. That is a chicken and egg: you must already be on an
 * approved network to reach the form that would let you on.
 *
 * The cloud breaks it. It signs you in, mints a home token, and bounces you
 * to /sso, which swaps the token for a cookie and redirects. The token is the
 * same HMAC-signed grant accepted in a header, so the evidence is identical —
 * only the carrier differs, because a redirect cannot set a header.
 *
 * Restricted to /sso because a token in a URL is a leaky thing: it lands in
 * browser history, proxy logs and Referer headers. One route that immediately
 * trades it for a cookie and redirects keeps that exposure to a single hop.
 */
function ssoHandoff(req: IncomingMessage): boolean {
  const raw = req.url ?? "/";
  const q = raw.indexOf("?");
  if (q < 0 || raw.slice(0, q) !== "/sso") return false;
  const tok = new URLSearchParams(raw.slice(q + 1)).get("token");
  return !!tok && validHomeToken(tok);
}

export function cookieAuthed(req: IncomingMessage): boolean {
  // Accept either a locally-issued session token or a valid cloud home token,
  // presented as the oh_auth cookie (browsers, /sso) or an Authorization: Bearer
  // header (native apps, whose cookie jars can mangle a manual Cookie header).
  const cookie = parseCookies(req.headers.cookie)[COOKIE];
  if (validToken(cookie) || validHomeToken(cookie)) return true;
  const authz = req.headers.authorization;
  if (typeof authz === "string" && authz.startsWith("Bearer ")) {
    const t = authz.slice(7).trim();
    if (validToken(t) || validHomeToken(t)) return true;
  }
  return false;
}

export function loginPage(msg = ""): string {
  const err = msg
    ? `<p class="err">${msg.replace(/</g, "&lt;")}</p>`
    : "";
  return `<!doctype html><html lang="en"><head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
<title>Sign in · openhome</title>
<link rel="icon" type="image/svg+xml" href="/assets/brand/favicon.svg"/>
<meta name="theme-color" content="#0b0a12"/>
<style>
  :root{--bg:#0b0a12;--panel:#181527;--line:#2a2540;--text:#ece9f5;--muted:#9a93b8;--accent:#f5c977;--purple:#a855f7;
    --serif:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,"Times New Roman",serif}
  *{box-sizing:border-box}
  html,body{height:100%}
  body{margin:0;background:radial-gradient(1200px 900px at 50% -5%,#140f22,var(--bg));color:var(--text);
    font:15px/1.5 ui-rounded,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,system-ui,sans-serif;
    display:flex;align-items:center;justify-content:center;padding:24px}
  .stars{position:fixed;inset:0;z-index:-1;pointer-events:none}
  .card{width:100%;max-width:360px;background:rgba(24,21,39,.78);backdrop-filter:blur(8px);border:1px solid var(--line);
    border-radius:20px;padding:28px 24px;box-shadow:0 24px 70px rgba(0,0,0,.5),0 0 0 1px rgba(168,85,247,.08)}
  .brand{display:flex;align-items:center;gap:10px;margin-bottom:6px;font-weight:600;font-size:22px;font-family:var(--serif);letter-spacing:.2px}
  .dot{width:11px;height:11px;border-radius:50%;background:var(--accent);box-shadow:0 0 14px var(--accent)}
  p.sub{margin:0 0 20px;color:var(--muted);font-size:13px}
  label{display:block;font-size:12px;color:var(--muted);margin:0 0 6px}
  input{width:100%;padding:13px 14px;border-radius:12px;border:1px solid var(--line);
    background:#0b0a12;color:var(--text);font-size:16px;outline:none}
  input:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(245,201,119,.15)}
  button{margin-top:16px;width:100%;padding:13px;border:0;border-radius:12px;
    background:linear-gradient(180deg,#f7d58c,var(--accent));color:#2a1e05;font-weight:800;font-size:15px;cursor:pointer;
    box-shadow:0 10px 30px rgba(245,201,119,.22)}
  .err{color:#ff6b6b;font-size:13px;margin:12px 0 0}
  .foot{margin-top:18px;color:var(--muted);font-size:11px;text-align:center;letter-spacing:.3px}
</style></head>
<body>
  <canvas class="stars"></canvas>
  <div class="card">
    <div class="brand"><span class="dot"></span>openhome</div>
    <p class="sub">Sign in to your home.</p>

    <div id="account">
      <label for="email">Email</label>
      <input id="email" type="email" autocomplete="username" autocapitalize="none" autofocus/>
      <label for="password" style="margin-top:12px">Password</label>
      <input id="password" type="password" autocomplete="current-password"/>
      <button type="button" onclick="signIn()">Sign in</button>
      <div class="err" id="err">${msg ? msg.replace(/</g, "&lt;") : ""}</div>
      <div class="foot"><a href="#" id="toPass" style="color:var(--muted)">Use home passphrase instead</a></div>
    </div>

    <form id="passphrase" method="POST" action="/login" style="display:none">
      <label for="pp">Passphrase</label>
      <input id="pp" name="password" type="password" autocomplete="current-password"/>
      <button type="submit">Unlock</button>
      <div class="foot"><a href="#" id="toAcct" style="color:var(--muted)">Use account sign-in</a></div>
    </form>

    <div class="foot" style="margin-top:14px">Your home. Your keys.</div>
  </div>
  <script>
  async function signIn(){
    var e=document.getElementById('email').value.trim(), p=document.getElementById('password').value, err=document.getElementById('err');
    err.textContent='';
    try{
      var r=await fetch('/account-login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:e,password:p})});
      var j=await r.json();
      if(j.ok){location.href='/';return;}
      err.textContent=j.error==='bad_login'?'Wrong email or password.':j.error==='no_home'?'No home linked to this account yet.':j.error==='cloud_unreachable'?'Sign-in service unreachable — try the home passphrase.':'Could not sign in.';
    }catch(_){err.textContent='Could not reach the server.';}
  }
  document.getElementById('password').addEventListener('keydown',function(ev){if(ev.key==='Enter')signIn();});
  document.getElementById('toPass').onclick=function(e){e.preventDefault();document.getElementById('account').style.display='none';document.getElementById('passphrase').style.display='block';document.getElementById('pp').focus();};
  document.getElementById('toAcct').onclick=function(e){e.preventDefault();document.getElementById('passphrase').style.display='none';document.getElementById('account').style.display='block';};
  (function(){var c=document.querySelector('.stars');if(!c)return;var x=c.getContext('2d');
  function rs(){c.width=innerWidth;c.height=innerHeight;}rs();addEventListener('resize',rs);
  var st=Array.from({length:60},function(){return{x:Math.random()*c.width,y:Math.random()*c.height,r:Math.random()*1.2+.2,a:Math.random()*6};});
  (function loop(){x.clearRect(0,0,c.width,c.height);for(var i=0;i<st.length;i++){var s=st[i];s.a+=0.015;var o=.22+.33*Math.sin(s.a);x.fillStyle='rgba(220,210,255,'+o+')';x.beginPath();x.arc(s.x,s.y,s.r,0,7);x.fill();}requestAnimationFrame(loop);})();})();</script>
</body></html>`;
}
