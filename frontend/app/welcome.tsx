import React, { useEffect, useRef } from "react";
import { Animated, Image, Platform, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import { LinearGradient } from "expo-linear-gradient";
import Button from "../src/components/Button";
import ReelConnectionLogo from "../src/components/ReelConnectionLogo";
import { colors, spacing, typography } from "../src/theme";

export default function Welcome() {
  const router = useRouter();
  const logoOpacity = useRef(new Animated.Value(0)).current;
  const logoTranslate = useRef(new Animated.Value(20)).current;
  const contentOpacity = useRef(new Animated.Value(0)).current;

  // Corporate logo-reveal on first render — quick fade-and-rise (~1.4s total),
  // followed by the marketing copy + CTA fading in. Reduces jankiness of
  // showing raw text before the logo settles.
  useEffect(() => {
    Animated.sequence([
      Animated.parallel([
        Animated.timing(logoOpacity, { toValue: 1, duration: 600, useNativeDriver: true }),
        Animated.timing(logoTranslate, { toValue: 0, duration: 600, useNativeDriver: true }),
      ]),
      Animated.timing(contentOpacity, { toValue: 1, duration: 500, delay: 250, useNativeDriver: true }),
    ]).start();
  }, [logoOpacity, logoTranslate, contentOpacity]);

  return (
    <View style={styles.container}>
      <Image
        source={{
          uri: "https://images.unsplash.com/photo-1766153550988-121007d31002?crop=entropy&cs=srgb&fm=jpg&w=1600&q=85",
        }}
        style={styles.bg}
      />
      <LinearGradient
        colors={["rgba(10,10,11,0.75)", "rgba(10,10,11,0.92)", "rgba(10,10,11,1)"]}
        style={StyleSheet.absoluteFill}
      />

      <SafeAreaView style={styles.content} edges={["top", "bottom"]}>
        <Animated.View
          style={{
            opacity: logoOpacity,
            transform: [{ translateY: logoTranslate }],
            alignItems: "center",
            paddingTop: Platform.OS === "web" ? spacing.lg : 0,
          }}
        >
          <ReelConnectionLogo size={112} />
        </Animated.View>

        <Animated.View style={[styles.middle, { opacity: contentOpacity }]}>
          <Text style={styles.title}>Where creatives find{"\n"}their people.</Text>
          <Text style={styles.subtitle}>
            {`A community space for filmmakers, editors, photographers, and the crews behind the lens.\n\nLive in PA, TX, GA, CA, NY, and IL. More cities coming soon.`}
          </Text>
        </Animated.View>

        <Animated.View style={[styles.bottom, { opacity: contentOpacity }]}>
          <Button
            testID="welcome-get-started-btn"
            label="Create an account"
            onPress={() => router.push("/register")}
            fullWidth
          />
          <View style={{ height: 12 }} />
          <Button
            testID="welcome-signin-btn"
            label="I already have an account"
            variant="secondary"
            onPress={() => router.push("/login")}
            fullWidth
          />
          <Text
            style={styles.footer}
            onPress={() => router.push("/terms")}
            testID="welcome-terms-link"
          >
            By continuing you agree to our{" "}
            <Text style={{ color: colors.accent, textDecorationLine: "underline" }}>
              Terms & Privacy
            </Text>
            .
          </Text>
        </Animated.View>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  bg: {
    ...StyleSheet.absoluteFillObject,
    width: "100%",
    height: "100%",
    opacity: 0.35,
  },
  content: {
    flex: 1,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.xl,
    justifyContent: "space-between",
  },
  middle: { gap: spacing.md, maxWidth: 560 },
  title: {
    ...typography.display,
    fontSize: 40,
    lineHeight: 46,
  },
  subtitle: {
    ...typography.body,
    fontSize: 16,
    lineHeight: 24,
    color: colors.textSecondary,
    maxWidth: 480,
  },
  bottom: { gap: spacing.sm, maxWidth: 520, width: "100%", alignSelf: "center" },
  footer: {
    ...typography.caption,
    textAlign: "center",
    marginTop: spacing.md,
    color: colors.textDim,
  },
});
