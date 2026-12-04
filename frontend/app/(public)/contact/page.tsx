import type { Metadata } from "next";
import { ContactPageView } from "@/features/public/contact/ContactPageView";

export const metadata: Metadata = {
  title: "Contact Us",
  description:
    "Send a general platform question or enquiry to the PsychHub team.",
};

export default function ContactPage() {
  return <ContactPageView />;
}
