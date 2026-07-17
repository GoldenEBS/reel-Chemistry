/* eslint-disable react/no-unescaped-entities */
import React from "react";
import { ScrollView, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import ReelConnectionLogo from "../src/components/ReelConnectionLogo";
import { colors, spacing, typography } from "../src/theme";

export default function TermsScreen() {
  const router = useRouter();

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <View style={styles.header}>
        <TouchableOpacity
          testID="terms-back-btn"
          onPress={() => router.back()}
          style={styles.iconBtn}
        >
          <Ionicons name="chevron-back" size={22} color={colors.textPrimary} />
        </TouchableOpacity>
        <Text style={[typography.label, { color: colors.accent }]}>LEGAL</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView contentContainerStyle={styles.scroll}>
        <ReelConnectionLogo size={72} variant="wordmark" style={{ alignSelf: "center", marginBottom: spacing.lg }} />

        <Text style={typography.h1}>Terms of Service & Privacy Policy</Text>
        <Text style={styles.meta}>Effective June 2026 · Version 1.0</Text>

        <Section title="1. Who we are">
          <P>
            Reel Connection is an application-based community for people working in
            film, television, streaming, commercial, music-video, animation, and
            adjacent creative industries. "We", "our", and "Reel Connection" refer
            to Reel Connection LLC and its officers. "You" refers to any person who
            creates an account or accesses the service.
          </P>
        </Section>

        <Section title="2. Eligibility">
          <P>
            You must be at least 18 years old and legally able to enter into a
            binding contract in your jurisdiction. Reel Connection is not intended
            for minors. If we discover an account belongs to a person under 18, we
            will delete it without notice or refund.
          </P>
        </Section>

        <Section title="3. Your account">
          <P>
            You are responsible for the accuracy of your profile and for keeping
            your login credentials secret. You may not create more than one
            personal account, impersonate another person, or use the service on
            behalf of a business without written permission.
          </P>
        </Section>

        <Section title="4. Community standards">
          <P>Reel Connection is a professional-community first. You agree not to:</P>
          <Bullet>
            harass, threaten, stalk, or dox any user, whether on the platform or
            elsewhere as a result of contact made here
          </Bullet>
          <Bullet>
            send unsolicited sexual content, including images, in any private chat
            or crew chat
          </Bullet>
          <Bullet>
            use hate speech, slurs, or content targeting a person's race, gender,
            orientation, religion, disability, or national origin
          </Bullet>
          <Bullet>
            scam, phish, or use the service to promote pyramid schemes, casting
            fraud, or "pay to audition" arrangements
          </Bullet>
          <Bullet>
            scrape, mirror, or resell any user data or content pulled from the
            service
          </Bullet>
        </Section>

        <Section title="5. AI moderation — how it works">
          <P>
            To keep the community safe, Reel Connection uses automated
            classifiers powered by third-party AI services (currently Gemini via
            Emergent Integrations) to review private text messages for hostile
            tone, threats, harassment, and sustained use of aggressive language
            (including excessive capitalisation). This monitoring runs silently in
            the background of every private chat and every crew chat.
          </P>
          <P>
            Our AI only flags patterns of abuse. It does not read messages for
            marketing, ad targeting, or profile-building purposes. Human
            moderators only review a conversation after it has been flagged by the
            classifier or reported by a user. By using Reel Connection you consent
            to this automated review as a condition of participation.
          </P>
        </Section>

        <Section title="6. Video sessions">
          <P>
            Group video ("Crew Chat") sessions are held with a visible AI
            moderator present at all times. This moderator can see and hear the
            session and may end the call if participants engage in abusive
            behavior. Video sessions are not stored server-side once they end,
            except for a brief text log of moderation events (mute, remove, end
            call, etc.) which we retain for 90 days.
          </P>
        </Section>

        <Section title="7. Paid features & subscriptions">
          <P>
            Reel Connection offers optional paid tiers (Plus and Premium) and
            paid promotional slots (weekly Newsletter listings at a flat $50 per
            listing per week, non-prorated). All charges are processed by Stripe.
            Grandfathered pricing (Founding 500 and Second 500 Plus tiers) is
            preserved only while your subscription remains continuously active
            and is forfeited on cancellation, three (3) missed monthly payments,
            or downgrade to Free — subject to the upgrade/pause exceptions
            described in your Plus subscription confirmation.
          </P>
          <P>
            Newsletter listings must accurately describe the event. Listing a
            paid or ticketed event as "free" to avoid the listing fee will
            trigger immediate review and, on confirmation, an account ban and
            forfeiture of any active subscription without refund.
          </P>
        </Section>

        <Section title="8. Lapse-tier feature loss">
          <P>
            If your subscription lapses (unpaid) for four (4) months, incoming
            direct messages are hidden from your inbox until you resubscribe. At
            six (6) months, your account is locked from all platform features
            except reactivation. Owners and moderators are exempt from these
            timers.
          </P>
        </Section>

        <Section title="9. Referrals & crew tagging">
          <P>
            Every account is issued a personal referral code. Referring 10 users
            who complete onboarding grants you one month of free service
            (monthly subscribers) or one month credited toward your next
            annual renewal. Users referred with your code are automatically
            tagged as "crew" — additional crew tags require mutual acceptance
            between both parties.
          </P>
        </Section>

        <Section title="10. Content ownership">
          <P>
            You retain full ownership of any content you upload (photos, voice
            tags, video tags, prompt answers, newsletter flyers, portfolio
            links). By uploading, you grant Reel Connection a non-exclusive,
            worldwide, royalty-free license to display that content within the
            service for the sole purpose of operating the platform. This license
            terminates when you delete the content or your account.
          </P>
        </Section>

        <Section title="11. Data & privacy">
          <P>We collect only what we need to run the service:</P>
          <Bullet>Email, password hash, name, birth date (age only stored)</Bullet>
          <Bullet>Profile content you upload (photos, prompts, roles, industries, city)</Bullet>
          <Bullet>Activity you generate (likes, matches, messages, referrals)</Bullet>
          <Bullet>Payment metadata via Stripe (we never see or store your card number)</Bullet>
          <P>
            We do not sell your data. We share it only with (a) service providers
            we contract with (Stripe, our hosting provider, the AI moderation
            classifier), (b) law enforcement when required by a valid subpoena or
            court order, and (c) other users only in the specific ways your
            privacy settings allow.
          </P>
          <P>
            You may request a data export or complete deletion at any time by
            emailing privacy@reelconnection.app. Deletion requests are honored
            within 30 days.
          </P>
        </Section>

        <Section title="12. Termination">
          <P>
            We may suspend or terminate your account at any time if you violate
            these Terms. You may delete your account at any time from Profile →
            Settings. On deletion, your public profile is removed immediately and
            all associated data is purged within 30 days, except for records we
            are legally required to keep (e.g. financial records for 7 years).
          </P>
        </Section>

        <Section title="13. Disclaimers">
          <P>
            Reel Connection is provided "as is". We make no representations that
            you will find a match, a job, a collaborator, or a friend on the
            platform. Introductions made here are your responsibility to vet.
            Meet in public. Do not send money to people you have not met in
            person. We are not liable for damages arising from your interactions
            with other users on or off the platform.
          </P>
        </Section>

        <Section title="14. Changes to these Terms">
          <P>
            We may update these Terms as the platform grows. Material changes
            will be announced in-app at least seven days before taking effect.
            Continued use after the effective date constitutes acceptance.
          </P>
        </Section>

        <Section title="15. Contact">
          <P>
            Support: support@reelconnection.app{"\n"}
            Privacy / data requests: privacy@reelconnection.app{"\n"}
            Trust & safety: trust@reelconnection.app
          </P>
        </Section>

        <Text style={styles.footer}>Last updated June 2026 · Reel Connection LLC</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <View style={{ marginTop: spacing.xl, gap: spacing.sm }}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {children}
    </View>
  );
}

function P({ children }: { children: React.ReactNode }) {
  return <Text style={styles.paragraph}>{children}</Text>;
}

function Bullet({ children }: { children: React.ReactNode }) {
  return (
    <View style={styles.bulletRow}>
      <Text style={styles.bulletDot}>•</Text>
      <Text style={[styles.paragraph, { flex: 1 }]}>{children}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  iconBtn: {
    width: 40, height: 40, borderRadius: 20,
    alignItems: "center", justifyContent: "center",
    borderWidth: 1, borderColor: colors.border,
  },
  scroll: { padding: spacing.lg, paddingBottom: spacing.xxxl, maxWidth: 720, width: "100%", alignSelf: "center" },
  meta: { color: colors.textMuted, fontSize: 13, marginTop: 4 },
  sectionTitle: { color: colors.textPrimary, fontSize: 17, fontWeight: "700", letterSpacing: 0.3 },
  paragraph: { color: colors.textSecondary, fontSize: 15, lineHeight: 22, marginTop: 4 },
  bulletRow: { flexDirection: "row", gap: 8, alignItems: "flex-start" },
  bulletDot: { color: colors.accent, fontSize: 15, lineHeight: 22 },
  footer: { color: colors.textDim, fontSize: 12, textAlign: "center", marginTop: spacing.xxl },
});
