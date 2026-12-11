import React, { useEffect, useRef, useState, useCallback } from "react";
import {
  View, Text, ScrollView, TouchableOpacity, StyleSheet, Dimensions,
  StatusBar, Alert, Animated, Modal, TextInput, Platform,
} from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import Svg, {
  Path, Circle, Ellipse, Rect, G, Polygon,
} from "react-native-svg";

/* ───────────────────────────── theme ───────────────────────────── */
const C = {
  bg: "#140f07", bg2: "#1f1509", card: "#271a0b", card2: "#32230f",
  ink: "#f6ead2", mut: "#b79a6e", line: "#4a3417",
  gold: "#f2b705", tan: "#e8a33d", green: "#6fcf5f", red: "#ff6b5e", blue: "#5fb8ff",
};
const W = Dimensions.get("window").width;

/* ───────────────────────────── content ─────────────────────────── */
type Need = "chores" | "bills" | "bond";
interface Action {
  id: string; ico: string; name: string; sub: string; need: Need;
  gain: number; cost: number; cd: number; xp: number; bond?: number; chores?: number;
}
const CHORES: Action[] = [
  { id: "dishes", ico: "🍽️", name: "Do the dishes", sub: "+chores · cheap", need: "chores", gain: 16, cost: 0, cd: 55, xp: 4 },
  { id: "trash", ico: "🗑️", name: "Take out trash", sub: "+chores", need: "chores", gain: 14, cost: 0, cd: 70, xp: 4 },
  { id: "vacuum", ico: "🧹", name: "Vacuum & tidy", sub: "+chores · big", need: "chores", gain: 28, cost: 2, cd: 140, xp: 8 },
  { id: "laundry", ico: "🧺", name: "Do the laundry", sub: "+chores · +bond", need: "chores", gain: 20, cost: 1, cd: 120, xp: 7, bond: 5 },
  { id: "groceries", ico: "🛒", name: "Buy groceries", sub: "+chores · +bond", need: "chores", gain: 18, cost: 4, cd: 160, xp: 8, bond: 8 },
  { id: "litter", ico: "🐾", name: "Scoop the litter", sub: "+chores · ugh", need: "chores", gain: 22, cost: 0, cd: 100, xp: 6 },
];
const OUTINGS: Action[] = [
  { id: "walk", ico: "🌳", name: "Evening walk", sub: "+bond · free", need: "bond", gain: 14, cost: 0, cd: 80, xp: 5 },
  { id: "gym", ico: "🏃", name: "Go for a run", sub: "+bond · cheetahs love this", need: "bond", gain: 20, cost: 0, cd: 130, xp: 8 },
  { id: "dinner", ico: "🍜", name: "Dinner out", sub: "+bond · costs ◎", need: "bond", gain: 30, cost: 6, cd: 190, xp: 12 },
  { id: "movie", ico: "🎬", name: "Movie night", sub: "+bond · chores too", need: "bond", gain: 24, cost: 3, cd: 170, xp: 10, chores: 6 },
  { id: "play", ico: "🧶", name: "Play / chase toy", sub: "+bond · free", need: "bond", gain: 16, cost: 0, cd: 90, xp: 5 },
  { id: "nap", ico: "😴", name: "Nap together", sub: "+bond · recharge", need: "bond", gain: 12, cost: 0, cd: 75, xp: 4 },
];
interface BillDef { id: string; ico: string; name: string; amount: number; period: number; grace: number; }
const BILLS: BillDef[] = [
  { id: "rent", ico: "🏠", name: "Rent", amount: 25, period: 14, grace: 1 },
  { id: "power", ico: "💡", name: "Electric", amount: 8, period: 9, grace: 1 },
  { id: "water", ico: "🚰", name: "Water", amount: 5, period: 11, grace: 1.5 },
  { id: "net", ico: "📶", name: "Internet", amount: 7, period: 10, grace: 1.5 },
];
const DECAY = { chores: 1.6, bond: 1.3 };
const DAY_MS = 60 * 1000;

interface Mood { min: number; tag: string; face: Face; lines: string[]; }
type Face = "happy" | "meh" | "sad" | "angry";
const MOODS: Mood[] = [
  { min: 78, tag: "Thriving", face: "happy", lines: ["purrrr 💛", "best roommate ever", "this place is immaculate", "I love our life"] },
  { min: 55, tag: "Content", face: "happy", lines: ["pretty good day", "we're vibing", "thanks for having my back"] },
  { min: 38, tag: "Restless", face: "meh", lines: ["kinda bored...", "place is getting messy", "can we do something?"] },
  { min: 20, tag: "Grumpy", face: "sad", lines: ["ugh. the dishes.", "you've been ignoring me", "rent's basically due", "I'm not okay rn"] },
  { min: 0, tag: "Miserable", face: "angry", lines: ["I'm moving out 😾", "this is a disaster", "HISS", "do you even live here??"] },
];

/* ───────────────────────────── state ───────────────────────────── */
interface BillState { id: string; due: number; paid: boolean; _pen?: boolean; }
interface LogEntry { t: number; m: string; }
interface Save {
  name: string; lvl: number; xp: number; coins: number;
  needs: { chores: number; bills: number; bond: number };
  cds: Record<string, number>; bills: BillState[]; last: number; log: LogEntry[]; created: number;
}
const KEY = "roomie-save-v1";
const clamp = (n: number, a: number, b: number) => Math.max(a, Math.min(b, n));
const pick = <T,>(a: T[]) => a[Math.floor(Math.random() * a.length)];
const xpNeed = (l: number) => 20 + (l - 1) * 14;

function freshBills(t: number): BillState[] {
  return BILLS.map((b) => ({ id: b.id, due: t + b.period * DAY_MS, paid: false }));
}
function newGame(): Save {
  const t = Date.now();
  return {
    name: "Your Roommate", lvl: 1, xp: 0, coins: 20,
    needs: { chores: 70, bills: 70, bond: 70 },
    cds: {}, bills: freshBills(t), last: t, log: [], created: t,
  };
}

/* ───────────────────────────── cheetah ─────────────────────────── */
function Cheetah({ face }: { face: Face }) {
  const spots = [[150, 150], [250, 150], [140, 180], [260, 178], [170, 195], [230, 196], [200, 205], [130, 150], [270, 150]];
  const headSpots = [[170, 100], [230, 100], [200, 92]];
  return (
    <Svg width="100%" height={240} viewBox="0 0 400 260">
      <Rect x={0} y={180} width={400} height={80} fill="#241809" />
      <Rect x={24} y={150} width={70} height={40} rx={5} fill="#3a2a12" />
      <Rect x={306} y={120} width={70} height={70} rx={6} fill="#30220f" />
      <Rect x={316} y={130} width={50} height={26} rx={3} fill="#4a3416" />
      <Circle cx={340} cy={60} r={16} fill="#f2b705" opacity={0.25} />
      <G>
        <Ellipse cx={200} cy={215} rx={70} ry={16} fill="#000" opacity={0.25} />
        <Path d="M268 170 q50 -6 44 -56" stroke="#e9a43c" strokeWidth={13} fill="none" strokeLinecap="round" />
        <Circle cx={310} cy={118} r={7} fill="#6b3f12" />
        <Ellipse cx={200} cy={178} rx={62} ry={46} fill="#eeab42" />
        {spots.map(([x, y], i) => <Circle key={"s" + i} cx={x} cy={y} r={4.5} fill="#6b3f12" opacity={0.8} />)}
        <Circle cx={200} cy={120} r={54} fill="#f2b84f" />
        <Circle cx={160} cy={80} r={15} fill="#f2b84f" />
        <Circle cx={240} cy={80} r={15} fill="#f2b84f" />
        <Circle cx={160} cy={80} r={7} fill="#6b3f12" />
        <Circle cx={240} cy={80} r={7} fill="#6b3f12" />
        <Path d="M176 134 q-6 26 -2 40" stroke="#201403" strokeWidth={5} fill="none" strokeLinecap="round" />
        <Path d="M224 134 q6 26 2 40" stroke="#201403" strokeWidth={5} fill="none" strokeLinecap="round" />
        <Eyes face={face} />
        <Path d="M194 138 h12 l-6 8 z" fill="#201403" />
        <Mouth face={face} />
        {headSpots.map(([x, y], i) => <Circle key={"h" + i} cx={x} cy={y} r={3.5} fill="#6b3f12" />)}
      </G>
    </Svg>
  );
}
function Eyes({ face }: { face: Face }) {
  if (face === "happy") return <G>
    <Path d="M150 120 q8 -8 16 0" stroke="#201403" strokeWidth={4} fill="none" strokeLinecap="round" />
    <Path d="M234 120 q8 -8 16 0" stroke="#201403" strokeWidth={4} fill="none" strokeLinecap="round" /></G>;
  if (face === "meh") return <G><Circle cx={158} cy={122} r={5} fill="#201403" /><Circle cx={242} cy={122} r={5} fill="#201403" /></G>;
  if (face === "sad") return <G>
    <Path d="M150 126 q8 6 16 0" stroke="#201403" strokeWidth={4} fill="none" strokeLinecap="round" />
    <Path d="M234 126 q8 6 16 0" stroke="#201403" strokeWidth={4} fill="none" strokeLinecap="round" /></G>;
  return <G>
    <Path d="M148 116 l18 8" stroke="#201403" strokeWidth={4} strokeLinecap="round" />
    <Path d="M252 116 l-18 8" stroke="#201403" strokeWidth={4} strokeLinecap="round" />
    <Circle cx={160} cy={124} r={4} fill="#201403" /><Circle cx={240} cy={124} r={4} fill="#201403" /></G>;
}
function Mouth({ face }: { face: Face }) {
  if (face === "happy") return <Path d="M182 150 q18 16 36 0" stroke="#201403" strokeWidth={4} fill="none" strokeLinecap="round" />;
  if (face === "meh") return <Path d="M186 152 h28" stroke="#201403" strokeWidth={4} strokeLinecap="round" />;
  if (face === "sad") return <Path d="M182 156 q18 -12 36 0" stroke="#201403" strokeWidth={4} fill="none" strokeLinecap="round" />;
  return <G>
    <Path d="M182 158 q18 -14 36 0" stroke="#201403" strokeWidth={4} fill="none" strokeLinecap="round" />
    <Polygon points="190,150 194,156 198,150" fill="#fff" /><Polygon points="206,150 210,156 214,150" fill="#fff" /></G>;
}

/* ───────────────────────────── helpers ─────────────────────────── */
const meterColor = (v: number) => (v >= 55 ? C.green : v >= 30 ? C.tan : C.red);
const timeAgo = (t: number) => {
  const s = Math.floor((Date.now() - t) / 1000);
  if (s < 60) return s + "s"; const mi = Math.floor(s / 60);
  if (mi < 60) return mi + "m"; return Math.floor(mi / 60) + "h";
};

/* ───────────────────────────── app ─────────────────────────────── */
export default function App() {
  const [S, setS] = useState<Save | null>(null);
  const [tickN, setTickN] = useState(0);
  const [speech, setSpeech] = useState("");
  const [renaming, setRenaming] = useState(false);
  const [nameDraft, setNameDraft] = useState("");
  const speechTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const bump = useRef(new Animated.Value(0)).current;
  const ref = useRef<Save | null>(null);
  ref.current = S;

  const commit = useCallback((next: Save) => {
    ref.current = next; setS({ ...next });
    AsyncStorage.setItem(KEY, JSON.stringify(next)).catch(() => {});
  }, []);

  const say = useCallback((txt: string) => {
    setSpeech(txt);
    if (speechTimer.current) clearTimeout(speechTimer.current);
    speechTimer.current = setTimeout(() => setSpeech(""), 2600);
  }, []);
  const pulse = () => {
    bump.setValue(0);
    Animated.sequence([
      Animated.timing(bump, { toValue: 1, duration: 150, useNativeDriver: true }),
      Animated.timing(bump, { toValue: 0, duration: 180, useNativeDriver: true }),
    ]).start();
  };

  // load
  useEffect(() => {
    (async () => {
      try {
        const raw = await AsyncStorage.getItem(KEY);
        const parsed = raw ? (JSON.parse(raw) as Save) : null;
        commit(parsed && parsed.needs ? parsed : newGame());
      } catch { commit(newGame()); }
      setTimeout(() => { if (ref.current && ref.current.log.length === 0) say("hey roomie 👋 take care of me?"); }, 700);
    })();
  }, []);

  // sim loop
  useEffect(() => {
    const iv = setInterval(() => {
      const cur = ref.current; if (!cur) return;
      const t = Date.now();
      const mins = (t - cur.last) / 60000;
      const next: Save = { ...cur, needs: { ...cur.needs }, bills: cur.bills.map((b) => ({ ...b })), cds: { ...cur.cds }, log: [...cur.log] };
      if (mins > 0) {
        next.needs.chores = clamp(next.needs.chores - DECAY.chores * mins, 0, 100);
        next.needs.bond = clamp(next.needs.bond - DECAY.bond * mins, 0, 100);
        recalcBills(next, t);
        next.last = t;
        ref.current = next; setS(next);
        AsyncStorage.setItem(KEY, JSON.stringify(next)).catch(() => {});
      }
      setTickN((n) => n + 1);
    }, 1000);
    return () => clearInterval(iv);
  }, []);

  // ambient chatter
  useEffect(() => {
    const iv = setInterval(() => { if (ref.current && Math.random() < 0.5) say(pick(mood(ref.current).lines)); }, 15000);
    return () => clearInterval(iv);
  }, [say]);

  if (!S) return <View style={st.boot}><Text style={{ color: C.mut }}>loading…</Text></View>;

  const m = mood(S);
  const overall = (S.needs.chores + S.needs.bills + S.needs.bond) / 3;

  function addLog(s: Save, msg: string) { s.log = [{ t: Date.now(), m: msg }, ...s.log].slice(0, 40); }
  function addXP(s: Save, n: number) {
    s.xp += n;
    while (s.xp >= xpNeed(s.lvl)) { s.xp -= xpNeed(s.lvl); s.lvl++; s.coins += 5; addLog(s, `🎉 Leveled up to Lv ${s.lvl}! +5◎`); say(pick(["we leveled up!", "growing strong 💪", "level " + s.lvl + "!"])); }
  }
  function recalcBills(s: Save, t: number) {
    let worst = 100;
    for (const b of s.bills) {
      const def = BILLS.find((x) => x.id === b.id)!;
      if (b.paid) continue;
      const overdue = t - b.due; const graceMs = def.grace * DAY_MS;
      let health: number;
      if (overdue <= 0) { const frac = (b.due - t) / (def.period * DAY_MS); health = 40 + clamp(frac, 0, 1) * 60; }
      else if (overdue <= graceMs) { health = 40 - (overdue / graceMs) * 40; }
      else {
        health = 0;
        if (!b._pen) { b._pen = true; s.coins = Math.max(0, s.coins - def.amount); addLog(s, `❗ ${def.name} went unpaid — auto-drafted ◎${def.amount}.`); }
        b.due = t + def.period * DAY_MS; b.paid = false; b._pen = false;
      }
      worst = Math.min(worst, health);
    }
    s.needs.bills = clamp(worst, 0, 100);
  }

  function doAction(a: Action) {
    const cur = ref.current!; const t = Date.now();
    if (t < (cur.cds[a.id] || 0)) return;
    if (a.cost && cur.coins < a.cost) { say("not enough ◎ for that"); return; }
    const s: Save = { ...cur, needs: { ...cur.needs }, cds: { ...cur.cds }, bills: cur.bills, log: [...cur.log] };
    if (a.cost) s.coins -= a.cost;
    s.needs[a.need] = clamp(s.needs[a.need] + a.gain, 0, 100);
    if (a.bond) s.needs.bond = clamp(s.needs.bond + a.bond, 0, 100);
    if (a.chores) s.needs.chores = clamp(s.needs.chores + a.chores, 0, 100);
    s.cds[a.id] = t + a.cd * 1000; s.coins += 1;
    addXP(s, a.xp);
    addLog(s, `${a.ico} ${a.name}. +${a.gain} ${a.need}${a.cost ? ` · −◎${a.cost}` : ""}`);
    say(a.need === "bond" ? pick(["that was fun! 😸", "love hanging with you", "again again!", "best day"]) : pick(["ahh, clean 🧼", "much better", "thank you 🙏", "cozy now"]));
    pulse(); commit(s);
  }
  function payBill(id: string) {
    const cur = ref.current!; const b = cur.bills.find((x) => x.id === id); if (!b || b.paid) return;
    const def = BILLS.find((x) => x.id === id)!;
    if (cur.coins < def.amount) { say("we can't afford " + def.name + " 😬"); return; }
    const s: Save = { ...cur, bills: cur.bills.map((x) => ({ ...x })), log: [...cur.log] };
    const bb = s.bills.find((x) => x.id === id)!;
    s.coins -= def.amount; bb.paid = true;
    addLog(s, `💳 Paid ${def.name} (◎${def.amount}).`); addXP(s, 5);
    say(pick(["one less bill 😌", "handled.", "responsible king"]));
    recalcBills(s, Date.now()); commit(s);
    setTimeout(() => {
      const c2 = ref.current!; const s2: Save = { ...c2, bills: c2.bills.map((x) => ({ ...x })) };
      const t2 = s2.bills.find((x) => x.id === id)!; t2.due = Date.now() + def.period * DAY_MS; t2.paid = false; t2._pen = false;
      commit(s2);
    }, 1500);
  }
  function petCheetah() {
    const cur = ref.current!; const s: Save = { ...cur, needs: { ...cur.needs } };
    s.needs.bond = clamp(s.needs.bond + 2, 0, 100);
    say(pick(["*chirp*", "petting 🥰", "mrrp", "😻"])); pulse(); commit(s);
  }
  function resetGame() {
    Alert.alert("Reset game?", "Your cheetah won't remember you.", [
      { text: "Cancel", style: "cancel" },
      { text: "Reset", style: "destructive", onPress: () => commit(newGame()) },
    ]);
  }

  const translateY = bump.interpolate({ inputRange: [0, 1], outputRange: [0, -7] });
  const scale = bump.interpolate({ inputRange: [0, 1], outputRange: [1, 1.03] });

  return (
    <View style={st.root}>
      <StatusBar barStyle="light-content" />
      <ScrollView contentContainerStyle={st.scroll} showsVerticalScrollIndicator={false}>
        {/* header */}
        <View style={st.header}>
          <View style={st.brand}>
            <Text style={st.logo}>🐆</Text>
            <View>
              <Text style={st.h1}>{S.name}</Text>
              <Text style={st.small}>ROOMIE · MIND YOUR CHEETAH</Text>
            </View>
          </View>
          <View style={{ alignItems: "flex-end" }}>
            <Text style={st.lvlTxt}>Lv {S.lvl} · <Text style={{ color: C.gold }}>◎{S.coins}</Text></Text>
            <View style={st.xpbar}><View style={[st.xpfill, { width: `${Math.round(100 * S.xp / xpNeed(S.lvl))}%` }]} /></View>
          </View>
        </View>

        {/* stage */}
        <View style={st.stage}>
          <View style={st.moodTag}><Text style={st.moodTxt}>{m.tag}</Text></View>
          <TouchableOpacity style={st.nameTag} onPress={() => { setNameDraft(S.name === "Your Roommate" ? "" : S.name); setRenaming(true); }}>
            <Text style={st.moodTxt}>✎ rename</Text>
          </TouchableOpacity>
          <TouchableOpacity activeOpacity={0.85} onPress={petCheetah}>
            <Animated.View style={{ transform: [{ translateY }, { scale }] }}>
              <Cheetah face={m.face} />
            </Animated.View>
          </TouchableOpacity>
          {speech ? <View style={st.speech}><Text style={st.speechTxt}>{speech}</Text></View> : null}
        </View>

        {/* needs */}
        <View style={st.needs}>
          {(["chores", "bills", "bond"] as Need[]).map((k) => {
            const v = Math.round(S.needs[k]); const label = k === "chores" ? "Chores" : k === "bills" ? "Bills" : "Bonding";
            return (
              <View key={k} style={st.need}>
                <View style={st.needTop}><Text style={st.needLbl}>{label}</Text><Text style={[st.needVal, { color: meterColor(v) }]}>{v}</Text></View>
                <View style={st.meter}><View style={[st.meterFill, { width: `${v}%`, backgroundColor: meterColor(v) }]} /></View>
              </View>
            );
          })}
        </View>

        {/* chores */}
        <Panel title="Do your chores"><Acts list={CHORES} cds={S.cds} onDo={doAction} /></Panel>
        {/* bills */}
        <Panel title="Pay the bills">
          {S.bills.map((b) => {
            const def = BILLS.find((x) => x.id === b.id)!;
            const daysLeft = (b.due - Date.now()) / DAY_MS;
            const due = daysLeft <= 1.5 && !b.paid;
            const status = b.paid ? "paid ✓" : daysLeft > 0 ? `due in ${daysLeft.toFixed(1)} days` : "OVERDUE";
            return (
              <View key={b.id} style={[st.bill, b.paid && { opacity: 0.5 }]}>
                <View style={st.billL}>
                  <Text style={st.billIco}>{def.ico}</Text>
                  <View><Text style={st.billName}>{def.name}</Text>
                    <Text style={[st.billSub, due && { color: C.red }]}>◎{def.amount} · {status}</Text></View>
                </View>
                <TouchableOpacity disabled={b.paid} style={[st.payBtn, b.paid && st.payBtnPaid]} onPress={() => payBill(b.id)}>
                  <Text style={[st.payTxt, b.paid && { color: C.mut }]}>{b.paid ? "paid" : "Pay ◎" + def.amount}</Text>
                </TouchableOpacity>
              </View>
            );
          })}
        </Panel>
        {/* outings */}
        <Panel title="Hang out together"><Acts list={OUTINGS} cds={S.cds} onDo={doAction} /></Panel>
        {/* diary */}
        <Panel title="Diary">
          {S.log.length === 0
            ? <Text style={st.logEmpty}>Your cheetah just moved in. Keep the needs up.</Text>
            : S.log.map((e, i) => (
              <View key={i} style={st.logRow}><Text style={st.logTxt}>{e.m}</Text><Text style={st.logAgo}>{timeAgo(e.t)}</Text></View>
            ))}
        </Panel>

        <View style={st.footer}>
          <Text style={st.footTxt}>Needs decay in real time. Keep all three green.</Text>
          <TouchableOpacity onPress={resetGame}><Text style={st.resetTxt}>reset game</Text></TouchableOpacity>
        </View>
        <View style={{ height: 24 }} />
      </ScrollView>

      {/* rename modal */}
      <Modal visible={renaming} transparent animationType="fade" onRequestClose={() => setRenaming(false)}>
        <View style={st.modalWrap}>
          <View style={st.modalCard}>
            <Text style={st.modalTitle}>Name your roommate</Text>
            <TextInput
              style={st.input} value={nameDraft} onChangeText={setNameDraft}
              placeholder="e.g. Chester" placeholderTextColor={C.mut} maxLength={22} autoFocus
            />
            <View style={st.modalRow}>
              <TouchableOpacity onPress={() => setRenaming(false)}><Text style={st.modalCancel}>Cancel</Text></TouchableOpacity>
              <TouchableOpacity onPress={() => {
                const n = nameDraft.trim();
                if (n) { const s: Save = { ...ref.current!, name: n.slice(0, 22) }; commit(s); say("call me " + n + " 😸"); }
                setRenaming(false);
              }}><Text style={st.modalSave}>Save</Text></TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );

  function mood(s: Save): Mood {
    const o = (s.needs.chores + s.needs.bills + s.needs.bond) / 3;
    return MOODS.find((mm) => o >= mm.min) || MOODS[MOODS.length - 1];
  }
}

/* ───────────────────────────── sub-components ──────────────────── */
function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return <View style={st.panel}><Text style={st.panelH}>{title}</Text>{children}</View>;
}
function Acts({ list, cds, onDo }: { list: Action[]; cds: Record<string, number>; onDo: (a: Action) => void }) {
  const t = Date.now();
  return (
    <View style={st.acts}>
      {list.map((a) => {
        const rem = Math.ceil(((cds[a.id] || 0) - t) / 1000);
        const disabled = rem > 0;
        return (
          <TouchableOpacity key={a.id} activeOpacity={0.8} disabled={disabled}
            style={[st.btn, disabled && { opacity: 0.42 }]} onPress={() => onDo(a)}>
            <Text style={st.btnIco}>{a.ico}</Text>
            <View style={{ flex: 1 }}>
              <Text style={st.btnName}>{a.name}</Text>
              <Text style={st.btnSub}>{a.sub}</Text>
            </View>
            {rem > 0 ? <Text style={st.cool}>{rem}s</Text> : null}
          </TouchableOpacity>
        );
      })}
    </View>
  );
}

/* ───────────────────────────── styles ──────────────────────────── */
const st = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg },
  boot: { flex: 1, backgroundColor: C.bg, alignItems: "center", justifyContent: "center" },
  scroll: { padding: 16, paddingTop: Platform.OS === "ios" ? 58 : 36 },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 12 },
  brand: { flexDirection: "row", alignItems: "center", gap: 10 },
  logo: { fontSize: 26 },
  h1: { color: C.ink, fontSize: 19, fontWeight: "800" },
  small: { color: C.mut, fontSize: 10, fontWeight: "700", letterSpacing: 0.5, marginTop: 1 },
  lvlTxt: { color: C.gold, fontSize: 13, fontWeight: "800", marginBottom: 4 },
  xpbar: { width: 110, height: 7, borderRadius: 99, backgroundColor: "#3a2a12", overflow: "hidden" },
  xpfill: { height: "100%", backgroundColor: C.gold },
  stage: {
    borderWidth: 1, borderColor: C.line, borderRadius: 22, overflow: "hidden",
    backgroundColor: "#1c1308", marginBottom: 12,
  },
  moodTag: { position: "absolute", top: 12, left: 12, zIndex: 2, paddingHorizontal: 11, paddingVertical: 5, borderRadius: 99, backgroundColor: "rgba(20,14,6,0.72)", borderWidth: 1, borderColor: C.line },
  nameTag: { position: "absolute", top: 12, right: 12, zIndex: 2, paddingHorizontal: 11, paddingVertical: 5, borderRadius: 99, backgroundColor: "rgba(20,14,6,0.72)", borderWidth: 1, borderColor: C.line },
  moodTxt: { color: C.ink, fontSize: 12, fontWeight: "800" },
  speech: { position: "absolute", bottom: 14, alignSelf: "center", maxWidth: "86%", paddingHorizontal: 14, paddingVertical: 9, borderRadius: 16, backgroundColor: "rgba(246,234,210,0.96)" },
  speechTxt: { color: "#2a1c0a", fontWeight: "700", fontSize: 13, textAlign: "center" },
  needs: { flexDirection: "row", gap: 8, marginBottom: 12 },
  need: { flex: 1, backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 16, padding: 11 },
  needTop: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 7 },
  needLbl: { color: C.mut, fontSize: 11, fontWeight: "800", letterSpacing: 0.3 },
  needVal: { fontSize: 13, fontWeight: "800" },
  meter: { height: 9, borderRadius: 99, backgroundColor: "#120c05", overflow: "hidden" },
  meterFill: { height: "100%", borderRadius: 99 },
  panel: { backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 18, padding: 14, marginBottom: 12 },
  panelH: { color: C.mut, fontSize: 12, fontWeight: "800", letterSpacing: 0.5, marginBottom: 10, textTransform: "uppercase" },
  acts: { gap: 9 },
  btn: { flexDirection: "row", alignItems: "center", gap: 10, borderWidth: 1, borderColor: C.line, backgroundColor: C.card2, borderRadius: 14, paddingHorizontal: 12, paddingVertical: 11 },
  btnIco: { fontSize: 20, width: 26, textAlign: "center" },
  btnName: { color: C.ink, fontSize: 14, fontWeight: "700" },
  btnSub: { color: C.mut, fontSize: 11, fontWeight: "600", marginTop: 1 },
  cool: { color: C.tan, fontSize: 11, fontWeight: "800" },
  bill: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", backgroundColor: C.card2, borderWidth: 1, borderColor: C.line, borderRadius: 13, paddingHorizontal: 12, paddingVertical: 10, marginBottom: 8 },
  billL: { flexDirection: "row", alignItems: "center", gap: 10, flex: 1 },
  billIco: { fontSize: 18 },
  billName: { color: C.ink, fontSize: 14, fontWeight: "700" },
  billSub: { color: C.mut, fontSize: 11, fontWeight: "600", marginTop: 1 },
  payBtn: { backgroundColor: C.gold, borderRadius: 10, paddingHorizontal: 13, paddingVertical: 7 },
  payBtnPaid: { backgroundColor: "#3a2a12" },
  payTxt: { color: "#2a1c0a", fontWeight: "800", fontSize: 13 },
  logEmpty: { color: C.mut, fontSize: 13 },
  logRow: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: "#33240f", gap: 8 },
  logTxt: { color: C.ink, fontSize: 13, flex: 1 },
  logAgo: { color: C.mut, fontSize: 12, opacity: 0.6 },
  footer: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 4 },
  footTxt: { color: C.mut, fontSize: 11, flex: 1 },
  resetTxt: { color: C.mut, fontSize: 11, textDecorationLine: "underline" },
  modalWrap: { flex: 1, backgroundColor: "rgba(0,0,0,0.6)", alignItems: "center", justifyContent: "center", padding: 24 },
  modalCard: { width: "100%", backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 18, padding: 18 },
  modalTitle: { color: C.ink, fontSize: 16, fontWeight: "800", marginBottom: 12 },
  input: { backgroundColor: C.card2, borderWidth: 1, borderColor: C.line, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, color: C.ink, fontSize: 15, marginBottom: 14 },
  modalRow: { flexDirection: "row", justifyContent: "flex-end", gap: 22 },
  modalCancel: { color: C.mut, fontSize: 15, fontWeight: "700" },
  modalSave: { color: C.gold, fontSize: 15, fontWeight: "800" },
});
