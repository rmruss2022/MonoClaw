import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  Modal,
} from 'react-native';
import { C } from '../theme';
import { Avatar, Btn, Chip } from '../ui';
import { Staged, importStaged } from '../api';

const FIELDS: [keyof Staged, string][] = [
  ['name', 'Name'],
  ['company', 'Company'],
  ['title', 'Title'],
  ['phone', 'Phone'],
  ['email', 'Email'],
  ['location', 'Location'],
  ['instagram', 'Instagram'],
  ['notes', 'Notes'],
];

const PRIOS: [string, string][] = [
  ['high', 'Key'],
  ['normal', 'Warm'],
  ['low', 'Casual'],
];

export default function ImportModal({
  person,
  onClose,
  onImported,
}: {
  person: Staged | null;
  onClose: () => void;
  onImported: (name: string) => void;
}) {
  // fields selected for import — everything present is on by default
  const [sel, setSel] = useState<Record<string, boolean>>({});
  const [note, setNote] = useState('');
  const [date, setDate] = useState('');
  const [prio, setPrio] = useState('normal');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  // reset state whenever a new person opens
  React.useEffect(() => {
    if (!person) return;
    const init: Record<string, boolean> = {};
    for (const [k] of FIELDS) {
      const v = (person as any)[k];
      init[k as string] = !!(v && String(v).trim());
    }
    init['name'] = true;
    setSel(init);
    setNote('');
    setDate('');
    setPrio('normal');
    setErr('');
  }, [person?.id]);

  if (!person) return null;

  async function doImport() {
    if (!person) return;
    setBusy(true);
    setErr('');
    try {
      const fields = Object.keys(sel).filter((k) => sel[k]);
      await importStaged({
        id: person.id,
        fields,
        follow_up_note: note.trim(),
        follow_up_date: date.trim(),
        priority: prio,
      });
      onImported(person.name);
    } catch (e: any) {
      setErr(e?.message || 'Import failed.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <View style={s.backdrop}>
        <View style={s.sheet}>
          <View style={s.grab} />
          <ScrollView showsVerticalScrollIndicator={false}>
            <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 4 }}>
              <Avatar name={person.name} size={48} />
              <View style={{ marginLeft: 12, flex: 1 }}>
                <Text style={s.name}>{person.name}</Text>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
                  {!!person.company && <Chip label={person.company} tone="dim" />}
                  <Chip
                    label={person.source === 'instagram' ? 'Instagram' : 'iCloud'}
                    tone={person.source === 'instagram' ? 'ig' : 'icloud'}
                  />
                </View>
              </View>
            </View>

            <Text style={s.section}>Import which fields?</Text>
            {FIELDS.map(([k, lbl]) => {
              const v = (person as any)[k];
              if (!v || !String(v).trim()) return null;
              const on = !!sel[k as string];
              const locked = k === 'name';
              return (
                <TouchableOpacity
                  key={k as string}
                  activeOpacity={0.7}
                  disabled={locked}
                  onPress={() => setSel((p) => ({ ...p, [k]: !p[k as string] }))}
                  style={s.fieldRow}
                >
                  <View style={[s.check, on && s.checkOn]}>
                    {on && <Text style={s.checkMark}>✓</Text>}
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={s.fieldLabel}>{lbl}</Text>
                    <Text style={s.fieldVal} numberOfLines={1}>
                      {String(v)}
                    </Text>
                  </View>
                </TouchableOpacity>
              );
            })}

            <Text style={s.section}>Add a follow-up (optional)</Text>
            <TextInput
              value={note}
              onChangeText={setNote}
              placeholder="e.g. Intro to the design team"
              placeholderTextColor={C.faint}
              style={s.input}
            />
            <TextInput
              value={date}
              onChangeText={setDate}
              placeholder="When? e.g. 2026-12-22 (optional)"
              placeholderTextColor={C.faint}
              autoCapitalize="none"
              style={[s.input, { marginTop: 10 }]}
            />

            <Text style={s.section}>Priority</Text>
            <View style={{ flexDirection: 'row' }}>
              {PRIOS.map(([v, lbl]) => (
                <TouchableOpacity
                  key={v}
                  onPress={() => setPrio(v)}
                  style={[s.prio, prio === v && s.prioOn]}
                >
                  <Text style={{ color: prio === v ? '#0b0b12' : C.dim, fontWeight: '800' }}>
                    {lbl}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>

            {!!err && <Text style={s.err}>{err}</Text>}

            <Btn
              title="Add to Contacts"
              onPress={doImport}
              loading={busy}
              style={{ marginTop: 20 }}
            />
            <Btn title="Cancel" kind="ghost" onPress={onClose} style={{ marginTop: 10, marginBottom: 20 }} />
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const s = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.55)', justifyContent: 'flex-end' },
  sheet: {
    backgroundColor: C.bg,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    padding: 20,
    maxHeight: '90%',
    borderTopWidth: 1,
    borderColor: C.line,
  },
  grab: {
    width: 42,
    height: 5,
    borderRadius: 3,
    backgroundColor: C.line,
    alignSelf: 'center',
    marginBottom: 14,
  },
  name: { color: C.text, fontWeight: '800', fontSize: 19 },
  section: { color: C.dim, fontWeight: '800', fontSize: 13, marginTop: 20, marginBottom: 8 },
  fieldRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderColor: C.line,
  },
  check: {
    width: 24,
    height: 24,
    borderRadius: 7,
    borderWidth: 2,
    borderColor: C.line,
    marginRight: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkOn: { backgroundColor: C.accent, borderColor: C.accent },
  checkMark: { color: '#0b0b12', fontWeight: '900', fontSize: 14 },
  fieldLabel: { color: C.faint, fontSize: 12, fontWeight: '700' },
  fieldVal: { color: C.text, fontSize: 15, marginTop: 1 },
  input: {
    backgroundColor: C.card2,
    color: C.text,
    borderRadius: 11,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    borderWidth: 1,
    borderColor: C.line,
  },
  prio: {
    flex: 1,
    alignItems: 'center',
    paddingVertical: 11,
    borderRadius: 11,
    borderWidth: 1,
    borderColor: C.line,
    marginRight: 8,
  },
  prioOn: { backgroundColor: C.accent2, borderColor: C.accent2 },
  err: { color: C.danger, marginTop: 14, fontWeight: '600' },
});
