import type { Metadata } from "next";
import { FaqsPageView } from "@/features/public/faqs/FaqsPageView";

export const metadata: Metadata = {
  title: "FAQs",
  description:
    "Search answers to common questions about PsychHub professionals, learning programmes, eligibility, privacy, and payments.",
};

export default function FaqsPage() {
  return <FaqsPageView />;
}
