import type { Metadata } from "next";
import { ServicesPageView } from "@/features/public/services/ServicesPageView";

export const metadata: Metadata = {
  title: "Services",
  description:
    "Explore PsychHub's two core pathways: connecting with verified mental wellness professionals and enrolling in structured self-paced programmes.",
};

export default function ServicesPage() {
  return <ServicesPageView />;
}
