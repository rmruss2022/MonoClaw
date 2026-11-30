import React from "react";
import { View, Text, ScrollView, StyleSheet, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { usePoll, useCommand } from "@/api/hooks";
import { SectionTitle, Loading, Empty } from "@/components/ui";
import { colors, radius, font } from "@/theme";
import { useRing } from "@/ring/useRing";
import type { ClipLabel as RecLabel } from "@/ring/recorder";

/**
 * The ring.
 *
 * Two halves, and they are deliberately separate:
 *
 *   "Status"     — whatever the hub last heard, from whichever client owned
 *                  the connection. Needs no Bluetooth in this app at all.
 *   "This phone" — this phone holding the BLE link itself (useRing + ble.ts).
 *
 * THE PHONE IS NOW THE PRIMARY TRANSPORT, on measurement rather than taste.
 * The Pi can see the ring but only at -71 to -75 dBm, and at that signal its
 * GATT handshake does not survive: each ATT round trip took 100-300 ms and the
 * link supervision timeout fired before discovery finished. A USB dongle made
 * it worse. The phone is inches from your hand instead of metres.
 *
 * Only one device can hold the ring at a time, so connecting here means the
 * Pi's ring client cannot have it. That is a real trade, and this screen says
 * so rather than hiding it.
 */
interface Gesture { kind: string; at: number; value?: number }
interface RingState {
  seen: boolean;
  at: number;
  rssi?: number;
  battery?: number;
  charging?: boolean;
  worn?: boolean;
  steps?: number;
  heartRate?: number;
  firmware?: string;
  lastGesture?: Gesture;
  gestures: Record<string, number>;
  hz?: number;
  lastWakeAt?: number;
  wakesFired?: number;
  wakesSuppressed?: number;
}

const GESTURE_LABEL: Record<string, string> = {
  tap: "Tap", double_tap: "Double tap", triple_tap: "Triple tap", hold: "Hold",
};

// Hold is the wake now, and the list says so. It read "Run a scene" for a day
// after the binding moved, which is the kind of stale label that makes you
// doubt the hardware rather than the text.
const BINDINGS: { gesture: string; does: string }[] = [
  { gesture: "Hold", does: "Wake Jarvis" },
  { gesture: "Double tap", does: "Wake Jarvis (unreliable at this rate)" },
  { gesture: "Triple tap", does: "Stop talking" },
  { gesture: "Single tap", does: "Nothing — too easy to do by accident" },
];

function ago(ts?: number): string {
  if (!ts) return "never";
  const s = Math.round((Date.now() - ts) / 1000);
  if (s < 5) return "just now";
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  return `${Math.round(s / 3600)}h ago`;
}

export default function RingScreen() {
  const { data, loading, refresh } = usePoll<RingState>("/ring", 3000);
  const run = useCommand();

  if (loading && !data) return <Loading />;

  // A ring that has never reported is a different thing from a ring that is
  // out of range, and saying so saves a pointless debugging session. It is NOT
  // a reason to hide the phone section — connecting here is how it stops being
  // true.
  if (!data?.seen) {
    return (
      <SafeAreaView style={s.safe}>
        <ScrollView contentContainerStyle={s.body}>
          <Empty text="No ring has reported to the hub yet. Connect it to this phone below, or start the ring client on the Pi." />
          <Phone />
        </ScrollView>
      </SafeAreaView>
    );
  }

  const stale = Date.now() - data.at > 10 * 60_000;

  return (
    <SafeAreaView style={s.safe}>
      <ScrollView contentContainerStyle={s.body}>
        <SectionTitle>Status</SectionTitle>
        <View style={s.card}>
          <Row label="Last heard" value={ago(data.at)} warn={stale} />
          {data.worn !== undefined && (
            <Row label="On your hand" value={data.worn ? "yes" : "no — in the charger?"} warn={!data.worn} />
          )}
          {data.battery !== undefined && (
            <Row
              label="Battery"
              value={`${data.battery}%${data.charging ? " (charging)" : ""}`}
              warn={data.battery < 20 && !data.charging}
            />
          )}
          {data.rssi !== undefined && <Row label="Signal" value={`${data.rssi} dBm`} />}
          {data.heartRate !== undefined && <Row label="Heart rate" value={`${data.heartRate} bpm`} />}
          {data.steps !== undefined && <Row label="Steps today" value={String(data.steps)} />}
          {data.firmware && <Row label="Firmware" value={data.firmware} />}
        </View>

        {/* Wakes, big enough to read from across the room. The whole point is
            to stand there, tap, and watch a number move — rather than going to
            a journal over SSH to find out whether your own hand worked.
            Suppressed is shown beside it because "nothing happened" and "it
            fired but the debounce ate it" are different problems. */}
        <SectionTitle>Wakes</SectionTitle>
        <View style={s.card}>
          <View style={s.wakeRow}>
            <View>
              <Text style={s.wakeBig}>{data.wakesFired ?? 0}</Text>
              <Text style={s.wakeCap}>fired</Text>
            </View>
            <View>
              <Text style={s.wakeBigDim}>{data.wakesSuppressed ?? 0}</Text>
              <Text style={s.wakeCap}>suppressed</Text>
            </View>
            <Pressable
              style={s.reset}
              onPress={async () => { await run("/ring/wakes/reset", {}); refresh(); }}
            >
              <Text style={s.resetText}>Reset</Text>
            </Pressable>
          </View>

          {/* The two gestures that wake, counted where you are already
              looking. These numbers were always in /ring, but only as tiny
              muted text down in "Last gesture" — which reads as a footnote,
              not a counter, so it may as well not have been there. A wake has
              two halves: did the GESTURE register, and did the wake get
              through. Showing only the second half makes a gesture that never
              registered look identical to a wake that was debounced. */}
          <View style={s.wakeRow}>
            <View>
              <Text style={s.gBig}>{data.gestures?.hold ?? 0}</Text>
              <Text style={s.wakeCap}>holds</Text>
            </View>
            <View>
              <Text style={s.gBig}>{data.gestures?.double_tap ?? 0}</Text>
              <Text style={s.wakeCap}>double taps</Text>
            </View>
            <View>
              <Text style={s.gBigDim}>{data.gestures?.tap ?? 0}</Text>
              <Text style={s.wakeCap}>single (inert)</Text>
            </View>
          </View>
          <Row label="Last wake" value={ago(data.lastWakeAt)} />
          {data.hz !== undefined && (
            <Row
              label="Sample rate"
              value={`${data.hz} Hz`}
              warn={data.hz < 40}
            />
          )}
        </View>

        <SectionTitle>Last gesture</SectionTitle>
        <View style={s.card}>
          {data.lastGesture ? (
            <Row
              label={GESTURE_LABEL[data.lastGesture.kind] ?? data.lastGesture.kind}
              value={ago(data.lastGesture.at)}
            />
          ) : (
            <Text style={s.dim}>Nothing yet.</Text>
          )}
          {Object.entries(data.gestures ?? {}).length > 0 && (
            <View style={s.counts}>
              {Object.entries(data.gestures).map(([k, n]) => (
                <Text key={k} style={s.count}>
                  {GESTURE_LABEL[k] ?? k} ×{n}
                </Text>
              ))}
            </View>
          )}
        </View>

        <Phone />

        <SectionTitle>What the gestures do</SectionTitle>
        <View style={s.card}>
          {BINDINGS.map((b) => (
            <Row key={b.gesture} label={b.gesture} value={b.does} />
          ))}
        </View>

        {/* The same endpoint the ring's double tap uses, so this is a genuine
            test of that path and a useful push-to-talk button in its own right. */}
        <Pressable
          style={s.wake}
          onPress={async () => { await run("/agent/wake", { source: "app button" }); refresh(); }}
        >
          <Text style={s.wakeText}>Wake Jarvis</Text>
        </Pressable>
        <Text style={s.note}>
          Uses the same path as a double tap — if this works and the ring doesn't,
          the problem is the ring, not the hub.
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

/**
 * This phone's own BLE link.
 *
 * The achieved sample rate is shown prominently because it is the one number
 * the gesture feature actually depends on, and it was never measurable over
 * the Pi's weak link. Our own harness caught a natural double tap 10% of the
 * time at 12 Hz and every time at 50 Hz, so this read decides whether taps
 * work at all — hence the plain-language verdict next to it rather than a bare
 * figure the reader has to interpret.
 */
function Phone() {
  const ring = useRing();
  const { state, telemetry: t } = ring;
  const busy = state === "scanning" || state === "connecting";

  const verdict =
    t.hz === undefined
      ? null
      : t.hz >= 45
        ? { text: "fast enough for a natural double tap", warn: false }
        : t.hz >= 25
          ? { text: "marginal — a deliberate double tap may work", warn: true }
          : { text: "too slow for a natural double tap", warn: true };

  return (
    <>
      <SectionTitle>This phone</SectionTitle>
      <View style={s.card}>
        <Row
          label="Link"
          value={
            {
              idle: "not connected",
              unsupported: "needs a dev build",
              scanning: "scanning…",
              connecting: "connecting…",
              live: "connected",
              error: "failed",
            }[state]
          }
          warn={state === "error" || state === "unsupported"}
        />
        {t.hz !== undefined && <Row label="Sample rate" value={`${t.hz} Hz`} />}
        {verdict && <Row label="" value={verdict.text} warn={verdict.warn} />}
        {t.battery !== undefined && (
          <Row label="Battery" value={`${t.battery}%${t.charging ? " (charging)" : ""}`} />
        )}
        {t.rssi !== undefined && <Row label="Signal" value={`${t.rssi} dBm`} />}
        {ring.lastGesture && (
          <Row
            label={GESTURE_LABEL[ring.lastGesture.kind] ?? ring.lastGesture.kind}
            value={ring.lastGesture.sentToHub ? "sent to the hub" : "not reaching the hub"}
            warn={!ring.lastGesture.sentToHub}
          />
        )}
        {ring.message && <Text style={s.dim}>{ring.message}</Text>}

        <Pressable
          style={[s.secondary, busy && s.busy]}
          disabled={busy}
          onPress={() => (state === "live" ? ring.disconnect() : ring.connect())}
        >
          <Text style={s.secondaryText}>
            {state === "live" ? "Disconnect" : busy ? "Working…" : "Connect ring to this phone"}
          </Text>
        </Pressable>
        <Text style={s.note}>
          Only one device can hold the ring at a time — connecting here takes it
          from the Pi.
        </Text>

        {ring.log.length > 0 && (
          <View style={s.logBox}>
            {ring.log.slice(0, 8).map((line, i) => (
              <Text key={i} style={s.logLine}>
                {line}
              </Text>
            ))}
          </View>
        )}
      </View>

      {/* Only with a live link — the recorder's whole input is the BLE sample
          stream, and an enabled-looking Record button on a dead link banks
          empty clips that quietly weaken the dataset. */}
      {state === "live" && <Capture ring={ring} />}
    </>
  );
}

/** How many examples of each gesture make a usable set. */
const TARGET = 20;

const CAPTURE_ORDER: { label: RecLabel; title: string; how: string }[] = [
  { label: "double_tap", title: "Double tap", how: "Two quick taps on the ring, the way you'd actually do it" },
  { label: "tap", title: "Single tap", how: "One tap — this is what a double tap must NOT be mistaken for" },
  { label: "noise", title: "Noise", how: "Don't tap. Move around, type, pick things up, gesture while talking" },
  { label: "triple_tap", title: "Triple tap", how: "Three quick taps" },
  { label: "hold", title: "Hold", how: "Press and hold the ring" },
];

/** Countdown ticks before the window opens, then the window itself. */
const COUNT_FROM = 3;
const WINDOW_S = 2.0;

/**
 * Prompted capture.
 *
 * The countdown is the point: it attaches the label by the clock rather than
 * by memory. Twenty free-form reps tagged afterwards gives twenty fuzzy
 * boundaries, and the boundary between "one tap" and "two taps" is the entire
 * question we are trying to answer.
 *
 * `noise` is offered beside the gestures, at the top of the list rather than
 * buried, because a detector scored only on deliberate taps looks perfect and
 * still fires sixty times an hour while you wash up.
 */
function Capture({ ring }: { ring: ReturnType<typeof useRing> }) {
  const [sel, setSel] = React.useState<RecLabel>("double_tap");
  const [count, setCount] = React.useState<number | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [sending, setSending] = React.useState(false);
  const timers = React.useRef<any[]>([]);

  // A countdown that outlives the screen would call into a torn-down hook and
  // bank a clip nobody asked for.
  React.useEffect(
    () => () => {
      timers.current.forEach(clearTimeout);
      timers.current = [];
    },
    [],
  );

  const after = (ms: number, fn: () => void) => {
    timers.current.push(setTimeout(fn, ms));
  };

  const start = () => {
    if (busy) return;
    setBusy(true);
    let n = COUNT_FROM;
    setCount(n);
    const tick = () => {
      n -= 1;
      if (n > 0) {
        setCount(n);
        after(1000, tick);
        return;
      }
      setCount(0); // rendered as "NOW"
      ring.rec.begin(sel);
      after(WINDOW_S * 1000, () => {
        ring.rec.end();
        setCount(null);
        setBusy(false);
      });
    };
    after(1000, tick);
  };

  const done = ring.rec.counts[sel] ?? 0;
  const prompt = CAPTURE_ORDER.find((c) => c.label === sel)!;

  return (
    <>
      <SectionTitle>Record examples</SectionTitle>
      <View style={s.card}>
        <Text style={s.dim}>
          Every threshold in the detector is a guess that was never fitted to a
          real tap. Record ~{TARGET} of each and the numbers can be measured
          instead of argued about.
        </Text>

        <View style={s.chips}>
          {CAPTURE_ORDER.map((c) => {
            const n = ring.rec.counts[c.label] ?? 0;
            const on = c.label === sel;
            return (
              <Pressable
                key={c.label}
                style={[s.chip, on && s.chipOn]}
                disabled={busy}
                onPress={() => setSel(c.label)}
              >
                <Text style={[s.chipText, on && s.chipTextOn]}>
                  {c.title} {n > 0 ? `· ${n}` : ""}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <Text style={s.how}>{prompt.how}</Text>

        {count !== null ? (
          <View style={s.countBox}>
            <Text style={count === 0 ? s.countNow : s.countNum}>
              {count === 0 ? "NOW" : count}
            </Text>
            <Text style={s.wakeCap}>
              {count === 0 ? `recording ${WINDOW_S}s` : "get ready"}
            </Text>
          </View>
        ) : (
          <Pressable style={s.wake} onPress={start}>
            <Text style={s.wakeText}>
              Record {prompt.title.toLowerCase()} ({done}/{TARGET})
            </Text>
          </Pressable>
        )}

        {ring.rec.last && (
          <Row
            label="Last clip"
            value={`${ring.rec.last.samples.length} samples @ ${ring.rec.last.hz} Hz`}
            warn={ring.rec.last.hz < 40}
          />
        )}

        <Row label="Clips held on this phone" value={String(ring.rec.total)} />

        <Pressable
          style={[s.secondary, (sending || !ring.rec.total) && s.busy]}
          disabled={sending || !ring.rec.total}
          onPress={async () => {
            setSending(true);
            try { await ring.rec.upload(); } finally { setSending(false); }
          }}
        >
          <Text style={s.secondaryText}>
            {sending ? "Uploading…" : `Send ${ring.rec.total} clips to the hub`}
          </Text>
        </Pressable>
        <Text style={s.note}>
          Clips stay on the phone until sent, and are only cleared once the hub
          has them.
        </Text>
      </View>
    </>
  );
}

function Row({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <View style={s.row}>
      <Text style={s.label}>{label}</Text>
      <Text style={[s.value, warn && s.warn]}>{value}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  body: { padding: 16, paddingBottom: 48, gap: 8 },
  card: { backgroundColor: colors.panel, borderRadius: radius.lg, padding: 14, gap: 10 },
  row: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  label: { color: colors.muted, fontSize: font.small },
  value: { color: colors.text, fontSize: font.small, fontWeight: "600" },
  warn: { color: colors.warn },
  dim: { color: colors.muted, fontSize: font.small },
  counts: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 4 },
  count: { color: colors.muted, fontSize: font.tiny },
  wakeRow: {
    flexDirection: "row", alignItems: "center", justifyContent: "space-between",
    marginBottom: 10,
  },
  // Tabular figures so the number does not jitter sideways as it counts up
  // while you are watching it.
  wakeBig: {
    color: colors.text, fontSize: 40, fontWeight: "800",
    fontVariant: ["tabular-nums"], lineHeight: 44,
  },
  wakeBigDim: {
    color: colors.muted, fontSize: 40, fontWeight: "800",
    fontVariant: ["tabular-nums"], lineHeight: 44,
  },
  wakeCap: { color: colors.muted, fontSize: font.tiny, textTransform: "uppercase", letterSpacing: 1 },
  // Smaller than the wake figures: these are the input, the wake is the result.
  gBig: {
    color: colors.text, fontSize: 26, fontWeight: "700",
    fontVariant: ["tabular-nums"], lineHeight: 30,
  },
  gBigDim: {
    color: colors.muted, fontSize: 26, fontWeight: "700",
    fontVariant: ["tabular-nums"], lineHeight: 30,
  },
  reset: {
    borderWidth: 1, borderColor: colors.line, borderRadius: radius.md,
    paddingVertical: 10, paddingHorizontal: 16,
  },
  resetText: { color: colors.text, fontSize: font.small, fontWeight: "600" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 4 },
  chip: {
    borderWidth: 1, borderColor: colors.line, borderRadius: radius.md,
    paddingVertical: 8, paddingHorizontal: 12,
  },
  chipOn: { borderColor: colors.accent, backgroundColor: colors.accent },
  chipText: { color: colors.muted, fontSize: font.tiny, fontWeight: "600" },
  chipTextOn: { color: colors.onAccent },
  how: { color: colors.muted, fontSize: font.tiny, marginTop: 2 },
  countBox: { alignItems: "center", paddingVertical: 18, gap: 2 },
  countNum: {
    color: colors.muted, fontSize: 56, fontWeight: "800",
    fontVariant: ["tabular-nums"], lineHeight: 60,
  },
  countNow: { color: colors.accent, fontSize: 44, fontWeight: "800", lineHeight: 50 },
  wake: {
    marginTop: 18, backgroundColor: colors.accent,
    borderRadius: radius.lg, paddingVertical: 15, alignItems: "center",
  },
  wakeText: { color: colors.onAccent, fontSize: font.body, fontWeight: "700" },
  secondary: {
    marginTop: 6, borderWidth: 1, borderColor: colors.line,
    borderRadius: radius.md, paddingVertical: 12, alignItems: "center",
  },
  busy: { opacity: 0.5 },
  secondaryText: { color: colors.text, fontSize: font.small, fontWeight: "600" },
  logBox: { marginTop: 4, borderTopWidth: 1, borderTopColor: colors.line, paddingTop: 8, gap: 2 },
  logLine: { color: colors.muted, fontSize: font.tiny, fontVariant: ["tabular-nums"] },
  note: { color: colors.muted, fontSize: font.tiny, textAlign: "center", marginTop: 8 },
});
