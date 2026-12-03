import React, { useId } from "react";
import { cn } from "@/lib/utils/cn";

export type PublicArtworkVariant =
  | "hero-profile"
  | "leaf-cluster"
  | "corner-wave"
  | "signpost-404"
  | "programme-cover";

export type PublicProgrammeCoverTheme =
  | "botanical"
  | "sunrise"
  | "stones"
  | "pathway"
  | "connection"
  | "moonlight";

export interface PublicArtworkProps {
  variant: PublicArtworkVariant;
  tone?: "slate" | "gold" | "mixed";
  /** Circular soft-blue aura backdrop behind leaf-cluster (e.g. PUB-09 FAQs hero). */
  framed?: boolean;
  /** Deterministic seed or explicit theme for programme-cover variant. */
  coverSeed?: string;
  coverTheme?: PublicProgrammeCoverTheme;
  /** Accessible label; omitted (aria-hidden) when artwork is purely decorative. */
  alt?: string;
  className?: string;
}

const COVER_THEMES: readonly PublicProgrammeCoverTheme[] = [
  "botanical",
  "sunrise",
  "stones",
  "pathway",
  "connection",
  "moonlight",
];

function resolveCoverTheme(
  seed?: string,
  explicitTheme?: PublicProgrammeCoverTheme,
): PublicProgrammeCoverTheme {
  if (explicitTheme) return explicitTheme;
  if (!seed) return "botanical";
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return COVER_THEMES[hash % COVER_THEMES.length];
}

/**
 * Bespoke inline brand-palette SVGs matching approved PUB-01..PUB-13 line-art
 * and botanical visual language. Uses exclusively official CSS palette variables
 * (`--ph-color-midnight-navy`, `--ph-color-slate-blue`, `--ph-color-soft-gold`,
 * `--ph-color-pearl`, `--ph-color-cool-grey`) and zero quarantined brand files.
 */
export function PublicArtwork({
  variant,
  tone = "mixed",
  framed = false,
  coverSeed,
  coverTheme,
  alt,
  className,
}: PublicArtworkProps) {
  const uid = useId().replace(/:/g, "");
  const a11yProps = alt
    ? { role: "img" as const, "aria-label": alt }
    : { "aria-hidden": true as const };

  if (variant === "hero-profile") {
    return (
      <svg
        viewBox="0 0 440 340"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn("h-auto w-full select-none", className)}
        data-artwork-variant="hero-profile"
        {...a11yProps}
      >
        <defs>
          <linearGradient id={`${uid}-slate`} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="var(--ph-color-slate-blue)" stopOpacity="0.95" />
            <stop offset="100%" stopColor="var(--ph-color-midnight-navy)" stopOpacity="0.95" />
          </linearGradient>
          <linearGradient id={`${uid}-gold`} x1="0%" y1="100%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="var(--ph-color-soft-gold)" stopOpacity="0.72" />
            <stop offset="100%" stopColor="var(--ph-color-soft-gold)" stopOpacity="1" />
          </linearGradient>
        </defs>

        {/* Soft organic ambient ovals */}
        <circle
          cx="225"
          cy="168"
          r="128"
          fill="var(--ph-color-soft-gold)"
          fillOpacity="0.12"
        />
        <ellipse
          cx="332"
          cy="202"
          rx="96"
          ry="112"
          fill="var(--ph-color-cool-grey)"
          fillOpacity="0.22"
        />

        {/* Gold botanical leaf (left) */}
        <path
          d="M204 268C144 238 112 186 116 118C178 130 214 178 212 254"
          fill={`url(#${uid}-gold)`}
        />
        <path
          d="M204 268C172 214 150 170 132 136"
          stroke="var(--ph-color-pearl)"
          strokeOpacity="0.55"
          strokeWidth="1.5"
          strokeLinecap="round"
        />

        {/* Slate/Navy large foreground leaf (left-bottom) */}
        <path
          d="M200 282C132 272 82 232 76 174C138 174 188 210 202 274"
          fill={`url(#${uid}-slate)`}
        />

        {/* Minimalist human profile silhouette line-art */}
        <path
          d="M286 44C254 58 240 84 242 110C244 128 232 140 219 152C213 158 217 166 226 169C232 171 232 178 228 183C234 188 233 194 229 199C233 206 240 211 251 213C265 216 267 232 260 250C250 274 242 292 240 314"
          stroke="var(--ph-color-midnight-navy)"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {/* Slate/Navy leaf (right) */}
        <path
          d="M276 286C290 218 334 166 406 144C400 218 352 272 284 290"
          fill={`url(#${uid}-slate)`}
        />
        <path
          d="M280 286C324 234 358 194 388 162"
          stroke="var(--ph-color-cool-grey)"
          strokeOpacity="0.55"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </svg>
    );
  }

  if (variant === "leaf-cluster") {
    return (
      <svg
        viewBox="0 0 280 240"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn("h-auto w-full select-none", className)}
        data-artwork-variant="leaf-cluster"
        {...a11yProps}
      >
        <defs>
          <linearGradient id={`${uid}-leaf-navy`} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="var(--ph-color-slate-blue)" />
            <stop offset="100%" stopColor="var(--ph-color-midnight-navy)" />
          </linearGradient>
          <linearGradient id={`${uid}-leaf-gold`} x1="0%" y1="100%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="var(--ph-color-soft-gold)" stopOpacity="0.78" />
            <stop offset="100%" stopColor="var(--ph-color-soft-gold)" />
          </linearGradient>
        </defs>

        {framed && (
          <>
            <circle
              cx="140"
              cy="120"
              r="104"
              fill="var(--ph-color-cool-grey)"
              fillOpacity="0.24"
            />
            <circle
              cx="140"
              cy="120"
              r="104"
              stroke="var(--ph-color-soft-gold)"
              strokeOpacity="0.65"
              strokeWidth="1.5"
              strokeDasharray="240 80"
            />
          </>
        )}

        {/* Flowing central stem */}
        <path
          d="M140 210C138 176 146 150 138 118C132 94 140 70 154 46"
          stroke="var(--ph-color-midnight-navy)"
          strokeOpacity="0.75"
          strokeWidth="2"
          strokeLinecap="round"
        />

        {/* Center-top gold leaf */}
        <path
          d="M138 188C118 142 122 92 146 56C168 94 166 144 142 190"
          fill={`url(#${uid}-leaf-gold)`}
        />

        {/* Left navy leaf */}
        <path
          d="M134 202C84 190 50 152 46 104C94 106 128 140 138 196"
          fill={`url(#${uid}-leaf-navy)`}
        />

        {/* Right slate/navy leaf */}
        <path
          d="M144 202C162 150 198 118 240 112C232 164 194 198 148 206"
          fill={`url(#${uid}-leaf-navy)`}
          fillOpacity="0.88"
        />
      </svg>
    );
  }

  if (variant === "corner-wave") {
    const primaryStop =
      tone === "gold" ? "var(--ph-color-soft-gold)" : "var(--ph-color-slate-blue)";
    const secondaryStop =
      tone === "gold" ? "var(--ph-color-soft-gold)" : "var(--ph-color-cool-grey)";
    return (
      <svg
        viewBox="0 0 180 140"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn("h-auto w-full select-none", className)}
        data-artwork-variant="corner-wave"
        {...a11yProps}
      >
        <path
          d="M180 140H26C56 102 98 76 152 62C164 59 173 50 180 38V140Z"
          fill={secondaryStop}
          fillOpacity="0.22"
        />
        <path
          d="M180 140H68C94 112 132 94 180 86V140Z"
          fill={primaryStop}
          fillOpacity="0.26"
        />
        <path
          d="M136 132C132 102 142 74 166 56C174 84 166 112 142 134"
          fill={primaryStop}
          fillOpacity="0.45"
        />
      </svg>
    );
  }

  if (variant === "signpost-404") {
    return (
      <svg
        viewBox="0 0 320 240"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn("h-auto w-full select-none", className)}
        data-artwork-variant="signpost-404"
        {...a11yProps}
      >
        <defs>
          <linearGradient id={`${uid}-post`} x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="var(--ph-color-slate-blue)" />
            <stop offset="100%" stopColor="var(--ph-color-midnight-navy)" />
          </linearGradient>
        </defs>

        {/* Soft aura circle */}
        <circle
          cx="160"
          cy="122"
          r="94"
          fill="var(--ph-color-cool-grey)"
          fillOpacity="0.24"
        />

        {/* Accent rays */}
        <path
          d="M236 46L248 34M248 64L265 58M226 36L230 20"
          stroke="var(--ph-color-soft-gold)"
          strokeWidth="3"
          strokeLinecap="round"
        />

        {/* Ground mound */}
        <path
          d="M78 206C106 188 214 188 242 206H78Z"
          fill="var(--ph-color-slate-blue)"
          fillOpacity="0.88"
        />

        {/* Botanical leaves around base */}
        <path
          d="M114 202C92 184 82 162 84 138C106 146 118 168 118 198"
          fill="var(--ph-color-soft-gold)"
        />
        <path
          d="M196 202C200 172 214 148 238 136C242 166 226 190 200 202"
          fill={`url(#${uid}-post)`}
        />
        <path
          d="M206 204C218 188 232 180 248 178C244 194 230 204 208 206"
          fill="var(--ph-color-soft-gold)"
        />

        {/* Signpost pole */}
        <rect
          x="154"
          y="42"
          width="12"
          height="156"
          rx="6"
          fill="var(--ph-color-midnight-navy)"
        />
        <circle cx="160" cy="40" r="8" fill="var(--ph-color-midnight-navy)" />

        {/* Upper left-pointing sign */}
        <path
          d="M108 64H202L218 80L202 96H108L94 80L108 64Z"
          fill="var(--ph-color-slate-blue)"
        />
        {/* Lower right-pointing sign */}
        <path
          d="M116 106H206L222 122L206 138H116L102 122L116 106Z"
          fill="var(--ph-color-midnight-navy)"
        />
      </svg>
    );
  }

  // variant === "programme-cover"
  const theme = resolveCoverTheme(coverSeed, coverTheme);
  return (
    <svg
      viewBox="0 0 360 202"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn("h-auto w-full select-none", className)}
      data-artwork-variant="programme-cover"
      data-cover-theme={theme}
      {...a11yProps}
    >
      <rect width="360" height="202" fill="var(--ph-color-pearl)" />

      {theme === "botanical" && (
        <>
          <path
            d="M0 150C80 112 150 158 232 126C290 104 326 116 360 132V202H0V150Z"
            fill="var(--ph-color-soft-gold)"
            fillOpacity="0.24"
          />
          <path
            d="M0 172C94 142 184 182 268 154C308 140 338 148 360 162V202H0V172Z"
            fill="var(--ph-color-cool-grey)"
            fillOpacity="0.35"
          />
          <circle cx="268" cy="58" r="34" fill="var(--ph-color-soft-gold)" fillOpacity="0.22" />
          <path
            d="M162 178C144 134 152 84 180 50C202 86 196 136 168 178"
            fill="var(--ph-color-slate-blue)"
          />
          <path
            d="M158 176C118 160 92 128 90 90C128 96 154 128 162 174"
            fill="var(--ph-color-midnight-navy)"
          />
          <path
            d="M168 178C184 142 214 118 248 112C240 150 210 174 172 180"
            fill="var(--ph-color-soft-gold)"
          />
        </>
      )}

      {theme === "sunrise" && (
        <>
          <rect width="360" height="202" fill="var(--ph-color-cool-grey)" fillOpacity="0.22" />
          <circle cx="180" cy="112" r="56" fill="var(--ph-color-soft-gold)" fillOpacity="0.45" />
          <circle cx="180" cy="112" r="34" fill="var(--ph-color-soft-gold)" fillOpacity="0.75" />
          <path
            d="M0 136C74 106 134 134 204 114C266 96 312 118 360 128V202H0V136Z"
            fill="var(--ph-color-slate-blue)"
            fillOpacity="0.65"
          />
          <path
            d="M0 162C88 134 176 174 274 146C312 134 340 144 360 156V202H0V162Z"
            fill="var(--ph-color-midnight-navy)"
            fillOpacity="0.88"
          />
        </>
      )}

      {theme === "stones" && (
        <>
          <path
            d="M0 164C120 140 240 140 360 164V202H0V164Z"
            fill="var(--ph-color-cool-grey)"
            fillOpacity="0.34"
          />
          <ellipse cx="180" cy="156" rx="68" ry="18" fill="var(--ph-color-midnight-navy)" />
          <ellipse cx="180" cy="126" rx="52" ry="15" fill="var(--ph-color-slate-blue)" />
          <ellipse cx="180" cy="100" rx="38" ry="13" fill="var(--ph-color-cool-grey)" />
          <ellipse cx="180" cy="76" rx="26" ry="11" fill="var(--ph-color-soft-gold)" />
        </>
      )}

      {theme === "pathway" && (
        <>
          <circle cx="272" cy="56" r="28" fill="var(--ph-color-soft-gold)" fillOpacity="0.55" />
          <path
            d="M0 130C96 106 204 128 360 108V202H0V130Z"
            fill="var(--ph-color-soft-gold)"
            fillOpacity="0.22"
          />
          <path
            d="M150 202C162 164 218 148 206 120C196 100 166 96 178 82C190 92 228 104 242 128C258 156 218 176 214 202H150Z"
            fill="var(--ph-color-surface-white)"
            fillOpacity="0.85"
          />
          <path
            d="M96 180C94 134 94 94 96 54"
            stroke="var(--ph-color-midnight-navy)"
            strokeWidth="2.5"
            strokeLinecap="round"
          />
          <path
            d="M96 140C72 132 58 114 58 92C80 96 94 114 96 138"
            fill="var(--ph-color-slate-blue)"
          />
          <path
            d="M96 112C116 104 130 88 130 68C110 72 98 88 96 110"
            fill="var(--ph-color-soft-gold)"
          />
        </>
      )}

      {theme === "connection" && (
        <>
          <circle cx="136" cy="94" r="22" fill="var(--ph-color-soft-gold)" fillOpacity="0.7" />
          <path
            d="M96 184C96 146 114 124 136 124C158 124 176 146 176 184H96Z"
            fill="var(--ph-color-soft-gold)"
            fillOpacity="0.55"
          />
          <circle cx="222" cy="94" r="22" fill="var(--ph-color-slate-blue)" fillOpacity="0.85" />
          <path
            d="M182 184C182 146 200 124 222 124C244 124 262 146 262 184H182Z"
            fill="var(--ph-color-slate-blue)"
            fillOpacity="0.72"
          />
          <path
            d="M74 176C54 152 48 124 54 94C74 110 82 138 78 172"
            fill="var(--ph-color-soft-gold)"
            fillOpacity="0.65"
          />
          <path
            d="M286 176C306 152 312 124 306 94C286 110 278 138 282 172"
            fill="var(--ph-color-midnight-navy)"
            fillOpacity="0.7"
          />
        </>
      )}

      {theme === "moonlight" && (
        <>
          <rect width="360" height="202" fill="var(--ph-color-midnight-navy)" />
          <path
            d="M0 140C84 114 168 148 258 122C302 108 334 118 360 130V202H0V140Z"
            fill="var(--ph-color-slate-blue)"
            fillOpacity="0.75"
          />
          <path
            d="M0 166C110 144 218 176 360 152V202H0V166Z"
            fill="var(--ph-color-cool-grey)"
            fillOpacity="0.25"
          />
          <path
            d="M192 42C170 46 156 66 160 88C164 110 184 124 206 120C190 116 178 102 176 84C174 66 182 50 192 42Z"
            fill="var(--ph-color-soft-gold)"
          />
          <circle cx="110" cy="56" r="2.5" fill="var(--ph-color-pearl)" fillOpacity="0.8" />
          <circle cx="248" cy="64" r="2" fill="var(--ph-color-pearl)" fillOpacity="0.7" />
          <circle cx="272" cy="42" r="2.5" fill="var(--ph-color-soft-gold)" fillOpacity="0.85" />
        </>
      )}
    </svg>
  );
}
