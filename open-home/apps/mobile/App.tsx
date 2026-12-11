import "react-native-gesture-handler";
import React from "react";
import { View, ActivityIndicator, StyleSheet } from "react-native";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import RootNavigator from "@/navigation/RootNavigator";
import { colors } from "@/theme";
import { startDailyHealthPump } from "@/health/dailyPump";
import { registerHealthBackgroundTask } from "@/health/backgroundTask";

function Gate() {
  const { status } = useAuth();
  if (status === "loading") {
    return (
      <View style={styles.splash}>
        <ActivityIndicator color={colors.accent} size="large" />
      </View>
    );
  }
  return <RootNavigator />;
}

export default function App() {
  /* Health flows independently of the ring. Steps, sleep and logged food are
     true whether or not a ring is on a finger, so this must not live inside
     the BLE loop - there, it would stop the moment the ring disconnected and
     the dashboard would show a stale day with nothing saying why. */
  React.useEffect(() => startDailyHealthPump(), []);
  /* Registered on launch, runs while the app is closed. The foreground
     pump above and this are not redundant: one keeps the dashboard live
     while you are looking at it, the other keeps it from going sixteen
     hours stale while you are not. */
  React.useEffect(() => { void registerHealthBackgroundTask(); }, []);

  return (
    <SafeAreaProvider>
      <StatusBar style="light" />
      <AuthProvider>
        <Gate />
      </AuthProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  splash: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
});
