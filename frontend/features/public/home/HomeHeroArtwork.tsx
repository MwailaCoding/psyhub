import React from "react";
import Image from "next/image";
import { cn } from "@/lib/utils/cn";

export interface HomeHeroArtworkProps {
  className?: string;
}

/**
 * Editorial lifestyle hero photograph framed with PsychHub's organic curved crop,
 * upper-left Soft Gold crescent accent, and single frosted pacing card.
 */
export function HomeHeroArtwork({ className }: HomeHeroArtworkProps) {
  const organicShapeStyle: React.CSSProperties = {
    borderRadius: "42% 10% 9% 16% / 72% 14% 14% 28%",
  };

  return (
    <div className={cn("relative mx-auto w-full max-w-[660px] pl-3 sm:pl-5", className)}>
      {/* Subtle Soft Gold (#D4A94F) curved crescent accent behind upper-left edge */}
      <div
        aria-hidden="true"
        style={{
          ...organicShapeStyle,
          background:
            "linear-gradient(132deg, rgba(212, 169, 79, 0.72) 0%, rgba(212, 169, 79, 0.42) 38%, rgba(212, 169, 79, 0.08) 66%, transparent 82%)",
        }}
        className="pointer-events-none absolute -top-1 bottom-2 left-0 right-4 sm:right-6"
      />

      {/* Organic curved lifestyle portrait frame */}
      <div
        style={organicShapeStyle}
        className="relative aspect-[1.28/1] w-full overflow-hidden bg-[var(--ph-color-pearl)] shadow-[0_18px_42px_-16px_rgba(11,31,59,0.22)] ring-1 ring-[var(--ph-color-border)]/50 sm:aspect-[1.46/1]"
      >
        <Image
          src="/images/hero-lifestyle.jpg"
          alt="Young woman seated peacefully in a sunlit living room holding a warm mug beside indoor plants"
          width={1264}
          height={848}
          priority
          sizes="(min-width: 1280px) 640px, (min-width: 1024px) 50vw, 100vw"
          className="h-full w-full object-cover object-[66%_22%] sm:object-[58%_26%]"
        />

        {/* Single floating frosted reassurance card (upper-right) */}
        <div className="absolute right-2.5 top-2.5 z-10 flex items-center gap-2 rounded-[13px] border border-white/85 bg-white/88 px-2.5 py-1.5 shadow-[0_10px_28px_-6px_rgba(11,31,59,0.16)] backdrop-blur-md sm:right-4 sm:top-5 sm:gap-2.5 sm:rounded-[16px] sm:px-3.5 sm:py-2">
          <span
            aria-hidden="true"
            className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-white/95 shadow-[var(--ph-ui-shadow-sm)] sm:h-7 sm:w-7"
          >
            <svg
              viewBox="0 0 28 28"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              className="h-4 w-4 sm:h-[18px] sm:w-[18px]"
            >
              {/* PsychHub 3-leaf botanical sprout motif using approved palette tokens */}
              <path
                d="M14 21C11 19 6.5 16.5 5.5 11.5C8.5 11.8 11.5 13.8 14 17.5"
                fill="var(--ph-color-slate-blue)"
              />
              <path
                d="M14 19.5C12.2 14.5 12.2 9.2 14 5.5C15.8 9.2 15.8 14.5 14 19.5Z"
                fill="var(--ph-color-soft-gold)"
              />
              <path
                d="M14 21C17 19 21.5 16.5 22.5 11.5C19.5 11.8 16.5 13.8 14 17.5"
                fill="var(--ph-color-midnight-navy)"
              />
            </svg>
          </span>

          <div className="min-w-0 text-[10.5px] font-semibold leading-[1.3] text-[var(--ph-color-midnight-navy)] sm:text-[12px]">
            <p className="whitespace-nowrap">Professional support.</p>
            <p className="mt-0.5 flex items-center gap-1.5 whitespace-nowrap font-medium text-[var(--ph-color-midnight-navy)]">
              <span>At your pace.</span>
              <span
                aria-hidden="true"
                className="inline-block h-[1.5px] w-4 rounded-full bg-[var(--ph-color-soft-gold)] sm:w-5"
              />
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
