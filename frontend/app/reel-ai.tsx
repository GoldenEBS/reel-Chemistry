import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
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
import { api } from "../src/api";
import { colors, radius, spacing, typography } from "../src/theme";

type AiMessage = {
  session_id: string;
  role: "user" | "assistant";
  text: string;
  created_at?: string;
};

type AiSession = {
  session_id: string;
  title: string;
  created_at?: string;
  updated_at?: string;
  message_count?: number;
};

const STARTER_PROMPTS = [
  "Help me rewrite my profile prompt",
  "Draft a cold DM to a producer I want to intern for",
  "What should I bring on my first day on a music-video set?",
  "Ideas for a 3-min short I can shoot solo this weekend",
];

/**
 * Reel AI companion — one-turn-at-a-time chat with Gemini 3.5 Flash. Sessions
 * are created lazily on the first send and persisted server-side. Non-streaming
 * (typing indicator during the round trip).
 */
export default function ReelAiScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ session_id?: string }>();

  const [sessionId, setSessionId] = useState<string | null>(params.session_id || null);
  const [messages, setMessages] = useState<AiMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [sessions, setSessions] = useState<AiSession[]>([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const listRef = useRef<FlatList<AiMessage>>(null);

  // Load session list once
  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get<{ sessions: AiSession[] }>("/reel-ai/sessions");
        setSessions(data.sessions || []);
      } catch (e) {
        // silent — will retry on first send
      }
    })();
  }, []);

  // Load messages when session_id is known
  const loadMessages = useCallback(async (sid: string) => {
    try {
      const { data } = await api.get<{ messages: AiMessage[] }>(`/reel-ai/sessions/${sid}/messages`);
      setMessages(data.messages || []);
    } catch (e) {
      // If the session vanished (deleted elsewhere), start fresh
      setSessionId(null);
      setMessages([]);
    }
  }, []);

  useEffect(() => {
    if (sessionId) loadMessages(sessionId);
    else setMessages([]);
  }, [sessionId, loadMessages]);

  const startNewSession = useCallback(async (): Promise<string> => {
    const { data } = await api.post<{ session_id: string; title: string }>("/reel-ai/sessions", {});
    setSessions((prev) => [{ session_id: data.session_id, title: data.title }, ...prev]);
    setSessionId(data.session_id);
    setMessages([]);
    return data.session_id;
  }, []);

  const send = useCallback(
    async (raw: string) => {
      const text = raw.trim();
      if (!text || busy) return;
      let sid = sessionId;
      if (!sid) {
        try {
          sid = await startNewSession();
        } catch (e) {
          Alert.alert("Couldn't start chat", "Try again in a moment.");
          return;
        }
      }
      // Optimistic user message
      setMessages((prev) => [
        ...prev,
        { session_id: sid!, role: "user", text, created_at: new Date().toISOString() },
      ]);
      setInput("");
      setBusy(true);
      try {
        const { data } = await api.post<{ reply: string }>("/reel-ai/chat", {
          session_id: sid,
          message: text,
        });
        setMessages((prev) => [
          ...prev,
          { session_id: sid!, role: "assistant", text: data.reply, created_at: new Date().toISOString() },
        ]);
        // Refresh session list so the new title (if any) shows up
        api.get<{ sessions: AiSession[] }>("/reel-ai/sessions").then((r) => setSessions(r.data.sessions || [])).catch(() => {});
      } catch (e: any) {
        const detail = e?.response?.data?.detail || e?.message || "Try again.";
        setMessages((prev) => [
          ...prev,
          {
            session_id: sid!,
            role: "assistant",
            text: `⚠ ${String(detail)}`,
            created_at: new Date().toISOString(),
          },
        ]);
      } finally {
        setBusy(false);
        // Scroll to bottom after render
        setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 60);
      }
    },
    [busy, sessionId, startNewSession]
  );

  const deleteSession = useCallback(async (sid: string) => {
    const doDelete = async () => {
      await api.delete(`/reel-ai/sessions/${sid}`).catch(() => {});
      setSessions((prev) => prev.filter((s) => s.session_id !== sid));
      if (sid === sessionId) {
        setSessionId(null);
        setMessages([]);
      }
    };
    if (Platform.OS === "web") {
      if (window.confirm("Delete this chat?")) doDelete();
    } else {
      Alert.alert("Delete this chat?", "This can't be undone.", [
        { text: "Cancel", style: "cancel" },
        { text: "Delete", style: "destructive", onPress: doDelete },
      ]);
    }
  }, [sessionId]);

  const showStarter = messages.length === 0;

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity
          testID="reelai-back-btn"
          onPress={() => router.back()}
          style={styles.iconBtn}
        >
          <Ionicons name="chevron-back" size={22} color={colors.textPrimary} />
        </TouchableOpacity>
        <View style={{ flex: 1 }}>
          <Text style={[typography.label, { color: colors.accent }]}>REEL AI</Text>
          <Text style={typography.h3} numberOfLines={1}>
            {sessions.find((s) => s.session_id === sessionId)?.title || "New chat"}
          </Text>
        </View>
        <TouchableOpacity
          testID="reelai-sessions-btn"
          onPress={() => setDrawerOpen((v) => !v)}
          style={styles.iconBtn}
        >
          <Ionicons name={drawerOpen ? "close" : "reorder-three"} size={22} color={colors.textPrimary} />
        </TouchableOpacity>
      </View>

      {/* Sessions drawer */}
      {drawerOpen ? (
        <View style={styles.drawer}>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: spacing.sm }}>
            <Text style={typography.label}>Your chats</Text>
            <TouchableOpacity
              testID="reelai-new-chat"
              onPress={() => {
                setSessionId(null);
                setMessages([]);
                setDrawerOpen(false);
              }}
              style={styles.newChatBtn}
            >
              <Ionicons name="add" size={16} color={colors.accent} />
              <Text style={{ color: colors.accent, fontSize: 12, fontWeight: "700" }}>New chat</Text>
            </TouchableOpacity>
          </View>
          <FlatList
            data={sessions}
            keyExtractor={(s) => s.session_id}
            style={{ maxHeight: 200 }}
            ItemSeparatorComponent={() => <View style={{ height: 6 }} />}
            renderItem={({ item }) => (
              <View
                style={[
                  styles.sessionRow,
                  item.session_id === sessionId && { borderColor: colors.accent },
                ]}
              >
                <TouchableOpacity
                  style={{ flex: 1 }}
                  onPress={() => {
                    setSessionId(item.session_id);
                    setDrawerOpen(false);
                  }}
                >
                  <Text
                    style={{ color: colors.textPrimary, fontSize: 14, fontWeight: "600" }}
                    numberOfLines={1}
                  >
                    {item.title}
                  </Text>
                </TouchableOpacity>
                <TouchableOpacity onPress={() => deleteSession(item.session_id)}>
                  <Ionicons name="trash-outline" size={16} color={colors.textMuted} />
                </TouchableOpacity>
              </View>
            )}
            ListEmptyComponent={
              <Text style={{ color: colors.textMuted, fontSize: 13, fontStyle: "italic" }}>
                No chats yet — start typing below.
              </Text>
            }
          />
        </View>
      ) : null}

      {/* Message list */}
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        keyboardVerticalOffset={Platform.OS === "ios" ? 88 : 0}
      >
        <FlatList
          ref={listRef}
          data={messages}
          keyExtractor={(m, i) => `${m.role}-${i}-${m.created_at || ""}`}
          contentContainerStyle={{ padding: spacing.lg, gap: spacing.sm, paddingBottom: spacing.xl }}
          renderItem={({ item }) => (
            <View
              style={[
                styles.bubble,
                item.role === "user" ? styles.userBubble : styles.aiBubble,
              ]}
            >
              {item.role === "assistant" ? (
                <Text style={styles.assistantTag}>REEL AI</Text>
              ) : null}
              <Text style={item.role === "user" ? styles.userText : styles.aiText}>
                {item.text}
              </Text>
            </View>
          )}
          ListEmptyComponent={
            showStarter ? (
              <View style={{ padding: spacing.md, gap: spacing.md }}>
                <Text style={[typography.h2, { color: colors.textPrimary }]}>
                  Ask me anything on-set.
                </Text>
                <Text style={{ color: colors.textSecondary, fontSize: 14, lineHeight: 20 }}>
                  {`Coaching, cold DMs, prompt rewrites, gear questions, festival prep — I've got you.`}
                </Text>
                <View style={{ gap: spacing.sm, marginTop: spacing.md }}>
                  {STARTER_PROMPTS.map((p) => (
                    <TouchableOpacity
                      key={p}
                      testID={`reelai-starter-${p.slice(0, 12)}`}
                      onPress={() => send(p)}
                      activeOpacity={0.8}
                      style={styles.starter}
                    >
                      <Ionicons name="sparkles-outline" size={16} color={colors.accent} />
                      <Text style={styles.starterText}>{p}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>
            ) : null
          }
          ListFooterComponent={
            busy ? (
              <View style={[styles.bubble, styles.aiBubble, { flexDirection: "row", alignItems: "center", gap: 8 }]}>
                <ActivityIndicator size="small" color={colors.accent} />
                <Text style={{ color: colors.textMuted, fontSize: 13, fontStyle: "italic" }}>
                  Reel AI is thinking…
                </Text>
              </View>
            ) : null
          }
          showsVerticalScrollIndicator={false}
          onContentSizeChange={() => listRef.current?.scrollToEnd({ animated: true })}
        />

        {/* Input row */}
        <View style={styles.inputRow}>
          <TextInput
            value={input}
            onChangeText={setInput}
            placeholder="Ask Reel AI…"
            placeholderTextColor={colors.textMuted}
            style={styles.input}
            multiline
            maxLength={4000}
            testID="reelai-input"
            onSubmitEditing={() => send(input)}
            editable={!busy}
          />
          <TouchableOpacity
            testID="reelai-send"
            onPress={() => send(input)}
            disabled={!input.trim() || busy}
            style={[styles.sendBtn, (!input.trim() || busy) && { opacity: 0.4 }]}
          >
            <Ionicons name="arrow-up" size={20} color={colors.background} />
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
    gap: spacing.sm,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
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
  drawer: {
    padding: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    backgroundColor: colors.surface,
  },
  newChatBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.accentBorder,
  },
  sessionRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.background,
  },
  bubble: {
    maxWidth: "88%",
    padding: 12,
    borderRadius: radius.lg,
  },
  userBubble: {
    alignSelf: "flex-end",
    backgroundColor: colors.accent,
    borderBottomRightRadius: 4,
  },
  aiBubble: {
    alignSelf: "flex-start",
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderBottomLeftRadius: 4,
  },
  assistantTag: {
    color: colors.accent,
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 1.5,
    marginBottom: 4,
  },
  userText: { color: colors.background, fontSize: 15, fontWeight: "500", lineHeight: 21 },
  aiText: { color: colors.textPrimary, fontSize: 15, lineHeight: 22 },
  starter: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  starterText: { color: colors.textPrimary, fontSize: 14, flex: 1 },
  inputRow: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: 8,
    padding: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
  },
  input: {
    flex: 1,
    minHeight: 44,
    maxHeight: 120,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal: 14,
    paddingVertical: 10,
    color: colors.textPrimary,
    backgroundColor: colors.surface,
    fontSize: 15,
  },
  sendBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.accent,
  },
});
