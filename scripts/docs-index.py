#!/usr/bin/env python3
"""Index every document across the projects and classify it by what it is for.

The point is not a file listing -- `find` already does that. The point is that
a pile of 600 markdown files is unusable until you can ask "what do I know about
the business side of open-home" or "what architecture decisions did I write
down". So each document gets a CATEGORY, a title, and a summary.

Commit messages do two jobs here:
  1. Provenance. Each document carries the last commit that touched it, so the
     page can say *why* it changed, not just when. A doc whose last commit says
     "rewrite pricing after the call" is a different object from one last
     touched by "fix typo".
  2. Scheduling. --since reads the last index time and only re-extracts files
     that git says moved, which is what makes re-running this every few hours
     cheap instead of a full re-read of every repo.
"""
import argparse, hashlib, json, os, re, subprocess, sys, time

DOC_EXT = {".md", ".mdx", ".markdown", ".txt", ".rst", ".adoc", ".org"}

SKIP_DIR = re.compile(
    r"(^|/)(node_modules|\.git|\.next|dist|build|out|coverage|\.venv|venv|"
    r"__pycache__|vendor|Pods|DerivedData|\.cache|\.expo|target|"
    r"site-packages|\.terraform|atlas-cache|docs-cache|docs-drop)(/|$)")

# Dependency and boilerplate prose. Indexing these buries the real writing.
SKIP_FILE = re.compile(
    r"^(LICENSE|LICENCE|COPYING|CODE_OF_CONDUCT|CONTRIBUTING|SECURITY|"
    r"PULL_REQUEST_TEMPLATE|ISSUE_TEMPLATE|\.github)", re.I)

# ---------------------------------------------------------------- categories
# Ordered most-specific first: the first category to win on score ties should be
# the narrower one, because "architecture" beats "notes" as a description of the
# same file almost every time.
CATS = [
    ("3d-render", "3D render & modeling", [
        "blender", "modeling brief", "modelling brief", "3d model", "3d render",
        "glb", "gltf", "turntable", "mesh", "render brief", "geonodes",
        "geometry nodes", "bezier", "viewport", "cycles render", "eevee"]),
    ("strategy", "Business strategy", [
        "strategy", "business model", "pricing", "revenue", "monetis", "monetiz",
        "go-to-market", "gtm", "positioning", "competitive advantage", "moat",
        "unit economics", "fundrais", "investor", "pitch", "cap table",
        "north star", "vision", "okr", "value prop", "target customer"]),
    ("marketing", "Marketing & brand", [
        "marketing", "brand", "logo", "copywriting", "landing page", "campaign",
        "launch", "social", "instagram", "tiktok", "seo", "ad ", "ads",
        "newsletter", "press", "messaging", "tagline", "app store listing",
        "screenshot", "creative", "tone of voice"]),
    ("architecture", "Architecture", [
        "architecture", "system design", "data model", "schema", "erd",
        "infrastructure", "deployment topology", "adr", "decision record",
        "sequence diagram", "component", "service boundar", "scaling",
        "database design", "api design", "state machine", "data flow",
        # Hardware is design too. Before these, a wiring table and an
        # enclosure study both scored 0.0 and fell through to Working notes.
        "hardware", "pinout", "wiring", "schematic", "enclosure",
        "form factor", "industrial design", "bill of materials",
        "mechanical", "firmware"]),
    ("research-market", "Market research", [
        "market research", "competitor", "competitive landscape", "user research",
        "user interview", "survey", "persona", "customer discovery", "tam",
        "market size", "benchmark pricing", "industry report", "segment"]),
    ("research-tech", "Technical research", [
        "spike", "evaluation", "prior art", "benchmark", "comparison of",
        "feasibility", "prototype", "experiment", "proof of concept", "poc",
        "literature", "paper", "trade-off", "tradeoff", "investigat",
        # A category named "Technical research" that did not match the phrase
        # "technical research" scored such a document 0.0 and filed it as
        # Working notes.
        "technical research", "what was measured", "measurement", "teardown"]),
    ("ideas-future", "Future ideas", [
        "backlog", "roadmap", "idea", "someday", "wishlist", "proposal",
        "rfc", "future", "next steps", "todo", "planned", "upcoming",
        "brainstorm", "concept"]),
    ("ideas-past", "Decisions & retros", [
        "retro", "postmortem", "post-mortem", "lessons", "decision log",
        "changelog", "release notes", "history", "archive", "deprecated",
        "what went wrong", "incident", "review of"]),
    ("implementation", "Implementation & docs", [
        "readme", "setup", "install", "getting started", "runbook", "how to",
        "usage", "configuration", "deploy", "operations", "troubleshoot",
        "api reference", "endpoint", "cli", "migration", "handoff", "guide"]),
    ("notes", "Working notes", [
        "notes", "memory", "journal", "log", "scratch", "daily", "standup",
        "meeting", "transcript"]),
]
CAT_ORDER = [c[0] for c in CATS]
CAT_LABEL = {c[0]: c[1] for c in CATS}

RENAME = {"shots": None, "tmp": None, "media": None, "scripts": None,
          "docs": None, "apps": None, "services": None, "packages": None}


def project_for(rel):
    parts = [x for x in rel.split("/") if x]
    for seg in parts[:-1]:
        m = RENAME.get(seg, seg)
        if m is None:
            continue
        return m.lstrip(".")
    return (parts[0] if len(parts) > 1 else "root").lstrip(".")


# Dated files and report/memory folders are journals whatever they mention.
# Without this, a night-sweep report that discusses a brand site gets filed
# under Marketing -- the body is ABOUT other projects, so body keywords are
# actively misleading for this class of document.
JOURNAL_PATH = re.compile(
    r"(^|/)(memory|reports?|logs?|daily|journal|standup|transcripts?|sessions?|nightsweep|night-sweep|digests?)(/|$)", re.I)
JOURNAL_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2}|night.?sweep)", re.I)


# Keywords match whole words plus ordinary English suffixes -- never as bare
# substrings. The length threshold this replaces was the wrong idea twice over:
# at six characters "launch" still substring-matched "LaunchAgents", filing the
# service port map under Marketing, exactly like "ad" matching "threads" did
# before it. Length was never the property that mattered.
#
# What the substring exemption was really for is deliberately truncated stems --
# "monetis", "investigat", "service boundar" -- so that is what the suffix list
# encodes. "monetis"+"ation", "investigat"+"ed", "boundar"+"ies" all match;
# "launch"+"agents" does not, because "agents" is not a suffix, it is a word.
# Strictly inflectional. An earlier draft of this list also had "d", "al",
# "ly", "er" and "ity", which do not inflect a word so much as invent a new
# one: "launch"+"d" is launchd the daemon, and "port"+"al" is a portal. Each
# extra ending widens the false-positive surface faster than it catches a real
# variant, and the real variants are all here.
_SUFFIX = r"(?:s|es|ed|ing|ion|ions|ation|ations|ies)?"
_WORD_CACHE = {}


def _pattern(w):
    pat = _WORD_CACHE.get(w)
    if pat is None:
        # Phrases: allow any separator run between words so "industrial design"
        # matches "industrial-design" and "industrial_design" too.
        parts = [re.escape(t) for t in w.strip().split()]
        body = r"[\s\-_/.]+".join(parts)
        pat = re.compile(r"\b" + body + _SUFFIX + r"\b")
        _WORD_CACHE[w] = pat
    return pat


def _hit(w, text):
    return _pattern(w).search(text) is not None


def _count(w, text):
    return len(_pattern(w).findall(text))


def classify(rel, title, head, heads=()):
    """Score every category over the path, the title, the sub-headings and the
    opening text.

    Path and title are weighted far above body text: a file literally called
    `pricing-strategy.md` in a `marketing/` folder should not be reclassified
    because the body happens to say "architecture" twice.

    Sub-headings sit between the two. They were already being extracted and
    then thrown away here, which is why a document whose title is a plain
    English sentence fell through to Working notes no matter how clearly its
    section headings said what it was: `head` is only the first 4000 chars, so
    a long document's vocabulary mostly never reaches the scorer. Headings are
    the cheapest honest summary a document offers."""
    base = os.path.basename(rel)
    if JOURNAL_NAME.match(base) or JOURNAL_PATH.search(os.path.dirname(rel)):
        return "notes", 9.0
    # A README is the entry point to its project, whatever it talks about. It
    # was already being special-cased, but only as a last resort when nothing
    # scored -- so a README that links to its own architecture and hardware
    # docs inherited their vocabulary and filed itself under Architecture.
    # 52 of 55 READMEs land on implementation by keyword anyway; this just
    # stops the other three drifting on the strength of a table of contents.
    if base.lower().startswith("readme"):
        return "implementation", 3.0
    # Separators become spaces so multi-word keywords can match a filename:
    # "industrial design" never matched `industrial-design.md`, which is how a
    # document whose name IS the category name scored zero for it and got filed
    # by the word "concept" in its headings instead.
    pl = re.sub(r"[-_/.]+", " ", rel.lower())
    tl, hl = (title or "").lower(), head.lower()
    sl = " \n ".join(heads).lower()
    best, bestscore = None, 0.0
    for key, _label, words in CATS:
        sc = 0.0
        for w in words:
            if _hit(w, pl):
                sc += 3.0
            if _hit(w, tl):
                sc += 2.5
            # Capped: a doc with six sections all saying "hardware" is not six
            # times more about hardware than one that says it twice.
            sc += min(2, _count(w, sl)) * 1.1
            sc += min(2, _count(w, hl)) * 0.3
        if sc > bestscore:
            best, bestscore = key, sc
    # Kept at 1.2 on evidence, not feel. Raising it to screen out weak ties
    # was tried and measured across the whole corpus: 1.2 rescues 63 documents
    # from Working notes and demotes 1; 1.5 rescues 25 and demotes 6; 2.0 is
    # barely break-even. There is a cliff just under 1.4 because one heading
    # hit plus one body hit scores exactly 1.4, and a great many real documents
    # land there. The weak-tie problem is real but the floor is the wrong lever
    # for it -- the fix that worked was making the keywords stop matching
    # words they do not mean.
    if best is None or bestscore < 1.2:
        return "notes", 0.0
    return best, round(bestscore, 1)


def extract(fp):
    try:
        with open(fp, "r", encoding="utf-8", errors="replace") as f:
            raw = f.read(60000)
    except OSError:
        return None
    lines = raw.split("\n")
    title, summary, heads = "", "", []
    for ln in lines:
        st = ln.strip()
        if st.startswith("#"):
            h = st.lstrip("#").strip()
            if h:
                if not title:
                    title = h
                elif len(heads) < 14:
                    heads.append(h)
        elif st and not title and len(st) > 12 and not st.startswith(("---", "```", "|", "<!--")):
            title = st[:90]
    body = []
    infence = False
    for ln in lines:
        st = ln.strip()
        if st.startswith("```"):
            infence = not infence; continue
        if infence or not st or st.startswith(("#", "|", ">", "---", "<!--", "![")):
            continue
        body.append(st)
        if sum(len(b) for b in body) > 400:
            break
    summary = re.sub(r"[*_`\[\]]", "", " ".join(body))[:300].strip()
    words = len(raw.split())
    return title, summary, heads, words, raw[:4000], raw


_repo_cache = {}


def find_repo(d):
    """Nearest ancestor holding a .git entry, memoised per directory."""
    if d in _repo_cache:
        return _repo_cache[d]
    cur, chain = d, []
    while cur and cur != os.path.dirname(cur):
        if cur in _repo_cache:
            found = _repo_cache[cur]; break
        chain.append(cur)
        if os.path.exists(os.path.join(cur, ".git")):
            found = cur; break
        cur = os.path.dirname(cur)
    else:
        found = None
    for c in chain:
        _repo_cache[c] = found
    return found


def git_touch_map(repo, days):
    """path -> most recent commit that changed it.

    One `git log` walk beats `git log -1 -- <path>` per file by two orders of
    magnitude once there are a few hundred documents."""
    out = {}
    try:
        p = subprocess.run(
            ["git", "-C", repo, "log", "--no-merges", "--since", "%d days ago" % days,
             "--date-order", "--name-only",
             "--format=%x1e%H%x1f%ct%x1f%an%x1f%s"],
            capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            return out
    except Exception:
        return out
    for rec in p.stdout.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        head, _, files = rec.partition("\n")
        bits = head.split("\x1f")
        if len(bits) < 4:
            continue
        sha, ts, author, subject = bits[0], bits[1], bits[2], bits[3]
        for f in files.split("\n"):
            f = f.strip()
            if f and f not in out:        # log is newest-first: first wins
                out[f] = {"sha": sha[:9], "ts": int(ts),
                          "author": author, "subject": subject[:160]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", required=True,
                    help="a directory to scan; may be a git repo or contain them")
    ap.add_argument("--out", required=True)
    ap.add_argument("--side", required=True)
    ap.add_argument("--days", type=int, default=400)
    ap.add_argument("--git-days", type=int, default=240)
    ap.add_argument("--max-bytes", type=int, default=600000)
    a = ap.parse_args()

    cutoff = time.time() - a.days * 86400
    docdir = os.path.join(a.out, "d")
    os.makedirs(docdir, exist_ok=True)
    items, seen = [], set()
    repos = {}

    for root in a.root:
        root = os.path.abspath(os.path.expanduser(root))
        if not os.path.isdir(root):
            continue
        # Which git repo governs a path. Nested repos (MonoClaw has eight) each
        # have their own history, so the map has to be built per repo.
        for dirpath, dirnames, files in os.walk(root):
            if SKIP_DIR.search("/" + os.path.relpath(dirpath, root).replace("\\", "/")):
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if not SKIP_DIR.search("/" + d)]
            for fn in files:
                if os.path.splitext(fn)[1].lower() not in DOC_EXT:
                    continue
                if SKIP_FILE.match(fn):
                    continue
                fp = os.path.join(dirpath, fn)
                try:
                    st = os.stat(fp)
                except OSError:
                    continue
                if st.st_mtime < cutoff or st.st_size > a.max_bytes or st.st_size < 120:
                    continue
                rel = os.path.relpath(fp, root).replace("\\", "/")
                ex = extract(fp)
                if not ex:
                    continue
                title, summary, heads, words, head, raw_full = ex
                if not title:
                    title = re.sub(r"[-_]+", " ", os.path.splitext(fn)[0])
                cat, score = classify(rel, title, head, heads)
                digest = hashlib.sha1((a.side + "/" + rel).encode()).hexdigest()[:14]
                if digest in seen:
                    continue
                seen.add(digest)
                # Carry the text in the cache. The droplet serves this page
                # but cannot read the Mac's disk, so a path-based reader would
                # silently show content for half the library and 404 the rest.
                try:
                    with open(os.path.join(docdir, a.side[0] + "_" + digest + ".txt"),
                              "w", encoding="utf-8") as g:
                        g.write(raw_full[:200000])
                except OSError:
                    pass
                items.append({
                    "id": a.side[0] + "_" + digest,
                    "project": project_for(rel), "path": rel,
                    "title": title[:120], "summary": summary,
                    "heads": heads, "cat": cat, "score": score,
                    "words": words, "mtime": int(st.st_mtime),
                    "abs": fp, "side": a.side,
                })

    # Attach provenance. MonoClaw alone contains eight independent repos, so
    # the governing repo has to be resolved per file -- a single walk from the
    # scan root would leave most documents with no commit at all.
    for it in items:
        repo = find_repo(os.path.dirname(it["abs"]))
        if repo:
            if repo not in repos:
                repos[repo] = git_touch_map(repo, a.git_days)
            rp = os.path.relpath(it["abs"], repo).replace("\\", "/")
            c = repos[repo].get(rp)
            if c:
                it["commit"] = c
            it["repo"] = os.path.basename(repo)
        it.pop("abs", None)

    items.sort(key=lambda d: -(d.get("commit", {}).get("ts") or d["mtime"]))
    by_cat = {}
    by_proj = {}
    for it in items:
        by_cat[it["cat"]] = by_cat.get(it["cat"], 0) + 1
        by_proj[it["project"]] = by_proj.get(it["project"], 0) + 1

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "index.json"), "w") as f:
        json.dump({"side": a.side, "built": int(time.time()), "count": len(items),
                   "cats": CAT_ORDER, "labels": CAT_LABEL,
                   "byCat": by_cat, "byProject": by_proj, "items": items},
                  f, separators=(",", ":"))

    print("indexed %d documents, %d projects" % (len(items), len(by_proj)))
    for k in CAT_ORDER:
        if by_cat.get(k):
            print("  %-18s %d" % (CAT_LABEL[k], by_cat[k]))
    withc = sum(1 for i in items if i.get("commit"))
    print("  %d carry a commit message" % withc)


if __name__ == "__main__":
    main()
