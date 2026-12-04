import type { Metadata } from "next";
import { TermsPageView } from "@/features/public/terms/TermsPageView";

export const metadata: Metadata = {
  title: "Terms & Policies",
  description:
    "Understand the terms and platform policies governing your use of PsychHub services and learning programmes.",
};

export default function TermsPage() {
  return <TermsPageView />;
}
