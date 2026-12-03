import type { Metadata } from "next";
import { Inter, Manrope } from "next/font/google";
import { SessionProvider } from "@/features/auth/SessionProvider";
import "./globals.css";

/**
 * Build-time self-hosted Google Fonts (Brand Guidelines §04 & BRAND-DEC-05 Option A).
 * Zero runtime third-party requests to fonts.googleapis.com from client browsers.
 */
const manrope = Manrope({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--ph-font-display",
  display: "swap",
});

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--ph-font-body",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PsychHub — Frontend Foundation & Design System (PH-FE-001)",
  description:
    "PsychHub frontend architecture, approved brand tokens, design system primitives, and backend integration foundation.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${manrope.variable} ${inter.variable}`}>
      <body className="min-h-screen bg-[var(--ph-color-pearl)] text-[var(--ph-color-text-primary)] antialiased">
        <SessionProvider>{children}</SessionProvider>
      </body>
    </html>
  );
}
