# TOOLS.md - Local Notes

Skills define _how_ tools work. This file is for _your_ specifics — the stuff that's unique to your setup: camera names and locations, SSH hosts and aliases, preferred TTS voices, speaker/room names, device nicknames, anything environment-specific.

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

---

Add whatever helps you do your job. This is your cheat sheet.

## Related

- [Agent workspace](/concepts/agent-workspace)

## TTS natural-speech normalization patch
- OpenClaw already strips markdown before speaking (via `stripMarkdown(...,{mode:'speech'})` -> `cleanSpeechText`), so `*`, `#`, backticks, bullets are handled. It does NOT expand symbols/units into words.
- Patch: `/root/MonoClaw/scripts/tts-speech-normalize-patch.mjs` injects `__oraExpandSpeech()` into `normalizeSpeechText` (the single speech chokepoint in `dist/tts-*.mjs`), expanding ° % & @ ~ + = -> ranges $ € £ ×, with guards so versions (4.3.1), times (9:30), emails (a@b.com), decimals stay intact.
- IDEMPOTENT + UPDATE-SAFE. **Re-run after any OpenClaw update** (updates overwrite dist/): `node /root/MonoClaw/scripts/tts-speech-normalize-patch.mjs`. `--check` status, `--revert` restores `.ora-bak`.
- Takes effect on next Gateway restart / TTS module reload.
