import type { Metadata } from "next";
import { PrivacyPageView } from "@/features/public/privacy/PrivacyPageView";

export const metadata: Metadata = {
  title: "Privacy Notice",
  description:
    "Read how PsychHub handles personal information, session privacy, cookie authentication, and age safeguarding.",
};

export default function PrivacyPage() {
  return <PrivacyPageView />;
}
