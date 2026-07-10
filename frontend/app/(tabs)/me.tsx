import React, { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter, useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, Profile } from "../../src/api";
import Button from "../../src/components/Button";
import IntentBadge from "../../src/components/IntentBadge";
import { CONNECTION_INTENTS, intentMeta } from "../../src/intents";
import { useAuth } from "../../src/auth";
import { colors, radius, spacing, typography } from "../../src/theme";

export default function Me() {
  const router = useRouter();
  const { user, logout } = useAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);

  useFocusEffect(
    useCallback(() => {
      (async () => {
        setLoading(true);
        try {
          const { data } = await api.get("/profile/me");
          setProfile(data);
        } catch (e) {
          console.error("Profile load failed", e);
        } finally {
          setLoading(false);
        }
      })();
    }, [])
  );

  const photo = profile?.photos?.[0]?.data || profile?.photos?.[0]?.url;

  const changeIntent = (id: string) => {
    if (!profile || profile.connection_intent === id) return;
    const label = intentMeta(id)?.label || id;
    const doChange = async () => {
      try {
        const { data } = await api.patch("/profile/intent", { connection_intent: id, confirmed: true });
        setProfile(data);
      } catch (e: any) {
        Alert.alert("Couldn't update", e?.response?.data?.detail || "Try again.");
      }
    };
    const msg = `Changing to ${label} will update who sees your profile and who can message you. Continue?`;
    if (Platform.OS === "web") {
      if (window.confirm(msg)) doChange();
    } else {
      Alert.alert("Change connection intent?", msg, [
        { text: "Cancel", style: "cancel" },
        { text: "Continue", onPress: doChange },
      ]);
    }
  };

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <ScrollView contentContainerStyle={{ paddingBottom: 140 }} showsVerticalScrollIndicator={false}>
        <View style={styles.header}>
          <Text style={[typography.label, { color: colors.accent }]}>YOU</Text>
          <Text style={typography.h2}>Profile</Text>
        </View>

        {loading ? (
          <ActivityIndicator color={colors.accent} style={{ marginTop: 60 }} />
        ) : profile ? (
          <>
            <View style={styles.heroCard}>
              {photo ? (
                <Image source={{ uri: photo }} style={styles.heroImg} />
              ) : (
                <View style={[styles.heroImg, { backgroundColor: colors.surface, alignItems: "center", justifyContent: "center" }]}>
                  <Ionicons name="person" size={60} color={colors.textDim} />
                </View>
              )}
              <View style={styles.heroOverlay}>
          <IntentBadge intent={profile.connection_intent} size="md" />
          <Text style={styles.heroName}>
            {profile.name}
            {profile.age ? <Text style={{ fontWeight: "400" }}>, {profile.age}</Text> : null}
          </Text>
          {profile.genre ? (
            <Text style={{ fontFamily: "Georgia", fontStyle: "italic", color: colors.textSecondary, fontSize: 15, marginTop: 2 }}>
              ({profile.genre})
            </Text>
          ) : null}
                {profile.location ? (
                  <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                    <Ionicons name="location-outline" size={14} color={colors.textSecondary} />
                    <Text style={{ color: colors.textSecondary, fontSize: 14 }}>{profile.location}</Text>
                  </View>
                ) : null}
              </View>
            </View>

            <View style={styles.section}>
              <Text style={typography.label}>Email</Text>
              <Text style={[typography.body, { color: colors.textPrimary, marginTop: 4 }]}>{user?.email}</Text>
            </View>

            {profile.roles?.length ? (
              <View style={styles.section}>
                <Text style={typography.label}>Creative roles</Text>
                <View style={styles.chipRow}>
                  {profile.roles.map((r) => (
                    <View key={r} style={styles.rolePill}>
                      <Text style={styles.rolePillText}>{r}</Text>
                    </View>
                  ))}
                </View>
              </View>
            ) : null}

            {profile.industries?.length ? (
              <View style={styles.section}>
                <Text style={typography.label}>Industries</Text>
                <View style={styles.chipRow}>
                  {profile.industries.map((r) => (
                    <View key={r} style={styles.rolePill}>
                      <Text style={styles.rolePillText}>{r}</Text>
                    </View>
                  ))}
                </View>
              </View>
            ) : null}

            {profile.bio ? (
              <View style={styles.section}>
                <Text style={typography.label}>Bio</Text>
                <Text style={[typography.body, { color: colors.textPrimary, marginTop: 6 }]}>{profile.bio}</Text>
              </View>
            ) : null}

            <View style={styles.section}>
              <Text style={typography.label}>Connection intent</Text>
              <Text style={[typography.caption, { color: colors.textMuted, marginTop: 4 }]}>
                What you're here for. Changing it updates who sees your profile.
              </Text>
              <View style={{ gap: spacing.sm, marginTop: spacing.sm }}>
                {CONNECTION_INTENTS.map((ci) => {
                  const selected = profile.connection_intent === ci.id;
                  return (
                    <TouchableOpacity
                      key={ci.id}
                      testID={`me-intent-${ci.id}`}
                      onPress={() => changeIntent(ci.id)}
                      activeOpacity={0.85}
                      style={[
                        styles.intentRow,
                        { borderColor: selected ? ci.color : colors.border },
                        selected && { backgroundColor: `${ci.color}1A` },
                      ]}
                    >
                      <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: ci.color }} />
                      <Text style={[styles.intentRowText, selected && { color: ci.color, fontWeight: "700" }]}>
                        {ci.label}
                      </Text>
                      {selected ? <Ionicons name="checkmark-circle" size={20} color={ci.color} /> : null}
                    </TouchableOpacity>
                  );
                })}
              </View>
            </View>

            <View style={styles.actions}>
              <Button
                testID="me-edit-btn"
                label="Edit profile"
                onPress={() => router.push("/onboarding")}
                fullWidth
              />
              <View style={{ height: spacing.sm }} />
              <Button
                testID="me-logout-btn"
                label="Sign out"
                variant="secondary"
                onPress={async () => {
                  await logout();
                  router.replace("/welcome");
                }}
                fullWidth
              />
            </View>
          </>
        ) : (
          <Text style={{ color: colors.textMuted, padding: spacing.lg }}>Unable to load profile.</Text>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  header: {
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.sm,
    paddingBottom: spacing.lg,
  },
  heroCard: {
    marginHorizontal: spacing.lg,
    borderRadius: radius.xl,
    overflow: "hidden",
    height: 360,
    borderWidth: 1,
    borderColor: colors.border,
  },
  heroImg: { width: "100%", height: "100%" },
  heroOverlay: {
    position: "absolute",
    bottom: 0,
    left: 0,
    right: 0,
    padding: spacing.lg,
    backgroundColor: "rgba(10,10,11,0.75)",
  },
  heroName: { ...typography.h1, fontSize: 30 },
  section: {
    marginTop: spacing.xl,
    paddingHorizontal: spacing.lg,
  },
  chipRow: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: spacing.sm },
  rolePill: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.accentBorder,
    backgroundColor: colors.accentSoft,
  },
  rolePillText: { color: colors.accent, fontSize: 13, fontWeight: "500" },
  intentRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    borderRadius: radius.md,
    borderWidth: 1.5,
    backgroundColor: colors.surface,
  },
  intentRowText: { flex: 1, color: colors.textPrimary, fontSize: 15, fontWeight: "500" },
  actions: { padding: spacing.lg, marginTop: spacing.xl },
});
