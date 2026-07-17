import React, { useState } from "react";
import {
  Alert,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import Button from "../src/components/Button";
import ReelChemistryLogo from "../src/components/ReelChemistryLogo";
import { api } from "../src/api";
import { colors, radius, spacing } from "../src/theme";

type WaitlistResponse = {
  position: number;
  total: number;
  cap: number;
  is_full: boolean;
  already_on_list: boolean;
  email: string;
};

/**
 * Waitlist sign-up screen. Shown between the welcome hero and the normal
 * register flow until the first `WAITLIST_CAP` (100) users have signed up
 * on the backend. Successful signup lands the user on the confirmation
 * screen with their position number.
 */
export default function Waitlist() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<WaitlistResponse | null>(null);

  const submit = async () => {
    const clean = email.trim().toLowerCase();
    if (!clean || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(clean)) {
      Alert.alert("Enter a valid email", "We need it to notify you when the app opens.");
      return;
    }
    setSubmitting(true);
    try {
      const { data } = await api.post<WaitlistResponse>("/waitlist/signup", {
        email: clean,
        name: name.trim() || null,
        source: "welcome_screen",
      });
      setResult(data);
    } catch (e: any) {
      const detail = e?.response?.data?.detail || "Try again in a moment.";
      // 409 = email already registered as a full user; route them to sign-in
      if (e?.response?.status === 409) {
        Alert.alert("You already have an account", String(detail), [
          { text: "Cancel", style: "cancel" },
          { text: "Sign in", onPress: () => router.replace("/login") },
        ]);
      } else {
        Alert.alert("Couldn't sign you up", String(detail));
      }
    } finally {
      setSubmitting(false);
    }
  };

  // ---- Confirmation view ------------------------------------------------
  if (result) {
    return (
      <SafeAreaView style={styles.container} edges={["top", "bottom"]}>
        <View style={styles.confirmWrap}>
          <ReelChemistryLogo size={80} variant="mark" />
          <Text style={styles.confirmTitle}>
            {result.already_on_list ? "You're already on the list" : "You're on the list."}
          </Text>
          <View style={styles.positionRing}>
            <Text style={styles.positionLabel}>YOU ARE</Text>
            <Text style={styles.positionNumber}>#{result.position}</Text>
            <Text style={styles.positionOfCap}>of {result.cap}</Text>
          </View>
          <Text style={styles.confirmBody}>
            Thanks for joining Reel Chemistry. We'll email you the moment we go
            live and let you skip the line. Check your inbox — a confirmation
            email is on its way.
          </Text>
          <Text style={styles.helperText}>
            Sent to <Text style={{ color: colors.textPrimary }}>{result.email}</Text>
          </Text>
          <View style={{ height: spacing.xl }} />
          <Button
            testID="waitlist-done-btn"
            label="Back to welcome"
            variant="secondary"
            onPress={() => router.replace("/welcome")}
            fullWidth
          />
        </View>
      </SafeAreaView>
    );
  }

  // ---- Signup form -----------------------------------------------------
  return (
    <SafeAreaView style={styles.container} edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={{ flex: 1 }}
      >
        <ScrollView
          contentContainerStyle={styles.scroll}
          keyboardShouldPersistTaps="handled"
        >
          <View style={styles.header}>
            <ReelChemistryLogo size={72} variant="wordmark" />
          </View>

          <Text style={styles.eyebrow}>EARLY ACCESS</Text>
          <Text style={styles.title}>Get on the list.</Text>
          <Text style={styles.body}>
            Reel Chemistry is opening its doors to the first 100 media &
            entertainment creatives. Drop your email and we'll let you know
            the moment we go live — and tell you what number you are.
          </Text>

          <View style={styles.form}>
            <Text style={styles.fieldLabel}>Email</Text>
            <TextInput
              testID="waitlist-email"
              value={email}
              onChangeText={setEmail}
              placeholder="you@example.com"
              placeholderTextColor={colors.textMuted}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="email-address"
              style={styles.input}
            />
            <Text style={[styles.fieldLabel, { marginTop: spacing.md }]}>
              Name <Text style={styles.optional}>(optional)</Text>
            </Text>
            <TextInput
              testID="waitlist-name"
              value={name}
              onChangeText={setName}
              placeholder="What should we call you?"
              placeholderTextColor={colors.textMuted}
              style={styles.input}
            />

            <View style={{ height: spacing.lg }} />
            <Button
              testID="waitlist-submit"
              label={submitting ? "Adding you…" : "Save my spot"}
              onPress={submit}
              disabled={submitting}
              fullWidth
            />
            <View style={{ height: spacing.sm }} />
            <Button
              testID="waitlist-back"
              label="I already have an account"
              variant="secondary"
              onPress={() => router.replace("/login")}
              fullWidth
            />
          </View>

          <View style={styles.footerCard}>
            <Ionicons name="lock-closed-outline" size={14} color={colors.textMuted} />
            <Text style={styles.footerText}>
              We only use your email to notify you when the app opens.
              We won't share it or spam you.
            </Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  scroll: {
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.xl,
    flexGrow: 1,
  },
  header: {
    alignItems: "center",
    paddingTop: spacing.lg,
    paddingBottom: spacing.xl,
  },
  eyebrow: {
    color: colors.accent,
    fontSize: 11,
    fontWeight: "700",
    letterSpacing: 2.4,
    marginBottom: spacing.xs,
  },
  title: {
    color: colors.textPrimary,
    fontSize: 28,
    fontWeight: "600",
    letterSpacing: -0.4,
    lineHeight: 34,
  },
  body: {
    color: colors.textSecondary,
    fontSize: 14,
    lineHeight: 21,
    marginTop: spacing.sm,
  },
  form: {
    marginTop: spacing.xl,
  },
  fieldLabel: {
    color: colors.textMuted,
    fontSize: 11,
    fontWeight: "700",
    letterSpacing: 1.6,
    textTransform: "uppercase",
    marginBottom: 6,
  },
  optional: {
    color: colors.textDim,
    fontWeight: "500",
    letterSpacing: 0.5,
    textTransform: "none",
  },
  input: {
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingHorizontal: 14,
    paddingVertical: 12,
    color: colors.textPrimary,
    backgroundColor: colors.surface,
    fontSize: 15,
  },
  footerCard: {
    marginTop: spacing.xl,
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
  },
  footerText: {
    flex: 1,
    color: colors.textMuted,
    fontSize: 12,
    lineHeight: 17,
  },

  // ------------------- Confirmation view -------------------
  confirmWrap: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    paddingHorizontal: spacing.lg,
    gap: spacing.md,
  },
  confirmTitle: {
    color: colors.textPrimary,
    fontSize: 26,
    fontWeight: "600",
    letterSpacing: -0.3,
    marginTop: spacing.md,
    textAlign: "center",
  },
  positionRing: {
    marginTop: spacing.lg,
    width: 180,
    height: 180,
    borderRadius: 90,
    borderWidth: 2,
    borderColor: "#C1272D",
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "rgba(193, 39, 45, 0.05)",
  },
  positionLabel: {
    color: colors.textMuted,
    fontSize: 10,
    fontWeight: "700",
    letterSpacing: 2.6,
  },
  positionNumber: {
    color: "#C1272D",
    fontSize: 62,
    fontWeight: "900",
    letterSpacing: -1,
    lineHeight: 68,
    marginTop: 4,
  },
  positionOfCap: {
    color: colors.textSecondary,
    fontSize: 13,
    letterSpacing: 0.5,
    marginTop: 2,
  },
  confirmBody: {
    color: colors.textSecondary,
    fontSize: 14,
    lineHeight: 21,
    textAlign: "center",
    marginTop: spacing.md,
    maxWidth: 340,
  },
  helperText: {
    color: colors.textMuted,
    fontSize: 12,
    marginTop: spacing.xs,
  },
});
