# Security & Privacy

openhome is **local‑first** by design: the brain is a small computer in your
home, and your data lives on your disk under your key.

## Principles

- **Your keys, your hardware.** API keys sit in `~/.openhome/openhome.env`
  (`chmod 600`) and are used to call the services you enabled. Nothing is proxied
  through openhome servers.
- **No telemetry.** No accounts are required to run the hub.
- **Works offline.** Unplug the internet and lights, music, and scenes keep
  working. The optional cloud only helps the app *find* your hub remotely.
- **Open source.** Read every line on GitHub — the hub, the voice client, the
  integrations.

## The access gate

Set `OPEN_HOME_PASSWORD` to make the hub private. When it's set, **every route
except `/health` and the login flow requires a valid signed session cookie**.
Unauthenticated HTML requests redirect to `/login`; API requests get `401`.

Ways in:

- **Passphrase** — the local login page.
- **Account / SSO** — sign in via the openhome cloud control‑plane, which hands
  your hub a short‑lived **home token** stored as the session cookie.

> Leaving `OPEN_HOME_PASSWORD` unset disables the gate — fine for an isolated dev
> box, **not** for anything reachable from your wider network.

## Network allowlist

`OPEN_HOME_ALLOW_IPS` adds an optional IP allowlist (checked against
`CF‑Connecting‑IP`) on top of the passphrase — a belt‑and‑suspenders layer if
you expose the hub through a tunnel/proxy.

## Transport

- The hub serves **HTTPS on `:4443`** when certs are present — required for
  in‑browser microphone/voice. Keep `certs/key.pem` private (it's git‑ignored).
- Exposing the hub to the internet? Put it behind a tunnel or reverse proxy with
  TLS; never open the raw port to the world without the passphrase set.

## Secrets hygiene

- Never commit `openhome.env`, tokens, or `certs/` (all git‑ignored by default).
- Rotate any key that's been shared or pasted into a chat.
- The voice key file (`/etc/openhome-voice.env`) should be `chmod 600`.

## Voice privacy

The wake word runs **on‑device**. Audio is only captured after "Hey Jarvis," is
transcribed for that single command, and isn't retained or shipped anywhere by
the hub.

---

**Next:** [Configuration](/docs/configuration) · [API Reference](/docs/api-reference)
