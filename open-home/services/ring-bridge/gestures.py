#!/usr/bin/env python3
"""
openhome ring gestures — a pure state machine over accelerometer samples.

No Bluetooth in this file, on purpose. Everything here is a function of
(x, y, z, t), which means the whole thing is testable against synthetic traces
with no ring present — see test_gestures.py. When the real ring arrives the only
new thing is where the samples come from.

WHAT WE TOOK FROM THE PRIOR ART

Georgescortas/ring_control got several things right and we keep them:

  - Auto-calibrate the resting magnitude instead of hard-coding 1g. The ring
    reads ~8192 counts per g, but the rest value drifts per unit and per
    temperature.
  - Adapt that rest value ONLY while quiet, so a gesture never moves the
    reference it is being measured against.
  - Hysteresis: after a jolt, the signal must fall back inside a release band
    before the next jolt counts. Without it one tap rings as three.
  - Read hand ORIENTATION from before the gesture started, not during it. A
    moving hand produces samples that look like pure gravity mid-swing while
    the wrist has already turned — so that reading is a confident lie.

WHAT WE DO DIFFERENTLY

  - ONE mechanism for all tap counts. ring_control has separate "single" and
    "double" modes and fires the moment the second tap lands. We count jolts
    into a burst and fire when the burst ENDS, which gives double and triple
    from the same code and makes "was that two or three" a real question we can
    answer instead of a race.
  - (MUSIC MODE REMOVED, 30 Nov.) A modal music mode used to live here: a
    double tap opened a window in which wrist roll set the volume. Over 23
    hours of wear the hub counted 353 entries and 4280 volume events against
    356 double taps — every wake armed the window, and the arm movement that
    follows a tap drove roughly twelve volume events per wake. Removed from
    the TypeScript port in the same commit; these two files must stay
    identical or the same knock means different things on different radios.

THE SAMPLE RATE PROBLEM, STATED HONESTLY

ring_control's own comment on their double-tap: "Limited by the ring's low
sample rate, so a natural fast double-tap may not register." Their timing
window is 60 ms to 1200 ms — they had to stretch the upper bound to 1.2
SECONDS, which makes it "two deliberate taps", not a double-tap.

At the 12 Hz the stock protocol allows, one sample is 83 ms, so a natural
200 ms double-tap is two or three samples apart and the spike itself may fall
entirely between samples. test_gestures.py measures exactly where this falls
over at 12 Hz versus the ~250 Hz firmware could do. That measurement is the
argument for flashing, and it is ours rather than inherited.
"""
from __future__ import annotations

import math
import statistics
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Literal

# Counts per g, from the prior art and the STK8321 datasheet's ±2g/12-bit mode.
# Only used for human-readable logging; nothing depends on it being exact,
# because the rest level is calibrated rather than assumed.
COUNTS_PER_G = 8192.0

GestureKind = Literal["tap", "double_tap", "triple_tap", "hold"]


@dataclass(frozen=True)
class Sample:
    x: float
    y: float
    z: float
    t: float          # seconds, monotonic

    @property
    def mag(self) -> float:
        return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)


@dataclass(frozen=True)
class Gesture:
    kind: GestureKind
    at: float
    #: hand orientation from BEFORE the gesture, when we could get it
    orientation: tuple[float, float, float] | None = None


@dataclass
class Config:
    # --- jolt detection ---
    #: |mag - rest| above this counts as a jolt. In counts against 8192/g,
    #: so it reads as a fraction of g. 1200 was 0.146g -- inside the band of
    #: ordinary arm movement, which produced 48 phantom taps in 30 minutes of
    #: wear on 30 Nov. 2600 is 0.32g: above normal motion, below a real tap.
    jolt: float = 2600.0
    #: must fall back inside this band before another jolt can count
    release: float = 1200.0
    #: a much tighter band, for deciding a reading is TRULY still
    still: float = 500.0

    # --- burst counting ---
    #: two jolts closer together than this are one tap seen twice
    min_gap: float = 0.05
    #: a burst ends after this much quiet; then we report how many taps it had
    burst_end: float = 0.55
    #: taps further apart than this start a new burst instead of extending one
    max_gap: float = 0.90
    #: ignore everything for this long after reporting, so a report cannot echo
    refractory: float = 0.40

    # --- hold ---
    #: sustained deviation for this long, with no second tap, is a hold
    # HOLD IS NOT A SUSTAINED JOLT. An accelerometer measures acceleration,
    # not force: pressing a finger on the ring and keeping it there is a static
    # load and is invisible to it. Requiring dev >= jolt (0.32 g) continuously
    # for 1.4 s asked for something a real hold never produces -- 0 of 6
    # recorded holds were detected, while the 127 "holds" the hub logged in
    # ordinary wear were arm movement clearing 0.32 g for over a second.
    # Measured from six clips, a hold is a sustained MODEST disturbance,
    # mostly 600-2600 counts, lasting a second or more. So: a floor to stay
    # above, not a ceiling to clear. Grid-searched over 43 labelled clips.
    # Keep identical to DEFAULT_CONFIG in gestures.ts.
    hold_time: float = 0.80
    #: the level a hold stays ABOVE -- deliberately below `release`
    hold_floor: float = 1000.0
    #: samples allowed to dip under hold_floor without ending the run
    hold_quiet: int = 1

    # --- calibration ---
    calibrate_n: int = 15
    #: how fast the rest value tracks drift, while quiet only
    rest_alpha: float = 0.02

    # --- orientation ---
    orientation_lead: float = 0.30
    orientation_max_age: float = 4.0


class Engine:
    """Feed samples, get gestures. Deterministic: same input, same output."""

    def __init__(self, on_gesture: Callable[[Gesture], None],
                 cfg: Config | None = None) -> None:
        self.cfg = cfg or Config()
        self.emit = on_gesture
        self.rest: float | None = None
        self._calib: list[float] = []
        self._armed = True
        self._burst: list[float] = []          # jolt times in the current burst
        self._last_report = -1e9
        self._still: deque[tuple[float, tuple[float, float, float]]] = deque()
        self._above_since: float | None = None  # for hold
        self._hold_fired = False
        self._quiet_run = 0            # samples under hold_floor inside a hold

    # ---- orientation -----------------------------------------------------
    def _orientation_before(self, when: float):
        """The pose from just before `when`, or None if nothing usable.

        Two exclusions, both from ring_control's hard-won experience: readings
        after the gesture began are a lie (mid-swing looks like gravity), and
        stale readings are worse than none (they describe where your hand was
        minutes ago, confidently and wrongly).
        """
        cutoff = when - self.cfg.orientation_lead
        usable = [(t, v) for t, v in self._still if t <= cutoff]
        if not usable:
            return None
        if when - usable[-1][0] > self.cfg.orientation_max_age:
            return None
        recent = [v for _, v in usable[-8:]]
        n = len(recent)
        return (sum(v[0] for v in recent) / n,
                sum(v[1] for v in recent) / n,
                sum(v[2] for v in recent) / n)

    # ---- main ------------------------------------------------------------
    def feed(self, s: Sample) -> None:
        mag = s.mag

        if self.rest is None:
            self._calib.append(mag)
            if len(self._calib) >= self.cfg.calibrate_n:
                self.rest = statistics.median(self._calib)
            return

        dev = abs(mag - self.rest)
        quiet = dev < self.cfg.release

        if quiet:
            # Track drift, but only while nothing is happening.
            self.rest += self.cfg.rest_alpha * (mag - self.rest)
            self._armed = True
            # _above_since and _hold_fired are NOT cleared here: hold_floor
            # sits BELOW release, so a sample inside a good hold also counts
            # as quiet, and clearing the run here would reset the hold clock
            # on almost every sample. The hold branch owns both.

        if dev < self.cfg.still:
            self._still.append((s.t, (s.x, s.y, s.z)))
            while self._still and s.t - self._still[0][0] > 15.0:
                self._still.popleft()

        # --- hold: a sustained run above hold_floor, NOT above jolt ---
        # The len(_burst) <= 1 guard matters more now the floor is low:
        # without it a triple tap satisfies the hold run before the third tap
        # lands, fires hold, and _close_burst then discards the burst --
        # turning "stop talking" into "wake up".
        if dev >= self.cfg.hold_floor:
            if self._above_since is None:
                self._above_since = s.t
            self._quiet_run = 0
            if (not self._hold_fired
                    and s.t - self._above_since >= self.cfg.hold_time
                    and len(self._burst) <= 1):
                self._hold_fired = True
                self._report("hold", s.t, self._above_since)
                return
        elif self._above_since is not None:
            self._quiet_run += 1
            if self._quiet_run > self.cfg.hold_quiet:
                self._above_since = None
                self._quiet_run = 0
                self._hold_fired = False

        # --- burst accounting ---
        if self._burst:
            gap = s.t - self._burst[-1]
            if gap > self.cfg.burst_end:
                self._close_burst(s.t)
            elif gap > self.cfg.max_gap:
                self._close_burst(s.t)

        if s.t - self._last_report < self.cfg.refractory:
            return
        if dev < self.cfg.jolt or not self._armed:
            return

        # A jolt. Hysteresis means we will not count again until it settles.
        self._armed = False
        if self._burst and s.t - self._burst[-1] < self.cfg.min_gap:
            return                      # same tap, seen twice
        self._burst.append(s.t)

    def _close_burst(self, now: float) -> None:
        n = len(self._burst)
        start = self._burst[0] if self._burst else now
        self._burst = []
        if n == 0 or self._hold_fired:
            return
        kind: GestureKind = "tap" if n == 1 else "double_tap" if n == 2 else "triple_tap"
        self._report(kind, now, start)

    def _report(self, kind: GestureKind, now: float, event_start: float) -> None:
        self._last_report = now
        self.emit(Gesture(kind=kind, at=now,
                          orientation=self._orientation_before(event_start)))

    def tick(self, now: float) -> None:
        """Call when samples stop arriving, so a trailing burst still closes."""
        if self._burst and now - self._burst[-1] > self.cfg.burst_end:
            self._close_burst(now)

