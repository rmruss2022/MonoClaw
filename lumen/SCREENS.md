# Realized — App Screens Index

A map of every screen in the Realized / Lumen app and how they flow into one
another (parent → child). The app is a single-page client (`PAGE` in
`server.py`); screens are JS render functions, not real routes. "Navigation" =
calling the next `render*()` and swapping `#app`'s innerHTML.

Two routers drive everything:

- **Top-level tabs** — `go(tab)` sets the global `TAB` and dispatches to a
  tab's root render function. Bottom nav: **Meditate · Journeys · Community ·
  Journal · You**. (`collect`, `map`, `leagues` are reachable but not pinned
  to the bar.)
- **Journal sub-router** — inside the Journal tab, `renderJournal()` branches
  on the `jScreen` state var to one of the journal sub-screens.

Legend: `→` navigates to · `⇄` swipe/carousel · `↻` returns to · `🔒` premium gate.

---

## 0. Boot & entry (gates before the app)

```
boot()
 ├─ no session ───────────────→ localStorage lumen_onb_done?
 │                               ├─ no  → renderOnboarding()  (multi-step: intents, frequency,
 │                               │          duration, time, level → renderOnboardOffer 🔒)
 │                               │          └─ "I have an account" → renderAuth()
 │                               └─ yes → renderAuth()  (sign in / sign up)
 │                                          └─ password reset → renderReset()
 ├─ ME.onboarded === false ───→ renderOnboarding()
 └─ signed in & onboarded ────→ go('meditate')   ← default tab
```

- **renderOnboarding** → **renderOnboardOffer** (🔒 premium pitch) → first tab.
- **renderAuth** ⇄ **renderReset** (forgot password).

---

## 1. Top-level tabs  (`go(tab)` → root render)

```
        ┌───────────── bottom nav ─────────────┐
   Meditate   Journeys   Community   Journal   You
      │          │           │          │       │
 renderMeditate renderLessons renderCommunity renderJournal renderProfile
```

| Tab | Root render | Pledge/gate | Children |
|-----|-------------|-------------|----------|
| Meditate | `renderMeditate` | `renderMeditatePledge` (first use) | live meditation session, soundscape/duration pickers, daily challenge, horoscope, group sit |
| Journeys | `renderLessons` | — | `renderJourney(key)` |
| Community | `renderCommunity` | — | share composer overlay, season intro |
| Journal | `renderJournal` | `renderJournalWelcome` (first use) | journal sub-router (§3) |
| You | `renderProfile` | — | collection / altar / shop (§4) |

Also reachable (not pinned): **Map** `renderMap`, **Leagues**
`renderLeagues → renderLeagueView / renderGlobalView`, **Collection**
`renderCollection`.

---

## 2. Meditate & Journeys

```
renderMeditate (Meditate tab)
 ├─ (first use) renderMeditatePledge → renderMeditate
 ├─ pick duration (5/10/20/30) + soundscape → live breathing session
 ├─ daily challenge · horoscope · group sit cards
 └─ session complete → light drop + Light/XP, streak, league move

renderLessons (Journeys tab)
 └─ tap a track card → renderJourney(key)   (a guided multi-lesson journey)
```

---

## 3. Journal tab — `renderJournal()` sub-router (`jScreen`)

`renderJournal()` first enforces two gates, then dispatches on `jScreen`:

1. `renderJournalWelcome()` if the journal pledge isn't accepted.
2. `renderPremiumGate(...)` 🔒 when a free user opens a locked `compose`/
   `plessons` (Season, or any Deep pillar other than the free pillar).

```
renderJournalHome()  ← default (jScreen=null/home)
 │   three "doors": Deep · Daily · Season, + Life OS / pillars links, + community feed
 │
 ├─ door "deep"  → jScreen='compose'  renderJournalCompose()  (deep letter)
 ├─ door "daily" → jScreen='compose'  renderJournalCompose()  (daily letter)
 ├─ door "season"→ jScreen='seasonintro' → season flow (below)
 │
 ├─ Life OS / pillars link → jScreen='pillars'  renderLifeOS()
 │                              └─ renderPillarsSection()
 │
 ├─ 5-Year Plan link       → jScreen='plan'     renderFivePlan()
 │                              └─ "Walk this pillar" → jScreen='trees' (skill tree) ★
 │
 ├─ a pillar card          → jScreen='trees'    renderPillarTrees()   ★ SKILL TREE
 │                              └─ (legacy flat list: jScreen='plessons' renderPillarLessons)
 │
 └─ season flow:
      seasonintro  renderSeasonIntro
        → seasonmap   renderSeasonMap
        → seasonjourney renderSeasonJourney
        → seasonentry renderSeasonEntry
        → seasonstage renderSeasonStage
        → compose     renderJournalCompose
```

### 3a. ★ Skill tree — `renderPillarTrees()`  (jScreen='trees')

The pillar skill-tree view. A horizontal **carousel** of all 8 pillars; each
slide is one pillar's tree built from live `/api/pillar` data.

```
renderPillarTrees()   ⇄ swipe between the 8 pillar trees (paging dots)
 │   per slide: header (eyebrow · name · arc) + vertical skill tree + progress bar
 │   dark vines snake bottom→top; completed chapters glow, their connecting
 │   vine segments light white; the "next" chapter is a filled live orb;
 │   later chapters are locked.
 │
 └─ tap an unlocked node → sets journalPillar + journalChapter, journalMode='deep'
                           → jScreen='compose'  renderJournalCompose()
```

Entry points into the skill tree (`_skStart` = which pillar to open on):
- a pillar card on **renderJournalHome**
- **renderFivePlan** → "Walk this pillar"
- the "back to pillars" control inside **renderJournalCompose** ↻ returns here

### 3b. Compose — `renderJournalCompose()`  (jScreen='compose')

Full-screen writing surface (bottom nav hidden). Shared by all three modes
(`journalMode` = deep / daily / season). Back control returns to the mode's
parent (skill tree for deep, home for daily, season map for season).

---

## 4. You (Profile) & the collection

```
renderProfile (You tab)
 │   level, streak, stats, achievements, home location
 ├─ → renderCollection()   the owned-items grid
 │       ├─ → renderAltar()       arrange your altar
 │       ├─ → renderItems()       browse items
 │       ├─ → renderCompanions()  companions
 │       ├─ → renderShop()        shop
 │       └─ → renderArtifacts()   artifact stories → reserve (NFT)
 └─ settings: delete account, premium, notifications
```

---

## 5. Full flow diagram (compressed)

```
boot
 ├─ onboarding → offer 🔒 ┐
 ├─ auth ⇄ reset ─────────┤
 └────────────────────────┴→ APP (tabs) ──────────────────────────────┐
                                                                       │
  Meditate ──pledge?──→ session                                        │
  Journeys ──→ Journey(track)                                          │
  Community ─→ share / season intro                                    │
  You ──→ Collection → Altar / Items / Companions / Shop / Artifacts   │
  Journal ─pledge?→ Home ──┬─ Deep   → Compose                         │
                           ├─ Daily  → Compose                         │
                           ├─ Season → intro→map→journey→entry→stage→Compose
                           ├─ Life OS (pillars)                        │
                           ├─ 5-Year Plan ─"walk"→ Skill Tree ★        │
                           └─ pillar card ─→ Skill Tree ★ ⇄ (8 trees)  │
                                              └ node → Compose ────────┘
```

---

## Source map

| Screen | Function | `server.py` ~line |
|--------|----------|-------------------|
| Boot | `boot` | 4908 |
| Tab dispatch | `go(tab)` | 4997 |
| Auth / Reset | `renderAuth` / `renderReset` | 5003 / 5042 |
| Onboarding / Offer | `renderOnboarding` / `renderOnboardOffer` | 5276 / 5400 |
| Meditate (+pledge) | `renderMeditate` / `renderMeditatePledge` | 5752 / 5621 |
| Journeys | `renderLessons` / `renderJourney` | 5838 / 5887 |
| Map / Leagues | `renderMap` / `renderLeagues` (+`LeagueView`/`GlobalView`) | 6774 / 6927 |
| Community | `renderCommunity` | 7704 |
| Season flow | `renderSeasonIntro/Map/Journey/Entry/Stage` | 7798–7973 |
| Journal router | `renderJournal` | 8020 |
| Journal home | `renderJournalHome` | 8050 |
| Journal welcome / premium gate | `renderJournalWelcome` / `renderPremiumGate` | 7609 / 7647 |
| Pillar lessons (legacy flat) | `renderPillarLessons` | 8124 |
| **Skill tree ★** | **`renderPillarTrees`** | **8233** |
| 5-Year Plan | `renderFivePlan` | 8280 |
| Life OS / pillars | `renderLifeOS` / `renderPillarsSection` | 8489 / 8543 |
| Compose | `renderJournalCompose` | 8353 |
| Profile | `renderProfile` | 8717 |
| Collection & co. | `renderCollection/Altar/Items/Companions/Shop/Artifacts` | 8873–9023 |

> Line numbers drift as `server.py` changes; grep `function render…` to refresh.
> This index is surfaced in the Dash **Library** (portfolio) doc hub on its
> next atlas reindex.
