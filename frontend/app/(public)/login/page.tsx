import type { Metadata } from "next";
import React, { Suspense } from "react";
import { PublicListSkeleton } from "@/components/public/PublicStateBanner";
import { PublicSection } from "@/components/public/PublicSection";
import { PortalAccessNoticeView } from "@/features/public/auth-preview/PortalAccessNoticeView";

export const metadata: Metadata = {
  title: "Sign In",
  description:
    "Member portal access information for PsychHub clients and mental wellness practitioners.",
};

export default function LoginPreviewPage() {
  return (
    <Suspense
      fallback={
        <PublicSection surface="pearl" spacing="md">
          <PublicListSkeleton layout="list" count={1} />
        </PublicSection>
      }
    >
      <PortalAccessNoticeView mode="login" />
    </Suspense>
  );
}
