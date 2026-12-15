import React, { useState } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  Linking,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { C } from '../theme';
import { Avatar, Btn, Chip } from '../ui';
import { Contact, touchContact, deleteContact, setReachout } from '../api';

function Field({ label, value, onPress }: { label: string; value?: string; onPress?: () => void }) {
  if (!value) return null;
  return (
    <TouchableOpacity disabled={!onPress} activeOpacity={0.7} onPress={onPress} style={s.field}>
      <Text style={s.fieldLabel}>{label}</Text>
      <Text style={[s.fieldVal, onPress && { color: C.accent2 }]}>{value}</Text>
    </TouchableOpacity>
  );
}

export default function ContactScreen({
  contact,
  onBack,
  onChanged,
}: {
  contact: Contact;
  onBack: () => void;
  onChanged: () => void;
}) {
  const [c, setC] = useState<Contact>(contact);
  const [busy, setBusy] = useState(false);

  async function touch() {
    setBusy(true);
    try {
      await touchContact(c.id);
      setC({ ...c, days_since_contact: 0 });
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  async function toggleReach() {
    const next = !c.reach_out;
    await setReachout(c.id, next, c.reach_reason);
    setC({ ...c, reach_out: next ? 1 : 0 });
    onChanged();
  }

  function remove() {
    Alert.alert('Delete', `Remove ${c.name} from your network?`, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: async () => {
          await deleteContact(c.id);
          onChanged();
          onBack();
        },
      },
    ]);
  }

  const bits = [c.title, c.company].filter(Boolean).join(' · ');

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }} edges={['top']}>
      <View style={s.nav}>
        <TouchableOpacity onPress={onBack}>
          <Text style={s.back}>‹ Back</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={remove}>
          <Text style={{ color: C.danger, fontWeight: '700' }}>Delete</Text>
        </TouchableOpacity>
      </View>
      <ScrollView contentContainerStyle={{ padding: 20 }}>
        <View style={{ alignItems: 'center' }}>
          <Avatar name={c.name} size={84} />
          <Text style={s.name}>{c.name}</Text>
          {!!bits && <Text style={s.sub}>{bits}</Text>}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center' }}>
            {!!c.category && <Chip label={c.category} tone="accent" />}
            {!!c.how_met && <Chip label={c.how_met} tone="dim" />}
            {c.reach_out ? <Chip label="follow up" tone="ig" /> : null}
          </View>
        </View>

        {c.reach_out && !!c.reach_reason && (
          <View style={s.reach}>
            <Text style={{ color: C.warn, fontWeight: '800', marginBottom: 2 }}>Follow up</Text>
            <Text style={{ color: C.text }}>{c.reach_reason}</Text>
          </View>
        )}

        <View style={s.card}>
          <Field
            label="Phone"
            value={c.phone}
            onPress={c.phone ? () => Linking.openURL(`tel:${c.phone}`) : undefined}
          />
          <Field
            label="Email"
            value={c.email}
            onPress={c.email ? () => Linking.openURL(`mailto:${c.email}`) : undefined}
          />
          <Field
            label="Instagram"
            value={c.instagram ? '@' + c.instagram : undefined}
            onPress={
              c.instagram ? () => Linking.openURL(`https://instagram.com/${c.instagram}`) : undefined
            }
          />
          <Field label="Location" value={c.location} />
          <Field label="Notes" value={c.notes} />
          {typeof c.days_since_contact === 'number' && (
            <Field
              label="Last contact"
              value={
                c.days_since_contact === 0
                  ? 'Today'
                  : `${c.days_since_contact} days ago`
              }
            />
          )}
        </View>

        <Btn title="Log a touchpoint (contacted today)" onPress={touch} loading={busy} />
        <Btn
          title={c.reach_out ? 'Remove from follow-up list' : 'Add to follow-up list'}
          kind="ghost"
          onPress={toggleReach}
          style={{ marginTop: 10 }}
        />
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  nav: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  back: { color: C.accent, fontWeight: '700', fontSize: 16 },
  name: { color: C.text, fontSize: 24, fontWeight: '900', marginTop: 12 },
  sub: { color: C.dim, marginTop: 4, marginBottom: 6 },
  reach: {
    backgroundColor: 'rgba(255,180,92,0.1)',
    borderRadius: 14,
    padding: 14,
    marginTop: 18,
    borderWidth: 1,
    borderColor: 'rgba(255,180,92,0.3)',
  },
  card: {
    backgroundColor: C.card,
    borderRadius: 16,
    padding: 6,
    marginVertical: 18,
    borderWidth: 1,
    borderColor: C.line,
  },
  field: { paddingHorizontal: 12, paddingVertical: 12, borderBottomWidth: 1, borderColor: C.line },
  fieldLabel: { color: C.faint, fontSize: 12, fontWeight: '700' },
  fieldVal: { color: C.text, fontSize: 16, marginTop: 2 },
});
