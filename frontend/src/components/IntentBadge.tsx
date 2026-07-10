import React from "react";
import { StyleSheet, Text, View } from "react-native";
import { intentMeta } from "../intents";

export default function IntentBadge({
  intent,
  size = "sm",
}: {
  intent?: string | null;
  size?: "sm" | "md";
}) {
  const meta = intentMeta(intent);
  if (!meta) return null;
  return (
    <View
      testID={`intent-badge-${meta.id}`}
      style={[
        styles.badge,
        { backgroundColor: `${meta.color}26`, borderColor: meta.color },
        size === "md" && styles.md,
      ]}
    >
      <View style={[styles.dot, { backgroundColor: meta.color }]} />
      <Text style={[styles.text, { color: meta.color }, size === "md" && { fontSize: 13 }]}>
        {meta.label}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
    borderWidth: 1,
    alignSelf: "flex-start",
  },
  md: {
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  dot: { width: 6, height: 6, borderRadius: 3 },
  text: { fontSize: 11, fontWeight: "700", letterSpacing: 0.3 },
});
