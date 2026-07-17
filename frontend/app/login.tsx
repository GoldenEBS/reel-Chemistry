import React, { useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import Button from "../src/components/Button";
import Input from "../src/components/Input";
import { useAuth } from "../src/auth";
import { colors, spacing, typography } from "../src/theme";

export default function Login() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleLogin = async () => {
    setError("");
    if (!email || !password) {
      setError("Please enter email and password");
      return;
    }
    setLoading(true);
    try {
      const user = await login(email.trim().toLowerCase(), password);
      if (!user.onboarding_complete) router.replace("/onboarding");
      else router.replace("/discover");
    } catch (e: any) {
      setError(e?.response?.data?.detail || "Login failed");
    } finally {
      setLoading(false);
    }
  };

  const handleGoogle = () => {
    if (Platform.OS === "web" && typeof window !== "undefined") {
      // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
      const redirectUrl = window.location.origin + "/";
      window.location.href = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
    } else {
      setError("Google sign-in is available on web preview.");
    }
  };

  return (
    <SafeAreaView style={styles.container} edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        <ScrollView
          contentContainerStyle={styles.scroll}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <TouchableOpacity
            testID="login-back-btn"
            onPress={() => router.back()}
            style={styles.backBtn}
          >
            <Ionicons name="chevron-back" size={22} color={colors.textPrimary} />
          </TouchableOpacity>

          <Text style={styles.label}>WELCOME BACK</Text>
          <Text style={styles.title}>Sign in{"\n"}to Reel Chemistry</Text>

          <View style={{ height: spacing.xl }} />

          <View style={{ gap: spacing.md }}>
            <Input
              testID="login-email-input"
              label="Email"
              placeholder="you@studio.com"
              autoCapitalize="none"
              keyboardType="email-address"
              value={email}
              onChangeText={setEmail}
              autoComplete="email"
            />
            <Input
              testID="login-password-input"
              label="Password"
              placeholder="••••••••"
              secureTextEntry
              value={password}
              onChangeText={setPassword}
            />
            {error ? <Text style={styles.error}>{error}</Text> : null}
          </View>

          <View style={{ height: spacing.xl }} />

          <Button
            testID="login-submit-btn"
            label="Sign in"
            onPress={handleLogin}
            loading={loading}
            fullWidth
          />

          <View style={styles.divider}>
            <View style={styles.line} />
            <Text style={styles.dividerText}>or</Text>
            <View style={styles.line} />
          </View>

          <Button
            testID="login-google-btn"
            label="Continue with Google"
            variant="secondary"
            onPress={handleGoogle}
            fullWidth
            icon={<Ionicons name="logo-google" size={18} color={colors.textPrimary} />}
          />

          <TouchableOpacity
            testID="login-to-register-btn"
            onPress={() => router.push("/register")}
            style={styles.swapLink}
          >
            <Text style={styles.swapText}>
              New here? <Text style={{ color: colors.accent }}>Create an account</Text>
            </Text>
          </TouchableOpacity>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  scroll: { padding: spacing.lg, paddingTop: spacing.md, maxWidth: 520, width: "100%", alignSelf: "center" },
  backBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: colors.border,
    marginBottom: spacing.lg,
  },
  label: { ...typography.label, color: colors.accent },
  title: { ...typography.h1, marginTop: spacing.sm },
  error: { color: colors.danger, fontSize: 14 },
  divider: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    marginVertical: spacing.lg,
  },
  line: { flex: 1, height: 1, backgroundColor: colors.border },
  dividerText: { color: colors.textMuted, fontSize: 12, letterSpacing: 1 },
  swapLink: { marginTop: spacing.xl, alignItems: "center" },
  swapText: { color: colors.textMuted, fontSize: 14 },
});
