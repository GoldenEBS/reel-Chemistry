export type ConnectionIntent = "dating" | "friends" | "collaborate" | "open";

export const CONNECTION_INTENTS: {
  id: ConnectionIntent;
  label: string;
  color: string;
  description: string;
}[] = [
  { id: "dating", label: "Here to Date", color: "#E85D75", description: "Looking for romance with a fellow creative." },
  { id: "friends", label: "Here for Friends", color: "#4A90D9", description: "Platonic connections and industry friendships." },
  { id: "collaborate", label: "Here to Collaborate", color: "#F5A623", description: "Find crew, co-creators, and project partners." },
  { id: "open", label: "Open to Everything", color: "#7B61FF", description: "Dating, friends, collabs — open to where it goes." },
];

export const DATING_SERIOUSNESS = ["Long-term", "Short-term", "Casual", "Figuring it out"];

export const intentMeta = (id?: string | null) =>
  CONNECTION_INTENTS.find((i) => i.id === id);

export const needsSeriousness = (id?: string | null) =>
  id === "dating" || id === "open";
