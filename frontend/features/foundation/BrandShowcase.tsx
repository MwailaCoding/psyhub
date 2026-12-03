import React from "react";
import { BrandLogo } from "@/components/brand/BrandLogo";
import { Grid } from "@/components/layout/Grid";
import { Stack } from "@/components/layout/Stack";
import { Badge } from "@/components/ui/Badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Heading, Text } from "@/components/ui/Typography";

const CORE_COLOURS = [
  { name: "Midnight Navy", hex: "#0B1F3B", role: "Primary", textClass: "text-white" },
  { name: "Slate Blue", hex: "#2F4E73", role: "Secondary", textClass: "text-white" },
  { name: "Soft Gold", hex: "#D4A94F", role: "Accent only", textClass: "text-[#0B1F3B]" },
  { name: "Pearl", hex: "#F8F6EF", role: "Primary light canvas", textClass: "text-[#0B1F3B]" },
  { name: "Cool Grey", hex: "#A7B7C7", role: "Supporting neutral (dark)", textClass: "text-[#0B1F3B]" },
];

const UI_NEUTRALS = [
  { name: "Primary Text", hex: "#172335", role: "Body & UI copy", textClass: "text-white" },
  { name: "Secondary Text", hex: "#5D6875", role: "Metadata & helper copy", textClass: "text-white" },
  { name: "White Surface", hex: "#FFFFFF", role: "Cards, modals, inputs", textClass: "text-[#172335]" },
  { name: "Muted Surface", hex: "#F1F3F5", role: "Table headers, subtle panels", textClass: "text-[#172335]" },
  { name: "Default Border", hex: "#E1E5EA", role: "Card & table dividers", textClass: "text-[#172335]" },
];

export function BrandShowcase() {
  return (
    <Stack gap="6">
      <Card surface="white" padding="lg">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>Official Brand Palette &amp; Functional Neutrals</CardTitle>
            <Badge variant="gold-accent">PH-IMPL-001 Verified Tokens</Badge>
          </div>
          <CardDescription>
            5 core brand colours and 5 functional UI neutrals transcribed verbatim from{" "}
            <code>public/brand/tokens/psychhub-tokens.css</code>.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Stack gap="5">
            <div>
              <Text variant="supporting" tone="secondary" className="mb-3 font-semibold">
                Core Brand Colours
              </Text>
              <Grid cols={4} gap="4">
                {CORE_COLOURS.map((swatch) => (
                  <div
                    key={swatch.name}
                    className="overflow-hidden rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-white"
                  >
                    <div
                      className={`flex h-16 items-end p-3 text-xs font-mono font-semibold ${swatch.textClass}`}
                      style={{ backgroundColor: swatch.hex }}
                    >
                      {swatch.hex}
                    </div>
                    <div className="p-3">
                      <p className="text-[14px] font-semibold text-[var(--ph-color-midnight-navy)]">
                        {swatch.name}
                      </p>
                      <p className="text-[12px] text-[var(--ph-color-text-secondary)]">
                        {swatch.role}
                      </p>
                    </div>
                  </div>
                ))}
              </Grid>
            </div>

            <div>
              <Text variant="supporting" tone="secondary" className="mb-3 font-semibold">
                Functional Interface Neutrals
              </Text>
              <Grid cols={4} gap="4">
                {UI_NEUTRALS.map((swatch) => (
                  <div
                    key={swatch.name}
                    className="overflow-hidden rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-white"
                  >
                    <div
                      className={`flex h-14 items-end p-3 text-xs font-mono font-semibold border-b border-[var(--ph-color-border)] ${swatch.textClass}`}
                      style={{ backgroundColor: swatch.hex }}
                    >
                      {swatch.hex}
                    </div>
                    <div className="p-3">
                      <p className="text-[14px] font-semibold text-[var(--ph-color-midnight-navy)]">
                        {swatch.name}
                      </p>
                      <p className="text-[12px] text-[var(--ph-color-text-secondary)]">
                        {swatch.role}
                      </p>
                    </div>
                  </div>
                ))}
              </Grid>
            </div>
          </Stack>
        </CardContent>
      </Card>

      <Card surface="white" padding="lg">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>Approved Staging Logo Lockups (Polarity &amp; Aspect Ratio 3.034:1)</CardTitle>
            <Badge variant="success">6 Staging Assets • 0 Quarantined</Badge>
          </div>
          <CardDescription>
            Full horizontal PNG lockups only (<code>&gt;= 240px</code> wide). Quarantined traces,
            defective symbol crops, icons, and favicons are strictly excluded.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Grid cols={2} gap="5">
            <div className="rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] p-6">
              <Text variant="caption" tone="secondary" className="mb-3 font-semibold uppercase tracking-wider">
                Pearl Surface (#F8F6EF) — Full Colour (800w)
              </Text>
              <BrandLogo surface="pearl" variant="full-colour-800w" width={280} withClearSpace />
            </div>

            <div className="rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-6">
              <Text variant="caption" tone="secondary" className="mb-3 font-semibold uppercase tracking-wider">
                White Surface (#FFFFFF) — Full Colour (1200w)
              </Text>
              <BrandLogo surface="white" variant="full-colour-1200w" width={280} withClearSpace />
            </div>

            <div className="rounded-[var(--ph-radius-md)] bg-[var(--ph-color-midnight-navy)] p-6">
              <Text variant="caption" tone="cool-grey" className="mb-3 font-semibold uppercase tracking-wider">
                Midnight Navy Surface (#0B1F3B) — Monochrome White Only
              </Text>
              <BrandLogo surface="navy" width={280} withClearSpace />
            </div>

            <div className="rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-6">
              <Text variant="caption" tone="secondary" className="mb-3 font-semibold uppercase tracking-wider">
                White Surface (#FFFFFF) — Monochrome Midnight Navy
              </Text>
              <BrandLogo surface="white" variant="midnight-navy" width={280} withClearSpace />
            </div>
          </Grid>
        </CardContent>
      </Card>

      <Card surface="white" padding="lg">
        <CardHeader>
          <CardTitle>Typography, Spacing &amp; Radius Foundations</CardTitle>
          <CardDescription>
            Self-hosted build-time <strong>Manrope</strong> (headings) and <strong>Inter</strong>{" "}
            (body/interface) with responsive clamp scales and restrained radii.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Stack gap="4">
            <div className="rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] p-5 space-y-2">
              <Heading level="h1">H1 Heading — Manrope Bold (36–44px)</Heading>
              <Heading level="h2">H2 Section Heading — Manrope Bold (28–36px)</Heading>
              <Heading level="h3" tone="slate">
                H3 Subsection — Slate Blue (22–28px)
              </Heading>
              <Heading level="h4">H4 Card Title — Manrope SemiBold (18–22px)</Heading>
              <Text variant="body">
                Body Copy (Inter, 15–17px): Calm, accessible mental wellness interface text on Pearl
                and White surfaces with WCAG 2.2 AA contrast.
              </Text>
              <Text variant="supporting" tone="secondary">
                Supporting Text (Inter, 13–14px): Helper descriptions, timestamps, and metadata.
              </Text>
            </div>
          </Stack>
        </CardContent>
      </Card>
    </Stack>
  );
}
