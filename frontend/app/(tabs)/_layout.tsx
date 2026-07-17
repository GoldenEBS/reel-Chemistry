import React from "react";
import { Tabs, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { Image, Platform, StyleSheet, View } from "react-native";
import { BlurView } from "expo-blur";
import { colors } from "../../src/theme";

// Tab bar icons — 22pt Ionicons keeps them balanced with the emblem tile.
const TabIconAgency = ({ color }: { color: string }) => (
  <Ionicons name="sparkles-outline" size={22} color={color} />
);
const TabIconCallSheet = ({ color }: { color: string }) => (
  <Ionicons name="bookmark-outline" size={22} color={color} />
);
const TabIconMatches = ({ color }: { color: string }) => (
  <Ionicons name="chatbubbles-outline" size={22} color={color} />
);
const TabIconProfile = ({ color }: { color: string }) => (
  <Ionicons name="person-outline" size={22} color={color} />
);
// The Reel AI icon is the branded heart-and-reel emblem (always red — no
// tint override) so it visually reads as the app's mascot rather than a
// generic nav item.
const TabIconReelAi = () => (
  <Image
    source={require("../../assets/reel-chemistry-emblem-256.png")}
    style={{ width: 26, height: 26 }}
    resizeMode="contain"
  />
);

const TabBg = () =>
  Platform.OS === "ios" ? (
    <BlurView tint="dark" intensity={70} style={StyleSheet.absoluteFill} />
  ) : (
    <View
      style={[
        StyleSheet.absoluteFill,
        { backgroundColor: "rgba(10,10,11,0.95)" },
      ]}
    />
  );

export default function TabsLayout() {
  const router = useRouter();

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.accent,
        tabBarInactiveTintColor: colors.textMuted,
        tabBarStyle: styles.tabBar,
        tabBarBackground: TabBg,
        tabBarLabelStyle: {
          fontSize: 10,
          fontWeight: "600",
          letterSpacing: 1.1,
          textTransform: "uppercase",
        },
      }}
    >
      <Tabs.Screen name="discover" options={{ title: "Agency", tabBarIcon: TabIconAgency }} />
      <Tabs.Screen
        name="callsheet"
        options={{ title: "Call Sheet", tabBarIcon: TabIconCallSheet }}
      />
      <Tabs.Screen
        name="matches"
        options={{ title: "Rehearsal", tabBarIcon: TabIconMatches }}
      />
      <Tabs.Screen name="me" options={{ title: "Profile", tabBarIcon: TabIconProfile }} />
      {/* Reel AI sits to the right of Profile. The screen itself is
          `/reel-ai` (outside the tab group so it can present modally);
          we intercept the tab press to push there instead of navigating
          to the placeholder redirect. */}
      <Tabs.Screen
        name="reel-ai-tab"
        options={{
          title: "Reel AI",
          tabBarIcon: TabIconReelAi,
        }}
        listeners={{
          tabPress: (e) => {
            e.preventDefault();
            router.push("/reel-ai");
          },
        }}
      />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  tabBar: {
    position: "absolute",
    height: 72,
    borderTopWidth: 1,
    borderTopColor: "rgba(255,255,255,0.08)",
    backgroundColor: "transparent",
    paddingTop: 8,
    paddingBottom: Platform.OS === "ios" ? 22 : 12,
    elevation: 0,
  },
});
