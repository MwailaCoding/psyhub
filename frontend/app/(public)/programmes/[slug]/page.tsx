import type { Metadata } from "next";
import React, { Suspense } from "react";
import { PublicListSkeleton } from "@/components/public/PublicStateBanner";
import { PublicSection } from "@/components/public/PublicSection";
import { ProgrammeDetailView } from "@/features/public/programme-detail/ProgrammeDetailView";

export const metadata: Metadata = {
  title: "Programme Detail",
  description:
    "Inspect programme modules, sample lesson previews, creator overview, and enrolment guidance on PsychHub.",
};

export default async function ProgrammeDetailPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;

  return (
    <Suspense
      fallback={
        <PublicSection surface="pearl" spacing="md">
          <PublicListSkeleton layout="list" count={3} />
        </PublicSection>
      }
    >
      <ProgrammeDetailView slug={slug} />
    </Suspense>
  );
}
