// The whole native "Contacts" experience: a Network/Review sub-tab bar, and
// pushed detail / profile screens. Self-contained state router so we avoid
// adding a navigation native-module dependency.
//
// LOCAL MODE: everything is stored on-device (see src/api.ts). There is no
// cloud account, so there is nothing to log into — the login gate is removed
// and the app opens straight to the Network tab.
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { C } from './theme';
import { Contact, Profile, loadToken } from './api';
import NetworkScreen from './screens/NetworkScreen';
import ReviewScreen from './screens/ReviewScreen';
import ContactScreen from './screens/ContactScreen';
import ProfileScreen from './screens/ProfileScreen';

type Route =
  | { name: 'tabs' }
  | { name: 'contact'; contact: Contact }
  | { name: 'profile'; profile: Profile };

export default function ContactsApp() {
  const [ready, setReady] = useState(false);
  const [tab, setTab] = useState<'network' | 'review'>('network');
  const [route, setRoute] = useState<Route>({ name: 'tabs' });
  const [reviewCount, setReviewCount] = useState(0);
  const [netKey, setNetKey] = useState(0); // bump to force NetworkScreen reload
  const [reviewKey, setReviewKey] = useState(0);

  useEffect(() => {
    (async () => {
      // Warm the local store, then open straight to the Network tab.
      await loadToken();
      setReady(true);
    })();
  }, []);

  function bumpNet() {
    setNetKey((k) => k + 1);
  }
  function bumpReview() {
    setReviewKey((k) => k + 1);
  }

  if (!ready) {
    return (
      <View style={[s.full, { justifyContent: 'center' }]}>
        <ActivityIndicator color={C.accent} />
      </View>
    );
  }

  if (route.name === 'contact') {
    return (
      <ContactScreen
        contact={route.contact}
        onBack={() => setRoute({ name: 'tabs' })}
        onChanged={bumpNet}
      />
    );
  }

  if (route.name === 'profile') {
    return (
      <ProfileScreen
        profile={route.profile}
        onBack={() => setRoute({ name: 'tabs' })}
        onSaved={bumpNet}
        onSignedOut={() => {
          // Local mode: no account to sign out of. Just return to the tabs.
          setRoute({ name: 'tabs' });
          setTab('network');
        }}
      />
    );
  }

  return (
    <SafeAreaView style={s.full} edges={['top']}>
      <View style={{ flex: 1 }}>
        {tab === 'network' ? (
          <NetworkScreen
            key={'net' + netKey}
            onOpenContact={(c) => setRoute({ name: 'contact', contact: c })}
            onEditProfile={(p) => setRoute({ name: 'profile', profile: p })}
            onReviewBump={() => {
              setReviewCount((n) => n); // count refreshes on Review mount
              bumpReview();
            }}
          />
        ) : (
          <ReviewScreen key={'rev' + reviewKey} onCountChange={setReviewCount} />
        )}
      </View>
      <View style={s.subtabs}>
        <SubTab
          label="Network"
          active={tab === 'network'}
          onPress={() => setTab('network')}
        />
        <SubTab
          label="Review"
          active={tab === 'review'}
          badge={reviewCount}
          onPress={() => {
            setTab('review');
            bumpReview();
          }}
        />
      </View>
    </SafeAreaView>
  );
}

function SubTab({
  label,
  active,
  onPress,
  badge,
}: {
  label: string;
  active: boolean;
  onPress: () => void;
  badge?: number;
}) {
  return (
    <TouchableOpacity style={s.subtab} onPress={onPress} activeOpacity={0.8}>
      <View style={{ flexDirection: 'row', alignItems: 'center' }}>
        <Text style={[s.subtabText, active && { color: C.accent }]}>{label}</Text>
        {!!badge && (
          <View style={s.badge}>
            <Text style={s.badgeText}>{badge > 99 ? '99+' : badge}</Text>
          </View>
        )}
      </View>
      {active && <View style={s.underline} />}
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  full: { flex: 1, backgroundColor: C.bg },
  subtabs: {
    flexDirection: 'row',
    borderTopWidth: 1,
    borderColor: C.line,
    backgroundColor: C.card,
  },
  subtab: { flex: 1, alignItems: 'center', paddingVertical: 12 },
  subtabText: { color: C.dim, fontWeight: '800', fontSize: 15 },
  underline: {
    position: 'absolute',
    bottom: 0,
    height: 3,
    width: 46,
    borderRadius: 3,
    backgroundColor: C.accent,
  },
  badge: {
    backgroundColor: C.ig,
    minWidth: 20,
    paddingHorizontal: 6,
    height: 20,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
    marginLeft: 6,
  },
  badgeText: { color: '#fff', fontSize: 11, fontWeight: '800' },
});
