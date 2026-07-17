import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Image,
  KeyboardAvoidingView,
  Platform,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { formatDistanceToNow } from "date-fns";
import { api, Message, MatchSummary } from "../../src/api";
import IntentBadge from "../../src/components/IntentBadge";
import { useAuth } from "../../src/auth";
import { colors, radius, spacing, typography } from "../../src/theme";

export default function ChatScreen() {
  const router = useRouter();
  const { matchId } = useLocalSearchParams<{ matchId: string }>();
  const { user } = useAuth();
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(true);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [match, setMatch] = useState<MatchSummary | null>(null);
  const [icebreakers, setIcebreakers] = useState<string[] | null>(null);
  const listRef = useRef<FlatList>(null);

  const loadMessages = useCallback(async () => {
    if (!matchId) return;
    try {
      const { data } = await api.get(`/messages/${matchId}`);
      setMessages(data);
    } catch (e) {
      console.error("Chat load failed", e);
    } finally {
      setLoading(false);
    }
  }, [matchId]);

  // Fetch AI-generated icebreakers exactly once, when a real match exists and
  // the conversation is empty. If the AI call fails, the endpoint returns a
  // fallback set so we always render something.
  useEffect(() => {
    if (!matchId) return;
    if (loading) return;
    if (messages.length > 0) return;
    if (icebreakers !== null) return;
    (async () => {
      try {
        const { data } = await api.get<{ icebreakers: string[] }>(
          `/matches/${matchId}/icebreakers`
        );
        setIcebreakers(data.icebreakers || []);
      } catch {
        setIcebreakers([
          "What are you shooting this week?",
          "What's your dream project right now?",
          "Coffee, energy drinks, or just vibes?",
        ]);
      }
    })();
  }, [matchId, loading, messages.length, icebreakers]);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/matches");
        const m = data.find((x: MatchSummary) => x.match_id === matchId);
        setMatch(m || null);
      } catch {}
    })();
  }, [matchId]);

  useEffect(() => {
    loadMessages();
    const id = setInterval(loadMessages, 4000);
    return () => clearInterval(id);
  }, [loadMessages]);

  useEffect(() => {
    if (messages.length > 0) {
      setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 80);
    }
  }, [messages.length]);

  const send = async () => {
    const text = input.trim();
    if (!text || sending) return;
    setSending(true);
    setInput("");
    try {
      const { data } = await api.post("/messages", {
        match_id: matchId,
        message_text: text,
      });
      setMessages((cur) => [...cur, data]);
    } catch (e) {
      console.error("Send failed", e);
      setInput(text);
    } finally {
      setSending(false);
    }
  };

  const other = match?.other_user;
  const photo = other?.photos?.[0]?.data || other?.photos?.[0]?.url;

  return (
    <SafeAreaView style={styles.container} edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        keyboardVerticalOffset={0}
      >
        <View style={styles.header}>
          <TouchableOpacity
            testID="chat-back-btn"
            onPress={() => router.back()}
            style={styles.iconBtn}
          >
            <Ionicons name="chevron-back" size={22} color={colors.textPrimary} />
          </TouchableOpacity>
          {other ? (
            <TouchableOpacity
              testID="chat-open-profile-btn"
              onPress={() => router.push(`/user/${other.user_id}`)}
              style={styles.headerCenter}
            >
              {photo ? (
                <Image source={{ uri: photo }} style={styles.headerAvatar} />
              ) : (
                <View style={[styles.headerAvatar, { backgroundColor: colors.surface }]} />
              )}
              <View>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                  <Text style={{ ...typography.bodyLarge, fontWeight: "600" }}>{other.name}</Text>
                  <IntentBadge intent={other.connection_intent} />
                </View>
                <Text style={{ color: colors.textMuted, fontSize: 12 }}>
                  {(other.roles || []).slice(0, 2).join(" · ")}
                </Text>
              </View>
            </TouchableOpacity>
          ) : (
            <Text style={typography.h3}>Chat</Text>
          )}
          <View style={{ width: 40 }} />
        </View>

        {loading ? (
          <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
        ) : (
          <FlatList
            ref={listRef}
            data={messages}
            keyExtractor={(m) => m.id}
            contentContainerStyle={{ padding: spacing.md, paddingBottom: spacing.lg, gap: 6 }}
            renderItem={({ item }) => {
              const mine = item.sender_id === user?.user_id;
              return (
                <View style={[styles.msgRow, mine ? styles.msgRight : styles.msgLeft]}>
                  <View style={[styles.bubble, mine ? styles.bubbleMine : styles.bubbleTheirs]}>
                    <Text style={[styles.msgText, mine ? { color: colors.background } : {}]}>
                      {item.message_text}
                    </Text>
                  </View>
                  <Text style={styles.msgTime}>
                    {formatDistanceToNow(new Date(item.created_at), { addSuffix: false })}
                  </Text>
                </View>
              );
            }}
            ListEmptyComponent={
              <View style={{ alignItems: "center", padding: spacing.lg, gap: spacing.md }}>
                <Ionicons name="chatbubbles-outline" size={36} color={colors.textDim} />
                <Text style={[typography.body, { color: colors.textMuted, textAlign: "center" }]}>
                  Say hello — here are three openers based on their profile.
                </Text>
                {icebreakers === null ? (
                  <ActivityIndicator color={colors.accent} />
                ) : (
                  <View style={{ gap: spacing.sm, alignSelf: "stretch" }}>
                    {icebreakers.map((ib, i) => (
                      <TouchableOpacity
                        key={i}
                        testID={`chat-icebreaker-${i}`}
                        activeOpacity={0.8}
                        onPress={() => setInput(ib)}
                        style={styles.icebreakerChip}
                      >
                        <Ionicons name="sparkles-outline" size={14} color={colors.accent} />
                        <Text style={styles.icebreakerText}>{ib}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                )}
              </View>
            }
          />
        )}

        <View style={styles.composer}>
          <TextInput
            testID="chat-input"
            value={input}
            onChangeText={setInput}
            placeholder="Write a message..."
            placeholderTextColor={colors.textDim}
            style={styles.composerInput}
            multiline
            maxLength={1000}
          />
          <TouchableOpacity
            testID="chat-send-btn"
            disabled={!input.trim() || sending}
            onPress={send}
            style={[styles.sendBtn, (!input.trim() || sending) && { opacity: 0.4 }]}
          >
            <Ionicons name="arrow-up" size={22} color={colors.background} />
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  iconBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: colors.border,
  },
  headerCenter: { flexDirection: "row", alignItems: "center", gap: 10, flex: 1, marginLeft: spacing.sm },
  headerAvatar: { width: 36, height: 36, borderRadius: 18 },
  msgRow: { marginVertical: 4, maxWidth: "80%" },
  msgLeft: { alignSelf: "flex-start" },
  msgRight: { alignSelf: "flex-end", alignItems: "flex-end" },
  bubble: { paddingHorizontal: spacing.md, paddingVertical: 10, borderRadius: 20 },
  bubbleMine: { backgroundColor: colors.accent, borderBottomRightRadius: 6 },
  bubbleTheirs: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderBottomLeftRadius: 6,
  },
  msgText: { color: colors.textPrimary, fontSize: 15, lineHeight: 20 },
  msgTime: { color: colors.textDim, fontSize: 10, marginTop: 3, marginHorizontal: 4 },
  composer: {
    flexDirection: "row",
    padding: spacing.md,
    gap: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    alignItems: "flex-end",
  },
  composerInput: {
    flex: 1,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 24,
    paddingHorizontal: spacing.md,
    paddingVertical: 12,
    color: colors.textPrimary,
    fontSize: 15,
    maxHeight: 120,
  },
  sendBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.accent,
    alignItems: "center",
    justifyContent: "center",
  },
  icebreakerChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  icebreakerText: { color: colors.textPrimary, fontSize: 13, flex: 1, lineHeight: 18 },
});
