import type { Metadata } from "next";
import { AboutPageView } from "@/features/public/about/AboutPageView";

export const metadata: Metadata = {
  title: "About PsychHub",
  description:
    "Learn how PsychHub brings together qualified mental wellness professionals and structured self-guided learning programmes in one calm platform.",
};

export default function AboutPage() {
  return <AboutPageView />;
}
