import React, { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Linking,
  Platform,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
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

// Types for Phase C/F endpoints
type Referral = {
  referral_code: string;
  completed_referrals: number;
  toward_next_free_month: number;
  referrals_needed: number;
  free_month_credits: number;
};
type QuoteOfDay = { intent: string; quote: string; author: string };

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
  const [referral, setReferral] = useState<Referral | null>(null);
  const [quoteOfDay, setQuoteOfDay] = useState<QuoteOfDay | null>(null);
  const [interestCount, setInterestCount] = useState<number | null>(null);
  const [quoteText, setQuoteText] = useState("");
  const [quoteAuthor, setQuoteAuthor] = useState("");
  const [savingQuote, setSavingQuote] = useState(false);
  const [inTrailer, setInTrailer] = useState(false);
  const [loading, setLoading] = useState(true);

  useFocusEffect(
    useCallback(() => {
      (async () => {
        setLoading(true);
        try {
          const [profRes, subRes, refRes, qodRes, icRes] = await Promise.all([
            api.get("/profile/me"),
            api.get<SubscriptionSummary>("/subscription/me").catch(() => null),
            api.get<Referral>("/referrals/me").catch(() => null),
            api.get<QuoteOfDay>("/quote-of-the-day").catch(() => null),
            api.get<{ count: number }>("/me/interest-count").catch(() => null),
          ]);
          setProfile(profRes.data);
          if (subRes && (subRes as any).data) setSub((subRes as any).data);
          if (refRes && (refRes as any).data) setReferral((refRes as any).data);
          if (qodRes && (qodRes as any).data) setQuoteOfDay((qodRes as any).data);
          if (icRes && (icRes as any).data) setInterestCount((icRes as any).data.count);
          setQuoteText(profRes.data?.favorite_quote || "");
          setQuoteAuthor(profRes.data?.favorite_quote_author || "");
          setInTrailer(!!profRes.data?.in_trailer);
        } catch (e) {
          console.error("Profile load failed", e);
        } finally {
          setLoading(false);
        }
      })();
    }, [])
  );

  const saveFavoriteQuote = async () => {
    setSavingQuote(true);
    try {
      await api.patch("/me/favorite-quote", {
        favorite_quote: quoteText || null,
        favorite_quote_author: quoteAuthor || null,
      });
    } catch (e: any) {
      Alert.alert("Couldn't save quote", e?.response?.data?.detail || "Try again.");
    } finally {
      setSavingQuote(false);
    }
  };

  const toggleTrailer = async () => {
    const next = !inTrailer;
    const confirm = next
      ? "Go to Trailer? You'll be removed from the Agency. Existing chats stay open."
      : "Come back to the Agency?";
    const doIt = async () => {
      try {
        await api.patch("/me/trailer", { in_trailer: next });
        setInTrailer(next);
      } catch (e: any) {
        Alert.alert("Couldn't update", e?.response?.data?.detail || "Try again.");
      }
    };
    if (Platform.OS === "web") {
      if (window.confirm(confirm)) doIt();
    } else {
      Alert.alert(next ? "Go to Trailer?" : "Return to Agency?", confirm, [
        { text: "Cancel", style: "cancel" },
        { text: next ? "Go" : "Come back", onPress: doIt },
      ]);
    }
  };

  const copyReferral = () => {
    if (!referral) return;
    if (Platform.OS === "web" && typeof navigator !== "undefined" && (navigator as any).clipboard) {
      (navigator as any).clipboard.writeText(referral.referral_code);
      Alert.alert("Copied", `Your referral code ${referral.referral_code} is on the clipboard`);
    } else {
      Alert.alert("Your referral code", referral.referral_code);
    }
  };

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

            {/* Quote of the Day (Phase C) — intent-driven */}
            {quoteOfDay ? (
              <View style={styles.section}>
                <Text style={typography.label}>Quote of the day</Text>
                <View style={styles.quoteCard}>
                  <Text style={styles.quoteText}>{`"${quoteOfDay.quote}"`}</Text>
                  <Text style={styles.quoteAuthor}>— {quoteOfDay.author}</Text>
                </View>
              </View>
            ) : null}

            {/* Referral / Crew Code (Phase F) */}
            {referral ? (
              <View style={styles.section}>
                <Text style={typography.label}>Your referral code</Text>
                <TouchableOpacity
                  testID="me-copy-referral"
                  onPress={copyReferral}
                  activeOpacity={0.85}
                  style={styles.referralCard}
                >
                  <View style={{ flex: 1 }}>
                    <Text style={styles.referralCode}>{referral.referral_code}</Text>
                    <Text style={styles.referralSub}>
                      {referral.completed_referrals} referral{referral.completed_referrals === 1 ? "" : "s"} · {referral.referrals_needed} more for a free month
                      {referral.free_month_credits > 0 ? `  ·  ${referral.free_month_credits} month${referral.free_month_credits === 1 ? "" : "s"} banked` : ""}
                    </Text>
                  </View>
                  <Ionicons name="copy-outline" size={18} color={colors.accent} />
                </TouchableOpacity>
                <Text style={styles.helperText}>
                  Anyone who signs up with your code is auto-tagged as crew.
                </Text>
              </View>
            ) : null}

            {/* Interest count (Phase C) */}
            {interestCount !== null ? (
              <View style={styles.section}>
                <Text style={typography.label}>{`On someone's call sheet`}</Text>
                <View style={styles.statCard}>
                  <Text style={styles.statNumber}>{interestCount}</Text>
                <Text style={styles.statLabel}>
                  {interestCount === 1 ? "person has" : "people have"} you on their Call Sheet
                </Text>
                </View>
                <Text style={styles.helperText}>
                  {`We show the count only — names stay private until they message you.`}
                </Text>
              </View>
            ) : null}

            {/* Favorite entertainment quote (Phase C) */}
            <View style={styles.section}>
              <Text style={typography.label}>Your favorite entertainment quote</Text>
              <Text style={styles.helperText}>A line from a film, song, or someone in the industry.</Text>
              <TextInput
                testID="me-quote-input"
                value={quoteText}
                onChangeText={setQuoteText}
                placeholder={'"Here\'s looking at you, kid."'}
                placeholderTextColor={colors.textMuted}
                multiline
                maxLength={500}
                style={styles.quoteInput}
              />
              <TextInput
                testID="me-quote-author-input"
                value={quoteAuthor}
                onChangeText={setQuoteAuthor}
                placeholder="Who said it? (e.g. Casablanca, 1942)"
                placeholderTextColor={colors.textMuted}
                maxLength={100}
                style={[styles.quoteInput, { minHeight: 44 }]}
              />
              <TouchableOpacity
                testID="me-save-quote"
                onPress={saveFavoriteQuote}
                disabled={savingQuote}
                style={[styles.smallBtn, savingQuote && { opacity: 0.5 }]}
              >
                <Text style={styles.smallBtnText}>{savingQuote ? "Saving…" : "Save quote"}</Text>
              </TouchableOpacity>
            </View>

            {/* Go to Trailer (Phase C) */}
            <View style={styles.section}>
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
                <View style={{ flex: 1 }}>
                  <Text style={typography.label}>Go to Trailer</Text>
                  <Text style={[styles.helperText, { marginTop: 2 }]}>
                    Hide yourself from the Agency. Existing chats stay open — you just stop showing up in discovery.
                  </Text>
                </View>
                <Switch
                  testID="me-trailer-switch"
                  value={inTrailer}
                  onValueChange={toggleTrailer}
                  trackColor={{ true: colors.accent, false: colors.border }}
                />
              </View>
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
  quoteCard: {
    marginTop: spacing.sm,
    padding: spacing.md,
    borderRadius: radius.md,
    borderLeftWidth: 3,
    borderLeftColor: colors.accent,
    backgroundColor: colors.surface,
  },
  quoteText: { color: colors.textPrimary, fontSize: 15, lineHeight: 22, fontStyle: "italic" },
  quoteAuthor: { color: colors.accent, fontSize: 12, marginTop: 6, fontWeight: "600", letterSpacing: 0.5 },
  referralCard: {
    marginTop: spacing.sm,
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    padding: spacing.md,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.accentBorder,
    backgroundColor: colors.surface,
  },
  referralCode: { color: colors.textPrimary, fontSize: 22, fontWeight: "900", letterSpacing: 2, fontStyle: "italic" },
  referralSub: { color: colors.textMuted, fontSize: 12, marginTop: 4 },
  statCard: {
    marginTop: spacing.sm,
    padding: spacing.md,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    alignItems: "center",
  },
  statNumber: { color: colors.accent, fontSize: 40, fontWeight: "900" },
  statLabel: { color: colors.textSecondary, fontSize: 13, marginTop: 4, textAlign: "center" },
  helperText: { color: colors.textMuted, fontSize: 12, marginTop: 4 },
  quoteInput: {
    marginTop: spacing.sm,
    minHeight: 60,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal: 14,
    paddingVertical: 10,
    color: colors.textPrimary,
    backgroundColor: colors.surface,
    fontSize: 15,
  },
  smallBtn: {
    alignSelf: "flex-start",
    marginTop: spacing.sm,
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.accent,
    backgroundColor: `${colors.accent}22`,
  },
  smallBtnText: { color: colors.accent, fontSize: 13, fontWeight: "700" },
});
