import type { Metadata } from "next";
import "@fontsource/lora/400.css";
import "@fontsource/lora/500.css";
import "@fontsource/lora/600.css";
import "@fontsource/lora/700.css";
import "@fontsource/lora/400-italic.css";
import "@fontsource/lora/600-italic.css";
import "@fontsource/plus-jakarta-sans/400.css";
import "@fontsource/plus-jakarta-sans/500.css";
import "@fontsource/plus-jakarta-sans/600.css";
import "@fontsource/plus-jakarta-sans/700.css";
import { SessionProvider } from "@/features/auth/SessionProvider";
import "./globals.css";

/**
 * Self-hosted @fontsource therapeutic editorial font pairing (Lora + Plus Jakarta Sans).
 * Zero runtime or build-time dependency on external Google Fonts CDN.
 */
export const metadata: Metadata = {
  title: {
    default: "PsychHub — Trusted Psychological Support & Structured Learning",
    template: "%s | PsychHub",
  },
  description:
    "Explore clear pathways for structured self-guided psychological programmes and one-to-one support with qualified professionals on PsychHub.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[var(--ph-color-pearl)] text-[var(--ph-color-text-primary)] antialiased">
        <SessionProvider>{children}</SessionProvider>
      </body>
    </html>
  );
}
