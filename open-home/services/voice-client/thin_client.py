#!/usr/bin/env python3
"""
openhome voice client — thin.

The only thing that happens on this box is the wake word. Everything after it
is the hub's job: /agent/audio transcribes, decides and speaks the answer on
the room speaker. That is deliberate — the previous client carried its own
speech-to-text, its own text-to-speech and its own ducking, so every fix had
to be made twice and the two drifted. One brain, one audio path.

Flow:
    arecord -> openWakeWord ("hey jarvis") -> record until you stop talking
            -> POST the wav to the hub -> the hub answers out loud.

Run:
    /opt/openhome-voice/.venv/bin/python thin_client.py
Config: /home/pi/.openhome/voice.env (see VoiceConfig below).
"""
from __future__ import annotations

import base64
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import wave
from collections import deque

import numpy as np
import requests

RATE = 16_000
FRAME = 1280                      # 80 ms at 16 kHz — openWakeWord's frame size
MIC = os.environ.get("MIC_ALSA", "plughw:CARD=A21,DEV=0")
HUB = os.environ.get("OPEN_HOME_URL", "http://127.0.0.1:4700").rstrip("/")
PASSWORD = os.environ.get("OPEN_HOME_PASSWORD", "")
# openWakeWord 0.4.0 takes model FILE PATHS, not names, and ships the models
# inside the package — "hey_jarvis_v0.1.onnx" is already on disk. (0.5+ has
# download_models() and name-based loading, but it needs tflite-runtime, which
# has no wheel for this Pi's Python 3.13. 0.4.0 is ONNX-only, which is exactly
# what works here.)
WAKE_MODEL = os.environ.get("WAKE_MODEL", "hey_jarvis")
WAKE_THRESHOLD = float(os.environ.get("WAKE_THRESHOLD", "0.5"))

# How long to keep listening after the wake word, and when to decide you have
# stopped talking. The grace is generous because people pause before speaking.
MAX_UTTERANCE_S = float(os.environ.get("MAX_UTTERANCE_S", "12"))
ONSET_GRACE_S = float(os.environ.get("ONSET_GRACE_S", "5.0"))
SILENCE_END_S = float(os.environ.get("SILENCE_END_S", "0.6"))
# Speech must stand this many times above the measured room noise to count.
# A fixed number cannot work — the floor moves with the music, the fridge and
# the time of day — and setting it below ambient means end-of-speech never
# fires and every utterance runs to the cap.
SPEECH_OVER_NOISE = float(os.environ.get("SPEECH_OVER_NOISE", "2.2"))
# Floor and ceiling for the derived threshold, so a freak-quiet or very loud
# moment cannot make it useless.
SILENCE_RMS_MIN = float(os.environ.get("SILENCE_RMS_MIN", "300"))
SILENCE_RMS_MAX = float(os.environ.get("SILENCE_RMS_MAX", "4000"))
# After the hub answers, ignore the mic: the reply is playing on the speaker
# in this room and we would otherwise transcribe ourselves.
COOLDOWN_S = float(os.environ.get("COOLDOWN_S", "1.5"))
# A conversation is capped so a misheard follow-up cannot trap the mic open.
MAX_TURNS = int(os.environ.get("MAX_TURNS", "6"))
# After the house asks you something it waits this long for an answer before
# giving up and going back to the wake word.
FOLLOWUP_GRACE_S = float(os.environ.get("FOLLOWUP_GRACE_S", "6.0"))
# How long to wait for playback to BEGIN before assuming there is none. Must
# exceed synthesis time (~1s) or the client races the reply it just asked for.
SPEECH_START_WAIT_S = float(os.environ.get("SPEECH_START_WAIT_S", "6.0"))
# Bluetooth lag: the speaker is still emitting after the player process exits.
SPEECH_TAIL_S = float(os.environ.get("SPEECH_TAIL_S", "0.6"))
# Wake-word threshold while the house is SPEAKING, for interrupting it. Higher
# than the idle one: the mic is hearing our own voice out of the same speaker,
# and a false positive cuts a reply off mid-word.
BARGE_THRESHOLD = float(os.environ.get("BARGE_THRESHOLD", "0.65"))
# Frames of fresh audio that must pass through the wake model before a barge-in
# is believed. See BargeIn.arm(): without this it re-detects the wake word that
# is still sitting in the model's feature window and kills its own reply.
BARGE_WARMUP_FRAMES = int(os.environ.get("BARGE_WARMUP_FRAMES", "25"))
# A single loud frame is not speech. "Oh" and "you" (peak RMS 486 and 598, just
# over a 300-500 threshold) each cost a model round-trip and got answered with
# "Sorry, I didn't get that" out loud. Real words cover several frames.
MIN_SPEECH_FRAMES = int(os.environ.get("MIN_SPEECH_FRAMES", "4"))
# How far over the threshold a burst must peak to count as speech on
# fewer than MIN_SPEECH_FRAMES frames. See the guard below.
LOUD_SPEECH_RATIO = float(os.environ.get("LOUD_SPEECH_RATIO", "5.0"))
# A second way in, for things that are not a wake word: the ring's double tap,
# or a push-to-talk button in the app. The hub sends a UDP datagram here.
#
# UDP to localhost rather than polling an endpoint, because this loop already
# reads a 80 ms frame every 80 ms — checking a non-blocking socket alongside it
# costs one syscall and bounds the latency at one frame. Polling HTTP would cost
# hundreds of pointless requests and bound it at the poll interval instead.
WAKE_PORT = int(os.environ.get("OPEN_HOME_WAKE_PORT", "4799"))
# A USB audio device can wedge in two different ways, and both of them killed
# this client silently on 28 Nov:
#
#   1. It accepts an open and then never delivers a frame. read_frame() blocks
#      on the pipe forever, so the loop stops — wake word AND the ring's UDP
#      poke alike — with nothing after "listening" in the log.
#   2. Something else holds the device, so every open returns EOF at once and
#      the reopen path spins once a second indefinitely (2,800 identical lines).
#
# Neither is recoverable from inside the loop, so a watchdog thread owns both:
# it kills arecord when frames stall, and escalates to MIC_RESET_CMD when
# reopening alone is clearly not working. Set MIC_RESET_CMD to a command that
# re-enumerates the device at the USB level; empty disables the escalation.
MIC_STALL_S = float(os.environ.get("MIC_STALL_S", "6"))
# How long a *flowing* stream may stay digitally silent before we treat the
# device as broken. A working mic always has a noise floor -- this room
# measured 147 RMS with nobody in it -- so frames of exact zero are a fault,
# never a quiet room. On 2026-12-02 the AIRHUG delivered pure zeros for two
# minutes across eleven ring wakes; the stall watchdog below never fired
# because frames were arriving normally, just empty.
MIC_SILENT_S = float(os.environ.get("MIC_SILENT_S", "20"))
# Silence played ahead of every cue, to cover Bluetooth A2DP transport
# acquisition. See play_raw() for the measurement behind this.
PREROLL_S = float(os.environ.get("SPEAK_PREROLL_S", "0.6"))
MIC_RESET_CMD = os.environ.get("MIC_RESET_CMD", "").strip()
MIC_RESET_AFTER = int(os.environ.get("MIC_RESET_AFTER", "3"))


def log(*a: object) -> None:
    print(f"[voice {time.strftime('%H:%M:%S')}]", *a, flush=True)


def open_wake_socket() -> "socket.socket | None":
    """Non-blocking UDP listener for externally triggered wakes."""
    try:
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sk.bind(("127.0.0.1", WAKE_PORT))
        sk.setblocking(False)
        log(f"external wake listening on udp 127.0.0.1:{WAKE_PORT}")
        return sk
    except OSError as e:
        # Not fatal: the wake word still works, we just cannot be poked.
        log(f"could not bind wake socket: {e}")
        return None


def wake_requested(sk: "socket.socket | None") -> str | None:
    """Drain the socket. Returns the reason if something asked for a wake.

    Drains rather than reads once, so a burst of datagrams is one wake and not
    a queue of them.
    """
    if sk is None:
        return None
    why = None
    while True:
        try:
            data, _ = sk.recvfrom(512)
        except (BlockingIOError, InterruptedError):
            return why
        except OSError:
            return why
        try:
            why = (json.loads(data.decode("utf-8")) or {}).get("wake") or "external"
        except Exception:
            why = "external"


class Hub:
    """The hub session. Re-authenticates on 401 rather than dying."""

    def __init__(self) -> None:
        self.s = requests.Session()
        self.token = ""

    def login(self) -> bool:
        if not PASSWORD:
            return True  # hub has no gate configured
        try:
            r = self.s.post(f"{HUB}/login", data={"password": PASSWORD},
                            headers={"Accept": "application/json"}, timeout=8)
            self.token = (r.json() or {}).get("token", "")
            if self.token:
                self.s.cookies.set("oh_auth", self.token)
            return bool(self.token)
        except Exception as e:
            log("login failed:", e)
            return False

    def listening(self, on: bool) -> None:
        """Tell the hub to duck (or restore) the music while we listen."""
        try:
            self.s.post(f"{HUB}/speak/listening", json={"on": on}, timeout=4)
        except Exception as e:
            log("duck call failed:", e)

    def stop_speaking(self) -> None:
        """Cut the reply off mid-sentence — and drop anything queued behind it."""
        try:
            self.s.post(f"{HUB}/speak/stop", json={}, timeout=4)
        except Exception as e:
            log("stop call failed:", e)

    def wake_actions(self) -> None:
        """Everything the hub should do the instant the wake word fires.

        Run on a thread, because `beep()` blocks for the length of the cue plus
        the Bluetooth latency — call this after it and the music stays at full
        volume for most of a second while you are already talking, which is
        exactly the lag that felt broken. Overlapping the two means the duck
        lands *during* the blip.

        Stopping speech is unconditional and harmless when nothing is playing:
        it is what makes "Hey Jarvis" an interrupt. Saying the wake word while
        the morning report is grinding on should shut it up immediately, not
        after the paragraph.
        """
        self.stop_speaking()
        self.listening(True)

    def _speaking(self) -> bool:
        try:
            return bool(self.s.get(f"{HUB}/speak/status", timeout=4).json().get("speaking"))
        except Exception:
            return False

    def wait_until_quiet(self, listener: "BargeIn | None" = None,
                         timeout_s: float = 300.0) -> "tuple[float, bool]":
        """Block until the house has actually finished speaking.

        Two phases, and the first one is the whole point. The hub answers the
        HTTP request BEFORE it starts playing — synthesis takes about a second
        — so polling "are you speaking?" straight away sees False, returns
        immediately, and the client reopens the mic into the reply. That is not
        a theoretical race: it put the house in a feedback loop, transcribing
        its own voice as the next question for six turns running.

        So: wait for speech to START, then wait for it to STOP, then let the
        Bluetooth tail drain before trusting the mic again.

        If a `listener` is given, the mic keeps running through all of it and
        the wake word is still live — so you can talk over the reply instead of
        waiting it out. Returns (seconds, interrupted).
        """
        t0 = time.time()

        def hold(until: float, while_speaking: bool) -> bool:
            """Wait, watching for the wake word. True if it fired."""
            last_poll = 0.0
            while time.time() < until:
                if listener is not None:
                    if listener.poll():
                        return True
                else:
                    time.sleep(0.15)
                # The status poll is cheap but not free, and the mic has to stay
                # at real time or wake detection falls behind the room.
                if time.time() - last_poll > 0.3:
                    last_poll = time.time()
                    if self._speaking() is not while_speaking:
                        return False
            return False

        if hold(t0 + SPEECH_START_WAIT_S, while_speaking=False):
            return time.time() - t0, True
        if hold(time.time() + timeout_s, while_speaking=True):
            return time.time() - t0, True

        # The speaker is several hundred ms behind the process exiting.
        time.sleep(SPEECH_TAIL_S)
        return time.time() - t0, False

    def send_audio(self, wav: bytes) -> dict | None:
        body = {"audio": base64.b64encode(wav).decode(), "mime": "audio/wav"}
        for attempt in (1, 2):
            try:
                r = self.s.post(f"{HUB}/agent/audio", json=body, timeout=120)
                if r.status_code == 401 and attempt == 1:
                    self.login()
                    continue
                return r.json()
            except Exception as e:
                log("hub error:", e)
                return None
        return None


def to_wav(frames: list[np.ndarray]) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.concatenate(frames).astype(np.int16).tobytes())
    return buf.getvalue()


def reset(oww) -> None:
    """Clear the score history so one wake word cannot fire twice."""
    try:
        oww.reset()
    except AttributeError:
        # 0.4.0 has no reset(); clearing the per-model buffers does the same.
        for buf in getattr(oww, "prediction_buffer", {}).values():
            buf.clear()


# A real recorded cue if one is installed, else a synthesised tone. Matthew
# downloaded a blip; it is nicer than a sine wave and, more usefully, it is
# instantly recognisable as "I am listening" rather than "something beeped".
BLIP = os.environ.get("BLIP_FILE", "/opt/openhome-voice/blip.raw")


def play_raw(data: bytes) -> None:
    """Play 16 kHz mono PCM through PipeWire.

    -D pipewire is not optional: `aplay -L` on this Pi reports the default
    device as "null — Discard all samples", so a bare aplay sends the cue
    nowhere and the wake word looks dead.

    The leading silence is not padding. The speaker is Bluetooth, and its A2DP
    transport goes idle between sounds; the first audio after a quiet spell is
    played *while* the transport is still being acquired, so it is thrown away.
    Measured on 29 Nov with an acoustic round trip (play through the X10, record
    the room mic, FFT for the tone): cold, the tone was inaudible -- 0 energy at
    880Hz. After a throwaway sound to warm the transport, the same tone came
    back 7.1x above the noise floor with the transport reading "active".

    The wake cue is, by definition, the first sound after a quiet spell, so it
    was the single sound most reliably swallowed -- which is exactly the "I
    double tap and hear no beep" report. Silence costs nothing audible and
    covers the acquisition window.
    """
    lead = b"\0" * (2 * int(RATE * PREROLL_S))
    try:
        subprocess.run(
            ["aplay", "-q", "-D", "pipewire", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw", "-"],
            input=lead + data, timeout=3 + PREROLL_S,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def tone(freq: int = 880, ms: int = 120, vol: float = 0.25) -> bytes:
    n = int(RATE * ms / 1000)
    t = np.arange(n) / RATE
    # Fade the edges or it clicks, which sounds like a fault rather than a cue.
    env = np.minimum(1.0, np.minimum(np.arange(n), n - np.arange(n)) / (RATE * 0.01))
    return (np.sin(2 * np.pi * freq * t) * env * vol * 32767).astype(np.int16).tobytes()


_blip_cache: "bytes | None" = None


def beep(freq: int = 880, ms: int = 120, vol: float = 0.25) -> None:
    """The cue that says the house is listening."""
    global _blip_cache
    if _blip_cache is None:
        try:
            with open(BLIP, "rb") as fh:
                _blip_cache = fh.read()
            log(f"wake cue: {BLIP} ({len(_blip_cache) / 32000:.2f}s)")
        except OSError:
            _blip_cache = b""
            log("wake cue: no blip file, using a tone")
    play_raw(_blip_cache or tone(freq, ms, vol))


# Shared with the watchdog thread: the live arecord, and when a read last
# returned. A one-element list rather than a global so the thread sees writes
# from the loop without either side taking a lock for a single word.
_mic_proc: list["subprocess.Popen | None"] = [None]
_mic_clock = [time.time()]


def open_mic() -> subprocess.Popen:
    proc = subprocess.Popen(
        ["arecord", "-D", MIC, "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw", "-q"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    _mic_proc[0] = proc
    _mic_clock[0] = time.time()
    return proc


# Last time the mic produced a frame with any sound in it. See MIC_SILENT_S.
_mic_sound = [time.time()]


def read_frame(mic: subprocess.Popen) -> np.ndarray | None:
    raw = mic.stdout.read(FRAME * 2)  # type: ignore[union-attr]
    # Stamped after the read, so a read that is still blocked leaves the clock
    # old and the watchdog can see the stall. Every caller goes through here,
    # so mid-conversation capture() is covered as well as the idle loop.
    _mic_clock[0] = time.time()
    if not raw or len(raw) < FRAME * 2:
        return None
    buf = np.frombuffer(raw, dtype=np.int16)
    # Any non-zero sample means the capture path is alive. Checked here because
    # this is the one place every frame passes through.
    if buf.any():
        _mic_sound[0] = time.time()
    return buf


def reset_mic_device(why: str) -> None:
    if not MIC_RESET_CMD:
        log(f"{why}, and MIC_RESET_CMD is not set — cannot re-enumerate the device")
        return
    log(f"{why} — running MIC_RESET_CMD")
    try:
        r = subprocess.run(MIC_RESET_CMD, shell=True, timeout=40,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log(f"mic reset exited {r.returncode}: "
            f"{r.stdout.decode('utf-8', 'replace').strip()[:200] or '(no output)'}")
    except Exception as e:
        log(f"mic reset failed: {e}")


def mic_watchdog() -> None:
    """Kill arecord when the device stops delivering, so the loop can recover.

    The loop's own reopen path only runs when a read *returns*. A device that
    blocks forever never gets there, which is why this has to be a separate
    thread rather than a check inside read_frame.

    TWO counters, not one (fixed 2026-12-21). They cover different faults and
    must be cleared by different evidence:

      * idle_stalls  -- no frame arrived at all. Cleared by any frame.
      * silent_stalls -- frames arrive but carry pure zeros. Cleared ONLY by a
        frame with sound in it, arriving after the most recent kill.

    Sharing one counter is what made MIC_RESET_CMD unreachable: the idle branch
    ran `stalls = 0` every second a frame arrived, and in the digital-silence
    fault frames arrive normally. The counter was wiped ~20x between the
    20-second silence detections, so the logs only ever read "(stall 1)" and
    the USB re-enumeration never ran once -- through an entire morning of a
    dead mic. Proven both ways in scripts/test_mic_watchdog_counter.py.

    The watchdog also must not advance _mic_sound itself. Only a frame with
    `buf.any()` may move it; otherwise the watchdog manufactures its own proof
    of life and the next check starts from a clean slate. The post-kill grace
    window is tracked separately in last_silence_kill.
    """
    silent_stalls = 0
    idle_stalls = 0
    last_silence_kill = 0.0
    while True:
        time.sleep(1.0)
        proc = _mic_proc[0]
        if proc is None or proc.poll() is not None:
            continue
        now = time.time()

        # Real audio since the last kill is the only thing that clears the
        # silence counter.
        if _mic_sound[0] > last_silence_kill:
            silent_stalls = 0

        # A stream that flows but carries nothing is just as dead as one that
        # stopped, and it is the failure the stall check cannot see.
        mute = now - max(_mic_sound[0], last_silence_kill)
        if mute >= MIC_SILENT_S:
            silent_stalls += 1
            log(f"mic delivering digital silence for {mute:.0f}s "
                f"(silent stall {silent_stalls}/{MIC_RESET_AFTER}) "
                f"— killing arecord")
            last_silence_kill = now
            _mic_clock[0] = now
            try:
                proc.kill()
            except Exception:
                pass
            if silent_stalls >= MIC_RESET_AFTER:
                reset_mic_device(
                    f"mic silent {silent_stalls} times in a row")
                silent_stalls = 0
                last_silence_kill = time.time()
            continue

        idle = now - _mic_clock[0]
        if idle < MIC_STALL_S:
            idle_stalls = 0
            continue
        idle_stalls += 1
        log(f"mic stalled {idle:.0f}s with no frame "
            f"(idle stall {idle_stalls}/{MIC_RESET_AFTER}) — killing arecord")
        # Pushed forward so the next second does not re-fire before the loop's
        # reopen has had a chance to land.
        _mic_clock[0] = now
        try:
            proc.kill()
        except Exception:
            pass
        if idle_stalls >= MIC_RESET_AFTER:
            reset_mic_device(f"mic stalled {idle_stalls} times in a row")
            idle_stalls = 0


class NoiseFloor:
    """Rolling estimate of the room while nobody is talking.

    Only fed from idle frames (before a wake word), which are not speech by
    definition. The median ignores the occasional door slam that would drag a
    mean upwards for minutes."""

    def __init__(self, seconds: float = 4.0) -> None:
        self.buf: deque[float] = deque(maxlen=int(seconds * RATE / FRAME))

    def add(self, v: float) -> None:
        self.buf.append(v)

    @property
    def level(self) -> float:
        return float(np.median(self.buf)) if self.buf else 0.0

    @property
    def threshold(self) -> float:
        t = self.level * SPEECH_OVER_NOISE
        return float(min(max(t, SILENCE_RMS_MIN), SILENCE_RMS_MAX))


class BargeIn:
    """The wake word, still listening while the house is talking.

    Being unable to interrupt is the difference between an assistant and a
    recording. The morning report is a couple of minutes long; if the only way
    out is to wait for it, you stop asking for it.

    The catch is that the microphone and the speaker are in the same room, so
    this model is now listening to our own voice. Hence a higher threshold than
    the idle one: a false positive here truncates a reply mid-word, which is
    more annoying than a missed interrupt.
    """

    def __init__(self, oww, key: str, threshold: float) -> None:
        self.oww = oww
        self.key = key
        self.threshold = threshold
        self.mic: "subprocess.Popen | None" = None
        self.score = 0.0
        self.fresh = 0

    def arm(self) -> None:
        """Start watching, ignoring whatever is still in the model's window.

        This is the whole reason barge-in was firing on the house's own voice
        0.2s into a reply, at scores of 0.79 and 0.99 — it was re-detecting
        MATTHEW'S ORIGINAL WAKE WORD. openWakeWord keeps a rolling window of
        audio features, capture() never calls predict() so the window is never
        advanced, and reset() in 0.4.0 only clears the prediction buffer, not
        the features behind it. The first prediction after resuming replayed
        "hey jarvis" from a minute earlier.

        So: discard detections until enough new frames have gone through to
        have completely replaced that window.
        """
        reset(self.oww)
        self.fresh = 0

    def poll(self) -> bool:
        """Consume one frame. True if the wake word fired."""
        if self.mic is None:
            time.sleep(0.08)
            return False
        f = read_frame(self.mic)
        if f is None:
            time.sleep(0.08)
            return False
        s = self.oww.predict(f).get(self.key, 0.0)
        self.fresh += 1
        # The model's window is about 1.4s; 25 frames is 2s, comfortably past it.
        if self.fresh < BARGE_WARMUP_FRAMES:
            return False
        if s >= self.threshold:
            self.score = s
            reset(self.oww)
            return True
        return False


def rms(frame: np.ndarray) -> float:
    # float64 first: int16 squared overflows and reports silence for loud audio.
    return float(np.sqrt(np.mean(frame.astype(np.float64) ** 2)))


def capture(mic: subprocess.Popen, grace_s: float, thresh: float,
            seed: "np.ndarray | None" = None) -> "list[np.ndarray] | None":
    """Record until the speaker stops, or until `grace_s` passes with no speech.

    `seed` is the frame that triggered the wake word, kept so the first syllable
    after it is not clipped."""
    frames: list[np.ndarray] = [seed] if seed is not None else []
    started = time.time()
    last_voice = started
    heard = False
    while True:
        f = read_frame(mic)
        if f is None:
            return frames or None
        frames.append(f)
        now = time.time()
        if rms(f) > thresh:
            heard = True
            last_voice = now
        if now - started > MAX_UTTERANCE_S:
            break
        if heard and now - last_voice > SILENCE_END_S:
            break
        if not heard and now - started > grace_s:
            break
    return frames


def find_model(name: str) -> str:
    """Locate the bundled .onnx for a wake word, e.g. hey_jarvis -> .../hey_jarvis_v0.1.onnx."""
    import openwakeword
    root = os.path.join(os.path.dirname(openwakeword.__file__), "resources", "models")
    for fn in sorted(os.listdir(root)):
        if fn.startswith(name) and fn.endswith(".onnx"):
            return os.path.join(root, fn)
    raise FileNotFoundError(f"no bundled model for {name!r} in {root}")


def main() -> int:
    from openwakeword.model import Model

    model_path = find_model(WAKE_MODEL)
    log(f"mic={MIC} hub={HUB} wake={os.path.basename(model_path)} threshold={WAKE_THRESHOLD}")
    oww = Model(wakeword_model_paths=[model_path])
    # The score key is the file stem, not the friendly name we were given.
    key = os.path.basename(model_path).rsplit(".", 1)[0]
    log("scoring key:", key)

    hub = Hub()
    hub.login()
    floor = NoiseFloor()
    barge = BargeIn(oww, key, BARGE_THRESHOLD)
    wake_sock = open_wake_socket()

    mic = open_mic()
    threading.Thread(target=mic_watchdog, daemon=True).start()
    log("listening")
    reopens = 0
    try:
        while True:
            frame = read_frame(mic)
            if frame is None:
                reopens += 1
                # Do not print this once a second forever. One line when it
                # starts, then a periodic count, so the log shows how long it
                # has been going instead of burying everything else.
                if reopens == 1 or reopens % 30 == 0:
                    log(f"mic ended — reopening (attempt {reopens})")
                mic.kill()
                time.sleep(1)
                # Reopening is not fixing it: something else owns the device or
                # it is wedged. Re-enumerate rather than spin here for an hour.
                if reopens % (MIC_RESET_AFTER * 10) == 0:
                    reset_mic_device(f"mic reopened {reopens} times without a frame")
                mic = open_mic()
                continue
            reopens = 0

            # Idle frame: this is the room, not speech. Use it to learn the floor.
            floor.add(rms(frame))

            # Poked from outside — the ring's double tap, or the app. Checked
            # before inference because it is cheaper and because a deliberate
            # gesture should not wait on a wake-word decision.
            external = wake_requested(wake_sock)

            scores = oww.predict(frame)
            if external is None and scores.get(key, 0.0) < WAKE_THRESHOLD:
                continue

            t_wake = time.time()
            thresh = floor.threshold
            if external is not None:
                # No wake word was said, so the room was quiet and the floor
                # estimate is the honest one to use. Nothing else differs: the
                # whole turn below runs identically, which is the point.
                log(f"wake by {external}  floor {floor.level:.0f} -> threshold {thresh:.0f}")
            else:
                log(f"wake ({scores[key]:.2f})  floor {floor.level:.0f} -> threshold {thresh:.0f}")
            reset(oww)
            # Duck (and interrupt any reply still playing) IN PARALLEL with the
            # cue. aplay blocks for the length of the blip plus Bluetooth
            # latency, so doing this afterwards left the music at full volume
            # for most of a second after the beep — which is the lag you hear.
            threading.Thread(target=hub.wake_actions, daemon=True).start()
            # The cue must not block the capture either. play_raw() runs aplay
            # synchronously and measured a steady ~1075 ms (0.6 s Bluetooth
            # preroll + a 0.27 s blip + transport latency). Until 2026-12-02 the
            # mic only opened after that, so anyone who squeezed the ring and
            # spoke straight away lost the first second of the sentence and the
            # tail fell under MIN_SPEECH_FRAMES -- logged as "nothing said" with
            # a peak RMS of 2000+. Wake-word users never saw it because saying
            # "hey jarvis" is itself the pause.
            threading.Thread(target=beep, daemon=True).start()
            log(f"  +{(time.time()-t_wake)*1000:.0f}ms cue done (duck fired in parallel)")

            # A conversation, not a command. The house decides when to keep the
            # mic open — it knows whether it just asked a question or simply
            # did what it was told — so the client only obeys the `listen` flag.
            first = True
            for turn in range(MAX_TURNS):
                grace = ONSET_GRACE_S if first else FOLLOWUP_GRACE_S
                seed = frame if (first and external is None) else None
                frames = capture(mic, grace, thresh, seed=seed)
                first = False
                if frames is None:
                    break

                peak = max((rms(f) for f in frames), default=0.0)
                loud = sum(1 for f in frames if rms(f) > thresh)
                # A short burst is noise at conversational level and speech
                # when it is loud. Measured on this mic: "Oh"/"you" and room
                # noise peak under 4.5x the threshold, while real speech runs
                # 6-7x. So a loud enough burst may clear the frame count, which
                # keeps the original "one loud frame is not speech" intent
                # without discarding a genuine short question.
                shout = peak >= thresh * LOUD_SPEECH_RATIO and loud >= 2
                if peak <= thresh or (loud < MIN_SPEECH_FRAMES and not shout):
                    log(f"nothing said (peak RMS {peak:.0f}, {loud} frame(s) over "
                        f"threshold {thresh:.0f}, need {MIN_SPEECH_FRAMES})")
                    break

                t_captured = time.time()
                wav = to_wav(frames)
                log(f"turn {turn + 1}: spoke {len(frames) * FRAME / RATE:.1f}s, "
                    f"peak RMS {peak:.0f}, +{(t_captured - t_wake):.1f}s from wake")

                r = hub.send_audio(wav)
                t_replied = time.time()
                if not r:
                    break
                # The number that matters: how long from YOU stopping talking
                # to the house having an answer ready.
                log(f"  +{(t_replied - t_captured):.1f}s hub round-trip "
                    f"(stt + agent + first audio)")
                log("  heard:", json.dumps(r.get("transcript", ""))[:120])
                log("  reply:", (r.get("reply") or "")[:120].replace("\n", " "))

                # Wait out the reply either way: even on the last turn we must
                # not leave the mic hot while the speaker is still talking.
                # The wake word stays live throughout, so a long answer can be
                # cut short rather than sat through.
                if (r.get("reply") or "").strip():
                    barge.mic = mic
                    barge.arm()
                    spoke_for, cut_off = hub.wait_until_quiet(barge)
                    barge.mic = None
                    log(f"  +{spoke_for:.1f}s speaking   |   total {time.time()-t_wake:.1f}s since wake")
                else:
                    # Nothing is going to play, so do not sit through the
                    # six-second "has playback started yet?" grace. "Stop"
                    # answers with silence by design.
                    spoke_for, cut_off = 0.0, False
                    log("  no reply to play — not waiting")

                if cut_off:
                    log(f"interrupted ({barge.score:.2f}) — stopping and listening")
                    hub.stop_speaking()
                    beep(freq=660, ms=90)
                    mic.kill()
                    mic = open_mic()
                    # Treat it as a fresh request, not a follow-up: you
                    # interrupted to say something new, and you get the full
                    # onset grace to say it.
                    first = True
                    frame = None
                    continue

                if not r.get("listen"):
                    log("end of turn")
                    break
                log("expecting a reply — listening again")
                # Cue FIRST, then a fresh mic. Doing it the other way round
                # meant the open mic recorded our own blip, and the hub duly
                # transcribed "[beeping]" as Matthew's answer.
                beep(freq=660, ms=90)
                mic.kill()
                mic = open_mic()

            # Conversation over — give the room its music back.
            hub.listening(False)
            time.sleep(COOLDOWN_S)
            mic.kill()
            mic = open_mic()
            reset(oww)
    except KeyboardInterrupt:
        pass
    finally:
        mic.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
