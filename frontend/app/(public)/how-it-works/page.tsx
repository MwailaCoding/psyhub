import type { Metadata } from "next";
import { HowItWorksPageView } from "@/features/public/how-it-works/HowItWorksPageView";

export const metadata: Metadata = {
  title: "How It Works",
  description:
    "Explore PsychHub's two pathways: find a verified mental wellness professional or start a self-paced mental wellness programme.",
};

export default function HowItWorksPage() {
  return <HowItWorksPageView />;
}
