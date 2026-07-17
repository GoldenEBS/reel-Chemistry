import React from "react";
import { Image, StyleSheet, TouchableOpacity, ViewStyle } from "react-native";

/**
 * Reel AI floating action button.
 *
 * Uses the official Reel Chemistry emblem (red heart with film reel) as the
 * button face. The emblem sits inside a soft cream chip so the red pops on
 * the app's dark theme — visually consistent with the marketing hero art.
 *
 * Positioning is absolute bottom-right by default; pass `style` to override.
 */

type Props = {
  onPress: () => void;
  size?: number;
  bottom?: number;
  right?: number;
  style?: ViewStyle;
  testID?: string;
};

export default function ReelAiFab({
  onPress,
  size = 60,
  bottom = 24,
  right = 20,
  style,
  testID,
}: Props) {
  return (
    <TouchableOpacity
      testID={testID || "reel-ai-fab"}
      onPress={onPress}
      activeOpacity={0.8}
      accessibilityLabel="Open Reel AI"
      accessibilityRole="button"
      style={[
        styles.container,
        { width: size, height: size, borderRadius: size / 2, bottom, right },
        style,
      ]}
    >
      <Image
        source={require("../../assets/reel-chemistry-emblem-256.png")}
        // Fill ~78% of the button so there's a cream ring around the emblem.
        // resizeMode="contain" preserves the emblem's aspect ratio (~1.15:1)
        style={{ width: size * 0.78, height: size * 0.78 }}
        resizeMode="contain"
      />
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: {
    position: "absolute",
    alignItems: "center",
    justifyContent: "center",
    // Cream chip so the red emblem pops on the dark app background —
    // matches the visual language of the hero landing artwork.
    backgroundColor: "#F5EFE1",
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.35,
    shadowRadius: 10,
    elevation: 8,
    borderWidth: 1.5,
    // Subtle red ring pulls the eye toward the CTA and reinforces the brand
    borderColor: "rgba(220, 38, 38, 0.35)",
    zIndex: 999,
  },
});
