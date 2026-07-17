import React, { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Linking,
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
import { api, Profile, SubscriptionSummary } from "../../src/api";
import Button from "../../src/components/Button";
import IntentBadge from "../../src/components/IntentBadge";
import { CONNECTION_INTENTS, intentMeta } from "../../src/intents";
import { useAuth } from "../../src/auth";
import { colors, radius, spacing, typography } from "../../src/theme";

const TIER_COLORS: Record<string, string> = {
  FREE: "#8A8C94",
  PLUS: colors.accent,
  PREMIUM: "#B27CE8",
};

const TIER_TAGLINES: Record<string, string> = {
  FREE: "Get on set. See who's here.",
  PLUS: "Full access to the creative room.",
  PREMIUM: "First look, first call, front row.",
};

export default function Me() {
  const router = useRouter();
  const { user, logout } = useAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [sub, setSub] = useState<SubscriptionSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useFocusEffect(
    useCallback(() => {
      (async () => {
        setLoading(true);
        try {
          const [profRes, subRes] = await Promise.all([
            api.get("/profile/me"),
            api.get<SubscriptionSummary>("/subscription/me").catch(() => null),
          ]);
          setProfile(profRes.data);
          if (subRes && (subRes as any).data) setSub((subRes as any).data);
        } catch (e) {
          console.error("Profile load failed", e);
        } finally {
          setLoading(false);
        }
      })();
    }, [])
  );

  const photo = profile?.photos?.[0]?.data || profile?.photos?.[0]?.url;

  // Intent-change lock: server sets intent_locked_until on any change. UI disables
  // the other options while the lock is active and shows how many days remain.
  const lockedUntilStr = profile?.intent_locked_until;
  const lockedUntil = lockedUntilStr ? new Date(lockedUntilStr) : null;
  const isIntentLocked = !!(lockedUntil && lockedUntil.getTime() > Date.now());
  const daysUntilUnlock = isIntentLocked
    ? Math.max(1, Math.ceil((lockedUntil!.getTime() - Date.now()) / (1000 * 60 * 60 * 24)))
    : 0;

  const changeIntent = (id: string) => {
    if (!profile || profile.connection_intent === id) return;
    if (isIntentLocked) {
      const msg = `Your intent is locked for ${daysUntilUnlock} more day${daysUntilUnlock !== 1 ? "s" : ""}. This gives your matches a stable signal about what you're here for.`;
      if (Platform.OS === "web") window.alert(msg);
      else Alert.alert("Intent locked", msg);
      return;
    }
    const label = intentMeta(id)?.label || id;
    const doChange = async () => {
      try {
        const { data } = await api.patch("/profile/intent", { connection_intent: id, confirmed: true });
        setProfile(data);
      } catch (e: any) {
        const detail = e?.response?.data?.detail;
        const message =
          typeof detail === "string"
            ? detail
            : detail?.message || "Try again.";
        Alert.alert("Couldn't update", message);
      }
    };
    const msg = `Changing to ${label} will update who sees your profile and who can message you. Your intent will then be locked for 7 days. Continue?`;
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

            {/* Membership card — links to full plans page */}
            <View style={styles.section}>
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
                <Text style={typography.label}>Membership</Text>
                {sub?.has_stripe_customer ? (
                  <TouchableOpacity
                    testID="me-open-portal"
                    onPress={async () => {
                      try {
                        const { data } = await api.post<{ url: string }>("/portal/session");
                        if (Platform.OS === "web") window.location.href = data.url;
                        else Linking.openURL(data.url);
                      } catch (e: any) {
                        const d = e?.response?.data?.detail || "Try again.";
                        Alert.alert("Couldn't open portal", String(d));
                      }
                    }}
                  >
                    <Text style={{ color: colors.accent, fontSize: 12, fontWeight: "700", letterSpacing: 1 }}>
                      MANAGE →
                    </Text>
                  </TouchableOpacity>
                ) : null}
              </View>
              <TouchableOpacity
                testID="me-membership-card"
                activeOpacity={0.85}
                onPress={() => router.push("/plans")}
                style={[
                  styles.membershipCard,
                  { borderColor: TIER_COLORS[sub?.membership_tier || "FREE"] + "66" },
                ]}
              >
                <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
                  <View
                    style={[
                      styles.membershipDot,
                      { backgroundColor: TIER_COLORS[sub?.membership_tier || "FREE"] },
                    ]}
                  />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.membershipTier}>
                      {sub?.membership_tier || "FREE"}
                      {sub?.role && sub.role !== "USER" ? (
                        <Text style={styles.membershipRole}>  ·  {sub.role}</Text>
                      ) : null}
                    </Text>
                    <Text style={styles.membershipTagline}>
                      {TIER_TAGLINES[sub?.membership_tier || "FREE"]}
                    </Text>
                  </View>
                  <Ionicons name="chevron-forward" size={18} color={colors.textMuted} />
                </View>
                {sub?.subscription_status && sub.subscription_status !== "inactive" ? (
                  <Text style={styles.membershipStatus}>
                    Status: {sub.subscription_status.replace("_", " ")}
                    {sub.subscription?.grandfather_group && sub.subscription?.locked_in_price_cents
                      ? ` · Locked at $${(sub.subscription.locked_in_price_cents / 100).toFixed(2)}`
                      : ""}
                  </Text>
                ) : (
                  <Text style={styles.membershipStatus}>
                    {sub?.membership_tier === "FREE"
                      ? "Founding Plus pricing available — see plans →"
                      : "Tap to view all tiers"}
                  </Text>
                )}
                {sub?.lapse?.msg_visibility_locked || sub?.lapse?.account_locked ? (
                  <Text style={[styles.membershipStatus, { color: "#E5484D", fontWeight: "700", marginTop: 4 }]}>
                    {sub.lapse.account_locked
                      ? "⚠ Account locked (6+ month lapse) — resubscribe to unlock"
                      : "⚠ Incoming messages hidden (4+ month lapse)"}
                  </Text>
                ) : null}
              </TouchableOpacity>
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
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
                <Text style={typography.label}>Connection intent</Text>
                {isIntentLocked ? (
                  <View style={styles.lockPill}>
                    <Ionicons name="lock-closed" size={11} color={colors.textMuted} />
                    <Text style={styles.lockPillText}>
                      Unlocks in {daysUntilUnlock}d
                    </Text>
                  </View>
                ) : null}
              </View>
              <Text style={[typography.caption, { color: colors.textMuted, marginTop: 4 }]}>
                {isIntentLocked
                  ? "You just changed this — locked for 7 days so people know what you're here for."
                  : "What you're here for. Changing it locks for 7 days once you switch."}
              </Text>
              <View style={{ gap: spacing.sm, marginTop: spacing.sm }}>
                {CONNECTION_INTENTS.map((ci) => {
                  const selected = profile.connection_intent === ci.id;
                  const disabled = isIntentLocked && !selected;
                  return (
                    <TouchableOpacity
                      key={ci.id}
                      testID={`me-intent-${ci.id}`}
                      onPress={() => changeIntent(ci.id)}
                      activeOpacity={disabled ? 1 : 0.85}
                      style={[
                        styles.intentRow,
                        { borderColor: selected ? ci.color : colors.border },
                        selected && { backgroundColor: `${ci.color}1A` },
                        disabled && { opacity: 0.4 },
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
  lockPill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  lockPillText: { color: colors.textMuted, fontSize: 11, fontWeight: "600" },
  membershipCard: {
    marginTop: spacing.sm,
    padding: spacing.md,
    borderRadius: radius.lg,
    backgroundColor: colors.surface,
    borderWidth: 1.5,
  },
  membershipDot: { width: 12, height: 12, borderRadius: 6 },
  membershipTier: { color: colors.textPrimary, fontSize: 17, fontWeight: "800", letterSpacing: 1 },
  membershipRole: { color: colors.textMuted, fontSize: 12, fontWeight: "600", letterSpacing: 1 },
  membershipTagline: { color: colors.textSecondary, fontSize: 13, marginTop: 2 },
  membershipStatus: { color: colors.textMuted, fontSize: 12, marginTop: 10 },
});
