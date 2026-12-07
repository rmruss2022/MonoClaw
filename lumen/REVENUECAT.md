# RevenueCat setup & verification (Lumen / Realized)

RevenueCat has **two sides** of configuration. Only one lives in our repo/env;
the other lives exclusively in the RevenueCat dashboard. Confusing the two is
how subscriptions silently break.

## Side A — our side (env vars, in Railway)

These connect **our backend/app to RevenueCat**. Documented in `.env.example`.

| Var | Purpose |
|-----|---------|
| `REVENUECAT_SECRET_KEY` | Secret API key. `sk_...` is a **V2** key. |
| `REVENUECAT_V1_SECRET` | Optional dedicated **legacy V1** key. |
| `REVENUECAT_WEBHOOK_AUTH` | Shared `Authorization` value for `/api/rc/webhook`. Must match the value set in the RevenueCat dashboard webhook. If unset, the webhook rejects everything. |
| `REVENUECAT_PROJECT_ID` | Project id for the V2 API (default `proj0ccf8cd0`). |
| `REVENUECAT_ENTITLEMENT` | Entitlement lookup_key granting premium (default `premium`). |

The **app** also ships a RevenueCat *public* SDK key in its build (how the app
talks to RevenueCat). That is in the app config, not here.

### V1 vs V2 key gotcha (fixed 2026-12-07)
`rc_premium_active()` originally called only the **V1** subscribers API. The key
in prod is a **V2** `sk_` key, which V1 rejects with `code 7723`, so server-side
purchase verification silently always returned `False`. The function now tries
V1 (with `REVENUECAT_V1_SECRET` if set, else the main key) and **falls back to
the V2 `active_entitlements` endpoint** when the key is V2-only. So either key
type works. Don't "fix" this by reverting to V1-only.

## Side B — Apple's side (RevenueCat dashboard ONLY — NOT env vars)

These let **RevenueCat talk to Apple** to validate receipts / fetch
subscription status. They are uploaded into the RevenueCat dashboard and stored
on RevenueCat's servers. They **cannot** live in our repo or Railway — there is
no env var for them. Missing them produces the in-app popup:
*"Apple In-App Purchase Key is invalid or not present ... Apple Subscription Key
is invalid or not present."*

Dashboard path: **RevenueCat → Project "Lumen" → App "Lumen iOS" (ai.lumen.app)
→ App Store Connect** section. Three things:

1. **In-App Purchase Key** — App Store Connect → Users and Access → Integrations
   → In-App Purchase → create key → download `.p8` → upload to RevenueCat's
   "In-App Purchase Key" field. (Validates StoreKit 2 purchases; this is the one
   the popup names first.)
2. **App Store Connect API Key** — App Store Connect → Users and Access →
   Integrations → App Store Connect API → create key (Admin/Finance) → download
   `.p8` → paste Key ID + Issuer ID + upload `.p8` into RevenueCat.
3. **Vendor Number** — App Store Connect → Payments and Financial Reports → copy
   the Vendor # → paste into RevenueCat.

## Verify (prove it's actually configured)

Check credential state via the RevenueCat V2 API (needs `REVENUECAT_SECRET_KEY`):

```sh
RC=$REVENUECAT_SECRET_KEY; PROJ=proj0ccf8cd0
curl -sS -H "Authorization: Bearer $RC" \
  "https://api.revenuecat.com/v2/projects/$PROJ/apps" | python3 -m json.tool
```

In the iOS app object, these must all be truthy once Side B is done:
- `app_store.app_store_connect_api_key_configured: true`
- `app_store.subscription_key_configured: true`
- `app_store.app_store_connect_vendor_number: <number>`

(On 2026-12-07 all three were `false`/`null` — that was the bug.)

End-to-end: sign in on the app → sandbox purchase → app calls
`POST /api/premium/activate` → `rc_premium_active(email)` verifies against
RevenueCat → `users.tier` flips to `premium`. The `POST /api/rc/webhook` keeps
it in sync on renew/expire.
