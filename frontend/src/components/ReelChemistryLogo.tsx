import React from "react";
import { StyleSheet, Text, View, ViewStyle } from "react-native";
import { colors } from "../theme";

/**
 * Reel Chemistry wordmark logo.
 *
 * Text-only fallback logo that matches the visual language of the branded
 * hero images (crimson-red highlight, cream lettering) without shipping
 * a raster asset. Used anywhere in the app that needs a small mark:
 *   - login/register headers
 *   - terms of service header
 *   - moderator dashboards, email templates
 *
 * The full branded hero image (with the heart-and-reel emblem + skyline)
 * lives at /assets/landing/ and is used on the welcome screen.
 *
 * Variants:
 *   - "full"      (default) — mark + wordmark stacked
 *   - "mark"      — just the "R·C" monogram square
 *   - "wordmark"  — text-only "REEL CHEMISTRY" lockup (no monogram)
 */
type Props = {
  size?: number;
  variant?: "full" | "mark" | "wordmark";
  tint?: string; // override for light-mode
  style?: ViewStyle;
};

export default function ReelChemistryLogo({
  size = 96,
  variant = "full",
  tint,
  style,
}: Props) {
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
