import React, { useState } from "react";
import { View, Text, ScrollView, StyleSheet, TextInput } from "react-native";
import Constants from "expo-constants";
import { SafeAreaView } from "react-native-safe-area-context";
import { useAuth } from "@/context/AuthContext";
import { usePoll } from "@/api/hooks";
import { Card, SectionTitle, PrimaryButton } from "@/components/ui";
import { connectAppleHealth, pumpStatus } from "@/health/dailyPump";
import { api } from "@/api/client";
import { colors, radius, font } from "@/theme";

/* ---- periodic check-in reports -------------------------------------------
   The hub speaks a check-in every few hours. This shows WHAT it said, WHERE
   it came out, and - the part that matters - every run it decided NOT to
   speak, with the reason. A list that only showed the times it spoke would
   look identical whether the job was correctly quiet or had stopped running. */
type CheckinOutcome =
  | "spoke" | "skipped-away" | "skipped-quiet" | "skipped-speaking" | "failed";

interface CheckinReport {
  at: number;
  outcome: CheckinOutcome;
  text: string;
  room?: string;
  sink?: string;
  ms?: number;
}

interface CheckinFeed {
  everyMs: number;
  nextRunAtMs: number | null;
  last: CheckinReport | null;
  reports: CheckinReport[];
}

const OUTCOME_LABEL: Record<CheckinOutcome, string> = {
  spoke: "SPOKE",
  "skipped-away": "NOBODY HOME",
  "skipped-quiet": "QUIET HOURS",
  "skipped-speaking": "BUSY",
  failed: "FAILED",
};

function outcomeColor(o: CheckinOutcome): string {
  if (o === "spoke") return colors.accent;
  if (o === "failed") return colors.danger;
  return colors.warn; // deliberately-silent runs are not errors, but not green
}

function clock(ms: number): string {
  return new Date(ms).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function everyLabel(ms: number): string {
  const h = ms / 3600000;
  return h >= 1 ? `every ${h % 1 === 0 ? h : h.toFixed(1)}h` : `every ${Math.round(ms / 60000)}m`;
}

type Hk = ReturnType<typeof pumpStatus>;

/* Green only for a send that actually landed. "Permission granted" is not
   success here - the 2026-12-13 record proved a day can arrive carrying
   nothing at all. */
function hkDotColor(h: Hk): string {
  if (h.stage === "sent") return colors.accent;
  if (h.stage === "sending" || h.stage === "idle") return colors.warn;
  return colors.danger;
}

function hkHeadline(h: Hk): string {
  switch (h.stage) {
    case "sent": return "Syncing to the hub";
    case "sending": return "Sending…";
    case "unavailable": return "HealthKit unavailable on this build";
    case "declined": return "Not connected - permission needed";
    case "no-read": return "Could not read Apple Health";
    case "empty": return "Apple Health returned no values";
    case "send-failed": return "Could not reach the hub";
    default: return "Not started";
  }
}

/** Marketing version, and the build number TestFlight shows next to it. */
const version = Constants.expoConfig?.version ?? "?";
// nativeBuildVersion FIRST, deliberately: eas.json uses appVersionSource
// "remote" with autoIncrement, so app.json has no buildNumber at all and the
// config value would read "?" on exactly the builds this line exists to
// identify. The native value is the one TestFlight shows.
const build = Constants.nativeBuildVersion ?? Constants.expoConfig?.ios?.buildNumber ?? "?";

export default function SettingsScreen() {
  const { controlPlane, setControlPlane, signOut, email } = useAuth();
  const health = usePoll<{ status?: string; model?: string; devices?: number }>("/health", 10000);
  const [cp, setCp] = useState(controlPlane);
  const [saved, setSaved] = useState(false);
  const [hk, setHk] = useState(pumpStatus);
  const [busy, setBusy] = useState(false);
  const ci = usePoll<CheckinFeed>("/checkins?limit=15", 20000);
  const [ciBusy, setCiBusy] = useState(false);

  const runCheckin = async () => {
    setCiBusy(true);
    try {
      // force defaults true on the hub, so this always speaks - that is what
      // a person pressing "Run now" means. The gates still govern the
      // scheduled runs.
      await api("/checkins/run", { method: "POST", body: {}, timeoutMs: 60000 });
    } catch {
      // The poll below will show whatever the hub recorded, including a
      // failure, so swallowing here does not hide the outcome.
    } finally {
      setCiBusy(false);
      ci.refresh();
    }
  };

  // Poll the pump's own state. Cheap (no HealthKit query, just a read of the
  // last outcome) and it updates while the permission sheet is on screen.
  React.useEffect(() => {
    const t = setInterval(() => setHk(pumpStatus()), 1500);
    return () => clearInterval(t);
  }, []);

  const connect = async () => {
    setBusy(true);
    try {
      await connectAppleHealth();
    } finally {
      setBusy(false);
      setHk(pumpStatus());
    }
  };

  const save = async () => {
    await setControlPlane(cp);
    setSaved(true);
    setTimeout(() => setSaved(false), 1500);
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Settings</Text>

        <SectionTitle>Home</SectionTitle>
        <Card>
          <View style={styles.statusRow}>
            <View style={[styles.dot, { backgroundColor: health.data?.status === "ok" ? colors.accent : colors.danger }]} />
            <Text style={styles.statusText}>
              {health.data?.status === "ok"
                ? `Connected · ${health.data.model ?? "agent"} · ${health.data.devices ?? 0} devices`
                : "Not reachable"}
            </Text>
          </View>
        </Card>

        {/* Check-ins: the scheduled job, its next run, and every report. */}
        <View style={{ height: 24 }} />
        <SectionTitle>Check-ins</SectionTitle>
        <Card>
          {ci.loading && !ci.data ? (
            <Text style={styles.body}>Loading…</Text>
          ) : ci.error ? (
            <Text style={styles.body}>Can't reach the hub: {ci.error}</Text>
          ) : !ci.data ? (
            <Text style={styles.body}>No check-in data.</Text>
          ) : (
            <>
              <View style={styles.statusRow}>
                <View style={[styles.dot, { backgroundColor: ci.data.nextRunAtMs ? colors.accent : colors.danger }]} />
                <Text style={styles.statusText}>
                  {ci.data.nextRunAtMs
                    ? `Scheduled ${everyLabel(ci.data.everyMs)} · next ${clock(ci.data.nextRunAtMs)}`
                    : "Not scheduled"}
                </Text>
              </View>

              <View style={{ height: 12 }} />
              {ci.data.reports.length === 0 ? (
                <Text style={styles.body}>No runs recorded yet.</Text>
              ) : (
                ci.data.reports.map((r) => (
                  <View key={`${r.at}-${r.outcome}`} style={styles.ciRow}>
                    <View style={styles.ciHead}>
                      <Text style={[styles.ciBadge, { color: outcomeColor(r.outcome) }]}>
                        {OUTCOME_LABEL[r.outcome] ?? String(r.outcome).toUpperCase()}
                      </Text>
                      <Text style={styles.ciTime}>{clock(r.at)}</Text>
                    </View>
                    <Text style={styles.body}>{r.text}</Text>
                    {/* Only a run that SPOKE has a room, and naming it matters:
                        the X10 drops to the Pi's jack silently, so "spoke" on
                        its own does not mean he was anywhere near it. */}
                    {r.outcome === "spoke" && (
                      <Text style={styles.note}>
                        {r.room ?? "room unknown"}
                        {r.ms ? ` · ${(r.ms / 1000).toFixed(1)}s` : ""}
                        {r.sink ? `\n${r.sink}` : ""}
                      </Text>
                    )}
                  </View>
                ))
              )}

              <View style={{ height: 14 }} />
              <PrimaryButton
                label={ciBusy ? "Running…" : "Run a check-in now"}
                onPress={runCheckin}
              />
            </>
          )}
        </Card>

        {/* Apple Health. This exists because "is the fitness data wired up?"
            had no answer on the device: the pump failed silently at four
            different points and the library degrades to stubs that return
            false instead of throwing, so a missing native module and a
            declined permission looked the same from here and from the hub. */}
        <View style={{ height: 24 }} />
        <SectionTitle>Apple Health</SectionTitle>
        <Card>
          <View style={styles.statusRow}>
            <View style={[styles.dot, { backgroundColor: hkDotColor(hk) }]} />
            <Text style={styles.statusText}>{hkHeadline(hk)}</Text>
          </View>
          <View style={{ height: 10 }} />
          <Text style={styles.body}>{hk.detail}</Text>
          {hk.lastSentAt > 0 && (
            <Text style={styles.body}>
              Last sent {new Date(hk.lastSentAt).toLocaleTimeString()}
            </Text>
          )}
          <Text style={styles.note}>
            module {hk.hk.moduleLoaded ? `loaded (${hk.hk.fnCount}/5 fns)` : "NOT loaded"}
            {" · "}data {hk.hk.dataAvailable ? "available" : "unavailable"}
          </Text>
          {!!hk.hk.error && <Text style={styles.note}>{hk.hk.error}</Text>}
          <View style={{ height: 14 }} />
          <PrimaryButton
            label={busy ? "Asking…" : "Connect Apple Health"}
            onPress={connect}
          />
        </Card>

        <View style={{ height: 24 }} />
        <SectionTitle>Account</SectionTitle>
        <Card>
          <Text style={styles.body}>{email ? `Signed in as ${email}` : "Signed in"}</Text>
          <View style={{ height: 14 }} />
          <PrimaryButton label="Sign out" onPress={signOut} />
        </Card>

        <View style={{ height: 24 }} />
        <SectionTitle>Advanced</SectionTitle>
        <Card>
          <Text style={styles.label}>Control-plane URL</Text>
          <TextInput
            style={styles.input}
            value={cp}
            onChangeText={setCp}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
          />
          <View style={{ height: 12 }} />
          <PrimaryButton label={saved ? "Saved ✓" : "Save"} onPress={save} />
        </Card>

        {/* Which build is actually running. Added after a TestFlight update
            silently did not take: the app looked wrong, nothing in it could
            say why, and proving it needed the shipped .ipa pulled apart on a
            laptop. One line here answers it on the device. */}
        <Text style={styles.tag}>
          openhome {version} ({build}) · your home, your keys
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  content: { padding: 20, paddingBottom: 40 },
  title: { color: colors.text, fontSize: font.h1, fontWeight: "700", marginBottom: 10 },
  label: { color: colors.muted, fontSize: font.tiny, marginBottom: 6 },
  input: {
    backgroundColor: colors.bg,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: 12,
    paddingHorizontal: 14,
    color: colors.text,
    fontSize: 15,
  },
  statusRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  dot: { width: 9, height: 9, borderRadius: 5 },
  statusText: { color: colors.muted, fontSize: font.small },
  body: { color: colors.muted, fontSize: font.small, lineHeight: 20 },
  tag: { color: colors.muted, fontSize: font.tiny, textAlign: "center", marginTop: 30 },
  // Same small type as `tag` but left-aligned and inside a card, so the
  // diagnostic lines do not inherit tag's 30px top margin and centring.
  note: { color: colors.muted, fontSize: font.tiny, lineHeight: 16, marginTop: 4 },
  ciRow: { borderTopWidth: 1, borderTopColor: colors.line, paddingTop: 10, marginTop: 10 },
  ciHead: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 4 },
  ciBadge: { fontSize: font.tiny, fontWeight: "700", letterSpacing: 0.6 },
  ciTime: { color: colors.muted, fontSize: font.tiny },
});
