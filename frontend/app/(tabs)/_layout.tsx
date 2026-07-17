import React from "react";
import { Tabs, useRouter } from "expo-router";
import { BottomTabBarProps } from "@react-navigation/bottom-tabs";
import { Ionicons } from "@expo/vector-icons";
import {
  Image,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { BlurView } from "expo-blur";
import { colors } from "../../src/theme";

// Tab bar icons — 22pt Ionicons keeps them balanced with the labels.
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

/**
 * Custom tab bar with a persistent red "REEL AI" strip immediately above the
 * standard tab items. Rendered by hand (rather than composing
 * @react-navigation's BottomTabBar) so we don't need a NavigationContainer
 * theme context and so the strip stays in sync with safe-area layout.
 */
function TabBarWithReelAi({ state, descriptors, navigation }: BottomTabBarProps) {
  const router = useRouter();
  return (
    <View style={styles.tabBarStack} pointerEvents="box-none">
      {/* Red Reel AI strip */}
      <Pressable
        testID="reel-ai-bar"
        onPress={() => router.push("/reel-ai")}
        accessibilityRole="button"
        accessibilityLabel="Open Reel AI"
        style={({ pressed }) => [
          styles.reelAiBar,
          pressed && { opacity: 0.85 },
        ]}
      >
        <Image
          source={require("../../assets/reel-chemistry-emblem-256.png")}
          style={styles.reelAiEmblem}
          resizeMode="contain"
        />
        <Text style={styles.reelAiText}>REEL AI</Text>
      </Pressable>

      {/* Standard tab items */}
      <View style={styles.tabRow}>
        {TabBg()}
        {state.routes.map((route, index) => {
          const isFocused = state.index === index;
          const { options } = descriptors[route.key];
          const label = (options.title ?? route.name) as string;
          const IconEl = options.tabBarIcon
            ? options.tabBarIcon({
                focused: isFocused,
                color: isFocused ? colors.accent : colors.textMuted,
                size: 22,
              })
            : null;
          const onPress = () => {
            const event = navigation.emit({
              type: "tabPress",
              target: route.key,
              canPreventDefault: true,
            });
            if (!isFocused && !event.defaultPrevented) {
              navigation.navigate(route.name as never);
            }
          };
          return (
            <Pressable
              key={route.key}
              onPress={onPress}
              android_ripple={{ color: "rgba(255,255,255,0.05)" }}
              accessibilityRole="button"
              accessibilityLabel={label}
              accessibilityState={isFocused ? { selected: true } : {}}
              style={styles.tabItem}
            >
              {IconEl}
              <Text
                style={[
                  styles.tabLabel,
                  { color: isFocused ? colors.accent : colors.textMuted },
                ]}
                numberOfLines={1}
              >
                {label}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

export default function TabsLayout() {
  return (
    <Tabs
      tabBar={(props) => <TabBarWithReelAi {...props} />}
      screenOptions={{ headerShown: false }}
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
    </Tabs>
  );
}

const REEL_AI_BAR_HEIGHT = 40;
const TAB_ROW_HEIGHT = 72;

const styles = StyleSheet.create({
  tabBarStack: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
  },
  reelAiBar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    height: REEL_AI_BAR_HEIGHT,
    backgroundColor: "#C1272D",
    borderTopWidth: 1,
    borderTopColor: "rgba(255,255,255,0.06)",
  },
  reelAiEmblem: {
    width: 22,
    height: 22,
    backgroundColor: "#F5EFE1",
    borderRadius: 11,
    padding: 2,
  },
  reelAiText: {
    color: "#F5EFE1",
    fontSize: 12,
    fontWeight: "700",
    letterSpacing: 2.4,
  },
  tabRow: {
    flexDirection: "row",
    height: TAB_ROW_HEIGHT,
    borderTopWidth: 1,
    borderTopColor: "rgba(255,255,255,0.08)",
    paddingTop: 8,
    paddingBottom: Platform.OS === "ios" ? 22 : 12,
    // Fallback bg for platforms without BlurView; TabBg covers it visually
    backgroundColor: "rgba(10,10,11,0.95)",
  },
  tabItem: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
  },
  tabLabel: {
    fontSize: 10,
    fontWeight: "600",
    letterSpacing: 1.1,
    textTransform: "uppercase",
  },
});
