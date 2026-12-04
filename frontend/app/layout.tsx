import type { Metadata } from "next";
import "@fontsource/manrope/400.css";
import "@fontsource/manrope/500.css";
import "@fontsource/manrope/600.css";
import "@fontsource/manrope/700.css";
import "@fontsource/manrope/800.css";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import { SessionProvider } from "@/features/auth/SessionProvider";
import "./globals.css";

/**
 * Self-hosted @fontsource font packages (Brand Guidelines §04 & BRAND_TOKEN_REFERENCE §7 Option B).
 * Guarantees zero runtime or build-time dependency on external Google Fonts CDN.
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
