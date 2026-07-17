import React, { useCallback, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Image,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter, useFocusEffect } from "expo-router";
import ReelAiFab from "../../src/components/ReelAiFab";
import { Ionicons } from "@expo/vector-icons";
import { formatDistanceToNow } from "date-fns";
import { api, MatchSummary } from "../../src/api";
import IntentBadge from "../../src/components/IntentBadge";
import { colors, radius, spacing, typography } from "../../src/theme";

export default function Matches() {
  const router = useRouter();
  const [matches, setMatches] = useState<MatchSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useFocusEffect(
    useCallback(() => {
      (async () => {
        setLoading(true);
        try {
          const { data } = await api.get("/matches");
          setMatches(data);
        } catch (e) {
          console.error("Matches load failed", e);
        } finally {
          setLoading(false);
        }
      })();
    }, [])
  );

  const renderItem = ({ item }: { item: MatchSummary }) => {
    const photo = item.other_user.photos?.[0]?.data || item.other_user.photos?.[0]?.url;
    return (
      <TouchableOpacity
        testID={`match-row-${item.match_id}`}
        onPress={() => router.push(`/chat/${item.match_id}`)}
        style={styles.row}
        activeOpacity={0.75}
      >
        <View style={styles.avatarWrap}>
          {photo ? (
            <Image source={{ uri: photo }} style={styles.avatar} />
          ) : (
            <View style={[styles.avatar, { backgroundColor: colors.surface, alignItems: "center", justifyContent: "center" }]}>
              <Ionicons name="person" size={24} color={colors.textDim} />
            </View>
          )}
        </View>
        <View style={{ flex: 1 }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <Text style={styles.name}>{item.other_user.name}</Text>
            {item.other_user.age ? <Text style={styles.age}>· {item.other_user.age}</Text> : null}
            <IntentBadge intent={item.other_user.connection_intent} />
          </View>
          <Text style={styles.preview} numberOfLines={1}>
            {item.last_message
              ? item.last_message.message_text
              : `You matched — ${(item.other_user.roles || []).slice(0, 2).join(", ")}`}
          </Text>
        </View>
        <Text style={styles.time}>
          {item.last_message
            ? formatDistanceToNow(new Date(item.last_message.created_at), { addSuffix: false })
            : formatDistanceToNow(new Date(item.matched_at), { addSuffix: false })}
        </Text>
      </TouchableOpacity>
    );
  };

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <View style={styles.header}>
        <Text style={[typography.label, { color: colors.accent }]}>REHEARSAL</Text>
        <Text style={typography.h2}>Your scenes</Text>
      </View>

      {loading ? (
        <View style={styles.centered}>
          <ActivityIndicator color={colors.accent} />
        </View>
      ) : matches.length === 0 ? (
        <View style={styles.centered}>
          <Ionicons name="heart-outline" size={52} color={colors.textMuted} />
          <Text style={[typography.h3, { marginTop: spacing.md }]}>No matches yet.</Text>
          <Text style={[typography.body, { color: colors.textMuted, textAlign: "center", maxWidth: 320 }]}>
            Keep exploring Discover — the right collaborator is out there.
          </Text>
        </View>
      ) : (
        <FlatList
          data={matches}
          keyExtractor={(m) => m.match_id}
          renderItem={renderItem}
          contentContainerStyle={{ paddingBottom: 120 }}
          ItemSeparatorComponent={() => <View style={styles.separator} />}
        />
      )}
      <ReelAiFab onPress={() => router.push("/reel-ai")} bottom={92} />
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
  centered: { flex: 1, alignItems: "center", justifyContent: "center", padding: spacing.xl, gap: spacing.sm },
  row: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    gap: spacing.md,
  },
  avatarWrap: { width: 60, height: 60, borderRadius: 30, overflow: "hidden" },
  avatar: { width: 60, height: 60, borderRadius: 30 },
  name: { ...typography.bodyLarge, fontWeight: "600", color: colors.textPrimary },
  age: { color: colors.textMuted, fontSize: 15 },
  preview: { color: colors.textMuted, marginTop: 3, fontSize: 14 },
  time: { color: colors.textDim, fontSize: 12 },
  separator: { height: 1, backgroundColor: colors.border, marginHorizontal: spacing.lg },
});
