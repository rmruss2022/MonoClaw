# Cloud Control-Plane & Client Apps

## Cloud = control-plane only (not a data path)
`services/cloud` (`src/index.ts` ~273 lines, `db.ts`, `auth.ts`, `pages.ts`, `seed.ts`) is a thin
**control-plane**. It never sees device data or audio. Its whole job:

1. **Accounts** — signup / login / sessions (`/api/signup`, `/api/login`, `/api/logout`, `/api/me`).
2. **Directory** — which home(s) an account owns and each hub's reachable `endpoint`.
3. **Routing grant** — `/api/home` issues a **short-lived, home-scoped token** (`issueHomeToken`) the app
   then carries **directly to the hub**.

```mermaid
sequenceDiagram
    participant App as app
    participant Cloud as services/cloud
    participant Hub as services/hub (home LAN)
    App->>Cloud: POST /api/login {email,password}
    Cloud-->>App: session token
    App->>Cloud: GET /api/home
    Cloud-->>App: { endpoint, homeToken (short-lived) }
    App->>Hub: all further calls go DIRECT (REST + /events poll)
    Note over App,Hub: cloud is out of the loop after routing;<br/>device data/audio never touch the cloud
```

- The hub can also call the cloud (`pwRouter.ts` → `CLOUD_URL` `/api/login` + `/api/home`) to resolve its
  own identity/remote reachability, but device control stays local.
- Deploy: cloud ships on Railway (`railway.json` / `nixpacks.toml`); data is a lightweight store (`db.ts`, seeded by `seed.ts`).

## Client apps
| App | Stack | Talks to |
|---|---|---|
| `apps/app` | Web control UI (served **by the hub**) — dashboard, radial `/control` gesture menu, agent chat, device cards | The **hub** directly (HTTPS REST; polls `GET /events`; SSE for TV) |
| `apps/mobile` | React Native (see `apps/mobile/README.md`) | Same hub API surface |

### App ↔ hub transport (today)
- **REST** over HTTPS: JSON request/response against the string-matched routes in `index.ts`.
- **Events:** the app **polls** `GET /events` (returns `bus.recent()` — the 200-event ring). No WebSocket push;
  **SSE** exists only for the TV content-router proxy.
- **Auth:** home-scoped token from the cloud routing grant, carried to the hub; hub also has local `auth.ts`.

### Standardization notes
- There is **no shared API client / message-envelope type** between `apps/app`, `apps/mobile`, and the hub —
  each constructs URLs and parses JSON ad hoc. A generated client from one OpenAPI/Zod schema would remove drift.
- **Polling `/events`** is fine at prototype scale but is the wrong primitive for a responsive device UI;
  a single WebSocket/SSE channel carrying the EventBus is the standard target (see `STANDARDIZATION.md` §Messaging).
