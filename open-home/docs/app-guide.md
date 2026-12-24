# The App

One dashboard for the whole house — on the web at **http://&lt;your‑hub&gt;:4700**
and in the openhome mobile app. Every screen talks only to your hub, never the
cloud.

## Tabs

| Tab | What it does |
|---|---|
| **Home / Control** | At‑a‑glance status of every device; quick toggles and scenes. |
| **Music** | Spotify & SoundCloud — Made‑For‑You mixes, playlists, search, and a player bar with a room picker. |
| **Lights** | Onboard and control lights: on/off, brightness, color, party mode. |
| **Speakers** | Rooms and zones; add Wi‑Fi/Bluetooth speakers; multi‑room sync. |
| **Climate** | Thermostats and climate devices. |
| **Cook** | The cooking agent — suggest recipes, view details, and run guided cooking mode. See [Cooking](/docs/cooking). |
| **TV** | The content router / remote. |
| **Docs** | This documentation, served from your hub. |

## Signing in

- **Local passphrase:** if `OPEN_HOME_PASSWORD` is set, the app asks for it once
  and stores a signed session.
- **Account / SSO:** sign in with your openhome account via the cloud
  control‑plane, which hands your hub a short‑lived home token — no second login.

## Music tab details

- **Made For You** mixes tuned to your taste; tap one to play.
- **Search** Spotify; play to any **room** via the player bar.
- First use: **Sign in with Spotify** (needs the Spotify keys from
  [Configuration](/docs/configuration)).

## Offline behavior

The app controls your hub directly on the LAN. Pull the internet and local
control (lights, scenes, music already queued) keeps working — the thin cloud
only helps the app *find* your hub from afar.

---

**Next:** [Scenes & Routines](/docs/scenes) · [Cooking Agent](/docs/cooking)
