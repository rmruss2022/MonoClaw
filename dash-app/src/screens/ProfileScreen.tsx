import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  ScrollView,
  StyleSheet,
  KeyboardAvoidingView,
  Platform,
  TouchableOpacity,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { C } from '../theme';
import { Btn } from '../ui';
import { Profile, saveProfile, logout } from '../api';

const FIELDS: { key: keyof Profile; label: string; multi?: boolean; ph: string }[] = [
  { key: 'name', label: 'Name', ph: 'Your full name' },
  { key: 'headline', label: 'Headline', ph: 'e.g. Product designer · NYC' },
  { key: 'bio', label: 'Bio', multi: true, ph: 'A sentence or two about you' },
  { key: 'services', label: 'What you offer', multi: true, ph: 'Skills, services, how you help' },
  { key: 'interests', label: 'Interests', ph: 'Comma-separated' },
  { key: 'location', label: 'Location', ph: 'City' },
  { key: 'instagram', label: 'Instagram', ph: 'handle (no @)' },
  { key: 'website', label: 'Website', ph: 'https://' },
];

export default function ProfileScreen({
  profile,
  onBack,
  onSaved,
  onSignedOut,
}: {
  profile: Profile;
  onBack: () => void;
  onSaved: () => void;
  onSignedOut: () => void;
}) {
  const [p, setP] = useState<Profile>({ ...profile });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function save() {
    setBusy(true);
    setErr('');
    try {
      await saveProfile(p);
      onSaved();
      onBack();
    } catch (e: any) {
      setErr(e?.message || 'Could not save.');
    } finally {
      setBusy(false);
    }
  }

  async function doLogout() {
    await logout();
    onSignedOut();
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }} edges={['top']}>
      <View style={s.nav}>
        <TouchableOpacity onPress={onBack}>
          <Text style={s.back}>‹ Back</Text>
        </TouchableOpacity>
        <Text style={s.title}>Your profile</Text>
        <View style={{ width: 50 }} />
      </View>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={{ flex: 1 }}
      >
        <ScrollView contentContainerStyle={{ padding: 20, paddingBottom: 40 }}>
          {FIELDS.map((f) => (
            <View key={f.key as string} style={{ marginBottom: 14 }}>
              <Text style={s.label}>{f.label}</Text>
              <TextInput
                value={(p[f.key] as string) || ''}
                onChangeText={(t) => setP((prev) => ({ ...prev, [f.key]: t }))}
                placeholder={f.ph}
                placeholderTextColor={C.faint}
                multiline={f.multi}
                autoCapitalize={f.key === 'instagram' || f.key === 'website' ? 'none' : 'sentences'}
                style={[s.input, f.multi && { height: 88, textAlignVertical: 'top' }]}
              />
            </View>
          ))}
          {!!err && <Text style={s.err}>{err}</Text>}
          <Btn title="Save profile" onPress={save} loading={busy} style={{ marginTop: 6 }} />
          <Btn
            title="Sign out"
            kind="danger"
            onPress={doLogout}
            style={{ marginTop: 24 }}
          />
        </ScrollView>
      </KeyboardAvoidingView>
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
  back: { color: C.accent, fontWeight: '700', fontSize: 16, width: 50 },
  title: { color: C.text, fontWeight: '900', fontSize: 17 },
  label: { color: C.dim, fontSize: 13, fontWeight: '700', marginBottom: 6 },
  input: {
    backgroundColor: C.card,
    color: C.text,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 16,
    borderWidth: 1,
    borderColor: C.line,
  },
  err: { color: C.danger, marginTop: 8, fontWeight: '600' },
});
