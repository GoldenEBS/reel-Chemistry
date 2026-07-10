import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Dimensions,
  Image,
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { api, Profile } from "../../src/api";
import Button from "../../src/components/Button";
import IntentBadge from "../../src/components/IntentBadge";
import { colors, radius, spacing, typography } from "../../src/theme";

const { width } = Dimensions.get("window");
const GALLERY_W = Math.min(width, 520);

const REPORT_REASONS = [
  "Inappropriate photos",
  "Fake profile",
  "Harassment",
  "Spam or ads",
  "Minor (under 18)",
  "Other",
];

export default function UserProfileView() {
  const router = useRouter();
  const { userId } = useLocalSearchParams<{ userId: string }>();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [photoIdx, setPhotoIdx] = useState(0);
  const [showMenu, setShowMenu] = useState(false);
  const [showReport, setShowReport] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get(`/profile/${userId}`);
        setProfile(data);
      } catch (e) {
        console.error("Profile load failed", e);
      } finally {
        setLoading(false);
      }
    })();
  }, [userId]);

  const handleBlock = async () => {
    if (!profile) return;
    Alert.alert("Block user?", "They won't appear in Discover and can't message you.", [
      { text: "Cancel", style: "cancel" },
      {
        text: "Block",
        style: "destructive",
        onPress: async () => {
          try {
            await api.post("/blocks", { blocked_user_id: profile.user_id });
            setShowMenu(false);
            router.back();
          } catch {
            Alert.alert("Error", "Failed to block user");
          }
        },
      },
    ]);
  };

  const submitReport = async (reason: string) => {
    if (!profile) return;
    try {
      await api.post("/reports", { reported_user_id: profile.user_id, reason });
      setShowReport(false);
      setShowMenu(false);
      Alert.alert("Thank you", "We'll review your report within 24 hours.");
    } catch {
      Alert.alert("Error", "Failed to submit report");
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <ActivityIndicator color={colors.accent} style={{ marginTop: 100 }} />
      </SafeAreaView>
    );
  }

  if (!profile) {
    return (
      <SafeAreaView style={styles.container}>
        <Text style={{ color: colors.textMuted, padding: spacing.lg }}>Profile not found.</Text>
      </SafeAreaView>
    );
  }

  const photos = profile.photos || [];
  const activePhoto = photos[photoIdx];
  const photoUri = activePhoto?.data || activePhoto?.url;

  return (
    <View style={styles.container}>
      <ScrollView contentContainerStyle={{ paddingBottom: 80 }}>
        {/* Hero Photo Gallery */}
        <View style={styles.gallery}>
          {photoUri ? (
            <Image source={{ uri: photoUri }} style={styles.galleryImg} />
          ) : (
            <View style={[styles.galleryImg, { backgroundColor: colors.surface, alignItems: "center", justifyContent: "center" }]}>
              <Ionicons name="person" size={80} color={colors.textDim} />
            </View>
          )}

          {/* Dots */}
          {photos.length > 1 ? (
            <View style={styles.dots}>
              {photos.map((_, i) => (
                <View
                  key={i}
                  style={[styles.dot, i === photoIdx && styles.dotActive]}
                />
              ))}
            </View>
          ) : null}

          {/* Tap zones */}
          <TouchableOpacity
            testID="profile-photo-prev"
            style={styles.tapLeft}
            onPress={() => setPhotoIdx((i) => Math.max(0, i - 1))}
          />
          <TouchableOpacity
            testID="profile-photo-next"
            style={styles.tapRight}
            onPress={() => setPhotoIdx((i) => Math.min(photos.length - 1, i + 1))}
          />

          <SafeAreaView style={styles.topBar} edges={["top"]}>
            <TouchableOpacity
              testID="profile-back-btn"
              onPress={() => router.back()}
              style={styles.topIconBtn}
            >
              <Ionicons name="chevron-back" size={22} color={colors.textPrimary} />
            </TouchableOpacity>
            <TouchableOpacity
              testID="profile-menu-btn"
              onPress={() => setShowMenu(true)}
              style={styles.topIconBtn}
            >
              <Ionicons name="ellipsis-horizontal" size={22} color={colors.textPrimary} />
            </TouchableOpacity>
          </SafeAreaView>
        </View>

        {/* Info */}
        <View style={styles.body}>
          <Text style={styles.name}>
            {profile.name}
            {profile.age ? <Text style={{ fontWeight: "400", color: colors.textSecondary }}>, {profile.age}</Text> : null}
          </Text>
          {profile.genre ? (
            <Text style={{ fontFamily: "Georgia", fontStyle: "italic", color: colors.textMuted, fontSize: 16, marginTop: 2 }}>
              ({profile.genre})
            </Text>
          ) : null}
          {profile.location ? (
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6, marginTop: 4 }}>
              <Ionicons name="location-outline" size={16} color={colors.textMuted} />
              <Text style={{ color: colors.textMuted, fontSize: 15 }}>{profile.location}</Text>
            </View>
          ) : null}

          {profile.bio ? (
            <Text style={[typography.body, { marginTop: spacing.md, color: colors.textPrimary }]}>
              {profile.bio}
            </Text>
          ) : null}

          {profile.roles?.length ? (
            <Section label="Creative roles">
              <View style={styles.pills}>
                {profile.roles.map((r) => (
                  <Pill key={r} label={r} />
                ))}
              </View>
            </Section>
          ) : null}

          {profile.industries?.length ? (
            <Section label="Industries">
              <View style={styles.pills}>
                {profile.industries.map((r) => (
                  <Pill key={r} label={r} muted />
                ))}
              </View>
            </Section>
          ) : null}

          <Section label="Lifestyle">
            <View style={{ gap: 10 }}>
              <IntentBadge intent={profile.connection_intent} size="md" />
              {profile.work_style ? <InfoRow icon="briefcase-outline" text={profile.work_style} /> : null}
              {profile.travel_frequency ? <InfoRow icon="airplane-outline" text={`Travel · ${profile.travel_frequency}`} /> : null}
              {profile.dating_seriousness?.length ? (
                <InfoRow icon="heart-outline" text={`Looking for · ${profile.dating_seriousness.join(", ")}`} />
              ) : null}
              {profile.currently_working_on ? (
                <InfoRow icon="film-outline" text={`Currently · ${profile.currently_working_on}`} />
              ) : null}
            </View>
          </Section>

          {profile.prompt_answers?.length ? (
            <Section label="In their words">
              <View style={{ gap: spacing.md }}>
                {profile.prompt_answers.map((p) => (
                  <View key={p.prompt_id} style={styles.promptCard}>
                    <Text style={styles.promptQ}>{p.question}</Text>
                    <Text style={styles.promptA}>{p.answer}</Text>
                  </View>
                ))}
              </View>
            </Section>
          ) : null}

          {profile.portfolio_url ? (
            <Section label="Portfolio">
              <Text style={[typography.body, { color: colors.accent }]}>{profile.portfolio_url}</Text>
            </Section>
          ) : null}
        </View>
      </ScrollView>

      {/* Menu */}
      <Modal visible={showMenu} transparent animationType="fade" onRequestClose={() => setShowMenu(false)}>
        <TouchableOpacity
          style={styles.modalBackdrop}
          activeOpacity={1}
          onPress={() => setShowMenu(false)}
        >
          <View style={styles.menu}>
            <TouchableOpacity
              testID="profile-report-btn"
              onPress={() => {
                setShowMenu(false);
                setShowReport(true);
              }}
              style={styles.menuItem}
            >
              <Ionicons name="flag-outline" size={20} color={colors.textPrimary} />
              <Text style={styles.menuItemText}>Report user</Text>
            </TouchableOpacity>
            <View style={{ height: 1, backgroundColor: colors.border }} />
            <TouchableOpacity
              testID="profile-block-btn"
              onPress={handleBlock}
              style={styles.menuItem}
            >
              <Ionicons name="ban-outline" size={20} color={colors.danger} />
              <Text style={[styles.menuItemText, { color: colors.danger }]}>Block user</Text>
            </TouchableOpacity>
          </View>
        </TouchableOpacity>
      </Modal>

      {/* Report */}
      <Modal visible={showReport} transparent animationType="slide" onRequestClose={() => setShowReport(false)}>
        <View style={styles.reportBackdrop}>
          <View style={styles.reportSheet}>
            <View style={styles.sheetHandle} />
            <View style={{ padding: spacing.lg }}>
              <Text style={[typography.label, { color: colors.accent }]}>REPORT</Text>
              <Text style={[typography.h2, { marginTop: 4 }]}>What's happening?</Text>
              <View style={{ height: spacing.md }} />
              {REPORT_REASONS.map((r) => (
                <TouchableOpacity
                  key={r}
                  testID={`report-reason-${r.toLowerCase().replace(/\s|\(|\)/g, "-")}`}
                  onPress={() => submitReport(r)}
                  style={styles.reportItem}
                >
                  <Text style={{ color: colors.textPrimary, fontSize: 16 }}>{r}</Text>
                  <Ionicons name="chevron-forward" size={18} color={colors.textMuted} />
                </TouchableOpacity>
              ))}
              <View style={{ height: spacing.md }} />
              <Button label="Cancel" variant="ghost" onPress={() => setShowReport(false)} fullWidth />
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

function Section({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <View style={{ marginTop: spacing.xl }}>
      <Text style={typography.label}>{label}</Text>
      <View style={{ height: spacing.sm }} />
      {children}
    </View>
  );
}

function Pill({ label, muted }: { label: string; muted?: boolean }) {
  return (
    <View
      style={[
        styles.pill,
        muted
          ? { borderColor: colors.border, backgroundColor: "transparent" }
          : { borderColor: colors.accentBorder, backgroundColor: colors.accentSoft },
      ]}
    >
      <Text
        style={{
          fontSize: 13,
          fontWeight: "500",
          color: muted ? colors.textSecondary : colors.accent,
        }}
      >
        {label}
      </Text>
    </View>
  );
}

function InfoRow({ icon, text }: { icon: any; text: string }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
      <Ionicons name={icon} size={18} color={colors.textMuted} />
      <Text style={{ color: colors.textPrimary, fontSize: 15 }}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  gallery: { width: "100%", height: GALLERY_W * 1.15, position: "relative" },
  galleryImg: { width: "100%", height: "100%" },
  topBar: {
    position: "absolute",
    top: 0,
    left: 0,
    right: 0,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: spacing.md,
    paddingTop: spacing.sm,
  },
  topIconBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "rgba(0,0,0,0.45)",
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.15)",
  },
  tapLeft: { position: "absolute", top: 60, bottom: 60, left: 0, width: "40%" },
  tapRight: { position: "absolute", top: 60, bottom: 60, right: 0, width: "40%" },
  dots: {
    position: "absolute",
    top: 12,
    left: 0,
    right: 0,
    flexDirection: "row",
    justifyContent: "center",
    gap: 4,
    paddingHorizontal: 60,
  },
  dot: { flex: 1, height: 3, backgroundColor: "rgba(255,255,255,0.25)", borderRadius: 2, maxWidth: 80 },
  dotActive: { backgroundColor: colors.textPrimary },
  body: { padding: spacing.lg, maxWidth: 560, width: "100%", alignSelf: "center" },
  name: { ...typography.h1, fontSize: 36, lineHeight: 40 },
  pills: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  pill: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: radius.pill,
    borderWidth: 1,
  },
  promptCard: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  promptQ: {
    fontFamily: "Georgia",
    fontStyle: "italic",
    color: colors.textMuted,
    fontSize: 14,
    marginBottom: 6,
  },
  promptA: { color: colors.textPrimary, fontSize: 17, lineHeight: 24 },
  modalBackdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.6)",
    justifyContent: "flex-start",
    paddingTop: 80,
    alignItems: "flex-end",
    paddingRight: spacing.md,
  },
  menu: {
    backgroundColor: colors.surfaceElevated,
    borderRadius: radius.lg,
    minWidth: 220,
    borderWidth: 1,
    borderColor: colors.border,
    overflow: "hidden",
  },
  menuItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    padding: spacing.md,
  },
  menuItemText: { color: colors.textPrimary, fontSize: 16 },
  reportBackdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.7)", justifyContent: "flex-end" },
  reportSheet: {
    backgroundColor: colors.surface,
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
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
  reportItem: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
});
