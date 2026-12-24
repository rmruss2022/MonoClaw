#!/usr/bin/env python3
"""Insert the Mote product card into the portfolio library ROSTER.

Idempotent: re-running replaces the existing mote entry instead of duplicating it.
Backs up the target file first.
"""
import re
import shutil
import sys
import time

TARGET = "/root/MonoClaw/portfolio/library.html"

PRIOR = (
    '<div style="display:flex;align-items:center;gap:8px;margin:0 0 10px">'
    '<span style="width:8px;height:8px;border-radius:50%;background:#34d399"></span>'
    '<span style="font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#6ee7b7;font-weight:700">'
    'Prior art</span></div>'
    '<figure style="margin:0 0 16px"><img src="/avatars/mote-priorart.png" alt="Prior art landscape for body-worn nano drones" '
    'loading="lazy" style="width:100%;border-radius:14px;display:block;background:#0b0f16">'
    '<figcaption style="font-size:12px;color:var(--faint);margin-top:8px">Teledyne FLIR fielded the belt-box concept in '
    '2012 and DJI removed the need for a case in 2024. The only genuinely unsolved piece is the one Mote assumed would '
    'be a late phase.</figcaption></figure>'
    '<div style="font-size:12.5px;color:#d6deef;line-height:1.6;margin:0 0 24px">'
    '<b>Black Hornet PRS</b> is this product, fielded 14 years ago: a box strapped to a utility belt that is '
    'simultaneously the mount, the charger and the data recorder, carrying <b>two</b> aircraft because charge time '
    'roughly equals flight time. The aircraft deliberately stores nothing, so losing one gives nothing away. '
    'Meanwhile <b>DJI Neo</b> (135 g, 2024) takes off and lands from a bare palm with no controller at all &mdash; '
    'which quietly makes the whole opening-mechanism question optional. And when Teledyne themselves wanted reliable '
    'autonomous return-to-dock, they built <b>Black Recon</b>: an 80 kg box bolted to a vehicle. That is the real '
    'price of landing back on a pad. See the <i>Prior art</i> document for sources.</div>'
)

MECH = (
    '<div style="display:flex;align-items:center;gap:8px;margin:0 0 10px">'
    '<span style="width:8px;height:8px;border-radius:50%;background:#8B5CF6"></span>'
    '<span style="font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#c4b5fd;font-weight:700">'
    'Scale &amp; opening mechanisms</span></div>'
    '<figure style="margin:0 0 18px"><img src="/avatars/mote-v2-scale.png" alt="Case and nano quad shown at true scale" '
    'loading="lazy" style="width:100%;border-radius:14px;display:block;background:#0b0f16">'
    '<figcaption style="font-size:12px;color:var(--faint);margin-top:8px">True scale. The aircraft is a 92 mm bare-PCB '
    'nano quad; the case is barely bigger than a sunglasses case. Everything below is sized to this, not to the '
    'earlier concept art.</figcaption></figure>'
    '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px;margin:0 0 14px">'
    + "".join(
        '<figure style="margin:0"><img src="' + src + '" alt="' + alt + '" loading="lazy" '
        'style="width:100%;border-radius:12px;display:block;background:#0b0f16">'
        '<figcaption style="font-size:12px;color:var(--faint);margin-top:7px"><b style="color:' + col + '">' + tag +
        '</b> &mdash; ' + cap + '</figcaption></figure>'
        for src, alt, tag, col, cap in [
            ("/avatars/mote-v2-petal.png", "Twin-petal spring lid", "1 &middot; Twin-petal", "#86efac",
             "Top splits and both halves flip outward on torsion hinges. Whole aperture clear, one latch, openable by hand if the servo dies. <b>Recommended.</b>"),
            ("/avatars/mote-v2-iris.png", "Iris aperture hatch", "2 &middot; Iris", "#fca5a5",
             "Camera-style blades into a ring gear. Looks extraordinary; the clear bore must exceed 92 mm, so the ring and blade stack nearly double the case width. Jams on grit. <b>Rejected on engineering.</b>"),
            ("/avatars/mote-v2-drawer.png", "Ejecting ramp tray", "3 &middot; Ramp tray", "#86efac",
             "Tray slides out on rails and tilts up ~20&deg;. The quad launches from an open ramp instead of a well, so no prop-wash recirculation. <b>Best launch stability.</b>"),
            ("/avatars/mote-v2-cradle.png", "Open magnetic cradle on a backpack strap", "4 &middot; Open cradle", "#c4b5fd",
             "No case, no lid, nothing to actuate. Four magnet pads and two pogo pins. <b>Fastest deploy; zero concealment.</b>"),
        ]
    )
    + '</div>'
    '<figure style="margin:0 0 16px"><img src="/avatars/mote-v2-cradle-detail.png" alt="Quick-release cradle plate detail" '
    'loading="lazy" style="width:100%;border-radius:14px;display:block;background:#0b0f16">'
    '<figcaption style="font-size:12px;color:var(--faint);margin-top:8px">The quick-release plate: four countersunk '
    'neodymium pads under the motor arms, two spring pogo pins for charging, status LED, and a thumb-slide lock bar '
    'for running and crowds. Keep the magnets away from the IMU and expect to recalibrate the compass.</figcaption></figure>'
    '<div style="font-size:12.5px;color:#d6deef;line-height:1.6;margin:0 0 24px">'
    'Two verified numbers reshape this (bitcraze.io, 2026-12-24). <b>The Crazyflie charges for 40 minutes to buy 7 '
    'minutes of air</b> &mdash; a 5.7:1 ratio, where Black Hornet is about 1:1. Copying its two-aircraft hot-swap '
    'would take six airframes and $1,440, so the Nest should carry a <b>magazine of 250 mAh cells</b> and a '
    'multi-charger instead: ~30-40 minutes of usable air for about $40. And the <b>Qi deck is 5 g of a 15 g payload '
    'budget and mounts under the aircraft</b> &mdash; the exact belly real estate the cradle pogo pins need, so the '
    'two are mutually exclusive. Charge cells, not aircraft, and the conflict disappears.</div>'
    '<div style="font-size:12.5px;color:#d6deef;line-height:1.6;margin:0 0 24px">'
    'The constraint everyone forgets: the opening must clear a <b>92 mm diagonal</b> aircraft, and the quad has to '
    'climb out without its own prop wash recirculating off the walls. That single rule kills the iris, promotes the '
    'ramp, and makes the lidless cradle unreasonably attractive. Build the cradle and the petal case on the same '
    'dovetail plate and swap by context: cradle for speed, case for weather and concealment.</div>'
)

GALLERY = (
    PRIOR + MECH +
    '<div style="display:flex;align-items:center;gap:8px;margin:0 0 10px">'
    '<span style="width:8px;height:8px;border-radius:50%;background:#8B5CF6"></span>'
    '<span style="font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#c4b5fd;font-weight:700">'
    'Early concept art</span></div>'
    '<figure style="margin:0 0 16px"><img src="/avatars/mote-strap.png" alt="Strap-mounted case, lid open, drone lifting out" '
    'loading="lazy" onerror="this.parentNode.style.display=&apos;none&apos;" style="width:100%;border-radius:14px;display:block;background:#0b0f16">'
    '<figcaption style="font-size:12px;color:var(--faint);margin-top:8px">Mount option 1 &mdash; carabiner + dovetail on the '
    'sternum strap. Fastest draw, zero concealment. Render is concept, not scale-accurate: the real case is roughly a third '
    'this size.</figcaption></figure>'
    '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;margin:0 0 16px">'
    + "".join(
        '<figure style="margin:0"><img src="' + src + '" alt="' + alt + '" loading="lazy" '
        'onerror="this.parentNode.style.display=&apos;none&apos;" style="width:100%;border-radius:12px;display:block;background:#0b0f16">'
        '<figcaption style="font-size:12px;color:var(--faint);margin-top:7px">' + cap + '</figcaption></figure>'
        for src, alt, cap in [
            ("/avatars/mote-thigh.png", "Thigh-strap mounted case", "Mount option 2 &mdash; thigh panel. Hides under a jacket hem, slowest draw."),
            ("/avatars/mote-cutaway.png", "Case interior cutaway", "Nest interior &mdash; Qi coil in the floor, power bank below the divider, servo latch at the lid."),
            ("/avatars/mote-system.png", "Arc strip, case and quad flat-lay", "The whole system &mdash; Arc strip, Nest, Air."),
        ]
    )
    + '</div>'
    '<div style="display:flex;align-items:center;gap:8px;margin:0 0 10px">'
    '<span style="width:8px;height:8px;border-radius:50%;background:#2dd4bf"></span>'
    '<span style="font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#5eead4;font-weight:700">'
    'Control path</span></div>'
    '<figure style="margin:0 0 16px"><img src="/avatars/mote-architecture.png" alt="Mote control path diagram" loading="lazy" '
    'onerror="this.parentNode.style.display=&apos;none&apos;" style="width:100%;border-radius:14px;display:block;background:#0b0f16">'
    '<figcaption style="font-size:12px;color:var(--faint);margin-top:8px">Arc &rarr; relay &rarr; OpenHome &rarr; Nest and Air, '
    'with the KILL path bypassing the cloud entirely.</figcaption></figure>'
    '<figure style="margin:0 0 24px"><img src="/avatars/mote-roadmap.png" alt="Mote build order" loading="lazy" '
    'onerror="this.parentNode.style.display=&apos;none&apos;" style="width:100%;border-radius:14px;display:block;background:#0b0f16">'
    '<figcaption style="font-size:12px;color:var(--faint);margin-top:8px">Build order, platform tracks and the three carry '
    'mounts with predicted winners.</figcaption></figure>'
)

PINNED = (
    GALLERY +
    '<div style="display:flex;align-items:center;gap:8px;margin:0 0 10px">'
    '<span style="width:8px;height:8px;border-radius:50%;background:#8B5CF6"></span>'
    '<span style="font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#c4b5fd;font-weight:700">'
    'Platform tracks</span></div>'
    '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px;margin:0 0 20px">'
    + "".join(
        '<div style="border:1px solid rgba(255,255,255,.08);border-radius:12px;padding:12px 14px;'
        'background:rgba(255,255,255,.015)">'
        '<div style="font-weight:700;font-size:14px">' + t + '</div>'
        '<div style="font-size:12px;color:var(--faint);margin-top:3px">' + s + '</div>'
        '<div style="font-size:12px;color:#d6deef;margin-top:6px">' + d + '</div></div>'
        for t, s, d in [
            ("Crazyflie 2.1+", "recommended primary", "27 g, open source, first-party Qi charging deck. Autonomy today, $240 to crash."),
            ("BetaFPV Air65 II", "fallback", "65 mm brushless whoop, ~$105, flies outdoors. No autonomy stack."),
            ("ESP-Drone", "crash-test article", "ESP32-S3 open-source nano, ~$30. Destroy this one while iterating on the case."),
        ]
    )
    + '</div>'
    '<div style="margin:0 0 10px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#c4b5fd">'
    'Starter BOM &mdash; Track A</div>'
    '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px;margin:0 0 14px">'
    + "".join(
        '<div style="border:1px solid rgba(255,255,255,.08);border-radius:12px;padding:10px 12px;'
        'background:rgba(255,255,255,.015);display:flex;flex-direction:column;gap:3px">'
        '<div style="font-weight:700;font-size:14px">' + n + '</div>'
        '<div style="font-size:12px;color:var(--faint)">' + sub + '</div>'
        '<div style="font-size:12px;color:#d6deef;margin-top:2px">Qty ' + qty +
        ' &middot; <span style="color:#c4b5fd;font-weight:600">' + cost + '</span></div>'
        '<div style="display:flex;gap:7px;flex-wrap:wrap;margin-top:8px">'
        '<a href="' + url + '" target="_blank" rel="noopener" style="flex:1;text-align:center;'
        'border:1px solid rgba(139,92,246,.45);color:#d6ccff;font-size:12px;padding:7px 8px;border-radius:7px;'
        'text-decoration:none;white-space:nowrap">' + vendor + ' &#8599;</a></div></div>'
        for n, sub, qty, cost, vendor, url in [
            ("Crazyflie 2.1+", "29 g &middot; 7 min air &middot; 40 min charge", "1", "$240", "Bitcraze", "https://store.bitcraze.io/products/crazyflie-2-1-plus"),
            ("250 mAh LiPo cells", "the battery magazine &mdash; swap, do not wait", "4-6", "$6.50 ea", "Bitcraze", "https://store.bitcraze.io/products/250mah-lipo-battery-including-500ma-usb-charger"),
            ("Qi 1.2 charging deck", "optional &middot; 5 g &middot; eats the belly", "1", "$38", "Bitcraze", "https://store.bitcraze.io/products/qi-1-2-wireless-charging-deck"),
            ("Flow deck v2", "optical-flow position hold", "1", "$55 (OOS)", "Bitcraze", "https://store.bitcraze.io/products/flow-deck-v2"),
            ("Multi-ranger deck", "obstacle sensing", "1", "$95", "Bitcraze", "https://store.bitcraze.io/products/multi-ranger-deck"),
            ("Crazyradio 2.0", "ground link", "1", "$43 (OOS)", "Bitcraze", "https://store.bitcraze.io/products/crazyradio-2-0"),
            ("Qi pad + 10,000 mAh bank", "case power", "1", "~$35", "Amazon", "https://www.amazon.com/s?k=qi+wireless+charging+module+5w+coil"),
            ("ESP32-S3 + micro servo", "powered lid latch", "1", "~$20", "Amazon", "https://www.amazon.com/s?k=ESP32-S3+devkit+sg90+micro+servo"),
            ("Pelican 1030 / printed shell", "the Nest", "1", "~$25-40", "Amazon", "https://www.amazon.com/s?k=pelican+micro+case+1030"),
        ]
    )
    + '</div>'
    '<div style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px;'
    'border:1px solid rgba(139,92,246,.3);border-radius:10px;background:rgba(139,92,246,.06);margin:0 0 6px">'
    '<span style="font-weight:700">Estimated starter total</span>'
    '<span style="font-weight:700;color:#c4b5fd">~$600 full &middot; ~$340 minimum</span></div>'
    '<div style="font-size:11.5px;color:var(--faint);margin:0 0 20px">'
    'Prices checked 2026-12-23 against the Bitcraze store feed; several decks are out of stock, so the '
    'build order may have to start with aircraft + Qi deck and add sensing later. Cheap path: Air65 II + '
    'ELRS RX + printed case is about $160 with no autonomy.</div>'
    '<div style="display:flex;align-items:center;gap:8px;margin:0 0 10px">'
    '<span style="width:8px;height:8px;border-radius:50%;background:#f472b6"></span>'
    '<span style="font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#f9a8d4;font-weight:700">'
    'Flying it in NYC</span></div>'
    '<div style="font-size:12.5px;color:#d6deef;line-height:1.6;margin:0 0 14px">'
    'Under 250 g means <b>no FAA registration</b> &mdash; and nothing else. Recreational flight still needs a '
    'TRUST certificate, visual line of sight, and airspace authorization under the Class B shelves that cover '
    'most of the city.</div>'
    '<div style="font-size:12.5px;color:#d6deef;line-height:1.6;margin:0 0 14px">'
    'Separately, <b>NYC Admin Code &sect; 10-126(c)</b> makes it unlawful to take off or land anywhere in the '
    'city outside a DOT- or Port Authority-designated place, and &sect; 10-126(i) makes that a misdemeanor. '
    'There is no weight threshold in that section: 27 g and 27 kg are treated identically. The rule names the '
    'ground, not the air &mdash; which is precisely the action a wearable launcher performs.</div>'
    '<div style="font-size:12.5px;color:#d6deef;line-height:1.6;margin:0 0 24px">'
    'A legal path exists: <b>38 RCNY Chapter 24</b> permits (apply 30 days ahead, $150 fee, Part 107 operator '
    'credential, $2M/$4M liability insurance), plus Parks model-aircraft fields under Admin Code &sect; 18-146(c). '
    'Violations run $250 / $500 / $1,000 civil under &sect; 24-07, with the &sect; 10-126 misdemeanor preserved on '
    'top. Practical read: build and demo indoors, test the carry-and-launch loop out of city, and treat the '
    'street-launch version as the one thing that is genuinely illegal &mdash; because of the takeoff, not the mass.</div>'
)

ENTRY = (
    '  {slug:"mote",name:"Mote",color:"#8B5CF6",url:null,repo:"/root/MonoClaw/mote",status:"proto",\n'
    '   tagline:"Concealed micro-drones you wear.",\n'
    '   desc:"Mote is a body-carried nano-drone system: a hard concealable case that rides a backpack strap, '
    'thigh panel or back strap, keeps a nano quadcopter charged on a wireless Qi pad, and pops it into the air '
    'on a gesture from the Arc wrist strip. Three decoupled subsystems \\u2014 Air (the quad: Crazyflie 2.1+ for '
    'autonomy, ESP-Drone as the crash-test article), Nest (case, charger, three competing carry mounts) and '
    'Nerve (Arc gesture \\u2192 OpenHome cloud agent \\u2192 flight intent). Safety is local by design: two-gesture '
    'arm, auto-land on link loss, onboard geofence, and a KILL that never depends on the cloud being reachable.",\n'
    '   hero:"/avatars/mote.png",aliases:["mote","drone","drones","nano-drone","concealable-drones"],\n'
    '   pinned:' + repr(PINNED).replace("\\", "\\\\") + '},\n'
)


def main() -> int:
    src = open(TARGET, encoding="utf-8").read()

    if 'slug:"mote"' in src:
        src = re.sub(r'  \{slug:"mote".*?\n(?=  \{slug:)', "", src, flags=re.S)
        print("removed existing mote entry")

    anchor = '  {slug:"lumen"'
    if anchor not in src:
        print("ERROR: anchor not found", file=sys.stderr)
        return 1

    shutil.copy2(TARGET, TARGET + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
    src = src.replace(anchor, ENTRY + anchor, 1)
    open(TARGET, "w", encoding="utf-8").write(src)
    print("inserted mote entry")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
