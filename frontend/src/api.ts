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
