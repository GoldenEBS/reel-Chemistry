import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter, useFocusEffect } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { api, Profile } from "../../src/api";
import Chip from "../../src/components/Chip";
import Button from "../../src/components/Button";
import { colors, radius, spacing, typography } from "../../src/theme";
import { CONNECTION_INTENTS, DATING_SERIOUSNESS, needsSeriousness } from "../../src/intents";
import IntentBadge from "../../src/components/IntentBadge";
import ReelAiFab from "../../src/components/ReelAiFab";

type FilterState = {
  min_age?: number;
  max_age?: number;
  roles: string[];
  industries: string[];
  connection_intent?: string;
  dating_seriousness: string[];
  include_all_intents?: boolean; // session-only bypass of the "like tag" default filter
};

export default function Discover() {
  const router = useRouter();
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [loading, setLoading] = useState(true);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [showFilters, setShowFilters] = useState(false);
  const [showMatch, setShowMatch] = useState<{ match_id: string; other: Profile } | null>(null);
  const [showFull, setShowFull] = useState<{ target: Profile; callbacks: any[] } | null>(null);
  const [myIntent, setMyIntent] = useState<string | undefined>(undefined);
  const [myLockUntil, setMyLockUntil] = useState<string | null>(null);
  const [roles, setRoles] = useState<{ id: string; name: string }[]>([]);
  const [industries, setIndustries] = useState<{ id: string; name: string }[]>([]);
  const [filters, setFilters] = useState<FilterState>({ roles: [], industries: [], dating_seriousness: [] });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params: Record<string, any> = { limit: 20 };
      if (filters.min_age) params.min_age = filters.min_age;
      if (filters.max_age) params.max_age = filters.max_age;
      if (filters.roles.length) params.roles = filters.roles.join(",");
      if (filters.industries.length) params.industries = filters.industries.join(",");
      if (filters.connection_intent) params.connection_intent = filters.connection_intent;
      if (filters.include_all_intents) params.include_all_intents = true;
      if (needsSeriousness(filters.connection_intent) && filters.dating_seriousness.length) {
        params.dating_seriousness = filters.dating_seriousness.join(",");
      }
      const { data } = await api.get("/discover", { params });
      setProfiles(data);
      setCurrentIdx(0);
    } catch (e) {
      console.error("Discover load failed", e);
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    (async () => {
      const [r, i, mp] = await Promise.all([
        api.get("/roles"),
        api.get("/industries"),
        api.get("/profile/me").catch(() => null),
      ]);
      setRoles(r.data);
      setIndustries(i.data);
      if (mp && (mp as any).data) {
        setMyIntent((mp as any).data.connection_intent);
        setMyLockUntil((mp as any).data.intent_locked_until || null);
      }
    })();
  }, []);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  // Reload whenever filters change while we're on-screen (useFocusEffect only
  // fires on tab-focus, not on internal state changes).
  useEffect(() => {
    load();
  }, [load]);

  const current = profiles[currentIdx];

  const performLike = async (target: Profile, onMatchCreated?: (matchId: string) => void) => {
    try {
      const { data } = await api.post("/likes", { liked_user_id: target.user_id });
      if (data.is_match) {
        if (onMatchCreated) onMatchCreated(data.match_id);
        else setShowMatch({ match_id: data.match_id, other: target });
      }
      return { ok: true };
    } catch (e: any) {
      const detail = e?.response?.data?.detail || "";
      if (e?.response?.status === 400 && detail.toLowerCase().includes("full")) {
        // Fetch current Call Sheet so user can pick someone to replace
        try {
          const { data: cbs } = await api.get("/callbacks");
          setShowFull({ target, callbacks: cbs });
        } catch {
          Alert.alert("Call Sheet full", detail);
        }
        return { ok: false, full: true };
      }
      console.error("Like failed", e);
      return { ok: false };
    }
  };

  const handleLike = async () => {
    if (!current) return;
    const target = current;
    setCurrentIdx((i) => i + 1);
    const res = await performLike(target);
    if (res && !res.ok && res.full) {
      // Undo the index advance so if user cancels the replace modal, they can try again later
      setCurrentIdx((i) => Math.max(0, i - 1));
    }
  };

  const replaceWith = async (oldUserId: string) => {
    if (!showFull) return;
    const target = showFull.target;
    try {
      await api.delete(`/callbacks/${oldUserId}`);
      const res = await performLike(target);
      setShowFull(null);
      if (res.ok) {
        // Move past the target now that it succeeded
        setCurrentIdx((i) => Math.min(profiles.length, i + 1));
      }
    } catch (e: any) {
      Alert.alert("Couldn't replace", e?.response?.data?.detail || "Try again.");
    }
  };

  const handlePass = async () => {
    if (!current) return;
    const target = current;
    setCurrentIdx((i) => i + 1);
    try {
      await api.post("/passes", { liked_user_id: target.user_id });
    } catch (e) {
      console.error("Pass failed", e);
    }
  };

  const photoUri =
    current?.photos?.[0]?.data || current?.photos?.[0]?.url || undefined;

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      {/* Header */}
      <View style={styles.header}>
        <View>
          <Text style={[typography.label, { color: colors.accent }]}>REEL · CONNECTION</Text>
          <Text style={typography.h2}>The Agency</Text>
        </View>
        <TouchableOpacity
          testID="discover-filters-btn"
          onPress={() => setShowFilters(true)}
          style={styles.iconBtn}
        >
          <Ionicons name="options-outline" size={22} color={colors.textPrimary} />
        </TouchableOpacity>
      </View>

      {loading ? (
        <View style={styles.centered}>
          <ActivityIndicator color={colors.accent} />
        </View>
      ) : !current ? (
        <EndOfFeedCTA
          myIntent={myIntent}
          isLocked={!!(myLockUntil && new Date(myLockUntil).getTime() > Date.now())}
          lockedUntil={myLockUntil}
          usedBypass={!!filters.include_all_intents}
          onSwitchIntent={async (id) => {
            try {
              const { data } = await api.patch("/profile/intent", {
                connection_intent: id,
                confirmed: true,
              });
              setMyIntent(data.connection_intent);
              setMyLockUntil(data.intent_locked_until || null);
              setFilters({ ...filters, connection_intent: undefined, include_all_intents: false, dating_seriousness: [] });
              await load();
            } catch (e: any) {
              const detail = e?.response?.data?.detail;
              const msg = typeof detail === "string" ? detail : detail?.message || "Try again.";
              Alert.alert("Couldn't switch intent", msg);
            }
          }}
          onSeeEveryone={() => {
            setFilters({ ...filters, include_all_intents: true, connection_intent: undefined });
            // load() runs via effect since filters changed
          }}
          onGoToProfile={() => router.push("/(tabs)/me")}
          onRefresh={load}
        />
      ) : (
        <View style={styles.cardWrap}>
          <Pressable
            testID="discover-card-open-profile"
            onPress={() => router.push(`/user/${current.user_id}`)}
            style={styles.card}
          >
            {photoUri ? (
              <Image source={{ uri: photoUri }} style={styles.cardImg} />
            ) : (
              <View style={[styles.cardImg, { backgroundColor: colors.surface, alignItems: "center", justifyContent: "center" }]}>
                <Ionicons name="person" size={80} color={colors.textDim} />
              </View>
            )}
            <LinearGradient
              colors={["transparent", "rgba(10,10,11,0.2)", "rgba(10,10,11,0.95)"]}
              style={styles.gradient}
            />
            <View style={styles.cardContent}>
              <IntentBadge intent={current.connection_intent} />
              <View style={{ flexDirection: "row", alignItems: "flex-end", gap: spacing.sm, flexWrap: "wrap" }}>
                <Text style={styles.cardName}>
                  {current.name}
                  {current.age ? <Text style={styles.cardAge}>, {current.age}</Text> : null}
                </Text>
                {current.genre ? <Text style={styles.cardGenre}>({current.genre})</Text> : null}
              </View>
              {current.location ? (
                <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                  <Ionicons name="location-outline" size={14} color={colors.textSecondary} />
                  <Text style={styles.cardMeta}>{current.location}</Text>
                </View>
              ) : null}
              <View style={styles.cardChips}>
                {current.roles?.slice(0, 3).map((r) => (
                  <View key={r} style={styles.cardChip}>
                    <Text style={styles.cardChipText}>{r}</Text>
                  </View>
                ))}
              </View>
              {current.bio ? (
                <Text style={styles.cardBio} numberOfLines={2}>
                  {current.bio}
                </Text>
              ) : null}
              <View style={styles.tapHint}>
                <Ionicons name="chevron-up" size={14} color={colors.textMuted} />
                <Text style={{ color: colors.textMuted, fontSize: 12, letterSpacing: 1 }}>TAP TO VIEW FULL PROFILE</Text>
              </View>
            </View>
          </Pressable>

          <View style={styles.actions}>
            <TouchableOpacity
              testID="agency-cut-btn"
              onPress={handlePass}
              style={[styles.actionBtn, styles.passBtn]}
              activeOpacity={0.8}
            >
              <Ionicons name="close" size={26} color={colors.textPrimary} />
              <Text style={styles.actionLabel}>CUT</Text>
            </TouchableOpacity>
            <TouchableOpacity
              testID="agency-callback-btn"
              onPress={handleLike}
              style={[styles.actionBtn, styles.likeBtn]}
              activeOpacity={0.8}
            >
              <Ionicons name="bookmark" size={22} color={colors.background} />
              <Text style={[styles.actionLabel, { color: colors.background }]}>CALL BACK</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}

      {/* Filters modal */}
      <Modal visible={showFilters} animationType="slide" transparent onRequestClose={() => setShowFilters(false)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalSheet}>
            <View style={styles.sheetHandle} />
            <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: spacing.xxl }}>
              <Text style={[typography.label, { color: colors.accent }]}>REFINE</Text>
              <Text style={[typography.h2, { marginTop: 4 }]}>Filters</Text>

              <View style={{ height: spacing.lg }} />
              <Text style={typography.label}>Age Range</Text>
              <View style={{ flexDirection: "row", gap: spacing.md, marginTop: spacing.sm }}>
                <AgeField
                  label="Min"
                  value={filters.min_age}
                  onChange={(v) => setFilters({ ...filters, min_age: v })}
                />
                <AgeField
                  label="Max"
                  value={filters.max_age}
                  onChange={(v) => setFilters({ ...filters, max_age: v })}
                />
              </View>

              <View style={{ height: spacing.lg }} />
              <Text style={typography.label}>Roles</Text>
              <View style={styles.chipWrap}>
                {roles.map((r) => (
                  <Chip
                    key={r.id}
                    label={r.name}
                    testID={`filter-role-${r.name.toLowerCase().replace(/\s/g, "-")}`}
                    selected={filters.roles.includes(r.name)}
                    onPress={() =>
                      setFilters({
                        ...filters,
                        roles: filters.roles.includes(r.name)
                          ? filters.roles.filter((x) => x !== r.name)
                          : [...filters.roles, r.name],
                      })
                    }
                  />
                ))}
              </View>

              <View style={{ height: spacing.lg }} />
              <Text style={typography.label}>Industries</Text>
              <View style={styles.chipWrap}>
                {industries.map((r) => (
                  <Chip
                    key={r.id}
                    label={r.name}
                    testID={`filter-industry-${r.name.toLowerCase().replace(/\s|\//g, "-")}`}
                    selected={filters.industries.includes(r.name)}
                    onPress={() =>
                      setFilters({
                        ...filters,
                        industries: filters.industries.includes(r.name)
                          ? filters.industries.filter((x) => x !== r.name)
                          : [...filters.industries, r.name],
                      })
                    }
                  />
                ))}
              </View>

              <View style={{ height: spacing.lg }} />
              <Text style={typography.label}>Connection Intent</Text>
              <View style={styles.chipWrap}>
                {CONNECTION_INTENTS.map((ci) => {
                  const selected = filters.connection_intent === ci.id;
                  return (
                    <TouchableOpacity
                      key={ci.id}
                      testID={`filter-intent-${ci.id}`}
                      onPress={() =>
                        setFilters({
                          ...filters,
                          connection_intent: selected ? undefined : ci.id,
                          dating_seriousness: [],
                        })
                      }
                      style={[
                        styles.intentChip,
                        { borderColor: selected ? ci.color : colors.border },
                        selected && { backgroundColor: `${ci.color}26` },
                      ]}
                    >
                      <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: ci.color }} />
                      <Text style={{ color: selected ? ci.color : colors.textSecondary, fontSize: 13, fontWeight: "600" }}>
                        {ci.label}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>

              {needsSeriousness(filters.connection_intent) ? (
                <>
                  <View style={{ height: spacing.lg }} />
                  <Text style={typography.label}>Looking For</Text>
                  <View style={styles.chipWrap}>
                    {DATING_SERIOUSNESS.map((i) => (
                      <Chip
                        key={i}
                        label={i}
                        testID={`filter-seriousness-${i.toLowerCase().replace(/\s/g, "-")}`}
                        selected={filters.dating_seriousness.includes(i)}
                        onPress={() =>
                          setFilters({
                            ...filters,
                            dating_seriousness: filters.dating_seriousness.includes(i)
                              ? filters.dating_seriousness.filter((x) => x !== i)
                              : [...filters.dating_seriousness, i],
                          })
                        }
                      />
                    ))}
                  </View>
                </>
              ) : null}

              <View style={{ height: spacing.xl }} />
              <Button
                label="Apply filters"
                testID="filter-apply-btn"
                onPress={() => {
                  setShowFilters(false);
                  load();
                }}
                fullWidth
              />
              <View style={{ height: spacing.sm }} />
              <Button
                label="Clear"
                variant="ghost"
                testID="filter-clear-btn"
                onPress={() => setFilters({ roles: [], industries: [], dating_seriousness: [] })}
                fullWidth
              />
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* Call Sheet FULL replacement modal */}
      <Modal visible={!!showFull} transparent animationType="slide" onRequestClose={() => setShowFull(null)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalSheet}>
            <View style={styles.sheetHandle} />
            <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: spacing.xxl }}>
              <Text style={[typography.label, { color: colors.accent }]}>CALL SHEET FULL</Text>
              <Text style={[typography.h2, { marginTop: 4 }]}>Your Call Sheet has 10 people.</Text>
              <Text style={[typography.body, { color: colors.textMuted, marginTop: 6 }]}>
                Pick someone to remove so you can add {showFull?.target?.name || "this profile"}.
              </Text>
              <View style={{ height: spacing.md }} />
              {(showFull?.callbacks || []).map((cb: any) => {
                const ph = cb.photos?.[0]?.data || cb.photos?.[0]?.url;
                return (
                  <TouchableOpacity
                    key={cb.user_id}
                    testID={`replace-candidate-${cb.user_id}`}
                    onPress={() =>
                      Alert.alert(
                        "Replace?",
                        `Remove ${cb.name} and add ${showFull?.target?.name || "new profile"} to your Call Sheet?`,
                        [
                          { text: "Cancel", style: "cancel" },
                          { text: "Replace", style: "destructive", onPress: () => replaceWith(cb.user_id) },
                        ]
                      )
                    }
                    style={styles.replaceRow}
                  >
                    {ph ? (
                      <Image source={{ uri: ph }} style={styles.replaceAvatar} />
                    ) : (
                      <View style={[styles.replaceAvatar, { backgroundColor: colors.surface }]} />
                    )}
                    <View style={{ flex: 1 }}>
                      <Text style={{ color: colors.textPrimary, fontSize: 16, fontWeight: "600" }}>
                        {cb.name}
                        {cb.age ? <Text style={{ color: colors.textMuted, fontWeight: "400" }}>, {cb.age}</Text> : null}
                      </Text>
                      <Text style={{ color: colors.textMuted, fontSize: 13, marginTop: 2 }} numberOfLines={1}>
                        {(cb.roles || []).slice(0, 2).join(" · ")}
                      </Text>
                    </View>
                    <Ionicons name="swap-horizontal" size={20} color={colors.accent} />
                  </TouchableOpacity>
                );
              })}
              <View style={{ height: spacing.md }} />
              <Button
                label="Cancel — keep my list"
                variant="ghost"
                testID="replace-cancel-btn"
                onPress={() => setShowFull(null)}
                fullWidth
              />
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* Match celebration */}
      <Modal visible={!!showMatch} transparent animationType="fade" onRequestClose={() => setShowMatch(null)}>
        <View style={styles.matchBackdrop}>
          <View style={styles.matchContent}>
            <Text style={[typography.label, { color: colors.accent, textAlign: "center" }]}>A MATCH</Text>
            <Text style={[typography.display, { fontSize: 56, textAlign: "center", marginTop: 8 }]}>
              {`Cut.\nIt's a match.`}
            </Text>
            <Text style={[typography.body, { textAlign: "center", marginTop: spacing.md, color: colors.textMuted }]}>
              You and {showMatch?.other.name} both said yes.
            </Text>
            <View style={{ height: spacing.xl }} />
            <Button
              testID="match-message-btn"
              label="Send a message"
              onPress={() => {
                const m = showMatch;
                setShowMatch(null);
                if (m) router.push(`/chat/${m.match_id}`);
              }}
              fullWidth
            />
            <View style={{ height: spacing.sm }} />
            <Button
              testID="match-keep-swiping-btn"
              label="Keep discovering"
              variant="ghost"
              onPress={() => setShowMatch(null)}
              fullWidth
            />
          </View>
        </View>
      </Modal>
      <ReelAiFab onPress={() => router.push("/reel-ai")} bottom={92} />
    </SafeAreaView>
  );
}

function EndOfFeedCTA({
  myIntent,
  isLocked,
  lockedUntil,
  usedBypass,
  onSwitchIntent,
  onSeeEveryone,
  onGoToProfile,
  onRefresh,
}: {
  myIntent?: string;
  isLocked: boolean;
  lockedUntil?: string | null;
  usedBypass: boolean;
  onSwitchIntent: (id: string) => void;
  onSeeEveryone: () => void;
  onGoToProfile: () => void;
  onRefresh: () => void;
}) {
  const others = CONNECTION_INTENTS.filter((ci) => ci.id !== myIntent);
  const daysLeft =
    lockedUntil && new Date(lockedUntil).getTime() > Date.now()
      ? Math.max(1, Math.ceil((new Date(lockedUntil).getTime() - Date.now()) / (1000 * 60 * 60 * 24)))
      : 0;

  return (
    <ScrollView
      contentContainerStyle={{ padding: spacing.lg, paddingBottom: 140, alignItems: "stretch" }}
      showsVerticalScrollIndicator={false}
    >
      <View style={{ alignItems: "center", marginTop: spacing.lg, gap: spacing.sm }}>
        <Ionicons name="film-outline" size={54} color={colors.textMuted} />
        <Text style={[typography.h2, { textAlign: "center" }]}>{`That's everyone here.`}</Text>
        <Text style={[typography.body, { color: colors.textMuted, textAlign: "center", maxWidth: 340 }]}>
          {usedBypass
            ? `You've viewed every profile in your area, across all intents.`
            : `You've seen everyone matching your like tag. Open up your view to keep meeting people.`}
        </Text>
      </View>

      <View style={{ height: spacing.xl }} />

      {/* Intent switcher */}
      <Text style={[typography.label, { color: colors.accent }]}>SWITCH YOUR INTENT</Text>
      <Text style={{ color: colors.textMuted, fontSize: 13, marginTop: 4 }}>
        {isLocked
          ? `You changed intents recently — locked for ${daysLeft} more day${daysLeft !== 1 ? "s" : ""}.`
          : `New intent → new feed. Locks for 7 days once you switch.`}
      </Text>

      <View style={{ gap: spacing.sm, marginTop: spacing.md }}>
        {others.map((ci) => (
          <TouchableOpacity
            key={ci.id}
            testID={`endfeed-switch-${ci.id}`}
            disabled={isLocked}
            activeOpacity={isLocked ? 1 : 0.85}
            onPress={() => {
              const doSwitch = () => onSwitchIntent(ci.id);
              const msg = `Change your intent to "${ci.label}"? Your profile will be discoverable by that group and locked for 7 days.`;
              if (Platform.OS === "web") {
                if (window.confirm(msg)) doSwitch();
              } else {
                Alert.alert("Switch intent?", msg, [
                  { text: "Cancel", style: "cancel" },
                  { text: "Switch", onPress: doSwitch },
                ]);
              }
            }}
            style={[
              styles.intentSwitchRow,
              { borderColor: ci.color + "88" },
              isLocked && { opacity: 0.4 },
            ]}
          >
            <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: ci.color }} />
            <View style={{ flex: 1 }}>
              <Text style={{ color: colors.textPrimary, fontSize: 15, fontWeight: "700" }}>
                {ci.label}
              </Text>
              <Text style={{ color: colors.textMuted, fontSize: 12, marginTop: 2 }}>
                {ci.description}
              </Text>
            </View>
            <Ionicons name="arrow-forward" size={18} color={ci.color} />
          </TouchableOpacity>
        ))}
      </View>

      <View style={{ height: spacing.xl }} />

      {/* Secondary options */}
      {!usedBypass ? (
        <Button
          label="See everyone (this session)"
          variant="secondary"
          fullWidth
          testID="endfeed-see-everyone"
          onPress={onSeeEveryone}
        />
      ) : null}
      <View style={{ height: spacing.sm }} />
      <Button
        label="No thanks — take me to my profile"
        variant="ghost"
        fullWidth
        testID="endfeed-goto-profile"
        onPress={onGoToProfile}
      />
      <View style={{ height: spacing.sm }} />
      <Button
        label="Refresh feed"
        variant="ghost"
        fullWidth
        testID="endfeed-refresh"
        onPress={onRefresh}
      />
    </ScrollView>
  );
}

function AgeField({ label, value, onChange }: { label: string; value?: number; onChange: (n?: number) => void }) {  return (
    <View style={{ flex: 1 }}>
      <Text style={[typography.caption, { marginBottom: 6 }]}>{label}</Text>
      <View style={styles.ageField}>
        <TouchableOpacity
          testID={`filter-age-${label.toLowerCase()}-dec`}
          onPress={() => onChange(value ? Math.max(18, value - 1) : 18)}
          style={styles.ageBtn}
        >
          <Ionicons name="remove" size={18} color={colors.textPrimary} />
        </TouchableOpacity>
        <Text style={{ color: colors.textPrimary, fontSize: 18, minWidth: 30, textAlign: "center" }}>
          {value ?? "—"}
        </Text>
        <TouchableOpacity
          testID={`filter-age-${label.toLowerCase()}-inc`}
          onPress={() => onChange(value ? Math.min(99, value + 1) : 25)}
          style={styles.ageBtn}
        >
          <Ionicons name="add" size={18} color={colors.textPrimary} />
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  header: {
    flexDirection: "row",
    alignItems: "flex-end",
    justifyContent: "space-between",
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.sm,
    paddingBottom: spacing.md,
  },
  iconBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: "center",
    justifyContent: "center",
  },
  centered: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: spacing.xl,
    gap: spacing.sm,
  },
  cardWrap: {
    flex: 1,
    paddingHorizontal: spacing.lg,
    paddingBottom: 100,
    gap: spacing.md,
    maxWidth: 520,
    width: "100%",
    alignSelf: "center",
  },
  card: {
    flex: 1,
    borderRadius: radius.xl,
    overflow: "hidden",
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
  },
  cardImg: { width: "100%", height: "100%" },
  gradient: { ...StyleSheet.absoluteFillObject },
  cardContent: {
    position: "absolute",
    bottom: 0,
    left: 0,
    right: 0,
    padding: spacing.lg,
    gap: 8,
  },
  cardName: { ...typography.h1, fontSize: 34, lineHeight: 38, color: colors.textPrimary },
  cardAge: { ...typography.h1, fontSize: 26, color: colors.textSecondary, fontWeight: "400" },
  cardGenre: {
    fontFamily: "Georgia",
    fontStyle: "italic",
    color: colors.textMuted,
    fontSize: 16,
    fontWeight: "300",
  },
  cardMeta: { color: colors.textSecondary, fontSize: 14 },
  cardChips: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 6 },
  cardChip: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radius.pill,
    backgroundColor: "rgba(255,255,255,0.1)",
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.15)",
  },
  cardChipText: { color: colors.textPrimary, fontSize: 12, fontWeight: "500" },
  cardBio: { color: colors.textSecondary, fontSize: 14, marginTop: 6, lineHeight: 20 },
  tapHint: { flexDirection: "row", alignItems: "center", gap: 4, marginTop: 8, opacity: 0.8 },
  actions: {
    flexDirection: "row",
    justifyContent: "center",
    alignItems: "center",
    gap: spacing.xl,
    paddingTop: spacing.md,
  },
  actionBtn: {
    paddingHorizontal: spacing.lg,
    height: 56,
    borderRadius: 28,
    alignItems: "center",
    justifyContent: "center",
    flexDirection: "row",
    gap: 8,
    minWidth: 140,
  },
  actionLabel: { fontSize: 13, fontWeight: "700", letterSpacing: 1.2, color: colors.textPrimary },
  passBtn: {
    backgroundColor: "rgba(255,255,255,0.08)",
    borderWidth: 1,
    borderColor: colors.borderStrong,
  },
  likeBtn: {
    backgroundColor: colors.accent,
  },
  modalBackdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.7)", justifyContent: "flex-end" },
  modalSheet: {
    backgroundColor: colors.surface,
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
    maxHeight: "85%",
    borderTopWidth: 1,
    borderLeftWidth: 1,
    borderRightWidth: 1,
    borderColor: colors.border,
  },
  sheetHandle: {
    width: 40,
    height: 4,
    borderRadius: 2,
    backgroundColor: colors.borderStrong,
    alignSelf: "center",
    marginTop: 10,
  },
  chipWrap: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm, marginTop: spacing.sm },
  intentChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: radius.pill,
    borderWidth: 1.5,
    backgroundColor: colors.background,
  },
  ageField: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: colors.background,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.sm,
    paddingVertical: 10,
  },
  ageBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.surfaceElevated,
  },
  matchBackdrop: {
    flex: 1,
    backgroundColor: "rgba(10,10,11,0.95)",
    alignItems: "center",
    justifyContent: "center",
    padding: spacing.lg,
  },
  matchContent: {
    width: "100%",
    maxWidth: 460,
  },
  replaceRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  replaceAvatar: { width: 50, height: 50, borderRadius: 25 },
  intentSwitchRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingHorizontal: 14,
    paddingVertical: 14,
    borderRadius: radius.md,
    borderWidth: 1.5,
    backgroundColor: colors.surface,
  },
});
