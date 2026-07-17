import React from "react";
import { StyleSheet, Text, TouchableOpacity, View, ViewStyle } from "react-native";
import { colors } from "../theme";

/**
 * Reel AI floating action button — a small movie clapboard/slate with the "RC"
 * monogram in the body. Rendered with pure View primitives (no SVG dep).
 *
 * The clapboard is composed of:
 *   - a `clapperTop` row of diagonal stripes (the hinged arm that "claps")
 *   - a `slateBody` rectangle with the RC monogram centered
 * Both sit inside a circular pressable that anchors bottom-right on the parent
 * screen (positioning is up to the caller — pass `style` to override).
 */

type Props = {
  onPress: () => void;
  size?: number;
  bottom?: number;
  right?: number;
  style?: ViewStyle;
  testID?: string;
};

export default function ReelAiFab({ onPress, size = 60, bottom = 24, right = 20, style, testID }: Props) {
  const s = size;
  // Inside the circular button, the slate itself is ~72% of the button size
  const slateW = Math.round(s * 0.66);
  const slateH = Math.round(s * 0.5);
  const clapperH = Math.round(slateH * 0.32);
  const bodyH = slateH - clapperH;
  // 5 diagonal stripes across the clapper
  const stripeCount = 5;
  const stripeW = slateW / stripeCount;

  return (
    <TouchableOpacity
      testID={testID || "reel-ai-fab"}
      onPress={onPress}
      activeOpacity={0.75}
      accessibilityLabel="Open Reel AI"
      accessibilityRole="button"
      style={[
        styles.container,
        { width: s, height: s, borderRadius: s / 2, bottom, right },
        style,
      ]}
    >
      {/* Slate */}
      <View style={{ width: slateW, height: slateH, transform: [{ rotate: "-6deg" }] }}>
        {/* Clapper top */}
        <View style={[styles.clapperTop, { height: clapperH }]}>
          {Array.from({ length: stripeCount }).map((_, i) => (
            <View
              key={i}
              style={{
                width: stripeW,
                height: "100%",
                backgroundColor: i % 2 === 0 ? "#F5EFE1" : "#171719",
                // Skew the seam so each stripe reads like a diagonal
                transform: [{ skewX: "-20deg" }],
              }}
            />
          ))}
        </View>
        {/* Body with RC monogram */}
        <View style={[styles.slateBody, { height: bodyH }]}>
          <Text style={styles.monogram}>RC</Text>
        </View>
      </View>
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  container: {
    position: "absolute",
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.accent,
    // Rich accent-orange with a subtle inner ring so it reads as a "camera"
    // button, not a chat bubble
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.35,
    shadowRadius: 10,
    elevation: 8,
    borderWidth: 2,
    borderColor: "rgba(255,255,255,0.14)",
    zIndex: 999,
  },
  clapperTop: {
    flexDirection: "row",
    overflow: "hidden",
    backgroundColor: "#0f0f10",
    borderTopLeftRadius: 3,
    borderTopRightRadius: 3,
  },
  slateBody: {
    backgroundColor: "#171719",
    alignItems: "center",
    justifyContent: "center",
    borderBottomLeftRadius: 3,
    borderBottomRightRadius: 3,
    borderTopWidth: 1,
    borderTopColor: "rgba(245,239,225,0.35)",
  },
  monogram: {
    color: "#F5EFE1",
    fontSize: 14,
    fontWeight: "900",
    letterSpacing: 1.2,
    fontStyle: "italic",
  },
});
