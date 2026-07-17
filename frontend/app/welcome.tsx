import React, { useEffect, useRef, useState } from "react";
import {
  Animated,
  Image,
  ImageSourcePropType,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import Button from "../src/components/Button";
import { api } from "../src/api";
import { colors, spacing, typography } from "../src/theme";

// Branded hero images (already contain the "Reel Chemistry" logo + tagline).
// We alternate them deterministically on each app open so returning users
// see fresh energy every launch. Index persists in AsyncStorage.
const HERO_IMAGES: ImageSourcePropType[] = [
  require("../assets/landing/landing-1.jpg"),
  require("../assets/landing/landing-2.jpg"),
];
const HERO_STORAGE_KEY = "welcome:heroIndex";

export default function Welcome() {
  const router = useRouter();
  const heroOpacity = useRef(new Animated.Value(0)).current;
  const contentOpacity = useRef(new Animated.Value(0)).current;

  // Start with a sensible default so we never render a black hero while
  // AsyncStorage resolves; then swap once we know the true next index.
  const [heroIdx, setHeroIdx] = useState<number>(0);

  // Waitlist gating: until 100 users sign up, "Create an account" is routed
  // to the waitlist screen instead of registration. Default to `true` so
  // brand new visitors always land on the waitlist even if the status call
  // hasn't returned yet — safer than accidentally letting them slip past.
  const [waitlistOpen, setWaitlistOpen] = useState<boolean>(true);

  // Fetch waitlist status once on mount. If the API is unreachable we keep
  // the safe default (waitlist open).
  useEffect(() => {
    let cancelled = false;
    api
      .get<{ is_full: boolean; total: number; cap: number }>("/waitlist/status")
      .then((res) => {
        if (!cancelled) setWaitlistOpen(!res.data.is_full);
      })
      .catch(() => {
        // Silent — keep default (waitlist open)
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const raw = await AsyncStorage.getItem(HERO_STORAGE_KEY);
        const prev = raw == null ? -1 : Number(raw);
        const next = ((Number.isFinite(prev) ? prev : -1) + 1) % HERO_IMAGES.length;
        if (!cancelled) setHeroIdx(next);
        await AsyncStorage.setItem(HERO_STORAGE_KEY, String(next));
      } catch {
        // If storage fails, fall back to a random pick so we still alternate visually.
        if (!cancelled) setHeroIdx(Math.floor(Math.random() * HERO_IMAGES.length));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // Fade the hero in first, then the CTA row. Feels premium and lets the
  // artwork breathe for a beat before we push the user toward an action.
  useEffect(() => {
    Animated.sequence([
      Animated.timing(heroOpacity, {
        toValue: 1,
        duration: 550,
        useNativeDriver: true,
      }),
      Animated.timing(contentOpacity, {
        toValue: 1,
        duration: 500,
        delay: 150,
        useNativeDriver: true,
      }),
    ]).start();
  }, [heroOpacity, contentOpacity]);

  return (
    <View style={styles.container}>
      <SafeAreaView style={styles.safe} edges={["top", "bottom"]}>
        <ScrollView
          contentContainerStyle={styles.scroll}
          showsVerticalScrollIndicator={false}
          bounces={false}
        >
          {/* Hero image - already branded with "Reel Chemistry" + tagline */}
          <Animated.View style={[styles.heroWrap, { opacity: heroOpacity }]}>
            <Image
              source={HERO_IMAGES[heroIdx]}
              style={styles.hero}
              resizeMode="cover"
              accessibilityLabel="Reel Chemistry — Dating for Media & Entertainment Pros"
            />
          </Animated.View>

          {/* CTA panel — no duplicate tagline; the hero image already carries
              the value prop ("Dating for Media & Entertainment Pros"). */}
          <Animated.View style={[styles.ctaPanel, { opacity: contentOpacity }]}>
            <Text style={styles.availability}>
              Live in PA · TX · GA · CA · NY · IL. More cities coming soon.
            </Text>

            <View style={styles.buttons}>
              <Button
                testID="welcome-get-started-btn"
                label={waitlistOpen ? "Join the waitlist" : "Create an account"}
                onPress={() =>
                  router.push(waitlistOpen ? "/waitlist" : "/register")
                }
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
                <Text style={styles.footerLink}>Terms & Privacy</Text>.
              </Text>
            </View>
          </Animated.View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  safe: { flex: 1 },
  scroll: {
    flexGrow: 1,
    paddingBottom: spacing.xl,
  },
  heroWrap: {
    width: "100%",
    // Match landing-2's aspect (1024:900 ≈ 1.14:1) — the taller of the two
    // source images. This guarantees landing-2's "Media & Entertainment Pros"
    // tagline never gets cropped. landing-1 (1.33:1) picks up only a tiny
    // side-crop of the empty city skyline, and its tagline stays intact too.
    aspectRatio: 1024 / 900,
    position: "relative",
  },
  hero: {
    width: "100%",
    height: "100%",
  },
  ctaPanel: {
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.lg,
    gap: spacing.sm,
    maxWidth: 560,
    width: "100%",
    alignSelf: "center",
  },
  availability: {
    ...typography.caption,
    color: colors.textDim,
    textAlign: "center",
  },
  buttons: {
    marginTop: spacing.md,
    gap: spacing.sm,
  },
  footer: {
    ...typography.caption,
    textAlign: "center",
    marginTop: spacing.md,
    color: colors.textDim,
  },
  footerLink: {
    color: colors.accent,
    textDecorationLine: "underline",
  },
});
