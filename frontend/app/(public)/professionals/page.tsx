import type { Metadata } from "next";
import React, { Suspense } from "react";
import { PublicListSkeleton } from "@/components/public/PublicStateBanner";
import { PublicSection } from "@/components/public/PublicSection";
import { ProfessionalsDirectoryView } from "@/features/public/professionals/ProfessionalsDirectoryView";

export const metadata: Metadata = {
  title: "Find a Professional",
  description:
    "Browse verified mental wellness professionals, compare consultation options, and explore services tailored to your needs.",
};

export default function ProfessionalsPage() {
  return (
    <Suspense
      fallback={
        <PublicSection surface="pearl" spacing="md">
          <PublicListSkeleton layout="list" count={3} />
        </PublicSection>
      }
    >
      <ProfessionalsDirectoryView />
    </Suspense>
  );
}
