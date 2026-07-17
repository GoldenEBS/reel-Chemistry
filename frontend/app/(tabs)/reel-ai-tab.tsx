import React from "react";
import { Redirect } from "expo-router";

/**
 * Placeholder route so the tab bar can render a "Reel AI" entry next to
 * Profile. The real chat screen lives at `/reel-ai` (outside the tab
 * group). If a user somehow lands here directly we redirect them there;
 * normally the tabPress listener in _layout.tsx intercepts the press.
 */
export default function ReelAiTab() {
  return <Redirect href="/reel-ai" />;
}
