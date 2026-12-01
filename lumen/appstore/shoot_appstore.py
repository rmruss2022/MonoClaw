#!/usr/bin/env python3
"""App Store screenshots of the current Realized build.

6.9" iPhone portrait = 1290x2796, i.e. 430x932 CSS at device scale 3.

THE CLOCK IS SHIFTED, NOT MOCKED. The home greeting is client-side
(`new Date().getHours()`), so a shoot run at 22:40 says "Resting hours" —
true, and wrong for a store listing. Playwright's timezone_id moves the real
Date rather than monkey-patching it, so streaks and relative dates stay
internally consistent instead of disagreeing with a patched getHours().
Asia/Kathmandu (UTC+5:45) lands mid-morning when it is late evening in NY.

Every first-run gate is a localStorage flag and a fresh context has none, so
without seeding them the harness photographs welcome screens no returning
user ever sees.
"""
import sys, pathlib, time
from playwright.sync_api import sync_playwright

OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8899"
EMAIL, PW, NAME = "shots@realized.app", "testing123", "Matthew"

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 430, "height": 932},
                        device_scale_factor=3, timezone_id="Asia/Kathmandu")
    pg = ctx.new_page()

    r = pg.request.post(f"{BASE}/api/signup", data={
        "email": EMAIL, "password": PW, "name": NAME, "birth_date": "1996-11-14",
        "birth_time": "08:30", "birth_place": "Brooklyn, NY", "birth_tz": -5})
    if not r.ok:
        r = pg.request.post(f"{BASE}/api/login", data={"email": EMAIL, "password": PW})
    print("auth:", r.status)
    print("seed:", pg.request.get(
        f"{BASE}/api/admin/seed-demo?secret=lumen-demo-seed-9f3ac21b&email={EMAIL}&seed=7").status)

    pg.goto(BASE, wait_until="networkidle")
    pg.evaluate("""()=>{for(const k of ['lumen_onb_done','lumen_medi_pledged','lumen_journal_pledged'])localStorage.setItem(k,'1')}""")
    pg.reload(wait_until="networkidle"); time.sleep(3)
    print("greeting:", pg.evaluate("""()=>{const e=document.querySelector('.nh-greet');return e?e.innerText.replace(/\\n/g,' '):'(not found)'}"""))

    def shot(name, wait=2.4):
        time.sleep(wait)
        pg.screenshot(path=str(OUT / f"{name}.png"))
        print("  shot", name)

    shot("01-meditate")

    for tab, name in [("lessons","02-lessons"),("journal","03-journal"),
                      ("community","05-community"),("profile","06-profile")]:
        btn = pg.locator(f'#nav button[data-tab="{tab}"]')
        if not btn.count():
            print("  no tab", tab); continue
        btn.first.click()
        shot(name)
        # Becoming lives behind the Journal tab and is the differentiator.
        if tab == "journal":
            try:
                pg.evaluate("()=>{journalMode='becoming';jScreen='compose';renderJournal()}")
                shot("04-becoming", 2.6)
                pg.evaluate("()=>{jScreen='home';journalMode='daily';renderJournal()}"); time.sleep(1.2)
            except Exception as e:
                print("  becoming skipped:", str(e)[:70])

    # The session clock LAST: startSession() hides #nav, and restoring it is
    # fiddlier than simply not needing the nav again.
    try:
        pg.locator('#nav button[data-tab="meditate"]').first.click(); time.sleep(1.5)
        pg.evaluate("()=>startSession()")
        time.sleep(2.5)
        # A clock reading 0:03 reads as "nothing is happening". `elapsed` is a
        # closure local in startSession so it cannot be set from here, but the
        # DOM can: show a mid-sit value. The UI is real and unmodified; only
        # the number is representative, exactly like the seeded 18-day streak.
        pg.evaluate("""()=>{
          // The 1s interval rewrites #clock, so setting the text alone lasted
          // under a second and the shot still showed 0:03. timerInt is a
          // module-level let, so stop it first. The breath interval can keep
          // running; it only swaps the cue text, which we set after.
          try{ clearInterval(timerInt); }catch(e){}
          const c=document.querySelector('#clock'); if(c)c.textContent='4:12';
          const t=document.querySelector('#sitTarget'); if(t)t.textContent='5:48 to go';
          const b=document.querySelector('#bl'); if(b)b.textContent='breathe in';
        }""")
        shot("07-session", 1.0)
    except Exception as e:
        print("  session skipped:", str(e)[:70])

    b.close()
