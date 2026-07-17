import React, { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import * as ImagePicker from "expo-image-picker";
import Button from "../src/components/Button";
import Chip from "../src/components/Chip";
import Input from "../src/components/Input";
import { CONNECTION_INTENTS, DATING_SERIOUSNESS, needsSeriousness } from "../src/intents";
import { api, storage } from "../src/api";
import { useAuth } from "../src/auth";
import { colors, radius, spacing, typography } from "../src/theme";

const WORK_STYLES = ["Freelance", "Agency", "On-set heavy", "Remote"];
const TRAVEL_FREQ = ["Low", "Medium", "High"];
const GENDERS = ["Female", "Male", "Non-binary", "Prefer to self-describe"];
const ORIENTATIONS = ["Straight", "Gay", "Bi", "Queer", "Prefer not to say"];
const STATES = [
  { code: "PA", name: "Pennsylvania" },
  { code: "TX", name: "Texas" },
  { code: "GA", name: "Georgia" },
  { code: "CA", name: "California" },
  { code: "NY", name: "New York" },
  { code: "IL", name: "Illinois" },
];

const MIN_PHOTOS = 2;
const MAX_PHOTOS = 10;

type Photo = { id: string; data: string; order: number; photo_type?: "face" | "body" | "other"; ai_verified?: boolean };

export default function Onboarding() {
  const router = useRouter();
  const { refresh } = useAuth();
  const [step, setStep] = useState(0);
  const [loading, setLoading] = useState(false);

  // Escape-hatch for the "stuck user" bug: a returning user with a stale
  // session lands here with no way to log in as anyone else. This handler
  // clears the token and routes them to /login, where they can also access
  // /welcome (Create/Sign in) via the header link.
  const switchAccount = async () => {
    const doSwitch = async () => {
      try {
        await storage.clearToken();
      } catch {}
      try {
        await refresh();
      } catch {}
      router.replace("/login");
    };
    if (Platform.OS === "web") {
      if (window.confirm("Sign out and log in with a different account?")) {
        doSwitch();
      }
    } else {
      Alert.alert(
        "Switch account?",
        "You'll be signed out and taken to the login screen.",
        [
          { text: "Cancel", style: "cancel" },
          { text: "Sign out", onPress: doSwitch },
        ]
      );
    }
  };

  const [name, setName] = useState("");
  const [realName, setRealName] = useState("");
  const [preferredName, setPreferredName] = useState("");
  const [age, setAge] = useState("");
  const [gender, setGender] = useState("");
  const [genderCustom, setGenderCustom] = useState("");
  const [orientation, setOrientation] = useState("");
  const [city, setCity] = useState("");
  const [state, setState] = useState("");
  const [cityRecommendation, setCityRecommendation] = useState("");
  const [bio, setBio] = useState("");
  const [currentlyOn, setCurrentlyOn] = useState("");
  const [portfolioUrl, setPortfolioUrl] = useState("");
  const [workStyle, setWorkStyle] = useState<string[]>([]);
  const [travel, setTravel] = useState<string>("");
  const [connectionIntent, setConnectionIntent] = useState<string>("");
  const [seriousness, setSeriousness] = useState<string[]>([]);
  const [roles, setRoles] = useState<string[]>([]);
  const [industries, setIndustries] = useState<string[]>([]);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [verifyingIds, setVerifyingIds] = useState<string[]>([]);
  const [promptAnswers, setPromptAnswers] = useState<Record<string, string>>({});

  const [rolesList, setRolesList] = useState<{ id: string; name: string }[]>([]);
  const [industriesList, setIndustriesList] = useState<{ id: string; name: string }[]>([]);
  const [promptsList, setPromptsList] = useState<{ id: string; question: string }[]>([]);

  useEffect(() => {
    (async () => {
      try {
        const [r, i, p, me] = await Promise.all([
          api.get("/roles"),
          api.get("/industries"),
          api.get("/prompts/random", { params: { count: 3 } }),
          api.get("/profile/me"),
        ]);
        setRolesList(r.data);
        setIndustriesList(i.data);
        setPromptsList(p.data);
        // Prefill from existing profile
        const prof = me.data;
        if (prof.name) setName(prof.name);
        if (prof.real_name) setRealName(prof.real_name);
        if (prof.preferred_name) setPreferredName(prof.preferred_name);
        if (prof.age) setAge(String(prof.age));
        if (prof.gender) setGender(prof.gender);
        if (prof.gender_custom) setGenderCustom(prof.gender_custom);
        if (prof.orientation) setOrientation(prof.orientation);
        if (prof.city_recommendation) setCityRecommendation(prof.city_recommendation);
        if (prof.connection_intent) setConnectionIntent(prof.connection_intent);
        if (prof.dating_seriousness?.length) setSeriousness(prof.dating_seriousness);
        if (prof.work_style) setWorkStyle(Array.isArray(prof.work_style) ? prof.work_style : [prof.work_style]);
        // NOTE: previously called `setLocation(prof.location)` here but no such
        // state existed — city/state are now their own fields (set above).
        if (prof.bio) setBio(prof.bio);
        if (prof.work_style) setWorkStyle(Array.isArray(prof.work_style) ? prof.work_style : [prof.work_style]);
        if (prof.travel_frequency) setTravel(prof.travel_frequency);
        if (prof.currently_working_on) setCurrentlyOn(prof.currently_working_on);
        if (prof.portfolio_url) setPortfolioUrl(prof.portfolio_url);
        if (prof.roles?.length) setRoles(prof.roles);
        if (prof.industries?.length) setIndustries(prof.industries);
        if (prof.photos?.length) setPhotos(prof.photos);
        if (prof.prompt_answers?.length) {
          const map: Record<string, string> = {};
          prof.prompt_answers.forEach((pa: any) => (map[pa.prompt_id] = pa.answer));
          setPromptAnswers(map);
        }
      } catch (e) {
        console.error("Failed to load onboarding data", e);
      }
    })();
  }, []);

  const toggle = (arr: string[], v: string, set: (x: string[]) => void) => {
    set(arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);
  };

  const pickImage = async () => {
    if (photos.length >= MAX_PHOTOS) return;
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) {
      Alert.alert("Permission needed", "Allow photo access to add images.");
      return;
    }
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ["images"],
      quality: 0.6,
      base64: true,
      allowsEditing: true,
      aspect: [3, 4],
    });
    if (result.canceled) return;
    const asset = result.assets[0];
    if (!asset.base64) return;
    const data = `data:image/jpeg;base64,${asset.base64}`;
    // Auto-tag first as face, second as body; rest as other (user can change)
    const defaultType: "face" | "body" | "other" =
      !photos.some((p) => p.photo_type === "face") ? "face"
      : !photos.some((p) => p.photo_type === "body") ? "body"
      : "other";
    const newPhoto: Photo = { id: `p_${Date.now()}`, data, order: photos.length, photo_type: defaultType, ai_verified: false };
    setPhotos((cur) => [...cur, newPhoto]);
    // Gemini AI verification — photos that fail are removed with a reason
    setVerifyingIds((cur) => [...cur, newPhoto.id]);
    try {
      const { data: ver } = await api.post("/photos/verify", { photo_type: defaultType, image_base64: data });
      if (ver?.verified) {
        setPhotos((cur) => cur.map((p) => (p.id === newPhoto.id ? { ...p, ai_verified: true } : p)));
      } else {
        setPhotos((cur) => cur.filter((p) => p.id !== newPhoto.id).map((p, i) => ({ ...p, order: i })));
        Alert.alert("Photo not verified", ver?.reason || "This photo didn't pass verification. Try a different one.");
      }
    } catch {
      // Verification service unavailable — keep the photo unverified rather than blocking the user
    } finally {
      setVerifyingIds((cur) => cur.filter((x) => x !== newPhoto.id));
    }
  };

  const setPhotoType = async (id: string, type: "face" | "body" | "other") => {
    const photo = photos.find((p) => p.id === id);
    if (!photo || photo.photo_type === type) return;
    const prevType = photo.photo_type;
    setPhotos((cur) => cur.map((p) => (p.id === id ? { ...p, photo_type: type, ai_verified: false } : p)));
    // Re-verify against the new tag; revert if it fails
    setVerifyingIds((cur) => [...cur, id]);
    try {
      const { data: ver } = await api.post("/photos/verify", { photo_type: type, image_base64: photo.data });
      if (ver?.verified) {
        setPhotos((cur) => cur.map((p) => (p.id === id ? { ...p, ai_verified: true } : p)));
      } else {
        setPhotos((cur) => cur.map((p) => (p.id === id ? { ...p, photo_type: prevType } : p)));
        Alert.alert("Photo not verified", ver?.reason || `This photo doesn't work as a ${type} photo.`);
      }
    } catch {
      // Service unavailable — keep the new tag, unverified
    } finally {
      setVerifyingIds((cur) => cur.filter((x) => x !== id));
    }
  };

  const removePhoto = (id: string) => {
    setPhotos((cur) => cur.filter((p) => p.id !== id).map((p, i) => ({ ...p, order: i })));
  };

  const stepValid = useMemo(() => {
    switch (step) {
      case 0: // connection intent — required
        return !!connectionIntent;
      case 1: // basics
        return name.trim().length > 0 && !!age && Number(age) >= 18 && city.trim().length > 0 && !!state
          && (gender !== "Prefer to self-describe" || genderCustom.trim().length > 0);
      case 2: // roles
        return roles.length > 0;
      case 3: // industries
        return industries.length > 0;
      case 4: // lifestyle - multi-select
        return workStyle.length > 0 && !!travel
          && (!needsSeriousness(connectionIntent) || seriousness.length > 0);
      case 5: // photos
        return photos.length >= MIN_PHOTOS
          && photos.some((p) => p.photo_type === "face")
          && photos.some((p) => p.photo_type === "body");
      case 6: // bio & prompts
        return bio.trim().length > 0;
      case 7: // prefs (auto-computed from age)
        return !!age && Number(age) >= 18;
      default:
        return true;
    }
  }, [step, name, age, city, state, roles, industries, workStyle, travel, connectionIntent, seriousness, photos, bio]);

  const totalSteps = 8;
  const progress = ((step + 1) / totalSteps) * 100;

  const submit = async () => {
    setLoading(true);
    try {
      const prompt_answers = promptsList
        .filter((p) => (promptAnswers[p.id] || "").trim().length > 0)
        .map((p) => ({
          prompt_id: p.id,
          question: p.question,
          answer: promptAnswers[p.id].trim(),
        }));

      const ageNum = Number(age);
      const computedMin = Math.max(18, ageNum - 5);
      const computedMax = ageNum + 5;

      await api.put("/profile/me", {
        name: name.trim(),
        real_name: realName.trim() || null,
        preferred_name: preferredName.trim() || null,
        age: ageNum,
        gender: gender || null,
        gender_custom: gender === "Prefer to self-describe" ? genderCustom.trim() || null : null,
        orientation: orientation || null,
        city: city.trim(),
        state: state,
        city_recommendation: cityRecommendation.trim() || null,
        bio: bio.trim(),
        connection_intent: connectionIntent,
        dating_seriousness: needsSeriousness(connectionIntent) ? seriousness : [],
        work_style: workStyle,
        travel_frequency: travel,
        currently_working_on: currentlyOn.trim() || null,
        portfolio_url: portfolioUrl.trim() || null,
        roles,
        industries,
        photos,
        prompt_answers,
        preferences: {
          min_age: computedMin,
          max_age: computedMax,
        },
      });
      await refresh();
      router.replace("/discover");
    } catch (e: any) {
      Alert.alert("Error", e?.response?.data?.detail || "Failed to save profile");
    } finally {
      setLoading(false);
    }
  };

  const next = () => {
    if (step < totalSteps - 1) setStep(step + 1);
    else submit();
  };
  const back = () => setStep((s) => Math.max(0, s - 1));

  return (
    <SafeAreaView style={styles.container} edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        {/* Top bar */}
        <View style={styles.topBar}>
          <TouchableOpacity
            testID="onboarding-back-btn"
            onPress={back}
            disabled={step === 0}
            style={[styles.iconBtn, step === 0 && { opacity: 0.3 }]}
          >
            <Ionicons name="chevron-back" size={22} color={colors.textPrimary} />
          </TouchableOpacity>
          <View style={styles.progressWrap}>
            <View style={[styles.progressFill, { width: `${progress}%` }]} />
          </View>
          <Text style={styles.stepLabel}>{step + 1}/{totalSteps}</Text>
        </View>

        {/* Escape hatch: a stuck / returning user can log in as a different
            account. Kept small and inconspicuous so it doesn't compete with
            the onboarding CTA. */}
        <TouchableOpacity
          testID="onboarding-switch-account-btn"
          onPress={switchAccount}
          style={styles.switchLink}
        >
          <Ionicons name="log-out-outline" size={12} color={colors.textMuted} />
          <Text style={styles.switchLinkText}>Not you? Log in with a different account</Text>
        </TouchableOpacity>

        <ScrollView
          contentContainerStyle={styles.scroll}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          {step === 0 && (
            <StepWrapper eyebrow="STEP 1 · INTENT" title={"What brings\nyou here?"} subtitle="Pick the tag that fits. Once you switch it, it's locked for 7 days.">
              <View style={{ gap: spacing.sm }}>
                {CONNECTION_INTENTS.map((ci) => {
                  const selected = connectionIntent === ci.id;
                  return (
                    <TouchableOpacity
                      key={ci.id}
                      testID={`ob-connection-intent-${ci.id}`}
                      onPress={() => setConnectionIntent(ci.id)}
                      activeOpacity={0.85}
                      style={[
                        styles.intentCard,
                        { borderColor: selected ? ci.color : colors.border },
                        selected && { backgroundColor: `${ci.color}1A` },
                      ]}
                    >
                      <View style={[styles.intentDot, { backgroundColor: ci.color }]} />
                      <View style={{ flex: 1 }}>
                        <Text style={[styles.intentLabel, selected && { color: ci.color }]}>{ci.label}</Text>
                        <Text style={styles.intentDesc}>{ci.description}</Text>
                      </View>
                      {selected ? (
                        <Ionicons name="checkmark-circle" size={22} color={ci.color} />
                      ) : (
                        <Ionicons name="ellipse-outline" size={22} color={colors.textDim} />
                      )}
                    </TouchableOpacity>
                  );
                })}
                <View style={styles.intentLockNote}>
                  <Ionicons name="lock-closed" size={12} color={colors.textMuted} />
                  <Text style={styles.intentLockNoteText}>
                    {`Heads up — once you pick, this locks for 7 days so your matches see a stable signal.`}
                  </Text>
                </View>
              </View>
            </StepWrapper>
          )}

          {step === 1 && (
            <StepWrapper eyebrow="STEP 2 · BASICS" title={"Tell us who\nyou are."}>
              <Input testID="ob-name-input" label="Name" value={name} onChangeText={setName} placeholder="First name" />
              <Input testID="ob-realname-input" label="Real name" value={realName} onChangeText={setRealName} placeholder="As it appears on your ID" />
              <Input testID="ob-preferredname-input" label="Preferred name (optional)" value={preferredName} onChangeText={setPreferredName} placeholder="What you'd like to be called" />
              <Input
                testID="ob-age-input"
                label="Age"
                value={age}
                onChangeText={setAge}
                placeholder="18+"
                keyboardType="number-pad"
                maxLength={3}
              />
              <Input
                testID="ob-city-input"
                label="City"
                value={city}
                onChangeText={setCity}
                placeholder="Pittsburgh"
              />
              <OptionGroup
                label="State"
                options={STATES.map((s) => s.code)}
                value={state}
                onSelect={setState}
                testIdPrefix="ob-state"
              />
              <Text style={{ ...typography.caption, color: colors.textMuted, marginTop: -spacing.sm }}>
                Reel Connection is live in Pennsylvania, Texas, Georgia, California, New York, and Illinois. More cities coming soon.
              </Text>
              <Input
                testID="ob-city-rec-input"
                label="Recommend a city (optional)"
                value={cityRecommendation}
                onChangeText={setCityRecommendation}
                placeholder="Where would you love to see us next?"
              />
              <OptionGroup label="Gender" options={GENDERS} value={gender} onSelect={setGender} testIdPrefix="ob-gender" />
              {gender === "Prefer to self-describe" ? (
                <Input
                  testID="ob-gender-custom-input"
                  label="Describe yourself (up to 20 characters)"
                  value={genderCustom}
                  onChangeText={(v) => setGenderCustom(v.slice(0, 20))}
                  placeholder="e.g., Genderfluid"
                  maxLength={20}
                />
              ) : null}
              <OptionGroup label="Orientation (optional)" options={ORIENTATIONS} value={orientation} onSelect={setOrientation} testIdPrefix="ob-orientation" />
            </StepWrapper>
          )}

          {step === 2 && (
            <StepWrapper eyebrow="STEP 3 · ROLE" title={"What type of\ncreative are you?"} subtitle="Select all that apply.">
              <View style={styles.chipWrap}>
                {rolesList.map((r) => (
                  <Chip
                    key={r.id}
                    testID={`ob-role-${r.name.toLowerCase().replace(/\s/g, "-")}`}
                    label={r.name}
                    selected={roles.includes(r.name)}
                    onPress={() => toggle(roles, r.name, setRoles)}
                  />
                ))}
              </View>
            </StepWrapper>
          )}

          {step === 3 && (
            <StepWrapper eyebrow="STEP 4 · WORK" title={"What type of\nwork do you do?"}>
              <View style={styles.chipWrap}>
                {industriesList.map((r) => (
                  <Chip
                    key={r.id}
                    testID={`ob-industry-${r.name.toLowerCase().replace(/\s|\//g, "-")}`}
                    label={r.name}
                    selected={industries.includes(r.name)}
                    onPress={() => toggle(industries, r.name, setIndustries)}
                  />
                ))}
              </View>
            </StepWrapper>
          )}

          {step === 4 && (
            <StepWrapper eyebrow="STEP 5 · LIFESTYLE" title={"Your creative\nrhythm."}>
              <Text style={typography.label}>Work Style · select all that apply</Text>
              <View style={styles.chipWrap}>
                {WORK_STYLES.map((o) => (
                  <Chip
                    key={o}
                    testID={`ob-workstyle-${o.toLowerCase().replace(/\s|-/g, "-")}`}
                    label={o}
                    selected={workStyle.includes(o)}
                    onPress={() => toggle(workStyle, o, setWorkStyle)}
                  />
                ))}
              </View>
              <OptionGroup label="Travel Frequency" options={TRAVEL_FREQ} value={travel} onSelect={setTravel} testIdPrefix="ob-travel" />
              {needsSeriousness(connectionIntent) ? (
                <>
                  <Text style={typography.label}>Looking For · select all that apply</Text>
                  <View style={styles.chipWrap}>
                    {DATING_SERIOUSNESS.map((o) => (
                      <Chip
                        key={o}
                        testID={`ob-seriousness-${o.toLowerCase().replace(/\s|-/g, "-")}`}
                        label={o}
                        selected={seriousness.includes(o)}
                        onPress={() => toggle(seriousness, o, setSeriousness)}
                      />
                    ))}
                  </View>
                </>
              ) : null}
            </StepWrapper>
          )}

          {step === 5 && (
            <StepWrapper eyebrow="STEP 6 · GALLERY" title={"Show us your\nbest angles."} subtitle={`Add ${MIN_PHOTOS}–${MAX_PHOTOS} photos. First one is your cover.`}>
              <View style={styles.photoGrid}>
                {photos.map((p) => {
                  const isBody = p.photo_type === "body";
                  return (
                    <View key={p.id} style={[styles.photoCell, isBody && styles.photoCellBody]}>
                      <Image source={{ uri: p.data }} style={styles.photoImg} />
                    {verifyingIds.includes(p.id) && (
                      <View style={styles.photoVerifyOverlay}>
                        <ActivityIndicator color={colors.accent} />
                        <Text style={styles.photoVerifyText}>Verifying…</Text>
                      </View>
                    )}
                    {p.ai_verified && !verifyingIds.includes(p.id) && (
                      <View style={styles.photoVerifiedBadge}>
                        <Ionicons name="checkmark-circle" size={18} color="#4ADE80" />
                      </View>
                    )}
                    <TouchableOpacity
                      testID={`ob-photo-remove-${p.id}`}
                      onPress={() => removePhoto(p.id)}
                      style={styles.photoRemove}
                    >
                      <Ionicons name="close" size={16} color={colors.textPrimary} />
                    </TouchableOpacity>
                    <View style={styles.photoTypeRow}>
                      {(["face", "body", "other"] as const).map((t) => (
                        <TouchableOpacity
                          key={t}
                          testID={`ob-photo-${p.id}-type-${t}`}
                          onPress={() => setPhotoType(p.id, t)}
                          style={[styles.photoTypeChip, p.photo_type === t && styles.photoTypeChipActive]}
                        >
                          <Text style={[styles.photoTypeText, p.photo_type === t && { color: colors.accent }]}>
                            {t === "face" ? "Face" : t === "body" ? "Body" : "Other"}
                          </Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                    </View>
                  );
                })}
                {photos.length < MAX_PHOTOS && (
                  <TouchableOpacity
                    testID="ob-photo-add"
                    onPress={pickImage}
                    style={[styles.photoCell, styles.photoAdd]}
                  >
                    <Ionicons name="add" size={28} color={colors.textMuted} />
                    <Text style={styles.photoAddText}>Add</Text>
                  </TouchableOpacity>
                )}
              </View>
              <Text style={styles.hint}>
                Minimum: 1 face selfie + 1 full or 3/4 body shot · up to {MAX_PHOTOS} total.
                {"\n"}Photos are AI-verified — face photos must clearly show your face, body photos need a 3/4+ body shot.
              </Text>
            </StepWrapper>
          )}

          {step === 6 && (
            <StepWrapper eyebrow="STEP 7 · VOICE" title={"Say something\nreal."}>
              <Input
                testID="ob-bio-input"
                label="Short Bio"
                value={bio}
                onChangeText={setBio}
                placeholder="A line or two about you"
                multiline
                style={{ height: 100, textAlignVertical: "top" }}
              />
              <Input
                testID="ob-currently-on-input"
                label="Currently working on (optional)"
                value={currentlyOn}
                onChangeText={setCurrentlyOn}
                placeholder="That indie feature in Joshua Tree"
              />
              <Input
                testID="ob-portfolio-input"
                label="Portfolio URL (optional)"
                value={portfolioUrl}
                onChangeText={setPortfolioUrl}
                placeholder="https://yourwork.com"
                autoCapitalize="none"
              />
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: spacing.md }}>
                <Text style={typography.label}>Answer 3 questions</Text>
                <TouchableOpacity
                  testID="ob-regenerate-prompts-btn"
                  onPress={async () => {
                    try {
                      const excludeIds = promptsList.map((p) => p.id).join(",");
                      const { data } = await api.get("/prompts/random", { params: { count: 3, exclude: excludeIds } });
                      setPromptsList(data);
                      setPromptAnswers({});
                    } catch {}
                  }}
                  style={{ flexDirection: "row", alignItems: "center", gap: 4 }}
                >
                  <Ionicons name="refresh" size={14} color={colors.accent} />
                  <Text style={{ color: colors.accent, fontSize: 12, fontWeight: "600", letterSpacing: 1 }}>NEW SET</Text>
                </TouchableOpacity>
              </View>
              {promptsList.map((p) => (
                <View key={p.id} style={styles.promptBlock}>
                  <Text style={styles.promptQ}>{p.question}</Text>
                  <TextInput
                    testID={`ob-prompt-${p.id}`}
                    style={styles.promptInput}
                    placeholder="Your answer..."
                    placeholderTextColor={colors.textDim}
                    multiline
                    value={promptAnswers[p.id] || ""}
                    onChangeText={(v) => setPromptAnswers({ ...promptAnswers, [p.id]: v })}
                  />
                </View>
              ))}
            </StepWrapper>
          )}

          {step === 7 && (
            <StepWrapper eyebrow="STEP 8 · WHO YOU'LL SEE" title={"Set your\npreferences."}>
              {(() => {
                const ageNum = Number(age);
                const minPref = Number.isFinite(ageNum) && ageNum >= 18 ? Math.max(18, ageNum - 5) : null;
                const maxPref = Number.isFinite(ageNum) && ageNum >= 18 ? ageNum + 5 : null;
                return (
                  <View style={styles.prefsCard} testID="ob-age-range-card">
                    <Text style={typography.label}>Age range</Text>
                    <Text style={[typography.h1, { fontSize: 42, lineHeight: 46, marginTop: spacing.sm }]}>
                      {minPref ?? "—"} – {maxPref ?? "—"}
                    </Text>
                    <Text style={[typography.body, { color: colors.textMuted, marginTop: 6 }]}>
                      Automatically set to ±5 years from your age ({age || "—"}).
                    </Text>
                  </View>
                );
              })()}
              <Text style={[typography.body, { color: colors.textMuted, marginTop: spacing.md }]}>
                {`You'll see creatives from your city. Refine roles, industries, and intent anytime from the Discover filters.`}
              </Text>
            </StepWrapper>
          )}
        </ScrollView>

        <View style={styles.footer}>
          <Button
            testID="onboarding-next-btn"
            label={step === totalSteps - 1 ? "Finish" : "Continue"}
            onPress={next}
            disabled={!stepValid}
            loading={loading}
            fullWidth
          />
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

function StepWrapper({
  eyebrow,
  title,
  subtitle,
  children,
}: {
  eyebrow: string;
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <View style={{ gap: spacing.md, maxWidth: 560, width: "100%", alignSelf: "center" }}>
      <Text style={[typography.label, { color: colors.accent }]}>{eyebrow}</Text>
      <Text style={[typography.h1, { fontSize: 34, lineHeight: 38 }]}>{title}</Text>
      {subtitle ? <Text style={[typography.body, { color: colors.textMuted }]}>{subtitle}</Text> : null}
      <View style={{ height: spacing.md }} />
      <View style={{ gap: spacing.md }}>{children}</View>
    </View>
  );
}

function OptionGroup({
  label,
  options,
  value,
  onSelect,
  testIdPrefix,
}: {
  label: string;
  options: string[];
  value: string;
  onSelect: (v: string) => void;
  testIdPrefix: string;
}) {
  return (
    <View style={{ gap: spacing.sm }}>
      <Text style={typography.label}>{label}</Text>
      <View style={styles.chipWrap}>
        {options.map((o) => (
          <Chip
            key={o}
            testID={`${testIdPrefix}-${o.toLowerCase().replace(/\s|-/g, "-")}`}
            label={o}
            selected={value === o}
            onPress={() => onSelect(o)}
          />
        ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  topBar: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    gap: spacing.md,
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
  progressWrap: {
    flex: 1,
    height: 3,
    backgroundColor: colors.border,
    borderRadius: 99,
    overflow: "hidden",
  },
  progressFill: { height: "100%", backgroundColor: colors.accent },
  stepLabel: { ...typography.label, color: colors.textMuted },
  scroll: { padding: spacing.lg, paddingBottom: spacing.xxl },
  chipWrap: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  photoGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
  photoCell: {
    width: "31%",
    aspectRatio: 3 / 4,
    borderRadius: radius.md,
    overflow: "hidden",
    backgroundColor: colors.surface,
  },
  // Body photos need vertical room for a 3/4 or full-body shot. Keep the
  // same width as the standard cell so the grid stays orderly — only the
  // vertical dimension doubles.
  photoCellBody: {
    aspectRatio: 3 / 8,  // 2x the vertical space of a standard 3/4 cell
  },
  intentLockNote: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 6,
    marginTop: spacing.sm,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: radius.md,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
  },
  intentLockNoteText: {
    color: colors.textMuted,
    fontSize: 12,
    lineHeight: 17,
    flex: 1,
  },
  photoImg: { width: "100%", height: "100%" },
  photoAdd: {
    borderWidth: 1,
    borderColor: colors.border,
    borderStyle: "dashed",
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
  },
  photoAddText: { color: colors.textMuted, fontSize: 12 },
  intentCard: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    padding: spacing.md,
    borderRadius: radius.lg,
    borderWidth: 1.5,
    backgroundColor: colors.surface,
  },
  intentDot: { width: 12, height: 12, borderRadius: 6 },
  intentLabel: { color: colors.textPrimary, fontSize: 16, fontWeight: "700" },
  intentDesc: { color: colors.textMuted, fontSize: 13, marginTop: 2 },
  photoVerifyOverlay: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: "rgba(0,0,0,0.55)",
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 12,
  },
  photoVerifyText: {
    color: colors.textPrimary,
    fontSize: 11,
    marginTop: 6,
  },
  photoVerifiedBadge: {
    position: "absolute",
    top: 6,
    left: 6,
    backgroundColor: "rgba(0,0,0,0.6)",
    borderRadius: 10,
  },
  photoRemove: {
    position: "absolute",
    top: 6,
    right: 6,
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: "rgba(0,0,0,0.65)",
    alignItems: "center",
    justifyContent: "center",
  },
  hint: { color: colors.textMuted, fontSize: 13, marginTop: spacing.sm },
  promptBlock: {
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.border,
    gap: 8,
  },
  promptQ: { ...typography.caption, fontStyle: "italic", color: colors.textMuted, fontFamily: "Georgia" },
  promptInput: {
    color: colors.textPrimary,
    fontSize: 15,
    minHeight: 40,
  },
  footer: {
    padding: spacing.lg,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
  },
  photoTypeRow: {
    position: "absolute",
    bottom: 4,
    left: 4,
    right: 4,
    flexDirection: "row",
    gap: 3,
    justifyContent: "center",
  },
  photoTypeChip: {
    flex: 1,
    paddingVertical: 4,
    borderRadius: 8,
    backgroundColor: "rgba(0,0,0,0.65)",
    alignItems: "center",
  },
  photoTypeChipActive: { backgroundColor: "rgba(233,123,21,0.25)", borderWidth: 1, borderColor: "rgba(233,123,21,0.7)" },
  photoTypeText: { color: colors.textPrimary, fontSize: 10, fontWeight: "600", letterSpacing: 0.5 },
  prefsCard: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.lg,
  },
  switchLink: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    alignSelf: "center",
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  switchLinkText: {
    color: colors.textMuted,
    fontSize: 11,
    textDecorationLine: "underline",
  },
});
