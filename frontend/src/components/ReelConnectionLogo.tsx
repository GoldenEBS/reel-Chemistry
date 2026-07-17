import React from "react";
import { StyleSheet, Text, View, ViewStyle } from "react-native";
import { colors } from "../theme";

/**
 * Reel Connection wordmark logo.
 *
 * Design language:
 *   R · C           ← italic monogram, cream on charcoal, in a rounded square
 *   R E E L         ← primary letterspaced wordmark
 *   ─ C O N N E C T I O N ─  ← secondary line with a hair rule on either side
 *
 * Reads as a corporate lockup — no clipart, no drop shadows, no gradients.
 * Colors pulled from the app theme so light-mode auto-inverts later.
 *
 * Variants:
 *   - "full"  (default) — monogram + wordmark + connection line
 *   - "mark"  — just the monogram square (used inside the app: nav header, splash mid-animation)
 *   - "wordmark" — text-only lockup (used in email/footer/legal)
 */
type Props = {
  size?: number;
  variant?: "full" | "mark" | "wordmark";
  tint?: string;  // override for light-mode
  style?: ViewStyle;
};

export default function ReelConnectionLogo({ size = 96, variant = "full", tint, style }: Props) {
  const primary = tint || colors.textPrimary;
  const accent = colors.accent;

  const monogramSize = variant === "mark" ? size : size * 0.5;
  const wordmarkSize = size * 0.24;

  const monogram = (
    <View
      style={[
        styles.monogram,
        {
          width: monogramSize,
          height: monogramSize,
          borderRadius: monogramSize * 0.22,
          borderColor: accent,
        },
      ]}
    >
      <Text
        style={{
          color: primary,
          fontSize: monogramSize * 0.42,
          fontWeight: "900",
          letterSpacing: monogramSize * 0.02,
          fontStyle: "italic",
        }}
      >
        R
        <Text style={{ color: accent }}>·</Text>
        C
      </Text>
    </View>
  );

  if (variant === "mark") {
    return <View style={style}>{monogram}</View>;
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
        <View style={{ width: wordmarkSize * 0.9, height: 1, backgroundColor: accent, opacity: 0.6 }} />
        <Text
          style={{
            color: primary,
            fontSize: wordmarkSize * 0.55,
            fontWeight: "600",
            letterSpacing: wordmarkSize * 0.32,
          }}
        >
          CONNECTION
        </Text>
        <View style={{ width: wordmarkSize * 0.9, height: 1, backgroundColor: accent, opacity: 0.6 }} />
      </View>
    </View>
  );

  if (variant === "wordmark") {
    return <View style={style}>{wordmark}</View>;
  }

  return (
    <View style={[{ alignItems: "center", gap: size * 0.14 }, style]}>
      {monogram}
      {wordmark}
    </View>
  );
}

const styles = StyleSheet.create({
  monogram: {
    borderWidth: 2,
    backgroundColor: colors.background,
    alignItems: "center",
    justifyContent: "center",
  },
});
