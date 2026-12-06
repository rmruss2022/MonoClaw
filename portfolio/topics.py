#!/usr/bin/env python3
"""Topics: what is actually being built, as opposed to what kind of work it is.

The category index answers "is this a fix, a perf change, UI work" -- a fixed
taxonomy, and a useful one, but it describes the *activity*. The question "what
are we building right now" has no fixed taxonomy at all: the answer is journal
prompts one week and a meadow shader the next, and any list written in advance
is wrong by Thursday.

So topics are derived from the feature text. Two stages, because one is not
enough:

  SEED    Frequent-phrase mining finds the handful of phrases that genuinely
          recur inside a project and are rare across the corpus. The winning
          phrase is also the topic's name, which is why this beats starting
          from a vector clustering -- the cluster arrives already labelled
          instead of needing a naming pass, the part most likely to produce
          nonsense.

  ASSIGN  Every feature is then placed on the nearest seed by IDF-weighted
          cosine against the seed's centroid, and the centroids are refined
          once. Exact phrase matching alone left more than half of each
          project in a leftovers bucket, which makes the view lie: a topic
          board where "One-offs" is the biggest tower has not organised
          anything.

IDF is computed over features as documents, not projects as documents. With a
dozen projects the project-level frequency has almost no dynamic range, and
generic words like "project" or "page" survive it; over a thousand feature
lines the same words are correctly flattened, with no hand-written stop list
doing the work.
"""
import math
import re
import time

TOPIC_STOP = set('''
a an the and or but of to in on at for with without from by as is are was were
be been being it its this that these those there here then than so if when
while into onto over under up down out off again more most less least very
just only also not no nor do does did done doing can could should would will
shall may might must
i we you they he she them us our your their my me him her
make makes making made use uses using used give gives giving given let lets
letting keep keeps kept take takes took get gets getting got put puts putting
new old now better best good great nice real actual same other another
thing things stuff way ways bit lot much many few first last next prev
previous one two three four five six seven eight nine ten
via per each every all any some none both either neither what which who whom
'''.split())

# Words that name the act of engineering rather than its subject. "fix the
# meadow" is about the meadow. These are not removed -- removing them would
# break phrases like "build fix" -- only discounted as topic *names*.
TOPIC_WEAK = set('''
code file files line lines commit commits repo repos branch branches version
build builds run runs script scripts test tests change changes refactor
rewrite cleanup support handle handling proper properly correctly instead
rather still actually really finally add adds adding added fix fixes fixing
fixed update updates updating updated show shows showing shown work works
working worked stop stops stopping stopped
thing feature features part parts bug bugs issue issues page pages
'''.split())

# Tokens below the length floor that still carry meaning.
TOPIC_SHORT_OK = set('ui ux ai 3d db io js ts go api llm tts css ssh dns cli gpu cpu'.split())

_TOK = re.compile(r"[a-z0-9][a-z0-9+#._/]*")

HALF_LIFE_DAYS = 7.0
HOT_DAYS = 3.0
MAX_TOPICS = 7
MIN_SEED = 2             # a phrase said once is an event, not a topic
JOIN_FLOOR = 0.10        # below this a feature really is a one-off
MERGE_COS = 0.55         # two seeds this close are one topic said two ways
# Commit scopes ("city: time-of-day sky") are a topic signal a human already
# wrote down, and they are present on effectively every commit. They are fed
# into the similarity vectors but NOT into the candidate names: as gravity
# they pull "grass" and "sky" together through `city:` even though those two
# lines share no word, while the topic still gets named in the words that
# describe it rather than in the area it happened in.
# 0.5 was chosen by sweep, not by taste: below it half of each project falls
# into leftovers, and by 0.9 the scope has become the only axis and every
# cluster is just "everything tagged city:" wearing a phrase for a hat.
SCOPE_W = 0.5
_SCOPE_SPLIT = re.compile(r'[/+,]')
# When no mined phrase covers much of a cluster, the area it happened in is a
# more honest name than the loudest detail in it.
THIN_LABEL_COV = 0.42
SCOPE_MAJORITY = 0.6


def _tokens(text):
    """(normalised, surface) pairs. Surface is kept so a topic can be named in
    the words that were written rather than in stems."""
    out = []
    for m in _TOK.finditer(text.lower()):
        w = m.group(0).strip('._/')
        if not w or w in TOPIC_STOP:
            continue
        if len(w) < 3 and w not in TOPIC_SHORT_OK:
            continue
        out.append((w, text[m.start():m.end()]))
    return out


def _stemmer(vocab):
    """Plural folding that only fires when the singular is attested.

    Blind `rstrip('s')` turns "atlas" into "atla" and "css" into "cs". Folding
    only when the stripped form appears somewhere in the corpus keeps
    towers/tower together and leaves atlas alone, with no word list to curate.
    """
    seen = set(vocab)
    table = {}
    for w in seen:
        if len(w) > 3 and w.endswith('s') and not w.endswith(('ss', 'us', 'is')):
            root = w[:-1]
            if root.endswith('e') and root[:-1] in seen:
                root = root[:-1]
            if root in seen:
                table[w] = root
    return table


def _phrases(pairs, stem):
    """Unigrams plus adjacent bigrams.

    Bigrams only from tokens adjacent in the original text: a bigram spanning
    a dropped stopword ("sky of the city" -> "sky city") is not a phrase anyone
    wrote, and reads like one in a label.
    """
    norms = [stem.get(w, w) for w, _ in pairs]
    surfs = [s for _, s in pairs]
    out = [(n, surfs[i], 1) for i, n in enumerate(norms)]
    for i in range(len(norms) - 1):
        out.append((norms[i] + ' ' + norms[i + 1], surfs[i] + ' ' + surfs[i + 1], 2))
    return out


def _recency(when, now):
    if not when:
        return 0.15
    return 0.5 ** (max(0.0, (now - when) / 86400.0) / HALF_LIFE_DAYS)


def _scope_tokens(scope):
    out = []
    for part in _SCOPE_SPLIT.split((scope or '').lower()):
        part = part.strip()
        if len(part) >= 3 or part in TOPIC_SHORT_OK:
            out.append(part)
    return out


def _norm(vec):
    mag = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return dict((k, v / mag) for k, v in vec.items())


def _cos(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(k, 0.0) for k, v in a.items())


def _centroid(vecs):
    acc = {}
    for v in vecs:
        for k, val in v.items():
            acc[k] = acc.get(k, 0.0) + val
    return _norm(acc)


def build_topics(projects, now=None, max_topics=MAX_TOPICS):
    """Attach a `topics` list to every project in `projects` (mutates in place).

    `projects` is the dict built by _build_features: name -> {features: [...]}
    with each feature carrying text / cat / sha / when / files.
    """
    now = now or time.time()

    # --- pass 1: tokenise the whole corpus before any decision is made ------
    raw, vocab = {}, []
    for name, p in projects.items():
        toks = [_tokens(f.get('text') or '') for f in (p.get('features') or [])]
        raw[name] = toks
        for t in toks:
            vocab.extend(w for w, _ in t)
    stem = _stemmer(vocab)

    docs = {}                     # project -> [ {phrase: (surface, size)} ]
    feat_df = {}                  # phrase -> how many features contain it
    proj_df = {}                  # phrase -> how many projects contain it
    nfeat = 0
    for name, p in projects.items():
        dl = []
        for pairs in raw[name]:
            seen = {}
            for n, s, size in _phrases(pairs, stem):
                seen.setdefault(n, (s, size))
            dl.append(seen)
            nfeat += 1
            for n in seen:
                feat_df[n] = feat_df.get(n, 0) + 1
        docs[name] = dl
        for n in set().union(*[set(d) for d in dl]) if dl else set():
            proj_df[n] = proj_df.get(n, 0) + 1
    nfeat = max(1, nfeat)
    nproj = max(1, len(projects))

    def idf(n):
        return math.log(nfeat / (1.0 + feat_df.get(n, 0)))

    for name, p in projects.items():
        feats = p.get('features') or []
        dl = docs[name]
        if not feats:
            p['topics'] = []
            continue

        # Feature vectors: unigrams only. Bigrams are for naming; including
        # them in the vector double-counts their halves and makes everything
        # look similar to everything.
        vecs = []
        for i, d in enumerate(dl):
            v = {}
            for n in d:
                if ' ' in n:
                    continue
                v[n] = max(0.0, idf(n))
            for s in _scope_tokens(feats[i].get('scope')):
                v[s] = max(v.get(s, 0.0), max(0.35, idf(s)) * SCOPE_W)
            vecs.append(_norm(v))

        # --- SEED ----------------------------------------------------------
        cand = {}
        for i, d in enumerate(dl):
            for n, (surf, size) in d.items():
                c = cand.setdefault(n, {'idx': [], 'surf': {}, 'size': size})
                c['idx'].append(i)
                c['surf'][surf] = c['surf'].get(surf, 0) + 1

        scored = []
        for n, c in cand.items():
            if len(c['idx']) < MIN_SEED:
                continue
            words = n.split()
            weak = sum(1 for w in words if w in TOPIC_WEAK) / float(len(words))
            spread = 1.0 - 0.45 * ((proj_df.get(n, 1) - 1) / float(max(1, nproj - 1)))
            inf = sum(idf(w) for w in words) / len(words)
            rec = sum(_recency(feats[i].get('when'), now) for i in c['idx']) / len(c['idx'])
            score = (len(c['idx']) ** 0.85
                     * max(0.2, inf)
                     * (1.65 if c['size'] == 2 else 1.0)
                     * (1.0 - 0.6 * weak)
                     * spread
                     * (0.3 + rec))
            scored.append((score, n, c))
        scored.sort(key=lambda x: (-x[0], x[1]))

        seeds = []
        taken = set()
        for score, n, c in scored:
            if len(seeds) >= max_topics:
                break
            fresh = [i for i in c['idx'] if i not in taken]
            # A phrase whose features are already spoken for by a stronger
            # phrase is the same topic restated ("sky" after "time-of-day
            # sky"), so it needs its own evidence to earn a tower.
            if len(fresh) < MIN_SEED:
                continue
            surf = max(c['surf'].items(), key=lambda kv: (kv[1], -len(kv[0])))[0]
            seeds.append({'key': n, 'label': surf, 'members': list(c['idx'])})
            taken.update(c['idx'])

        if not seeds:
            seeds = [{'key': '__all', 'label': 'Recent work',
                      'members': list(range(len(feats)))}]

        cents = [_centroid([vecs[i] for i in s['members']]) for s in seeds]

        # Merge seeds that are the same topic said two ways. Done on centroids
        # rather than on the phrases, because "tap" and "double tap" are near
        # in meaning and far apart as strings.
        merged = True
        while merged and len(seeds) > 1:
            merged = False
            for a in range(len(seeds)):
                for b in range(a + 1, len(seeds)):
                    if _cos(cents[a], cents[b]) >= MERGE_COS:
                        seeds[a]['members'] = sorted(set(seeds[a]['members'])
                                                     | set(seeds[b]['members']))
                        if len(seeds[b]['key'].split()) > len(seeds[a]['key'].split()):
                            seeds[a]['label'] = seeds[b]['label']
                            seeds[a]['key'] = seeds[b]['key']
                        del seeds[b]
                        cents = [_centroid([vecs[i] for i in s['members']]) for s in seeds]
                        merged = True
                        break
                if merged:
                    break

        # --- ASSIGN --------------------------------------------------------
        # Two rounds. The first places every feature on its nearest centroid;
        # the second repeats it against centroids that have seen the whole
        # project, which is what pulls in the features that share no literal
        # word with the seed phrase.
        assign, spare = {}, []
        for _round in range(2):
            assign, spare = {}, []
            for i in range(len(feats)):
                best, bi = 0.0, -1
                for ti, c in enumerate(cents):
                    s = _cos(vecs[i], c)
                    if s > best:
                        best, bi = s, ti
                if bi >= 0 and best >= JOIN_FLOOR:
                    assign.setdefault(bi, []).append(i)
                else:
                    spare.append(i)
            for ti, s in enumerate(seeds):
                mem = assign.get(ti) or s['members']
                cents[ti] = _centroid([vecs[i] for i in mem])

        # --- RELABEL -------------------------------------------------------
        # The seed phrase named a handful of features; assignment then grew the
        # cluster well past it, and the old name stops describing what is in
        # there -- twenty-two open-home features were being filed under "stop
        # dropping" because that was the phrase that happened to start them.
        # Naming from the final membership is the difference between a topic
        # board and a list of arbitrary phrases.
        def relabel(members, fallback):
            pool = {}
            for i in members:
                for n, (surf, size) in dl[i].items():
                    c = pool.setdefault(n, {'cov': 0, 'surf': {}, 'size': size})
                    c['cov'] += 1
                    c['surf'][surf] = c['surf'].get(surf, 0) + 1
            best, keys = None, []
            for n, c in pool.items():
                words = n.split()
                weak = sum(1 for w in words if w in TOPIC_WEAK) / float(len(words))
                inf = sum(idf(w) for w in words) / len(words)
                cov = c['cov'] / float(len(members))
                spread = 1.0 - 0.45 * ((proj_df.get(n, 1) - 1) / float(max(1, nproj - 1)))
                # Coverage is the point of a name: a phrase in 60% of the
                # cluster describes it, one in 15% is a detail from one line.
                sc = (cov ** 0.8) * max(0.25, inf) * (1.5 if c['size'] == 2 else 1.0) \
                    * (1.0 - 0.75 * weak) * spread
                surf = max(c['surf'].items(), key=lambda kv: (kv[1], -len(kv[0])))[0]
                keys.append((sc, n, surf))
                if best is None or sc > best[0]:
                    best = (sc, n, surf)
            keys.sort(reverse=True)
            if not best:
                return fallback, fallback, []
            # Two phrases read as a subject when one is too thin on its own,
            # but only if the second is not just a word already in the first.
            label = best[2]
            cov_best = pool[best[1]]['cov'] / float(len(members))
            if cov_best < THIN_LABEL_COV:
                sc_count = {}
                for i in members:
                    for s in _scope_tokens(feats[i].get('scope')):
                        sc_count[s] = sc_count.get(s, 0) + 1
                if sc_count:
                    top_scope, cnt = max(sc_count.items(), key=lambda kv: kv[1])
                    if (cnt / float(len(members)) >= SCOPE_MAJORITY
                            and top_scope not in best[1].split()):
                        return top_scope + ' · ' + best[2], best[1], \
                            [top_scope] + [n for _, n, _ in keys[:3]]
            for sc, n, surf in keys[1:5]:
                if sc < best[0] * 0.72:
                    break
                if set(n.split()) & set(best[1].split()):
                    continue
                label = best[2] + ' · ' + surf
                break
            terms = []
            for sc, n, surf in keys:
                if len(terms) >= 4:
                    break
                if any(set(n.split()) & set(t.split()) for t in terms):
                    continue
                terms.append(n)
            return label, best[1], terms

        topics = []
        for ti, s in enumerate(seeds):
            idx = assign.get(ti, [])
            if len(idx) < MIN_SEED:
                spare.extend(idx)
                continue
            label, key, terms = relabel(idx, s['label'])
            topics.append({'key': key, 'label': label, 'terms': terms, 'idx': idx})
        if spare:
            topics.append({'key': '__other', 'label': 'One-offs',
                           'idx': sorted(set(spare)), 'other': True})

        p['topics'] = rank_topics(feats, topics, now)
    return projects


def rank_topics(feats, topics, now=None):
    """Fill in importance, heat and the derived display fields, in place.

    Kept separate and reusable because the LLM indexer produces the *grouping*
    and the *names* and nothing else. Ordering a skyline is arithmetic over
    timestamps and commit spread, and a model asked to also rank would produce
    an order that changes between runs for no reason the data can explain.
    One ranking function, two sources of clusters.

    Importance is not volume: how much work, how recently, spread over how
    many commits and days. Volume alone would float a phrase someone happened
    to type eight times in a single commit.
    """
    now = now or time.time()
    out = []
    for t in topics:
        idx = sorted([i for i in t.get('idx', []) if 0 <= i < len(feats)],
                     key=lambda i: -(feats[i].get('when') or 0))
        if not idx:
            continue
        t = dict(t)
        t['idx'] = idx
        mass = hot = 0.0
        shas, days, files, cats = set(), set(), 0, {}
        for i in idx:
            f = feats[i]
            w = _recency(f.get('when'), now)
            mass += w
            if f.get('when') and (now - f['when']) <= HOT_DAYS * 86400:
                hot += w
            if f.get('sha'):
                shas.add(f['sha'])
            if f.get('when'):
                days.add(int(f['when'] // 86400))
            files += min(40, f.get('files') or 0)
            cats[f.get('cat') or 'ui'] = cats.get(f.get('cat') or 'ui', 0) + 1
        score = (mass
                 * (1.0 + 0.30 * math.log1p(len(shas)))
                 * (1.0 + 0.22 * math.log1p(len(days)))
                 * (1.0 + 0.12 * math.log1p(files / 10.0)))
        if t.get('other'):
            score *= 0.35            # real work, but never the headline
        t['n'] = len(idx)
        t['score'] = round(score, 4)
        t['heat'] = round(hot / mass, 3) if mass else 0.0
        t['last'] = feats[idx[0]].get('when') if idx else 0
        t['shas'] = len(shas)
        t['days'] = len(days)
        t['cats'] = cats
        t['cat'] = max(cats.items(), key=lambda kv: kv[1])[0] if cats else 'ui'
        t['lead'] = feats[idx[0]].get('text') if idx else ''
        out.append(t)
    out.sort(key=lambda t: (t.get('other', False), -t['score']))
    top = max([t['score'] for t in out if not t.get('other')] or [1.0]) or 1.0
    for t in out:
        t['w'] = round(max(0.08, min(1.0, t['score'] / top)), 3)
    return out


if __name__ == '__main__':
    import json
    import sys
    src = sys.argv[1] if len(sys.argv) > 1 else '-'
    d = json.load(sys.stdin if src == '-' else open(src))
    projects = d.get('projects', d)
    build_topics(projects)
    for name, p in sorted(projects.items(), key=lambda kv: -(kv[1].get('last') or 0)):
        ts = p.get('topics') or []
        if not ts:
            continue
        cov = sum(t['n'] for t in ts if not t.get('other'))
        print('\n== %s  (%d features -> %d topics, %d%% covered)'
              % (name, p.get('total', 0), len(ts),
                 round(100.0 * cov / max(1, p.get('total', 1)))))
        for t in ts:
            print('   %-26s n=%-3d score=%6.2f heat=%.2f w=%.2f  %s'
                  % (t['label'][:26], t['n'], t['score'], t['heat'], t['w'], t['lead'][:44]))
