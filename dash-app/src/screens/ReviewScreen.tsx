import React, { useCallback, useState } from 'react';
import {
  View,
  Text,
  FlatList,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  RefreshControl,
  Alert,
} from 'react-native';
import { C } from '../theme';
import { Avatar, Btn, Chip, Empty } from '../ui';
import { Staged, listStaged, dismissStaged } from '../api';
import ImportModal from './ImportModal';

export default function ReviewScreen({
  onCountChange,
}: {
  onCountChange?: (n: number) => void;
}) {
  const [items, setItems] = useState<Staged[]>([]);
  const [q, setQ] = useState('');
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');
  const [active, setActive] = useState<Staged | null>(null);
  const [toast, setToast] = useState('');

  const load = useCallback(
    async (query = q) => {
      try {
        setErr('');
        const j = await listStaged('new', query);
        setItems(j.staged || []);
        onCountChange?.(j.counts?.new || 0);
      } catch (e: any) {
        setErr(e?.message || 'Could not load the review inbox.');
      } finally {
        setLoading(false);
      }
    },
    [q, onCountChange]
  );

  React.useEffect(() => {
    load('');
  }, []);

  function flash(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(''), 2400);
  }

  async function onDismiss(p: Staged) {
    Alert.alert('Dismiss', `Remove ${p.name} from Review?`, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Dismiss',
        style: 'destructive',
        onPress: async () => {
          await dismissStaged(p.id);
          load();
        },
      },
    ]);
  }

  function renderItem({ item }: { item: Staged }) {
    const bits = [item.company, item.title, item.location].filter(Boolean);
    return (
      <View style={s.row}>
        <Avatar name={item.name} />
        <View style={{ flex: 1, marginLeft: 12 }}>
          <Text style={s.name}>{item.name}</Text>
          {!!bits.length && (
            <Text style={s.sub} numberOfLines={1}>
              {bits.join(' · ')}
            </Text>
          )}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
            <Chip
              label={item.source === 'instagram' ? 'Instagram' : 'iCloud'}
              tone={item.source === 'instagram' ? 'ig' : 'icloud'}
            />
            {!!item.email && <Chip label="email" tone="dim" />}
            {!!item.phone && <Chip label="phone" tone="dim" />}
            {!!item.instagram && <Chip label={'@' + item.instagram} tone="ig" />}
          </View>
        </View>
        <View style={{ alignItems: 'flex-end' }}>
          <TouchableOpacity style={s.add} onPress={() => setActive(item)}>
            <Text style={{ color: '#0b0b12', fontWeight: '900' }}>Add</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => onDismiss(item)} style={{ marginTop: 8 }}>
            <Text style={{ color: C.faint, fontWeight: '700' }}>Dismiss</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <View style={s.head}>
        <Text style={s.title}>Review</Text>
        <Text style={s.hint}>
          People from your syncs land here. Pick who to keep and which details to import.
        </Text>
        <TextInput
          value={q}
          onChangeText={(t) => {
            setQ(t);
            load(t);
          }}
          placeholder="Search review inbox"
          placeholderTextColor={C.faint}
          style={s.search}
        />
      </View>

      {!!err && (
        <View style={{ padding: 20 }}>
          <Text style={{ color: C.danger }}>{err}</Text>
          <Btn title="Retry" kind="ghost" onPress={() => load()} style={{ marginTop: 12 }} />
        </View>
      )}

      <FlatList
        data={items}
        keyExtractor={(x) => String(x.id)}
        renderItem={renderItem}
        contentContainerStyle={{ padding: 16, paddingBottom: 60 }}
        refreshControl={
          <RefreshControl
            refreshing={loading}
            onRefresh={() => load()}
            tintColor={C.accent}
          />
        }
        ListEmptyComponent={
          !loading && !err ? (
            <Empty
              icon="📥"
              title="Review inbox is empty"
              sub="Sync your iPhone contacts from the Network tab, then come back to cherry-pick who to add."
            />
          ) : undefined
        }
      />

      {!!toast && (
        <View style={s.toast}>
          <Text style={{ color: '#0b0b12', fontWeight: '800' }}>{toast}</Text>
        </View>
      )}

      <ImportModal
        person={active}
        onClose={() => setActive(null)}
        onImported={(name) => {
          setActive(null);
          flash(`Added ${name} to Contacts`);
          load();
        }}
      />
    </View>
  );
}

const s = StyleSheet.create({
  head: { paddingHorizontal: 16, paddingTop: 8, paddingBottom: 6 },
  title: { color: C.text, fontSize: 28, fontWeight: '900' },
  hint: { color: C.dim, marginTop: 4, lineHeight: 19 },
  search: {
    backgroundColor: C.card,
    color: C.text,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 11,
    marginTop: 12,
    borderWidth: 1,
    borderColor: C.line,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: C.card,
    borderRadius: 16,
    padding: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: C.line,
  },
  name: { color: C.text, fontWeight: '800', fontSize: 16 },
  sub: { color: C.dim, marginTop: 2, marginBottom: 2 },
  add: {
    backgroundColor: C.accent2,
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 10,
  },
  toast: {
    position: 'absolute',
    bottom: 26,
    alignSelf: 'center',
    backgroundColor: C.good,
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 999,
  },
});
