import React from 'react';
import {
  View,
  Text,
  TouchableOpacity,
  ActivityIndicator,
  StyleSheet,
} from 'react-native';
import { C, avatarColor, initials } from './theme';

export function Avatar({ name, size = 44 }: { name?: string; size?: number }) {
  return (
    <View
      style={{
        width: size,
        height: size,
        borderRadius: size / 2,
        backgroundColor: avatarColor(name),
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <Text style={{ color: '#0b0b12', fontWeight: '800', fontSize: size * 0.36 }}>
        {initials(name)}
      </Text>
    </View>
  );
}

export function Chip({
  label,
  tone,
}: {
  label: string;
  tone?: 'ig' | 'icloud' | 'accent' | 'dim';
}) {
  const bg =
    tone === 'ig'
      ? 'rgba(225,48,108,0.16)'
      : tone === 'icloud'
      ? 'rgba(74,158,255,0.16)'
      : tone === 'accent'
      ? 'rgba(124,92,255,0.16)'
      : 'rgba(255,255,255,0.06)';
  const fg =
    tone === 'ig'
      ? C.ig
      : tone === 'icloud'
      ? C.icloud
      : tone === 'accent'
      ? C.accent
      : C.dim;
  return (
    <View style={[s.chip, { backgroundColor: bg }]}>
      <Text style={{ color: fg, fontSize: 11, fontWeight: '700' }}>{label}</Text>
    </View>
  );
}

export function Btn({
  title,
  onPress,
  kind = 'primary',
  loading,
  disabled,
  style,
}: {
  title: string;
  onPress: () => void;
  kind?: 'primary' | 'ghost' | 'danger';
  loading?: boolean;
  disabled?: boolean;
  style?: any;
}) {
  const bg =
    kind === 'primary' ? C.accent : kind === 'danger' ? 'rgba(255,92,124,0.14)' : 'transparent';
  const fg = kind === 'primary' ? '#0b0b12' : kind === 'danger' ? C.danger : C.text;
  const border = kind === 'ghost' ? C.line : 'transparent';
  return (
    <TouchableOpacity
      activeOpacity={0.85}
      disabled={disabled || loading}
      onPress={onPress}
      style={[
        s.btn,
        { backgroundColor: bg, borderColor: border, opacity: disabled ? 0.5 : 1 },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={fg} />
      ) : (
        <Text style={{ color: fg, fontWeight: '800', fontSize: 15 }}>{title}</Text>
      )}
    </TouchableOpacity>
  );
}

export function Empty({ icon, title, sub }: { icon: string; title: string; sub?: string }) {
  return (
    <View style={s.empty}>
      <Text style={{ fontSize: 40 }}>{icon}</Text>
      <Text style={{ color: C.text, fontWeight: '800', fontSize: 16, marginTop: 10 }}>
        {title}
      </Text>
      {!!sub && (
        <Text style={{ color: C.dim, textAlign: 'center', marginTop: 6, lineHeight: 20 }}>
          {sub}
        </Text>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  chip: {
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: 999,
    marginRight: 6,
    marginTop: 4,
  },
  btn: {
    paddingVertical: 13,
    paddingHorizontal: 18,
    borderRadius: 13,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
  },
  empty: { alignItems: 'center', justifyContent: 'center', padding: 40, marginTop: 40 },
});
