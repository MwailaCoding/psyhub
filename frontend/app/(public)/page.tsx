import type { Metadata } from "next";
import { HomePageView } from "@/features/public/home/HomePageView";

export const metadata: Metadata = {
  title: "PsychHub — Learn • Connect • Thrive",
  description:
    "Discover verified mental wellness professionals and structured self-paced learning programmes in one calm, trusted digital space.",
};

export default function PublicHomePage() {
  return <HomePageView />;
}
