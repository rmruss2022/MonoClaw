/**
 * Serves open-home's own docs as styled HTML pages, rendered from the real .md
 * files at the repo root. Allowlisted — no arbitrary path reads.
 *
 * Every page shares the unified app top bar (Home · Control · Music · Lights ·
 * Speakers · Docs). Doc pages add a grouped left-sidebar index so you can move
 * between documents without going back to the docs landing.
 */
import { readFile } from "node:fs/promises";
import { renderMarkdown } from "./markdown.ts";

const ROOT = new URL("../../../", import.meta.url); // repo root

export interface DocEntry { slug: string; title: string; file: string; blurb: string; }

export const DOCS: DocEntry[] = [
  { slug: "quickstart", title: "Quickstart", file: "docs/quickstart.md", blurb: "Zero to \"Hey Jarvis\" in ~20 minutes." },
  { slug: "installation", title: "Installation", file: "docs/installation.md", blurb: "One-line installer, manual install, requirements, uninstall." },
  { slug: "configuration", title: "Configuration", file: "docs/configuration.md", blurb: "Every key and setting in openhome.env." },
  { slug: "devices", title: "Connecting Devices", file: "docs/devices.md", blurb: "Discover & onboard lights, speakers, sensors — Matter/ESPHome/Zigbee." },
  { slug: "voice", title: "Voice Guide", file: "docs/voice.md", blurb: "\"Hey Jarvis\" — the full command catalog." },
  { slug: "app-guide", title: "The App", file: "docs/app-guide.md", blurb: "Every tab in the dashboard and mobile app." },
  { slug: "scenes", title: "Scenes & Routines", file: "docs/scenes.md", blurb: "Time-of-day scenes — configure light + music + briefing." },
  { slug: "cooking", title: "Cooking Agent", file: "docs/cooking.md", blurb: "Recipe toolkit + guided cooking mode with timers & history." },
  { slug: "profile", title: "Your Profile", file: "docs/profile.md", blurb: "The intake form — what the home knows about you." },
  { slug: "briefings", title: "Daily Briefings", file: "docs/briefings.md", blurb: "Custom morning/evening reports, personalized and spoken." },
  { slug: "ring", title: "Ring Control", file: "docs/ring.md", blurb: "A wearable trigger — press to run scenes, toggle lights, or wake the assistant." },
  { slug: "updating", title: "Updating", file: "docs/updating.md", blurb: "Keep the hub current; rollback; deploy your own changes." },
  { slug: "cli", title: "CLI Reference", file: "docs/cli.md", blurb: "The openhome command and systemd service management." },
  { slug: "troubleshooting", title: "Troubleshooting", file: "docs/troubleshooting.md", blurb: "Real fixes: OOM, SD corruption, beep-bleed, offline devices, FAQ." },
  { slug: "security", title: "Security & Privacy", file: "docs/security.md", blurb: "Local-first, the access gate, keys, and voice privacy." },
  { slug: "api-reference", title: "API Reference", file: "docs/api-reference.md", blurb: "The hub's HTTP+JSON API endpoints." },
  { slug: "architecture", title: "Architecture", file: "docs/architecture/README.md", blurb: "As-built architecture: hub, devices, voice & agent, cloud & apps." },
  { slug: "standardization", title: "Standardization Audit", file: "docs/architecture/STANDARDIZATION.md", blurb: "Production-readiness gaps and the prioritized plan." },
];

/** Sidebar grouping — organizes the doc index into sections. */
const DOC_GROUPS: { name: string; slugs: string[] }[] = [
  { name: "Get Started", slugs: ["quickstart", "installation", "configuration", "devices"] },
  { name: "Using openhome", slugs: ["voice", "app-guide", "scenes", "cooking", "profile", "briefings", "ring"] },
  { name: "Operations", slugs: ["updating", "cli", "troubleshooting", "security"] },
  { name: "Reference", slugs: ["api-reference", "architecture", "standardization"] },
];

/** The single app top bar, shared by every screen. */
const APPBAR: [string, string, string][] = [
  ["/", "Home", "home"],
  ["/control", "Control", "control"],
  ["/music", "Music", "music"],
  ["/lights", "Lights", "lights"],
  ["/speakers", "Speakers", "speakers"],
  ["/climate", "Climate", "climate"],
  ["/cooking", "Cook", "cook"],
  ["/profile", "You", "you"],
  ["/docs", "Docs", "docs"],
];
function appNav(active: string): string {
  return APPBAR.map(([href, label, key]) => `<a href="${href}"${active === key ? ' class="active"' : ""}>${label}</a>`).join("");
}

function sidebar(activeSlug: string): string {
  const groups = DOC_GROUPS.map((g) => {
    const links = g.slugs.map((s) => {
      const d = DOCS.find((x) => x.slug === s);
      return d ? `<a href="/docs/${d.slug}"${d.slug === activeSlug ? ' class="on"' : ""}>${d.title}</a>` : "";
    }).join("");
    return `<div class="dgroup"><div class="dglabel">${g.name}</div>${links}</div>`;
  }).join("");
  return `<a href="/docs"${activeSlug === "docs" ? ' class="on top"' : ' class="top"'}>All docs</a>${groups}`;
}

function page(title: string, body: string, active: string, withSidebar = false): string {
  // On a doc page `active` is the doc slug; the top bar should still light "Docs".
  const appActive = DOCS.some((d) => d.slug === active) || active === "docs" ? "docs" : active;
  const layout = withSidebar
    ? `<div class="wrap"><aside class="docnav">${sidebar(active)}</aside><main>${body}</main></div>`
    : `<main>${body}</main>`;
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
<title>${title} · openhome</title>
<link rel="icon" type="image/svg+xml" href="/assets/brand/favicon.svg"/>
<meta name="theme-color" content="#0e1014"/>
<style>
  :root{--bg:#0e1014;--panel:#171a21;--panel2:#1e222b;--line:#272c37;--text:#e7ebf3;--muted:#8b93a7;--accent:#3ddc97;--accent-dim:#1f7a56}
  *{box-sizing:border-box}
  html,body{overflow-x:hidden;max-width:100%}
  body{margin:0;background:var(--bg);color:var(--text);font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}
  header{display:flex;align-items:center;gap:12px 14px;flex-wrap:wrap;padding:calc(env(safe-area-inset-top,0px) + 14px) 24px 12px;border-bottom:1px solid var(--line);background:linear-gradient(180deg,#141821,var(--bg));position:sticky;top:0;z-index:20}
  .brand{font-weight:700;font-size:18px;letter-spacing:-.02em}
  .brand a{color:var(--text);text-decoration:none}
  nav{display:flex;gap:6px;flex-wrap:wrap}
  nav a{color:var(--muted);text-decoration:none;font-size:14px;font-weight:600;padding:6px 12px;border-radius:999px;border:1px solid transparent}
  nav a:hover{color:var(--text);background:var(--panel2);border-color:var(--line)}
  nav a.active{color:var(--accent);border-color:var(--accent-dim);background:rgba(61,220,151,.08)}
  .wrap{display:flex;gap:0;align-items:flex-start;max-width:1180px;margin:0 auto}
  aside.docnav{position:sticky;top:64px;flex:0 0 232px;align-self:flex-start;max-height:calc(100vh - 64px);overflow-y:auto;padding:26px 8px 40px 20px;border-right:1px solid var(--line)}
  aside.docnav a{display:block;color:var(--muted);text-decoration:none;font-size:14px;padding:6px 12px;border-radius:8px;margin:2px 0}
  aside.docnav a:hover{color:var(--text);background:var(--panel2)}
  aside.docnav a.on{color:var(--accent);background:rgba(61,220,151,.08);font-weight:600}
  aside.docnav a.top{font-weight:700;color:var(--text);margin-bottom:10px}
  .dgroup{margin-top:16px}
  .dglabel{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:700;padding:0 12px;margin-bottom:4px;opacity:.7}
  main{max-width:820px;margin:0 auto;padding:28px 28px 64px;min-width:0;flex:1}
  h1{font-size:30px;letter-spacing:-.02em;margin:.2em 0 .6em}
  h2{font-size:21px;margin:1.6em 0 .5em;padding-bottom:.3em;border-bottom:1px solid var(--line)}
  h3{font-size:16px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;margin:1.4em 0 .4em}
  a{color:var(--accent)}
  code{background:var(--panel2);border:1px solid var(--line);padding:1px 6px;border-radius:6px;font-size:.9em}
  pre{background:#0a0c10;border:1px solid var(--line);border-radius:12px;padding:14px 16px;overflow-x:auto}
  pre code{background:none;border:0;padding:0}
  table{border-collapse:collapse;width:100%;margin:1em 0;font-size:14px}
  th,td{border:1px solid var(--line);padding:8px 12px;text-align:left;vertical-align:top}
  th{background:var(--panel2)}
  blockquote{margin:1em 0;padding:.4em 1em;border-left:3px solid var(--accent-dim);background:var(--panel);color:var(--muted);border-radius:0 8px 8px 0}
  hr{border:0;border-top:1px solid var(--line);margin:2em 0}
  img{max-width:100%;height:auto;border-radius:14px;border:1px solid var(--line);margin:1em 0;display:block;box-shadow:0 8px 30px rgba(0,0,0,.35)}
  .gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin:1.4em 0}
  .gallery img{margin:0;width:100%;height:100%;object-fit:cover;aspect-ratio:4/3}
  figure{margin:1.4em 0}figure img{margin:0}figcaption{color:var(--muted);font-size:13px;margin-top:6px;text-align:center}
  ul,ol{padding-left:1.4em}
  li{margin:.25em 0}
  .lead{color:var(--muted);font-size:17px;margin:-.2em 0 1.4em}
  .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-top:8px}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;text-decoration:none;color:var(--text)}
  .card:hover{border-color:var(--accent-dim)}
  .card h3{color:var(--accent);text-transform:none;letter-spacing:0;font-size:16px;margin:0 0 6px}
  .card p{margin:0;color:var(--muted);font-size:14px}
  .secttl{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:700;margin:26px 0 2px}
  @media(max-width:860px){
    aside.docnav{display:none}
    .wrap{display:block}
  }
  @media(max-width:640px){
    header{padding:calc(env(safe-area-inset-top,0px) + 10px) 16px 8px;gap:8px 12px}
    nav{order:3;width:100%;flex-wrap:nowrap;overflow-x:auto;gap:6px;margin:2px 0 0;padding:2px 0 4px;-webkit-overflow-scrolling:touch;scrollbar-width:none}
    nav::-webkit-scrollbar{display:none}
    nav a{white-space:nowrap}
    body{font-size:15px}
    main{padding:20px 16px 56px}
    h1{font-size:24px}h2{font-size:19px}
    pre{border-radius:10px;padding:12px}
    table{display:block;overflow-x:auto;white-space:nowrap;-webkit-overflow-scrolling:touch}
  }
</style></head>
<body>
<header>
  <div class="brand"><a href="/"><img src="/assets/brand/logo.svg" alt="openhome" height="26" style="display:block"/></a></div>
  <nav>${appNav(appActive)}</nav>
</header>
${layout}
</body></html>`;
}

export function docsIndexHtml(): string {
  const sections = DOC_GROUPS.map((g) => {
    const cards = g.slugs.map((s) => {
      const d = DOCS.find((x) => x.slug === s);
      return d ? `<a class="card" href="/docs/${d.slug}"><h3>${d.title}</h3><p>${d.blurb}</p></a>` : "";
    }).join("");
    return `<div class="secttl">${g.name}</div><div class="cards">${cards}</div>`;
  }).join("");
  const body = `<h1>Docs</h1><p class="lead">Everything about openhome in one place — product, hardware, and engineering. Pick a document; the sidebar jumps between them.</p>${sections}`;
  return page("Docs", body, "docs", true);
}

export async function docPageHtml(slug: string): Promise<string | null> {
  const entry = DOCS.find((d) => d.slug === slug);
  if (!entry) return null;
  const md = await readFile(new URL(entry.file, ROOT), "utf8");
  return page(entry.title, renderMarkdown(md), slug, true);
}
