import type { Metadata } from "next";
import React, { Suspense } from "react";
import { PublicListSkeleton } from "@/components/public/PublicStateBanner";
import { PublicSection } from "@/components/public/PublicSection";
import { ProgrammesCatalogView } from "@/features/public/programmes/ProgrammesCatalogView";

export const metadata: Metadata = {
  title: "Programmes",
  description:
    "Explore structured, self-paced mental wellness learning programmes created by verified professionals on PsychHub.",
};

export default function ProgrammesPage() {
  return (
    <Suspense
      fallback={
        <PublicSection surface="pearl" spacing="md">
          <PublicListSkeleton layout="grid" count={6} />
        </PublicSection>
      }
    >
      <ProgrammesCatalogView />
    </Suspense>
  );
}
