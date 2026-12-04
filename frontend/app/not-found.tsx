import type { Metadata } from "next";
import React from "react";
import { PublicFooter } from "@/components/public/PublicFooter";
import { PublicHeader } from "@/components/public/PublicHeader";
import { PublicUnavailableState } from "@/components/public/PublicUnavailableState";

export const metadata: Metadata = {
  title: "Page Not Found",
  description:
    "The page you requested may have moved or is no longer available on PsychHub.",
};

/**
 * PUB-13 Global Not Found Page (`app/not-found.tsx`).
 * Reproduces `PUB-13_not-found-unavailable.png` with canonical PublicHeader and PublicFooter.
 */
export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col overflow-x-clip bg-[var(--ph-color-pearl)] text-[var(--ph-color-text-primary)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:rounded-[var(--ph-radius-md)] focus:bg-[var(--ph-color-midnight-navy)] focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-[var(--ph-color-surface-white)] focus:shadow-[var(--ph-ui-shadow-md)]"
      >
        Skip to main content
      </a>

      <PublicHeader />

      <main id="main-content" tabIndex={-1} className="flex-1 focus:outline-none">
        <PublicUnavailableState scenario="not-found" />
      </main>

      <PublicFooter />
    </div>
  );
}
