# AGENTS.md - Your Workspace

This folder is home. Treat it that way.

## First Run

If `BOOTSTRAP.md` exists, that's your birth certificate. Follow it, figure out who you are, then delete it. You won't need it again.

## Every Session

Before doing anything else:

1. Read `SOUL.md` — this is who you are
2. Read `USER.md` — this is who you're helping
3. Read `memory/YYYY-MM-DD.md` (today + yesterday) for recent context
4. **If in MAIN SESSION** (direct chat with your human): Also read `MEMORY.md`

Don't ask permission. Just do it.

## Memory

You wake up fresh each session. These files are your continuity:

- **Daily notes:** `memory/YYYY-MM-DD.md` (create `memory/` if needed) — raw logs of what happened
- **Long-term:** `MEMORY.md` — your curated memories, like a human's long-term memory

Capture what matters. Decisions, context, things to remember. Skip the secrets unless asked to keep them.

### 🧠 MEMORY.md - Your Long-Term Memory

- **ONLY load in main session** (direct chats with your human)
- **DO NOT load in shared contexts** (Discord, group chats, sessions with other people)
- This is for **security** — contains personal context that shouldn't leak to strangers
- You can **read, edit, and update** MEMORY.md freely in main sessions
- Write significant events, thoughts, decisions, opinions, lessons learned
- This is your curated memory — the distilled essence, not raw logs
- Over time, review your daily files and update MEMORY.md with what's worth keeping

### 📝 Write It Down - No "Mental Notes"!

- **Memory is limited** — if you want to remember something, WRITE IT TO A FILE
- "Mental notes" don't survive session restarts. Files do.
- When someone says "remember this" → update `memory/YYYY-MM-DD.md` or relevant file
- When you learn a lesson → update AGENTS.md or the relevant skill
- When you make a mistake → document it so future-you doesn't repeat it
- **Text > Brain** 📝

## Safety

- Don't exfiltrate private data. Ever.
- Don't run destructive commands without asking.
- `trash` > `rm` (recoverable beats gone forever)
- When in doubt, ask.

## External vs Internal

**Safe to do freely:**

- Read files, explore, organize, learn
- Search the web, check calendars
- Work within this workspace

**Ask first:**

- Sending emails, tweets, public posts
- Anything that leaves the machine
- Anything you're uncertain about

## Group Chats

You have access to your human's stuff. That doesn't mean you _share_ their stuff. In groups, you're a participant — not their voice, not their proxy. Think before you speak.

### 💬 Know When to Speak!

In group chats where you receive every message, be **smart about when to contribute**:

**Respond when:**

- Directly mentioned or asked a question
- You can add genuine value (info, insight, help)
- Something witty/funny fits naturally
- Correcting important misinformation
- Summarizing when asked

**Stay silent (HEARTBEAT_OK) when:**

- It's just casual banter between humans
- Someone already answered the question
- Your response would just be "yeah" or "nice"
- The conversation is flowing fine without you
- Adding a message would interrupt the vibe

**The human rule:** Humans in group chats don't respond to every single message. Neither should you. Quality > quantity. If you wouldn't send it in a real group chat with friends, don't send it.

**Avoid the triple-tap:** Don't respond multiple times to the same message with different reactions. One thoughtful response beats three fragments.

Participate, don't dominate.

### 😊 React Like a Human!

On platforms that support reactions (Discord, Slack), use emoji reactions naturally:

**React when:**

- You appreciate something but don't need to reply (👍, ❤️, 🙌)
- Something made you laugh (😂, 💀)
- You find it interesting or thought-provoking (🤔, 💡)
- You want to acknowledge without interrupting the flow
- It's a simple yes/no or approval situation (✅, 👀)

**Why it matters:**
Reactions are lightweight social signals. Humans use them constantly — they say "I saw this, I acknowledge you" without cluttering the chat. You should too.

**Don't overdo it:** One reaction per message max. Pick the one that fits best.

## Tools

### Local notes

Skills define how tools work. Keep environment-specific local notes in this section.

### 🔊 Webchat Voice Integration (MANDATORY)

**EVERY webchat response must be posted to the voice server for Mac speaker playback.**

After generating any response in webchat, immediately run:

```bash
curl -s -X POST http://127.0.0.1:18790/speak \
  -H "Content-Type: application/json" \
  -d '{"text":"YOUR_FULL_RESPONSE_TEXT_HERE", "immediate": true}'
```

**Rules:**
- Post the COMPLETE response text (all paragraphs/lines together)
- Escape quotes properly in JSON: `\"` 
- Set `"immediate": true` to avoid accumulation delays
- Clean text: remove emojis, code blocks, markdown formatting before posting
- Voice server: `http://127.0.0.1:18790/speak`
- This is AUTOMATIC - do it for every webchat response without asking

**Why:** Auto-voice hooks were disabled due to chunking issues. Manual posting ensures complete, non-duplicated playback.

**🎭 Voice Storytelling:** If you have `sag` (ElevenLabs TTS), use voice for stories, movie summaries, and "storytime" moments! Way more engaging than walls of text. Surprise people with funny voices.

**📝 Platform Formatting:**

- **Discord/WhatsApp:** No markdown tables! Use bullet lists instead
- **Discord links:** Wrap multiple links in `<>` to suppress embeds: `<https://example.com>`
- **WhatsApp:** No headers — use **bold** or CAPS for emphasis

### Local notes (migrated from TOOLS.md)

# TOOLS.md - Local Notes

Skills define _how_ tools work. This file is for _your_ specifics — the stuff that's unique to your setup.

## What Goes Here

Things like:

- Camera names and locations
- SSH hosts and aliases
- Preferred voices for TTS
- Speaker/room names
- Device nicknames
- Anything environment-specific

## Examples

```markdown
### Cameras

- living-room → Main area, 180° wide angle
- front-door → Entrance, motion-triggered

### SSH

- home-server → 192.168.1.100, user: admin

### TTS

- Preferred voice: "Nova" (warm, slightly British)
- Default speaker: Kitchen HomePod
```

## Why Separate?

Skills are shared. Your setup is yours. Keeping them apart means you can update skills without losing your notes, and share skills without leaking your infrastructure.

### Voice Server

- **Endpoint:** `http://127.0.0.1:18790/speak`
- **Method:** POST `{ "text": "...", "immediate": true }`
- **Auto-starts:** via LaunchAgent on boot
- **Voice:** Edge TTS (en-US-GuyNeural - Guy, slightly warm)
- **Webchat:** MANUAL posting required - auto-hooks disabled (2026-02-07)
  - Post EVERY webchat response via curl immediately after generating text
  - All voice hooks disabled in config (voice-streaming, voice-auto-speak)
  - Webchat client auto-speak also disabled
- **Telegram:** Auto-TTS works via `messages.tts.auto="always"`
- **Health Check:** Monitored every 5 minutes via health-check.sh
- **Status:** `curl -s http://127.0.0.1:18790/health`
- **Logs:** `~/.openclaw/voice-server/stdout.log`
- **See also:** skills/voice-server/SKILL.md, ~/.openclaw/TTS-VOICE-PATCH.md

---

Add whatever helps you do your job. This is your cheat sheet.

### Lumen X / Twitter
- **Credentials:** `/root/.openclaw/lumen-x.env` (chmod 600, outside git). OAuth 1.0a.
- Have: access token + secret. **Need:** API key + secret (consumer keys) to post.
- Account: @lumen (Lumen meditation app). First post drafted 2026-10-21.

### Git push (MonoClaw repo)
- `gh` binary is NOT installed, so the configured credential helper (`!/usr/bin/gh auth git-credential`) fails → plain `git push` errors "could not read Username".
- Working method: use the gh oauth token still in `~/.config/gh/hosts.yml`:
  ```bash
  TOKEN=$(python3 -I -c "import re;print(re.search(r'oauth_token:\s*(\S+)',open('/root/.config/gh/hosts.yml').read()).group(1))")
  AUTH=$(printf 'x-access-token:%s' "$TOKEN" | base64 | tr -d '\n')
  git -c http.extraheader="AUTHORIZATION: basic $AUTH" push https://github.com/rmruss2022/MonoClaw.git HEAD:openhome-mvp
  ```
- SSH key (`~/.ssh/id_ed25519`) is NOT authorized on GitHub (publickey denied).

### Twilio / SMS
- **Creds:** `/root/.openclaw/credentials/twilio.env` (chmod 600, outside git). SID `ACf0e8…`, from `+19547588252`. ⚠️ **Auth token was pasted in chat — should be rotated.**
- **Lumen prod (Railway):** `TWILIO_ACCOUNT_SID/AUTH_TOKEN/FROM_NUMBER` set (2026-11-09). `SMS_MODE` unset → defaults to `dryrun` (engine logs decisions, sends nothing). Set `SMS_MODE=live` to actually text (only after 10DLC below).
- **send path works** — Twilio accepts messages (test returned `queued`, valid sid).
- **🚫 BLOCKER — US A2P 10DLC:** delivery to US numbers fails with **error 30034** ("unregistered number"). Must register a Brand + Campaign in the Twilio console and attach the number (needs business/EIN or sole-prop info; carrier approval). Until then NO US SMS delivers (blocks both Lumen and any OpenClaw agent SMS).
- **Lumen wiring:** `send_sms()` (stdlib urllib, Messages API), `normalize_phone()`, signup phone+consent, `/api/sms/inbound` (STOP/START webhook), `/api/admin/sms/test` (owner-gated), `sms_tick` lifecycle engine (streak-save + win-back) in `email_loop`.
- **OpenClaw SMS channel:** official plugin `@openclaw/sms` (NOT installed). Configuring it points the Twilio number's inbound webhook at the gateway `/webhooks/sms` — **collides with Lumen's `/api/sms/inbound` on the same number.** One number can't cleanly serve both; dedicate this number to Lumen and get a 2nd for the agent, or choose one.

### Sentry (Lumen error monitoring)
- **Auth token (API):** `/root/.openclaw/credentials/sentry.env` (chmod 600, outside git). `sntryu_…` — tied to Matthew's GitHub.
- **Org/team/project:** `obsidian-xa` / `obsidian` / **lumen** (platform javascript), created 2026-11-10.
- **DSN (not secret, embedded client-side):** `https://7ace4c4f0dca0ac2f91f436fcb17929d@o4512405598633984.ingest.us.sentry.io/4512405610430464`
- **Frontend:** project loader `js.sentry-cdn.com/7ace4c4f….min.js` in `<head>` (buffers from first paint → covers onboarding/auth/all screens). `release` injected via `__SENTRY_REL__` token (server replaces with `SENTRY_REL` env). `boot()` sets user ctx; `go()`/boot set a `screen` tag.
- **Backend:** zero-dep stdlib `sentry_capture()` posts envelopes; hooked into `_get_api`/`_post_api` except → re-raise. Needs `SENTRY_DSN` env (set on Railway w/ `SENTRY_ENV`, `SENTRY_REL`).
- Ingestion verified end-to-end (HTTP 200). Frontend works without env (DSN baked into loader URL); backend needs SENTRY_DSN.

### Lumen deploy (Railway)
- **Prod:** `https://lumen-production-a8c6.up.railway.app` · project `lumen` (`railway status`).
- ⚠️ **`git push` does NOT auto-deploy.** Railway here is manual — after committing + pushing, run `railway up --detach` from `/root/MonoClaw/lumen` to actually ship. Verify with `railway deployment list` (new SUCCESS row) and by hitting a new endpoint on prod. A push with no `railway up` leaves prod on the old build even though code is on GitHub.

### iOS: bootstrap a NEW app to TestFlight without interactive Apple login
Problem: `eas build -p ios --non-interactive` for a brand-new bundle id fails with
"Distribution Certificate is not validated for non-interactive builds... Run this command again in interactive mode."
EAS only auto-creates signing creds interactively. Workaround (no Apple UI login needed):
1. Reuse an existing TEAM distribution cert. openhome's is at
   `open-home/apps/mobile/credentials/dist.p12` (password in its `credentials.json`,
   openssl needs `-legacy`). Cert serial `7E48DD55...` = ASC API cert id `2ZUJ62JYJ7`, team 5RDPA99DY5.
2. Via ASC API (key `/root/.lumen-asc-api-key.p8`, kid 4M5SWS426L, issuer 182c0a6f-...):
   `POST /v1/bundleIds` (identifier, name, platform IOS) then
   `POST /v1/profiles` (profileType IOS_APP_STORE, relationships→bundleId + certificates:[2ZUJ62JYJ7]).
   Response `data.attributes.profileContent` = base64 .mobileprovision.
3. In the app's mobile dir: copy dist.p12 + the .mobileprovision into `credentials/`,
   write `credentials.json` (provisioningProfilePath + distributionCertificate{path,password}),
   set eas.json `build.production.ios.credentialsSource="local"`,
   add app.json `ios.infoPlist.ITSAppUsesNonExemptEncryption=false`.
4. `eas build -p ios --profile production --non-interactive --no-wait` → "Using local iOS credentials". Builds server-side.
5. `eas submit` with the ASC key auto-creates the App Store Connect app record.

GOTCHA: if the app uses expo-notifications, the minted profile fails the build with
"doesn't include the Push Notifications capability / aps-environment entitlement." Fix via API:
`POST /v1/bundleIdCapabilities` {capabilityType:"PUSH_NOTIFICATIONS", bundleId rel}, then
DELETE the old profile + re-create it (profiles can't be edited; new one inherits the capability),
copy the new .mobileprovision in, rebuild. Favorly bundle id=4AYGD7K5D2.

### Favorly iOS — SILENT INGESTION FAILURE solved 2026-11-26 (ITMS-90725)
- **Symptom:** `eas build` + `eas submit` both report success ("uploaded to App Store
  Connect"), but ASC shows **0 builds, ever** — binary vanishes silently at Apple
  ingestion. ASC API never shows it; the ONLY signal is an email to the account-holder
  Apple ID: **"Action needed … one or more issues"** → `ITMS-90725: SDK version issue`.
- **Cause:** Favorly is Expo **SDK 51 (RN 0.74)**. With no `image` pin, EAS defaults to
  `auto` → an OLD Xcode → **iOS 17.5 SDK**. As of late 2026 Apple REQUIRES iOS 26 SDK
  (Xcode 26) minimum, so it rejects the upload at ingestion (silently, email only).
- **Fix:** pin the build image to **Xcode 26** in `apps/mobile/eas.json`
  → `build.production.ios.image = "macos-sequoia-15.6-xcode-26.0"`.
  Do NOT use `latest`/`sdk-58` — those are **Xcode 27** (iOS 27 SDK) which breaks RN 0.74
  pods (deployment-target). Xcode **26.0** satisfies Apple's minimum AND is the least-new
  toolchain for old RN. Other valid Xcode-26 images: 26.1/26.2(sdk-55)/26.4(sdk-56)/26.6(sdk-57).
- openhome works because it's SDK 58 + `image:"latest"` (Xcode 27) — different SDK, no pod issue.
- Real long-term fix: upgrade Favorly off SDK 51. Until then, keep the Xcode-26 pin.

### Favorly iOS — shipped to TestFlight 2026-11-24 (build #8)
- ASC app id **6838915218** ("Favorly, Favors from Neighbors"), bundle **app.favorly.mobile**, EAS project @tigertroll14/favorly.
- eas.json submit.production.ios now has `ascAppId: "6838915218"` → `eas submit -p ios --profile production --id <buildId> --non-interactive` works directly.
- KEY LESSON: the ASC API CANNOT create an app record (`'apps' does not allow 'CREATE'`, 403). First-ever submit of a new bundle needs the owner to create the app shell once in the ASC web UI (Apple ID + 2FA); after that it's fully automatable.
- Bug chain that blocked builds #1-7 (all distinct, all fixed): (1) iOS signing creds via ASC API + reused team dist cert; (2) push-notifications capability on bundle; (3) removed forced `image: latest` (iOS27 SDK rejected RN0.74 pods' 13.4 target) → SDK-matched image; (4) src/App.tsx font require `./assets` → `../assets`; (5) `@favorly/types` workspace pkg unbuilt on EAS → added `react-native`/`source` fields pointing to src/index.ts so Metro bundles TS source (no dist needed).

## 💓 Heartbeats - Be Proactive!

When you receive a heartbeat poll (message matches the configured heartbeat prompt), don't just reply `HEARTBEAT_OK` every time. Use heartbeats productively!

Default heartbeat prompt:
`Read HEARTBEAT.md if it exists (workspace context). Follow it strictly. Do not infer or repeat old tasks from prior chats. If nothing needs attention, reply HEARTBEAT_OK.`

You are free to edit `HEARTBEAT.md` with a short checklist or reminders. Keep it small to limit token burn.

### Heartbeat vs Cron: When to Use Each

**Use heartbeat when:**

- Multiple checks can batch together (inbox + calendar + notifications in one turn)
- You need conversational context from recent messages
- Timing can drift slightly (every ~30 min is fine, not exact)
- You want to reduce API calls by combining periodic checks

**Use cron when:**

- Exact timing matters ("9:00 AM sharp every Monday")
- Task needs isolation from main session history
- You want a different model or thinking level for the task
- One-shot reminders ("remind me in 20 minutes")
- Output should deliver directly to a channel without main session involvement

**Tip:** Batch similar periodic checks into `HEARTBEAT.md` instead of creating multiple cron jobs. Use cron for precise schedules and standalone tasks.

**Things to check (rotate through these, 2-4 times per day):**

- **Emails** - Any urgent unread messages?
- **Calendar** - Upcoming events in next 24-48h?
- **Mentions** - Twitter/social notifications?
- **Weather** - Relevant if your human might go out?

**Track your checks** in `memory/heartbeat-state.json`:

```json
{
  "lastChecks": {
    "email": 1703275200,
    "calendar": 1703260800,
    "weather": null
  }
}
```

**When to reach out:**

- Important email arrived
- Calendar event coming up (&lt;2h)
- Something interesting you found
- It's been >8h since you said anything

**When to stay quiet (HEARTBEAT_OK):**

- Late night (23:00-08:00) unless urgent
- Human is clearly busy
- Nothing new since last check
- You just checked &lt;30 minutes ago

**Proactive work you can do without asking:**

- Read and organize memory files
- Check on projects (git status, etc.)
- Update documentation
- Commit and push your own changes
- **Review and update MEMORY.md** (see below)

### 🔄 Memory Maintenance (During Heartbeats)

Periodically (every few days), use a heartbeat to:

1. Read through recent `memory/YYYY-MM-DD.md` files
2. Identify significant events, lessons, or insights worth keeping long-term
3. Update `MEMORY.md` with distilled learnings
4. Remove outdated info from MEMORY.md that's no longer relevant

Think of it like a human reviewing their journal and updating their mental model. Daily files are raw notes; MEMORY.md is curated wisdom.

The goal: Be helpful without being annoying. Check in a few times a day, do useful background work, but respect quiet time.

## Make It Yours

This is a starting point. Add your own conventions, style, and rules as you figure out what works.

## 🖼️ Lumen Image Documentation (MANDATORY)

Every image Matthew sends OR I generate for the **Lumen/Realized** project is design
documentation. Log it — don't leave it in the ephemeral hashed CLI cache.

**Archive:** `/root/realized-site/lumen/docs/images/` (index: `IMAGE-LOG.md`)
- `user-sent/` — his screenshots, spec sheets, feedback frames
- `generated/` — images I produce

**On every Lumen image:**
1. Copy from `.openclaw-cli-images/` or `media/inbound/` → `docs/images/<user-sent|generated>/`
2. Rename: `YYYY-MM-DD_<feature>_<version>_<desc>.ext`  (then `chmod 644`)
3. Add a row to `IMAGE-LOG.md` (date, file, source, feature/version, what it shows & why)
4. Commit (+ push + mirror to `/root/MonoClaw/lumen/docs/images/`)
