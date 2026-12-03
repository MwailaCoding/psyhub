import React from "react";
import { BrandLogo } from "@/components/brand/BrandLogo";
import { Container } from "@/components/layout/Container";
import { Stack } from "@/components/layout/Stack";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Heading, Text } from "@/components/ui/Typography";
import { BackendConnectionPanel } from "@/features/foundation/BackendConnectionPanel";
import { BrandShowcase } from "@/features/foundation/BrandShowcase";
import { ComponentShowcase } from "@/features/foundation/ComponentShowcase";

/**
 * PH-FE-001 Internal Frontend Foundation & Design System Workbench.
 *
 * GOVERNANCE NOTICE:
 * Public-facing website screens (PUB-01 Homepage through PUB-13 404) are
 * intentionally NOT implemented here and remain gated on Lead Architect
 * approval of PH-FE-001 before PH-FE-002 begins.
 */
export default function FoundationWorkbenchPage() {
  return (
    <div className="min-h-screen bg-[var(--ph-color-pearl)]">
      <header className="border-b border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)]">
        <Container className="flex flex-wrap items-center justify-between gap-4 py-4">
          <BrandLogo surface="white" variant="full-colour-800w" width={240} />
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="navy">PH-FE-001 Foundation</Badge>
            <Badge variant="gold-accent">Staging Assets Only</Badge>
            <Badge variant="warning">Public Screens Locked Until PH-FE-002</Badge>
          </div>
        </Container>
      </header>

      <main className="py-8 sm:py-10">
        <Container>
          <Stack gap="8">
            <section className="rounded-[var(--ph-radius-lg)] bg-[var(--ph-color-midnight-navy)] p-6 sm:p-8 text-white">
              <Stack gap="3">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <BrandLogo surface="navy" width={260} />
                  <Badge variant="gold-accent">Lead Architect Gate</Badge>
                </div>
                <Heading level="h1" tone="inverse">
                  PsychHub Frontend Foundation &amp; Design System
                </Heading>
                <Text variant="body" tone="cool-grey" className="max-w-3xl">
                  Internal engineering checkpoint verifying Next.js 15, TypeScript, Tailwind CSS v4,
                  PH-IMPL-001 brand tokens, staging-approved horizontal logos, reusable WCAG 2.2 AA
                  primitives, and live FastAPI backend integration.
                </Text>
              </Stack>
            </section>

            <Alert variant="warning" title="Scope Boundary — PH-FE-001">
              This workbench is an internal foundation verification surface only. The public
              homepage (<code>PUB-01</code>) and 13 public website screens are intentionally deferred
              to <code>PH-FE-002</code> pending Lead Architect approval.
            </Alert>

            <BackendConnectionPanel />
            <BrandShowcase />
            <ComponentShowcase />
          </Stack>
        </Container>
      </main>
    </div>
  );
}
