import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Linking,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, GrandfatherTracker, MembershipTier, PlansResponse, SubscriptionSummary, TierFeatureMatrix } from "../src/api";
import { colors, radius, spacing, typography } from "../src/theme";
import Button from "../src/components/Button";

// Tier accent colors — pulled to make the cards feel distinct without breaking
// the editorial dark palette. Free is neutral, Plus is our warm accent orange,
// Premium is a deep purple to communicate "elite".
const TIER_COLORS: Record<MembershipTier, string> = {
  FREE: "#8A8C94",
  PLUS: colors.accent,
  PREMIUM: "#B27CE8",
};

const TIER_TITLES: Record<MembershipTier, string> = {
  FREE: "Free",
  PLUS: "Plus",
  PREMIUM: "Premium",
};

const TIER_TAGLINES: Record<MembershipTier, string> = {
  FREE: "Get on set. See who's here.",
  PLUS: "Full access to the creative room.",
  PREMIUM: "First look, first call, front row.",
};

// Copy for the grandfather-pricing pitch on the Plus card. Backend is source
// of truth — we render whatever price the API returns, but the labels here are
// the exact phrasing the user requested.
const GRANDFATHER_COPY: Record<string, { title: string; description: string }> = {
  PLUS_FOUNDING_500: {
    title: "First 500 Plus members",
    description: "lock in $7.99/mo (or $95.88/yr) for life while continuously subscribed.",
  },
  PLUS_SECOND_500: {
    title: "Members 501–1,000",
    description: "lock in $8.99/mo (or $107.88/yr) for life while continuously subscribed.",
  },
};

function money(v: number | null | undefined): string {
  if (v == null) return "—";
  // Show whole dollar amounts without decimals for cleanliness
  return v % 1 === 0 ? `$${v.toFixed(0)}` : `$${v.toFixed(2)}`;
}

export default function PlansScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ checkout?: string; session_id?: string }>();
  const [data, setData] = useState<PlansResponse | null>(null);
  const [sub, setSub] = useState<SubscriptionSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyTier, setBusyTier] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [{ data: plansData }, meRes] = await Promise.all([
        api.get<PlansResponse>("/plans"),
        api.get<SubscriptionSummary>("/subscription/me").catch(() => ({ data: null } as any)),
      ]);
      setData(plansData);
      if (meRes && (meRes as any).data) setSub((meRes as any).data);
    } catch (e) {
      console.error("plans load failed", e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Handle Stripe redirect back with ?checkout=success|cancelled
  useEffect(() => {
    if (params.checkout === "success") {
      Alert.alert(
        "Welcome aboard!",
        "Your subscription is being activated. Give it a moment — your new tier will appear here shortly."
      );
      // Poll subscription/me for up to 20s so the user sees their new state
      let tries = 0;
      const t = setInterval(async () => {
        tries += 1;
        try {
          const { data: s } = await api.get<SubscriptionSummary>("/subscription/me");
          if (s && s.subscription_status === "active" && s.membership_tier !== "FREE") {
            setSub(s);
            clearInterval(t);
          }
        } catch {}
        if (tries >= 10) clearInterval(t);
      }, 2000);
      // Clean the URL so the alert doesn't re-fire on next render
      router.setParams({ checkout: undefined, session_id: undefined } as any);
      return () => clearInterval(t);
    }
    if (params.checkout === "cancelled") {
      Alert.alert("Checkout cancelled", "You can restart the flow any time from this page.");
      router.setParams({ checkout: undefined } as any);
    }
  }, [params.checkout, params.session_id, router]);

  const currentTier = sub?.membership_tier ?? "FREE";

  // Kick off Stripe Checkout for the selected tier + interval
  const startCheckout = async (tier: MembershipTier, interval: "monthly" | "annual") => {
    if (tier === "FREE") return;
    setBusyTier(`${tier}-${interval}`);
    try {
      const { data: res } = await api.post<{ url: string; session_id: string }>(
        "/checkout/session",
        { tier, interval }
      );
      if (Platform.OS === "web") {
        // On web, replace the current tab so back-button returns here
        window.location.href = res.url;
      } else {
        await Linking.openURL(res.url);
      }
    } catch (e: any) {
      const detail = e?.response?.data?.detail || e?.message || "Failed to start checkout.";
      Alert.alert("Checkout error", String(detail));
    } finally {
      setBusyTier(null);
    }
  };

  const openPortal = async () => {
    setBusyTier("portal");
    try {
      const { data: res } = await api.post<{ url: string }>("/portal/session");
      if (Platform.OS === "web") window.location.href = res.url;
      else await Linking.openURL(res.url);
    } catch (e: any) {
      const detail = e?.response?.data?.detail || e?.message || "Failed to open portal.";
      Alert.alert("Portal error", String(detail));
    } finally {
      setBusyTier(null);
    }
  };

  if (loading || !data) {
    return (
      <SafeAreaView style={styles.container} edges={["top"]}>
        <View style={styles.centered}>
          <ActivityIndicator color={colors.accent} />
        </View>
      </SafeAreaView>
    );
  }

  const trackerByGroup: Record<string, GrandfatherTracker> = {};
  data.grandfather_tracker.forEach((g) => {
    trackerByGroup[g.group_name] = g;
  });

  // Determine which grandfather group a brand-new Plus subscriber would fall into
  const foundingRemaining = trackerByGroup["PLUS_FOUNDING_500"]?.remaining ?? 0;
  const secondRemaining = trackerByGroup["PLUS_SECOND_500"]?.remaining ?? 0;
  const nextPlusMonthly =
    foundingRemaining > 0
      ? trackerByGroup["PLUS_FOUNDING_500"].price_monthly!
      : secondRemaining > 0
        ? trackerByGroup["PLUS_SECOND_500"].price_monthly!
        : trackerByGroup["PLUS_STANDARD"]?.price_monthly ?? 9.99;
  const nextPlusAnnual =
    foundingRemaining > 0
      ? trackerByGroup["PLUS_FOUNDING_500"].price_annual!
      : secondRemaining > 0
        ? trackerByGroup["PLUS_SECOND_500"].price_annual!
        : trackerByGroup["PLUS_STANDARD"]?.price_annual ?? 119.88;
  const nextGrandfatherGroup =
    foundingRemaining > 0 ? "PLUS_FOUNDING_500" : secondRemaining > 0 ? "PLUS_SECOND_500" : null;

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <ScrollView contentContainerStyle={{ paddingBottom: spacing.xxxl }}>
        {/* Header */}
        <View style={styles.headerRow}>
          <TouchableOpacity
            testID="plans-back-btn"
            onPress={() => router.back()}
            style={styles.iconBtn}
          >
            <Ionicons name="chevron-back" size={22} color={colors.textPrimary} />
          </TouchableOpacity>
          <View style={{ flex: 1 }}>
            <Text style={[typography.label, { color: colors.accent }]}>MEMBERSHIP</Text>
            <Text style={typography.h2}>Pick your tier</Text>
          </View>
        </View>

        {/* Tier badge for current subscription */}
        {sub ? (
          <View style={styles.currentPill}>
            <View style={[styles.dot, { backgroundColor: TIER_COLORS[currentTier] }]} />
            <Text style={styles.currentPillText}>
              You are on <Text style={{ color: colors.textPrimary, fontWeight: "700" }}>{TIER_TITLES[currentTier]}</Text>
              {sub.role !== "USER" ? `  ·  ${sub.role}` : ""}
              {sub.subscription_status !== "inactive" && sub.membership_tier !== "FREE"
                ? `  ·  ${sub.subscription_status.replace("_", " ")}`
                : ""}
            </Text>
          </View>
        ) : null}

        {/* Manage subscription button — shown to anyone with a Stripe customer */}
        {sub?.has_stripe_customer ? (
          <View style={{ paddingHorizontal: spacing.lg, marginBottom: spacing.md }}>
            <Button
              label={busyTier === "portal" ? "Opening portal…" : "Manage subscription"}
              variant="secondary"
              fullWidth
              testID="plans-open-portal"
              onPress={openPortal}
            />
          </View>
        ) : null}

        {/* Lapse warning ribbons */}
        {sub?.lapse?.account_locked ? (
          <View style={[styles.lapseBanner, { borderColor: "#E5484D" }]}>
            <Ionicons name="lock-closed" size={18} color="#E5484D" />
            <Text style={[styles.lapseText, { color: "#E5484D" }]}>
              Your account is locked due to a 6+ month lapse. Restore access by resubscribing below.
            </Text>
          </View>
        ) : sub?.lapse?.msg_visibility_locked ? (
          <View style={[styles.lapseBanner, { borderColor: colors.accent }]}>
            <Ionicons name="mail-unread" size={18} color={colors.accent} />
            <Text style={[styles.lapseText, { color: colors.accent }]}>
              {`You've been inactive 4+ months — incoming messages are hidden until you resubscribe.`}
            </Text>
          </View>
        ) : null}

        {/* Grandfather live counter */}
        <View style={styles.grandfatherBanner}>
          <LinearGradient
            colors={["rgba(233,123,21,0.14)", "rgba(233,123,21,0.02)"]}
            style={StyleSheet.absoluteFill}
          />
          <Text style={[typography.label, { color: colors.accent }]}>LIMITED · FOUNDING PRICING</Text>
          <View style={{ height: 8 }} />
          <Text style={styles.grandfatherHeading}>
            The first 1,000 Plus members lock in a lifetime price.
          </Text>
          <View style={{ height: spacing.md }} />
          {["PLUS_FOUNDING_500", "PLUS_SECOND_500"].map((key) => {
            const t = trackerByGroup[key];
            if (!t) return null;
            const copy = GRANDFATHER_COPY[key];
            const filled = t.current_count;
            const cap = (t.subscriber_end_number ?? 0) - (t.subscriber_start_number ?? 1) + 1;
            const pct = cap > 0 ? Math.min(1, filled / cap) : 0;
            const isFull = (t.remaining ?? 0) === 0;
            return (
              <View key={key} style={{ marginBottom: spacing.md }}>
                <View style={{ flexDirection: "row", justifyContent: "space-between", marginBottom: 6 }}>
                  <Text style={styles.trackerTitle}>{copy?.title || key}</Text>
                  <Text style={styles.trackerCount}>
                    {isFull ? "FULL" : `${filled} / ${cap} claimed`}
                  </Text>
                </View>
                <Text style={styles.trackerDesc}>{copy?.description}</Text>
                <View style={styles.progressTrack}>
                  <View
                    style={[
                      styles.progressFill,
                      {
                        width: `${Math.max(3, pct * 100)}%`,
                        backgroundColor: isFull ? colors.textDim : colors.accent,
                      },
                    ]}
                  />
                </View>
              </View>
            );
          })}
          <Text style={styles.trackerDesc}>
            After the first 1,000 Plus members, Plus is {money(trackerByGroup["PLUS_STANDARD"]?.price_monthly)}/mo (or {money(trackerByGroup["PLUS_STANDARD"]?.price_annual)}/yr).
          </Text>
        </View>

        {/* Tier cards */}
        <View style={styles.cardsColumn}>
          <TierCard
            tier="FREE"
            monthly={0}
            annual={0}
            features={data.tier_features}
            isCurrent={currentTier === "FREE"}
            onPickMonthly={() =>
              Alert.alert("You're on Free", "Free is the default tier for every new account.")
            }
          />
          <TierCard
            tier="PLUS"
            monthly={nextPlusMonthly}
            annual={nextPlusAnnual}
            features={data.tier_features}
            isCurrent={currentTier === "PLUS"}
            highlightNote={
              nextGrandfatherGroup ? GRANDFATHER_COPY[nextGrandfatherGroup]?.title : undefined
            }
            standardMonthly={trackerByGroup["PLUS_STANDARD"]?.price_monthly ?? 9.99}
            standardAnnual={trackerByGroup["PLUS_STANDARD"]?.price_annual ?? 119.88}
            grandfatherLines={[
              {
                label: "First 500 Plus members",
                price: `${money(trackerByGroup["PLUS_FOUNDING_500"]?.price_monthly)}/mo · ${money(
                  trackerByGroup["PLUS_FOUNDING_500"]?.price_annual
                )}/yr for life`,
                remaining: trackerByGroup["PLUS_FOUNDING_500"]?.remaining,
              },
              {
                label: "Members 501–1,000",
                price: `${money(trackerByGroup["PLUS_SECOND_500"]?.price_monthly)}/mo · ${money(
                  trackerByGroup["PLUS_SECOND_500"]?.price_annual
                )}/yr for life`,
                remaining: trackerByGroup["PLUS_SECOND_500"]?.remaining,
              },
              {
                label: "Member 1,001+",
                price: `${money(trackerByGroup["PLUS_STANDARD"]?.price_monthly)}/mo · ${money(
                  trackerByGroup["PLUS_STANDARD"]?.price_annual
                )}/yr standard`,
                remaining: null,
              },
            ]}
            busyKey={busyTier}
            onPickMonthly={() => startCheckout("PLUS", "monthly")}
            onPickAnnual={() => startCheckout("PLUS", "annual")}
          />
          <TierCard
            tier="PREMIUM"
            monthly={19.99}
            annual={239.88}
            features={data.tier_features}
            isCurrent={currentTier === "PREMIUM"}
            busyKey={busyTier}
            onPickMonthly={() => startCheckout("PREMIUM", "monthly")}
            onPickAnnual={() => startCheckout("PREMIUM", "annual")}
          />
        </View>

        <View style={{ padding: spacing.lg, paddingTop: 0 }}>
          <Text style={styles.footNote}>
            {`Chat rooms marked "Moderator scheduled" show your tier's eligibility. A room is only available while a moderator has it open — you can't create or schedule rooms yourself.`}
          </Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

// ============================
// TierCard component
// ============================

function TierCard(props: {
  tier: MembershipTier;
  monthly: number;
  annual: number;
  features: TierFeatureMatrix;
  isCurrent: boolean;
  onPickMonthly: () => void;
  onPickAnnual?: () => void;
  highlightNote?: string;
  standardMonthly?: number;
  standardAnnual?: number;
  grandfatherLines?: { label: string; price: string; remaining: number | null | undefined }[];
  busyKey?: string | null;
}) {
  const { tier, monthly, annual, features, isCurrent, highlightNote, busyKey } = props;
  const tierColor = TIER_COLORS[tier];
  const f = features[tier];
  const monthlyBusy = busyKey === `${tier}-monthly`;
  const annualBusy = busyKey === `${tier}-annual`;
  const anyBusy = !!busyKey;

  return (
    <View style={[styles.card, { borderColor: isCurrent ? tierColor : colors.border }]}>
      {highlightNote ? (
        <View style={[styles.ribbon, { backgroundColor: tierColor }]}>
          <Text style={styles.ribbonText}>{highlightNote}</Text>
        </View>
      ) : null}

      <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between" }}>
        <View>
          <Text style={[typography.label, { color: tierColor }]}>{TIER_TITLES[tier].toUpperCase()}</Text>
          <Text style={[typography.h1, { color: colors.textPrimary, marginTop: 4 }]}>
            {tier === "FREE" ? "Free" : `$${monthly.toFixed(2).replace(/\.00$/, "")}`}
            {tier !== "FREE" ? <Text style={styles.perMonth}> /month</Text> : null}
          </Text>
          {tier === "PLUS" && props.standardMonthly && monthly < props.standardMonthly ? (
            <Text style={styles.priceStrike}>
              Standard ${props.standardMonthly.toFixed(2).replace(/\.00$/, "")}/mo
            </Text>
          ) : null}
          {tier !== "FREE" ? (
            <Text style={styles.annualHint}>
              or ${annual.toFixed(2).replace(/\.00$/, "")}/year
            </Text>
          ) : null}
        </View>
        {isCurrent ? (
          <View style={[styles.currentBadge, { borderColor: tierColor }]}>
            <Ionicons name="checkmark-circle" size={14} color={tierColor} />
            <Text style={{ color: tierColor, fontSize: 11, fontWeight: "700", letterSpacing: 1 }}>CURRENT</Text>
          </View>
        ) : null}
      </View>

      <Text style={styles.tagline}>{TIER_TAGLINES[tier]}</Text>

      {/* Grandfather price rows (Plus only) */}
      {props.grandfatherLines ? (
        <View style={styles.grandfatherBlock}>
          {props.grandfatherLines.map((line, i) => {
            const isFull = line.remaining === 0;
            return (
              <View key={i} style={styles.grandfatherRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.gLabel}>{line.label}</Text>
                  <Text style={styles.gPrice}>{line.price}</Text>
                </View>
                {line.remaining != null ? (
                  <View style={[styles.remainPill, isFull && { borderColor: colors.textDim }]}>
                    <Text style={[styles.remainText, isFull && { color: colors.textDim }]}>
                      {isFull ? "FULL" : `${line.remaining} left`}
                    </Text>
                  </View>
                ) : (
                  <View style={styles.remainPill}>
                    <Text style={styles.remainText}>standard</Text>
                  </View>
                )}
              </View>
            );
          })}
        </View>
      ) : null}

      {/* Highlight features */}
      <View style={{ marginTop: spacing.md }}>
        {f.highlights.map((feature) => (
          <View key={feature} style={styles.featureRow}>
            <Ionicons name="checkmark" size={16} color={tierColor} />
            <Text style={styles.featureText}>{feature}</Text>
          </View>
        ))}
      </View>

      {/* Chat rooms (moderator scheduled) */}
      <View style={{ marginTop: spacing.md }}>
        <Text style={[typography.label, { color: colors.textMuted, marginBottom: 6 }]}>CHAT ROOMS</Text>
        {f.chat_rooms.map((room) => (
          <View key={room.label} style={[styles.featureRow, styles.chatRoomRow]}>
            <Ionicons name="lock-closed" size={14} color={colors.textDim} />
            <View style={{ flex: 1 }}>
              <Text style={[styles.featureText, { color: colors.textMuted }]}>{room.label}</Text>
              <Text style={styles.modScheduled}>Moderator scheduled</Text>
            </View>
          </View>
        ))}
      </View>

      {/* Excluded */}
      {f.excluded?.length ? (
        <View style={{ marginTop: spacing.md }}>
          {f.excluded.map((ex) => (
            <View key={ex} style={styles.featureRow}>
              <Ionicons name="close" size={16} color={colors.textDim} />
              <Text style={[styles.featureText, { color: colors.textDim }]}>{ex}</Text>
            </View>
          ))}
        </View>
      ) : null}

      {/* CTA */}
      <View style={{ marginTop: spacing.lg, gap: spacing.sm }}>
        {tier === "FREE" ? (
          <Button
            label={isCurrent ? "You're on Free" : "Continue on Free"}
            variant="secondary"
            fullWidth
            onPress={props.onPickMonthly}
            testID="plans-free-select"
          />
        ) : (
          <>
            <Button
              label={
                monthlyBusy
                  ? "Opening Stripe…"
                  : isCurrent
                    ? "Manage on Stripe →"
                    : `Subscribe monthly · $${monthly.toFixed(2).replace(/\.00$/, "")}/mo`
              }
              fullWidth
              disabled={anyBusy}
              onPress={props.onPickMonthly}
              testID={`plans-${tier.toLowerCase()}-monthly`}
            />
            <Button
              label={
                annualBusy
                  ? "Opening Stripe…"
                  : `Go annual · $${annual.toFixed(2).replace(/\.00$/, "")}/yr`
              }
              variant="secondary"
              fullWidth
              disabled={anyBusy}
              onPress={props.onPickAnnual}
              testID={`plans-${tier.toLowerCase()}-annual`}
            />
          </>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  centered: { flex: 1, alignItems: "center", justifyContent: "center" },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.sm,
    paddingBottom: spacing.md,
  },
  iconBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: "center",
    justifyContent: "center",
  },
  currentPill: {
    marginHorizontal: spacing.lg,
    marginBottom: spacing.md,
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: radius.pill,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
  },
  currentPillText: { color: colors.textSecondary, fontSize: 13 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  grandfatherBanner: {
    marginHorizontal: spacing.lg,
    marginBottom: spacing.lg,
    padding: spacing.lg,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.accentBorder,
    backgroundColor: colors.surface,
    overflow: "hidden",
  },
  grandfatherHeading: {
    ...typography.h3,
    color: colors.textPrimary,
    fontSize: 20,
    lineHeight: 26,
  },
  trackerTitle: { color: colors.textPrimary, fontSize: 14, fontWeight: "700" },
  trackerCount: { color: colors.accent, fontSize: 12, fontWeight: "700", letterSpacing: 1 },
  trackerDesc: { color: colors.textSecondary, fontSize: 13, lineHeight: 18 },
  progressTrack: {
    height: 6,
    backgroundColor: "rgba(255,255,255,0.08)",
    borderRadius: 3,
    marginTop: 8,
    overflow: "hidden",
  },
  progressFill: { height: "100%", borderRadius: 3 },
  cardsColumn: { paddingHorizontal: spacing.lg, gap: spacing.lg },
  card: {
    padding: spacing.lg,
    borderRadius: radius.xl,
    borderWidth: 1.5,
    backgroundColor: colors.surface,
    overflow: "hidden",
  },
  ribbon: {
    alignSelf: "flex-start",
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: radius.pill,
    marginBottom: 10,
  },
  ribbonText: { color: colors.background, fontSize: 11, fontWeight: "800", letterSpacing: 1 },
  perMonth: { color: colors.textSecondary, fontSize: 16, fontWeight: "400" },
  priceStrike: { color: colors.textMuted, fontSize: 12, marginTop: 4, textDecorationLine: "line-through" },
  annualHint: { color: colors.textMuted, fontSize: 13, marginTop: 4 },
  currentBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: radius.pill,
    borderWidth: 1,
  },
  tagline: { color: colors.textSecondary, fontSize: 14, marginTop: 6 },
  grandfatherBlock: {
    marginTop: spacing.md,
    padding: spacing.md,
    borderRadius: radius.md,
    backgroundColor: "rgba(255,255,255,0.03)",
    borderWidth: 1,
    borderColor: colors.border,
  },
  grandfatherRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    paddingVertical: 6,
  },
  gLabel: { color: colors.textPrimary, fontSize: 13, fontWeight: "600" },
  gPrice: { color: colors.textMuted, fontSize: 12, marginTop: 2 },
  remainPill: {
    borderWidth: 1,
    borderColor: colors.accentBorder,
    borderRadius: radius.pill,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  remainText: { color: colors.accent, fontSize: 10, fontWeight: "700", letterSpacing: 0.5 },
  featureRow: { flexDirection: "row", alignItems: "flex-start", gap: 8, paddingVertical: 5 },
  featureText: { color: colors.textPrimary, fontSize: 14, lineHeight: 20, flex: 1 },
  chatRoomRow: { backgroundColor: "rgba(255,255,255,0.02)", paddingHorizontal: 8, borderRadius: 8 },
  modScheduled: { color: colors.textDim, fontSize: 11, fontStyle: "italic", marginTop: 2, letterSpacing: 0.5 },
  footNote: {
    color: colors.textMuted,
    fontSize: 12,
    lineHeight: 18,
    textAlign: "center",
    marginTop: spacing.md,
  },
  lapseBanner: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    marginHorizontal: spacing.lg,
    marginBottom: spacing.md,
    padding: spacing.md,
    borderRadius: radius.md,
    borderWidth: 1,
    backgroundColor: colors.surface,
  },
  lapseText: { flex: 1, fontSize: 13, lineHeight: 18, fontWeight: "600" },
});
