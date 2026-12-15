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
import { Avatar, Chip, Empty } from '../ui';
import { Contact, Profile, listContacts, getProfile } from '../api';
import { syncDeviceContacts } from '../contactsSync';

export default function NetworkScreen({
  onOpenContact,
  onEditProfile,
  onReviewBump,
}: {
  onOpenContact: (c: Contact) => void;
  onEditProfile: (p: Profile) => void;
  onReviewBump: () => void; // tell parent to refresh review badge
}) {
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [q, setQ] = useState('');
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [err, setErr] = useState('');
  const [toast, setToast] = useState('');

  const load = useCallback(async (query = q) => {
    try {
      setErr('');
      const [list, prof] = await Promise.all([listContacts(query), getProfile()]);
      setContacts(list);
      setProfile(prof);
    } catch (e: any) {
      setErr(e?.message || 'Could not load your network.');
    } finally {
      setLoading(false);
    }
  }, [q]);

  React.useEffect(() => {
    load('');
  }, []);

  function flash(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(''), 3000);
  }

  async function onSync() {
    setSyncing(true);
    try {
      const r = await syncDeviceContacts();
      onReviewBump();
      if (r.added || r.refreshed) {
        flash(
          `${r.added} new, ${r.refreshed} updated → open Review to add them`
        );
      } else {
        flash(`Scanned ${r.scanned} contacts — nothing new to review`);
      }
    } catch (e: any) {
      Alert.alert('Sync failed', e?.message || 'Could not read contacts.');
    } finally {
      setSyncing(false);
    }
  }

  const header = (
    <View>
      {/* own profile card */}
      {profile && (
        <TouchableOpacity
          activeOpacity={0.9}
          onPress={() => onEditProfile(profile)}
          style={s.me}
        >
          <Avatar name={profile.name || 'You'} size={52} />
          <View style={{ flex: 1, marginLeft: 14 }}>
            <Text style={s.meName}>{profile.name || 'Set up your profile'}</Text>
            <Text style={s.meHead} numberOfLines={1}>
              {profile.headline || 'Tap to add a headline others see'}
            </Text>
          </View>
          <Text style={s.edit}>Edit</Text>
        </TouchableOpacity>
      )}

      <TouchableOpacity
        onPress={onSync}
        disabled={syncing}
        activeOpacity={0.85}
        style={[s.sync, syncing && { opacity: 0.6 }]}
      >
        <Text style={s.syncIcon}>⟳</Text>
        <Text style={s.syncText}>
          {syncing ? 'Reading iPhone contacts…' : 'Sync iPhone contacts'}
        </Text>
      </TouchableOpacity>

      <TextInput
        value={q}
        onChangeText={(t) => {
          setQ(t);
          load(t);
        }}
        placeholder="Search your network"
        placeholderTextColor={C.faint}
        style={s.search}
      />
      <Text style={s.count}>
        {contacts.length} {contacts.length === 1 ? 'person' : 'people'}
      </Text>
    </View>
  );

  function renderItem({ item }: { item: Contact }) {
    const bits = [item.company, item.title, item.location].filter(Boolean);
    const days = item.days_since_contact;
    return (
      <TouchableOpacity activeOpacity={0.85} style={s.row} onPress={() => onOpenContact(item)}>
        <Avatar name={item.name} />
        <View style={{ flex: 1, marginLeft: 12 }}>
          <Text style={s.name}>{item.name}</Text>
          {!!bits.length && (
            <Text style={s.sub} numberOfLines={1}>
              {bits.join(' · ')}
            </Text>
          )}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
            {!!item.category && <Chip label={item.category} tone="accent" />}
            {!!item.instagram && <Chip label={'@' + item.instagram} tone="ig" />}
            {item.reach_out ? <Chip label="follow up" tone="dim" /> : null}
          </View>
        </View>
        {typeof days === 'number' && (
          <Text style={s.days}>{days === 0 ? 'today' : `${days}d`}</Text>
        )}
      </TouchableOpacity>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <View style={{ paddingHorizontal: 16, paddingTop: 8 }}>
        <Text style={s.title}>Network</Text>
      </View>
      <FlatList
        data={contacts}
        keyExtractor={(x) => String(x.id)}
        renderItem={renderItem}
        ListHeaderComponent={header}
        contentContainerStyle={{ padding: 16, paddingBottom: 70 }}
        refreshControl={
          <RefreshControl refreshing={loading} onRefresh={() => load()} tintColor={C.accent} />
        }
        ListEmptyComponent={
          loading ? undefined : err ? (
            <Empty icon="⚠️" title="Couldn't load" sub={err} />
          ) : (
            <Empty
              icon="👋"
              title="No contacts yet"
              sub="Sync your iPhone contacts above, then add people from the Review tab."
            />
          )
        }
      />
      {!!toast && (
        <View style={s.toast}>
          <Text style={{ color: '#0b0b12', fontWeight: '800', textAlign: 'center' }}>
            {toast}
          </Text>
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  title: { color: C.text, fontSize: 28, fontWeight: '900', marginBottom: 6 },
  me: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: C.card,
    borderRadius: 16,
    padding: 14,
    borderWidth: 1.5,
    borderColor: C.accent,
    marginBottom: 12,
  },
  meName: { color: C.text, fontWeight: '900', fontSize: 17 },
  meHead: { color: C.dim, marginTop: 2 },
  edit: { color: C.accent, fontWeight: '800' },
  sync: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(91,224,200,0.12)',
    borderWidth: 1,
    borderColor: C.accent2,
    borderRadius: 13,
    paddingVertical: 13,
    marginBottom: 12,
  },
  syncIcon: { color: C.accent2, fontSize: 18, fontWeight: '900', marginRight: 8 },
  syncText: { color: C.accent2, fontWeight: '800', fontSize: 15 },
  search: {
    backgroundColor: C.card,
    color: C.text,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderWidth: 1,
    borderColor: C.line,
  },
  count: { color: C.faint, marginTop: 10, marginBottom: 4, fontWeight: '700' },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: C.card,
    borderRadius: 16,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: C.line,
  },
  name: { color: C.text, fontWeight: '800', fontSize: 16 },
  sub: { color: C.dim, marginTop: 2, marginBottom: 2 },
  days: { color: C.faint, fontWeight: '700' },
  toast: {
    position: 'absolute',
    bottom: 26,
    left: 20,
    right: 20,
    backgroundColor: C.good,
    paddingHorizontal: 18,
    paddingVertical: 13,
    borderRadius: 14,
  },
});
