import axios from "axios";
import AsyncStorage from "@react-native-async-storage/async-storage";

const BASE_URL = `${process.env.EXPO_PUBLIC_BACKEND_URL}/api`;

export const api = axios.create({
  baseURL: BASE_URL,
  timeout: 20000,
});

api.interceptors.request.use(async (config) => {
  const token = await AsyncStorage.getItem("session_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export const storage = {
  async setToken(token: string) {
    await AsyncStorage.setItem("session_token", token);
  },
  async getToken() {
    return AsyncStorage.getItem("session_token");
  },
  async clearToken() {
    await AsyncStorage.removeItem("session_token");
  },
};

export type User = {
  user_id: string;
  email: string;
  name: string;
  picture?: string;
  auth_provider: string;
  onboarding_complete: boolean;
  created_at: string;
  role?: "USER" | "MODERATOR" | "OWNER";
  membership_tier?: "FREE" | "PLUS" | "PREMIUM";
  subscription_status?: "active" | "inactive" | "cancelled" | "trialing" | "past_due";
  intent_locked_until?: string | null;
};

export type Profile = {
  user_id: string;
  name: string;
  genre?: string;
  age?: number;
  gender?: string;
  orientation?: string;
  city?: string;
  state?: string;
  location?: string;
  bio?: string;
  connection_intent?: string;
  dating_seriousness?: string[];
  work_style?: string;
  travel_frequency?: string;
  currently_working_on?: string;
  portfolio_url?: string;
  roles: string[];
  industries: string[];
  photos: { id: string; url?: string; data?: string; order: number }[];
  prompt_answers: { prompt_id: string; question: string; answer: string }[];
  icebreakers: { id: string; question: string }[];
  voice_tag?: { data: string; duration?: number } | null;
  preferences: Record<string, any>;
  onboarding_complete: boolean;
  intent_locked_until?: string | null;
};

// Membership / pricing types (Phase 1)
export type MembershipTier = "FREE" | "PLUS" | "PREMIUM";
export type SubscriptionStatus = "active" | "inactive" | "cancelled" | "trialing" | "past_due";

export type MembershipPlan = {
  id: string;
  name: string;
  tier_level: MembershipTier;
  price_monthly: number | null;
  price_annual: number | null;
  billing_interval: "monthly" | "annual" | null;
  is_active: boolean;
  is_grandfathered_plan: boolean;
  grandfather_group_name: string | null;
  max_subscribers_allowed: number | null;
};

export type GrandfatherTracker = {
  group_name: string;
  tier_name: string;
  price_monthly: number | null;
  price_annual: number | null;
  subscriber_start_number: number;
  subscriber_end_number: number | null;
  current_count: number;
  remaining: number | null;
  is_full: boolean;
};

export type TierFeatureMatrix = {
  [tier in MembershipTier]: {
    highlights: string[];
    chat_rooms: { label: string; moderator_scheduled: boolean }[];
    excluded: string[];
  };
};

export type PlansResponse = {
  plans: MembershipPlan[];
  grandfather_tracker: GrandfatherTracker[];
  tier_features: TierFeatureMatrix;
};

export type SubscriptionSummary = {
  role: "USER" | "MODERATOR" | "OWNER";
  membership_tier: MembershipTier;
  subscription_status: SubscriptionStatus;
  effective_access_tier: MembershipTier;
  subscription: Record<string, any> | null;
  has_stripe_customer?: boolean;
  lapse?: {
    msg_visibility_locked: boolean;
    account_locked: boolean;
    days_since_lapse: number;
  };
};

export type MatchSummary = {
  match_id: string;
  matched_at: string;
  other_user: {
    user_id: string;
    name: string;
    age?: number;
    photos: { id: string; url?: string; data?: string; order: number }[];
    roles: string[];
    connection_intent?: string;
  };
  last_message?: {
    id: string;
    sender_id: string;
    message_text: string;
    created_at: string;
  } | null;
};

export type Message = {
  id: string;
  match_id: string;
  sender_id: string;
  message_text: string;
  created_at: string;
};
