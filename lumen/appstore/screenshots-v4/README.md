# screenshots-v4 — the monochrome set (30 Nov 2026)

**Use these.** `../screenshots-v2`, `../screenshots-v3` and the `0*_*.png`
files beside them are the superseded **Molten Dawn** era: violet gradients,
`#f5c977` gold, a glowing lotus, pill-shaped CTAs, and the product branded
**LUMEN**. Submitting those would show a different app, under a different
name, than the one that ships. They are kept only as history.

7 frames, 1290×2796 (6.9" iPhone portrait). `raw/` holds the unframed
screenshots at the same size, in case Apple's size matrix needs re-cropping.

## Regenerating

    cd lumen && PORT=8899 python3 server.py &        # the build you want to shoot
    python3 appstore/shoot_appstore.py  <out-dir>    # raw screens
    python3 appstore/make_frames.py <raw-dir> <out>  # framed

Three things those scripts handle that a naive shoot gets wrong:

- **The clock is shifted, not mocked.** The home greeting is client-side
  (`new Date().getHours()`), so a run at 22:40 reads "Resting hours" — true,
  and wrong for a listing. The context uses `timezone_id` to move the real
  Date rather than patching `getHours`, so streaks and relative dates stay
  internally consistent.
- **Every first-run gate is a localStorage flag** (`lumen_onb_done`,
  `lumen_medi_pledged`, `lumen_journal_pledged`). A fresh browser context has
  none, so without setting them the harness photographs welcome and pledge
  screens that no returning user ever sees.
- **The session clock needs its interval stopped.** `startSession()` ticks
  `#clock` every second from a closure-local `elapsed`, so setting the text
  alone survives under a second and the shot lands on `0:03`, which reads as
  "nothing is happening". `timerInt` is module-level; clear it first.

## Representative data, declared

The UI is real and unmodified. Two values are illustrative: the account is
seeded via `/api/admin/seed-demo` (18-day streak, 6.2k XP, Level 11), and the
session clock is set to a mid-sit `4:12`.

## Known rough edge

`frame-6` (Community) shows two letters both authored by *Matthew*, because
the seeder writes the demo user's own entries. The headline says "real
letters from people" — worth seeding a second author before submitting, or
swapping that frame.
