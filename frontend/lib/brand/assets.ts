/**
 * PsychHub Approved Staging Brand Assets Registry (PH-IMPL-001)
 *
 * GOVERNANCE:
 * - Only the 6 verified horizontal PNG logos in /brand/logos/ are approved for staging.
 * - Quarantined assets (non-authoritative/, icons/, favicons/, *-trace.svg, *-crop-defect.png,
 *   *-upscaled.png) are strictly prohibited and excluded from this registry.
 * - Native horizontal aspect ratio is locked to 1344 / 443 (~3.034 : 1).
 * - Full horizontal lockup with tagline must never render below 240px wide.
 */

export type ApprovedLogoVariant =
  | "full-colour"
  | "full-colour-1200w"
  | "full-colour-800w"
  | "white"
  | "midnight-navy"
  | "black";

export type BrandSurfacePolarity = "light" | "dark";

export interface ApprovedLogoAsset {
  readonly variant: ApprovedLogoVariant;
  readonly src: string;
  readonly width: number;
  readonly height: number;
  readonly aspectRatio: number;
  readonly polarity: BrandSurfacePolarity;
  readonly allowedSurfaces: readonly string[];
  readonly sha256: string;
  readonly label: string;
}

export const LOGO_HORIZONTAL_MIN_WIDTH_PX = 240;
export const LOGO_HORIZONTAL_ASPECT_RATIO = 1344 / 443;

export const APPROVED_STAGING_LOGOS: Record<ApprovedLogoVariant, ApprovedLogoAsset> = {
  "full-colour": {
    variant: "full-colour",
    src: "/brand/logos/psychhub-logo-horizontal-full-colour.png",
    width: 1344,
    height: 443,
    aspectRatio: 1344 / 443,
    polarity: "light",
    allowedSurfaces: ["pearl", "white", "muted"],
    sha256: "3ff6a2b3f02a5a0023c92cdfec9fcb0a37e579cd7ddb5c4107adcf9cae699c96",
    label: "Full Colour Horizontal (Native 1344x443)",
  },
  "full-colour-1200w": {
    variant: "full-colour-1200w",
    src: "/brand/logos/psychhub-logo-horizontal-full-colour-1200w.png",
    width: 1200,
    height: 396,
    aspectRatio: 1200 / 396,
    polarity: "light",
    allowedSurfaces: ["pearl", "white", "muted"],
    sha256: "9117b93a76cd0fe5812762ccd68fed166bc6d1ee881938f5e698855ebd0d7171",
    label: "Full Colour Horizontal (High-DPI 1200w)",
  },
  "full-colour-800w": {
    variant: "full-colour-800w",
    src: "/brand/logos/psychhub-logo-horizontal-full-colour-800w.png",
    width: 800,
    height: 264,
    aspectRatio: 800 / 264,
    polarity: "light",
    allowedSurfaces: ["pearl", "white", "muted"],
    sha256: "642297741d2d05b34e800bd9a0d72b18d5cc05d0c1be8a7e80ae9820af81e9e1",
    label: "Full Colour Horizontal (Standard Web 800w)",
  },
  white: {
    variant: "white",
    src: "/brand/logos/psychhub-logo-horizontal-white.png",
    width: 1344,
    height: 443,
    aspectRatio: 1344 / 443,
    polarity: "dark",
    allowedSurfaces: ["navy", "slate"],
    sha256: "174fe4727ace54e27cbc9decd524b1fa9b6a9196c58f8ce0af4e9fb904f0904a",
    label: "Monochrome White Horizontal (Dark Surfaces)",
  },
  "midnight-navy": {
    variant: "midnight-navy",
    src: "/brand/logos/psychhub-logo-horizontal-midnight-navy.png",
    width: 1344,
    height: 443,
    aspectRatio: 1344 / 443,
    polarity: "light",
    allowedSurfaces: ["pearl", "white", "muted"],
    sha256: "5b50cf07e77d78372fbfe6603e7c39249b789b1d95d9df309d9278ec5591ff9",
    label: "Monochrome Midnight Navy Horizontal (Light Surfaces)",
  },
  black: {
    variant: "black",
    src: "/brand/logos/psychhub-logo-horizontal-black.png",
    width: 1344,
    height: 443,
    aspectRatio: 1344 / 443,
    polarity: "light",
    allowedSurfaces: ["white"],
    sha256: "69d28348129adfa468003f39aedb2483555412a602e42337520e34b3cafa9807",
    label: "Monochrome Black Horizontal (B&W Print / White Surface)",
  },
};

export function resolveLogoForSurface(
  surface: "pearl" | "white" | "muted" | "navy" | "slate",
  preferredVariant?: ApprovedLogoVariant,
): ApprovedLogoAsset {
  if (surface === "navy" || surface === "slate") {
    return APPROVED_STAGING_LOGOS.white;
  }
  if (preferredVariant && APPROVED_STAGING_LOGOS[preferredVariant].polarity === "light") {
    if (preferredVariant === "black" && surface !== "white") {
      return APPROVED_STAGING_LOGOS["full-colour-800w"];
    }
    return APPROVED_STAGING_LOGOS[preferredVariant];
  }
  return APPROVED_STAGING_LOGOS["full-colour-800w"];
}
