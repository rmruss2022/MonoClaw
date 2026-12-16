// UNUSED since 38f49fa (2026-12-15): Contacts is 100% local on-device, so ContactsApp no longer shows a login gate.
// Kept only until the rolodex cloud-sync decision is made; delete together with login()/signup() stubs in src/api.ts.
import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  StyleSheet,
  KeyboardAvoidingView,
  Platform,
  TouchableOpacity,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { C } from '../theme';
import { Btn } from '../ui';
import { login, signup } from '../api';

export default function LoginScreen({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<'login' | 'signup'>('login');
  const [email, setEmail] = useState('');
  const [pw, setPw] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function go() {
    setErr('');
    setBusy(true);
    try {
      if (mode === 'login') await login(email.trim(), pw);
      else await signup(email.trim(), pw);
      onDone();
    } catch (e: any) {
      setErr(e?.message || 'Could not sign in.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }}>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={{ flex: 1, justifyContent: 'center', padding: 26 }}
      >
        <Text style={s.logo}>Contacts</Text>
        <Text style={s.tag}>Your network, curated.</Text>

        <View style={s.card}>
          <Text style={s.label}>Email</Text>
          <TextInput
            value={email}
            onChangeText={setEmail}
            placeholder="you@example.com"
            placeholderTextColor={C.faint}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="email-address"
            style={s.input}
          />
          <Text style={[s.label, { marginTop: 14 }]}>Password</Text>
          <TextInput
            value={pw}
            onChangeText={setPw}
            placeholder="••••••••"
            placeholderTextColor={C.faint}
            secureTextEntry
            style={s.input}
          />
          {!!err && <Text style={s.err}>{err}</Text>}
          <Btn
            title={mode === 'login' ? 'Sign in' : 'Create account'}
            onPress={go}
            loading={busy}
            style={{ marginTop: 18 }}
          />
          <TouchableOpacity
            onPress={() => {
              setMode(mode === 'login' ? 'signup' : 'login');
              setErr('');
            }}
            style={{ marginTop: 16, alignItems: 'center' }}
          >
            <Text style={{ color: C.dim }}>
              {mode === 'login'
                ? "No account? Create one"
                : 'Already have an account? Sign in'}
            </Text>
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  logo: { color: C.text, fontSize: 34, fontWeight: '900', textAlign: 'center' },
  tag: { color: C.dim, textAlign: 'center', marginTop: 6, marginBottom: 26 },
  card: {
    backgroundColor: C.card,
    borderRadius: 18,
    padding: 20,
    borderWidth: 1,
    borderColor: C.line,
  },
  label: { color: C.dim, fontSize: 13, fontWeight: '700', marginBottom: 6 },
  input: {
    backgroundColor: C.card2,
    color: C.text,
    borderRadius: 11,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 16,
    borderWidth: 1,
    borderColor: C.line,
  },
  err: { color: C.danger, marginTop: 14, fontWeight: '600' },
});
