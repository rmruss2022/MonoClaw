# How openhome picks music

There is no recommendation engine here, and that is deliberate. openhome does
not model taste, score tracks or train anything. It does one thing: turns a
sentence into a queue, using a language model for the part that is genuinely
language and Spotify for the part that is genuinely a catalogue.

## The two questions

Every music request is one of two things, and almost all the behaviour follows
from telling them apart:

| | Example | What it needs |
|---|---|---|
| A **title** | "play Let It Happen" | Find this exact thing |
| A **taste** | "something moody for a late night" | Invent a set that feels like this |

Spotify search answers both *literally*. Given a taste it matches the words
against song **titles**, which is why asking for a vibe used to return one
oddly-named track. There was a gate in front of the playlist branch
(`wantsPlaylist`) but it was a hand-maintained list of genre words, so any
taste phrased in words nobody had added fell straight through it.

The test is now **measured, not listed**:

> If the best search result's own name is essentially what was asked for, it
> was a title. If nothing in the catalogue is actually *called* this, it was
> a taste.

A list of genres needs feeding forever. A comparison does not.

## The taste path

`services/hub/src/curator.ts`, two stages.

**1. Propose** — one call to Gemini (`gemini-flash-latest`, JSON mode). It is
asked for exactly four *distinct* listening options, each returning a label, a
one-line reason, and — the important field — **a Spotify search query**. The
model never names tracks. Models hallucinate songs; they are good at phrasing
what a vibe is called. So it writes the query, and the catalogue decides what
exists.

**2. Resolve** — each proposed query goes to Spotify search, up to 25 tracks
per mix, with a retry that widens to the mix's label if the query was too
narrow, and an immediate bail-out if Spotify is rate-limiting (retrying a 429
only deepens it). Four mixes of 25 is up to 100 real, playable URIs.

All of them are queued as one set. 100 is also Spotify's hard limit for URIs
in a single play call, so the queue is capped there — four mixes of 25 lands
exactly on it, and one extra track from any future tuning would turn a working
queue into a 400.

## What the model is told

Two signals, labelled as two different things so they are not averaged into
mush:

- **Long-term habit** — `/me/top/tracks`, `time_range=medium_term`. That is
  roughly **six months**. It describes a habit, not a mood.
- **Recent requests** — the last 12 things actually searched or asked for,
  newest first, with an explicit instruction that these are current and the
  habit above is not.

The second one did not exist until the question "how do we create this
playlist based on my recent requests" was asked, and the honest answer was: we
don't. Spotify's six-month window was the only taste input, so someone who had
played indie all year but spent this week asking for dark techno was being
curated for the year. The one signal that was actually current was the one
signal nobody kept.

`curator-requests.json` is deliberately boring — the last 40 query strings and
their timestamps, newest first, de-duplicated. No listening counts, no scores,
no profile. Just the words used, because words are what a language model can
act on. Two-character fragments are ignored (those are keystrokes from a
search-as-you-type box, not requests) and a string that is merely a prefix of
a newer one within two minutes is dropped, so typing "dark", "dark te", "dark
techno" records one intention rather than three.

## Caching, and why the key is strange

Mixes are cached on disk for six hours, because generating one costs a model
call plus four searches and nobody needs a different answer every thirty
seconds.

The cache key is `mood#fingerprint-of-recent-requests`. Keying on the mood
alone would have made the whole recent-requests feature invisible: the same
mood string would keep serving a set generated before this week's asking
existed. Including a fingerprint means new requests produce a new key and
therefore a fresh mix, while unchanged state still hits the cache.

## Degrading honestly

Without a Gemini key the curator returns four **hardcoded** fallback mixes —
Focus Flow, Golden Hour, Kitchen Dance, Late Night — which ignore the mood
completely. That is fine as a last resort and dangerous as a silent one, so
the agent's taste branch is guarded on `curator.enabled()`. A hub with no key
falls back to ordinary search rather than confidently playing "Kitchen Dance"
at someone who asked for something moody.

The same principle covers Spotify being unreachable, rate-limited, or having
no active device: say so, or do the simpler thing, but never present a
confident answer that was actually a shrug.

## Where each piece lives

| Piece | File |
|---|---|
| Propose + resolve + cache + request memory | `services/hub/src/curator.ts` |
| Title-vs-taste test, queueing, voice ops | `services/hub/src/voiceagent.ts` |
| Spotify API, device picking, 100-uri play | `services/hub/src/spotify.ts` |
| `/audio/curator`, `/audio/spotify/search` | `services/hub/src/index.ts` |
| Mixes + search UI | `apps/app/music.html` |
| Mixes + search UI (iOS) | `apps/mobile/src/screens/MusicScreen.tsx` |

## Known rough edges

- **Spotify needs an active device.** All three of the registered devices can
  report `is_active: null` at once, and a play call then fails with a bare
  404 "Not found." The hub picks a device, but a cold list still 404s. That
  error deserves a hint that says what to do about it.
- **Four mixes, one queue.** They are concatenated, not interleaved, so the
  first 25 tracks are all one mix. Shuffling across mixes would make the set
  feel more varied earlier.
- **Nothing learns.** A skipped track teaches the system nothing. Recording
  skips would be the first real feedback signal, and the first point at which
  calling this a recommender would be honest.
