import type { Metadata } from "next";
import React, { Suspense } from "react";
import { PublicListSkeleton } from "@/components/public/PublicStateBanner";
import { PublicSection } from "@/components/public/PublicSection";
import { ProfessionalProfileView } from "@/features/public/professional-profile/ProfessionalProfileView";

export const metadata: Metadata = {
  title: "Professional Profile",
  description:
    "View practitioner overview, consultation services, session duration, and booking guidance on PsychHub.",
};

export default async function ProfessionalProfilePage({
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
      <ProfessionalProfileView slugOrId={slug} />
    </Suspense>
  );
}
