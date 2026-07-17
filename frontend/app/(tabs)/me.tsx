import React, { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Linking,
  Modal,
  Platform,
  Pressable,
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
import { CONNECTION_INTENTS, intentMeta } from "../../src/intents";
import { useAuth } from "../../src/auth";
import { colors, radius, spacing } from "../../src/theme";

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

/**
 * Reel Chemistry — Profile ("Me") screen.
 *
 * Redesigned to a minimal, editorial layout:
 *   - Ultra-thin top bar with a hamburger menu (top-right) — houses
 *     membership, referral code, intent switcher, edit profile, sign out.
 *   - Compact hero: photo + tight bio block (name/age/genre/location).
 *   - A single hairline divider separates the hero from the info sections;
 *     the AI companion emblem sits inline at the far right of that divider
 *     row instead of floating.
 *   - Bio + roles/industries rendered as inline dotted text (no chunky
 *     pill chips) so the eye can scan without stopping.
 *   - Quote of the day, favorite-quote input, trailer toggle, and interest
 *     count are laid out with generous whitespace and lightweight typography.
 */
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

  // UI state
  const [menuOpen, setMenuOpen] = useState(false);
  const [intentSheetOpen, setIntentSheetOpen] = useState(false);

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
      ? "Go to Trailer? You'll be hidden from the Agency. Existing chats stay open."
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
      Alert.alert("Copied", `${referral.referral_code} is on your clipboard`);
    } else {
      Alert.alert("Your referral code", referral.referral_code);
    }
  };

  const photo = profile?.photos?.[0]?.data || profile?.photos?.[0]?.url;

  // Intent lock
  const lockedUntilStr = profile?.intent_locked_until;
  const lockedUntil = lockedUntilStr ? new Date(lockedUntilStr) : null;
  const isIntentLocked = !!(lockedUntil && lockedUntil.getTime() > Date.now());
  const daysUntilUnlock = isIntentLocked
    ? Math.max(1, Math.ceil((lockedUntil!.getTime() - Date.now()) / (1000 * 60 * 60 * 24)))
    : 0;

  const changeIntent = (id: string) => {
    if (!profile || profile.connection_intent === id) return;
    if (isIntentLocked) {
      const msg = `Your intent is locked for ${daysUntilUnlock} more day${daysUntilUnlock !== 1 ? "s" : ""}. This gives your matches a stable signal.`;
      if (Platform.OS === "web") window.alert(msg);
      else Alert.alert("Intent locked", msg);
      return;
    }
    const label = intentMeta(id)?.label || id;
    const doChange = async () => {
      try {
        const { data } = await api.patch("/profile/intent", { connection_intent: id, confirmed: true });
        setProfile(data);
        setIntentSheetOpen(false);
      } catch (e: any) {
        const detail = e?.response?.data?.detail;
        const message = typeof detail === "string" ? detail : detail?.message || "Try again.";
        Alert.alert("Couldn't update", message);
      }
    };
    const msg = `Change to ${label}? Your intent will then be locked for 7 days. Continue?`;
    if (Platform.OS === "web") {
      if (window.confirm(msg)) doChange();
    } else {
      Alert.alert("Change intent?", msg, [
        { text: "Cancel", style: "cancel" },
        { text: "Continue", onPress: doChange },
      ]);
    }
  };

  const openBillingPortal = async () => {
    setMenuOpen(false);
    try {
      const { data } = await api.post<{ url: string }>("/portal/session");
      if (Platform.OS === "web") window.location.href = data.url;
      else Linking.openURL(data.url);
    } catch (e: any) {
      const d = e?.response?.data?.detail || "Try again.";
      Alert.alert("Couldn't open portal", String(d));
    }
  };

  // Compose one-line bio meta for the hero overlay: "Name, 29 · (Drama) · Austin, TX"
  const bioMeta = profile
    ? [
        profile.age ? `${profile.age}` : null,
        profile.genre ? `(${profile.genre})` : null,
        profile.location || null,
      ]
        .filter(Boolean)
        .join(" · ")
    : "";

  const rolesLine = (profile?.roles || []).join(" · ");
  const industriesLine = (profile?.industries || []).join(" · ");

  const currentIntent = profile?.connection_intent
    ? intentMeta(profile.connection_intent)
    : null;

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      {/* Top bar: minimal, hamburger far right */}
      <View style={styles.topBar}>
        <Text style={styles.topBarTitle}>Profile</Text>
        <TouchableOpacity
          testID="me-menu-btn"
          onPress={() => setMenuOpen(true)}
          hitSlop={12}
          style={styles.iconBtn}
        >
          <Ionicons name="menu" size={22} color={colors.textPrimary} />
        </TouchableOpacity>
      </View>

      <ScrollView
        contentContainerStyle={{ paddingBottom: 120 }}
        showsVerticalScrollIndicator={false}
      >
        {loading ? (
          <ActivityIndicator color={colors.accent} style={{ marginTop: 80 }} />
        ) : profile ? (
          <>
            {/* Compact hero */}
            <View style={styles.heroCard}>
              {photo ? (
                <Image source={{ uri: photo }} style={styles.heroImg} />
              ) : (
                <View
                  style={[
                    styles.heroImg,
                    { alignItems: "center", justifyContent: "center", backgroundColor: colors.surface },
                  ]}
                >
                  <Ionicons name="person" size={48} color={colors.textDim} />
                </View>
              )}
              <View style={styles.heroFade} />
              <View style={styles.heroOverlay}>
                <Text style={styles.heroName} numberOfLines={1}>
                  {profile.name}
                </Text>
                {bioMeta ? <Text style={styles.heroBioLine}>{bioMeta}</Text> : null}
              </View>
            </View>

            {/* Divider row with intent chip on left + AI emblem far right (non-floating) */}
            <View style={styles.dividerRow}>
              <View style={styles.dividerRowInner}>
                {currentIntent ? (
                  <TouchableOpacity
                    testID="me-intent-chip"
                    onPress={() => setIntentSheetOpen(true)}
                    activeOpacity={0.8}
                    style={styles.intentChip}
                  >
                    <View
                      style={[styles.intentDot, { backgroundColor: currentIntent.color }]}
                    />
                    <Text style={styles.intentChipLabel}>{currentIntent.label}</Text>
                    <Ionicons
                      name="chevron-down"
                      size={12}
                      color={colors.textMuted}
                      style={{ marginLeft: 2 }}
                    />
                  </TouchableOpacity>
                ) : (
                  <View />
                )}
                <TouchableOpacity
                  testID="me-reel-ai-inline"
                  onPress={() => router.push("/reel-ai")}
                  activeOpacity={0.8}
                  accessibilityLabel="Open Reel AI"
                  style={styles.inlineAiChip}
                >
                  <Image
                    source={require("../../assets/reel-chemistry-emblem-256.png")}
                    style={{ width: 20, height: 20 }}
                    resizeMode="contain"
                  />
                </TouchableOpacity>
              </View>
              <View style={styles.hairline} />
            </View>

            {/* Bio, roles, industries — inline, no chunky pills */}
            {profile.bio ? (
              <View style={styles.section}>
                <Text style={styles.bioText}>{profile.bio}</Text>
              </View>
            ) : null}

            {rolesLine || industriesLine ? (
              <View style={styles.section}>
                {rolesLine ? (
                  <View style={styles.metaRow}>
                    <Text style={styles.metaKey}>Roles</Text>
                    <Text style={styles.metaVal}>{rolesLine}</Text>
                  </View>
                ) : null}
                {industriesLine ? (
                  <View style={styles.metaRow}>
                    <Text style={styles.metaKey}>Industries</Text>
                    <Text style={styles.metaVal}>{industriesLine}</Text>
                  </View>
                ) : null}
                <View style={styles.metaRow}>
                  <Text style={styles.metaKey}>Email</Text>
                  <Text style={styles.metaVal}>{user?.email}</Text>
                </View>
              </View>
            ) : null}

            {/* Quote of the day — flat, quiet */}
            {quoteOfDay ? (
              <View style={styles.section}>
                <Text style={styles.qodQuote}>{`"${quoteOfDay.quote}"`}</Text>
                <Text style={styles.qodAuthor}>— {quoteOfDay.author}</Text>
              </View>
            ) : null}

            {/* Interest count — single-line metric, no big number card */}
            {interestCount !== null ? (
              <View style={styles.section}>
                <Text style={styles.metricLine}>
                  <Text style={styles.metricNumber}>{interestCount}</Text>
                  {"  "}
                  {interestCount === 1 ? "person has" : "people have"} you on their Call Sheet
                </Text>
              </View>
            ) : null}

            {/* Favorite entertainment quote */}
            <View style={styles.section}>
              <Text style={styles.sectionLabel}>Your favorite entertainment quote</Text>
              <TextInput
                testID="me-quote-input"
                value={quoteText}
                onChangeText={setQuoteText}
                placeholder={'"Here\'s looking at you, kid."'}
                placeholderTextColor={colors.textMuted}
                multiline
                maxLength={500}
                style={styles.textInput}
              />
              <TextInput
                testID="me-quote-author-input"
                value={quoteAuthor}
                onChangeText={setQuoteAuthor}
                placeholder="Who said it? (e.g. Casablanca, 1942)"
                placeholderTextColor={colors.textMuted}
                maxLength={100}
                style={[styles.textInput, { minHeight: 40 }]}
              />
              <TouchableOpacity
                testID="me-save-quote"
                onPress={saveFavoriteQuote}
                disabled={savingQuote}
                style={[styles.textLink, savingQuote && { opacity: 0.5 }]}
              >
                <Text style={styles.textLinkText}>{savingQuote ? "Saving…" : "Save quote"}</Text>
              </TouchableOpacity>
            </View>

            {/* Trailer toggle — inline row, no boxed card */}
            <View style={[styles.section, styles.switchRow]}>
              <View style={{ flex: 1, paddingRight: spacing.md }}>
                <Text style={styles.sectionLabel}>Go to Trailer</Text>
                <Text style={styles.helperText}>
                  Hide yourself from the Agency. Existing chats stay open.
                </Text>
              </View>
              <Switch
                testID="me-trailer-switch"
                value={inTrailer}
                onValueChange={toggleTrailer}
                trackColor={{ true: colors.accent, false: colors.border }}
              />
            </View>
          </>
        ) : (
          <Text style={{ color: colors.textMuted, padding: spacing.lg }}>
            Unable to load profile.
          </Text>
        )}
      </ScrollView>

      {/* Hamburger dropdown menu */}
      <Modal
        visible={menuOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setMenuOpen(false)}
      >
        <Pressable style={styles.menuBackdrop} onPress={() => setMenuOpen(false)}>
          <Pressable style={styles.menuCard} onPress={(e) => e.stopPropagation()}>
            {/* Membership row */}
            <TouchableOpacity
              testID="menu-membership"
              onPress={() => {
                setMenuOpen(false);
                router.push("/plans");
              }}
              style={styles.menuRow}
            >
              <View
                style={[
                  styles.tierDot,
                  { backgroundColor: TIER_COLORS[sub?.membership_tier || "FREE"] },
                ]}
              />
              <View style={{ flex: 1 }}>
                <Text style={styles.menuRowLabel}>Membership</Text>
                <Text style={styles.menuRowValue}>
                  {sub?.membership_tier || "FREE"}
                  {sub?.subscription_status && sub.subscription_status !== "inactive"
                    ? `  ·  ${sub.subscription_status.replace("_", " ")}`
                    : ""}
                </Text>
              </View>
              <Ionicons name="chevron-forward" size={16} color={colors.textMuted} />
            </TouchableOpacity>
            {sub?.has_stripe_customer ? (
              <TouchableOpacity
                testID="menu-manage-billing"
                onPress={openBillingPortal}
                style={styles.menuSubRow}
              >
                <Text style={styles.menuSubRowText}>Manage billing →</Text>
              </TouchableOpacity>
            ) : null}

            <View style={styles.menuDivider} />

            {/* Referral row */}
            {referral ? (
              <TouchableOpacity
                testID="menu-referral"
                onPress={() => {
                  setMenuOpen(false);
                  copyReferral();
                }}
                style={styles.menuRow}
              >
                <Ionicons name="ribbon-outline" size={18} color={colors.textSecondary} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.menuRowLabel}>Referral code</Text>
                  <Text style={[styles.menuRowValue, { letterSpacing: 2, fontWeight: "700" }]}>
                    {referral.referral_code}
                  </Text>
                </View>
                <Ionicons name="copy-outline" size={16} color={colors.textMuted} />
              </TouchableOpacity>
            ) : null}
            {referral ? (
              <Text style={styles.menuFootnote}>
                {referral.completed_referrals} referral
                {referral.completed_referrals === 1 ? "" : "s"} ·{" "}
                {referral.referrals_needed} more for a free month
              </Text>
            ) : null}

            <View style={styles.menuDivider} />

            {/* Intent row */}
            <TouchableOpacity
              testID="menu-intent"
              onPress={() => {
                setMenuOpen(false);
                setIntentSheetOpen(true);
              }}
              style={styles.menuRow}
            >
              <View
                style={[
                  styles.intentDot,
                  { backgroundColor: currentIntent?.color || colors.textMuted },
                ]}
              />
              <View style={{ flex: 1 }}>
                <Text style={styles.menuRowLabel}>Connection intent</Text>
                <Text style={styles.menuRowValue}>{currentIntent?.label || "—"}</Text>
              </View>
              <Ionicons name="chevron-forward" size={16} color={colors.textMuted} />
            </TouchableOpacity>
            {isIntentLocked ? (
              <Text style={styles.menuFootnote}>
                Locked for {daysUntilUnlock} more day{daysUntilUnlock === 1 ? "" : "s"}.
              </Text>
            ) : null}

            <View style={styles.menuDivider} />

            {/* Edit profile */}
            <TouchableOpacity
              testID="menu-edit"
              onPress={() => {
                setMenuOpen(false);
                router.push("/onboarding");
              }}
              style={styles.menuRow}
            >
              <Ionicons name="create-outline" size={18} color={colors.textSecondary} />
              <Text style={[styles.menuRowLabel, { flex: 1 }]}>Edit profile</Text>
              <Ionicons name="chevron-forward" size={16} color={colors.textMuted} />
            </TouchableOpacity>

            {/* Sign out */}
            <TouchableOpacity
              testID="menu-signout"
              onPress={async () => {
                setMenuOpen(false);
                await logout();
                router.replace("/welcome");
              }}
              style={styles.menuRow}
            >
              <Ionicons name="log-out-outline" size={18} color={colors.danger} />
              <Text style={[styles.menuRowLabel, { flex: 1, color: colors.danger }]}>
                Sign out
              </Text>
            </TouchableOpacity>
          </Pressable>
        </Pressable>
      </Modal>

      {/* Intent picker sheet */}
      <Modal
        visible={intentSheetOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setIntentSheetOpen(false)}
      >
        <Pressable style={styles.menuBackdrop} onPress={() => setIntentSheetOpen(false)}>
          <Pressable style={styles.sheetCard} onPress={(e) => e.stopPropagation()}>
            <Text style={styles.sheetTitle}>What are you here for?</Text>
            <Text style={styles.helperText}>
              {isIntentLocked
                ? `Locked for ${daysUntilUnlock} more day${daysUntilUnlock === 1 ? "" : "s"}.`
                : "Changing this locks your choice for 7 days."}
            </Text>
            <View style={{ height: spacing.md }} />
            {CONNECTION_INTENTS.map((ci) => {
              const selected = profile?.connection_intent === ci.id;
              const disabled = isIntentLocked && !selected;
              return (
                <TouchableOpacity
                  key={ci.id}
                  testID={`sheet-intent-${ci.id}`}
                  onPress={() => changeIntent(ci.id)}
                  activeOpacity={disabled ? 1 : 0.85}
                  style={[
                    styles.intentSheetRow,
                    selected && { backgroundColor: `${ci.color}14`, borderColor: ci.color },
                    disabled && { opacity: 0.35 },
                  ]}
                >
                  <View style={[styles.intentDot, { backgroundColor: ci.color }]} />
                  <Text
                    style={[
                      styles.intentSheetLabel,
                      selected && { color: ci.color, fontWeight: "700" },
                    ]}
                  >
                    {ci.label}
                  </Text>
                  {selected ? (
                    <Ionicons name="checkmark" size={18} color={ci.color} />
                  ) : null}
                </TouchableOpacity>
              );
            })}
          </Pressable>
        </Pressable>
      </Modal>
    </SafeAreaView>
  );
}

// -------------------------------------------------------------------------
// Styles — deliberately compact, thin borders, light font weights.
// Uses the app system font (San Francisco on iOS, Roboto on Android) so
// nothing looks bulky like the previous Georgia display headings.
// -------------------------------------------------------------------------
const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },

  topBar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.xs,
    paddingBottom: spacing.sm,
  },
  topBarTitle: {
    color: colors.textPrimary,
    fontSize: 15,
    fontWeight: "600",
    letterSpacing: 0.3,
  },
  iconBtn: {
    padding: 4,
  },

  // Hero
  heroCard: {
    marginHorizontal: spacing.lg,
    borderRadius: radius.lg,
    overflow: "hidden",
    height: 260,
    backgroundColor: colors.surface,
  },
  heroImg: { width: "100%", height: "100%" },
  heroFade: {
    ...StyleSheet.absoluteFillObject,
    top: "55%",
    backgroundColor: "rgba(10,10,11,0.65)",
  },
  heroOverlay: {
    position: "absolute",
    left: spacing.md,
    right: spacing.md,
    bottom: spacing.md,
  },
  heroName: {
    color: colors.textPrimary,
    fontSize: 22,
    fontWeight: "600",
    letterSpacing: -0.2,
  },
  heroBioLine: {
    color: colors.textSecondary,
    fontSize: 13,
    marginTop: 2,
    letterSpacing: 0.1,
  },

  // Divider row + AI chip
  dividerRow: {
    marginTop: spacing.lg,
    paddingHorizontal: spacing.lg,
  },
  dividerRowInner: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: spacing.sm,
  },
  hairline: {
    height: StyleSheet.hairlineWidth,
    backgroundColor: colors.border,
  },
  intentChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: radius.pill,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  intentDot: { width: 8, height: 8, borderRadius: 4 },
  intentChipLabel: {
    color: colors.textSecondary,
    fontSize: 12,
    fontWeight: "500",
    letterSpacing: 0.2,
  },
  inlineAiChip: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: "#F5EFE1",
    alignItems: "center",
    justifyContent: "center",
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: "rgba(220, 38, 38, 0.35)",
  },

  // Sections
  section: {
    paddingHorizontal: spacing.lg,
    marginTop: spacing.lg,
  },
  sectionLabel: {
    color: colors.textMuted,
    fontSize: 11,
    fontWeight: "600",
    letterSpacing: 1.6,
    textTransform: "uppercase",
    marginBottom: spacing.xs,
  },
  helperText: {
    color: colors.textMuted,
    fontSize: 12,
    lineHeight: 17,
    marginTop: 2,
  },
  bioText: {
    color: colors.textPrimary,
    fontSize: 14,
    lineHeight: 21,
  },
  metaRow: {
    flexDirection: "row",
    marginTop: spacing.xs,
    alignItems: "flex-start",
  },
  metaKey: {
    width: 92,
    color: colors.textMuted,
    fontSize: 12,
    fontWeight: "500",
    letterSpacing: 0.4,
    paddingTop: 1,
  },
  metaVal: {
    flex: 1,
    color: colors.textPrimary,
    fontSize: 13,
    lineHeight: 19,
  },

  // Quote of day
  qodQuote: {
    color: colors.textPrimary,
    fontSize: 15,
    lineHeight: 22,
    fontStyle: "italic",
  },
  qodAuthor: {
    color: colors.accent,
    fontSize: 11,
    marginTop: 4,
    fontWeight: "600",
    letterSpacing: 0.5,
  },

  // Interest metric
  metricLine: {
    color: colors.textSecondary,
    fontSize: 13,
    lineHeight: 20,
  },
  metricNumber: {
    color: colors.accent,
    fontSize: 18,
    fontWeight: "700",
  },

  // Text input for favorite quote
  textInput: {
    marginTop: spacing.xs,
    minHeight: 44,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingHorizontal: 12,
    paddingVertical: 10,
    color: colors.textPrimary,
    backgroundColor: colors.surface,
    fontSize: 14,
    lineHeight: 20,
  },
  textLink: {
    alignSelf: "flex-start",
    marginTop: spacing.sm,
    paddingVertical: 4,
  },
  textLinkText: {
    color: colors.accent,
    fontSize: 13,
    fontWeight: "600",
    letterSpacing: 0.4,
  },

  // Switch row
  switchRow: {
    flexDirection: "row",
    alignItems: "center",
  },

  // Menu (hamburger dropdown)
  menuBackdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.55)",
    justifyContent: "flex-start",
    alignItems: "flex-end",
  },
  menuCard: {
    marginTop: 54,
    marginRight: spacing.md,
    width: 300,
    maxWidth: "92%",
    backgroundColor: colors.surfaceElevated,
    borderRadius: radius.md,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    paddingVertical: spacing.sm,
    // Elevation for Android + shadow for iOS/web
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.35,
    shadowRadius: 12,
    elevation: 10,
  },
  menuRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingHorizontal: spacing.md,
    paddingVertical: 10,
  },
  menuRowLabel: {
    color: colors.textPrimary,
    fontSize: 14,
    fontWeight: "500",
  },
  menuRowValue: {
    color: colors.textMuted,
    fontSize: 12,
    marginTop: 1,
  },
  menuSubRow: {
    paddingHorizontal: spacing.md + 30,
    paddingBottom: 8,
  },
  menuSubRowText: {
    color: colors.accent,
    fontSize: 12,
    fontWeight: "600",
    letterSpacing: 0.3,
  },
  menuFootnote: {
    paddingHorizontal: spacing.md + 30,
    paddingBottom: 8,
    color: colors.textMuted,
    fontSize: 11,
  },
  menuDivider: {
    height: StyleSheet.hairlineWidth,
    backgroundColor: colors.border,
    marginVertical: 4,
    marginHorizontal: spacing.md,
  },
  tierDot: { width: 10, height: 10, borderRadius: 5 },

  // Intent picker sheet (bottom-ish modal)
  sheetCard: {
    marginTop: "auto",
    marginBottom: "auto",
    marginHorizontal: spacing.lg,
    width: "auto",
    alignSelf: "stretch",
    backgroundColor: colors.surfaceElevated,
    borderRadius: radius.lg,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    padding: spacing.lg,
  },
  sheetTitle: {
    color: colors.textPrimary,
    fontSize: 17,
    fontWeight: "600",
    letterSpacing: 0.1,
    marginBottom: spacing.xs,
  },
  intentSheetRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 12,
    paddingVertical: 12,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    marginBottom: spacing.xs,
  },
  intentSheetLabel: {
    flex: 1,
    color: colors.textPrimary,
    fontSize: 14,
    fontWeight: "500",
  },
});
