import React from "react";
import { Image, StyleSheet, Text, View, ViewStyle } from "react-native";
import { colors } from "../theme";

/**
 * Reel Chemistry wordmark logo (text + emblem variants).
 *
 * The heart-and-reel emblem is the master brand mark, rendered from a PNG
 * asset so it stays visually consistent with the hero landing artwork.
 *
 * Variants:
 *   - "full"      (default) — emblem + REEL / CHEMISTRY wordmark stacked
 *   - "mark"      — just the emblem (no text) for headers, nav bars, etc.
 *   - "wordmark"  — text-only lockup for email/footer/legal contexts
 */
type Props = {
  size?: number;
  variant?: "full" | "mark" | "wordmark";
  tint?: string; // wordmark text color override for light-mode
  style?: ViewStyle;
};

// Emblem's native aspect ratio (from the source PNG: 503 x 437)
const EMBLEM_ASPECT = 503 / 437;

export default function ReelChemistryLogo({
  size = 96,
  variant = "full",
  tint,
  style,
}: Props) {
  const primary = tint || colors.textPrimary;
  const accent = colors.accent;

  // For the emblem, treat `size` as the HEIGHT so the widths match visually
  // whether it's used in a horizontal nav row or stacked above a wordmark.
  const emblemHeight = variant === "mark" ? size : size * 0.55;
  const emblemWidth = emblemHeight * EMBLEM_ASPECT;
  const wordmarkSize = size * 0.22;

  const emblem = (
    <Image
      source={require("../../assets/reel-chemistry-emblem-256.png")}
      style={{ width: emblemWidth, height: emblemHeight }}
      resizeMode="contain"
      accessibilityLabel="Reel Chemistry"
    />
  );

  if (variant === "mark") {
    return <View style={style}>{emblem}</View>;
  }

  const wordmark = (
    <View style={{ alignItems: "center", gap: wordmarkSize * 0.22 }}>
      <Text
        style={{
          color: primary,
          fontSize: wordmarkSize,
          fontWeight: "900",
          letterSpacing: wordmarkSize * 0.4,
        }}
      >
        REEL
      </Text>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
        <View
          style={{
            width: wordmarkSize * 0.9,
            height: 1,
            backgroundColor: accent,
            opacity: 0.6,
          }}
        />
        <Text
          style={{
            color: primary,
            fontSize: wordmarkSize * 0.55,
            fontWeight: "600",
            letterSpacing: wordmarkSize * 0.32,
          }}
        >
          CHEMISTRY
        </Text>
        <View
          style={{
            width: wordmarkSize * 0.9,
            height: 1,
            backgroundColor: accent,
            opacity: 0.6,
          }}
        />
      </View>
    </View>
  );

  if (variant === "wordmark") {
    return <View style={style}>{wordmark}</View>;
  }

  return (
    <View style={[styles.stack, { gap: size * 0.12 }, style]}>
      {emblem}
      {wordmark}
    </View>
  );
}

const styles = StyleSheet.create({
  stack: {
    alignItems: "center",
  },
});
