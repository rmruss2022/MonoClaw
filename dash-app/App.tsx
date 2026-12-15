import React, { useRef, useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { WebView as RNWebView } from 'react-native-webview';

// React 19 + react-native-webview 14 types collapse the props to `never`;
// use a loosely-typed alias so valid props typecheck.
const WebView = RNWebView as unknown as React.ComponentType<any>;
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import ContactsApp from './src/ContactsApp';

type Tab = { key: string; label: string; icon: string; url?: string; native?: boolean };

const TABS: Tab[] = [
  { key: 'dash', label: 'Dash', icon: '◴', url: 'https://dash.bedrock.casa/' },
  { key: 'events', label: 'Events', icon: '▦', url: 'https://marquee.bedrock.casa/' },
  { key: 'contacts', label: 'Contacts', icon: '☍', native: true },
];

const BG = '#0b0b12';

export default function App() {
  const [active, setActive] = useState('dash');

  return (
    <SafeAreaProvider>
      <StatusBar style="light" />
      <View style={styles.root}>
        <View style={styles.body}>
          {/* WebView tabs stay mounted so their scroll/session persist */}
          {TABS.filter((t) => t.url).map((t) => (
            <Panel key={t.key} tab={t} active={active === t.key} />
          ))}
          {/* Native Contacts experience */}
          <View
            style={[StyleSheet.absoluteFill, { opacity: active === 'contacts' ? 1 : 0 }]}
            pointerEvents={active === 'contacts' ? 'auto' : 'none'}
          >
            {active === 'contacts' && <ContactsApp />}
          </View>
        </View>
        <SafeAreaView edges={['bottom']} style={styles.tabWrap}>
          <View style={styles.tabbar}>
            {TABS.map((t) => {
              const on = active === t.key;
              return (
                <TouchableOpacity
                  key={t.key}
                  style={styles.tab}
                  onPress={() => setActive(t.key)}
                  activeOpacity={0.7}
                >
                  <Text style={[styles.tabIcon, on && styles.tabIconOn]}>{t.icon}</Text>
                  <Text style={[styles.tabLabel, on && styles.tabLabelOn]}>{t.label}</Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </SafeAreaView>
      </View>
    </SafeAreaProvider>
  );
}

function Panel({ tab, active }: { tab: Tab; active: boolean }) {
  const ref = useRef<any>(null);
  const [loading, setLoading] = useState(true);
  return (
    <SafeAreaView
      edges={['top']}
      style={[StyleSheet.absoluteFill, { opacity: active ? 1 : 0, backgroundColor: BG }]}
      pointerEvents={active ? 'auto' : 'none'}
    >
      <WebView
        ref={ref}
        source={{ uri: tab.url! }}
        style={{ flex: 1, backgroundColor: BG }}
        onLoadEnd={() => setLoading(false)}
        allowsBackForwardNavigationGestures
        decelerationRate="normal"
        originWhitelist={['*']}
        setSupportMultipleWindows={false}
        sharedCookiesEnabled
        thirdPartyCookiesEnabled
        startInLoadingState
      />
      {loading && (
        <View style={styles.loader} pointerEvents="none">
          <ActivityIndicator color="#ff5c8a" />
        </View>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: BG },
  body: { flex: 1, backgroundColor: BG },
  loader: {
    ...StyleSheet.absoluteFill,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: BG,
  } as any,
  tabWrap: { backgroundColor: '#101019' },
  tabbar: {
    flexDirection: 'row',
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: '#262636',
    backgroundColor: '#101019',
    paddingTop: 7,
  },
  tab: { flex: 1, alignItems: 'center', paddingVertical: 2 },
  tabIcon: { fontSize: 19, color: '#6b6980', lineHeight: 22 },
  tabIconOn: { color: '#ff5c8a' },
  tabLabel: { fontSize: 11, fontWeight: '600', color: '#6b6980', marginTop: 1 },
  tabLabelOn: { color: '#ff5c8a' },
});
